# ======================================================
# frontend/employee/control/blur_manager.py
# Blur Manager for Employee Agent
# Handles window blurring during YOLO smartphone detection
# ======================================================

import asyncio
import platform
from typing import Optional, Dict
from PyQt5.QtWidgets import QWidget, QLabel, QApplication, QGraphicsBlurEffect
from PyQt5.QtCore import (
    Qt, QTimer, QObject, QRect, QPoint, QSize, pyqtSignal
)
from PyQt5.QtGui import (
    QPainter, QPixmap, QFont, QColor, QBrush, QPen,
    QImage, QScreen
)
from frontend.employee.control.window_tracker import WindowTracker
from frontend.employee.utils.logger import get_logger
from frontend.employee.utils.thread_debug import log_qobject_thread
from frontend.employee.utils.qt_safe import safe_timer_start, safe_timer_stop

logger = get_logger(__name__)

APP_FONT = "MS Shell Dlg 2"

# Blur update intervals
GEOMETRY_UPDATE_INTERVAL_MS = 300  # Update window position every 300ms
BLUR_CONTENT_UPDATE_INTERVAL_MS = 700  # Update blur content every 500-800ms (using 700ms)
DEBLUR_DEBOUNCE_MS = 400  # Debounce for stopping blur (350-500ms, using 400ms)

# Banner height
BANNER_HEIGHT = 50


# ======================================================
# BLUR OVERLAY WIDGET
# ======================================================

class BlurOverlay(QWidget):
    """
    Overlay widget that blurs the target window and shows a banner.
    Fully transparent except for blur effect and banner.
    """
    
    def __init__(self, parent=None):
        super().__init__(parent)
        log_qobject_thread("BlurOverlay.__init__", self)
        
        # Window flags for overlay
        self.setWindowFlags(
            Qt.WindowStaysOnTopHint |
            Qt.FramelessWindowHint |
            Qt.Tool |
            Qt.WindowDoesNotAcceptFocus |
            Qt.WindowTransparentForInput  # Click-through
        )
        
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        
        # Blur state
        self._blur_pixmap: Optional[QPixmap] = None
        self._window_rect: Optional[QRect] = None
        
        # Banner text
        self._banner_text = "📵 Smartphone Detected\nThis window is blurred for security.\nMove your phone away from the screen to unblur."
        
    def update_geometry(self, x: int, y: int, width: int, height: int):
        """
        Update overlay geometry to match target window.
        
        Args:
            x: Window X position
            y: Window Y position
            width: Window width
            height: Window height
        """
        if width <= 0 or height <= 0:
            return
        
        self._window_rect = QRect(x, y, width, height)
        self.setGeometry(x, y, width, height)
        self.update()  # Trigger repaint
    
    def apply_blur(self, snapshot: QPixmap):
        """
        Apply blur effect to the snapshot using fast scale-down/scale-up method.
        
        Args:
            snapshot: Screenshot pixmap of the target window
        """
        if snapshot.isNull():
            return
        
        # Fast blur: scale down then scale up (gives blur effect)
        # This is much faster than Gaussian blur and works well for UI
        scale_factor = 0.25  # Scale down to 25% (4x smaller)
        
        # Scale down
        small_pixmap = snapshot.scaled(
            int(snapshot.width() * scale_factor),
            int(snapshot.height() * scale_factor),
            Qt.KeepAspectRatio,
            Qt.FastTransformation  # Fast scaling
        )
        
        # Scale back up with smooth transformation (creates blur effect)
        blurred_pixmap = small_pixmap.scaled(
            snapshot.width(),
            snapshot.height(),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation  # Smooth scaling creates blur
        )
        
        self._blur_pixmap = blurred_pixmap
        self.update()  # Trigger repaint
    
    def paintEvent(self, event):
        """Paint the blur overlay and banner."""
        if not self._window_rect:
            return
        
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        # Draw blurred background
        if self._blur_pixmap and not self._blur_pixmap.isNull():
            # Draw blurred pixmap (already sized correctly from apply_blur)
            # If sizes don't match, scale to fit
            if (self._blur_pixmap.width() != self.width() or 
                self._blur_pixmap.height() != self.height()):
                scaled_blur = self._blur_pixmap.scaled(
                    self.width(),
                    self.height(),
                    Qt.IgnoreAspectRatio,
                    Qt.SmoothTransformation
                )
                painter.drawPixmap(0, 0, scaled_blur)
            else:
                painter.drawPixmap(0, 0, self._blur_pixmap)
        else:
            # Fallback: semi-transparent dark overlay
            painter.fillRect(self.rect(), QColor(0, 0, 0, 180))
        
        # Draw banner at top
        self._draw_banner(painter)
    
    def _draw_banner(self, painter: QPainter):
        """Draw the banner at the top of the overlay."""
        banner_rect = QRect(0, 0, self.width(), BANNER_HEIGHT)
        
        # Banner background (white with slight transparency)
        banner_bg = QColor(255, 255, 255, 245)
        painter.setBrush(QBrush(banner_bg))
        painter.setPen(QPen(QColor(220, 220, 220), 1))
        painter.drawRoundedRect(banner_rect, 0, 0)
        
        # Banner shadow (subtle)
        shadow_rect = QRect(0, BANNER_HEIGHT, self.width(), 3)
        painter.fillRect(shadow_rect, QColor(0, 0, 0, 20))
        
        # Banner text
        painter.setPen(QPen(QColor(51, 51, 51)))
        painter.setFont(QFont(APP_FONT, 10, QFont.Bold))
        
        # Draw banner text (multi-line)
        text_rect = QRect(15, 5, self.width() - 30, BANNER_HEIGHT - 10)
        painter.drawText(
            text_rect,
            Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
            self._banner_text
        )


# ======================================================
# BLUR MANAGER
# ======================================================

class BlurManager(QObject):
    """
    Manages window blurring during YOLO smartphone detection.
    Integrates with MonitoringOrchestrator and WindowTracker.
    """
    
    # Signals
    blur_started = pyqtSignal(str)  # Emits hash_id when blur starts
    blur_stopped = pyqtSignal()  # Emits when blur stops
    
    def __init__(self, parent=None):
        super().__init__(parent)
        log_qobject_thread("BlurManager.__init__", self)
        
        # Window tracker
        self.window_tracker = WindowTracker()
        
        # Blur state
        self.active = False
        self.stopping = False
        self.target_hash_id: Optional[str] = None
        self.target_hwnd: Optional[int] = None
        self.target_window_info: Optional[Dict] = None
        
        # Overlay widget
        self.overlay: Optional[BlurOverlay] = None
        
        # Timers
        self.geometry_timer: Optional[QTimer] = None
        self.blur_update_timer: Optional[QTimer] = None
        self.deblur_debounce_timer: Optional[QTimer] = None
        
        # Debounce state
        self._deblur_requested = False
        self._last_phone_detected_time = 0.0
        
        logger.info("[BlurManager] Initialized")
    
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
    
    async def start_blur(self, window_info: Dict):
        """
        Start blurring the target window.
        
        Args:
            window_info: Dict with window information (hash_id, file_path, etc.)
        """
        # If already blurring, stop first
        if self.active:
            await self.stop_blur()
        
        # Extract window info
        hash_id = window_info.get("hash_id", "")
        file_path = window_info.get("file_path", "")
        
        if not hash_id:
            logger.warning("[BlurManager] Cannot start blur: hash_id missing")
            return
        
        # Get window geometry from WindowTracker
        current_window_info = self.window_tracker.get_active_window_info()
        current_hash_id = current_window_info.get("hash_id", "")
        
        # Verify we're still on the same window
        if current_hash_id != hash_id:
            logger.warning(f"[BlurManager] Window changed: expected {hash_id}, got {current_hash_id}")
            return
        
        # Get window rectangle (Windows-specific)
        window_rect = self._get_window_rect_windows()
        if not window_rect:
            logger.warning("[BlurManager] Cannot get window rectangle")
            return
        
        # Set state
        self.active = True
        self.stopping = False
        self.target_hash_id = hash_id
        self.target_window_info = window_info
        self._deblur_requested = False
        
        # Create overlay
        self.overlay = BlurOverlay()
        log_qobject_thread("BlurManager.overlay", self.overlay)
        self.overlay.update_geometry(
            window_rect[0], window_rect[1],
            window_rect[2], window_rect[3]
        )
        self.overlay.show()
        self.overlay.raise_()  # Ensure it's on top
        
        # Capture initial screenshot and apply blur
        await self._update_blur_content()
        
        # Start timers
        self._start_timers()
        
        logger.info(f"[BlurManager] Blur started for hash_id: {hash_id}")
        self.blur_started.emit(hash_id)
    
    async def stop_blur(self):
        """Stop blurring and clean up overlay."""
        if not self.active:
            return
        
        # Stop timers
        self._stop_timers()
        
        # Clear state
        self.active = False
        self.stopping = False
        self._deblur_requested = False
        
        # Hide and destroy overlay
        if self.overlay:
            self.overlay.hide()
            self.overlay.deleteLater()
            self.overlay = None
        
        # Clear target info
        self.target_hash_id = None
        self.target_hwnd = None
        self.target_window_info = None
        
        logger.info("[BlurManager] Blur stopped")
        self.blur_stopped.emit()
    
    def is_blurring(self) -> bool:
        """Check if blur is currently active."""
        return self.active and not self.stopping
    
    def request_stop_blur(self):
        """
        Request blur to stop (with debounce).
        Called when YOLO temporarily loses phone detection.
        """
        if not self.active:
            return
        
        self._deblur_requested = True
        
        # Start debounce timer
        if self.deblur_debounce_timer:
            safe_timer_stop(self.deblur_debounce_timer, "BlurManager.deblur_debounce_timer")
        
        self.deblur_debounce_timer = QTimer(self)
        log_qobject_thread("BlurManager.deblur_debounce_timer", self.deblur_debounce_timer)
        self.deblur_debounce_timer.setSingleShot(True)
        self.deblur_debounce_timer.timeout.connect(self._on_deblur_debounce_timer)
        safe_timer_start(self.deblur_debounce_timer, DEBLUR_DEBOUNCE_MS, "BlurManager.deblur_debounce_timer")
    
    def _on_deblur_debounce_timer(self):
        """Safe deblur debounce timer callback."""
        self._safe_create_task(self._handle_deblur_debounce(), task_name="DeblurDebounce")
    
    def cancel_stop_request(self):
        """Cancel a pending stop request (phone detected again)."""
        self._deblur_requested = False
        if self.deblur_debounce_timer:
            safe_timer_stop(self.deblur_debounce_timer, "BlurManager.deblur_debounce_timer")
            self.deblur_debounce_timer = None
    
    async def _handle_deblur_debounce(self):
        """Handle debounced blur stop."""
        if self._deblur_requested and self.active:
            await self.stop_blur()
    
    def _start_timers(self):
        """Start geometry and blur update timers."""
        # Geometry update timer (every 300ms)
        if self.geometry_timer:
            safe_timer_stop(self.geometry_timer, "BlurManager.geometry_timer")
        
        self.geometry_timer = QTimer(self)
        log_qobject_thread("BlurManager.geometry_timer", self.geometry_timer)
        self.geometry_timer.timeout.connect(self._on_geometry_timer)
        safe_timer_start(self.geometry_timer, GEOMETRY_UPDATE_INTERVAL_MS, "BlurManager.geometry_timer")
        
        # Blur content update timer (every 500-800ms, using 700ms)
        if self.blur_update_timer:
            safe_timer_stop(self.blur_update_timer, "BlurManager.blur_update_timer")
        
        self.blur_update_timer = QTimer(self)
        log_qobject_thread("BlurManager.blur_update_timer", self.blur_update_timer)
        self.blur_update_timer.timeout.connect(self._on_blur_content_timer)
        safe_timer_start(self.blur_update_timer, BLUR_CONTENT_UPDATE_INTERVAL_MS, "BlurManager.blur_update_timer")
    
    def _on_geometry_timer(self):
        """Safe geometry update timer callback."""
        self._safe_create_task(self._update_geometry(), task_name="BlurGeometryUpdate")
    
    def _on_blur_content_timer(self):
        """Safe blur content update timer callback."""
        self._safe_create_task(self._update_blur_content(), task_name="BlurContentUpdate")
    
    def _stop_timers(self):
        """Stop all timers."""
        if self.geometry_timer:
            safe_timer_stop(self.geometry_timer, "BlurManager.geometry_timer")
            self.geometry_timer = None
        
        if self.blur_update_timer:
            safe_timer_stop(self.blur_update_timer, "BlurManager.blur_update_timer")
            self.blur_update_timer = None
        
        if self.deblur_debounce_timer:
            safe_timer_stop(self.deblur_debounce_timer, "BlurManager.deblur_debounce_timer")
            self.deblur_debounce_timer = None
    
    async def _update_geometry(self):
        """Update overlay geometry to match window position/size."""
        if not self.active or not self.overlay:
            return
        
        # Get current window info
        current_window_info = self.window_tracker.get_active_window_info()
        current_hash_id = current_window_info.get("hash_id", "")
        
        # Check if window changed or closed
        if current_hash_id != self.target_hash_id:
            logger.info("[BlurManager] Window changed or closed - stopping blur")
            await self.stop_blur()
            return
        
        # Get window rectangle
        window_rect = self._get_window_rect_windows()
        if not window_rect:
            logger.warning("[BlurManager] Cannot get window rectangle - stopping blur")
            await self.stop_blur()
            return
        
        # Check if window is minimized
        try:
            import win32gui
            if self.target_hwnd and win32gui.IsIconic(self.target_hwnd):
                logger.info("[BlurManager] Window minimized - stopping blur")
                await self.stop_blur()
                return
        except (ImportError, Exception):
            pass  # Continue if win32gui not available
        
        # Update overlay geometry
        self.overlay.update_geometry(
            window_rect[0], window_rect[1],
            window_rect[2], window_rect[3]
        )
    
    async def _update_blur_content(self):
        """Capture screenshot and update blur content."""
        if not self.active or not self.overlay:
            return
        
        # Get window rectangle
        window_rect = self._get_window_rect_windows()
        if not window_rect:
            return
        
        x, y, width, height = window_rect
        
        # Capture screenshot of the window area
        screenshot = self._capture_window_screenshot(x, y, width, height)
        if screenshot and not screenshot.isNull():
            self.overlay.apply_blur(screenshot)
    
    def _get_window_rect_windows(self) -> Optional[tuple]:
        """
        Get window rectangle on Windows.
        Returns (x, y, width, height) or None.
        """
        if platform.system() != "Windows":
            return None
        
        try:
            # Try using win32gui if available
            try:
                import win32gui
                import win32con
                
                # Get foreground window
                hwnd = win32gui.GetForegroundWindow()
                if not hwnd:
                    return None
                
                # Get window rectangle
                rect = win32gui.GetWindowRect(hwnd)
                left, top, right, bottom = rect
                
                width = right - left
                height = bottom - top
                
                # Check if window is minimized
                if win32gui.IsIconic(hwnd):
                    return None
                
                return (left, top, width, height)
                
            except ImportError:
                # Fallback: use ctypes
                import ctypes
                from ctypes import wintypes
                
                user32 = ctypes.windll.user32
                hwnd = user32.GetForegroundWindow()
                
                if not hwnd:
                    return None
                
                # Get window rectangle
                rect = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                
                left = rect.left
                top = rect.top
                width = rect.right - rect.left
                height = rect.bottom - rect.top
                
                # Check if minimized (simplified check)
                if width <= 0 or height <= 0:
                    return None
                
                return (left, top, width, height)
                
        except Exception as e:
            logger.error(f"[BlurManager] Error getting window rect: {e}", exc_info=True)
            return None
    
    def _capture_window_screenshot(self, x: int, y: int, width: int, height: int) -> Optional[QPixmap]:
        """
        Capture screenshot of the specified window area.
        
        Args:
            x: Window X position
            y: Window Y position
            width: Window width
            height: Window height
        
        Returns:
            QPixmap of the screenshot, or None on error
        """
        try:
            # Get primary screen
            screen = QApplication.primaryScreen()
            if not screen:
                return None
            
            # Capture screenshot of the window area
            # Note: grabWindow with coordinates captures a specific region
            screenshot = screen.grabWindow(
                0,  # Window ID (0 = entire screen)
                x, y, width, height
            )
            
            # Ensure screenshot matches expected size
            if screenshot.width() != width or screenshot.height() != height:
                # Scale to match if needed
                screenshot = screenshot.scaled(
                    width, height,
                    Qt.IgnoreAspectRatio,
                    Qt.SmoothTransformation
                )
            
            return screenshot
            
        except Exception as e:
            logger.error(f"[BlurManager] Error capturing screenshot: {e}", exc_info=True)
            return None


# ======================================================
# GLOBAL INSTANCE
# ======================================================
_blur_manager_instance: Optional[BlurManager] = None


def get_blur_manager(parent=None) -> BlurManager:
    """
    Get the global blur manager instance.
    Creates a new instance if one doesn't exist.
    
    Args:
        parent: Parent QObject for the blur manager
    
    Returns:
        BlurManager: The global blur manager instance
    """
    global _blur_manager_instance
    if _blur_manager_instance is None:
        _blur_manager_instance = BlurManager(parent=parent)
    return _blur_manager_instance


def reset_blur_manager():
    """Reset the global blur manager instance."""
    global _blur_manager_instance
    if _blur_manager_instance:
        asyncio.create_task(_blur_manager_instance.stop_blur())
    _blur_manager_instance = None

