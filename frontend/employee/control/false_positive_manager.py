# ======================================================
# frontend/employee/control/false_positive_manager.py
# False Positive Manager for Employee Agent
# Handles OCR keyword and YOLO detection false positive feedback
# ======================================================

import asyncio
import time
from typing import Optional, Dict
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QWidget, QApplication
)
from PyQt5.QtGui import QFont
from PyQt5.QtCore import Qt, QTimer, QObject, pyqtSignal, QMetaObject
from backend.api_client.backend_ocr import BackendOCRMonitoring
from backend.api_client.backend_detection_log import DetectionLogsBackend
from backend.enums import FP_source
from frontend.employee.utils.logger import get_logger
from frontend.employee.utils.thread_debug import log_qobject_thread
from frontend.employee.utils.qt_safe import safe_timer_start, safe_timer_stop

logger = get_logger(__name__)

APP_FONT = "MS Shell Dlg 2"
COOLDOWN_SECONDS = 300  # 5 minutes


# ======================================================
# FALSE POSITIVE DIALOG
# ======================================================

class FalsePositiveDialog(QDialog):
    """
    Lightweight dialog for collecting false positive feedback.
    Non-blocking, shows after monitoring has started.
    """
    
    def __init__(self, message: str, fp_type: str, parent=None):
        super().__init__(QApplication.activeWindow())
        log_qobject_thread("FalsePositiveDialog.__init__", self)
        self.fp_type = fp_type  # "OCR" or "YOLO"
        self.result_choice = None  # "yes" or "no"
        
        self.setWindowTitle("False Positive Feedback")
        self.setMinimumSize(400, 200)
        self.setStyleSheet("""
            QDialog {
                background-color: white;
                border-radius: 8px;
            }
        """)
        
        self._build_ui(message)
        
        # Make sure dialog is visible and on top
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setModal(False)  # non-blocking
        self.raise_()
        self.activateWindow()
    
    def _build_ui(self, message: str):
        """Build the dialog UI."""
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(25, 25, 25, 25)
        main_layout.setSpacing(20)
        
        # Message label
        message_label = QLabel(message)
        message_label.setFont(QFont(APP_FONT, 10))
        message_label.setStyleSheet("color: #1a1a1a;")
        message_label.setWordWrap(True)
        message_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        main_layout.addWidget(message_label)
        
        # Buttons
        button_layout = QHBoxLayout()
        button_layout.setSpacing(10)
        
        # "No, this is correct" button
        self.no_button = QPushButton("No, this is correct")
        self.no_button.setFont(QFont(APP_FONT, 10))
        self.no_button.setStyleSheet("""
            QPushButton {
                background-color: #6c757d;
                color: white;
                padding: 8px 16px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #5a6268;
            }
        """)
        self.no_button.clicked.connect(self._on_no_clicked)
        button_layout.addWidget(self.no_button)
        
        # "Yes, false positive" button
        self.yes_button = QPushButton("Yes, false positive")
        self.yes_button.setFont(QFont(APP_FONT, 10, QFont.Bold))
        self.yes_button.setStyleSheet("""
            QPushButton {
                background-color: #0078D7;
                color: white;
                padding: 8px 16px;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #005a9e;
            }
        """)
        self.yes_button.clicked.connect(self._on_yes_clicked)
        button_layout.addWidget(self.yes_button)
        
        main_layout.addLayout(button_layout)
    
    def _on_yes_clicked(self):
        """Handle 'Yes, false positive' button click."""
        self.result_choice = "yes"
        self.accept()
    
    def _on_no_clicked(self):
        """Handle 'No, this is correct' button click."""
        self.result_choice = "no"
        self.reject()
    
    def get_result(self) -> Optional[str]:
        return self.result_choice


# ======================================================
# FALSE POSITIVE MANAGER
# ======================================================

class FalsePositiveManager(QObject):
    """
    Manages false positive feedback dialogs for OCR and YOLO detections.
    Handles cooldown, dialog display, and backend submission.
    MUST run in the Qt main thread.
    """
    
    fp_result_ready = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        log_qobject_thread("FalsePositiveManager.__init__", self)

        self.parent = None

        # Cooldown tracking
        self._cooldown_timestamps: Dict[str, float] = {}

        # Prevent duplicate dialogs
        self._active_dialogs: Dict[str, FalsePositiveDialog] = {}

        # Keep references alive to avoid GC
        self._dialog_lifetime: list = []

        # ------------------------------------------------------
        # 🔥 POLL TIMER DISABLED (FP BYPASS MODE)
        # ------------------------------------------------------
        logger.info("[FP-MANAGER] Poll timer disabled (FP bypass mode)")
        self._poll_timer = None
        # Original code commented out - no dialogs created, no polling needed:
        # self._poll_timer = QTimer()
        # log_qobject_thread("FalsePositiveManager._poll_timer", self._poll_timer)
        # self._poll_timer.setInterval(300)
        # self._poll_timer.timeout.connect(self._poll_dialog_results)
        # safe_timer_start(self._poll_timer, 300, "FalsePositiveManager._poll_timer")
        # ------------------------------------------------------

    # ------------------------------------------------------
    # 🔥 RESTORED: POLLING FOR NON-BLOCKING DIALOGS
    # ------------------------------------------------------
    def _poll_dialog_results(self):
        """
        REQUIRED: Keeps dialogs alive and detects when they close.
        Non-modal dialogs do NOT block, so Qt may GC them instantly.
        Polling prevents silent closure.
        """
        remove_list = []
        for key, dialog in list(self._active_dialogs.items()):
            try:
                if not dialog.isVisible():
                    # Dialog closed silently
                    logger.debug(f"[FalsePositiveManager] Dialog closed silently for {key}")
                    self._handle_dialog_result(dialog, key)
                    remove_list.append(key)
            except RuntimeError:
                remove_list.append(key)

        for key in remove_list:
            if key in self._active_dialogs:
                del self._active_dialogs[key]
    # ------------------------------------------------------

    def _safe_cleanup_dialog(self, dialog, cooldown_key):
        if cooldown_key in self._active_dialogs:
            del self._active_dialogs[cooldown_key]
        
        dialog.setParent(None)
        dialog.hide()
        QMetaObject.invokeMethod(dialog, "deleteLater", Qt.QueuedConnection)

    def _register_dialog(self, dialog: "FalsePositiveDialog") -> None:
        if dialog not in self._dialog_lifetime:
            self._dialog_lifetime.append(dialog)

    def _on_dialog_finished(self, dialog: "FalsePositiveDialog") -> None:
        if dialog in self._dialog_lifetime:
            self._dialog_lifetime.remove(dialog)
        
        cooldown_key = getattr(dialog, "_fp_context", {}).get("cooldown_key", "")
        if cooldown_key:
            QTimer.singleShot(0, lambda d=dialog, k=cooldown_key: self._safe_cleanup_dialog(d, k))

    # ========== OPEN YOLO FP DIALOG ==========
    def open_yolo_or_ocr_fp_dialog(self, detection_context: Dict):
        fp_type = detection_context.get("type")
        if fp_type == "YOLO":
            self._open_yolo_dialog(detection_context)
        elif fp_type == "OCR":
            self._open_ocr_dialog(detection_context)

    def _open_yolo_dialog(self, detection_context: Dict):
        logger.info("[FP-MANAGER] FP dialog bypass active — auto-returning NO false positive")
        
        result = {
            "type": detection_context.get("type", "UNKNOWN"),
            "is_fp": False,  # ALWAYS consider detection correct
            "detection_context": detection_context,
            "asset_context": detection_context.get("asset_context", {}),
            "cooldown_key": f"disabled_fp_{time.time()}"
        }
        
        if result["type"] == "YOLO":
            result["log_id"] = detection_context.get("log_id")
        elif result["type"] == "OCR":
            result["keyword_id"] = detection_context.get("keyword_id")
            result["asset_context"] = detection_context.get("asset_context", {})
        
        self.fp_result_ready.emit(result)
        return

    # ========== OPEN OCR FP DIALOG ==========
    def _open_ocr_dialog(self, detection_context: Dict):
        logger.info("[FP-MANAGER] FP dialog bypass active — auto-returning NO false positive")
        
        result = {
            "type": detection_context.get("type", "UNKNOWN"),
            "is_fp": False,  # ALWAYS consider detection correct
            "detection_context": detection_context,
            "cooldown_key": f"disabled_fp_{time.time()}"
        }
        
        if result["type"] == "YOLO":
            result["log_id"] = detection_context.get("log_id")
        elif result["type"] == "OCR":
            result["keyword_id"] = detection_context.get("keyword_id")
            result["asset_context"] = detection_context.get("asset_context", {})
        
        self.fp_result_ready.emit(result)
        return

    # ========== HANDLE RESULT ==========
    def _handle_dialog_result(self, dialog: "FalsePositiveDialog", cooldown_key: str) -> None:
        if cooldown_key in self._active_dialogs:
            del self._active_dialogs[cooldown_key]
        
        result = dialog.get_result()
        context = getattr(dialog, "_fp_context", {})

        fp_type = context.get("type", "UNKNOWN")
        is_fp = (result == "yes")

        result_dict = {
            "type": fp_type,
            "is_fp": is_fp,
            "detection_context": context.get("detection_context", {}),
            "cooldown_key": cooldown_key,
        }

        if fp_type == "YOLO":
            result_dict["log_id"] = context.get("log_id")
        elif fp_type == "OCR":
            result_dict["keyword_id"] = context.get("keyword_id")
            result_dict["asset_context"] = context.get("asset_context", {})

        if is_fp:
            self._cooldown_timestamps[cooldown_key] = time.time()

        self.fp_result_ready.emit(result_dict)

        QTimer.singleShot(150, lambda d=dialog: d.deleteLater())

    # ========== BACKEND PROCESSING (ASYNC) ==========
    async def submit_ocr_fp_async(self, keyword_id: int, asset_context: Dict) -> bool:
        try:
            hash_id = asset_context.get("hash_id", "")
            asset_name = asset_context.get("asset_name", "Unknown")
            asset_type = asset_context.get("asset_type", "doc")

            if asset_type not in ["app", "doc"]:
                asset_type = "doc"

            source = FP_source.inline_confirmation.value

            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(
                None,
                BackendOCRMonitoring.transfer_false_positive,
                keyword_id,
                hash_id,
                asset_name,
                asset_type,
                source
            )

            return response.get("status") in ["transferred", "success"]
        except Exception as e:
            logger.error(f"[FalsePositiveManager] Error submitting OCR FP: {e}", exc_info=True)
            return False

    async def submit_yolo_fp_async(self, detection_context: Dict) -> bool:
        try:
            log_id = detection_context.get("log_id")
            if not log_id:
                return False

            asset_name = detection_context.get("asset_name", "Unknown")
            trigger_type = detection_context.get("trigger_type", "detection")

            notes = (
                f"Marked as false positive by employee. "
                f"Asset: {asset_name}, Trigger: {trigger_type}."
            )

            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(
                None,
                DetectionLogsBackend.mark_as_false_positive_employee,
                log_id,
                notes
            )

            return response.get("status") == "success"
        except Exception as e:
            logger.error(f"[FalsePositiveManager] Error submitting YOLO FP: {e}", exc_info=True)
            return False

    # ======================================================
    # COOL DOWN
    # ======================================================
    def can_ask_again(self, key: str) -> bool:
        if key not in self._cooldown_timestamps:
            return True
        
        last_asked = self._cooldown_timestamps[key]
        elapsed = time.time() - last_asked
        
        if elapsed >= COOLDOWN_SECONDS:
            del self._cooldown_timestamps[key]
            return True
        
        return False
    
    def clear_cooldown(self, key: Optional[str] = None):
        if key:
            if key in self._cooldown_timestamps:
                del self._cooldown_timestamps[key]
        else:
            self._cooldown_timestamps.clear()


# ======================================================
# GLOBAL INSTANCE
# ======================================================
_false_positive_manager_instance: Optional[FalsePositiveManager] = None


def get_false_positive_manager(parent=None) -> FalsePositiveManager:
    global _false_positive_manager_instance
    if _false_positive_manager_instance is None:
        _false_positive_manager_instance = FalsePositiveManager(parent=parent)
    return _false_positive_manager_instance


def reset_false_positive_manager():
    global _false_positive_manager_instance
    if _false_positive_manager_instance:
        _false_positive_manager_instance.clear_cooldown()
    _false_positive_manager_instance = None
