# ======================================================
# frontend/employee/control/monitoring_agent.py
# Monitoring Agent for Employee Agent
# Handles YOLO smartphone detection and OCR keyword scanning
# ======================================================

import asyncio
import inspect
import os
import sys
import time
from PyQt5 import sip
from typing import Optional, Dict, List, Callable
from PyQt5.QtCore import QObject, QTimer, QThread, pyqtSignal, pyqtSlot, QMetaObject, Qt, Q_ARG
from PyQt5.QtGui import QImage, QPixmap, QScreen
from PyQt5.QtWidgets import QApplication

# Logging
from frontend.employee.utils.logger import get_logger
from frontend.employee.utils.thread_debug import log_qobject_thread
logger = get_logger(__name__)

# Async worker for bridging Qt timers and asyncio
from frontend.employee.control.async_worker import get_async_worker

# Notification manager
from frontend.employee.control.notification_manager import get_notification_manager

# YOLO imports
try:
    from ultralytics import YOLO
    YOLO_AVAILABLE = True
except ImportError:
    YOLO_AVAILABLE = False
    logger.warning("ultralytics not available. YOLO detection disabled.")

# Webcam imports
try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False
    logger.warning("opencv-python not available. Webcam disabled.")

# OCR imports
try:
    import pytesseract
    from PIL import Image
    OCR_AVAILABLE = True
except ImportError:
    OCR_AVAILABLE = False
    logger.warning("pytesseract/PIL not available. OCR disabled.")


# ======================================================
# TESSERACT CONFIGURATION (for bundled EXE)
# ======================================================
def configure_tesseract_path():
    """
    Configure pytesseract to use bundled Tesseract executable.
    Handles both development (system Tesseract) and PyInstaller bundled EXE.
    """
    if not OCR_AVAILABLE:
        return
    
    try:
        if getattr(sys, 'frozen', False):
            # Running as bundled EXE
            # Tesseract should be in sys._MEIPASS/tesseract/
            base_path = sys._MEIPASS
            tesseract_exe = os.path.join(base_path, "tesseract", "tesseract.exe")
            
            if os.path.exists(tesseract_exe):
                pytesseract.pytesseract.tesseract_cmd = tesseract_exe
                logger.info(f"[OCR] Using bundled Tesseract: {tesseract_exe}")
            else:
                # Fallback: try to find system Tesseract
                logger.warning(f"[OCR] Bundled Tesseract not found at {tesseract_exe}, trying system Tesseract")
                # pytesseract will try to find it automatically
        else:
            # Running as script - try to use system Tesseract
            # pytesseract will automatically find it if it's in PATH
            logger.debug("[OCR] Running as script, using system Tesseract (if available)")
    except Exception as e:
        logger.warning(f"[OCR] Failed to configure Tesseract path: {e}", exc_info=True)


# Configure Tesseract on module load
if OCR_AVAILABLE:
    configure_tesseract_path()


# ======================================================
# CONSTANTS (Fallback Defaults - Overridden by Settings)
# ======================================================

YOLO_CONFIDENCE_THRESHOLD = 0.40  # Minimum confidence for phone detection (0.4 = more sensitive, catches shaky detections)
YOLO_STABLE_FRAMES = 1  # Number of consecutive frames for stable detection (1 = log immediately on first detection)
PHONE_LOST_DEBOUNCE_MS = 300  # Debounce time for phone lost (300ms)
YOLO_INFERENCE_INTERVAL_MS = 100  # Run YOLO inference every 100ms (~10 FPS) (default)
OCR_SCAN_INTERVAL_MS = 1000  # Run OCR scan every 1 second (default)

# YOLO model path (relative to project root or bundled EXE)
def get_yolo_model_path():
    """Get YOLO model path, handling both development and PyInstaller bundled EXE."""
    if getattr(sys, 'frozen', False):
        # Running as bundled EXE
        base_path = sys._MEIPASS
    else:
        # Running as script
        base_path = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
    
    # Try multiple possible locations
    possible_paths = [
        os.path.join(base_path, "best.pt"),
        os.path.join(base_path, "yolo", "best.pt"),
        os.path.join(base_path, "models", "best.pt"),
        "best.pt",  # Current directory
    ]
    
    for path in possible_paths:
        if os.path.exists(path):
            return path
    
    # Return default path (will fail if not found, but that's expected)
    return os.path.join(base_path, "best.pt")


# ======================================================
# MONITORING AGENT
# ======================================================

class MonitoringAgent(QObject):
    """
    Monitoring agent that handles YOLO smartphone detection and OCR keyword scanning.
    
    Responsibilities:
    - YOLO: Load model, run inference, detect smartphones
    - OCR: Scan screen for configured keywords
    - Webcam: Initialize and provide frames
    - Screenshot: Capture full primary monitor screenshots
    
    EXPLANATION:
    MonitoringAgent only captures RAW DATA (webcam frame + primary-screen screenshot)
    whenever YOLO detects a smartphone.
    It does NOT:
    - save images
    - compress images
    - upload to AWS
    - write to DB
    EvidenceManager will handle evidence saving.
    
    This keeps MonitoringAgent lightweight and prevents blocking the UI.
    """
    
    # Signals for YOLO worker communication
    # start_yolo_signal removed - using activate() method directly for persistent worker pattern
    
    # Signal for false positive dialog requests (emitted from worker threads)
    # detection_context: dict with keys: "type" ("YOLO" or "OCR"), "log_id" (for YOLO), 
    # "keyword_id" (for OCR), "keyword" (for OCR), "asset_context" (for OCR), etc.
    request_false_positive_dialog = pyqtSignal(dict)
    
    def __init__(self, excluded_hashes: Optional[set] = None, parent=None):
        """
        Initialize monitoring agent.
        
        Args:
            excluded_hashes: Set of hash_ids that should be excluded from monitoring
            parent: Parent QObject
        """
        super().__init__(parent=None)   # <--- CRITICAL
        log_qobject_thread("MonitoringAgent.__init__", self)
        
        # BLOCK ANY IMPLICIT PARENTING
        if self.parent() is not None:
            logger.critical(f"[PARENT-CORRUPTION] MonitoringAgent got parent={self.parent()}, forcing None")
            self.setParent(None)
        
        import threading
        logger.info(f"[ThreadFix] MonitoringAgent running in thread: {threading.current_thread().name}")
        
        # Exclusion tracking
        self.excluded_hashes: set = excluded_hashes or set()
        
        # Thread ownership tracking (prevents GC of active threads)
        self._owned_threads = []
        
        # Callbacks (registered by orchestrator)
        self.on_phone_detected: Optional[Callable] = None
        self.on_phone_lost: Optional[Callable] = None
        self.on_keyword_detected: Optional[Callable] = None
        
        # YOLO state (legacy - kept for compatibility, but YOLO is now handled by EngineBridge)
        self.yolo_model: Optional[YOLO] = None
        self.yolo_running = False
        self.yolo_detection_frames = 0  # Consecutive frames with phone detected
        self.phone_detected = False
        self.last_phone_detection_time = 0.0
        
        # OCR state
        self.ocr_running = False
        self.ocr_timer: Optional[QTimer] = None
        self.ocr_keywords: List[Dict] = []  # Keywords from backend (List[Dict] with keyword_id, keyword_text, is_active, etc.)
        self.request_stop_ocr = False  # Flag to defer OCR stop to loop iteration
        
        # Settings (dynamically loaded from backend, fallback to defaults)
        self.yolo_confidence_threshold = YOLO_CONFIDENCE_THRESHOLD
        self.yolo_stable_frames = YOLO_STABLE_FRAMES  # Number of consecutive frames for stable detection
        self.yolo_inference_interval_ms = YOLO_INFERENCE_INTERVAL_MS
        self.ocr_scan_interval_ms = OCR_SCAN_INTERVAL_MS
        self.ocr_sensitivity_threshold = 0.0  # OCR sensitivity threshold (0.0 = exact match, higher = fuzzy match)
        self.phone_lost_debounce_ms = PHONE_LOST_DEBOUNCE_MS
        
        # Webcam removed — PythonMonitoringEngine owns continuous webcam
        # MonitoringAgent only captures ONE frame on demand
        self.webcam = None
        self.webcam_available = False
        
        # Thread safety
        self._disposed = False
        
        # Async worker for bridging Qt timers and asyncio
        self.async_worker = get_async_worker()
        
        # YOLO model path and webcam index (legacy - kept for compatibility)
        self.yolo_model_path = get_yolo_model_path()
        self.webcam_index = 0  # Default webcam index
        
        # Current trigger info (for notifications)
        self.current_trigger_type = None
        self.current_trigger_value = None
        
        # Thread debug logging
        from PyQt5.QtWidgets import QApplication
        app_thread = QApplication.instance().thread() if QApplication.instance() else None
        logger.warning(f"[ThreadCheck] MonitoringAgent thread={self.thread()}, app thread={app_thread}")
        
        # Notification manager
        self.notification_manager = get_notification_manager()
        
        logger.info("MonitoringAgent initialized")
        
        # NOTE: aboutToQuit connection moved to employee_agent_launcher.py
        # to prevent premature disposal during app startup
    
    # ======================================================
    # HELPER METHODS
    # ======================================================
    
    def _safe_create_task(self, coro, task_name: str = "unknown"):
        """
        Safely create an asyncio task from a Qt callback context.
        
        Args:
            coro: Coroutine to run
            task_name: Name for logging purposes
        """
        try:
            loop = asyncio.get_event_loop()
            if not loop.is_running():
                logger.error(f"[{task_name}] Event loop not running — cannot create task")
                return None
            
            task = asyncio.create_task(coro)
            logger.debug(f"[{task_name}] Task created successfully")
            return task
        except RuntimeError as e:
            logger.error(f"[{task_name}] No event loop available: {e}")
            return None
        except Exception as e:
            logger.error(f"[{task_name}] Failed to create task: {e}", exc_info=True)
            return None
    
    # ======================================================
    # YOLO WORKER MANAGEMENT (REMOVED - EngineBridge handles YOLO now)
    # ======================================================
    # All YOLOWorker/QThread code has been removed.
    # EngineBridge (pure Python engine) now handles all YOLO detection.
    
    # ======================================================
    # YOLOWorker Signal Handlers (REMOVED - EngineBridge handles events now)
    # ======================================================
    # All YOLOWorker signal handlers have been removed.
    # EngineBridge emits Qt signals that are handled by MonitoringOrchestrator.
    # Evidence capture is handled by orchestrator's _handle_phone_detected_event.
    
    # ======================================================
    # YOLO METHODS (LEGACY - Now handled by EngineBridge)
    # ======================================================
    
    def _load_yolo_model(self) -> bool:
        """
        Load YOLO model from file with robust error handling.
        
        Handles:
        - PyInstaller bundled EXE paths
        - Development environment paths
        - Missing model file
        - Invalid/corrupted model file
        - Model validation
        
        Returns:
            bool: True if model loaded successfully, False otherwise
        """
        if not YOLO_AVAILABLE:
            logger.error("YOLO not available - ultralytics not installed")
            return False
        
        try:
            model_path = get_yolo_model_path()
            logger.debug(f"Attempting to load YOLO model from: {model_path}")
            
            if not os.path.exists(model_path):
                logger.error(f"YOLO model not found at: {model_path}")
                # Try alternative locations
                alternative_paths = [
                    os.path.join(os.getcwd(), "best.pt"),
                    os.path.join(os.path.dirname(__file__), "..", "..", "..", "best.pt"),
                ]
                for alt_path in alternative_paths:
                    if os.path.exists(alt_path):
                        logger.info(f"Found YOLO model at alternative location: {alt_path}")
                        model_path = alt_path
                        break
                else:
                    logger.error("YOLO model not found in any expected location")
                    return False
            
            # Validate model file
            if not os.path.isfile(model_path):
                logger.error(f"YOLO model path is not a file: {model_path}")
                return False
            
            file_size = os.path.getsize(model_path)
            if file_size < 1024:  # Less than 1KB is suspicious
                logger.warning(f"YOLO model file is unusually small ({file_size} bytes)")
            
            # Load model
            logger.info(f"Loading YOLO model from: {model_path}")
            self.yolo_model = YOLO(model_path)
            
            # Validate model has required methods
            if not hasattr(self.yolo_model, 'predict'):
                logger.error("Loaded YOLO model does not have 'predict' method - invalid model")
                self.yolo_model = None
                return False
            
            logger.info(f"YOLO model loaded successfully from: {model_path}")
            
            # Run YOLO warm-up pass to reduce first-inference latency
            self._warm_up_yolo_model()
            
            return True
            
        except FileNotFoundError as e:
            logger.error(f"YOLO model file not found: {e}")
            return False
        except Exception as e:
            logger.error(f"Error loading YOLO model: {e}", exc_info=True)
            self.yolo_model = None
            return False
    
    def _warm_up_yolo_model(self):
        """
        Run a single dummy inference to warm up YOLO model.
        This reduces first-inference latency by initializing GPU/CPU buffers.
        
        This method runs only once after model loading and does not block
        OCR or orchestrator loops. It uses a dummy black frame and does not
        require webcam availability.
        """
        if self.yolo_model is None:
            return
        
        try:
            # Check if numpy is available (required for dummy frame)
            try:
                import numpy as np
            except ImportError:
                logger.warning("numpy not available - skipping YOLO warm-up")
                return
            
            # Create dummy black frame (640x480x3 RGB)
            # Note: numpy arrays are (height, width, channels), so (480, 640, 3) = 640x480 image
            # This matches common webcam resolution and YOLO input format
            dummy_frame = np.zeros((480, 640, 3), dtype=np.uint8)
            
            # Run single inference to warm up model
            # This initializes GPU/CPU buffers and loads weights into memory
            self.yolo_model.predict(dummy_frame, verbose=False)
            
            logger.info("YOLO warm-up completed successfully")
            
        except Exception as e:
            # Warm-up failure is non-critical - log but don't fail model loading
            logger.error(f"YOLO warm-up failed: {e}", exc_info=True)
            # Model is still valid, warm-up is just an optimization
    
    async def start_yolo(self, trigger_type: str = None, trigger_value: str = None):
        """
        Start YOLO continuous inference loop.
        
        NOTE: This method is now a NO-OP. YOLO detection is handled by EngineBridge
        (pure Python engine) which is managed by MonitoringOrchestrator.
        
        This method is kept for API compatibility but does nothing.
        
        Args:
            trigger_type: Type of trigger (for logging) - ignored
            trigger_value: Value that triggered monitoring (for logging) - ignored
        """
        logger.info("[MonitoringAgent] start_yolo() called — NO-OP (pure-python engine is now primary)")
        return
    
    async def stop_yolo(self):
        """
        Stop YOLO monitoring engine.

        NOTE:
        - We do NOT tear down the worker thread here anymore.
        - The worker and its QThread stay alive and can be reused.
        - Only the internal timer + webcam are stopped via the worker.
        """
        logger.info("[MonitoringAgent] stop_yolo() called — NO-OP (pure-python engine is now primary)")
        return
    
    async def _handle_phone_detected(self, webcam_frame: Optional[QImage] = None):
        """
        Handle phone detection event.
        Capture screenshot + use provided webcam frame (from YOLO engine event).
        
        IMPORTANT: The webcam_frame parameter comes from the PhoneDetectedEvent,
        which contains the exact frame that YOLO analyzed. We should NOT try to
        re-open the camera here, as the YOLO engine already has it open.
        
        Only capture a new frame if webcam_frame is None (fallback for edge cases).
        """
        try:
            # Capture full-screen screenshot
            screenshot = await self.capture_fullscreen_screenshot()
            
            if screenshot is None:
                logger.error("Failed to capture screenshot for phone detection")
                return
            
            # Use the webcam_frame from the event (already captured by YOLO engine)
            # Only capture a new frame if one wasn't provided (fallback)
            if webcam_frame is None:
                logger.warning("[MonitoringAgent] No webcam_frame provided from event, attempting fallback capture")
                # Fallback: try to capture one frame (may fail if engine has camera locked)
                webcam_frame = self.capture_webcam_frame_once()
                if webcam_frame is None:
                    logger.warning("[MonitoringAgent] Fallback webcam capture also failed - evidence will be screenshot-only")
            else:
                logger.critical(f"[MonitoringAgent] Using webcam_frame from event: {webcam_frame.width()}x{webcam_frame.height()}")

            if self.on_phone_detected:
                payload = {
                    "webcam_frame": webcam_frame,
                    "screenshot": screenshot,
                }
                logger.critical(f"[MonitoringAgent] Forwarding to orchestrator: webcam={'present' if webcam_frame else 'None'}, screenshot={'present' if screenshot else 'None'}")
                if asyncio.iscoroutinefunction(self.on_phone_detected):
                    await self.on_phone_detected(payload)
                else:
                    self.on_phone_detected(payload)
        
        except Exception as e:
            logger.error(f"Error handling phone detection: {e}", exc_info=True)
    
    async def _handle_phone_lost(self):
        """Handle phone lost event. Calls callback."""
        try:
            if self.on_phone_lost:
                if asyncio.iscoroutinefunction(self.on_phone_lost):
                    await self.on_phone_lost()
                else:
                    self.on_phone_lost()
        except Exception as e:
            logger.error(f"Error handling phone lost: {e}", exc_info=True)
    
    # ======================================================
    # OCR METHODS
    # ======================================================
    
    def set_ocr_keywords(self, keywords: List[Dict]):
        """
        Set OCR keywords from backend ocr_keywords table.
        
        Args:
            keywords: List of keyword dictionaries from BackendOCRMonitoring.fetch_ocr_keywords()
                     Each dict contains: keyword_id, keyword_text, keyword_type, is_active, created_by, created_at
        """
        self.ocr_keywords = keywords if keywords else []
        active_count = sum(1 for kw in self.ocr_keywords if kw.get("is_active", True))
        logger.info(f"OCR keywords updated: {len(self.ocr_keywords)} total, {active_count} active")
        # Debug: Log all active keywords
        active_keywords_list = [kw.get("keyword_text") or kw.get("keyword_value", "") for kw in self.ocr_keywords if kw.get("is_active", True)]
        logger.info(f"[OCR] Active keywords: {active_keywords_list}")
    
    def apply_settings(self, settings: Dict) -> None:
        """
        Apply monitoring settings from backend.
        Settings are key-value pairs from system_settings table.
        
        Args:
            settings: Dict mapping setting_key to setting_value (as strings from backend)
        """
        try:
            # YOLO settings
            if "YOLO_SENSITIVITY_THRESHOLD" in settings:
                try:
                    threshold = float(settings["YOLO_SENSITIVITY_THRESHOLD"])
                    # Validate range: 0.0 to 1.0
                    if 0.0 <= threshold <= 1.0:
                        self.yolo_confidence_threshold = threshold
                        logger.info(f"YOLO confidence threshold updated: {self.yolo_confidence_threshold}")
                    else:
                        # If threshold is out of range (e.g., 70.0), use safe default 0.4
                        logger.warning(f"YOLO_SENSITIVITY_THRESHOLD out of range (0.0-1.0): {threshold}, using safe default 0.4")
                        self.yolo_confidence_threshold = 0.4
                except (ValueError, TypeError):
                    logger.warning(f"Invalid YOLO_SENSITIVITY_THRESHOLD: {settings.get('YOLO_SENSITIVITY_THRESHOLD')}")
            
            if "YOLO_SCAN_INTERVAL" in settings:
                try:
                    # Backend stores in seconds, convert to milliseconds
                    interval_seconds = float(settings["YOLO_SCAN_INTERVAL"])
                    # Validate range: 0.01 to 10.0 seconds (10ms to 10s)
                    if 0.01 <= interval_seconds <= 10.0:
                        self.yolo_inference_interval_ms = int(interval_seconds * 1000)
                        # Timer is managed by MonitoringOrchestrator, not here
                        logger.info(f"YOLO inference interval updated: {self.yolo_inference_interval_ms}ms")
                    else:
                        logger.warning(f"YOLO_SCAN_INTERVAL out of range (0.01-10.0s): {interval_seconds}, using default")
                except (ValueError, TypeError):
                    logger.warning(f"Invalid YOLO_SCAN_INTERVAL: {settings.get('YOLO_SCAN_INTERVAL')}")
            
            if "YOLO_STABLE_FRAMES" in settings:
                try:
                    stable_frames = int(float(settings["YOLO_STABLE_FRAMES"]))
                    # Validate range: 1 to 10 frames
                    if 1 <= stable_frames <= 10:
                        self.yolo_stable_frames = stable_frames
                        logger.info(f"YOLO stable frames updated: {self.yolo_stable_frames}")
                    else:
                        logger.warning(f"YOLO_STABLE_FRAMES out of range (1-10): {stable_frames}, using default")
                except (ValueError, TypeError):
                    logger.warning(f"Invalid YOLO_STABLE_FRAMES: {settings.get('YOLO_STABLE_FRAMES')}")
            
            # OCR settings
            if "OCR_SCAN_INTERVAL" in settings:
                try:
                    # Backend stores in seconds, convert to milliseconds
                    interval_seconds = float(settings["OCR_SCAN_INTERVAL"])
                    # Validate range: 0.1 to 60.0 seconds (100ms to 60s)
                    if 0.1 <= interval_seconds <= 60.0:
                        self.ocr_scan_interval_ms = int(interval_seconds * 1000)
                        # Restart timer if OCR is running
                        if self.ocr_running and self.ocr_timer:
                            self.ocr_timer.setInterval(self.ocr_scan_interval_ms)
                        logger.info(f"OCR scan interval updated: {self.ocr_scan_interval_ms}ms")
                    else:
                        logger.warning(f"OCR_SCAN_INTERVAL out of range (0.1-60.0s): {interval_seconds}, using default")
                except (ValueError, TypeError):
                    logger.warning(f"Invalid OCR_SCAN_INTERVAL: {settings.get('OCR_SCAN_INTERVAL')}")
            
            if "OCR_SENSITIVITY_THRESHOLD" in settings:
                try:
                    threshold = float(settings["OCR_SENSITIVITY_THRESHOLD"])
                    # Validate range: 0.0 to 1.0
                    if 0.0 <= threshold <= 1.0:
                        self.ocr_sensitivity_threshold = threshold
                        logger.info(f"OCR sensitivity threshold updated: {self.ocr_sensitivity_threshold}")
                    else:
                        logger.warning(f"OCR_SENSITIVITY_THRESHOLD out of range (0.0-1.0): {threshold}, using default")
                except (ValueError, TypeError):
                    logger.warning(f"Invalid OCR_SENSITIVITY_THRESHOLD: {settings.get('OCR_SENSITIVITY_THRESHOLD')}")
            
            # Phone lost debounce is not in backend settings, using default
            
        except Exception as e:
            logger.error(f"Error applying settings: {e}", exc_info=True)
    
    async def start_ocr(self):
        """Start OCR monitoring engine."""
        if self.ocr_running:
            return
        
        if not OCR_AVAILABLE:
            logger.warning("OCR not available - pytesseract/PIL not installed")
            return
        
        self.ocr_running = True
        
        # Start OCR scan timer (use dynamic setting)
        self.ocr_timer = QTimer(self)
        log_qobject_thread("MonitoringAgent.ocr_timer", self.ocr_timer)
        self.ocr_timer.timeout.connect(self._on_ocr_timer)
        self.ocr_timer.start(self.ocr_scan_interval_ms)
        
        logger.info("OCR started")
    
    def _on_ocr_timer(self):
        """Safe OCR timer callback."""
        try:
            # logger.debug("[OCR] Timer callback fired")
            self.async_worker.run_async(self._ocr_scan_loop)
        except Exception as e:
            logger.error(f"[FATAL] OCR timer callback crashed: {e}", exc_info=True)
    
    @pyqtSlot()
    def _stop_ocr_impl(self):
        """
        Internal implementation of stop_ocr().
        MUST be called from main GUI thread only.
        This is invoked via QMetaObject.invokeMethod when called from wrong thread.
        """
        from PyQt5.QtCore import QThread
        
        # Verify we're on the main thread
        app_thread = QApplication.instance().thread()
        current_thread = QThread.currentThread()
        
        if current_thread != app_thread:
            logger.error(
                "[SAFE-OCR-STOP] ERROR: _stop_ocr_impl called from wrong thread! "
                "current=%s, expected=%s",
                current_thread, app_thread
            )
            return
        
        if not self.ocr_running:
            return
        
        self.ocr_running = False
        
        if self.ocr_timer:
            logger.debug(
                "[DESTRUCTOR TRACE] safe_timer_stop CALLED on timer=%s from thread=%s",
                self.ocr_timer, current_thread
            )
            self.ocr_timer.stop()
            self.ocr_timer = None
        
        logger.critical("[SAFE-OCR-STOP] stop_ocr executed safely (MAIN THREAD)")
        logger.info("OCR stopped")
    
    async def stop_ocr(self):
        """
        Stop OCR monitoring engine.
        
        This method ALWAYS executes on the main GUI thread.
        If called from a different thread, it schedules execution on the main thread.
        """
        from PyQt5.QtCore import QThread
        import traceback
        
        app_thread = QApplication.instance().thread()
        current_thread = QThread.currentThread()
        
        logger.debug(
            "[DESTRUCTOR TRACE] stop/destroy triggered in MonitoringAgent: func=stop_ocr, thread=%s",
            current_thread
        )
        logger.debug("[DESTRUCTOR TRACE] STACK:\n%s", "".join(traceback.format_stack()))
        
        # If not on main thread, redirect to main thread
        if current_thread != app_thread:
            logger.critical(
                "[SAFE-OCR-STOP] stop_ocr called from non-main thread (%s), "
                "redirecting to main thread (%s)",
                current_thread, app_thread
            )
            # Schedule execution on main GUI thread
            QMetaObject.invokeMethod(
                self,
                "_stop_ocr_impl",
                Qt.QueuedConnection
            )
            return
        
        # ---- REAL STOP LOGIC ONLY RUNS IN MAIN THREAD ----
        # Call the implementation directly since we're already on main thread
        self._stop_ocr_impl()
    
    async def _ocr_scan_loop(self):
        """
        Run one OCR scan iteration.
        Called periodically by QTimer.
        """
        # Only check the OCR running flag here. self._disposed is *not*
        # used as a hard blocker because dispose() can be called in the
        # middle of app lifetime by mistake. Timers will be stopped in
        # dispose() anyway.
        if not self.ocr_running:
            logger.debug("[OCR] Scan skipped - OCR not running")
            return
        
        # Note: YOLO state check removed - EngineBridge handles YOLO independently
        
        if not self.ocr_keywords:
            logger.debug("[OCR] Scan skipped - No keywords configured")
            return
        
        try:
            # Capture screenshot
            screenshot = await self.capture_fullscreen_screenshot()
            if screenshot is None:
                logger.debug("[OCR] Scan skipped - Screenshot capture failed")
                return
            
            # Convert QImage to PIL Image for OCR
            try:
                import numpy as np
                width = screenshot.width()
                height = screenshot.height()
                ptr = screenshot.bits()
                ptr.setsize(screenshot.byteCount())
                arr = np.array(ptr).reshape(height, width, 4)  # RGBA
                rgb_array = cv2.cvtColor(arr, cv2.COLOR_RGBA2RGB)
                pil_image = Image.fromarray(rgb_array)
            except ImportError:
                logger.warning("numpy not available - cannot process OCR screenshot")
                return
            
            # Run OCR
            detected_text = pytesseract.image_to_string(pil_image).lower()
            
            # Debug: Log detected text snippet and keyword count
            active_keywords = [kw for kw in self.ocr_keywords if kw.get("is_active", True)]
            logger.debug(f"[OCR] Scan completed - Detected text length: {len(detected_text)}, Active keywords: {len(active_keywords)}")
            if detected_text:
                text_snippet = detected_text[:200].replace('\n', ' ').strip()
                logger.debug(f"[OCR] Detected text snippet: {text_snippet}...")
            
            # Check for keyword matches (only active keywords)
            for keyword_dict in self.ocr_keywords:
                # Only process active keywords (is_active = True)
                if not keyword_dict.get("is_active", True):
                    continue
                
                # Extract keyword text - dynamically handle field names from backend
                # Backend may return 'keyword_text' (aliased) or 'keyword_value' (raw)
                keyword_text = keyword_dict.get("keyword_text") or keyword_dict.get("keyword_value", "")
                if not keyword_text:
                    continue
                
                keyword_id = keyword_dict.get("keyword_id")
                if keyword_id is None:
                    continue  # Skip if no keyword_id
                
                keyword_lower = keyword_text.lower()
                
                # Apply OCR sensitivity threshold for matching
                # If threshold is 0.0, use exact substring match
                # If threshold > 0.0, use fuzzy matching (simple character overlap ratio)
                if self.ocr_sensitivity_threshold <= 0.0:
                    # Exact match (case-insensitive)
                    match_found = keyword_lower in detected_text
                else:
                    # Fuzzy match: check if keyword appears with sufficient character overlap
                    # Simple implementation: check if keyword appears as substring OR
                    # if enough characters from keyword appear in detected text
                    match_found = keyword_lower in detected_text
                    if not match_found and self.ocr_sensitivity_threshold < 1.0:
                        # Try fuzzy matching: count matching characters
                        keyword_chars = set(keyword_lower.replace(" ", ""))
                        detected_chars = set(detected_text.replace(" ", ""))
                        if keyword_chars:
                            overlap_ratio = len(keyword_chars & detected_chars) / len(keyword_chars)
                            match_found = overlap_ratio >= self.ocr_sensitivity_threshold
                
                logger.debug(f"[OCR] Checking keyword '{keyword_text}' (id={keyword_id}): match={match_found}")
                
                if match_found:
                    logger.info(f"[OCR] ✅ Keyword MATCHED: '{keyword_text}' (id={keyword_id})")
                    # Keyword detected - trigger callback with keyword_text, keyword_id, and screenshot
                    if self.on_keyword_detected:
                        logger.info(f"[OCR] Calling callback: on_keyword_detected is {'coroutine' if asyncio.iscoroutinefunction(self.on_keyword_detected) else 'regular'} function")
                        try:
                            if asyncio.iscoroutinefunction(self.on_keyword_detected):
                                await self.on_keyword_detected(keyword_text, keyword_id, screenshot)
                            else:
                                self.on_keyword_detected(keyword_text, keyword_id, screenshot)
                            logger.info(f"[OCR] ✅ Callback completed for keyword '{keyword_text}'")
                        except Exception as callback_error:
                            logger.error(f"[OCR] ❌ Callback error for keyword '{keyword_text}': {callback_error}", exc_info=True)
                    else:
                        logger.warning(f"[OCR] ⚠️ Keyword matched but callback (on_keyword_detected) is None!")
                    break  # Only trigger once per scan
        
        except Exception as e:
            logger.error(f"Error in OCR scan loop: {e}", exc_info=True)
    
    # ======================================================
    # WEBCAM METHODS
    # ======================================================
    
    # NEW — Single-frame webcam capture (no continuous ownership)
    def capture_webcam_frame_once(self) -> Optional[QImage]:
        try:
            cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
            if not cap.isOpened():
                logger.error("Could not open webcam for single-frame capture")
                return None
            
            ret, frame = cap.read()
            cap.release()
            
            if not ret or frame is None:
                logger.error("Failed to capture webcam frame")
                return None
            
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            h, w, c = rgb.shape
            qimg = QImage(rgb.data, w, h, w * 3, QImage.Format_RGB888)
            return qimg.copy()
        
        except Exception as e:
            logger.error(f"Error capturing single webcam frame: {e}", exc_info=True)
            return None
    
    # get_webcam_status removed — we no longer maintain persistent webcam state
    # Use capture_webcam_frame_once() to check webcam availability on demand
    
    # REMOVE get_webcam_frame entirely — replaced by capture_webcam_frame_once()
    
    # ======================================================
    # SCREENSHOT METHODS
    # ======================================================
    
    async def capture_fullscreen_screenshot(self) -> Optional[QImage]:
        """
        Capture full primary monitor screenshot.
        
        Uses QScreen.grabWindow(0) to capture the entire primary screen.
        No window cropping, no multi-monitor support.
        
        NOTE: Qt thread safety concern - grabWindow() typically needs to run on main thread.
        However, we're moving it to executor to prevent blocking. If crashes occur,
        we may need to optimize when/how this is called instead.
        
        Returns:
            QImage: Screenshot as QImage, or None if capture failed
        """
        try:
            app = QApplication.instance()
            if app is None:
                return None
            
            # Get primary screen
            screen = app.primaryScreen()
            if screen is None:
                return None
            
            # Move Qt call to executor to prevent blocking main thread
            # WARNING: Qt documentation says grabWindow() should run on main thread,
            # but we're moving it to executor to prevent blocking. Monitor for crashes.
            loop = asyncio.get_running_loop()
            
            def _capture_sync():
                """Synchronous capture function to run in executor."""
                try:
                    pixmap = screen.grabWindow(0)
                    if pixmap.isNull():
                        return None
                    return pixmap.toImage()
                except Exception as e:
                    logger.error(f"Error in _capture_sync: {e}", exc_info=True)
                    return None
            
            # Run in thread pool to prevent blocking main thread
            result = await loop.run_in_executor(None, _capture_sync)
            return result
        
        except Exception as e:
            logger.error(f"Error capturing screenshot: {e}", exc_info=True)
            return None
    
    # ======================================================
    # EXCLUSION METHODS
    # ======================================================
    
    def set_excluded_hashes(self, excluded_hashes: set):
        """Update the excluded hashes set."""
        self.excluded_hashes = excluded_hashes or set()
    
    def _check_excluded(self, hash_id: str) -> bool:
        """
        Check if a hash_id is in the excluded list.
        
        Args:
            hash_id: Hash ID to check
        
        Returns:
            bool: True if excluded, False otherwise
        """
        if not hash_id:
            return False
        return hash_id in self.excluded_hashes
    
    # ======================================================
    # CLEANUP METHODS
    # ======================================================
    
    # ======================================================
    # APP SHUTDOWN HANDLER (OBSOLETE - moved to launcher)
    # ======================================================
    # NOTE: aboutToQuit connection now lives in employee_agent_launcher.py
    # This method is kept for reference but is no longer called.
    
    def dispose(self):
        """
        Release all resources and stop all operations.
        Should be called when shutting down the agent.
        """
        if self._disposed:
            return
        
        self._disposed = True
        
        # YOLO is now handled by EngineBridge - no cleanup needed here
        self.yolo_running = False
        
        # Stop OCR using the guarded method (ensures main thread execution)
        if self.ocr_running:
            # Use the guarded stop_ocr method to ensure thread safety
            # If we're on main thread, call implementation directly; otherwise schedule it
            from PyQt5.QtCore import QThread
            app_thread = QApplication.instance().thread()
            current_thread = QThread.currentThread()
            
            if current_thread == app_thread:
                # We're on main thread, call implementation directly
                self._stop_ocr_impl()
            else:
                # Schedule on main thread
                QMetaObject.invokeMethod(
                    self,
                    "_stop_ocr_impl",
                    Qt.QueuedConnection
                )
        
        # Webcam cleanup not needed — we no longer maintain persistent webcam
        
        # Clear callbacks
        self.on_phone_detected = None
        self.on_phone_lost = None
        self.on_keyword_detected = None
        
        # YOLO worker cleanup removed - EngineBridge handles its own cleanup
        
        logger.info("MonitoringAgent disposed")


# ======================================================
# GLOBAL INSTANCE
# ======================================================
_monitoring_agent_instance: Optional[MonitoringAgent] = None


def get_monitoring_agent(excluded_hashes: Optional[set] = None, parent=None) -> MonitoringAgent:
    """
    Get the global monitoring agent instance.
    Creates a new instance if one doesn't exist.
    
    Args:
        excluded_hashes: Set of hash_ids that should be excluded from monitoring
        parent: Parent QObject
    
    Returns:
        MonitoringAgent: The global monitoring agent instance
    """
    global _monitoring_agent_instance
    if _monitoring_agent_instance is None:
        _monitoring_agent_instance = MonitoringAgent(excluded_hashes=excluded_hashes, parent=parent)
    return _monitoring_agent_instance


def reset_monitoring_agent():
    """Reset the global monitoring agent instance."""
    global _monitoring_agent_instance
    if _monitoring_agent_instance:
        _monitoring_agent_instance.dispose()
    _monitoring_agent_instance = None


# ======================================================
# COMPATIBILITY WRAPPER (required by employee_agent_launcher)
# Old code expected get_monitoring_agent_instance()
# ======================================================
def get_monitoring_agent_instance(excluded_hashes=None, parent=None):
    """
    Compatibility wrapper so legacy imports continue working.
    Launcher imports this function.
    """
    return get_monitoring_agent(excluded_hashes=excluded_hashes, parent=parent)

