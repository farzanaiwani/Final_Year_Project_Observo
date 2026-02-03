# ======================================================
# frontend/employee/control/notification_manager.py
# Professional Toast Notification System for Employee Agent
# ======================================================

from typing import Optional, Dict
from PyQt5.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLabel, QApplication
from PyQt5.QtCore import (
    Qt, QTimer, QPropertyAnimation, QEasingCurve, QPoint, 
    QRect, pyqtProperty, QSequentialAnimationGroup, QParallelAnimationGroup, pyqtSlot
)
from PyQt5.QtGui import QFont, QColor, QPainter, QPen, QBrush
import math
from frontend.employee.utils.thread_debug import log_qobject_thread
from frontend.employee.utils.qt_safe import safe_timer_start, safe_timer_stop

APP_FONT = "MS Shell Dlg 2"

# Color constants for notification types
COLOR_MONITORING_START = "#0078D7"  # Blue
COLOR_MONITORING_END = "#28a745"    # Green
COLOR_WEBCAM_ERROR = "#d9534f"      # Red
COLOR_WEBCAM_RESTORED = "#28a745"   # Green
COLOR_INFO = "#0078D7"              # Blue (for informational messages)
COLOR_DETECTION = "#dc3545"         # Red (for phone detection warnings)


# ======================================================
# TOAST POPUP WIDGET
# ======================================================

class ToastPopup(QWidget):
    """
    Individual toast notification popup widget.
    Slides in from bottom-right, auto-dismisses after 4 seconds.
    """
    
    def __init__(self, message: str, color_stripe: str, parent=None):
        super().__init__(parent)
        log_qobject_thread("ToastPopup.__init__", self)
        self.message = message
        self.color_stripe = color_stripe
        self.auto_close_timer = None
        
        # Window flags for non-modal, always on top, frameless
        self.setWindowFlags(
            Qt.WindowStaysOnTopHint |
            Qt.FramelessWindowHint |
            Qt.Tool |
            Qt.WindowDoesNotAcceptFocus
        )
        
        # Make it clickable to dismiss
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setCursor(Qt.PointingHandCursor)
        
        self._build_ui()
        self._setup_animations()
        
        # Click to dismiss
        self.mousePressEvent = self._on_click
    
    def _build_ui(self):
        """Build the toast UI layout."""
        # Main container with rounded corners and shadow
        self.setFixedSize(350, 80)
        
        # Layout
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Colored stripe (left side, 6px wide)
        stripe_widget = QWidget()
        stripe_widget.setFixedWidth(6)
        stripe_widget.setStyleSheet(f"background-color: {self.color_stripe};")
        main_layout.addWidget(stripe_widget)
        
        # Message container
        message_container = QWidget()
        message_container.setStyleSheet("""
            QWidget {
                background-color: white;
                border-radius: 6px;
            }
        """)
        message_layout = QVBoxLayout(message_container)
        message_layout.setContentsMargins(15, 12, 15, 12)
        message_layout.setSpacing(4)
        
        # Message label
        self.message_label = QLabel(self.message)
        self.message_label.setFont(QFont(APP_FONT, 10))
        self.message_label.setStyleSheet("color: #1a1a1a;")
        self.message_label.setWordWrap(True)
        self.message_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        message_layout.addWidget(self.message_label)
        
        main_layout.addWidget(message_container, 1)
    
    def _setup_animations(self):
        """Setup entry and exit animations."""
        # Store initial position (will be set when showing)
        self._initial_pos = None
        self._final_pos = None
        
        # Opacity property for fade
        self._opacity = 1.0
    
    def showEvent(self, event):
        """Override showEvent to position and animate entry."""
        super().showEvent(event)
        
        # Position at bottom-right of screen
        screen = QApplication.desktop().screenGeometry()
        x = screen.width() - self.width() - 20
        y = screen.height() - self.height() - 20
        
        # Start position (below screen)
        start_y = screen.height() + 20
        self._initial_pos = QPoint(x, start_y)
        self._final_pos = QPoint(x, y)
        
        # Set initial position
        self.move(self._initial_pos)
        
        # Start entry animation
        self._animate_entry()
        
        # Start auto-close timer (4 seconds)
        self.auto_close_timer = QTimer(self)
        log_qobject_thread("ToastPopup.auto_close_timer", self.auto_close_timer)
        self.auto_close_timer.setSingleShot(True)
        self.auto_close_timer.timeout.connect(self._animate_exit)
        safe_timer_start(self.auto_close_timer, 4000, "ToastPopup.auto_close_timer")
    
    def _animate_entry(self):
        """Animate toast sliding in from bottom-right."""
        # Position animation (slide up)
        pos_anim = QPropertyAnimation(self, b"pos")
        pos_anim.setDuration(300)
        pos_anim.setEasingCurve(QEasingCurve.OutCubic)
        pos_anim.setStartValue(self._initial_pos)
        pos_anim.setEndValue(self._final_pos)
        
        # Opacity animation (fade in)
        opacity_anim = QPropertyAnimation(self, b"windowOpacity")
        opacity_anim.setDuration(300)
        opacity_anim.setStartValue(0.0)
        opacity_anim.setEndValue(1.0)
        
        # Run animations in parallel
        group = QParallelAnimationGroup(self)
        group.addAnimation(pos_anim)
        group.addAnimation(opacity_anim)
        group.start()
    
    def _animate_exit(self):
        """Animate toast fading out and sliding down."""
        # Position animation (slide down)
        screen = QApplication.desktop().screenGeometry()
        exit_y = screen.height() + 20
        exit_pos = QPoint(self.x(), exit_y)
        
        pos_anim = QPropertyAnimation(self, b"pos")
        pos_anim.setDuration(250)
        pos_anim.setEasingCurve(QEasingCurve.InCubic)
        pos_anim.setStartValue(self.pos())
        pos_anim.setEndValue(exit_pos)
        
        # Opacity animation (fade out)
        opacity_anim = QPropertyAnimation(self, b"windowOpacity")
        opacity_anim.setDuration(250)
        opacity_anim.setStartValue(1.0)
        opacity_anim.setEndValue(0.0)
        
        # Run animations in parallel
        group = QParallelAnimationGroup(self)
        group.addAnimation(pos_anim)
        group.addAnimation(opacity_anim)
        group.finished.connect(self.close)
        group.start()
    
    def _on_click(self, event):
        """Handle click to dismiss immediately."""
        if self.auto_close_timer:
            safe_timer_stop(self.auto_close_timer, "ToastPopup.auto_close_timer")
        self._animate_exit()
    
    def paintEvent(self, event):
        """Override paintEvent to add shadow effect."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        # Draw shadow (light gray, offset) - only for the message container part
        # Shadow is offset to the right and bottom
        shadow_offset = 3
        shadow_rect = QRect(
            6 + shadow_offset,  # Start after stripe
            shadow_offset,
            self.width() - 6 - shadow_offset,
            self.height() - shadow_offset
        )
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor(0, 0, 0, 25)))  # Light shadow
        painter.drawRoundedRect(shadow_rect, 6, 6)
        
        # Draw main widget background (white with rounded corners)
        # Only the message container part, stripe is separate
        main_rect = QRect(6, 0, self.width() - 6, self.height())
        painter.setBrush(QBrush(QColor(255, 255, 255)))
        painter.setPen(QPen(QColor(240, 240, 240), 1))
        painter.drawRoundedRect(main_rect, 6, 6)
    
    def closeEvent(self, event):
        """Override closeEvent to notify manager."""
        super().closeEvent(event)
        # Signal to manager that this toast is closed
        parent = self.parent()
        if parent and isinstance(parent, NotificationManager):
            parent._on_toast_closed()


# ======================================================
# NOTIFICATION MANAGER
# ======================================================

class NotificationManager(QWidget):
    """
    Manages toast notifications with queue system.
    Shows one toast at a time, queues the rest.
    """
    
    def __init__(self, parent=None):
        super().__init__(parent)
        log_qobject_thread("NotificationManager.__init__", self)
        
        # Queue system
        self._queue = []
        self._is_showing = False
        self._current_toast: Optional[ToastPopup] = None
        
        # Track active toasts for repositioning
        self._active_toasts = []
        self._toast_spacing = 90  # Vertical spacing between toasts
    
    def show_monitoring_starting(self, trigger_type: str, trigger_value: str, countdown: int = 3):
        """
        Show monitoring starting notification.
        
        Args:
            trigger_type: Type of trigger (OCR_KEYWORD, MONITORED_APP, MONITORED_DOC)
            trigger_value: Value that triggered monitoring
            countdown: Countdown seconds (default 3)
        """
        # Format message based on trigger type
        if trigger_type == "OCR_KEYWORD":
            message = f"Monitoring will start in {countdown}s for keyword: {trigger_value}"
        elif trigger_type == "MONITORED_APP":
            message = f"Monitoring will start in {countdown}s for application: {trigger_value}"
        elif trigger_type == "MONITORED_DOC":
            message = f"Monitoring will start in {countdown}s for document: {trigger_value}"
        else:
            message = f"Monitoring will start in {countdown}s for: {trigger_value}"
        
        self._enqueue_toast(message, COLOR_MONITORING_START)
    
    @pyqtSlot(str, str)
    def show_monitoring_ended(self, trigger_type: str, trigger_value: str):
        """
        Show monitoring ended notification.
        
        Args:
            trigger_type: Type of trigger that ended
            trigger_value: Value that triggered monitoring
        """
        from frontend.employee.utils.logger import get_logger
        logger = get_logger(__name__)
        logger.critical(f"[NOTIFICATION] show_monitoring_ended called - trigger_type={trigger_type}, trigger_value={trigger_value}")
        
        # Format message based on trigger type
        if trigger_type == "OCR_KEYWORD":
            # trigger_value may already include window context from orchestrator
            message = f"Monitoring ended for keyword: {trigger_value}"
        elif trigger_type == "MONITORED_APP":
            message = f"Monitoring ended for application: {trigger_value}"
        elif trigger_type == "MONITORED_DOC":
            message = f"Monitoring ended for document: {trigger_value}"
        else:
            message = f"Monitoring ended for: {trigger_value}"
        
        logger.critical(f"[NOTIFICATION] Enqueuing toast: {message}")
        self._enqueue_toast(message, COLOR_MONITORING_END)
        logger.critical(f"[NOTIFICATION] Toast enqueued successfully - queue_size={len(self._queue)}, is_showing={self._is_showing}")
    
    def show_webcam_unavailable(self):
        """Show webcam unavailable notification."""
        message = "Webcam unavailable — monitoring paused."
        self._enqueue_toast(message, COLOR_WEBCAM_ERROR)
    
    def show_webcam_restored(self):
        """Show webcam restored notification."""
        message = "Webcam restored — monitoring resumed."
        self._enqueue_toast(message, COLOR_WEBCAM_RESTORED)
    
    def show_info(self, message: str):
        """
        Show informational notification.
        
        Args:
            message: Informational message to display
        """
        self._enqueue_toast(message, COLOR_INFO)
    
    @pyqtSlot(str, str)
    def show_phone_detected(self, trigger_type: str, trigger_value: str):
        """
        Show phone detection notification.
        Can be called from any thread via QMetaObject.invokeMethod or QTimer.singleShot.
        
        Args:
            trigger_type: Type of trigger (OCR_KEYWORD, MONITORED_APP, MONITORED_DOC)
            trigger_value: Value that triggered monitoring
        """
        from frontend.employee.utils.logger import get_logger
        logger = get_logger(__name__)
        logger.critical(f"[NOTIFICATION] show_phone_detected called - trigger_type={trigger_type}, trigger_value={trigger_value}")
        
        # Format message based on trigger type
        if trigger_type == "OCR_KEYWORD":
            message = f"⚠️ Phone detected while monitoring keyword: {trigger_value}"
        elif trigger_type == "MONITORED_APP":
            message = f"⚠️ Phone detected while using application: {trigger_value}"
        elif trigger_type == "MONITORED_DOC":
            message = f"⚠️ Phone detected while viewing document: {trigger_value}"
        else:
            message = f"⚠️ Phone detected while monitoring: {trigger_value}"
        
        logger.critical(f"[NOTIFICATION] Enqueuing toast: {message}")
        self._enqueue_toast(message, COLOR_DETECTION)
        logger.critical(f"[NOTIFICATION] Toast enqueued successfully")
    
    def _enqueue_toast(self, message: str, color_stripe: str):
        """
        Enqueue a toast notification.
        
        Args:
            message: Toast message text
            color_stripe: Color for the left stripe
        """
        from frontend.employee.utils.logger import get_logger
        from PyQt5.QtCore import QMetaObject, Qt, QThread
        from PyQt5.QtWidgets import QApplication
        logger = get_logger(__name__)
        
        self._queue.append({
            "message": message,
            "color_stripe": color_stripe
        })
        
        logger.debug(f"[NOTIFICATION] Toast enqueued: '{message[:50]}...' (queue size: {len(self._queue)})")
        
        # CRITICAL: Ensure toast creation happens on main GUI thread
        # Check if we're on the main thread
        app = QApplication.instance()
        is_main_thread = app and QThread.currentThread() == app.thread()
        
        if not self._is_showing:
            try:
                if is_main_thread:
                    # Direct call if on main thread
                    self._show_next_toast()
                    logger.debug(f"[NOTIFICATION] Toast shown immediately (queue size after: {len(self._queue)})")
                else:
                    # Use QMetaObject.invokeMethod to call on main thread
                    QMetaObject.invokeMethod(
                        self,
                        "_show_next_toast",
                        Qt.QueuedConnection
                    )
                    logger.debug(f"[NOTIFICATION] Toast show scheduled on main thread (queue size: {len(self._queue)})")
            except Exception as e:
                logger.error(f"[NOTIFICATION] Failed to show toast: {e}", exc_info=True)
        else:
            logger.debug(f"[NOTIFICATION] Toast queued (already showing another toast)")
    
    @pyqtSlot()
    def _show_next_toast(self):
        """
        Show the next toast from the queue.
        Must be called on main GUI thread (use QMetaObject.invokeMethod if calling from worker thread).
        """
        from frontend.employee.utils.logger import get_logger
        from PyQt5.QtCore import QThread
        from PyQt5.QtWidgets import QApplication
        logger = get_logger(__name__)
        
        # Verify we're on the main thread
        app = QApplication.instance()
        is_main_thread = app and QThread.currentThread() == app.thread()
        if not is_main_thread:
            logger.error(f"[NOTIFICATION] CRITICAL: _show_next_toast called from worker thread! Current thread: {QThread.currentThread()}, Main thread: {app.thread() if app else None}")
            # Try to reschedule on main thread
            from PyQt5.QtCore import QMetaObject, Qt
            QMetaObject.invokeMethod(
                self,
                "_show_next_toast",
                Qt.QueuedConnection
            )
            return
        
        if not self._queue or self._is_showing:
            return
        
        # Get next toast from queue
        toast_data = self._queue.pop(0)
        self._is_showing = True
        
        try:
            # Create and show toast (must be on main thread)
            toast = ToastPopup(
                message=toast_data["message"],
                color_stripe=toast_data["color_stripe"],
                parent=self
            )
            
            self._current_toast = toast
            
            # Position toast (accounting for other active toasts)
            self._position_toast(toast)
            
            # Add to active toasts list
            self._active_toasts.append(toast)
            
            # Show toast
            toast.show()
            logger.debug(f"[NOTIFICATION] Toast shown: '{toast_data['message'][:50]}...'")
        except Exception as e:
            logger.error(f"[NOTIFICATION] Failed to create/show toast: {e}", exc_info=True)
            self._is_showing = False  # Reset flag so next toast can be shown
    
    def _position_toast(self, toast: ToastPopup):
        """
        Position toast at bottom-right, accounting for other active toasts.
        
        Args:
            toast: Toast widget to position
        """
        screen = QApplication.desktop().screenGeometry()
        base_x = screen.width() - toast.width() - 20
        base_y = screen.height() - toast.height() - 20
        
        # Calculate vertical offset based on number of active toasts
        offset_y = len(self._active_toasts) * self._toast_spacing
        
        # Position toast
        final_y = base_y - offset_y
        toast._final_pos = QPoint(base_x, final_y)
    
    def _on_toast_closed(self):
        """Handle toast close event."""
        if self._current_toast:
            # Remove from active toasts
            if self._current_toast in self._active_toasts:
                self._active_toasts.remove(self._current_toast)
            
            self._current_toast = None
        
        self._is_showing = False
        
        # Reposition remaining active toasts
        self._reposition_active_toasts()
        
        # Show next toast from queue
        self._show_next_toast()
    
    def _reposition_active_toasts(self):
        """Reposition all active toasts when one closes."""
        screen = QApplication.desktop().screenGeometry()
        base_x = screen.width() - 350 - 20  # Toast width + margin
        base_y = screen.height() - 80 - 20   # Toast height + margin
        
        for i, toast in enumerate(self._active_toasts):
            new_y = base_y - (i * self._toast_spacing)
            new_pos = QPoint(base_x, new_y)
            
            # Animate repositioning
            pos_anim = QPropertyAnimation(toast, b"pos")
            pos_anim.setDuration(200)
            pos_anim.setEasingCurve(QEasingCurve.OutCubic)
            pos_anim.setStartValue(toast.pos())
            pos_anim.setEndValue(new_pos)
            pos_anim.start()
            
            # Update final position
            toast._final_pos = new_pos
    
    def clear_all(self):
        """Clear all queued and active toasts."""
        # Clear queue
        self._queue.clear()
        
        # Close all active toasts
        for toast in self._active_toasts[:]:
            toast.close()
        
        self._active_toasts.clear()
        self._current_toast = None
        self._is_showing = False


# ======================================================
# GLOBAL INSTANCE
# ======================================================
_notification_manager_instance: Optional[NotificationManager] = None


def get_notification_manager(parent=None) -> NotificationManager:
    """
    Get the global notification manager instance.
    Creates a new instance if one doesn't exist.
    
    Args:
        parent: Parent QWidget for the notification manager
    
    Returns:
        NotificationManager: The global notification manager instance
    """
    global _notification_manager_instance
    if _notification_manager_instance is None:
        _notification_manager_instance = NotificationManager(parent=parent)
    return _notification_manager_instance


def reset_notification_manager():
    """Reset the global notification manager instance."""
    global _notification_manager_instance
    if _notification_manager_instance:
        _notification_manager_instance.clear_all()
    _notification_manager_instance = None

