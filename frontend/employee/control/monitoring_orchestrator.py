# ======================================================
# frontend/employee/control/monitoring_orchestrator.py
# Monitoring Orchestrator for Employee Agent
# Manages monitoring flow (OCR → YOLO → OCR) based on triggers
# ======================================================

import asyncio
import socket
import queue
import threading
import time
from queue import Queue
from typing import Optional, List, Dict, Set
from PyQt5.QtCore import QTimer, QObject, QThread, QMetaObject, Qt, pyqtSlot
from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QImage
from frontend.employee.control.session_manager import get_session_manager
from frontend.employee.control.window_tracker import WindowTracker
from backend.api_client.backend_ocr import BackendOCRMonitoring
from backend.api_client.backend_app_monitoring import BackendAppMonitoring
from backend.api_client.backend_doc_monitoring import BackendDocMonitoring
from backend.api_client.backend_settings import SettingsBackend
from frontend.employee.utils.logger import get_logger
from frontend.employee.utils.thread_debug import log_qobject_thread
from frontend.employee.utils.qt_safe import safe_timer_start, safe_timer_stop

logger = get_logger(__name__)


# ======================================================
# GLOBAL SINGLETON INSTANCE STORAGE
# ======================================================
# Global singleton instance storage
_orchestrator_instance = None

# ======================================================
# THE ONE TRUE QUEUE - Imported from dedicated module
# ======================================================
# Import from shared_queue.py to prevent double-import issues
from frontend.employee.control.shared_queue import THE_ONE_TRUE_QUEUE
logger.critical(f"[GLOBAL-INIT] Shared Queue Imported at {hex(id(THE_ONE_TRUE_QUEUE))}")

# Global reference to the active orchestrator instance (for QMetaObject.invokeMethod)
# This allows us to schedule processing even if the instance is deleted/recreated
_active_orchestrator_ref = None

# Module-level queue for post-upload actions (thread-safe communication from worker to main thread)
_post_upload_queue = queue.Queue()

# Keepalive list to prevent garbage collection
_orchestrator_keepalive = []

# Standalone function for QTimer.singleShot that doesn't rely on object reference
def _process_queue_events_standalone():
    """Standalone function to process queue events - can be called by QTimer.singleShot"""
    global _active_orchestrator_ref
    logger.critical("[STANDALONE-PROCESS] Callback executed - checking queue...")
    if _active_orchestrator_ref is not None:
        try:
            logger.critical(f"[STANDALONE-PROCESS] Calling _process_engine_events on orchestrator {hex(id(_active_orchestrator_ref))}")
            _active_orchestrator_ref._process_engine_events()
        except Exception as e:
            logger.critical(f"[STANDALONE-PROCESS] Failed to process events: {e}", exc_info=True)
    else:
        logger.critical("[STANDALONE-PROCESS] No active orchestrator reference - cannot process events")

# Thread-safe direct processing mechanism (RECOMMENDED FIX #1)
# This allows events to be processed directly from the engine thread without relying on Qt event loop
_processing_lock = threading.Lock()
_pending_processing = False
_last_processing_attempt_time = 0.0
PROCESSING_TIMEOUT_SECONDS = 0.5  # Reset flag if processing hasn't happened in 0.5 seconds

def _trigger_direct_processing():
    """
    Thread-safe mechanism to trigger immediate queue processing.
    Uses threading.Event to signal the Qt main thread, bypassing blocked event loop.
    """
    global _active_orchestrator_ref, _pending_processing, _last_processing_attempt_time
    from frontend.employee.control.shared_queue import THE_ONE_TRUE_QUEUE, QUEUE_SIGNAL
    import time
    
    with _processing_lock:
        current_time = time.time()
        
        # Reset flag if it's been stuck for too long (timeout mechanism)
        # This handles the case where QTimer.singleShot callback never executes
        if _pending_processing:
            time_since_last_attempt = current_time - _last_processing_attempt_time
            if time_since_last_attempt > PROCESSING_TIMEOUT_SECONDS:
                logger.critical(f"[DIRECT-PROCESS] Timeout detected ({time_since_last_attempt:.3f}s) - resetting flag and retrying")
                _pending_processing = False
            else:
                # Still pending, skip to avoid duplicate triggers
                logger.critical(f"[DIRECT-PROCESS] Processing already pending ({time_since_last_attempt:.3f}s ago) - skipping")
                return
        
        # Verify event is actually in queue before triggering
        try:
            qsize = THE_ONE_TRUE_QUEUE.qsize()
            if qsize == 0:
                logger.critical("[DIRECT-PROCESS] Queue is empty - no need to trigger processing")
                return
            
            logger.critical(f"[DIRECT-PROCESS] Triggering immediate processing - qsize={qsize}")
            _pending_processing = True
            _last_processing_attempt_time = current_time
            
            # Use QMetaObject.invokeMethod with Qt.QueuedConnection (thread-safe)
            # This queues the call even if event loop is blocked - it will execute when GIL is released
            if _active_orchestrator_ref is not None:
                try:
                    # Try direct invocation first (most reliable)
                    QMetaObject.invokeMethod(
                        _active_orchestrator_ref,
                        "_process_engine_events",
                        Qt.QueuedConnection  # Queued = async, safe from any thread, works even if event loop is blocked
                    )
                    logger.critical("[DIRECT-PROCESS] Scheduled via QMetaObject.invokeMethod (Qt.QueuedConnection)")
                    # Flag will be reset when _process_engine_events actually executes
                except Exception as e:
                    logger.critical(f"[DIRECT-PROCESS] QMetaObject failed: {e}, using QTimer.singleShot fallback")
                    # Fallback to QTimer.singleShot
                    try:
                        QTimer.singleShot(0, _process_queue_events_standalone)
                        logger.critical("[DIRECT-PROCESS] Scheduled via QTimer.singleShot fallback")
                        # Flag will be reset when _process_engine_events actually executes
                        # BUT: If callback never executes (event loop blocked), timeout will reset it
                    except Exception as e2:
                        logger.critical(f"[DIRECT-PROCESS] QTimer.singleShot also failed: {e2}")
                        # Reset flag on failure
                        _pending_processing = False
            else:
                logger.critical("[DIRECT-PROCESS] No active orchestrator reference")
                _pending_processing = False
        except Exception as e:
            logger.critical(f"[DIRECT-PROCESS] Error triggering processing: {e}", exc_info=True)
            _pending_processing = False

# Event sequence tracking for diagnostics
_event_sequence_counter = 0
_timer_tick_counter = 0

# ======================================================
# DATABASE WORKER THREAD
# ======================================================
# Dedicated thread for processing database events
# Uses queue.get(block=True) instead of QTimer polling
# This allows events to be processed even when CPU is 100% busy with YOLO
_db_worker_thread = None
_db_worker_stop_event = None

# CRITICAL FIX: Use a true singleton queue attached to sys module
# SIMPLIFIED ARCHITECTURE: No pending queue needed
# Worker thread now uploads directly, eliminating the need for a pending queue

def _database_worker_thread_func():
    """
    SIMPLIFIED ARCHITECTURE: Worker thread receives complete evidence packages and uploads directly.
    No dependencies on main thread, Qt event loop, or orchestrator state.
    
    This approach:
    1. Worker thread handles queue.get(block=True) - works even when CPU is busy
    2. Evidence is already captured (screenshot + webcam bytes) in the engine callback
    3. Worker thread converts bytes to QImage and uploads directly using EvidenceManager
    4. No pending queues, no timers, no main thread coordination needed
    """
    global _db_worker_stop_event
    import asyncio
    import queue
    import tempfile
    import os
    import io
    from frontend.employee.control.shared_queue import THE_ONE_TRUE_QUEUE
    from PyQt5.QtGui import QImage
    
    logger.critical("[DB-WORKER] Started in DIRECT UPLOAD mode (simplified architecture)")
    
    # Create event loop for this thread
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    try:
        while True:
            # Check if we should stop
            if _db_worker_stop_event and _db_worker_stop_event.is_set():
                logger.critical("[DB-WORKER] Stop signal received, shutting down")
                break
            
            try:
                # Wait for complete evidence package (blocking - uses 0% CPU while waiting)
                logger.critical("[DB-WORKER] Waiting for evidence package (blocking)...")
                event_type, evidence_package = THE_ONE_TRUE_QUEUE.get(block=True, timeout=1.0)
                logger.critical(f"[DB-WORKER] Received event: type={event_type}")
                
                if event_type == "phone_detected_with_evidence":
                    # Upload directly in this thread's event loop
                    try:
                        logger.critical("[DB-WORKER] Calling _upload_evidence_directly...")
                        upload_result = loop.run_until_complete(
                            _upload_evidence_directly(evidence_package)
                        )
                        logger.critical(f"[DB-WORKER] _upload_evidence_directly returned: {upload_result}, type={type(upload_result)}")
                        
                        if upload_result and upload_result.get("log_id"):
                            log_id = upload_result["log_id"]
                            metadata = upload_result.get("metadata", {})
                            logger.critical(f"[DB-WORKER] ✅ SUCCESS! Logged to DB: log_id={log_id}")
                            logger.critical(f"[DB-WORKER] Calling _signal_post_upload_actions with log_id={log_id}...")
                            
                            # Signal UI thread to handle post-upload actions (blur, notifications)
                            try:
                                _signal_post_upload_actions(log_id, metadata, evidence_package)
                                logger.critical(f"[DB-WORKER] ✅ _signal_post_upload_actions called successfully")
                            except Exception as signal_e:
                                logger.critical(f"[DB-WORKER] ❌ _signal_post_upload_actions failed: {signal_e}", exc_info=True)
                        else:
                            logger.error(f"[DB-WORKER] ❌ Upload returned None or invalid result: upload_result={upload_result}")
                    except Exception as e:
                        logger.critical(f"[DB-WORKER] Upload failed: {e}", exc_info=True)
                elif event_type in ("phone_detected", "phone_lost", "keyword_detected"):
                    # Legacy event types - log warning but don't crash
                    logger.warning(f"[DB-WORKER] Received legacy event type '{event_type}' - ignoring (expected 'phone_detected_with_evidence')")
                else:
                    logger.warning(f"[DB-WORKER] Unknown event type: {event_type}")
                    
            except queue.Empty:
                # Timeout - check stop event and continue
                continue
            except Exception as e:
                logger.critical(f"[DB-WORKER] Error processing event: {e}", exc_info=True)
                continue
                
    except Exception as e:
        logger.critical(f"[DB-WORKER] Fatal error in worker thread: {e}", exc_info=True)
    finally:
        loop.close()
        logger.critical("[DB-WORKER] Thread stopped")


def _signal_post_upload_actions(log_id: int, metadata: dict, evidence_package: dict):
    """
    Signal the UI thread to handle post-upload actions (blur, notifications).
    Called from worker thread after successful database upload.
    
    CRITICAL: Validates orchestrator is alive before attempting to signal.
    Uses triple-redundant lookup to find alive orchestrator instance.
    
    Args:
        log_id: Detection log ID from database
        metadata: Metadata dict with trigger_type, trigger_value, etc.
        evidence_package: Original evidence package (for window info if needed)
    """
    global _active_orchestrator_ref, _orchestrator_instance, _post_upload_queue
    
    # Pack all data into a single dict
    data_package = {
        "log_id": log_id,
        "metadata": metadata,
        "evidence_package": evidence_package
    }
    
    # Put data into queue (thread-safe)
    _post_upload_queue.put(data_package)
    logger.critical(f"[POST-UPLOAD] Data queued - log_id={log_id}, queue_size={_post_upload_queue.qsize()}")
    
    # CRITICAL FIX: Try multiple sources to find alive orchestrator
    target_orchestrator = None
    
    # Priority 1: Try _orchestrator_instance (global singleton)
    if _orchestrator_instance is not None:
        try:
            # Validate it's actually alive (accessing objectName will raise if deleted)
            if hasattr(_orchestrator_instance, 'objectName'):
                _ = _orchestrator_instance.objectName()  # This will raise if deleted
                target_orchestrator = _orchestrator_instance
                logger.critical(f"[POST-UPLOAD] ✅ Using singleton instance (validated alive)")
        except RuntimeError as e:
            logger.warning(f"[POST-UPLOAD] Singleton instance deleted: {e}")
            _orchestrator_instance = None  # Clear invalid reference
    
    # Priority 2: Try _active_orchestrator_ref (backup reference)
    if target_orchestrator is None and _active_orchestrator_ref is not None:
        try:
            if hasattr(_active_orchestrator_ref, 'objectName'):
                _ = _active_orchestrator_ref.objectName()  # Validate
                target_orchestrator = _active_orchestrator_ref
                logger.critical(f"[POST-UPLOAD] ✅ Using active ref (validated alive)")
        except RuntimeError as e:
            logger.warning(f"[POST-UPLOAD] Active ref deleted: {e}")
            _active_orchestrator_ref = None  # Clear invalid reference
    
    # Priority 3: Try QApplication._observo_orchestrator (Qt-managed reference)
    if target_orchestrator is None:
        try:
            from PyQt5.QtWidgets import QApplication
            app = QApplication.instance()
            if app:
                logger.critical(f"[POST-UPLOAD] QApplication found: {hex(id(app))}, has _observo_orchestrator: {hasattr(app, '_observo_orchestrator')}")
                
                # Try attribute
                if hasattr(app, '_observo_orchestrator'):
                    candidate = app._observo_orchestrator
                    logger.critical(f"[POST-UPLOAD] QApplication._observo_orchestrator = {candidate}")
                    if candidate is not None and hasattr(candidate, 'objectName'):
                        try:
                            _ = candidate.objectName()  # Validate
                            target_orchestrator = candidate
                            logger.critical(f"[POST-UPLOAD] ✅ Using app._observo_orchestrator")
                        except RuntimeError as e:
                            logger.warning(f"[POST-UPLOAD] app._observo_orchestrator deleted: {e}")
                
                # Try property
                if target_orchestrator is None:
                    candidate = app.property("observo_orchestrator")
                    if candidate is not None:
                        try:
                            _ = candidate.objectName()
                            target_orchestrator = candidate
                            logger.critical(f"[POST-UPLOAD] ✅ Using app.property('observo_orchestrator')")
                        except RuntimeError as e:
                            logger.warning(f"[POST-UPLOAD] app property orchestrator deleted: {e}")
            else:
                logger.critical(f"[POST-UPLOAD] ⚠️ QApplication.instance() returned None - app may be shutting down or not initialized")
                logger.critical(f"[POST-UPLOAD] ⚠️ This is CRITICAL - QApplication should always exist while Qt app is running")
        except Exception as e:
            logger.warning(f"[POST-UPLOAD] QApplication ref check failed: {e}", exc_info=True)
    
    # Priority 4: Try module keepalive list
    if target_orchestrator is None:
        try:
            import sys
            module = sys.modules[__name__]
            if hasattr(module, '_orchestrator_keepalive'):
                keepalive = module._orchestrator_keepalive
                logger.critical(f"[POST-UPLOAD] Checking keepalive list: {len(keepalive)} entries")
                
                for candidate in reversed(keepalive):  # Most recent first
                    try:
                        _ = candidate.objectName()
                        target_orchestrator = candidate
                        logger.critical("[POST-UPLOAD] ✅ Using keepalive list orchestrator")
                        break
                    except RuntimeError:
                        continue
        except Exception as e:
            logger.error(f"[POST-UPLOAD] Keepalive check failed: {e}")
    
    # If no orchestrator found, log failure but DON'T return - let fallback mechanism handle it
    if target_orchestrator is None:
        logger.critical("[POST-UPLOAD] ❌ CRITICAL: No alive orchestrator found!")
        logger.critical("[POST-UPLOAD] ❌ Data queued but cannot signal UI thread")
        logger.critical("[POST-UPLOAD] ⚠️ Data remains in queue - fallback mechanism in _process_engine_events will process it")
        # DON'T return - the fallback mechanism in _process_engine_events will catch this
        # The queue has the data, and the timer will process it on the next tick
        return  # Still return to avoid trying to signal with None
    
    # Signal UI thread using validated orchestrator
    from PyQt5.QtCore import QMetaObject, Qt, QTimer
    
    # Capture log_id for closure
    captured_log_id = log_id
    
    def safe_process_queue():
        """Safe wrapper that validates orchestrator before calling"""
        logger.critical(f"[POST-UPLOAD] 🔵 QTimer callback EXECUTED - log_id={captured_log_id}")
        
        # Re-validate orchestrator at execution time
        try:
            if hasattr(target_orchestrator, 'objectName'):
                _ = target_orchestrator.objectName()  # Will raise if deleted
        except RuntimeError as e:
            logger.error(f"[POST-UPLOAD] ❌ Orchestrator deleted before callback execution: {e}")
            return
        
        # Process the queue
        if hasattr(target_orchestrator, '_process_post_upload_queue'):
            logger.critical(f"[POST-UPLOAD] 🔵 Calling _process_post_upload_queue()...")
            target_orchestrator._process_post_upload_queue()
            logger.critical(f"[POST-UPLOAD] 🔵 Queue processed - log_id={captured_log_id}")
        else:
            logger.error("[POST-UPLOAD] ❌ Orchestrator has no _process_post_upload_queue method")
    
    # Try QMetaObject.invokeMethod first (most reliable)
    try:
        success = QMetaObject.invokeMethod(
            target_orchestrator,
            "_process_post_upload_queue",
            Qt.QueuedConnection
        )
        
        if success:
            logger.critical(f"[POST-UPLOAD] ✅ Signal queued via QMetaObject.invokeMethod - log_id={log_id}")
            return
        else:
            logger.warning(f"[POST-UPLOAD] QMetaObject.invokeMethod returned False - trying QTimer")
    except Exception as e:
        logger.error(f"[POST-UPLOAD] QMetaObject.invokeMethod failed: {e}")
    
    # Fallback: Use QTimer.singleShot
    try:
        QTimer.singleShot(0, safe_process_queue)
        logger.critical(f"[POST-UPLOAD] ✅ Signal queued via QTimer.singleShot - log_id={log_id}")
    except Exception as e:
        logger.error(f"[POST-UPLOAD] ❌ QTimer.singleShot also failed: {e}")
        logger.critical("[POST-UPLOAD] ❌ All signaling methods failed - data remains in queue")


async def _upload_evidence_directly(evidence_package):
    """
    Upload evidence package directly to database.
    Converts bytes to QImage, creates temp files, uploads to S3, creates DB log.
    
    Args:
        evidence_package: Dict containing:
            - screenshot_bytes: bytes (JPEG) or None
            - webcam_bytes: bytes (JPEG) or None
            - metadata: Dict with trigger_type, trigger_value, user_id, device_name, etc.
    
    Returns:
        dict: {
            "log_id": int (detection log ID if successful, None otherwise),
            "metadata": dict (original metadata for post-upload actions)
        }
    """
    import tempfile
    import os
    import io
    from PyQt5.QtGui import QImage
    from frontend.employee.control.evidence_manager import EvidenceManager
    
    screenshot_bytes = evidence_package.get("screenshot_bytes")
    webcam_bytes = evidence_package.get("webcam_bytes")
    metadata = evidence_package.get("metadata", {})
    
    logger.critical(f"[DB-UPLOAD] Starting upload - screenshot={screenshot_bytes is not None}, webcam={webcam_bytes is not None}")
    
    # Convert bytes to QImage
    screenshot_qimage = None
    webcam_qimage = None
    
    try:
        # Convert screenshot bytes to QImage
        if screenshot_bytes:
            screenshot_qimage = QImage.fromData(screenshot_bytes, "JPEG")
            if screenshot_qimage.isNull():
                logger.error("[DB-UPLOAD] Failed to convert screenshot bytes to QImage")
                screenshot_qimage = None
            else:
                logger.critical(f"[DB-UPLOAD] Screenshot QImage created: {screenshot_qimage.width()}x{screenshot_qimage.height()}")
        
        # Convert webcam bytes to QImage
        if webcam_bytes:
            webcam_qimage = QImage.fromData(webcam_bytes, "JPEG")
            if webcam_qimage.isNull():
                logger.error("[DB-UPLOAD] Failed to convert webcam bytes to QImage")
                webcam_qimage = None
            else:
                logger.critical(f"[DB-UPLOAD] Webcam QImage created: {webcam_qimage.width()}x{webcam_qimage.height()}")
        
        # Validate we have at least a screenshot
        if screenshot_qimage is None:
            logger.error("[DB-UPLOAD] No valid screenshot - cannot create detection log")
            return None
        
        # Build asset_metadata for EvidenceManager
        asset_metadata = {
            "hash_id": metadata.get("hash_id"),
            "asset_name": metadata.get("trigger_value", "Unknown"),
            "trigger_type": metadata.get("trigger_type", "MONITORING LIST"),
            "confidence_score": metadata.get("confidence_score", 0.95),
            "user_id": metadata.get("user_id"),  # Removed fallback - should come from session
            "device_name": metadata.get("device_name", "Unknown")
        }
        
        logger.critical(f"[DB-UPLOAD] Asset metadata: {asset_metadata}")
        
        # Create EvidenceManager and upload
        # Note: EvidenceManager is a QObject but we can create it without parent
        # It doesn't need Qt event loop for async operations
        evidence_mgr = EvidenceManager(parent=None)
        
        log_id = await evidence_mgr.save_detection_event(
            webcam_frame=webcam_qimage,  # May be None
            screenshot=screenshot_qimage,
            asset_metadata=asset_metadata
        )
        
        logger.critical(f"[DB-UPLOAD] save_detection_event returned log_id={log_id}, type={type(log_id)}")
        
        if log_id is None:
            logger.error("[DB-UPLOAD] save_detection_event returned None - cannot proceed with post-upload actions")
            return None
        
        # Return both log_id and metadata for post-upload actions
        result = {
            "log_id": log_id,
            "metadata": metadata
        }
        logger.critical(f"[DB-UPLOAD] Returning result: {result}")
        return result
        
    except Exception as e:
        logger.critical(f"[DB-UPLOAD] Error uploading evidence: {e}", exc_info=True)
        return None

def get_monitoring_orchestrator(*args, **kwargs):
    """
    Safely returns the global Orchestrator instance.
    If the instance does not exist, create it.
    """
    global _orchestrator_instance
    if _orchestrator_instance is not None:
        return _orchestrator_instance

    # Create the singleton instance
    instance = MonitoringOrchestrator(*args, **kwargs)
    return instance


# ======================================================
# SYNC WRAPPER FOR ASYNC CONTEXTS
# ======================================================
async def run_sync(func, *args, **kwargs):
    """
    Run a synchronous function in an executor to avoid blocking the event loop.
    Used to call sync API methods from async contexts (QEventLoop/qasync).
    
    Args:
        func: Synchronous function to execute
        *args: Positional arguments for func
        **kwargs: Keyword arguments for func
    
    Returns:
        Result of func(*args, **kwargs)
    """
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, lambda: func(*args, **kwargs))


# ======================================================
# MONITORING AGENT IMPORT
# ======================================================
from frontend.employee.control.monitoring_agent import MonitoringAgent
from frontend.employee.engine.core import PythonMonitoringEngine


# NotificationManager is imported from notification_manager module
from frontend.employee.control.notification_manager import get_notification_manager
from frontend.employee.control.blur_manager import get_blur_manager
from frontend.employee.control.false_positive_manager import get_false_positive_manager


# ======================================================
# MONITORING ORCHESTRATOR
# ======================================================

class MonitoringOrchestrator(QObject):
    """
    Orchestrates monitoring flow: OCR → YOLO → OCR based on triggers.
    
    Responsibilities:
    - Manage background loop (300-500ms intervals)
    - Check session readiness
    - Handle OCR keyword triggers
    - Handle monitored app/document triggers
    - Start/stop monitoring engines
    - Load configuration from backend
    - Track monitoring state
    """
    
    def __new__(cls, *args, **kwargs):
        """
        SAFE SINGLETON IMPLEMENTATION (S1):
        - Ensures only ONE instance ever exists.
        - If someone calls MonitoringOrchestrator() directly,
          silently return the existing instance.
        """
        global _orchestrator_instance

        # If instance already exists → redirect silently
        if _orchestrator_instance is not None:
            logger.critical(f"[SINGLETON] Returning existing orchestrator instance id={hex(id(_orchestrator_instance))}")
            return _orchestrator_instance

        # Otherwise create new instance
        instance = super(MonitoringOrchestrator, cls).__new__(cls)
        
        # =====================================================
        # NOTE: Queue is now module-level (THE_ONE_TRUE_QUEUE) to prevent
        # instance mismatch bugs. No need to create instance queue.
        # =====================================================
        logger.critical(f"[SINGLETON] Created NEW orchestrator instance id={hex(id(instance))}, using THE_ONE_TRUE_QUEUE id={hex(id(THE_ONE_TRUE_QUEUE))}")
        
        _orchestrator_instance = instance
        global _active_orchestrator_ref, _orchestrator_keepalive
        _active_orchestrator_ref = instance
        
        # LAYER 2: Keep instance alive - prevent Python garbage collection
        # Store in module's keepalive list (persists across imports)
        import sys
        module = sys.modules[__name__]
        if not hasattr(module, '_orchestrator_keepalive'):
            module._orchestrator_keepalive = []
        module._orchestrator_keepalive.append(instance)
        logger.critical(f"[KEEPALIVE] Added instance to keepalive list - count={len(module._orchestrator_keepalive)}")
        
        logger.critical(f"[GLOBAL-REF] Updated _active_orchestrator_ref to {hex(id(instance))}")
        
        # Ensure the instance is not deleted by Qt parent-child relationship
        # Set parent to None to prevent automatic deletion
        # This ensures the orchestrator lives as long as the application
        if hasattr(instance, 'setParent'):
            # Don't set parent to None if it's already set - this could break existing relationships
            # Instead, we'll rely on the singleton pattern and reference tracking
            pass
        
        # FIX: Validate reference is not None before logging
        if _active_orchestrator_ref is not None:
            logger.critical(f"[GLOBAL-REF] Reference validated - orchestrator is active")
        else:
            logger.critical(f"[GLOBAL-REF] WARNING: Reference is None after creation!")
        
        return instance
    
    def __init__(self, *args, **kwargs):
        # Always call QObject initializer
        super().__init__(parent=None)

        # If already initialized, BAIL OUT.
        if getattr(self, "_initialized", False):
            logger.critical(f"[FIX] Singleton already exists. Using THE_ONE_TRUE_QUEUE id={hex(id(THE_ONE_TRUE_QUEUE))}")
            return

        self._initialized = True
        logger.critical(f"[FIX] First-time Init. Using THE_ONE_TRUE_QUEUE id={hex(id(THE_ONE_TRUE_QUEUE))}")

        # Extract parameters for backward compatibility
        parent = kwargs.get('parent', None)
        tray_icon = kwargs.get('tray_icon', None)
        print("ORCHESTRATOR FILE LOADED FROM:", __file__)

        logger.critical(
            "[LIFETIME] MonitoringOrchestrator.__init__ id=%s parent=%r",
            hex(id(self)), self.parent(),
        )
        
        # Log who's trying to parent us (if parent was provided)
        if parent is not None:
            import traceback
            logger.critical(
                "[PARENT WARNING] Orchestrator got parent=%s but was forced to None\nStack:\n%s",
                parent, "".join(traceback.format_stack())
            )
        
        # REMOVE DESTRUCTION WATCHER – Qt destroys this object during event-loop cleanup
        # self.destroyed.connect(self._on_qt_destroyed)
        
        # Detection lock protection - prevent deletion during active detections
        import threading
        self._detection_in_progress_lock = threading.Lock()
        self._active_detections = 0
        logger.critical("[LIFETIME-PROTECT] Detection lock initialized")
        
        # LAYER 1: Prevent deletion at creation - block ALL deletion methods
        # Check for active detections before blocking
        def _block_delete(*args, **kwargs):
            import traceback
            # Check for active detections before blocking
            if hasattr(self, '_detection_in_progress_lock') and hasattr(self, '_active_detections'):
                with self._detection_in_progress_lock:
                    if self._active_detections > 0:
                        logger.critical(f"[DELETION-BLOCKED] Deletion blocked - {self._active_detections} active detection(s)")
                        logger.critical("[DELETION-BLOCKED] Stack:\n%s", "".join(traceback.format_stack()))
                        return  # Block deletion
            logger.critical("[LIFETIME-PROTECT] deleteLater() intercepted — orchestrator cannot be deleted")
            logger.critical("[LIFETIME-PROTECT] Stack trace:\n%s", "".join(traceback.format_stack()))
        
        def _block_manual_delete(*args, **kwargs):
            import traceback
            # Check for active detections before blocking
            if hasattr(self, '_detection_in_progress_lock') and hasattr(self, '_active_detections'):
                with self._detection_in_progress_lock:
                    if self._active_detections > 0:
                        logger.critical(f"[DELETION-BLOCKED] Manual delete() blocked - {self._active_detections} active detection(s)")
                        logger.critical("[DELETION-BLOCKED] Stack:\n%s", "".join(traceback.format_stack()))
                        return  # Block deletion
            logger.critical("[LIFETIME-PROTECT] Manual delete() intercepted — orchestrator cannot be deleted")
            logger.critical("[LIFETIME-PROTECT] Stack trace:\n%s", "".join(traceback.format_stack()))
        
        self.deleteLater = _block_delete
        self.delete = _block_manual_delete
        
        # LAYER 2: Keep instance alive - prevent Python garbage collection
        # Store in module's keepalive list (persists across imports)
        import sys
        module = sys.modules[__name__]
        if not hasattr(module, '_orchestrator_keepalive'):
            module._orchestrator_keepalive = []
        module._orchestrator_keepalive.append(self)
        logger.critical(f"[KEEPALIVE] Added instance to keepalive list - count={len(module._orchestrator_keepalive)}")
        
        # LAYER 3: Store in global reference dict (survives parent deletion)
        global _orchestrator_instance, _active_orchestrator_ref
        _orchestrator_instance = self
        _active_orchestrator_ref = self
        logger.critical(f"[LIFETIME-PROTECT] Global references updated - singleton={hex(id(_orchestrator_instance))}")
        
        # LAYER 4: Force parent to None to prevent Qt parent-child deletion cascade
        self.setParent(None)
        logger.critical("[LIFETIME-PROTECT] Parent forced to None - Qt cannot delete this object")
        
        # LAYER 5: Add to QApplication's top-level widget list (Qt keeps it alive)
        try:
            from PyQt5.QtWidgets import QApplication
            app = QApplication.instance()
            if app:
                # Store reference in QApplication to prevent deletion
                # Always update (in case orchestrator was recreated)
                app._observo_orchestrator = self
                logger.critical(f"[LIFETIME-PROTECT] Stored in QApplication - Qt will keep alive (ref={hex(id(self))})")
                
                # Also store in app's property map (Qt-managed)
                app.setProperty("observo_orchestrator", self)
                logger.critical("[LIFETIME-PROTECT] Stored in QApplication property map")
            else:
                logger.error("[LIFETIME-PROTECT] ⚠️ QApplication.instance() is None - this is a problem!")
        except Exception as e:
            logger.warning(f"[LIFETIME-PROTECT] Could not store in QApplication: {e}")
        
        # LAYER 6: Add finalizer to detect deletion attempts
        import weakref
        def _deletion_detected(ref):
            logger.critical("[LIFETIME-PROTECT] ⚠️ DELETION DETECTED - Orchestrator being garbage collected!")
            import traceback
            traceback.print_stack()
        
        self._weakref = weakref.ref(self, _deletion_detected)
        logger.critical("[LIFETIME-PROTECT] Finalizer installed - will detect garbage collection")
        
        log_qobject_thread("MonitoringOrchestrator.__init__", self)
        
        # Tray icon (read-only status display)
        self.tray_icon = tray_icon
        
        # Session manager
        self.session_manager = get_session_manager()
        
        # Window tracker
        self.window_tracker = WindowTracker()
        
        # Excluded assets (hash_id set for fast lookup)
        self.excluded_hashes: Set[str] = set()
        
        # Monitoring agent (with exclusion support)
        # IMPORTANT: parent=None to prevent parent-driven cleanup affecting YOLO thread
        self.monitoring_agent = MonitoringAgent(excluded_hashes=self.excluded_hashes, parent=None)
        
        # Pure-Python monitoring engine (no Qt dependencies)
        # CPU-SAFE NOTE: For CPU-only laptops, use YOLOv8n (nano) model (yolov8n.pt) instead of large models.
        # Large models (yolov8l.pt) can cause 9-second freezes on CPU-only systems.
        # The "best.pt" file should be a nano model for optimal CPU performance.
        # Get model path (handles both development and PyInstaller bundled EXE)
        from frontend.employee.control.monitoring_agent import get_yolo_model_path
        model_path = get_yolo_model_path()
        logger.info(f"[MonitoringOrchestrator] Using YOLO model at: {model_path}")
        self.engine = PythonMonitoringEngine(
            model_path=model_path,
            webcam_index=0
        )
        logger.critical("[LIFETIME] PythonMonitoringEngine created")
        
        # --------------------------------------------------
        # Engine → Qt bridge via Python Queue
        # --------------------------------------------------
        from PyQt5.QtCore import QTimer

        # Using THE_ONE_TRUE_QUEUE - no instance queue needed
        logger.critical(f"[FIX] First-time Init. Using THE_ONE_TRUE_QUEUE ID: {hex(id(THE_ONE_TRUE_QUEUE))}")

        # Timer on Qt main thread to drain the queue
        # NOTE: Timer is created here but started in start() method to ensure Qt event loop is running
        self.engine_queue_timer: QTimer = QTimer(self)
        self.engine_queue_timer.setInterval(50)  # 20 FPS max for event processing
        self.engine_queue_timer.timeout.connect(self._process_engine_events)
        # Timer will be started in start() method after Qt event loop is active

        # Helper to safely enqueue events from the engine thread
        def _enqueue_engine_event(event_type: str, event: object) -> None:
            global _event_sequence_counter
            from frontend.employee.control.shared_queue import THE_ONE_TRUE_QUEUE, QUEUE_SIGNAL
            import time
            
            _event_sequence_counter += 1
            seq = _event_sequence_counter
            timestamp = time.time()
            
            # === CRITICAL: Use THE_ONE_TRUE_QUEUE directly - no intermediate variables ===
            queue_id = hex(id(THE_ONE_TRUE_QUEUE))
            
            # === EXPLICIT ID LOGGING (Detector Side) ===
            logger.critical(f"ENQUEUEING to THE_ONE_TRUE_QUEUE ID: {queue_id}")
            
            # === L4 INSTANCE TRACKING START ===
            logger.critical(
                f"[L4-ENQUEUE] SEQ={seq}, @ T={timestamp:.3f}, orch_id={hex(id(self))}, "
                f"queue_id={queue_id}, "
                f"event_type={event_type}, event={event}"
            )
            logger.critical(f"[L4-ENQUEUE] Using THE_ONE_TRUE_QUEUE id={queue_id} to enqueue event")
            # === L4 INSTANCE TRACKING END ===
            try:
                qsize_before = THE_ONE_TRUE_QUEUE.qsize()
                THE_ONE_TRUE_QUEUE.put((event_type, event))
                qsize_after = THE_ONE_TRUE_QUEUE.qsize()
                logger.debug(f"[EngineQueue] Enqueued {event_type}, queue size: {qsize_after}")
                
                # Double-check queue state after put() to verify event is actually there
                verify_qsize = THE_ONE_TRUE_QUEUE.qsize()
                if verify_qsize != qsize_after:
                    logger.warning(f"[EngineQueue] Queue size mismatch: expected {qsize_after}, got {verify_qsize}")
                
                # 🔔 RING THE BELL - Set the signal to wake up the consumer thread
                QUEUE_SIGNAL.set()
                
                # Trigger direct processing if available
                try:
                    _trigger_direct_processing()
                except Exception:
                    # Fallback: Try QMetaObject.invokeMethod
                    try:
                        global _active_orchestrator_ref
                        if _active_orchestrator_ref is not None:
                            QMetaObject.invokeMethod(
                                _active_orchestrator_ref,
                                "_process_engine_events",
                                Qt.QueuedConnection
                            )
                    except Exception:
                        pass  # Timer will handle it
                
                # NOTE: Timer check removed from here because:
                # 1. This function runs from engine thread, Qt objects may not be accessible
                # 2. Timer status is checked in _process_engine_events (Qt main thread)
                # 3. The exception was preventing proper event enqueueing
            except Exception:
                logger.exception(
                    "[EngineQueue] error while queuing %s event SEQ=%d", event_type, seq
                )

        # Register engine callbacks that push into the queue
        def phone_detected_handler(event):
            """
            SIMPLIFIED ARCHITECTURE: Capture evidence immediately in engine thread.
            This eliminates the need for main thread coordination and pending queues.
            """
            from frontend.employee.control.shared_queue import THE_ONE_TRUE_QUEUE
            import time
            import socket
            import io
            import cv2
            import numpy as np
            
            logger.debug("[BRIDGE] Phone detected - capturing evidence")
            
            # 1. Capture screenshot using pyautogui or PIL (works from any thread)
            screenshot_bytes = None
            try:
                # Try pyautogui first (most reliable)
                try:
                    import pyautogui
                    screenshot_pil = pyautogui.screenshot()  # Returns PIL Image
                except ImportError:
                    # Fallback to PIL/Pillow ImageGrab (also works from any thread)
                    from PIL import ImageGrab
                    screenshot_pil = ImageGrab.grab()  # Returns PIL Image
                    logger.info("[BRIDGE] Using PIL ImageGrab as fallback for screenshot")
                
                # Convert PIL to bytes (JPEG format)
                buffer = io.BytesIO()
                screenshot_pil.save(buffer, format='JPEG', quality=70)
                screenshot_bytes = buffer.getvalue()
                logger.debug(f"[BRIDGE] Screenshot captured: {len(screenshot_bytes)} bytes")
            except ImportError:
                logger.error("[BRIDGE] Neither pyautogui nor PIL available - screenshot will be None. Install: pip install pyautogui")
            except Exception as e:
                logger.error(f"[BRIDGE] Screenshot capture failed: {e}", exc_info=True)
            
            # 2. Encode webcam frame to JPEG bytes (already have numpy array from event)
            webcam_bytes = None
            if event.webcam_frame is not None:
                try:
                    # event.webcam_frame is numpy array (BGR format from OpenCV)
                    # Encode to JPEG
                    success, buffer = cv2.imencode('.jpg', event.webcam_frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
                    if success:
                        webcam_bytes = buffer.tobytes()
                        logger.debug(f"[BRIDGE] Webcam frame encoded: {len(webcam_bytes)} bytes")
                    else:
                        logger.error("[BRIDGE] Failed to encode webcam frame to JPEG")
                except Exception as e:
                    logger.error(f"[BRIDGE] Webcam encoding failed: {e}", exc_info=True)
            else:
                logger.warning("[BRIDGE] No webcam_frame in event")
            
            # 3. Collect metadata from orchestrator (if available)
            global _active_orchestrator_ref
            metadata = {
                "trigger_type": event.trigger_type.value if hasattr(event.trigger_type, 'value') else str(event.trigger_type),
                "trigger_value": event.trigger_value,
                "user_id": None,  # Should be set from session manager - no fallback
                "device_name": socket.gethostname(),
                "confidence_score": 0.95,  # Default - could be extracted from event if available
                "timestamp": time.time(),
                "hash_id": None,  # Will be set if orchestrator has active asset
            }
            
            # Try to get more accurate metadata from orchestrator
            if _active_orchestrator_ref is not None:
                try:
                    # Get trigger info from orchestrator
                    if hasattr(_active_orchestrator_ref, 'current_trigger_type'):
                        trigger_type_raw = _active_orchestrator_ref.current_trigger_type or metadata["trigger_type"]
                        # Normalize trigger_type for backend: convert "MONITORED_APP"/"MONITORED_DOC" to "MONITORING LIST"
                        if trigger_type_raw in ["MONITORED_APP", "MONITORED_DOC"]:
                            metadata["trigger_type"] = "MONITORING LIST"
                        elif trigger_type_raw == "OCR_KEYWORD":
                            metadata["trigger_type"] = "OCR"
                        else:
                            metadata["trigger_type"] = trigger_type_raw
                    if hasattr(_active_orchestrator_ref, 'current_trigger_value'):
                        metadata["trigger_value"] = _active_orchestrator_ref.current_trigger_value or metadata["trigger_value"]
                    
                    # Get user_id from session manager
                    if hasattr(_active_orchestrator_ref, 'session_manager'):
                        try:
                            profile = _active_orchestrator_ref.session_manager.get_employee_profile()
                            if profile and profile.get("user_id"):
                                metadata["user_id"] = profile.get("user_id")
                                metadata["device_name"] = profile.get("device_name", socket.gethostname())
                            else:
                                logger.error(
                                    "[BRIDGE] CRITICAL: Cannot get user_id from profile! "
                                    f"Profile: {profile}. This will cause detection log to fail."
                                )
                                # Don't set fallback - let it fail so we can see the issue
                        except Exception as e:
                            logger.error(f"[BRIDGE] Exception getting user profile: {e}", exc_info=True)
                    
                    # Get hash_id if monitoring active asset
                    if hasattr(_active_orchestrator_ref, 'active_asset') and _active_orchestrator_ref.active_asset:
                        metadata["hash_id"] = _active_orchestrator_ref.active_asset.get("hash_id")
                except Exception as e:
                    logger.warning(f"[BRIDGE] Failed to get metadata from orchestrator: {e}")
            
            # 4. Show detection notification IMMEDIATELY (before upload)
            # This gives instant feedback to the user
            # CRITICAL: Must be called from main GUI thread, not engine thread
            try:
                # _active_orchestrator_ref is already declared as global above
                if _active_orchestrator_ref is not None:
                    try:
                        # Validate orchestrator is alive
                        if hasattr(_active_orchestrator_ref, 'notification_manager'):
                            trigger_type_str = metadata.get("trigger_type", "MONITORING LIST")
                            trigger_value_str = metadata.get("trigger_value", "Unknown")
                            
                            # CRITICAL: Show notification immediately using correct Q_ARG format
                            from PyQt5.QtCore import QMetaObject, Qt, QThread, Q_ARG
                            from PyQt5.QtWidgets import QApplication
                            
                            # Check if we're on the main thread
                            app = QApplication.instance()
                            is_main_thread = app and QThread.currentThread() == app.thread()
                            
                            if is_main_thread:
                                # Direct call if on main thread (fastest)
                                try:
                                    _active_orchestrator_ref.notification_manager.show_phone_detected(trigger_type_str, trigger_value_str)
                                    logger.info(f"[BRIDGE] ✅ Notification shown directly (main thread) - trigger={trigger_type_str}, value={trigger_value_str}")
                                except Exception as direct_e:
                                    logger.error(f"[BRIDGE] Direct call failed: {direct_e}", exc_info=True)
                            else:
                                # Cross-thread: Use QMetaObject with Q_ARG for string arguments
                                try:
                                    success = QMetaObject.invokeMethod(
                                        _active_orchestrator_ref.notification_manager,
                                        "show_phone_detected",
                                        Qt.QueuedConnection,  # Queued = async, safe from any thread
                                        Q_ARG(str, trigger_type_str),
                                        Q_ARG(str, trigger_value_str)
                                    )
                                    if success:
                                        logger.info(f"[BRIDGE] ✅ Notification queued (cross-thread) - trigger={trigger_type_str}, value={trigger_value_str}")
                                    else:
                                        raise Exception("QMetaObject.invokeMethod returned False")
                                except Exception as invoke_e:
                                    # Fallback: Use QTimer with immediate execution
                                    from PyQt5.QtCore import QTimer
                                    QTimer.singleShot(0, lambda t=trigger_type_str, v=trigger_value_str: _active_orchestrator_ref.notification_manager.show_phone_detected(t, v))
                                    logger.warning(f"[BRIDGE] QMetaObject failed, using QTimer fallback: {invoke_e}")
                    except RuntimeError as e:
                        logger.warning(f"[BRIDGE] Orchestrator deleted - cannot show immediate notification: {e}")
                    except Exception as notif_e:
                        logger.error(f"[BRIDGE] Failed to show immediate notification: {notif_e}", exc_info=True)
            except Exception as e:
                logger.error(f"[BRIDGE] Error showing immediate notification: {e}", exc_info=True)
            
            # 5. Create complete evidence package
            evidence_package = {
                "event_type": "phone_detected",
                "screenshot_bytes": screenshot_bytes,
                "webcam_bytes": webcam_bytes,
                "metadata": metadata
            }
            
            # 6. Queue the complete evidence package (worker thread will upload directly)
            THE_ONE_TRUE_QUEUE.put(("phone_detected_with_evidence", evidence_package))
            logger.debug(f"[BRIDGE] Evidence package queued - screenshot={screenshot_bytes is not None}, webcam={webcam_bytes is not None}")
        
        self.engine.on_phone_detected(phone_detected_handler)
        
        def phone_lost_handler(event):
            from frontend.employee.control.shared_queue import THE_ONE_TRUE_QUEUE
            logger.debug(f"[BRIDGE] Phone lost event: {event}")
            _enqueue_engine_event("phone_lost", event)
        
        self.engine.on_phone_lost(phone_lost_handler)
        
        def ocr_keyword_handler(event):
            from frontend.employee.control.shared_queue import THE_ONE_TRUE_QUEUE
            logger.debug(f"[BRIDGE] OCR keyword event: {event}")
            _enqueue_engine_event("keyword_detected", event)
        
        self.engine.on_ocr_keyword(ocr_keyword_handler)

        logger.critical("[LIFETIME] Engine callbacks registered via Python Queue bridge")
        
        # Notification manager (real implementation)
        from frontend.employee.control.notification_manager import get_notification_manager
        self.notification_manager = get_notification_manager(parent=parent)
        
        # Blur manager
        self.blur_manager = get_blur_manager(parent=parent)
        
        # False positive manager - DISABLED (FP bypass mode)
        # self.fp_manager = get_false_positive_manager(parent=parent)
        # FalsePositiveManager signal wiring - DISABLED
        # self.monitoring_agent.request_false_positive_dialog.connect(
        #     self.fp_manager.open_yolo_or_ocr_fp_dialog
        # )
        # self.fp_manager.fp_result_ready.connect(self._on_fp_result_ready)
        
        # Request batcher (for non-critical API calls)
        from frontend.employee.control.request_batcher import get_request_batcher
        self.request_batcher = get_request_batcher(parent=parent)
        
        # State tracking
        self.ocr_running = False
        self.yolo_running = False
        self.monitoring_active = False
        self.current_trigger_type: Optional[str] = None
        self.current_trigger_value: Optional[str] = None
        self.current_asset: Optional[Dict] = None  # Store full asset metadata (includes blur_enabled)
        self._last_status = None
        
        # Grace counter for trigger-end detection
        self._trigger_grace_counter = 0
        
        # Detection cooldown to prevent spam
        self.last_detection_time = 0
        self.detection_cooldown_seconds = 10  # 10 second cooldown between detections

        # Grace period before considering a trigger "ended"
        # This prevents brief focus changes (e.g. popup, webcam init)
        # from immediately cancelling monitoring.
        self.trigger_end_grace_seconds: float = 2.0
        self._trigger_inactive_since: Optional[float] = None
        
        # Configuration (loaded from backend)
        self.ocr_keywords: List[Dict] = []
        self.monitored_apps: List[Dict] = []
        self.monitored_docs: List[Dict] = []
        
        # Background loop
        self.loop_timer: Optional[QTimer] = None
        self.loop_running = False
        self.loop_interval = 400  # 400ms (between 300-500ms) - default, can be overridden by settings
        
        # Countdown state for monitoring start
        self.countdown_remaining = 0
        self.countdown_timer: Optional[QTimer] = None
        self.countdown_seconds = 3  # Default countdown duration - can be overridden by settings
        self._pending_trigger_type: Optional[str] = None
        self._pending_trigger_value: Optional[str] = None
        
        # Prevent repeated triggering
        self.last_trigger_time = 0
        self.trigger_cooldown = 2.0  # 2 seconds cooldown between triggers - default, can be overridden by settings
        
        # Settings refresh timer (5 minutes = 300000ms)
        self.settings_refresh_timer: Optional[QTimer] = None
        self.settings_refresh_interval_ms = 300000  # 5 minutes
        self.current_settings: Dict = {}  # Cache of current settings
        
        # Offline queue retry timer (1 minute = 60000ms)
        self.queue_retry_timer: Optional[QTimer] = None
        self.queue_retry_interval_ms = 60000  # 1 minute
        
        # SIMPLIFIED ARCHITECTURE: No pending queue timer needed
        # Worker thread now uploads directly, eliminating the need for main thread coordination
        
        # YOLO inference timer (managed in Qt main thread)
        # Force YOLO timer into main Qt thread to avoid thread mismatch
        from PyQt5.QtCore import Qt
        # YOLO timer removed - YOLOWorker now manages its own timer in dedicated thread
        # self.yolo_timer = QTimer()
        # self.yolo_timer.setTimerType(Qt.PreciseTimer)
        # self.yolo_timer.setInterval(1000)  # Default 1 second, updated dynamically
        # self.yolo_timer.timeout.connect(self._on_yolo_timer)
        
        # [DISABLED] Thread fix block - YOLO timer now managed by worker thread
        # try:
        #     from PyQt5.QtWidgets import QApplication
        #     main_thread = QApplication.instance().thread()
        #     if main_thread is not None:
        #         # YOLO timer removed - worker manages its own timer
        #         # self.yolo_timer.moveToThread(main_thread)
        #         logger.info(f"[ThreadFix] YOLO timer moved to main thread: {main_thread}")
        # except Exception as e:
        #     logger.error(f"[ThreadFix] Failed to move YOLO timer: {e}")
    
    def _connect_monitoring_agent_callbacks(self):
        """
        Connect MonitoringAgent → Orchestrator callbacks.

        MonitoringAgent now produces:
        - on_phone_detected(detection_data: dict)
        - on_phone_lost()
        - on_keyword_detected(keyword_text, keyword_id, screenshot)
        """

        self.monitoring_agent.on_phone_detected = self._handle_phone_detected
        self.monitoring_agent.on_phone_lost = self._handle_phone_lost
        self.monitoring_agent.on_keyword_detected = self._handle_ocr_keyword_detected

        logger.info("[ORCH] MonitoringAgent callbacks wired: phone_detected, phone_lost, keyword_detected")
        logger.info(f"[ORCH] OCR keyword callback set: {self.monitoring_agent.on_keyword_detected is not None}, type: {type(self.monitoring_agent.on_keyword_detected)}")
    
    # SIMPLIFIED ARCHITECTURE: _process_pending_db_events() removed
    # Worker thread now uploads directly, eliminating the need for this method
    
    def _process_engine_events(self):
        """
        Drain events coming from the PythonMonitoringEngine.

        This is called on the Qt main thread by engine_queue_timer,
        so it's always safe to call Qt code and our handler methods here.
        
        NOTE: SIMPLIFIED ARCHITECTURE - This method now only processes legacy events.
        The primary event processor is the database worker thread, which:
        1. Receives complete evidence packages (screenshot + webcam bytes) from engine callback
        2. Uploads directly to database without main thread coordination
        3. No pending queues, no timers, no Qt dependencies
        
        Uses QUEUE_SIGNAL (threading.Event) as a memory barrier to reliably
        detect when events are available, bypassing unreliable qsize() checks.
        """
        global _timer_tick_counter
        from frontend.employee.control.shared_queue import THE_ONE_TRUE_QUEUE, QUEUE_SIGNAL
        import time
        
        # Timer heartbeat - only log if timer is inactive (error condition)
        if hasattr(self, "engine_queue_timer") and self.engine_queue_timer:
            timer_active = self.engine_queue_timer.isActive()
            if not timer_active:
                logger.error("[TIMER-STATUS] CRITICAL: Timer is INACTIVE - events will NOT be processed!")
        else:
            logger.error("[TIMER-STATUS] CRITICAL: engine_queue_timer not found!")

        _timer_tick_counter += 1
        tick_num = _timer_tick_counter

        # === MEMORY BARRIER CHECK: Use signal instead of unreliable qsize() ===
        # TEMPORARILY DISABLED: Force queue check every tick to bypass signal issues
        # The signal check was preventing events from being processed when the signal
        # wasn't properly set. By checking the queue every time, we ensure no events
        # are missed, even if the signal mechanism fails.
        # if not QUEUE_SIGNAL.is_set():
        #     logger.critical("[L3] Signal NOT set - no events available, skipping queue check")
        #     return
        
        # Check queue for events (signal may not be set properly)
        queue_id = hex(id(THE_ONE_TRUE_QUEUE))

        processed = 0

        # RECOMMENDED FIX #1: Reset processing flag when we start processing
        # This allows the direct processing mechanism to trigger again if needed
        global _pending_processing
        with _processing_lock:
            _pending_processing = False

        # DRAIN THE ENTIRE QUEUE - Be aggressive about finding events
        # This forces the Orchestrator to find the "hidden" detection even if
        # there's thread starvation from the CPU-heavy YOLO engine
        # NOTE: We use while True + get_nowait() instead of empty() check because
        # queue.empty() is unreliable in multi-threaded environments
        try:
            while True:
                try:
                    event_type, event = THE_ONE_TRUE_QUEUE.get_nowait()
                    logger.debug(f"[EngineQueue] Dequeued event: type={event_type}, tick={tick_num}")
                except queue.Empty:
                    break
                except Exception as e:
                    logger.error(f"[EngineQueue] Exception during dequeue: {e}", exc_info=True)
                    break

                processed += 1

                if event_type == "phone_detected":
                    logger.debug("[EngineQueue] dispatch phone_detected event: %s", event)
                    self._handle_phone_detected_event(event)
                elif event_type == "phone_lost":
                    logger.debug("[EngineQueue] dispatch phone_lost event: %s", event)
                    self._handle_phone_lost_event(event)
                elif event_type == "keyword_detected":
                    logger.debug("[EngineQueue] dispatch keyword_detected event: %s", event)
                    self._handle_ocr_keyword_event(event)
                else:
                    logger.warning("[EngineQueue] Unknown event type from engine: %s", event_type)

        except Exception:
            # If ANYTHING goes wrong, we want the stacktrace in the log
            logger.exception("[EngineQueue] Error while processing engine events")
        finally:
            # Reset the doorbell for next time - clear the signal after draining
            if QUEUE_SIGNAL.is_set():
                QUEUE_SIGNAL.clear()

        if processed:
            logger.debug("[EngineQueue] Processed %d engine event(s)", processed)
        
        # LAYER 4: Aggressive fallback - check post-upload queue every 50ms
        # Use get_nowait() instead of qsize() to avoid race conditions
        # This ensures post-upload actions (blur, notifications) are processed even if QMetaObject.invokeMethod failed
        # NOTE: This fallback runs on EVERY timer tick (every 50ms) to catch any missed post-upload signals
        try:
            global _post_upload_queue
            # DIAGNOSTIC: Log that we're checking (only every 100 ticks to reduce noise, but always log if queue has items)
            # This helps confirm the fallback is actually running
            # Check queue size for diagnostics (but don't rely on it for logic)
            queue_size_diag = -1
            try:
                queue_size_diag = _post_upload_queue.qsize()
                # ALWAYS log if queue has items (for debugging) - use critical level so it's visible
                if queue_size_diag > 0:
                    logger.critical(f"[POST-UPLOAD] 🔵 Fallback: Queue has {queue_size_diag} item(s) - attempting to process...")
            except Exception as qsize_e:
                logger.error(f"[POST-UPLOAD] ❌ Error getting queue size: {qsize_e}")
            
            # CRITICAL: Always try get_nowait() regardless of qsize() - qsize() can be stale
            # This is the actual check that matters
            
            # Always check the queue - use get_nowait() to avoid race conditions
            # This is more reliable than qsize() which can be stale
            try:
                data_package = _post_upload_queue.get_nowait()
                log_id = data_package.get('log_id', 'unknown')
                logger.critical(f"[POST-UPLOAD] 🔵 Fallback: Found queued post-upload action - log_id={log_id} (queue_size_before={queue_size_diag})")
                # Put it back and process via method (which will drain all)
                _post_upload_queue.put(data_package)
                logger.critical(f"[POST-UPLOAD] 🔵 Calling _process_post_upload_queue() from fallback...")
                
                # CRITICAL FIX: Use global singleton instead of self (which might be deleted)
                global _orchestrator_instance
                target_orch = _orchestrator_instance
                
                # Fallback to QApplication reference if singleton is None
                if target_orch is None:
                    try:
                        from PyQt5.QtWidgets import QApplication
                        app = QApplication.instance()
                        if app and hasattr(app, '_observo_orchestrator'):
                            target_orch = app._observo_orchestrator
                            logger.critical(f"[POST-UPLOAD] 🔵 Using QApplication ref in fallback")
                    except Exception as e:
                        logger.warning(f"[POST-UPLOAD] QApplication ref check failed in fallback: {e}")
                
                # Try to use self first (if still alive), then fallback to singleton
                try:
                    if target_orch is not None:
                        # Validate target is alive
                        if hasattr(target_orch, 'objectName'):
                            _ = target_orch.objectName()  # Will raise if deleted
                            target_orch._process_post_upload_queue()
                            logger.critical(f"[POST-UPLOAD] 🔵 _process_post_upload_queue() completed successfully via fallback")
                        else:
                            logger.warning(f"[POST-UPLOAD] Target orchestrator has no objectName attribute")
                    else:
                        # Last resort: try self (might work if it's still alive)
                        try:
                            if hasattr(self, '_process_post_upload_queue'):
                                self._process_post_upload_queue()
                                logger.critical(f"[POST-UPLOAD] 🔵 _process_post_upload_queue() completed successfully via self")
                            else:
                                logger.error(f"[POST-UPLOAD] ❌ No orchestrator available (self deleted, singleton=None)")
                        except RuntimeError as self_e:
                            logger.error(f"[POST-UPLOAD] ❌ self is deleted: {self_e}")
                except RuntimeError as e:
                    logger.error(f"[POST-UPLOAD] ❌ Orchestrator deleted during fallback processing: {e}")
                    logger.error(f"[POST-UPLOAD] ❌ Data remains in queue - will retry on next tick")
                except Exception as proc_e:
                    logger.error(f"[POST-UPLOAD] ❌ Error in _process_post_upload_queue(): {proc_e}", exc_info=True)
            except queue.Empty:
                # Queue is empty - this is normal most of the time
                # Only log if queue size diagnostic shows items (indicates a race condition)
                if queue_size_diag > 0:
                    logger.warning(f"[POST-UPLOAD] ⚠️ Fallback: Queue reports size={queue_size_diag} but get_nowait() returned Empty (race condition?)")
                # Otherwise, silently continue (normal case)
        except Exception as e:
            logger.error(f"[POST-UPLOAD] ❌ Fallback check failed: {e}", exc_info=True)
        
        # CRITICAL FIX: Check for orphaned post-upload items
        try:
            self._check_orphaned_post_upload_queue()
        except Exception as e:
            logger.error(f"[ORPHAN-CHECK] Failed: {e}", exc_info=True)
    
    def _check_orphaned_post_upload_queue(self):
        """
        Manually check post-upload queue for orphaned items.
        Call this periodically from timer or after engine events.
        """
        global _post_upload_queue
        
        try:
            queue_size = _post_upload_queue.qsize()
            if queue_size > 0:
                logger.critical(f"[ORPHAN-CHECK] Found {queue_size} orphaned item(s) in queue - processing...")
                self._process_post_upload_queue()
        except Exception as e:
            logger.error(f"[ORPHAN-CHECK] Error checking orphaned queue: {e}", exc_info=True)
    
    def _safe_create_task(self, coro, task_name: str = "unknown"):
        """
        Safely bridges the Qt callback context to the asyncio event loop.
        Uses get_running_loop() for better qasync compatibility.
        
        Args:
            coro: Coroutine to run
            task_name: Name for logging purposes
        """
        try:
            # Try to get the running event loop (works better with qasync)
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                # Fallback: try to get the event loop (may not work from Qt callback)
                try:
                    loop = asyncio.get_event_loop()
                    if not loop.is_running():
                        logger.critical(f"[{task_name}] CRITICAL: Event loop not running — cannot create task")
                        print(f"--- ERROR: Event loop not running for {task_name} ---")
                        return None
                except RuntimeError as e:
                    logger.critical(f"[{task_name}] CRITICAL: No event loop available: {e}")
                    print(f"--- ERROR: No event loop for {task_name}: {e} ---")
                    return None
            
            # Create task on the running loop
            task = loop.create_task(coro)
            logger.critical(f"[{task_name}] Task scheduled on event loop: {task}")
            print(f"--- TASK CREATED: {task_name} = {task} ---")
            return task
        except Exception as e:
            logger.critical(f"[{task_name}] CRITICAL: Failed to bridge Qt to Async: {e}", exc_info=True)
            print(f"--- ERROR: Task creation failed for {task_name}: {e} ---")
            return None
    
    def start(self):
        """Start the monitoring orchestrator background loop."""
        if self.loop_running:
            return
        
        # Load configuration from backend
        self._safe_create_task(self._load_config_from_backend(), task_name="ConfigLoad")
        
        # Start background loop
        self.loop_timer = QTimer(self)
        log_qobject_thread("MonitoringOrchestrator.loop_timer", self.loop_timer)
        self.loop_timer.timeout.connect(self._on_loop_timer_tick)
        safe_timer_start(self.loop_timer, self.loop_interval, "MonitoringOrchestrator.loop_timer")
        self.loop_running = True
        
        # Connect MonitoringAgent callbacks
        self._connect_monitoring_agent_callbacks()
        
        # Start OCR initially (if session ready)
        if self.session_manager.require_session_ready():
            self._safe_create_task(self.monitoring_agent.start_ocr(), task_name="OCRStart")
            self.ocr_running = True
        
        # Start settings refresh timer (5 minutes)
        self.settings_refresh_timer = QTimer(self)
        log_qobject_thread("MonitoringOrchestrator.settings_refresh_timer", self.settings_refresh_timer)
        self.settings_refresh_timer.timeout.connect(self._on_settings_refresh_timer_tick)
        safe_timer_start(self.settings_refresh_timer, self.settings_refresh_interval_ms, "MonitoringOrchestrator.settings_refresh_timer")
        
        # Start offline queue retry timer (1 minute)
        from frontend.employee.control.evidence_manager import get_evidence_manager
        self.evidence_manager = get_evidence_manager(parent=self)
        self.queue_retry_timer = QTimer(self)
        log_qobject_thread("MonitoringOrchestrator.queue_retry_timer", self.queue_retry_timer)
        self.queue_retry_timer.timeout.connect(self._on_queue_retry_timer_tick)
        safe_timer_start(self.queue_retry_timer, self.queue_retry_interval_ms, "MonitoringOrchestrator.queue_retry_timer")
        
        # Start database pending events fallback timer (500ms)
        # This ensures events are processed even if worker thread signaling fails
        # SIMPLIFIED ARCHITECTURE: No pending queue timer needed
        # Worker thread now uploads directly, eliminating the need for this timer
        
        # Start engine event queue timer (must be after Qt event loop is running)
        # NOTE: This timer is now a BACKUP - the primary event processor is the database worker thread
        if hasattr(self, "engine_queue_timer") and self.engine_queue_timer:
            if not self.engine_queue_timer.isActive():
                log_qobject_thread("MonitoringOrchestrator.engine_queue_timer", self.engine_queue_timer)
                safe_timer_start(self.engine_queue_timer, 50, "MonitoringOrchestrator.engine_queue_timer")
                logger.critical("[TIMER-START] engine_queue_timer started in start() method - Qt event loop is active (BACKUP MODE)")
            else:
                logger.warning("[TIMER-START] engine_queue_timer already active, skipping start")
        else:
            logger.error("[TIMER-START] engine_queue_timer not found - timer was not created in __init__")
        
        # ======================================================
        # START DATABASE WORKER THREAD
        # ======================================================
        # This thread uses queue.get(block=True) instead of QTimer polling
        # It can process events even when CPU is 100% busy with YOLO
        global _db_worker_thread, _db_worker_stop_event
        
        if _db_worker_thread is None or not _db_worker_thread.is_alive():
            _db_worker_stop_event = threading.Event()
            _db_worker_thread = threading.Thread(
                target=_database_worker_thread_func,
                name="DatabaseWorkerThread",
                daemon=True
            )
            _db_worker_thread.start()
            logger.critical("[DB-WORKER] Database worker thread started successfully")
        else:
            logger.warning("[DB-WORKER] Database worker thread already running")
        
        logger.info("[MonitoringOrchestrator] Started")
        
        # Update tray icon status (read-only display) - initial status
        self._update_tray_status()
    
    def _on_qt_destroyed(self, obj=None):
        """
        Called when Qt destroys the MonitoringOrchestrator QObject.
        """
        import traceback
        stack = "".join(traceback.format_stack())
        
        try:
            parent_at_destroy = self.parent()
        except Exception:
            parent_at_destroy = "unavailable"
        
        logger.critical(
            "[LIFETIME] [ORCHESTRATOR DESTROYED SIGNAL] id=%s parent_at_destroy=%r\n"
            f"STACK TRACE:\n{stack}",
            hex(id(self)), parent_at_destroy
        )
    
    def __del__(self):
        """
        Python GC destructor - should rarely be called if lifetime is managed correctly.
        """
        try:
            try:
                parent_at_del = self.parent()
            except Exception:
                parent_at_del = "unavailable"
            logger.critical(
                "[LIFETIME] [ORCHESTRATOR __del__] id=%s parent_at_del=%r",
                hex(id(self)), parent_at_del
            )
        except Exception:
            logger.critical("[LIFETIME] [ORCHESTRATOR __del__] parent unavailable")
    
    
    def stop(self):
        """STOP IS DISABLED DURING RUNTIME
        Only called on application exit"""
        import traceback
        logger.critical("[STOP CALLED] Full traceback:\n%s", "".join(traceback.format_stack()))
        logger.critical("[LIFETIME] stop() called – ignoring during runtime")
        
        # Stop database worker thread (even if stop is disabled, clean up on exit)
        global _db_worker_thread, _db_worker_stop_event
        if _db_worker_thread is not None and _db_worker_thread.is_alive():
            logger.critical("[DB-WORKER] Stopping database worker thread...")
            if _db_worker_stop_event:
                _db_worker_stop_event.set()
            _db_worker_thread.join(timeout=5.0)  # Wait up to 5 seconds
            if _db_worker_thread.is_alive():
                logger.warning("[DB-WORKER] Worker thread did not stop within timeout")
            else:
                logger.critical("[DB-WORKER] Database worker thread stopped")
            _db_worker_thread = None
            _db_worker_stop_event = None
        
        return
        
        # Stop loop
        if self.loop_timer:
            logger.critical(
                "[DESTRUCTOR TRACE] Orchestrator safe_timer_stop QTimer=%s from thread=%s",
                self.loop_timer, QThread.currentThread()
            )
            safe_timer_stop(self.loop_timer, "MonitoringOrchestrator.loop_timer")
            self.loop_timer = None
        self.loop_running = False
        
        # Stop settings refresh timer
        if self.settings_refresh_timer:
            logger.critical(
                "[DESTRUCTOR TRACE] Orchestrator safe_timer_stop QTimer=%s from thread=%s",
                self.settings_refresh_timer, QThread.currentThread()
            )
            safe_timer_stop(self.settings_refresh_timer, "MonitoringOrchestrator.settings_refresh_timer")
            self.settings_refresh_timer = None
        
        if self.queue_retry_timer:
            logger.critical(
                "[DESTRUCTOR TRACE] Orchestrator safe_timer_stop QTimer=%s from thread=%s",
                self.queue_retry_timer, QThread.currentThread()
            )
            safe_timer_stop(self.queue_retry_timer, "MonitoringOrchestrator.queue_retry_timer")
            self.queue_retry_timer = None
        
        # Stop engine event queue timer
        if hasattr(self, "engine_queue_timer") and self.engine_queue_timer:
            logger.critical(
                "[DESTRUCTOR TRACE] Orchestrator safe_timer_stop QTimer=%s from thread=%s",
                self.engine_queue_timer, QThread.currentThread()
            )
            safe_timer_stop(self.engine_queue_timer, "MonitoringOrchestrator.engine_queue_timer")
            self.engine_queue_timer = None
        
        # Stop countdown if active
        if self.countdown_timer:
            logger.critical(
                "[DESTRUCTOR TRACE] Orchestrator safe_timer_stop QTimer=%s from thread=%s",
                self.countdown_timer, QThread.currentThread()
            )
            safe_timer_stop(self.countdown_timer, "MonitoringOrchestrator.countdown_timer")
            self.countdown_timer = None
        
        # Stop monitoring engine
        logger.critical("[LIFETIME] Stopping PythonMonitoringEngine")
        if self.engine:
            self.engine.stop()
    
    async def _start_yolo_monitoring(self):
        """
        NEW: Pure Python engine is started in a separate managed thread.
        No QThread. No worker objects.
        Orchestrator only triggers engine.start() and listens for events.
        """
        if self.current_trigger_type and self.current_trigger_value:
            # FIX 2: Inject REAL trigger BEFORE engine.start()
            try:
                from frontend.employee.engine.events import TriggerType
                if isinstance(self.current_trigger_type, str):
                    trigger_type_enum = TriggerType.MONITORED_APP
                    if self.current_trigger_type == "MONITORED_APP":
                        trigger_type_enum = TriggerType.MONITORED_APP
                    elif self.current_trigger_type == "MONITORED_DOC":
                        trigger_type_enum = TriggerType.MONITORED_DOC
                    elif self.current_trigger_type == "OCR_KEYWORD":
                        trigger_type_enum = TriggerType.OCR_KEYWORD
                else:
                    trigger_type_enum = self.current_trigger_type
                
                self.engine.set_active_trigger(
                    trigger_type_enum,
                    self.current_trigger_value
                )
            except Exception as e:
                logger.error(f"[ORCH] Failed to set active trigger: {e}", exc_info=True)
            
            # Configure engine with current settings
            self.engine.configure(
                interval_ms=self.monitoring_agent.yolo_inference_interval_ms,
                conf_threshold=self.monitoring_agent.yolo_confidence_threshold,
                stable_frames_required=self.monitoring_agent.yolo_stable_frames
            )
            # FIX 4: Start engine AFTER setting trigger
            self.engine.start()
    
    async def _stop_yolo_monitoring(self):
        """
        Proper cleanup for pure engine mode.
        Does NOT destroy MonitoringAgent or any Qt objects.
        """
        if self.engine:
            self.engine.stop()
        if self.yolo_running:
            # YOLO timer removed - worker manages its own timer
            # if self.yolo_timer:
            #     self.yolo_timer.stop()
            # Fire async cleanup (non-blocking)
            # YOLOWorker deprecated: it is not started anymore
            self.yolo_running = False
        
        if self.ocr_running:
            # Stop timer immediately to prevent new scan loops
            if self.monitoring_agent.ocr_timer:
                logger.critical(
                    "[DESTRUCTOR TRACE] Orchestrator safe_timer_stop QTimer=%s from thread=%s",
                    self.monitoring_agent.ocr_timer, QThread.currentThread()
                )
                safe_timer_stop(self.monitoring_agent.ocr_timer, "MonitoringAgent.ocr_timer")
            # Fire async cleanup (non-blocking)
            async def _wrapped_ocr_stop():
                try:
                    await self.monitoring_agent.stop_ocr()
                except Exception as e:
                    import traceback
                    traceback.print_exc()
                    logger.error(f"[FATAL] OCR stop crashed: {e}")
            
            self._safe_create_task(_wrapped_ocr_stop(), task_name="StopOCR")
            self.ocr_running = False
        
        # Stop blur if active
        if self.blur_manager.is_blurring():
            self._safe_create_task(self.blur_manager.stop_blur(), task_name="StopBlur")
        
        # Clear state
        self.monitoring_active = False
        self.current_trigger_type = None
        self.current_trigger_value = None
        self.current_asset = None
        
        # Stop request batcher
        if self.request_batcher:
            self.request_batcher.stop()
        
        logger.info("[MonitoringOrchestrator] Stopped")
        
        # Update tray icon status (read-only display)
        if self.tray_icon:
            self.tray_icon.update_status("disabled")
    
    def _update_tray_status(self):
        """
        Update tray icon status based on current monitoring state (READ-ONLY).
        
        This method ONLY reads state and updates display. It does NOT control monitoring.
        """
        if not self.tray_icon:
            return
        
        try:
            # Check session readiness
            if not self.session_manager.require_session_ready():
                # Session not ready (not logged in, no consent, or token invalid)
                self.tray_icon.update_status("disabled")
                return
            
            # Check if monitoring is active
            if self.monitoring_active and self.yolo_running:
                # Monitoring is active
                self.tray_icon.update_status("active")
            elif self.ocr_running:
                # OCR running but YOLO not active (idle/paused)
                self.tray_icon.update_status("paused")
            else:
                # No monitoring engines running (disabled/idle)
                self.tray_icon.update_status("paused")
                
        except Exception as e:
            logger.error(f"Error updating tray status: {e}", exc_info=True)
            # On error, show error status
            self.tray_icon.update_status("error")
    
    def _on_loop_timer_tick(self):
        """QTimer callback - creates async task for loop iteration."""
        self._safe_create_task(self._on_loop_iteration(), task_name="LoopIteration")
    
    def _on_settings_refresh_timer_tick(self):
        """QTimer callback - creates async task for settings refresh."""
        self._safe_create_task(self._refresh_settings(), task_name="SettingsRefresh")
    
    def _on_queue_retry_timer_tick(self):
        """QTimer callback - creates async task for queue retry."""
        self._safe_create_task(self._retry_pending_uploads(), task_name="QueueRetry")
    
    # YOLO timer callback removed - YOLOWorker now manages its own timer
    # def _on_yolo_timer(self):
    #     """YOLO timer callback - creates async task for YOLO inference loop."""
    #     try:
    #         logger.debug("[YOLO] Timer callback fired")
    #         
    #         # Thread debug logging
    #         timer_thread = self.yolo_timer.thread() if self.yolo_timer else None
    #         agent_thread = self.monitoring_agent.thread() if self.monitoring_agent else None
    #         logger.warning(f"[ThreadCheck] YOLO Timer thread={timer_thread}, agent thread={agent_thread}")
    #         
    #         if self.monitoring_agent:
    #             self.monitoring_agent.async_worker.run_async(self.monitoring_agent._yolo_inference_loop)
    #     except Exception as e:
    #         logger.error(f"[FATAL] YOLO timer callback crashed: {e}", exc_info=True)
    
    async def _on_loop_iteration(self):
        """
        Main monitoring loop iteration.
        - If YOLO is running, we DO NOT evaluate new triggers.
          The YOLO worker will keep consuming frames from the webcam.
        - If YOLO is not running, we evaluate OCR/monitored-app/doc triggers.
        """
        try:
            # ---------------------------------------------------------
            # Handle deferred OCR stop request (BEFORE any other logic)
            # This ensures OCR timers are stopped safely in the same thread
            # ---------------------------------------------------------
            if getattr(self.monitoring_agent, "request_stop_ocr", False):
                await self.monitoring_agent.stop_ocr()
                self.monitoring_agent.request_stop_ocr = False
                self.ocr_running = False
            
            # Get active window info first (needed for multiple checks)
            window_info = self.window_tracker.get_active_window_info()
            current_hash_id = window_info.get("hash_id", "")
            
            # ---------------------------------------------------------
            # Block ALL stop/end logic during YOLO warm-up
            # ---------------------------------------------------------
            if getattr(self.monitoring_agent, "yolo_warming_up", False):
                # logger.debug("[Loop] YOLO warming up - blocking all stop logic")
                return
            
            # ---------------------------------------------------------
            # Prevent YOLO from being stopped during warm-up
            # WindowTracker may briefly return "" → DO NOT stop worker
            # ---------------------------------------------------------
            if (
                self.yolo_running
                and current_hash_id == ""
                and not getattr(self.monitoring_agent, "yolo_ready", False)
            ):
                # logger.debug(
                #     "[WarmupGuard] Ignoring empty hash_id during YOLO warm-up (prevent premature worker deletion)"
                # )
                return

            # ---------------------------------------------------------
            # End monitoring when window disappears (minimize/close)
            # Show notification even if warm-up is still in progress
            # ---------------------------------------------------------
            if self.yolo_running and current_hash_id == "":
                logger.info("[MonitoringOrchestrator] Active window lost (empty hash_id) — ending monitoring")
                try:
                    # Force stop and show notification regardless of warm-up/debounce
                    # Capture trigger info before stopping
                    trigger_type = self.current_trigger_type or "MONITORING LIST"
                    trigger_value = self.current_trigger_value or "Unknown"
                    
                    # Stop monitoring (may return early if warm-up active, but notification will still show)
                    await self._stop_monitoring()
                    
                    # Ensure notification is shown even if _stop_monitoring returned early
                    if self.monitoring_active:  # If still active, notification wasn't shown
                        try:
                            self.notification_manager.show_monitoring_ended(trigger_type, trigger_value)
                            logger.info(f"[MonitoringOrchestrator] ✅ Notification shown after window lost - trigger_type={trigger_type}, trigger_value={trigger_value}")
                        except Exception as e:
                            logger.error(f"[MonitoringOrchestrator] Failed to show notification: {e}", exc_info=True)
                except Exception:
                    logger.exception("[MonitoringOrchestrator] Error while stopping after window lost")
                return
            
            # ---------------------------------------------------------
            # Check if monitored window is still active (if YOLO is running)
            # This catches cases where window is minimized/switched but still has hash_id
            # ---------------------------------------------------------
            if self.monitoring_active and self.yolo_running:
                # Check trigger-end even during warm-up (window might be closed)
                # This ensures we detect window closure immediately
                await self._check_trigger_ended()
                # Return early - don't evaluate new triggers while monitoring
                return
            
            # If YOLO is currently active but checks didn't stop it, skip new trigger evaluation
            if getattr(self, "yolo_running", False):
                # YOLO worker is consuming frames; just skip trigger evaluation
                # logger.debug("[Loop] YOLO is active — skipping new trigger evaluation")
                return
            
            # === Your existing trigger detection logic goes here ===
            # ======================================================
            # PART 1: EXCLUSION CHECK (HIGHEST PRIORITY)
            # ======================================================
            
            # If current asset is excluded, stop all monitoring immediately
            if current_hash_id and current_hash_id in self.excluded_hashes:
                # Stop YOLO if running (but not during warm-up)
                if self.yolo_running:
                    if not getattr(self.monitoring_agent, "yolo_warming_up", False):
                        await self._stop_monitoring_if_active()
                    else:
                        # logger.debug("[Exclusion] Stop deferred - YOLO warming up")
                        pass
                
                # Pause OCR if running
                if self.ocr_running:
                    from PyQt5.QtCore import QThread
                    logger.critical(
                        "[DESTRUCTOR TRACE] Orchestrator calling monitoring_agent.stop_ocr() from exclusion check, thread=%s",
                        QThread.currentThread()
                    )
                    async def _wrapped_ocr_stop():
                        try:
                            await self.monitoring_agent.stop_ocr()
                        except Exception as e:
                            import traceback
                            traceback.print_exc()
                            logger.error(f"[FATAL] OCR stop crashed: {e}")
                    
                    self._safe_create_task(_wrapped_ocr_stop(), task_name="StopOCR")
                    self.ocr_running = False
                
                # Clear any countdown
                if self.countdown_timer:
                    safe_timer_stop(self.countdown_timer, "MonitoringOrchestrator.countdown_timer")
                    self.countdown_timer = None
                self.countdown_remaining = 0
                self._pending_trigger_type = None
                self._pending_trigger_value = None
                
                # Stop blur if active
                if self.blur_manager.is_blurring():
                    self._safe_create_task(self.blur_manager.stop_blur(), task_name="StopBlur")
                
                # Clear trigger state
                self.monitoring_active = False
                self.current_trigger_type = None
                self.current_trigger_value = None
                self.current_asset = None
                
                # Early exit - no monitoring, no notifications, no FP dialogs, no logs
                return
            
            # ======================================================
            # PART 2: SESSION READINESS CHECK
            # ======================================================
            if not self.session_manager.require_session_ready():
                # Session not ready - try to refresh token first
                token_refreshed = await self.session_manager.check_and_refresh_token()
                if token_refreshed and self.session_manager.require_session_ready():
                    # Token refreshed successfully - continue monitoring
                    pass
                else:
                    # Token refresh failed or session still not ready - stop all monitoring
                    if self.yolo_running:
                        # Don't stop during warm-up
                        if not getattr(self.monitoring_agent, "yolo_warming_up", False):
                            try:
                                await self._stop_monitoring()
                            except Exception as e:
                                import traceback
                                traceback.print_exc()
                                logger.error(f"[FATAL] Stop monitoring crashed: {e}")
                        else:
                            # logger.debug("[Session] Stop deferred - YOLO warming up")
                            pass
                    if self.ocr_running:
                        from PyQt5.QtCore import QThread
                        logger.critical(
                            "[DESTRUCTOR TRACE] Orchestrator calling monitoring_agent.stop_ocr() from session check, thread=%s",
                            QThread.currentThread()
                        )
                        async def _wrapped_ocr_stop():
                            try:
                                await self.monitoring_agent.stop_ocr()
                            except Exception as e:
                                import traceback
                                traceback.print_exc()
                                logger.error(f"[FATAL] OCR stop crashed: {e}")
                        
                        self._safe_create_task(_wrapped_ocr_stop(), task_name="StopOCR")
                        self.ocr_running = False
                    return
            
            # ======================================================
            # PART 3: COUNTDOWN HANDLING
            # ======================================================
            # If countdown is active, handle countdown
            if self.countdown_remaining > 0:
                return  # Wait for countdown to complete
            
            # NOTE: Trigger-ended check now happens earlier in the loop (lines 409-418)
            # to ensure it runs before other checks
            
            # ======================================================
            # PART 4: TRIGGER DETECTION (if monitoring not active)
            # ======================================================
            # If monitoring is not active, check for triggers
            if not self.monitoring_active:
                # Check OCR keyword trigger
                await self._handle_ocr_trigger()
                
                # Check monitored app/document trigger
                await self._handle_monitored_app_trigger()
            
            # Update tray icon status periodically (read-only display)
            self._update_tray_status()
            
            # Enqueue monitoring status update (batched, non-blocking)
            if self.monitoring_active and self.yolo_running:
                status = "active"
            elif self.ocr_running:
                status = "idle"
            else:
                status = "paused"
            
            self.request_batcher.enqueue("status_update", status)
        except Exception:
            logger.exception("[LoopIteration] Error in monitoring loop iteration")
    
    async def _handle_ocr_trigger(self):
        """
        Handle OCR keyword detection trigger.
        OCR keyword detection is now handled by MonitoringAgent's OCR loop.
        The orchestrator receives callbacks via on_keyword_detected.
        This method is kept for compatibility but no longer performs direct checking.
        """
        # OCR keyword detection is handled by MonitoringAgent's OCR loop
        # The orchestrator receives callbacks via on_keyword_detected
        # No direct checking needed here
        return
    
    async def _handle_monitored_app_trigger(self):
        """
        Handle monitored application/document detection trigger.
        If active window/process/file matches monitored list, start monitoring.
        Includes exclusion check before triggering.
        """
        if not self.ocr_running:
            return
        
        # Get active window/process info with hash_id
        window_info = self.window_tracker.get_active_window_info()
        current_hash_id = window_info.get("hash_id", "")
        
        # Safety check: Don't trigger if excluded
        if current_hash_id and current_hash_id in self.excluded_hashes:
            return  # Excluded asset - don't trigger monitoring
        
        # Do not evaluate triggers until monitored apps/docs are loaded
        if not self.monitored_apps or not self.monitored_docs:
            # logger.debug("[Trigger] Waiting for monitored apps/docs to load...")
            return
        
        active_process = window_info.get("process_name", "")
        active_path = window_info.get("file_path", "")
        
        # Debug logging every 10 seconds (to avoid spam)
        import time
        if not hasattr(self, '_last_debug_log') or time.time() - self._last_debug_log > 10:
            logger.debug(
                f"[Trigger] Active: hash_id={current_hash_id[:16] if current_hash_id else 'NONE'}..., "
                f"process={active_process}, path={active_path[:60] if active_path else 'NONE'}..."
            )
            logger.debug(
                f"[Trigger] Monitored apps: {len(self.monitored_apps)}, "
                f"Monitored docs: {len(self.monitored_docs)}"
            )
            self._last_debug_log = time.time()
        
        # Check against monitored apps
        for app in self.monitored_apps:
            app_name = app.get("asset_name", "")
            app_path = app.get("file_path", "")
            app_hash = app.get("hash_id", "")
            
            # Match by hash_id (most reliable)
            hash_match = current_hash_id and app_hash and current_hash_id == app_hash
            
            # Match by process name (check both directions)
            process_match = False
            if active_process and app_name:
                active_lower = active_process.lower()
                app_lower = app_name.lower()
                # Remove .exe extension for comparison
                active_base = active_lower.replace(".exe", "")
                app_base = app_lower.replace(".exe", "")
                process_match = (app_base in active_base) or (active_base in app_base)
            
            # Match by file path (check both directions, normalize paths)
            path_match = False
            if active_path and app_path:
                from backend.utils.path_utils import normalize_path
                active_norm = normalize_path(active_path)
                app_norm = normalize_path(app_path)
                path_match = (app_norm in active_norm) or (active_norm in app_norm)
            
            if hash_match or process_match or path_match:
                logger.info(
                    f"[Trigger] APP MATCH! hash={hash_match}, process={process_match}, "
                    f"path={path_match}, app={app_name}, active_process={active_process}"
                )
                # Check cooldown
                import time
                current_time = time.time()
                if current_time - self.last_trigger_time < self.trigger_cooldown:
                    return
                
                # Update yolo_last_seen to prevent premature stop
                self.monitoring_agent.yolo_last_seen = current_time
                
                # Store asset metadata (includes blur_enabled)
                self.current_asset = app
                
                # Trigger detected - start monitoring
                try:
                    logger.critical(f"[MonitoringOrchestrator] About to call _start_monitoring for MONITORED_APP: {app_name}")
                    await self._start_monitoring("MONITORED_APP", app_name)
                    logger.critical(f"[MonitoringOrchestrator] _start_monitoring completed for MONITORED_APP: {app_name}")
                except Exception as e:
                    logger.critical(f"[MonitoringOrchestrator] CRITICAL EXCEPTION in _start_monitoring for MONITORED_APP: {e}", exc_info=True)
                    import traceback
                    logger.critical(f"[MonitoringOrchestrator] Full traceback:\n{traceback.format_exc()}")
                self.last_trigger_time = current_time
                return
        
        # Check against monitored documents
        window_info = self.window_tracker.get_active_window_info()
        doc_name = window_info.get("window_title", "")
        doc_path = window_info.get("file_path", "")
        doc_hash = window_info.get("hash_id", "")
        
        for doc in self.monitored_docs:
            doc_name_monitored = doc.get("asset_name", "")
            doc_path_monitored = doc.get("file_path", "")
            doc_hash_monitored = doc.get("hash_id", "")
            
            # Match by hash_id (most reliable)
            hash_match = doc_hash and doc_hash_monitored and doc_hash == doc_hash_monitored
            
            # Match by document name (check both directions)
            name_match = False
            if doc_name and doc_name_monitored:
                doc_name_lower = doc_name.lower()
                doc_name_monitored_lower = doc_name_monitored.lower()
                name_match = (doc_name_monitored_lower in doc_name_lower) or (doc_name_lower in doc_name_monitored_lower)
            
            # Match by file path (check both directions, normalize paths)
            path_match = False
            if doc_path and doc_path_monitored:
                from backend.utils.path_utils import normalize_path
                doc_path_norm = normalize_path(doc_path)
                doc_path_monitored_norm = normalize_path(doc_path_monitored)
                path_match = (doc_path_monitored_norm in doc_path_norm) or (doc_path_norm in doc_path_monitored_norm)
            
            if hash_match or name_match or path_match:
                logger.info(
                    f"[Trigger] DOC MATCH! hash={hash_match}, name={name_match}, "
                    f"path={path_match}, doc={doc_name_monitored}, active_title={doc_name}"
                )
                # Check cooldown
                import time
                current_time = time.time()
                if current_time - self.last_trigger_time < self.trigger_cooldown:
                    return
                
                # Update yolo_last_seen to prevent premature stop
                self.monitoring_agent.yolo_last_seen = current_time
                
                # Store asset metadata (includes blur_enabled)
                self.current_asset = doc
                
                # Trigger detected - start monitoring
                try:
                    logger.critical(f"[MonitoringOrchestrator] About to call _start_monitoring for MONITORED_DOC: {doc_name_monitored}")
                    await self._start_monitoring("MONITORED_DOC", doc_name_monitored)
                    logger.critical(f"[MonitoringOrchestrator] _start_monitoring completed for MONITORED_DOC: {doc_name_monitored}")
                except Exception as e:
                    logger.critical(f"[MonitoringOrchestrator] CRITICAL EXCEPTION in _start_monitoring for MONITORED_DOC: {e}", exc_info=True)
                    import traceback
                    logger.critical(f"[MonitoringOrchestrator] Full traceback:\n{traceback.format_exc()}")
                self.last_trigger_time = current_time
                return
    
    async def _start_monitoring(self, trigger_type: str, trigger_value: str):
        """
        Start monitoring: pause OCR, show countdown, then start YOLO.
        
        SINGLETON ENFORCEMENT:
        - Check both monitoring_active AND engine.is_running()
        - If a YOLO session is already active, IGNORE the new trigger
        
        Args:
            trigger_type: Type of trigger (OCR_KEYWORD, MONITORED_APP, MONITORED_DOC)
            trigger_value: Value that triggered monitoring (keyword text, app name, doc name)
        """
        if self.monitoring_active:
            return  # Already monitoring
        
        # CRITICAL: Check if YOLO session is already active (singleton enforcement)
        if self.engine.is_running():
            logger.warning(
                "[MonitoringOrchestrator] start_monitoring IGNORED - YOLO session already active "
                f"(trigger: {trigger_type}={trigger_value})"
            )
            return
        
        logger.info(f"[MonitoringOrchestrator] Starting monitoring for trigger: {trigger_type}={trigger_value}")
        
        # Set trigger info
        self.current_trigger_type = trigger_type
        self.current_trigger_value = trigger_value
        
        # Set current_asset based on trigger type
        # For OCR keyword triggers, use current window info
        # For monitored app/doc triggers, current_asset is already set by the caller
        if trigger_type == "OCR_KEYWORD":
            # Get current window info for OCR keyword triggers
            window_info = self.window_tracker.get_active_window_info()
            self.current_asset = {
                "hash_id": window_info.get("hash_id", ""),
                "asset_name": window_info.get("window_title", "Unknown"),
                "file_path": window_info.get("file_path", ""),
                "asset_type": window_info.get("asset_type", "UNKNOWN"),
                "screen_blurring_status": False,  # Default to False for OCR triggers (can be overridden by settings)
                "blur_enabled": False
            }

        # For MONITORED_APP and MONITORED_DOC, current_asset is set by the caller before calling _start_monitoring
        
        # Pause OCR (YOLO takes over) - Defer to loop iteration to avoid cross-thread timer kill
        if self.ocr_running:
            logger.critical("[SAFEGUARD] Deferring OCR stop to loop iteration")
            self.monitoring_agent.request_stop_ocr = True
            # Note: ocr_running flag will be cleared in _on_loop_iteration when stop_ocr() executes safely
        
        # Show notification BEFORE starting YOLO (advance warning)
        try:
            self.notification_manager.show_monitoring_starting(trigger_type, trigger_value, countdown=self.countdown_seconds)
            logger.info(f"[MonitoringOrchestrator] Notification shown - waiting {self.countdown_seconds} seconds before starting YOLO")
        except Exception as e:
            logger.error(f"[MonitoringOrchestrator] Failed to show notification: {e}", exc_info=True)
            # Continue anyway - notification failure shouldn't block monitoring
        
        # CRITICAL: Guard against race condition - do not start if YOLO is already active or warming up
        if (self.monitoring_agent.yolo_running or 
            self.engine.is_running() or 
            getattr(self.monitoring_agent, "yolo_warming_up", False)):
            logger.warning("[MonitoringOrchestrator] _start_monitoring ignored — YOLO already active or warming up.")
            return
        
        # Store trigger info for countdown completion callback
        self._pending_trigger_type = trigger_type
        self._pending_trigger_value = trigger_value
        
        # Start non-blocking QTimer-based countdown (prevents Heartbeat timer starvation)
        # This allows the engine_queue_timer (Heartbeat) to continue firing independently
        logger.critical(f"[MonitoringOrchestrator] Starting QTimer-based countdown: {self.countdown_seconds}s (non-blocking)")
        self.countdown_remaining = self.countdown_seconds
        
        # Stop any existing countdown timer (must be on main thread)
        from PyQt5.QtCore import QMetaObject, Qt, QThread
        from PyQt5.QtWidgets import QApplication
        
        app = QApplication.instance()
        is_main_thread = app and QThread.currentThread() == app.thread()
        
        if is_main_thread:
            # Direct creation if on main thread
            if self.countdown_timer:
                safe_timer_stop(self.countdown_timer, "MonitoringOrchestrator.countdown_timer")
                self.countdown_timer = None
            
            # Create and start countdown timer (fires every 1 second)
            self.countdown_timer = QTimer(self)
            log_qobject_thread("MonitoringOrchestrator.countdown_timer", self.countdown_timer)
            self.countdown_timer.timeout.connect(self._on_countdown_tick)
            safe_timer_start(self.countdown_timer, 1000, "MonitoringOrchestrator.countdown_timer")  # 1 second intervals
            
            logger.critical(f"[MonitoringOrchestrator] Countdown timer started - will complete in {self.countdown_seconds} seconds")
        else:
            # Schedule timer creation on main thread
            logger.warning(f"[MonitoringOrchestrator] Scheduling countdown timer creation on main thread (current thread: {QThread.currentThread()})")
            QMetaObject.invokeMethod(
                self,
                "_create_countdown_timer",
                Qt.QueuedConnection
            )
            logger.critical(f"[MonitoringOrchestrator] Countdown timer creation scheduled - will complete in {self.countdown_seconds} seconds")
        # Return immediately - countdown completion will be handled by _on_countdown_tick()
        return
    
    @pyqtSlot()
    def _create_countdown_timer(self):
        """
        Create and start countdown timer on main thread.
        Called via QMetaObject.invokeMethod when _start_monitoring is called from worker thread.
        """
        from frontend.employee.utils.qt_safe import safe_timer_start, safe_timer_stop
        from frontend.employee.utils.thread_debug import log_qobject_thread
        from PyQt5.QtCore import QTimer
        
        if self.countdown_timer:
            safe_timer_stop(self.countdown_timer, "MonitoringOrchestrator.countdown_timer")
            self.countdown_timer = None
        
        # Create and start countdown timer (fires every 1 second)
        self.countdown_timer = QTimer(self)
        log_qobject_thread("MonitoringOrchestrator.countdown_timer", self.countdown_timer)
        self.countdown_timer.timeout.connect(self._on_countdown_tick)
        safe_timer_start(self.countdown_timer, 1000, "MonitoringOrchestrator.countdown_timer")  # 1 second intervals
        
        logger.critical(f"[MonitoringOrchestrator] Countdown timer created on main thread - will complete in {self.countdown_remaining} seconds")
    
    async def _complete_start_monitoring(self, trigger_type: str, trigger_value: str):
        """
        Complete the monitoring start process after countdown completes.
        This is called from _on_countdown_tick() when countdown reaches 0.
        
        PROTECTED: Uses detection lock to prevent deletion during active monitoring.
        """
        print(f"--- _complete_start_monitoring CALLED --- trigger={trigger_type}={trigger_value}")
        logger.critical(f"[MonitoringOrchestrator] _complete_start_monitoring ENTERED: trigger_type={trigger_type}, trigger_value={trigger_value}")
        
        # Acquire detection lock (prevents deletion while monitoring active)
        with self._detection_in_progress_lock:
            self._active_detections += 1
            logger.critical(f"[DETECTION-LOCK] Active detections: {self._active_detections}")
        
        try:
            # CRITICAL: Guard against race condition - do not start if YOLO is already active or warming up
            if (self.monitoring_agent.yolo_running or 
                self.engine.is_running() or 
                getattr(self.monitoring_agent, "yolo_warming_up", False)):
                logger.warning("[MonitoringOrchestrator] _complete_start_monitoring ignored — YOLO already active or warming up.")
                print("--- WARNING: Engine already running, ignoring start request ---")
                return
            
            # ==========================================
            # UNSAFE: Flag resets removed to prevent race condition
            # These were causing premature reset during warm-up, allowing duplicate start_yolo() calls
            # ==========================================
            # self.monitoring_agent.yolo_running = False
            # self.monitoring_agent.yolo_session_active = False
            # self.monitoring_agent.yolo_ready = False

            # FIX 2: Inject REAL trigger BEFORE engine.start()
            try:
                # Convert string trigger_type to TriggerType enum if needed
                from frontend.employee.engine.events import TriggerType
                if isinstance(trigger_type, str):
                    # Map string to enum
                    trigger_type_enum = TriggerType.MONITORED_APP
                    if trigger_type == "MONITORED_APP":
                        trigger_type_enum = TriggerType.MONITORED_APP
                    elif trigger_type == "MONITORED_DOC":
                        trigger_type_enum = TriggerType.MONITORED_DOC
                    elif trigger_type == "OCR_KEYWORD":
                        trigger_type_enum = TriggerType.OCR_KEYWORD
                    else:
                        trigger_type_enum = TriggerType.MONITORED_APP
                else:
                    trigger_type_enum = trigger_type
                
                logger.critical(f"[MonitoringOrchestrator] Setting active trigger: {trigger_type_enum}={trigger_value}")
                self.engine.set_active_trigger(
                    trigger_type_enum,
                    trigger_value
                )
                logger.critical(f"[MonitoringOrchestrator] Active trigger set successfully")
            except Exception as e:
                logger.critical(f"[ORCH] CRITICAL: Failed to set active trigger: {e}", exc_info=True)
                # Don't return - try to start engine anyway, but log the error

            # Configure engine with current settings
            try:
                logger.critical(f"[MonitoringOrchestrator] Configuring engine: interval_ms={self.monitoring_agent.yolo_inference_interval_ms}, "
                              f"conf_threshold={self.monitoring_agent.yolo_confidence_threshold}, "
                              f"stable_frames={self.monitoring_agent.yolo_stable_frames}")
                self.engine.configure(
                    interval_ms=self.monitoring_agent.yolo_inference_interval_ms,
                    conf_threshold=self.monitoring_agent.yolo_confidence_threshold,
                    stable_frames_required=self.monitoring_agent.yolo_stable_frames
                )
                logger.critical(f"[MonitoringOrchestrator] Engine configured successfully")
            except Exception as e:
                logger.critical(f"[MonitoringOrchestrator] CRITICAL: Failed to configure engine: {e}", exc_info=True)
                # Don't return - try to start engine anyway, but log the error
            
            # FIX 4: Start engine AFTER setting trigger
            # This is where the webcam and SQL connection usually initialize
            logger.critical(f"[MonitoringOrchestrator] Starting engine for {trigger_type}={trigger_value}...")
            print(f"--- STARTING ENGINE --- trigger={trigger_type}={trigger_value}")
            try:
                engine_start_time = time.time()
                logger.critical(f"[MonitoringOrchestrator] Calling engine.start() at T={engine_start_time:.3f}")
                print(f"--- CALLING engine.start() --- T={engine_start_time:.3f}")
                
                self.engine.start()
                
                engine_started_time = time.time()
                logger.critical(f"[MonitoringOrchestrator] engine.start() returned at T={engine_started_time:.3f} (duration={engine_started_time - engine_start_time:.3f}s)")
                print(f"--- engine.start() RETURNED --- duration={engine_started_time - engine_start_time:.3f}s")
                
                # CRITICAL: Verify engine actually started
                await asyncio.sleep(0.1)  # Brief wait for thread to initialize (YIELD to event loop)
                is_running = self.engine.is_running()
                logger.critical(f"[MonitoringOrchestrator] Engine verification: is_running()={is_running}")
                print(f"--- ENGINE VERIFICATION --- is_running()={is_running}")
                
                if not is_running:
                    logger.critical(f"[MonitoringOrchestrator] CRITICAL: engine.start() returned but engine.is_running()=False - engine may have failed to start!")
                    print("--- ERROR: Engine failed to start (is_running()=False) ---")
                    # Check if thread exists
                    if hasattr(self.engine, '_thread'):
                        thread = self.engine._thread
                        if thread:
                            logger.critical(f"[MonitoringOrchestrator] Thread exists: name={thread.name}, is_alive={thread.is_alive() if thread else 'N/A'}")
                            print(f"--- Thread exists: {thread.name}, is_alive={thread.is_alive() if thread else 'N/A'} ---")
                        else:
                            logger.critical(f"[MonitoringOrchestrator] Thread is None - engine failed to create thread")
                            print("--- ERROR: Thread is None ---")
                    else:
                        logger.critical(f"[MonitoringOrchestrator] Engine has no _thread attribute")
                        print("--- ERROR: Engine has no _thread attribute ---")
                else:
                    logger.critical(f"[MonitoringOrchestrator] Engine started successfully - is_running()=True")
                    logger.info("[MonitoringOrchestrator] Engine started successfully.")
                    print("--- SUCCESS: Engine started successfully ---")
                
                # ======================================================
                # CRITICAL FIX: Force-resume engine_queue_timer IMMEDIATELY
                # Don't wait for grace period - events need to be processed NOW
                # ======================================================
                if hasattr(self, "engine_queue_timer") and self.engine_queue_timer:
                    if not self.engine_queue_timer.isActive():
                        print(">>> [FIX] Force-resuming engine queue timer NOW (immediate, no grace period)", flush=True)
                        logger.critical("[FIX] Force-resuming engine_queue_timer immediately after engine.start()")
                        safe_timer_start(self.engine_queue_timer, 100, "MonitoringOrchestrator.engine_queue_timer")
                        logger.critical("[FIX] engine_queue_timer force-resumed - events will now be processed")
                        print(">>> [FIX] engine_queue_timer force-resumed successfully", flush=True)
                    else:
                        logger.debug("[FIX] engine_queue_timer already active - no action needed")
                        print(">>> [FIX] engine_queue_timer already active", flush=True)
                else:
                    logger.error("[FIX] CRITICAL: engine_queue_timer not found - events will NOT be processed!")
                    print(">>> [FIX] ERROR: engine_queue_timer not found!", flush=True)
                
                # ======================================================
                # CRITICAL: Yield control to event loop so timer can process events
                # This prevents "event loop starvation" - the timer needs a chance
                # to actually tick and process the phone detection events BEFORE
                # this function finishes and returns control.
                # ======================================================
                await asyncio.sleep(0)  # Yield to event loop - let timer process events NOW
                logger.critical("[FIX] YIELDED to event loop - timer can now process queued events")
                print(">>> [FIX] YIELDED to event loop - timer can process events", flush=True)
            except Exception as e:
                logger.critical(f"[MonitoringOrchestrator] CRITICAL EXCEPTION during engine.start(): {e}", exc_info=True)
                logger.exception(f"[MonitoringOrchestrator] Engine failed to start: {e}")
                import traceback
                logger.critical(f"[MonitoringOrchestrator] Full traceback:\n{traceback.format_exc()}")
                print(f"--- CRITICAL ERROR: Engine failed to start: {e} ---")
                # Set flags anyway to prevent retry loops, but log the failure
                self.yolo_running = False
                self.monitoring_active = False
                return
            
            self.yolo_running = True
            self.monitoring_active = True
            
            logger.info(f"[MonitoringOrchestrator] YOLO started - Trigger: {trigger_type}, Value: {trigger_value}")
            logger.critical(f"[MonitoringOrchestrator] Final state: yolo_running={self.yolo_running}, monitoring_active={self.monitoring_active}, engine.is_running()={self.engine.is_running()}")
                
            # Update tray icon status (read-only display)
            self._update_tray_status()
            
            logger.critical(f"[FIX] FINAL VERIFICATION: engine_queue_timer is ACTIVE - events will be processed")
            print(">>> [FIX] FINAL VERIFICATION: engine_queue_timer is ACTIVE", flush=True)
        finally:
            # Release detection lock when monitoring ends (but keep count until stop)
            # Note: We don't decrement here because monitoring is still active
            # The lock will be released when stop() is called
            logger.critical(f"[DETECTION-LOCK] Monitoring started - lock remains active (detections={self._active_detections})")
        
        # Update tray icon status (read-only display)
        self._update_tray_status()
        
        # Start blur if asset has blur_enabled=True
        if self.current_asset and self.current_asset.get("blur_enabled", False):
            self._safe_create_task(self.blur_manager.start_blur(), task_name="BlurStart")
        
        # ======================================================
        # FINAL VERIFICATION: Ensure timer is running
        # ======================================================
        if hasattr(self, "engine_queue_timer") and self.engine_queue_timer:
            if self.engine_queue_timer.isActive():
                logger.critical("[FIX] FINAL VERIFICATION: engine_queue_timer is ACTIVE - events will be processed")
                print(">>> [FIX] FINAL VERIFICATION: engine_queue_timer is ACTIVE", flush=True)
            else:
                logger.critical("[FIX] FINAL VERIFICATION: engine_queue_timer is INACTIVE - attempting emergency restart")
                print(">>> [FIX] FINAL VERIFICATION: engine_queue_timer is INACTIVE - emergency restart", flush=True)
                safe_timer_start(self.engine_queue_timer, 100, "MonitoringOrchestrator.engine_queue_timer")
                logger.critical("[FIX] FINAL VERIFICATION: engine_queue_timer emergency restart completed")
                print(">>> [FIX] FINAL VERIFICATION: engine_queue_timer emergency restart completed", flush=True)
    
    def _on_countdown_tick(self):
        """
        QTimer callback for countdown - fires every 1 second.
        When countdown reaches 0, starts the YOLO engine.
        This is NON-BLOCKING and allows the Heartbeat timer to continue running.
        """
        # LOUD PRINT to verify timer is firing
        print(f"--- COUNTDOWN TICK --- remaining={self.countdown_remaining}")
        logger.critical(f"[MonitoringOrchestrator] Countdown tick: {self.countdown_remaining} seconds remaining")
        
        if self.countdown_remaining <= 0:
            # Countdown complete - stop timer and start engine
            print("--- COUNTDOWN COMPLETE - STARTING ENGINE ---")
            if self.countdown_timer:
                safe_timer_stop(self.countdown_timer, "MonitoringOrchestrator.countdown_timer")
                self.countdown_timer = None
            
            logger.critical(f"[MonitoringOrchestrator] Countdown complete - starting YOLO engine now")
            self.countdown_remaining = 0
            
            # Store trigger values before clearing (they're needed for engine start)
            trigger_type = self._pending_trigger_type
            trigger_value = self._pending_trigger_value
            
            logger.critical(f"[MonitoringOrchestrator] Pending trigger: type={trigger_type}, value={trigger_value}")
            
            # Clear pending triggers
            self._pending_trigger_type = None
            self._pending_trigger_value = None
            
            # Start the engine (this is now called from Qt timer callback, not async)
            if trigger_type and trigger_value:
                print(f"--- CREATING ASYNC TASK FOR ENGINE START ---")
                logger.critical(f"[MonitoringOrchestrator] Creating async task to start engine")
                task = self._safe_create_task(
                    self._complete_start_monitoring(trigger_type, trigger_value),
                    task_name="CompleteStartMonitoring"
                )
                # CRITICAL: Verify task was created
                if task is None:
                    logger.critical(f"[MonitoringOrchestrator] CRITICAL: Failed to create async task! Event loop may not be running.")
                    print("--- ERROR: ASYNC TASK CREATION FAILED ---")
                else:
                    logger.critical(f"[MonitoringOrchestrator] Async task created successfully: {task}")
                    print(f"--- ASYNC TASK CREATED: {task} ---")
            else:
                logger.critical(f"[MonitoringOrchestrator] Countdown completed but no pending trigger found! type={trigger_type}, value={trigger_value}")
                print(f"--- ERROR: NO PENDING TRIGGER --- type={trigger_type}, value={trigger_value}")
            return
        
        # Decrement countdown (AFTER check, so we see the tick first)
        self.countdown_remaining -= 1
    
    def _is_trigger_active(self) -> bool:
        """
        L2 FIX — OPTION A (Focus-insensitive monitoring):
        Monitoring continues as long as the monitored window EXISTS,
        regardless of focus changes or active window state.
        """
        if not self.current_trigger_type or not self.current_trigger_value:
            return False

        # We DO NOT use active window anymore.
        # Instead we must look for the monitored app/doc directly.
        #
        # For MONITORED_APP: find window belonging to process name or file path
        # For MONITORED_DOC: find window by title
        #
        # Focus DOES NOT matter. The window just needs to be open & visible.

        # Try win32gui first (preferred method)
        try:
            import win32gui
            import win32process
            import psutil
            
            hwnd = None

            # ----- APP MODE -----
            if self.current_trigger_type == "MONITORED_APP":
                target_process = self.current_trigger_value.lower()

                def enum_windows_callback(h, results):
                    if not win32gui.IsWindowVisible(h):
                        return True
                    try:
                        _, pid = win32process.GetWindowThreadProcessId(h)
                        proc = psutil.Process(pid)
                        if proc.name().lower().startswith(target_process):
                            results.append(h)
                    except:
                        pass
                    return True

                results = []
                win32gui.EnumWindows(enum_windows_callback, results)
                if results:
                    hwnd = results[0]

            # ----- DOC MODE -----
            elif self.current_trigger_type == "MONITORED_DOC":
                hwnd = win32gui.FindWindow(None, self.current_trigger_value)
            
            # ----- OCR_KEYWORD MODE -----
            elif self.current_trigger_type == "OCR_KEYWORD":
                # For OCR triggers, check if the window where keyword was found is still active
                # Use current_asset which was set when OCR triggered monitoring
                if self.current_asset and self.current_asset.get("hash_id"):
                    target_hash_id = self.current_asset.get("hash_id")
                    # Find window by hash_id (need to match window title or process)
                    # For now, check if current active window matches the stored hash_id
                    current_window_info = self.window_tracker.get_active_window_info()
                    current_hash_id = current_window_info.get("hash_id", "")
                    if current_hash_id == target_hash_id:
                        # Window is still active - get its hwnd for visibility check
                        target_title = self.current_asset.get("asset_name", "")
                        if target_title:
                            hwnd = win32gui.FindWindow(None, target_title)
                        else:
                            # Fallback: use current foreground window
                            hwnd = win32gui.GetForegroundWindow()
                    else:
                        # Window changed - check if the original window still exists
                        target_title = self.current_asset.get("asset_name", "")
                        if target_title:
                            hwnd = win32gui.FindWindow(None, target_title)
                        else:
                            hwnd = None
                    
                    # If we found the window, check if it's minimized or hidden
                    if hwnd:
                        # Check if minimized
                        if win32gui.IsIconic(hwnd):
                            logger.critical("[TRIGGER-EXIT] OCR keyword window minimized → ending monitoring.")
                            return False
                        # Check if hidden
                        if not win32gui.IsWindowVisible(hwnd):
                            logger.critical("[TRIGGER-EXIT] OCR keyword window hidden → ending monitoring.")
                            return False
                        # Window exists and is visible - continue monitoring
                        return True
                else:
                    # No asset info stored - can't verify window
                    logger.debug("[TRIGGER] OCR_KEYWORD trigger but no current_asset stored - assuming active")
                    return True  # Assume active if we can't verify

            # If window was not found → assume closed → stop monitoring
            if not hwnd:
                if self.current_trigger_type == "OCR_KEYWORD":
                    # For OCR, if we can't find the window by title, check if current window matches stored hash_id
                    if self.current_asset and self.current_asset.get("hash_id"):
                        current_window_info = self.window_tracker.get_active_window_info()
                        current_hash_id = current_window_info.get("hash_id", "")
                        if current_hash_id == self.current_asset.get("hash_id"):
                            # Window is still active (just couldn't get hwnd by title) - check if minimized
                            hwnd = win32gui.GetForegroundWindow()
                            if hwnd and win32gui.IsIconic(hwnd):
                                logger.critical("[TRIGGER-EXIT] OCR keyword window minimized → ending monitoring.")
                                return False
                            # Window is active and not minimized
                            return True
                    # Window not found - stop monitoring
                    logger.critical("[TRIGGER-EXIT] OCR keyword window not found → ending monitoring.")
                    return False
                else:
                    logger.critical("[TRIGGER-EXIT] Monitored window not found → ending monitoring.")
                    return False

            # If minimized → stop monitoring
            if win32gui.IsIconic(hwnd):
                logger.critical("[TRIGGER-EXIT] Window minimized → ending monitoring.")
                return False

            # If fully hidden → stop monitoring
            if not win32gui.IsWindowVisible(hwnd):
                logger.critical("[TRIGGER-EXIT] Window hidden → ending monitoring.")
                return False

            # All good → continue monitoring
            return True
            
        except ImportError:
            # win32gui not available - use hash_id + ctypes fallback method
            logger.debug("[TRIGGER] win32gui not available, using hash_id + ctypes fallback")
            
            # Use WindowTracker to get current active window
            try:
                current_window_info = self.window_tracker.get_active_window_info()
                current_hash_id = current_window_info.get("hash_id", "")
                current_process = current_window_info.get("process_name", "").lower()
                current_title = current_window_info.get("window_title", "")
                
                # Check if monitored window is still active based on hash_id/process/title
                if self.current_trigger_type == "MONITORED_APP":
                    target_process = self.current_trigger_value.lower()
                    # Check if process matches
                    if current_hash_id and current_process.startswith(target_process):
                        # Window is active - check if minimized using ctypes
                        try:
                            import ctypes
                            from ctypes import wintypes
                            user32 = ctypes.windll.user32
                            hwnd = user32.GetForegroundWindow()
                            if hwnd:
                                # Check if window is minimized (IsIconic)
                                SW_MINIMIZE = 6
                                placement = wintypes.WINDOWPLACEMENT()
                                placement.length = ctypes.sizeof(placement)
                                if user32.GetWindowPlacement(hwnd, ctypes.byref(placement)):
                                    if placement.showCmd == SW_MINIMIZE:
                                        logger.critical("[TRIGGER-EXIT] Window minimized (ctypes check) → ending monitoring.")
                                        return False
                        except Exception as ctypes_e:
                            logger.debug(f"[TRIGGER] Could not check minimized state via ctypes: {ctypes_e}")
                        
                        # Window is active and not minimized - continue monitoring
                        return True
                    else:
                        # Window not found or different process - stop monitoring
                        logger.critical(f"[TRIGGER-EXIT] Monitored app '{target_process}' not active (current: '{current_process}', hash: '{current_hash_id[:20] if current_hash_id else 'empty'}') → ending monitoring.")
                        return False
                        
                elif self.current_trigger_type == "MONITORED_DOC":
                    target_title = self.current_trigger_value
                    # Check if title matches
                    if current_hash_id and current_title == target_title:
                        # Window is active - check if minimized using ctypes
                        try:
                            import ctypes
                            from ctypes import wintypes
                            user32 = ctypes.windll.user32
                            hwnd = user32.GetForegroundWindow()
                            if hwnd:
                                # Check if window is minimized (IsIconic)
                                SW_MINIMIZE = 6
                                placement = wintypes.WINDOWPLACEMENT()
                                placement.length = ctypes.sizeof(placement)
                                if user32.GetWindowPlacement(hwnd, ctypes.byref(placement)):
                                    if placement.showCmd == SW_MINIMIZE:
                                        logger.critical("[TRIGGER-EXIT] Window minimized (ctypes check) → ending monitoring.")
                                        return False
                        except Exception as ctypes_e:
                            logger.debug(f"[TRIGGER] Could not check minimized state via ctypes: {ctypes_e}")
                        
                        # Window is active and not minimized - continue monitoring
                        return True
                    else:
                        # Window not found or different title - stop monitoring
                        logger.critical(f"[TRIGGER-EXIT] Monitored doc '{target_title}' not active (current: '{current_title}', hash: '{current_hash_id[:20] if current_hash_id else 'empty'}') → ending monitoring.")
                        return False
                
                elif self.current_trigger_type == "OCR_KEYWORD":
                    # For OCR triggers, check if the window where keyword was found is still active
                    if self.current_asset and self.current_asset.get("hash_id"):
                        target_hash_id = self.current_asset.get("hash_id")
                        # Check if current window matches the stored hash_id
                        if current_hash_id == target_hash_id:
                            # Window is still active - check if minimized
                            try:
                                import ctypes
                                from ctypes import wintypes
                                user32 = ctypes.windll.user32
                                hwnd = user32.GetForegroundWindow()
                                if hwnd:
                                    SW_MINIMIZE = 6
                                    placement = wintypes.WINDOWPLACEMENT()
                                    placement.length = ctypes.sizeof(placement)
                                    if user32.GetWindowPlacement(hwnd, ctypes.byref(placement)):
                                        if placement.showCmd == SW_MINIMIZE:
                                            logger.critical("[TRIGGER-EXIT] OCR keyword window minimized → ending monitoring.")
                                            return False
                            except Exception as ctypes_e:
                                logger.debug(f"[TRIGGER] Could not check minimized state via ctypes: {ctypes_e}")
                            
                            # Window is active and not minimized - continue monitoring
                            return True
                        else:
                            # Window changed - stop monitoring
                            logger.critical(f"[TRIGGER-EXIT] OCR keyword window not active (stored hash: '{target_hash_id[:20] if target_hash_id else 'empty'}', current: '{current_hash_id[:20] if current_hash_id else 'empty'}') → ending monitoring.")
                            return False
                    else:
                        # No asset info stored - can't verify window, assume active
                        logger.debug("[TRIGGER] OCR_KEYWORD trigger but no current_asset stored - assuming active")
                        return True
                else:
                    # Unknown trigger type - fail-safe: continue monitoring
                    logger.warning(f"[TRIGGER] Unknown trigger type: {self.current_trigger_type} - continuing monitoring")
                    return True
                    
            except Exception as e:
                logger.error(f"[TRIGGER] Error in hash_id fallback: {e}", exc_info=True)
                # Fail-safe: continue monitoring if we can't determine state
                return True

    async def _check_trigger_ended(self):
        """
        L2 FIX — OPTION A (Focus-insensitive monitoring):
        Monitoring ends ONLY when:
        - window truly closes (no hwnd)
        - window minimized
        - window hidden
        
        Focus changes DO NOT end monitoring.
        """
        # Allow check during warm-up (window might be closed before YOLO starts)
        # We'll still show notification even if warm-up is active
        
        if not self.monitoring_active:
            return

        # Apply new logic:
        # Monitoring ends ONLY when:
        # - window truly closes (no hwnd)
        # - window minimized
        # - window hidden
        #
        # Focus changes DO NOT end monitoring.

        # Check if trigger is still active
        is_active = self._is_trigger_active()
        
        if is_active:
            self._trigger_grace_counter = 0
            return

        # Window appears inactive — begin grace countdown (reduced from 3 to 1 for faster response)
        self._trigger_grace_counter += 1
        logger.critical(f"[GRACE] L2: Window inactive detected - grace_counter={self._trigger_grace_counter}/1")

        # Capture trigger info early (before stopping) - use actual current values
        trigger_type = self.current_trigger_type
        trigger_value = self.current_trigger_value
        
        # Debug: Log what we're reading
        logger.debug(f"[CHECK-TRIGGER-ENDED] Reading trigger info: type={trigger_type}, value={trigger_value}, current_asset={self.current_asset is not None}")
        
        # If trigger info is missing, try to infer from current_asset or use defaults
        if not trigger_type:
            if self.current_asset:
                # Try to infer from asset type
                asset_type = self.current_asset.get("asset_type", "")
                if asset_type == "OCR_KEYWORD":
                    trigger_type = "OCR_KEYWORD"
                else:
                    trigger_type = "MONITORING LIST"
            else:
                trigger_type = "MONITORING LIST"
        
        if not trigger_value:
            if self.current_asset:
                # Use asset name as fallback
                trigger_value = self.current_asset.get("asset_name", "Unknown")
            else:
                trigger_value = "Unknown"
        
        # For OCR_KEYWORD triggers, enhance the notification with window context
        if trigger_type == "OCR_KEYWORD" and self.current_asset:
            # Use window title/path from current_asset for better context
            window_title = self.current_asset.get("asset_name", "")
            file_path = self.current_asset.get("file_path", "")
            keyword_text = trigger_value  # Original keyword
            
            if window_title and window_title != "Unknown" and window_title != keyword_text:
                # Show both keyword and window: "keyword (window title)"
                trigger_value = f"{keyword_text} ({window_title})"
            elif file_path and file_path != keyword_text:
                # Fallback to file path if title not available
                trigger_value = f"{keyword_text} ({file_path})"
            # If window_title is same as keyword or empty, just use keyword
        
        # Show notification immediately when window is detected as inactive (don't wait for grace period)
        # Only show once per monitoring session
        if self._trigger_grace_counter == 1 and self.monitoring_active:
            try:
                self.notification_manager.show_monitoring_ended(trigger_type, trigger_value)
                logger.critical(f"[L2] ✅ Notification shown immediately - trigger_type={trigger_type}, trigger_value={trigger_value}")
            except Exception as e:
                logger.error(f"[L2] Failed to show immediate notification: {e}", exc_info=True)

        # Stop after grace period (1 iteration = immediate stop)
        if self._trigger_grace_counter >= 1:
            logger.critical("[L2] Trigger window closed/minimized → stopping monitoring.")
            self._trigger_grace_counter = 0
            
            # CRITICAL FIX: Set monitoring_active=False BEFORE calling _stop_monitoring
            # This prevents infinite loop where _check_trigger_ended keeps being called
            if self.monitoring_active:
                self.monitoring_active = False
                logger.debug("[L2] Set monitoring_active=False to prevent loop")
            
            try:
                await self._stop_monitoring()
            except Exception as e:
                logger.error(f"[L2] Error in _stop_monitoring: {e}", exc_info=True)
            logger.exception("[L2] Error while stopping monitoring after trigger ended")
    
    def _pause_ocr(self):
        """
        Pause OCR engine (used when excluded asset detected).
        No notification, just silent pause.
        """
        if self.ocr_running:
            from PyQt5.QtCore import QThread
            logger.critical(
                "[DESTRUCTOR TRACE] Orchestrator calling monitoring_agent.stop_ocr() from _pause_ocr, thread=%s",
                QThread.currentThread()
            )
            async def _wrapped_ocr_stop():
                try:
                    await self.monitoring_agent.stop_ocr()
                except Exception as e:
                    import traceback
                    traceback.print_exc()
                    logger.error(f"[FATAL] OCR stop crashed: {e}")
            
            self._safe_create_task(_wrapped_ocr_stop(), task_name="StopOCR")
            self.ocr_running = False
    
    async def _stop_monitoring_if_active(self):
        """
        Stop monitoring immediately (used when excluded asset detected).
        No notification, no state clearing beyond stopping engines.
        """
        from PyQt5.QtCore import QThread
        import traceback
        
        logger.critical(
            "[DESTRUCTOR TRACE] Orchestrator attempting STOP operation: func=_stop_monitoring_if_active, thread=%s",
            QThread.currentThread()
        )
        logger.critical(
            "[DESTRUCTOR TRACE] STACK:\n%s",
            "".join(traceback.format_stack())
        )
        
        # Block stop during YOLO warm-up
        if getattr(self.monitoring_agent, "yolo_warming_up", False):
            # logger.debug("[Orchestrator] Stop deferred - YOLO warming up")
            return
        
        # Check if YOLO session is active (more reliable than yolo_running)
        if self.engine.is_running():
            import time
            current_time = time.time()
            
            # Strong conditions: MUST NOT stop unless ALL are true
            # 1. Worker is ready (warm-up complete)
            if not getattr(self.monitoring_agent, "yolo_ready", False):
                # logger.debug("[MonitoringOrchestrator] Skipping stop_yolo() - worker not ready (warm-up in progress)")
                return
            
            # 2. Debounce: at least 2 seconds since last active
            if current_time - self.monitoring_agent.yolo_last_seen < 2.0:
                # logger.debug(f"[MonitoringOrchestrator] Skipping stop_yolo() - debounce active (last seen {current_time - self.monitoring_agent.yolo_last_seen:.2f}s ago)")
                return
            
            # REMOVED: engine.stop() - engine should only be stopped during orchestrator shutdown
            # Setting yolo_running = False is sufficient for state tracking
            self.yolo_running = False
        
        # Stop blur if active
        if self.blur_manager.is_blurring():
            await self.blur_manager.stop_blur()
    
    async def _stop_monitoring(self):
        """
        Stop monitoring: stop YOLO, resume OCR, show notification.
        Used for normal monitoring end (not exclusion).
        """
        from PyQt5.QtCore import QThread
        import traceback
        
        logger.critical(
            "[DESTRUCTOR TRACE] Orchestrator attempting STOP operation: func=_stop_monitoring, thread=%s",
            QThread.currentThread()
        )
        logger.critical(
            "[DESTRUCTOR TRACE] STACK:\n%s",
            "".join(traceback.format_stack())
        )
        
        # CRITICAL FIX: Check if already stopped to prevent duplicate processing
        if not self.monitoring_active:
            logger.debug("[STOP-MONITORING] Already stopped, skipping")
            return
        
        # CRITICAL: Capture trigger info BEFORE any early returns or state clearing
        trigger_type = self.current_trigger_type or "MONITORING LIST"
        trigger_value = self.current_trigger_value or "Unknown"
        
        logger.critical(f"[STOP-MONITORING] Stopping monitoring - trigger_type={trigger_type}, trigger_value={trigger_value}")
        
        # CRITICAL FIX: Actually stop the engine/webcam
        # Stop YOLO engine (this closes the webcam)
        if self.engine and self.engine.is_running():
            import time
            current_time = time.time()
            
            # Check if worker is ready (warm-up complete)
            yolo_ready = getattr(self.monitoring_agent, "yolo_ready", False)
            
            # Check debounce: at least 2 seconds since last active
            time_since_last_seen = current_time - self.monitoring_agent.yolo_last_seen
            
            # Only skip if warm-up is active AND debounce is active
            # Otherwise, force stop (user closed window, we must stop)
            if not yolo_ready and time_since_last_seen < 2.0:
                logger.debug(f"[STOP-MONITORING] Warm-up active and debounce active - will stop anyway (user closed window)")
            
            # CRITICAL: Always stop the engine when monitoring ends
            # This closes the webcam and releases resources
            try:
                self.engine.stop()
                logger.info("[STOP-MONITORING] Engine stopped (webcam closed)")
            except Exception as e:
                logger.error(f"[STOP-MONITORING] Error stopping engine: {e}", exc_info=True)
            
            self.yolo_running = False
        
        # Stop blur if active
        if self.blur_manager.is_blurring():
            await self.blur_manager.stop_blur()
        
        # Resume OCR (YOLO stopped)
        if not self.ocr_running:
            await self.monitoring_agent.start_ocr()
            self.ocr_running = True
        
        # Show notification ONCE (notification was already shown in _check_trigger_ended if needed)
        # Only show here if it wasn't shown earlier
        try:
            self.notification_manager.show_monitoring_ended(trigger_type, trigger_value)
            logger.critical(f"[STOP-MONITORING] ✅ Notification shown - trigger_type={trigger_type}, trigger_value={trigger_value}")
        except Exception as e:
            logger.error(f"[STOP-MONITORING] Failed to show notification: {e}", exc_info=True)
        
        # Clear state AFTER notification
        self.monitoring_active = False
        self.current_trigger_type = None
        self.current_trigger_value = None
        self.current_asset = None
    
    async def _load_config_from_backend(self):
        """
        Load configuration from backend:
        - Monitoring settings (YOLO/OCR thresholds, intervals, etc.)
        - OCR keywords
        - Monitored applications
        - Monitored documents
        - Excluded applications
        - Excluded documents
        """
        try:
            # Load monitoring settings first (so they can be applied to modules)
            await self._load_settings_from_backend()
            
            # Load OCR keywords
            # Note: This requires employee endpoint - for now using admin endpoint pattern
            # In production, create employee-specific endpoint
            keywords = await run_sync(BackendOCRMonitoring.fetch_ocr_keywords)
            self.ocr_keywords = keywords if keywords else []
            logger.info(f"[MonitoringOrchestrator] Loaded {len(self.ocr_keywords)} OCR keywords")
            
            # Pass keywords to MonitoringAgent (from ocr_keywords table)
            self.monitoring_agent.set_ocr_keywords(self.ocr_keywords)
            
            # Load monitored applications
            apps = await run_sync(BackendAppMonitoring.fetch_apps)
            self.monitored_apps = apps if apps else []
            logger.info(f"[MonitoringOrchestrator] Loaded {len(self.monitored_apps)} monitored applications")
            # Sync to engine
            self.engine.set_monitored_apps(self.monitored_apps)
            # Force a trigger check on next loop
            self._last_debug_log = 0
            
            # Load monitored documents
            docs = await run_sync(BackendDocMonitoring.fetch_documents)
            self.monitored_docs = docs if docs else []
            logger.info(f"[MonitoringOrchestrator] Loaded {len(self.monitored_docs)} monitored documents")
            # Sync to engine
            self.engine.set_monitored_docs(self.monitored_docs)
            # Force a trigger check on next loop
            self._last_debug_log = 0
            
            # Load excluded applications
            excluded_apps = await run_sync(BackendAppMonitoring.fetch_excluded_employee)
            excluded_app_hashes = {app.get("hash_id") for app in excluded_apps if app.get("hash_id")}
            
            # Load excluded documents
            excluded_docs = await run_sync(BackendDocMonitoring.fetch_excluded_documents_employee)
            excluded_doc_hashes = {doc.get("hash_id") for doc in excluded_docs if doc.get("hash_id")}
            
            # Combine all excluded hashes
            self.excluded_hashes = excluded_app_hashes | excluded_doc_hashes
            
            # Update monitoring agent with excluded hashes
            self.monitoring_agent.set_excluded_hashes(self.excluded_hashes)
            
            logger.info(f"[MonitoringOrchestrator] Loaded {len(excluded_app_hashes)} excluded apps, "
                       f"{len(excluded_doc_hashes)} excluded docs (total: {len(self.excluded_hashes)} excluded hashes)")
            
        except Exception as e:
            logger.error(f"[MonitoringOrchestrator] Error loading config from backend: {e}", exc_info=True)
            # Use empty lists on error
            self.ocr_keywords = []
            self.monitored_apps = []
            self.monitored_docs = []
            # Sync empty lists to engine
            self.engine.set_monitored_apps(self.monitored_apps)
            self.engine.set_monitored_docs(self.monitored_docs)
            self.excluded_hashes = set()
            self.monitoring_agent.set_excluded_hashes(set())
            self.monitoring_agent.set_ocr_keywords([])  # Clear keywords on error
    
    def reload_config(self):
        """Manually reload configuration from backend."""
        self._safe_create_task(self._load_config_from_backend(), task_name="ConfigLoad")
    
    async def _load_settings_from_backend(self):
        """
        Load monitoring settings from backend and apply to all modules.
        Settings are fetched from /employee/settings/ endpoint.
        """
        # Only load settings if session is ready
        if not self.session_manager.require_session_ready():
            logger.warning("[MonitoringOrchestrator] Session not ready - skipping settings load")
            return
        
        try:
            settings_list = await run_sync(SettingsBackend.fetch_employee_settings)
            
            if not settings_list:
                logger.warning("[MonitoringOrchestrator] No settings received from backend - using defaults")
                return
            
            # Convert list of SettingsRead objects to dict for easy lookup
            settings_dict = {}
            for setting in settings_list:
                if isinstance(setting, dict):
                    key = setting.get("setting_key")
                    value = setting.get("setting_value")
                    if key and value is not None:
                        settings_dict[key] = value
            
            # Store current settings
            self.current_settings = settings_dict
            
            # Apply settings to MonitoringAgent
            self.monitoring_agent.apply_settings(settings_dict)
            
            # Apply settings to MonitoringOrchestrator
            self._apply_orchestrator_settings(settings_dict)
            
            # Apply YOLO settings to engine (mirror MonitoringAgent configuration)
            # Extract values from settings_dict or use MonitoringAgent's current values
            interval_ms = self.monitoring_agent.yolo_inference_interval_ms
            conf_threshold = self.monitoring_agent.yolo_confidence_threshold
            stable_frames = self.monitoring_agent.yolo_stable_frames
            self.engine.configure(
                interval_ms=interval_ms,
                conf_threshold=conf_threshold,
                stable_frames_required=stable_frames
            )
            
            logger.info(f"[MonitoringOrchestrator] Settings loaded and applied: {len(settings_dict)} settings")
            
        except Exception as e:
            logger.error(f"[MonitoringOrchestrator] Error loading settings from backend: {e}", exc_info=True)
            # Continue with defaults - don't crash
    
    def _apply_orchestrator_settings(self, settings: Dict) -> None:
        """
        Apply settings to MonitoringOrchestrator.
        
        Args:
            settings: Dict mapping setting_key to setting_value (as strings from backend)
        """
        try:
            # Apply loop interval (if setting exists in backend)
            if "ORCHESTRATOR_LOOP_INTERVAL" in settings:
                try:
                    new_loop_interval = int(float(settings["ORCHESTRATOR_LOOP_INTERVAL"]))
                    # Validate range: 100ms to 5000ms (0.1s to 5s)
                    if 100 <= new_loop_interval <= 5000:
                        if new_loop_interval != self.loop_interval:
                            self.loop_interval = new_loop_interval
                            if self.loop_timer and self.loop_timer.isActive():
                                safe_timer_stop(self.loop_timer, "MonitoringOrchestrator.loop_timer")
                                safe_timer_start(self.loop_timer, self.loop_interval, "MonitoringOrchestrator.loop_timer")
                            logger.info(f"[MonitoringOrchestrator] Updated loop interval to {self.loop_interval}ms")
                    else:
                        logger.warning(f"[MonitoringOrchestrator] ORCHESTRATOR_LOOP_INTERVAL out of range (100-5000ms): {new_loop_interval}, using default")
                except (ValueError, TypeError):
                    logger.warning(f"[MonitoringOrchestrator] Invalid ORCHESTRATOR_LOOP_INTERVAL: {settings.get('ORCHESTRATOR_LOOP_INTERVAL')}")
            
            # Apply trigger cooldown (if setting exists in backend)
            if "TRIGGER_COOLDOWN_SECONDS" in settings:
                try:
                    new_cooldown = float(settings["TRIGGER_COOLDOWN_SECONDS"])
                    # Validate range: 0.5s to 60.0s
                    if 0.5 <= new_cooldown <= 60.0:
                        if new_cooldown != self.trigger_cooldown:
                            self.trigger_cooldown = new_cooldown
                            logger.info(f"[MonitoringOrchestrator] Updated trigger cooldown to {self.trigger_cooldown}s")
                    else:
                        logger.warning(f"[MonitoringOrchestrator] TRIGGER_COOLDOWN_SECONDS out of range (0.5-60.0s): {new_cooldown}, using default")
                except (ValueError, TypeError):
                    logger.warning(f"[MonitoringOrchestrator] Invalid TRIGGER_COOLDOWN_SECONDS: {settings.get('TRIGGER_COOLDOWN_SECONDS')}")
            
            # Apply countdown duration (if setting exists in backend)
            if "MONITORING_START_COUNTDOWN_SECONDS" in settings:
                try:
                    new_countdown = int(float(settings["MONITORING_START_COUNTDOWN_SECONDS"]))
                    # Validate range: 1s to 10s
                    if 1 <= new_countdown <= 10:
                        if new_countdown != self.countdown_seconds:
                            self.countdown_seconds = new_countdown
                            logger.info(f"[MonitoringOrchestrator] Updated countdown duration to {self.countdown_seconds}s")
                    else:
                        logger.warning(f"[MonitoringOrchestrator] MONITORING_START_COUNTDOWN_SECONDS out of range (1-10s): {new_countdown}, using default")
                except (ValueError, TypeError):
                    logger.warning(f"[MonitoringOrchestrator] Invalid MONITORING_START_COUNTDOWN_SECONDS: {settings.get('MONITORING_START_COUNTDOWN_SECONDS')}")
            
            # Note: If backend doesn't have these settings yet, they will use defaults
            # (loop_interval=400ms, trigger_cooldown=2.0s, countdown_seconds=3)
            
        except Exception as e:
            logger.error(f"[MonitoringOrchestrator] Error applying orchestrator settings: {e}", exc_info=True)
    
    async def _refresh_settings(self):
        """
        Periodically refresh settings from backend (called by timer every 5 minutes).
        Only refreshes if session is active and monitoring is not in critical state.
        
        Uses request batcher to batch settings sync requests.
        """
        # Don't refresh if session not ready
        if not self.session_manager.require_session_ready():
            return
        
        # Enqueue settings sync request (batched, non-blocking)
        self.request_batcher.enqueue("settings_sync", {})
        
        # Also load settings directly (for immediate application)
        # Batcher handles periodic sync, but we still need immediate load for first-time setup
        try:
            await self._load_settings_from_backend()
        except Exception as e:
            logger.error(f"[MonitoringOrchestrator] Error refreshing settings: {e}", exc_info=True)
            # Continue with current settings - don't crash
    
    async def _retry_pending_uploads(self):
        """
        Periodically retry pending uploads from the offline queue.
        Called by queue_retry_timer every 1 minute.
        """
        try:
            if not hasattr(self, 'evidence_manager'):
                from frontend.employee.control.evidence_manager import get_evidence_manager
                self.evidence_manager = get_evidence_manager(parent=self)
            
            # Retry up to 5 pending items per cycle
            success_count = await self.evidence_manager.retry_pending_uploads(max_items=5)
            
            if success_count > 0:
                logger.info(f"Retried {success_count} pending upload(s) from offline queue")
            
        except Exception as e:
            logger.error(f"Error retrying pending uploads: {e}", exc_info=True)
    
    # ======================================================
    # DETECTION COOLDOWN
    # ======================================================
    
    def _in_cooldown(self) -> bool:
        """
        Check if detection cooldown is active.
        
        Returns:
            bool: True if cooldown is active, False otherwise
        """
        import time
        return (time.time() - self.last_detection_time) < self.detection_cooldown_seconds
    
    # ======================================================
    # STATE GETTERS
    # ======================================================
    
    def is_ocr_running(self) -> bool:
        """Check if OCR is running."""
        return self.ocr_running
    
    def is_yolo_running(self) -> bool:
        """Check if YOLO is running."""
        return self.yolo_running
    
    def is_monitoring_active(self) -> bool:
        """Check if monitoring is currently active."""
        return self.monitoring_active
    
    def get_current_trigger(self) -> tuple:
        """Get current trigger type and value."""
        return (self.current_trigger_type, self.current_trigger_value)
    
    # ======================================================
    # YOLO DETECTION CALLBACK HANDLERS
    # ======================================================
    
    async def _save_yolo_detection_log_and_evidence(self, detection_data: Dict) -> Optional[int]:
        """
        Save YOLO detection log and evidence via EvidenceManager.
        Returns log_id if successful, None otherwise.
        """
        logger.error("[CHECKPOINT] _save_yolo_detection_log_and_evidence ENTERED")
        print(">>> [AWS-UPLOAD] _save_yolo_detection_log_and_evidence ENTERED", flush=True)
        print(">>> [CRITICAL] Handler actually ENTERED", flush=True)
        try:
            # Check session readiness
            if not self.session_manager.require_session_ready():
                logger.error("RETURNED EARLY AT CHECKPOINT 1: session not ready")
                return None
            
            # Check if monitoring is active
            if not self.monitoring_active:
                logger.error(f"RETURNED EARLY AT CHECKPOINT 2: monitoring not active (monitoring_active={self.monitoring_active})")
                return None
            
            if not self.yolo_running:
                logger.error(f"RETURNED EARLY AT CHECKPOINT 3: yolo not running (yolo_running={self.yolo_running})")
                return None
            
            # Check exclusion (safety check)
            window_info = self.window_tracker.get_active_window_info()
            current_hash_id = window_info.get("hash_id", "")
            if current_hash_id and current_hash_id in self.excluded_hashes:
                logger.error(f"RETURNED EARLY AT CHECKPOINT 4: asset excluded (hash_id={current_hash_id})")
                return None  # Excluded asset - ignore detection
            
            # Extract frames from detection data
            webcam_frame = detection_data.get("webcam_frame")
            screenshot = detection_data.get("screenshot")
            
            # Save detection evidence via EvidenceManager
            from frontend.employee.control.evidence_manager import get_evidence_manager
            evidence_mgr = get_evidence_manager(parent=self.parent())
            
            # Get employee profile for metadata
            employee_profile = self.session_manager.get_employee_profile()
            
            if not employee_profile:
                logger.error(
                    "[MonitoringOrchestrator] CRITICAL: Employee profile not available! "
                    "Cannot log detection. This indicates an authentication issue. "
                    "Please check session manager and login flow."
                )
                return None
            
            user_id = employee_profile.get("user_id")
            device_name = employee_profile.get("device_name", socket.gethostname())
            
            # Validate metadata before proceeding
            if not user_id:
                logger.error(
                    f"[MonitoringOrchestrator] CRITICAL: user_id is None in profile! "
                    f"Profile keys: {list(employee_profile.keys())}, "
                    f"Profile: {employee_profile}. "
                    "This indicates the backend did not return user_id in profile response."
                )
                return None
            
            if not device_name:
                logger.error(f"RETURNED EARLY AT CHECKPOINT 6: invalid metadata - device_name is None or empty")
                return None
            
            # Prepare asset metadata
            # For OCR_KEYWORD triggers, use the window where keyword was found (stored in current_asset)
            # For MONITORED_APP/DOC triggers, use current_asset (set by caller)
            # Fallback to current window_info if current_asset not available
            if self.current_asset:
                asset_hash_id = self.current_asset.get("hash_id", "")
                asset_name = self.current_asset.get("asset_name", "Unknown")
            else:
                asset_hash_id = window_info.get("hash_id", "")
                asset_name = window_info.get("window_title", "Unknown")
            
            # Normalize trigger_type for backend: convert "MONITORED_APP"/"MONITORED_DOC" to "MONITORING LIST"
            trigger_type_raw = self.current_trigger_type or "MONITORING LIST"
            if trigger_type_raw in ["MONITORED_APP", "MONITORED_DOC"]:
                trigger_type_normalized = "MONITORING LIST"
            elif trigger_type_raw == "OCR_KEYWORD":
                trigger_type_normalized = "OCR"
            else:
                trigger_type_normalized = trigger_type_raw
            
            asset_metadata = {
                "hash_id": asset_hash_id,
                "asset_name": asset_name,
                "trigger_type": trigger_type_normalized,
                "confidence_score": 0.95,  # Default confidence for YOLO detections
                "user_id": user_id,
                "device_name": device_name
            }
            
            # Save detection event
            print(">>> [AWS-UPLOAD] About to call evidence_mgr.save_detection_event()", flush=True)
            print(f">>> [AWS-UPLOAD] Parameters: webcam_frame={'present' if webcam_frame else 'None'}, screenshot={'present' if screenshot else 'None'}", flush=True)
            try:
                log_id = await evidence_mgr.save_detection_event(
                    webcam_frame=webcam_frame,
                    screenshot=screenshot,
                    asset_metadata=asset_metadata
                )
                if log_id:
                    print(f">>> [SUCCESS] Logged to SQL Cloud - log_id={log_id}", flush=True)
                else:
                    print(">>> [FAIL] SQL Cloud returned None log_id", flush=True)
            except Exception as e:
                print(f">>> [FAIL] SQL Cloud Error: {e}", flush=True)
                logger.exception("[YOLO] Exception during save_detection_event")
                raise  # Re-raise to be caught by outer try-except
            
            # Start blur if asset has blur_enabled and blur not already active
            if not self.blur_manager.is_blurring():
                # Handle both boolean and string formats for blur_enabled
                blur_enabled = self.current_asset.get("blur_enabled") if self.current_asset else None
                blur_enabled_bool = False
                if blur_enabled is True:
                    blur_enabled_bool = True
                elif blur_enabled == "ENABLED" or blur_enabled == "enabled":
                    blur_enabled_bool = True
                elif isinstance(blur_enabled, bool):
                    blur_enabled_bool = blur_enabled
                # Also check screen_blurring_status (backend field name)
                elif self.current_asset and self.current_asset.get("screen_blurring_status") is True:
                    blur_enabled_bool = True
                
                if blur_enabled_bool:
                    # Use WindowTracker to get current window info for blur
                    if window_info.get("hash_id"):
                        self._safe_create_task(self.blur_manager.start_blur(window_info), task_name="StartBlur")
            
            # Cancel any pending blur stop request (phone detected again)
            self.blur_manager.cancel_stop_request()
            
            return log_id
        except Exception:
            logger.exception("[YOLO] Error saving detection log and evidence")
            return None
    
    async def _handle_phone_detected(self, detection_data: dict):
        """
        NEW LOGIC:
        This method is called by MonitoringAgent once:
        - screenshot is captured
        - webcam_frame is captured (optional)

        detection_data structure:
        {
            "webcam_frame": QImage | None,
            "screenshot": QImage,
            ... (no other required fields)
        }

        We now:
        1. Validate detection_data
        2. Forward screenshot and webcam_frame to EvidenceManager
        3. Trigger UI updates (blur mode, notifications, etc.)
        """

        if not isinstance(detection_data, dict):
            logger.error("[ORCH] _handle_phone_detected received invalid detection_data")
            return

        screenshot = detection_data.get("screenshot")
        webcam_frame = detection_data.get("webcam_frame")

        if screenshot is None:
            logger.error("[ORCH] Missing screenshot in detection_data — cannot log evidence.")
            return

        logger.critical("[ORCH] _handle_phone_detected(): screenshot=%s webcam=%s",
                        screenshot, webcam_frame)
        print(f">>> [EVIDENCE] _handle_phone_detected called: screenshot={screenshot is not None}, webcam={webcam_frame is not None}", flush=True)
        print(">>> [CRITICAL] Handler actually ENTERED", flush=True)

        # Build event context from orchestrator active monitoring state
        event_context = {
            "trigger_type": self.current_trigger_type,
            "trigger_value": self.current_trigger_value,
        }

        try:
            # Check cooldown before creating detection log
            if self._in_cooldown():
                logger.warning("[COOLDOWN] YOLO detection ignored — cooldown active")
                print(">>> [COOLDOWN] Detection ignored - cooldown active", flush=True)
                return
            
            # NEW call: evidence_data contains actual screenshot & webcam frame
            # Save detection log & evidence
            print(">>> [AWS-UPLOAD] About to call _save_yolo_detection_log_and_evidence", flush=True)
            log_id = await self._save_yolo_detection_log_and_evidence(detection_data)
            if log_id:
                print(f">>> [SUCCESS] Logged to SQL Cloud - log_id={log_id}", flush=True)
            else:
                print(">>> [FAIL] No log_id returned from _save_yolo_detection_log_and_evidence", flush=True)
            if not log_id:
                logger.warning("[YOLO] No log_id returned for detection; skipping cooldown")
                return
            
            # Start cooldown after successful log creation
            import time
            self.last_detection_time = time.time()
            logger.info(f"[COOLDOWN] Detection logged - starting {self.detection_cooldown_seconds}s cooldown")
            
        except Exception as e:
            logger.error("[ORCH] Error while saving evidence: %s", e, exc_info=True)
    
    def _check_and_restart_yolo(self):
        """Check if monitored app still visible and restart YOLO if so."""
        try:
            logger.info("[COOLDOWN] Cooldown finished - checking if restart needed")
            
            # If engine is already running, DO NOT restart it again
            if self.engine.is_running():
                logger.info("[COOLDOWN] Engine already running - no restart needed")
                return
            
            # Check if monitoring is still active
            if not self.monitoring_active:
                logger.info("[COOLDOWN] Monitoring no longer active - not restarting YOLO")
                return
            
            # Check if trigger still exists (app/doc still visible)
            window_info = self.window_tracker.get_active_window_info()
            
            if self.current_trigger_type == "MONITORED_APP":
                # Check if monitored app is still active
                active_process = window_info.get("process_name", "")
                app_still_active = False
                for app in self.monitored_apps:
                    app_name = app.get("asset_name", "")
                    if active_process and app_name.lower() in active_process.lower():
                        if app_name == self.current_trigger_value:
                            app_still_active = True
                            break
                
                if not app_still_active:
                    logger.info("[COOLDOWN] Monitored app no longer active - not restarting YOLO")
                    return
            
            elif self.current_trigger_type == "MONITORED_DOC":
                # Check if monitored doc is still active
                doc_name = window_info.get("window_title", "")
                doc_still_active = False
                for doc in self.monitored_docs:
                    doc_name_monitored = doc.get("asset_name", "")
                    if doc_name and doc_name_monitored.lower() in doc_name.lower():
                        if doc_name_monitored == self.current_trigger_value:
                            doc_still_active = True
                            break
                
                if not doc_still_active:
                    logger.info("[COOLDOWN] Monitored doc no longer active - not restarting YOLO")
                    return
            
            # Trigger still active - restart YOLO
            logger.info("[COOLDOWN] Trigger still active - restarting YOLO")
            # Show notification (no countdown needed - already waited 10s)
            self.notification_manager.show_monitoring_starting(
                self.current_trigger_type,
                self.current_trigger_value,
                countdown=0  # No countdown - already waited during cooldown
            )
            # Set active trigger before restart
            try:
                from frontend.employee.engine.events import TriggerType
                if isinstance(self.current_trigger_type, str):
                    trigger_type_enum = TriggerType.MONITORED_APP
                    if self.current_trigger_type == "MONITORED_APP":
                        trigger_type_enum = TriggerType.MONITORED_APP
                    elif self.current_trigger_type == "MONITORED_DOC":
                        trigger_type_enum = TriggerType.MONITORED_DOC
                    elif self.current_trigger_type == "OCR_KEYWORD":
                        trigger_type_enum = TriggerType.OCR_KEYWORD
                else:
                    trigger_type_enum = self.current_trigger_type
                
                self.engine.set_active_trigger(
                    trigger_type_enum,
                    self.current_trigger_value
                )
            except Exception as e:
                logger.error(f"[ORCH] Failed to set active trigger on restart: {e}", exc_info=True)
            
            # Configure engine with current settings before restart
            self.engine.configure(
                interval_ms=self.monitoring_agent.yolo_inference_interval_ms,
                conf_threshold=self.monitoring_agent.yolo_confidence_threshold,
                stable_frames_required=self.monitoring_agent.yolo_stable_frames
            )
            # Start engine (pure-Python engine)
            self.engine.start()
            self.yolo_running = True
            
        except Exception:
            logger.exception("[COOLDOWN] Error checking and restarting YOLO")
    
    async def _handle_phone_lost(self):
        """
        Handle YOLO phone lost callback.
        Called when YOLO loses phone detection.
        """
        if not self.monitoring_active or not self.yolo_running:
            return
        
        # Request blur manager to stop (with debounce - respects existing debounce logic)
        if self.blur_manager.is_blurring():
            self.blur_manager.request_stop_blur()
        
        # Note: We don't stop monitoring here - monitoring continues
        # until the trigger itself ends (app closes, keyword disappears, etc.)
        # The blur manager's debounce logic will handle smooth transitions
        
        # Cleanup after phone lost
        self._cleanup_after_lost()
    
    def _cleanup_after_lost(self):
        """Pure cleanup — no QThread lifecycle involved."""
        self.current_trigger_type = None
        self.current_trigger_value = None
    
    @pyqtSlot()
    def _process_post_upload_queue(self):
        """
        Process post-upload actions from the queue.
        Called from worker thread via QMetaObject.invokeMethod (no-arg method).
        Retrieves data from module-level queue and calls _handle_post_upload_actions.
        """
        global _post_upload_queue
        
        logger.critical(f"[POST-UPLOAD] 🔵 _process_post_upload_queue() ENTERED")
        
        # LAYER 5: Verify orchestrator is still alive before processing
        try:
            if not hasattr(self, 'objectName'):
                logger.error("[POST-UPLOAD] ❌ Orchestrator deleted in _process_post_upload_queue - cannot process")
                return
        except RuntimeError as e:
            logger.error(f"[POST-UPLOAD] ❌ RuntimeError in _process_post_upload_queue: {e} - orchestrator deleted")
            return
        
        try:
            # Drain all pending items from queue
            processed_count = 0
            while True:
                try:
                    data_package = _post_upload_queue.get_nowait()
                    log_id = data_package["log_id"]
                    metadata = data_package["metadata"]
                    evidence_package = data_package["evidence_package"]
                    
                    logger.critical(f"[POST-UPLOAD] 🔵 Processing queued action #{processed_count + 1} - log_id={log_id}")
                    try:
                        self._handle_post_upload_actions(log_id, metadata, evidence_package)
                        processed_count += 1
                        logger.critical(f"[POST-UPLOAD] 🔵 Successfully processed action - log_id={log_id}")
                    except Exception as handle_e:
                        logger.error(f"[POST-UPLOAD] ❌ Error in _handle_post_upload_actions for log_id={log_id}: {handle_e}", exc_info=True)
                except queue.Empty:
                    break
            
            if processed_count > 0:
                logger.critical(f"[POST-UPLOAD] 🔵 Processed {processed_count} post-upload action(s)")
            else:
                logger.warning("[POST-UPLOAD] ⚠️ _process_post_upload_queue() called but queue was empty")
        except Exception as e:
            logger.error(f"[POST-UPLOAD] ❌ Error processing post-upload queue: {e}", exc_info=True)
    
    @pyqtSlot(int, dict, dict)
    def _handle_post_upload_actions(self, log_id: int, metadata: dict, evidence_package: dict):
        """
        Handle post-upload actions after successful database log creation.
        Called from worker thread via QMetaObject.invokeMethod.
        
        This method:
        1. Starts blur if enabled for the current asset
        2. Cancels any pending blur stop requests
        3. Shows notifications (if needed)
        
        Args:
            log_id: Detection log ID from database
            metadata: Metadata dict with trigger_type, trigger_value, etc.
            evidence_package: Original evidence package (for reference)
        """
        logger.critical(f"[POST-UPLOAD] 🎯 Handling post-upload actions - log_id={log_id}")
        
        # LAYER 5: Safe execution - verify orchestrator is still alive
        try:
            # Verify orchestrator is still alive
            if not hasattr(self, 'objectName'):
                logger.error("[POST-UPLOAD] ❌ Orchestrator object deleted - cannot process post-upload actions")
                return
            
            logger.critical("[POST-UPLOAD] ✅ Orchestrator is alive - proceeding")
        except RuntimeError as e:
            logger.error(f"[POST-UPLOAD] ❌ RuntimeError checking orchestrator: {e} - object was deleted")
            return
        except Exception as e:
            logger.error(f"[POST-UPLOAD] ❌ Error checking orchestrator: {e}", exc_info=True)
            return
        
        try:
            # Validate monitoring state
            if not self.monitoring_active:
                logger.warning("[POST-UPLOAD] Monitoring not active - skipping post-upload actions")
                return
            
            # Get current window info for blur
            window_info = self.window_tracker.get_active_window_info()
            current_hash_id = window_info.get("hash_id", "")
            
            # Check exclusion
            if current_hash_id and current_hash_id in self.excluded_hashes:
                logger.warning(f"[POST-UPLOAD] Asset excluded (hash_id={current_hash_id}) - skipping blur")
                return
            
            # Start blur if asset has blur_enabled and blur not already active
            if not self.blur_manager.is_blurring():
                # Handle both boolean and string formats for blur_enabled
                blur_enabled = self.current_asset.get("blur_enabled") if self.current_asset else None
                blur_enabled_bool = False
                if blur_enabled is True:
                    blur_enabled_bool = True
                elif blur_enabled == "ENABLED" or blur_enabled == "enabled":
                    blur_enabled_bool = True
                elif isinstance(blur_enabled, bool):
                    blur_enabled_bool = blur_enabled
                # Also check screen_blurring_status (backend field name)
                elif self.current_asset and self.current_asset.get("screen_blurring_status") is True:
                    blur_enabled_bool = True
                
                if blur_enabled_bool:
                    # Use WindowTracker to get current window info for blur
                    if window_info.get("hash_id"):
                        logger.critical(f"[POST-UPLOAD] 🔵 Starting blur for hash_id={window_info.get('hash_id')}")
                        self._safe_create_task(self.blur_manager.start_blur(window_info), task_name="StartBlur")
                    else:
                        logger.warning("[POST-UPLOAD] No hash_id in window_info - cannot start blur")
                else:
                    logger.info("[POST-UPLOAD] Blur not enabled for this asset")
            else:
                logger.info("[POST-UPLOAD] Blur already active - skipping start")
            
            # Cancel any pending blur stop request (phone detected again)
            self.blur_manager.cancel_stop_request()
            
            # NOTE: Detection notification is already shown immediately in BRIDGE handler (line 959)
            # No need to show it again here - it would cause duplicate notifications
            
            # Start cooldown after successful log creation
            logger.critical(f"[POST-UPLOAD] ✅ Post-upload actions completed - log_id={log_id}")
            import time
            self.last_detection_time = time.time()
            logger.info(f"[POST-UPLOAD] Cooldown started for {self.detection_cooldown_seconds}s")
            
            logger.critical(f"[POST-UPLOAD] ✅ Post-upload actions completed - log_id={log_id}")
            
        except Exception as e:
            logger.error(f"[POST-UPLOAD] Error handling post-upload actions: {e}", exc_info=True)
    
    async def _handle_ocr_keyword_detected(
        self,
        keyword_text: str,
        keyword_id: int,
        screenshot: QImage,  # Screenshot is captured but not used for logging (YOLO handles that)
    ):
        """
        Handle OCR keyword detection:
        - OCR acts as a fallback trigger (not relying on admin monitored list)
        - When keyword is found, trigger YOLO monitoring
        - Window info where keyword was found is stored for later use when YOLO detects phone
        - NO logging or evidence saving here - that's YOLO's job when it detects a phone
        """
        logger.info(f"[OCR-HANDLER] ✅ Received keyword detection: '{keyword_text}' (id={keyword_id})")
        try:
            # Check if already monitoring (don't trigger multiple times)
            if self.monitoring_active or self.engine.is_running():
                logger.debug("[OCR] Monitoring already active - ignoring OCR keyword detection")
                return
            
            # Check session readiness
            if not self.session_manager.require_session_ready():
                logger.warning("[OCR] Session not ready; skipping OCR keyword trigger")
                return
            
            # Get current window info where keyword was found
            window_info = self.window_tracker.get_active_window_info()
            current_hash_id = window_info.get("hash_id", "")
            
            # Check excluded assets
            if current_hash_id and current_hash_id in self.excluded_hashes:
                logger.debug("[OCR] Keyword found in excluded asset; ignoring trigger")
                return
            
            # Check cooldown (prevent rapid re-triggering)
            import time
            current_time = time.time()
            if current_time - self.last_trigger_time < self.trigger_cooldown:
                logger.debug("[OCR] Trigger cooldown active - ignoring OCR keyword detection")
                return
            
            logger.info(f"[OCR] Keyword detected: '{keyword_text}' - triggering YOLO monitoring")
            logger.info(f"[OCR] Window where keyword found: {window_info.get('window_title', 'Unknown')} (hash_id: {current_hash_id[:16] if current_hash_id else 'NONE'}...)")
            
            # Update yolo_last_seen to prevent premature stop
            self.monitoring_agent.yolo_last_seen = current_time
            
            # Trigger monitoring - window info will be stored in _start_monitoring when trigger_type is OCR_KEYWORD
            try:
                logger.critical(f"[MonitoringOrchestrator] About to call _start_monitoring for OCR_KEYWORD: {keyword_text}")
                await self._start_monitoring("OCR_KEYWORD", keyword_text)
                logger.critical(f"[MonitoringOrchestrator] _start_monitoring completed for OCR_KEYWORD: {keyword_text}")
                self.last_trigger_time = current_time
            except Exception as e:
                logger.critical(f"[MonitoringOrchestrator] CRITICAL EXCEPTION in _start_monitoring for OCR_KEYWORD: {e}", exc_info=True)
                import traceback
                logger.critical(f"[MonitoringOrchestrator] Full traceback:\n{traceback.format_exc()}")
            
        except Exception:
            logger.exception("[OCR] Error while handling OCR keyword detected")
    
    # ------------------------------------------------------------------
    # Engine Bridge Event Handlers (wrappers that convert events to existing handler format)
    # ------------------------------------------------------------------
    
    def _handle_phone_detected_event(self, event):
        """
        Handle PhoneDetectedEvent from the pure-python engine.
        IMPORTANT:
        - The engine handles detection only.
        - MonitoringAgent handles EVIDENCE CAPTURE (screenshot + webcam_frame).
        - The engine now provides the webcam_frame in the event (the exact frame YOLO analyzed).
        - We convert the numpy BGR frame to QImage and pass it to MonitoringAgent.
        """
        logger.critical("[ORCH] _on_engine_phone_detected: event=%s", event)
        print("[ORCH] phoneDetected handler called:", event)
        print(f">>> [HANDLER] _handle_phone_detected_event called: event={event}, has_webcam_frame={event.webcam_frame is not None if hasattr(event, 'webcam_frame') else 'N/A'}", flush=True)
        print(">>> [CRITICAL] Handler actually ENTERED", flush=True)

        from frontend.employee.engine.events import PhoneDetectedEvent
        if not isinstance(event, PhoneDetectedEvent):
            logger.warning("[ORCHESTRATOR] Invalid event type in _handle_phone_detected_event")
            print(">>> [ERROR] Invalid event type", flush=True)
            return

        # Extract and convert webcam_frame from event (numpy BGR -> QImage)
        webcam_frame_qimage = None
        if event.webcam_frame is not None:
            try:
                import numpy as np
                import cv2
                from PyQt5.QtGui import QImage
                
                # Convert BGR to RGB (OpenCV uses BGR, QImage uses RGB)
                rgb_frame = cv2.cvtColor(event.webcam_frame, cv2.COLOR_BGR2RGB)
                height, width, channels = rgb_frame.shape
                bytes_per_line = channels * width
                
                # Create QImage from numpy array
                webcam_frame_qimage = QImage(
                    rgb_frame.data,
                    width,
                    height,
                    bytes_per_line,
                    QImage.Format_RGB888
                ).copy()  # Make a copy to ensure data persists
                
                logger.info(
                    "[ORCH] Converted webcam_frame from event: shape=%s -> QImage size=%dx%d",
                    event.webcam_frame.shape,
                    webcam_frame_qimage.width(),
                    webcam_frame_qimage.height()
                )
                print(f">>> [HANDLER] Webcam frame converted: {webcam_frame_qimage.width()}x{webcam_frame_qimage.height()}", flush=True)
            except Exception as e:
                logger.error(
                    "[ORCH] Failed to convert webcam_frame from event to QImage: %s",
                    e,
                    exc_info=True
                )
                print(f">>> [ERROR] Failed to convert webcam_frame: {e}", flush=True)
                # Continue without webcam frame - screenshot will still be captured
        else:
            logger.error(
                "[ORCH] CRITICAL: PhoneDetectedEvent has no webcam_frame! "
                "This means the engine did not attach the detection frame. "
                "Evidence will be incomplete (screenshot only, no webcam frame)."
            )
            print(">>> [ERROR] PhoneDetectedEvent has no webcam_frame!", flush=True)

        # Trigger MonitoringAgent to capture evidence.
        # Pass the converted QImage frame from the event (thread-safe, no hardware access).
        print(f">>> [TASK] Creating task for monitoring_agent._handle_phone_detected (webcam_frame={'present' if webcam_frame_qimage else 'None'})", flush=True)
        task = self._safe_create_task(
            self.monitoring_agent._handle_phone_detected(webcam_frame=webcam_frame_qimage),
            task_name="EnginePhoneDetected_viaMonitoringAgent"
        )
        if task is None:
            logger.critical("[ORCH] CRITICAL: Failed to create async task for phone detection!")
            print(">>> [CRITICAL] Failed to create async task!", flush=True)
        else:
            print(f">>> [TASK] Async task created successfully: {task}", flush=True)
    
    def _handle_phone_lost_event(self, event):
        """
        Handle PhoneLostEvent from engine (via thread-safe callback).
        Calls existing async handler.
        """
        logger.critical("[ORCH] _on_engine_phone_lost: event=%s", event)
        print("[ORCH] phoneLost handler called:", event)
        
        
        from frontend.employee.engine.events import PhoneLostEvent
        
        if not isinstance(event, PhoneLostEvent):
            logger.warning("[ORCHESTRATOR] Invalid event type in _handle_phone_lost_event")
            return
        
        # Call existing async handler
        self._safe_create_task(
            self._handle_phone_lost(),
            task_name="EnginePhoneLost"
        )
    
    def _handle_ocr_keyword_event(self, event):
        """
        Handle OcrKeywordDetectedEvent from engine (via thread-safe callback).
        Converts event to parameters expected by existing handler.
        """
        print("[ORCH] ocrKeywordDetected handler called:", event)
        
        
        from frontend.employee.engine.events import OcrKeywordDetectedEvent
        from PyQt5.QtGui import QImage
        
        if not isinstance(event, OcrKeywordDetectedEvent):
            logger.warning("[ORCHESTRATOR] Invalid event type in _handle_ocr_event")
            return
        
        # For now, create empty QImage as placeholder
        # When engine provides screenshot, we'll load it here
        screenshot = QImage()
        
        # Note: keyword_id is not available in event yet, using 0 as placeholder
        # This will be improved when engine provides full OCR metadata
        keyword_id = 0
        
        # Call existing async handler
        self._safe_create_task(
            self._handle_ocr_keyword_detected(
                keyword_text=event.keyword_text,
                keyword_id=keyword_id,
                screenshot=screenshot
            ),
            task_name="EngineOCRKeyword"
        )
    
    # FP DIALOG SYSTEM DISABLED - Method kept for reference but unused
    def _on_fp_result_ready_DISABLED(self, result: Dict):
        """
        Slot called by FalsePositiveManager when FP dialog is closed.
        Expected keys in `result`:
          - type: "YOLO" or "OCR"
          - is_fp: bool
          - log_id: int (for YOLO)
          - keyword_id: int (for OCR)
          - asset_context: dict
          - comment: Optional[str]
        """
        try:
            fp_type = result.get("type")
            is_fp = result.get("is_fp", False)
            asset_context = result.get("asset_context") or {}
            logger.info("[FP] Result received: %s", result)
            
            # ==================== OCR FALSE POSITIVE ==========================
            if fp_type == "OCR":
                keyword_id = result.get("keyword_id")
                if is_fp and keyword_id:
                    async def _submit_ocr_fp():
                        try:
                            await self.fp_manager.submit_ocr_fp_async(
                    keyword_id=keyword_id,
                                asset_context=asset_context,
                                comment=result.get("comment"),
                            )
                            logger.info("[FP] OCR false positive submitted successfully")
                        except Exception:
                            logger.exception("[FP] Failed to submit OCR false positive")
                    
                    self._safe_create_task(_submit_ocr_fp(), task_name="SubmitOCRFP")
                
                # Optionally restart OCR after handling FP result
                if getattr(self, "monitoring_active", False) and not getattr(self, "yolo_running", False):
                    try:
                        self._safe_create_task(self.monitoring_agent.start_ocr(), task_name="RestartOCRAfterFP")
                    except Exception:
                        logger.exception("[FP] Failed to restart OCR after OCR FP")
            
            # ==================== YOLO FALSE POSITIVE =========================
            elif fp_type == "YOLO":
                log_id = result.get("log_id")
                if is_fp and log_id:
                    async def _submit_yolo_fp():
                        try:
                            await self.fp_manager.submit_yolo_fp_async(
                                log_id=log_id,
                                asset_context=asset_context,
                                comment=result.get("comment"),
                            )
                            logger.info("[FP] YOLO false positive submitted successfully")
                        except Exception:
                            logger.exception("[FP] Failed to submit YOLO false positive")
                    
                    self._safe_create_task(_submit_yolo_fp(), task_name="SubmitYOLOFP")
            
            else:
                logger.warning("[FP] Unknown FP result type: %s", fp_type)
            
            # FP RESUME LOGIC REMOVED - FP dialog system is disabled
            # YOLO restart is handled by cooldown system in _check_and_restart_yolo()
        except Exception:
            logger.exception("[FP] Error while handling FP result")


def reset_monitoring_orchestrator():
    """
    Reset the global orchestrator instance.

    WARNING: Intended for TESTS ONLY.
    Do NOT call this from production code; it will tear down the entire monitoring stack.
    """
    global _orchestrator_instance
    if _orchestrator_instance:
        logger.critical("[LIFETIME] reset_monitoring_orchestrator called — stopping and dropping instance")
        try:
            _orchestrator_instance.stop()
        except Exception as e:
            logger.error("[LIFETIME] Error while stopping orchestrator during reset: %r", e)
    _orchestrator_instance = None
    logger.critical("[LIFETIME] reset_monitoring_orchestrator — instance cleared")

