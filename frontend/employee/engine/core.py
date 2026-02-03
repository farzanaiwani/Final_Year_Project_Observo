from __future__ import annotations

import logging
import threading
import time
from typing import Iterable, List, Optional

import cv2
import numpy as np

try:
    from ultralytics import YOLO
    YOLO_AVAILABLE = True
except ImportError:
    YOLO_AVAILABLE = False

from .events import (
    PhoneDetectedEvent,
    PhoneLostEvent,
    OcrKeywordDetectedEvent,
    TriggerType,
)
from .interface import (
    PhoneDetectedHandler,
    PhoneLostHandler,
    OcrKeywordHandler,
    MonitoringEngine,
)


logger = logging.getLogger(__name__)


class PythonMonitoringEngine(MonitoringEngine):
    """
    Pure-Python implementation of the monitoring engine.

    Responsibilities:
    - Own a background thread that runs the monitoring loop.
    - In that loop, capture frames / run YOLO / optional OCR (to be implemented later).
    - When events occur (phone present / phone lost / OCR keyword), invoke the
      registered handler callbacks.

    IMPORTANT:
    - This class must not import or use any PyQt types (QThread, QObject, etc.).
    - It is designed to be used from a Qt "bridge" QObject which will connect
      these callbacks to Qt signals.
    """

    def __init__(self, model_path: str, webcam_index: int = 0) -> None:
        self.model_path = model_path
        self.webcam_index = webcam_index

        # lifecycle flags
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

        # simple lock to protect shared state (handlers, configs)
        self._lock = threading.Lock()

        # configuration
        self._monitored_apps: List[dict] = []
        self._monitored_docs: List[dict] = []

        # event handlers
        self._phone_detected_handlers: List[PhoneDetectedHandler] = []
        self._phone_lost_handlers: List[PhoneLostHandler] = []
        self._ocr_handlers: List[OcrKeywordHandler] = []

        # state for transitions (phone present or not)
        self._phone_present: bool = False
        self._last_trigger_type: Optional[TriggerType] = None
        self._last_trigger_value: str = ""
        
        # ACTIVE TRIGGER (REAL VALUES FROM ORCHESTRATOR)
        self._active_trigger_type = None
        self._active_trigger_value = ""
        
        # detection configuration
        self.interval_ms: int = 1000  # default 1 FPS
        self.conf_threshold: float = 0.5
        self.stable_frames_required: int = 3
        
        # YOLO / webcam resources
        self._model: Optional[YOLO] = None if not YOLO_AVAILABLE else None
        self._capture: Optional[cv2.VideoCapture] = None
        
        # Pre-warm synchronization (prevents race condition with engine.start())
        self._pre_warm_lock = threading.Lock()  # Protects pre-warm operations
        self._pre_warm_in_progress = False  # Flag to track if pre-warm is running
        self._pre_warm_complete = False  # Flag to track if pre-warm completed successfully
        
        # detection state
        self._warmup_done: bool = False
        self._first_frame_logged: bool = False
        self._consecutive_detections: int = 0

    # ------------------------------------------------------------------
    # MonitoringEngine interface: lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """
        Start the monitoring loop in a background thread.
        
        CRITICAL: Hardware initialization (webcam) happens HERE on the main thread.
        This prevents segmentation faults on Windows when hardware is accessed from background threads.
        
        THREAD-SAFE: Waits for model pre-warm to complete if it's still running.
        This prevents race conditions where start() is called while pre-warm is loading the model.

        Idempotent: calling start() while already running does nothing.
        """
        print("ENGINE START CALLED")
        
        # CRITICAL: Wait for model pre-warm to complete if it's still running
        # This prevents race conditions with model loading
        if self._pre_warm_in_progress:
            logger.critical("[PythonMonitoringEngine] Model pre-warm in progress - waiting for completion...")
            import time
            timeout = 5.0  # 5 second timeout
            start_time = time.time()
            while self._pre_warm_in_progress and (time.time() - start_time) < timeout:
                time.sleep(0.05)  # Small sleep to avoid busy-wait
            
            if self._pre_warm_in_progress:
                logger.critical("[PythonMonitoringEngine] WARNING: Pre-warm timeout - starting engine anyway (may cause issues)")
            else:
                logger.critical("[PythonMonitoringEngine] Model pre-warm completed - engine can start safely")
        
        # CRITICAL: Initialize webcam HERE on the main thread (not in background)
        # Hardware initialization in background threads causes Segmentation Faults on Windows
        if self._capture is None or (self._capture is not None and not self._capture.isOpened()):
            logger.critical("[PythonMonitoringEngine] Initializing webcam on main thread (hardware initialization)...")
            try:
                self._capture = cv2.VideoCapture(self.webcam_index, cv2.CAP_DSHOW)
                if not self._capture.isOpened():
                    logger.error("[PythonMonitoringEngine] Failed to open webcam on main thread")
                    if self._capture:
                        self._capture.release()
                    self._capture = None
                    # Don't return - let _initialize_resources handle retry
                else:
                    # Configure webcam properties (reduced resolution for faster inference)
                    self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, 320)
                    self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 240)
                    self._capture.set(cv2.CAP_PROP_FPS, 30)
                    # Test read to flush initial buffer (many webcams return 1-2 black frames)
                    ret, frame = self._capture.read()
                    if ret and frame is not None:
                        logger.critical("[PythonMonitoringEngine] Webcam initialized successfully on main thread (buffer flushed)")
                    else:
                        logger.warning("[PythonMonitoringEngine] Webcam opened but test read failed")
            except Exception as e:
                logger.critical(f"[PythonMonitoringEngine] CRITICAL: Webcam initialization failed on main thread: {e}", exc_info=True)
                if self._capture:
                    try:
                        self._capture.release()
                    except:
                        pass
                self._capture = None
                # Don't return - let _initialize_resources handle retry
        
        # Model fallback: If pre-warm didn't complete, load model now (will pause UI briefly)
        if self._model is None:
            logger.warning("[PythonMonitoringEngine] Model not pre-warmed - loading now (may pause UI briefly)...")
            try:
                self._model = YOLO(self.model_path)
                self._model.to('cpu')
                logger.info("[PythonMonitoringEngine] Model loaded on main thread (fallback)")
            except Exception as e:
                logger.error(f"[PythonMonitoringEngine] Failed to load model: {e}", exc_info=True)
                self._model = None
        
        with self._lock:
            if self.is_running():
                logger.debug("[PythonMonitoringEngine] start() called but already running")
                print("[ENGINE] start() called but already running")
                return

            logger.info("[PythonMonitoringEngine] Starting engine thread")
            print("[ENGINE] Creating worker thread")
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop,
                name="PythonMonitoringEngineThread",
                daemon=True,
            )
            print("[ENGINE] Thread created, starting...")
            logger.critical(f"[ENGINE] Thread created: name={self._thread.name}, daemon={self._thread.daemon}, main_thread={threading.main_thread()}")
            self._thread.start()
            print("[ENGINE] Thread started, is_alive =", self._thread.is_alive())
            logger.critical(f"[ENGINE] Thread started: is_alive={self._thread.is_alive()}, thread_id={self._thread.ident}")

    def stop(self) -> None:
        """
        Request the monitoring loop to stop and wait briefly for the thread.
        """
        print("ENGINE STOP CALLED")
        logger.info("[ENGINE] stop() called")
        with self._lock:
            if not self.is_running():
                logger.debug("[PythonMonitoringEngine] stop() called but not running")
                print("[ENGINE] stop() called but not running")
                return

            logger.info("[PythonMonitoringEngine] Stopping engine thread")
            print("[ENGINE] Setting _stop_event and stopping thread")
            self._stop_event.set()
            thread = self._thread

        if thread is not None:
            thread.join(timeout=3.0)
            if thread.is_alive():
                logger.warning("[PythonMonitoringEngine] Engine thread did not stop within timeout")

        with self._lock:
            self._thread = None
            self._phone_present = False
            self._last_trigger_type = None
            self._last_trigger_value = ""

    def is_running(self) -> bool:
        thread = self._thread
        return thread is not None and thread.is_alive() and not self._stop_event.is_set()

    # ------------------------------------------------------------------
    # MonitoringEngine interface: configuration
    # ------------------------------------------------------------------

    def set_monitored_apps(self, apps: Iterable[dict]) -> None:
        with self._lock:
            self._monitored_apps = list(apps)
        logger.info(
            "[PythonMonitoringEngine] Updated monitored apps: %d item(s)",
            len(self._monitored_apps),
        )

    def set_monitored_docs(self, docs: Iterable[dict]) -> None:
        with self._lock:
            self._monitored_docs = list(docs)
        logger.info(
            "[PythonMonitoringEngine] Updated monitored docs: %d item(s)",
            len(self._monitored_docs),
        )

    # ------------------------------------------------------------------
    # MonitoringEngine interface: handler registration
    # ------------------------------------------------------------------

    def on_phone_detected(self, handler: PhoneDetectedHandler) -> None:
        with self._lock:
            self._phone_detected_handlers.append(handler)

    def on_phone_lost(self, handler: PhoneLostHandler) -> None:
        with self._lock:
            self._phone_lost_handlers.append(handler)

    def on_ocr_keyword(self, handler: OcrKeywordHandler) -> None:
        with self._lock:
            self._ocr_handlers.append(handler)
    
    # --------------------------------------------------
    # FIX 1: Store REAL trigger inside engine
    # --------------------------------------------------
    def set_active_trigger(self, trigger_type, trigger_value):
        """
        Called by orchestrator BEFORE engine.start().
        Ensures all emitted events use the correct trigger.
        """
        with self._lock:
            self._active_trigger_type = trigger_type
            self._active_trigger_value = trigger_value
        logger.debug(f"[ENGINE] Active trigger set → type={trigger_type}, value={trigger_value}")
    
    def clear_callbacks(self):
        """Remove all registered callbacks."""
        try:
            self._phone_detected_handlers.clear()
        except Exception:
            pass
        try:
            self._phone_lost_handlers.clear()
        except Exception:
            pass
        try:
            self._ocr_handlers.clear()
        except Exception:
            pass
    
    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------
    
    def configure(
        self,
        interval_ms: int,
        conf_threshold: float,
        stable_frames_required: int,
    ) -> None:
        """
        Configure basic detection parameters.

        Typically called from the Qt layer based on admin-configured
        settings (e.g. values stored in settings_config).
        """
        with self._lock:
            self.interval_ms = max(200, int(interval_ms))
            self.conf_threshold = float(conf_threshold)
            self.stable_frames_required = max(1, int(stable_frames_required))

        logger.info(
            "[PythonMonitoringEngine] Config updated: interval_ms=%s, conf_threshold=%s, stable_frames_required=%s",
            self.interval_ms,
            self.conf_threshold,
            self.stable_frames_required,
        )

    # ------------------------------------------------------------------
    # Internal main loop
    # ------------------------------------------------------------------

    def _run_loop(self) -> None:
        """
        Main monitoring loop.

        Loop condition: while not self._stop_event.is_set()
        - Loop runs until _stop_event is explicitly set (via stop() method)
        - No other fields control the loop condition
        """
        print("ENGINE LOOP START")
        logger.info("[PythonMonitoringEngine] Engine loop starting")
        
        # Log initial state
        print(f"[ENGINE] Initial state: _stop_event.is_set()={self._stop_event.is_set()}, interval_ms={self.interval_ms}")

        try:
            self._initialize_resources()

            # Loop condition: while not self._stop_event.is_set()
            # This loop continues until stop() is called and sets _stop_event
            iteration_count = 0
            while not self._stop_event.is_set():
                iteration_count += 1
                print(f"ENGINE LOOP TICK (iteration {iteration_count})")
                print(f"[ENGINE] Loop condition check: _stop_event.is_set()={self._stop_event.is_set()}")
                
                try:
                    self._process_iteration()
                except Exception as e:
                    logger.exception("[PythonMonitoringEngine] Error during iteration")
                    print(f"[ENGINE] UNHANDLED EXCEPTION IN _process_iteration: {e}")
                    # Depending on design, you could break here to stop engine entirely.
                    # For now, we log and continue.
                
                # CPU-SAFE: Add a 'Breather' to prevent CPU from hitting 100% and freezing the Heartbeat
                # This is crucial for CPU-only laptops (no GPU). A human doesn't move their phone 60 times per second.
                # By checking 2 times per second (0.5s sleep), we save 80% of CPU power while still detecting phones effectively.
                # This creates a "Universal Style" that works on any machine, fulfilling the requirement to keep
                # coding style the same for both App and Doc monitoring—now they will both be "CPU-Safe."
                time.sleep(0.5)  # 2 FPS - optimal for CPU-only systems

        except Exception as e:
            logger.exception("[ENGINE] Unhandled error in _run_loop")
            print(f"[ENGINE] UNHANDLED EXCEPTION IN _run_loop: {e}")
        finally:
            print(f"ENGINE LOOP EXIT, _stop_event.is_set()={self._stop_event.is_set()}")
            logger.info(
                "[PythonMonitoringEngine] Engine loop stopped, final _stop_event.is_set()=%s",
                self._stop_event.is_set()
            )
            try:
                self._cleanup_resources()
            finally:
                logger.info("[PythonMonitoringEngine] Engine loop stopped")

    # ------------------------------------------------------------------
    # Resource management (placeholders for now)
    # ------------------------------------------------------------------

    def pre_warm_resources(self) -> bool:
        """
        Pre-load the YOLO model in a background thread during countdown.
        
        CRITICAL: DO NOT initialize the Webcam (cv2.VideoCapture) here.
        Hardware initialization in background threads causes Segmentation Faults on Windows.
        The webcam must be initialized on the main thread in start().
        
        THREAD-SAFE: Uses lock to prevent race conditions with engine.start()
        
        Returns:
            bool: True if model pre-warm succeeded, False otherwise
        """
        if not YOLO_AVAILABLE:
            logger.warning("[PythonMonitoringEngine] YOLO not available - cannot pre-warm")
            return False
        
        # Acquire lock to prevent concurrent access
        with self._pre_warm_lock:
            # Check if model is already loaded
            if self._model is not None:
                logger.debug("[PythonMonitoringEngine] Model already loaded - skipping pre-warm")
                self._pre_warm_complete = True
                return True
            
            # Check if pre-warm is already in progress
            if self._pre_warm_in_progress:
                logger.warning("[PythonMonitoringEngine] Pre-warm already in progress - waiting...")
                # Wait for existing pre-warm to complete (with timeout)
                import time
                timeout = 5.0  # 5 second timeout
                start_time = time.time()
                while self._pre_warm_in_progress and (time.time() - start_time) < timeout:
                    time.sleep(0.1)
                if self._pre_warm_complete:
                    logger.info("[PythonMonitoringEngine] Pre-warm completed by another thread")
                    return True
                else:
                    logger.warning("[PythonMonitoringEngine] Pre-warm timeout - proceeding anyway")
                    return False
            
            # Mark pre-warm as in progress
            self._pre_warm_in_progress = True
            self._pre_warm_complete = False
        
        # Perform pre-warm outside lock (to avoid blocking)
        try:
            logger.info("[PythonMonitoringEngine] Pre-warming YOLO model during countdown (webcam will initialize on main thread)...")
            
            # Pre-warm YOLO model ONLY (this is the slowest part and safe for background thread)
            if self._model is None:
                logger.info(f"[PythonMonitoringEngine] Pre-warming YOLO model: {self.model_path}")
                with self._pre_warm_lock:
                    if self._model is None:  # Double-check after acquiring lock
                        self._model = YOLO(self.model_path)
                        self._model.to('cpu')  # Force CPU mode
                        logger.info("[PythonMonitoringEngine] YOLO model pre-warmed successfully in background thread")
            
            # CRITICAL: DO NOT initialize webcam here - it causes segfaults on Windows
            # Webcam initialization will happen in start() on the main thread
            
            # Mark pre-warm as complete
            with self._pre_warm_lock:
                self._pre_warm_complete = True
                self._pre_warm_in_progress = False
            
            logger.info("[PythonMonitoringEngine] Pre-warm completed successfully (model only)")
            return True
            
        except Exception as e:
            logger.warning(f"[PythonMonitoringEngine] Pre-warm failed (non-critical): {e}", exc_info=True)
            # Clean up on failure
            with self._pre_warm_lock:
                # Don't clear model - it might have loaded successfully
                self._pre_warm_in_progress = False
                self._pre_warm_complete = False
            return False
    
    def cleanup_pre_warmed_resources(self, release_webcam: bool = True, keep_model: bool = True) -> None:
        """
        Clean up pre-warmed resources if monitoring is aborted before start.
        
        Args:
            release_webcam: If True, release webcam to turn off "in-use" light
            keep_model: If True, keep YOLO model in memory for faster next trigger
        """
        logger.info("[PythonMonitoringEngine] Cleaning up pre-warmed resources...")
        
        if release_webcam and self._capture is not None:
            try:
                if self._capture.isOpened():
                    self._capture.release()
                    logger.info("[PythonMonitoringEngine] Pre-warmed webcam released")
                self._capture = None
            except Exception as e:
                logger.warning(f"[PythonMonitoringEngine] Error releasing pre-warmed webcam: {e}")
                self._capture = None
        
        if not keep_model and self._model is not None:
            try:
                # YOLO models don't need explicit cleanup, but we can clear the reference
                self._model = None
                logger.info("[PythonMonitoringEngine] Pre-warmed YOLO model cleared from memory")
            except Exception as e:
                logger.warning(f"[PythonMonitoringEngine] Error clearing pre-warmed model: {e}")
        
        logger.info("[PythonMonitoringEngine] Pre-warmed resources cleanup completed")

    def _initialize_resources(self) -> None:
        """
        Initialize YOLO model and webcam in the engine's background thread.
        Uses pre-warmed resources if available to make transition instant.
        """
        if not YOLO_AVAILABLE:
            logger.error("[PythonMonitoringEngine] YOLO not available - engine will not perform detections")
            return

        logger.info(
            "[PythonMonitoringEngine] Initializing resources (model_path=%s, webcam_index=%s)",
            self.model_path,
            self.webcam_index,
        )

        # Check if model was pre-warmed (webcam is initialized in start() on main thread)
        if self._model is not None:
            logger.info("[PythonMonitoringEngine] Using pre-warmed model - model initialization skipped")
            # Webcam should already be initialized in start() on main thread
            # Just verify it's open
            if self._capture is not None and self._capture.isOpened():
                logger.info("[PythonMonitoringEngine] Pre-warmed model + webcam from start() - ready to use")
            elif self._capture is None or not self._capture.isOpened():
                # Webcam wasn't initialized in start() - initialize it here as fallback
                logger.warning("[PythonMonitoringEngine] Model pre-warmed but webcam not initialized - initializing now...")
                try:
                    self._capture = cv2.VideoCapture(self.webcam_index, cv2.CAP_DSHOW)
                    if not self._capture.isOpened():
                        logger.error("[PythonMonitoringEngine] Failed to open webcam in background thread")
                        self._capture = None
                    else:
                        self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, 320)
                        self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 240)
                        self._capture.set(cv2.CAP_PROP_FPS, 30)
                        logger.info("[PythonMonitoringEngine] Webcam initialized in background thread (fallback)")
                except Exception as e:
                    logger.error(f"[PythonMonitoringEngine] Error initializing webcam in background thread: {e}")
                    self._capture = None
            
            # Reset state flags for new monitoring session
            self._warmup_done = False
            self._first_frame_logged = False
            self._consecutive_detections = 0
            self._phone_present = False
            return  # Model pre-warmed, webcam handled
        
        # Fallback: Initialize resources normally (if pre-warm didn't happen or failed)
        import threading
        logger.info(f"[PythonMonitoringEngine] Initializing resources normally in thread: {threading.current_thread().name}")
        
        # Load YOLO model
        try:
            # CPU-SAFE: For CPU-only laptops, use YOLOv8n (nano) model. Large models (yolov8l.pt) can cause freezes.
            # Verify your model_path points to a nano-sized model (yolov8n.pt) for optimal CPU performance.
            self._model = YOLO(self.model_path)
            # Force CPU mode to avoid GPU/CUDA initialization delays and GIL blocking
            # This ensures YOLO works on CPU-only systems without blocking the main thread
            self._model.to('cpu')
            logger.info(f"[PythonMonitoringEngine] YOLO model loaded successfully in thread: {threading.current_thread().name}, forced to CPU mode")
            logger.info(f"[PythonMonitoringEngine] CPU-SAFE: Using model at {self.model_path} - ensure this is a nano (n) model for CPU-only systems")
        except Exception:
            logger.exception("[PythonMonitoringEngine] Failed to load YOLO model")
            self._model = None

        # Open webcam
        try:
            self._capture = cv2.VideoCapture(self.webcam_index, cv2.CAP_DSHOW)
            if not self._capture.isOpened():
                logger.error("[PythonMonitoringEngine] Failed to open webcam")
                self._capture.release()
                self._capture = None
            else:
                # tune properties (reduced resolution for faster inference)
                self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, 320)
                self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 240)
                self._capture.set(cv2.CAP_PROP_FPS, 30)
                logger.info("[PythonMonitoringEngine] Webcam opened successfully")
        except Exception:
            logger.exception("[PythonMonitoringEngine] Error while opening webcam")
            if self._capture is not None:
                self._capture.release()
            self._capture = None

        self._warmup_done = False
        self._first_frame_logged = False
        self._consecutive_detections = 0
        self._phone_present = False

    def _cleanup_resources(self) -> None:
        """
        Release any resources acquired in _initialize_resources().
        """
        logger.debug("[PythonMonitoringEngine] _cleanup_resources() called")

        if self._capture is not None:
            try:
                self._capture.release()
                logger.info("[PythonMonitoringEngine] Webcam released")
            except Exception:
                logger.exception("[PythonMonitoringEngine] Error releasing webcam")
            self._capture = None

        if self._model is not None:
            try:
                # explicit delete to free GPU memory if applicable
                del self._model
                logger.info("[PythonMonitoringEngine] YOLO model deleted")
            except Exception:
                logger.exception("[PythonMonitoringEngine] Error deleting YOLO model")
            self._model = None

        # reset detection state
        self._consecutive_detections = 0
        self._phone_present = False
        self._warmup_done = False
        self._first_frame_logged = False

    # ------------------------------------------------------------------
    # Per-iteration logic (placeholder, will host YOLO/OCR)
    # ------------------------------------------------------------------

    def _process_iteration(self) -> None:
        """
        Perform one iteration of monitoring: capture frame, run YOLO,
        update detection state, and emit events if phone presence changed.
        """
        if self._capture is None or self._model is None:
            # Resources not available; nothing to do
            return

        # Ensure webcam is open
        if not self._capture.isOpened():
            logger.warning("[PythonMonitoringEngine] Webcam not opened; attempting reopen")
            self._capture.open(self.webcam_index, cv2.CAP_DSHOW)
            if not self._capture.isOpened():
                logger.error("[PythonMonitoringEngine] Failed to reopen webcam")
                return

        # Read frame
        ret, frame = self._capture.read()
        print("ENGINE FRAME READ =", frame is not None)
        if not ret or frame is None:
            logger.warning("[PythonMonitoringEngine] webcam.read() failed - empty frame")
            return

        if not self._first_frame_logged:
            logger.info("[PythonMonitoringEngine] First frame received: %s", getattr(frame, "shape", None))
            self._first_frame_logged = True

        # Warm-up (only once)
        if not self._warmup_done:
            try:
                logger.info("[PythonMonitoringEngine] Running YOLO warm-up...")
                # Force CPU mode to avoid GPU/CUDA initialization delays
                _ = self._model.predict(frame, conf=0.25, verbose=False, device='cpu')
                self._warmup_done = True
                logger.info("[PythonMonitoringEngine] YOLO warm-up completed")
            except Exception:
                logger.exception("[PythonMonitoringEngine] Error during YOLO warm-up")
                # Don't bail forever; just mark as not warm and retry next iteration
                return

        # ==========================================================
        # L5 DIAGNOSTIC PATCH – FULL YOLO ENGINE VISIBILITY
        # ==========================================================
        logger.critical("[L5] === YOLO Iteration Start ===")

        # 1. Log frame hash (helps identify stale frames)
        try:
            frame_hash = hash(frame.tobytes())
            logger.critical(f"[L5] Frame id/hash: {frame_hash}")
        except Exception as e:
            logger.critical(f"[L5] Frame hash error: {e}")

        # 2. Run YOLO inference
        print("[ENGINE] YOLO inference start")
        phone_detected_this_frame = False
        max_conf = 0.0
        best_box = None
        boxes_count = 0

        try:
            # TIMING: Log before YOLO inference to measure blocking time
            import time
            yolo_start_time = time.time()
            logger.critical(f"[L5] Running YOLO predict... (T={yolo_start_time:.3f})")
            
            # OPTIMIZATION: Limit CPU threads to reduce GIL blocking
            original_threads = None
            try:
                import torch
                original_threads = torch.get_num_threads()
                torch.set_num_threads(1)  # Limit to 1 thread to reduce GIL contention
            except (ImportError, AttributeError):
                pass  # torch not available or method doesn't exist
            
            # OPTIMIZATION: Use smaller input size and limit detections for faster inference
            # imgsz=320 is faster than default 640, max_det=5 limits processing
            results = self._model.predict(
                frame, 
                conf=0.25, 
                verbose=False, 
                device='cpu',
                imgsz=320,   # Smaller input = faster inference (default is 640)
                max_det=5,   # Limit max detections per frame
            )
            
            # Restore original thread count if we changed it
            if original_threads is not None:
                try:
                    import torch
                    torch.set_num_threads(original_threads)
                except (ImportError, AttributeError):
                    pass
            
            yolo_end_time = time.time()
            yolo_duration = yolo_end_time - yolo_start_time
            logger.debug(f"[ENGINE] YOLO inference completed in {yolo_duration:.3f}s")
            
            if yolo_duration > 0.5:  # Warn if inference takes > 500ms
                logger.warning(f"[ENGINE] ⚠️ YOLO inference took {yolo_duration:.3f}s - may block main thread!")

            if results and len(results) > 0:
                for result_idx, result in enumerate(results):
                    logger.critical(f"[L5] Processing result {result_idx}: type={type(result)}")
                    if result.boxes is None:
                        logger.critical(f"[L5] Result {result_idx} has no boxes attribute")
                        continue
                    
                    logger.critical(f"[L5] Result {result_idx} boxes: {result.boxes}")
                    for box_idx, box in enumerate(result.boxes):
                        boxes_count += 1
                        try:
                            conf = float(box.conf[0])
                            cls = int(box.cls[0]) if hasattr(box, "cls") else None
                            box_coords = box.xyxy[0].tolist() if hasattr(box, "xyxy") else None
                            
                            logger.critical(
                                f"[L5] DET → box_idx={box_idx}, cls={cls}, conf={conf:.4f}, "
                                f"box={box_coords}, threshold={self.conf_threshold:.4f}"
                            )
                            
                            if conf >= self.conf_threshold:
                                phone_detected_this_frame = True
                                if conf > max_conf:
                                    max_conf = conf
                                    best_box = box_coords
                                logger.critical(f"[L5] ✓ Detection PASSED threshold (conf >= {self.conf_threshold})")
                            else:
                                logger.critical(f"[L5] ✗ Detection FAILED threshold (conf < {self.conf_threshold})")
                        except Exception as e:
                            logger.critical(f"[L5] Error processing box {box_idx}: {e}")
            else:
                logger.critical("[L5] No results returned from YOLO")

            # 6. Log final frame verdict
            logger.critical(
                f"[L5] phone_detected_this_frame={phone_detected_this_frame}, "
                f"max_conf={max_conf:.4f}, best_box={best_box}, boxes_count={boxes_count}"
            )

            print(f"[ENGINE] YOLO inference complete: boxes_count={boxes_count}, phone_detected_this_frame={phone_detected_this_frame}, max_conf={max_conf:.3f}")
            logger.debug(
                "[PythonMonitoringEngine] Parsed boxes count: %d, phone_detected_this_frame=%s, max_conf=%.3f",
                boxes_count,
                phone_detected_this_frame,
                max_conf,
            )
        except Exception as e:
            logger.critical(f"[L5] YOLO inference ERROR: {e}")
            logger.exception("[PythonMonitoringEngine] Error during YOLO inference")
            print(f"[ENGINE] YOLO inference error: {e}")
            return

        # ==========================================================
        # Stable-frame logic diagnostics
        # ==========================================================
        with self._lock:
            previous_phone_present = self._phone_present
        
        logger.critical(
            f"[L5] StableFrames: required={self.stable_frames_required}, "
            f"before_update={self._consecutive_detections}"
        )

        if phone_detected_this_frame:
            self._consecutive_detections += 1
        else:
            # FIXED: Reset to 0 immediately when phone is not detected
            # This ensures the next detection is treated as a fresh event (not a continuation)
            # Previous logic was decrementing by 1, which could cause state confusion
            self._consecutive_detections = 0

        logger.critical(
            f"[L5] StableFrames: after_update={self._consecutive_detections}"
        )

        # Decide final phone_present flag
        phone_present = self._consecutive_detections >= self.stable_frames_required

        logger.critical(
            f"[L5] phone_present={phone_present} (previous={previous_phone_present}, "
            f"consecutive={self._consecutive_detections}, required={self.stable_frames_required})"
        )

        # ==========================================================
        # Event emission diagnostics
        # ==========================================================
        if phone_present and not previous_phone_present:
            logger.critical("[L5] >>> SHOULD EMIT PHONE DETECTED EVENT <<<")
        elif not phone_present and previous_phone_present:
            logger.critical("[L5] >>> SHOULD EMIT PHONE LOST EVENT <<<")
        else:
            logger.critical("[L5] No event emission this iteration.")

        # FIX 3: Use REAL trigger instead of placeholder
        with self._lock:
            trigger_type = self._active_trigger_type or TriggerType.MONITORED_APP
            trigger_value = self._active_trigger_value or "UNKNOWN"

        # Pass the current frame when phone is detected (so evidence matches what YOLO saw)
        frame_to_attach = frame if phone_present else None

        self._handle_phone_presence_change(
            phone_present=phone_present,
            trigger_type=trigger_type,
            trigger_value=trigger_value,
            webcam_frame=frame_to_attach,
        )

        # In the future we can extend this to also emit OCR events when we have OCR logic here.

    # ------------------------------------------------------------------
    # Helpers for emitting events
    # ------------------------------------------------------------------

    def _emit_phone_detected(
        self,
        trigger_type: TriggerType,
        trigger_value: str,
        webcam_frame: Optional[np.ndarray] = None,
    ) -> None:
        """
        Emit phone detected event with the webcam frame that triggered the detection.
        
        Args:
            trigger_type: Type of trigger (MONITORED_APP, MONITORED_DOC, etc.)
            trigger_value: Value of the trigger (app name, doc name, etc.)
            webcam_frame: The numpy array (BGR format) from cv2.VideoCapture that triggered detection.
                         This is the exact frame the YOLO model analyzed.
        """
        event = PhoneDetectedEvent(
            trigger_type=trigger_type,
            trigger_value=trigger_value,
            webcam_frame=webcam_frame,
        )
        frame_info = f"frame_shape={webcam_frame.shape}" if webcam_frame is not None else "frame=None"
        logger.info(
            "[PythonMonitoringEngine] Emitting PhoneDetectedEvent: %s / %s / %s",
            trigger_type,
            trigger_value,
            frame_info,
        )
        print("EMIT PhoneDetectedEvent", event)
        handlers: List[PhoneDetectedHandler]
        with self._lock:
            handlers = list(self._phone_detected_handlers)

        for handler in handlers:
            try:
                handler(event)
            except Exception:
                logger.exception("[PythonMonitoringEngine] Error in phone_detected handler")

    def _emit_phone_lost(
        self,
        trigger_type: TriggerType,
        trigger_value: str,
    ) -> None:
        event = PhoneLostEvent(
            trigger_type=trigger_type,
            trigger_value=trigger_value,
        )
        logger.info(
            "[PythonMonitoringEngine] Emitting PhoneLostEvent: %s / %s",
            trigger_type,
            trigger_value,
        )
        print("EMIT PhoneLostEvent", event)
        handlers: List[PhoneLostHandler]
        with self._lock:
            handlers = list(self._phone_lost_handlers)

        for handler in handlers:
            try:
                handler(event)
            except Exception:
                logger.exception("[PythonMonitoringEngine] Error in phone_lost handler")

    def _emit_ocr_keyword(self, event: OcrKeywordDetectedEvent) -> None:
        logger.info(
            "[PythonMonitoringEngine] Emitting OcrKeywordEvent: %s (%s)",
            event.keyword_text,
            event.keyword_id,
        )
        print("EMIT OcrKeywordEvent", event)
        handlers: List[OcrKeywordHandler]
        with self._lock:
            handlers = list(self._ocr_handlers)

        for handler in handlers:
            try:
                handler(event)
            except Exception:
                logger.exception("[PythonMonitoringEngine] Error in ocr_keyword handler")

    def _handle_phone_presence_change(
        self,
        phone_present: bool,
        trigger_type: TriggerType,
        trigger_value: str,
        webcam_frame: Optional[np.ndarray] = None,
    ) -> None:
        """
        Centralized place to manage transitions between "no phone" and "phone present".

        This will be called by the future YOLO logic once it has determined whether
        a phone is present in the current frame(s).
        
        Args:
            phone_present: Whether phone is currently detected
            trigger_type: Type of trigger (MONITORED_APP, MONITORED_DOC, etc.)
            trigger_value: Value of the trigger (app name, doc name, etc.)
            webcam_frame: The numpy array (BGR format) that triggered the detection (only passed when phone_present=True)
        """
        with self._lock:
            previous = self._phone_present
            self._phone_present = phone_present
            self._last_trigger_type = trigger_type
            self._last_trigger_value = trigger_value

        # FIXED: Transition-based emission with proper state reset
        # Only emit on state transitions to prevent queue overload
        if phone_present and not previous:
            # Transition: no phone -> phone present
            # Pass the webcam frame that triggered the detection
            logger.critical("[STATE-TRANSITION] Phone detected transition: previous=False -> phone_present=True")
            logger.info(
                "[PythonMonitoringEngine] Phone detected (trigger_type=%s, value=%s, frame_attached=%s)",
                trigger_type,
                trigger_value,
                webcam_frame is not None,
            )
            self._emit_phone_detected(trigger_type, trigger_value, webcam_frame=webcam_frame)
        elif not phone_present and previous:
            # Transition: phone present -> no phone
            event = PhoneLostEvent(trigger_type=trigger_type, trigger_value=trigger_value)
            print(f"[ENGINE] EMIT PhoneLostEvent {event}")
            logger.info(
                "[PythonMonitoringEngine] Phone lost (trigger_type=%s, value=%s)",
                trigger_type,
                trigger_value,
            )
            self._emit_phone_lost(trigger_type, trigger_value)


        self._warmup_done = False
        self._first_frame_logged = False
        self._consecutive_detections = 0
        self._phone_present = False

    def _cleanup_resources(self) -> None:
        """
        Release any resources acquired in _initialize_resources().
        """
        logger.debug("[PythonMonitoringEngine] _cleanup_resources() called")

        if self._capture is not None:
            try:
                self._capture.release()
                logger.info("[PythonMonitoringEngine] Webcam released")
            except Exception:
                logger.exception("[PythonMonitoringEngine] Error releasing webcam")
            self._capture = None

        if self._model is not None:
            try:
                # explicit delete to free GPU memory if applicable
                del self._model
                logger.info("[PythonMonitoringEngine] YOLO model deleted")
            except Exception:
                logger.exception("[PythonMonitoringEngine] Error deleting YOLO model")
            self._model = None

        # reset detection state
        self._consecutive_detections = 0
        self._phone_present = False
        self._warmup_done = False
        self._first_frame_logged = False

    # ------------------------------------------------------------------
    # Per-iteration logic (placeholder, will host YOLO/OCR)
    # ------------------------------------------------------------------

    def _process_iteration(self) -> None:
        """
        Perform one iteration of monitoring: capture frame, run YOLO,
        update detection state, and emit events if phone presence changed.
        """
        if self._capture is None or self._model is None:
            # Resources not available; nothing to do
            return

        # Ensure webcam is open
        if not self._capture.isOpened():
            logger.warning("[PythonMonitoringEngine] Webcam not opened; attempting reopen")
            self._capture.open(self.webcam_index, cv2.CAP_DSHOW)
            if not self._capture.isOpened():
                logger.error("[PythonMonitoringEngine] Failed to reopen webcam")
                return

        # Read frame
        ret, frame = self._capture.read()
        print("ENGINE FRAME READ =", frame is not None)
        if not ret or frame is None:
            logger.warning("[PythonMonitoringEngine] webcam.read() failed - empty frame")
            return

        if not self._first_frame_logged:
            logger.info("[PythonMonitoringEngine] First frame received: %s", getattr(frame, "shape", None))
            self._first_frame_logged = True

        # Warm-up (only once)
        if not self._warmup_done:
            try:
                logger.info("[PythonMonitoringEngine] Running YOLO warm-up...")
                # Force CPU mode to avoid GPU/CUDA initialization delays
                _ = self._model.predict(frame, conf=0.25, verbose=False, device='cpu')
                self._warmup_done = True
                logger.info("[PythonMonitoringEngine] YOLO warm-up completed")
            except Exception:
                logger.exception("[PythonMonitoringEngine] Error during YOLO warm-up")
                # Don't bail forever; just mark as not warm and retry next iteration
                return

        # ==========================================================
        # L5 DIAGNOSTIC PATCH – FULL YOLO ENGINE VISIBILITY
        # ==========================================================
        logger.critical("[L5] === YOLO Iteration Start ===")

        # 1. Log frame hash (helps identify stale frames)
        try:
            frame_hash = hash(frame.tobytes())
            logger.critical(f"[L5] Frame id/hash: {frame_hash}")
        except Exception as e:
            logger.critical(f"[L5] Frame hash error: {e}")

        # 2. Run YOLO inference
        print("[ENGINE] YOLO inference start")
        phone_detected_this_frame = False
        max_conf = 0.0
        best_box = None
        boxes_count = 0

        try:
            # TIMING: Log before YOLO inference to measure blocking time
            import time
            yolo_start_time = time.time()
            logger.critical(f"[L5] Running YOLO predict... (T={yolo_start_time:.3f})")
            
            # OPTIMIZATION: Limit CPU threads to reduce GIL blocking
            original_threads = None
            try:
                import torch
                original_threads = torch.get_num_threads()
                torch.set_num_threads(1)  # Limit to 1 thread to reduce GIL contention
            except (ImportError, AttributeError):
                pass  # torch not available or method doesn't exist
            
            # OPTIMIZATION: Use smaller input size and limit detections for faster inference
            # imgsz=320 is faster than default 640, max_det=5 limits processing
            results = self._model.predict(
                frame, 
                conf=0.25, 
                verbose=False, 
                device='cpu',
                imgsz=320,   # Smaller input = faster inference (default is 640)
                max_det=5,   # Limit max detections per frame
            )
            
            # Restore original thread count if we changed it
            if original_threads is not None:
                try:
                    import torch
                    torch.set_num_threads(original_threads)
                except (ImportError, AttributeError):
                    pass
            
            yolo_end_time = time.time()
            yolo_duration = yolo_end_time - yolo_start_time
            logger.debug(f"[ENGINE] YOLO inference completed in {yolo_duration:.3f}s")
            
            if yolo_duration > 0.5:  # Warn if inference takes > 500ms
                logger.warning(f"[ENGINE] ⚠️ YOLO inference took {yolo_duration:.3f}s - may block main thread!")

            if results and len(results) > 0:
                for result_idx, result in enumerate(results):
                    logger.critical(f"[L5] Processing result {result_idx}: type={type(result)}")
                    if result.boxes is None:
                        logger.critical(f"[L5] Result {result_idx} has no boxes attribute")
                        continue
                    
                    logger.critical(f"[L5] Result {result_idx} boxes: {result.boxes}")
                    for box_idx, box in enumerate(result.boxes):
                        boxes_count += 1
                        try:
                            conf = float(box.conf[0])
                            cls = int(box.cls[0]) if hasattr(box, "cls") else None
                            box_coords = box.xyxy[0].tolist() if hasattr(box, "xyxy") else None
                            
                            logger.critical(
                                f"[L5] DET → box_idx={box_idx}, cls={cls}, conf={conf:.4f}, "
                                f"box={box_coords}, threshold={self.conf_threshold:.4f}"
                            )
                            
                            if conf >= self.conf_threshold:
                                phone_detected_this_frame = True
                                if conf > max_conf:
                                    max_conf = conf
                                    best_box = box_coords
                                logger.critical(f"[L5] ✓ Detection PASSED threshold (conf >= {self.conf_threshold})")
                            else:
                                logger.critical(f"[L5] ✗ Detection FAILED threshold (conf < {self.conf_threshold})")
                        except Exception as e:
                            logger.critical(f"[L5] Error processing box {box_idx}: {e}")
            else:
                logger.critical("[L5] No results returned from YOLO")

            # 6. Log final frame verdict
            logger.critical(
                f"[L5] phone_detected_this_frame={phone_detected_this_frame}, "
                f"max_conf={max_conf:.4f}, best_box={best_box}, boxes_count={boxes_count}"
            )

            print(f"[ENGINE] YOLO inference complete: boxes_count={boxes_count}, phone_detected_this_frame={phone_detected_this_frame}, max_conf={max_conf:.3f}")
            logger.debug(
                "[PythonMonitoringEngine] Parsed boxes count: %d, phone_detected_this_frame=%s, max_conf=%.3f",
                boxes_count,
                phone_detected_this_frame,
                max_conf,
            )
        except Exception as e:
            logger.critical(f"[L5] YOLO inference ERROR: {e}")
            logger.exception("[PythonMonitoringEngine] Error during YOLO inference")
            print(f"[ENGINE] YOLO inference error: {e}")
            return

        # ==========================================================
        # Stable-frame logic diagnostics
        # ==========================================================
        with self._lock:
            previous_phone_present = self._phone_present
        
        logger.critical(
            f"[L5] StableFrames: required={self.stable_frames_required}, "
            f"before_update={self._consecutive_detections}"
        )

        if phone_detected_this_frame:
            self._consecutive_detections += 1
        else:
            # FIXED: Reset to 0 immediately when phone is not detected
            # This ensures the next detection is treated as a fresh event (not a continuation)
            # Previous logic was decrementing by 1, which could cause state confusion
            self._consecutive_detections = 0

        logger.critical(
            f"[L5] StableFrames: after_update={self._consecutive_detections}"
        )

        # Decide final phone_present flag
        phone_present = self._consecutive_detections >= self.stable_frames_required

        logger.critical(
            f"[L5] phone_present={phone_present} (previous={previous_phone_present}, "
            f"consecutive={self._consecutive_detections}, required={self.stable_frames_required})"
        )

        # ==========================================================
        # Event emission diagnostics
        # ==========================================================
        if phone_present and not previous_phone_present:
            logger.critical("[L5] >>> SHOULD EMIT PHONE DETECTED EVENT <<<")
        elif not phone_present and previous_phone_present:
            logger.critical("[L5] >>> SHOULD EMIT PHONE LOST EVENT <<<")
        else:
            logger.critical("[L5] No event emission this iteration.")

        # FIX 3: Use REAL trigger instead of placeholder
        with self._lock:
            trigger_type = self._active_trigger_type or TriggerType.MONITORED_APP
            trigger_value = self._active_trigger_value or "UNKNOWN"

        # Pass the current frame when phone is detected (so evidence matches what YOLO saw)
        frame_to_attach = frame if phone_present else None

        self._handle_phone_presence_change(
            phone_present=phone_present,
            trigger_type=trigger_type,
            trigger_value=trigger_value,
            webcam_frame=frame_to_attach,
        )

        # In the future we can extend this to also emit OCR events when we have OCR logic here.

    # ------------------------------------------------------------------
    # Helpers for emitting events
    # ------------------------------------------------------------------

    def _emit_phone_detected(
        self,
        trigger_type: TriggerType,
        trigger_value: str,
        webcam_frame: Optional[np.ndarray] = None,
    ) -> None:
        """
        Emit phone detected event with the webcam frame that triggered the detection.
        
        Args:
            trigger_type: Type of trigger (MONITORED_APP, MONITORED_DOC, etc.)
            trigger_value: Value of the trigger (app name, doc name, etc.)
            webcam_frame: The numpy array (BGR format) from cv2.VideoCapture that triggered detection.
                         This is the exact frame the YOLO model analyzed.
        """
        event = PhoneDetectedEvent(
            trigger_type=trigger_type,
            trigger_value=trigger_value,
            webcam_frame=webcam_frame,
        )
        frame_info = f"frame_shape={webcam_frame.shape}" if webcam_frame is not None else "frame=None"
        logger.info(
            "[PythonMonitoringEngine] Emitting PhoneDetectedEvent: %s / %s / %s",
            trigger_type,
            trigger_value,
            frame_info,
        )
        print("EMIT PhoneDetectedEvent", event)
        handlers: List[PhoneDetectedHandler]
        with self._lock:
            handlers = list(self._phone_detected_handlers)

        for handler in handlers:
            try:
                handler(event)
            except Exception:
                logger.exception("[PythonMonitoringEngine] Error in phone_detected handler")

    def _emit_phone_lost(
        self,
        trigger_type: TriggerType,
        trigger_value: str,
    ) -> None:
        event = PhoneLostEvent(
            trigger_type=trigger_type,
            trigger_value=trigger_value,
        )
        logger.info(
            "[PythonMonitoringEngine] Emitting PhoneLostEvent: %s / %s",
            trigger_type,
            trigger_value,
        )
        print("EMIT PhoneLostEvent", event)
        handlers: List[PhoneLostHandler]
        with self._lock:
            handlers = list(self._phone_lost_handlers)

        for handler in handlers:
            try:
                handler(event)
            except Exception:
                logger.exception("[PythonMonitoringEngine] Error in phone_lost handler")

    def _emit_ocr_keyword(self, event: OcrKeywordDetectedEvent) -> None:
        logger.info(
            "[PythonMonitoringEngine] Emitting OcrKeywordEvent: %s (%s)",
            event.keyword_text,
            event.keyword_id,
        )
        print("EMIT OcrKeywordEvent", event)
        handlers: List[OcrKeywordHandler]
        with self._lock:
            handlers = list(self._ocr_handlers)

        for handler in handlers:
            try:
                handler(event)
            except Exception:
                logger.exception("[PythonMonitoringEngine] Error in ocr_keyword handler")

    def _handle_phone_presence_change(
        self,
        phone_present: bool,
        trigger_type: TriggerType,
        trigger_value: str,
        webcam_frame: Optional[np.ndarray] = None,
    ) -> None:
        """
        Centralized place to manage transitions between "no phone" and "phone present".

        This will be called by the future YOLO logic once it has determined whether
        a phone is present in the current frame(s).
        
        Args:
            phone_present: Whether phone is currently detected
            trigger_type: Type of trigger (MONITORED_APP, MONITORED_DOC, etc.)
            trigger_value: Value of the trigger (app name, doc name, etc.)
            webcam_frame: The numpy array (BGR format) that triggered the detection (only passed when phone_present=True)
        """
        with self._lock:
            previous = self._phone_present
            self._phone_present = phone_present
            self._last_trigger_type = trigger_type
            self._last_trigger_value = trigger_value

        # FIXED: Transition-based emission with proper state reset
        # Only emit on state transitions to prevent queue overload
        if phone_present and not previous:
            # Transition: no phone -> phone present
            # Pass the webcam frame that triggered the detection
            logger.critical("[STATE-TRANSITION] Phone detected transition: previous=False -> phone_present=True")
            logger.info(
                "[PythonMonitoringEngine] Phone detected (trigger_type=%s, value=%s, frame_attached=%s)",
                trigger_type,
                trigger_value,
                webcam_frame is not None,
            )
            self._emit_phone_detected(trigger_type, trigger_value, webcam_frame=webcam_frame)
        elif not phone_present and previous:
            # Transition: phone present -> no phone
            event = PhoneLostEvent(trigger_type=trigger_type, trigger_value=trigger_value)
            print(f"[ENGINE] EMIT PhoneLostEvent {event}")
            logger.info(
                "[PythonMonitoringEngine] Phone lost (trigger_type=%s, value=%s)",
                trigger_type,
                trigger_value,
            )
            self._emit_phone_lost(trigger_type, trigger_value)
