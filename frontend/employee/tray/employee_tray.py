# ======================================================
# frontend/employee/tray/employee_tray.py
# Read-Only Employee Tray Icon
# Status display ONLY - no monitoring controls
# ======================================================

import os
import sys
import subprocess
from typing import Optional
from PyQt5.QtWidgets import QSystemTrayIcon, QMenu, QApplication, QMessageBox
from PyQt5.QtGui import QIcon, QPixmap, QPainter, QColor
from PyQt5.QtCore import QObject, pyqtSignal

# Logging
from frontend.employee.utils.logger import get_logger
from frontend.employee.utils.thread_debug import log_qobject_thread
logger = get_logger(__name__)


class EmployeeTrayIcon(QSystemTrayIcon):
    """
    Read-only tray icon for employee agent.
    
    DISPLAYS ONLY - NO MONITORING CONTROLS:
    - Shows monitoring status (active/paused/disabled/error)
    - Provides read-only menu items (View Logs, Re-authenticate, Quit)
    - NEVER allows pause/resume/disable monitoring
    
    The tray icon only reflects state from orchestrator/session_manager.
    It does NOT control monitoring in any way.
    """
    
    # Status values
    STATUS_ACTIVE = "active"      # Monitoring active (green)
    STATUS_PAUSED = "paused"       # Monitoring idle/paused (yellow)
    STATUS_DISABLED = "disabled"   # Account disabled or session invalid (red)
    STATUS_ERROR = "error"         # Fatal error (grey)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        log_qobject_thread("EmployeeTrayIcon.__init__", self)
        
        self.current_status = self.STATUS_DISABLED
        self._orchestrator = None
        self._session_manager = None
        self._main_window = None  # Reference to main window
        
        # Create icon
        self._create_icons()
        
        # Set initial icon
        self.setIcon(self._icons[self.STATUS_DISABLED])
        self.setToolTip("Observo DLP — Monitoring: disabled")
        
        # Create menu
        self._create_menu()
        
        # Connect signals
        self.activated.connect(self._on_tray_activated)
        
        logger.info("Employee tray icon initialized (read-only)")
    
    def set_orchestrator(self, orchestrator):
        """
        Set reference to monitoring orchestrator (for status queries only).
        
        Args:
            orchestrator: MonitoringOrchestrator instance
        """
        self._orchestrator = orchestrator
        logger.debug("Tray icon linked to orchestrator (read-only access)")
    
    def set_session_manager(self, session_manager):
        """
        Set reference to session manager (for status queries only).
        
        Args:
            session_manager: SessionManager instance
        """
        self._session_manager = session_manager
        logger.debug("Tray icon linked to session manager (read-only access)")
    
    def set_main_window(self, main_window):
        """
        Set reference to main window (for opening dashboard).
        
        Args:
            main_window: EmployeeMainWindow instance or None
        """
        self._main_window = main_window
        logger.debug("Tray icon linked to main window")
    
    def _create_icons(self):
        """Create status icons (green/yellow/red/grey)."""
        self._icons = {}
        
        # Icon sizes
        size = 16
        
        # Green icon (active)
        green_icon = QPixmap(size, size)
        green_icon.fill(QColor(0, 200, 0))  # Green
        self._icons[self.STATUS_ACTIVE] = QIcon(green_icon)
        
        # Yellow icon (paused)
        yellow_icon = QPixmap(size, size)
        yellow_icon.fill(QColor(255, 200, 0))  # Yellow
        self._icons[self.STATUS_PAUSED] = QIcon(yellow_icon)
        
        # Red icon (disabled)
        red_icon = QPixmap(size, size)
        red_icon.fill(QColor(200, 0, 0))  # Red
        self._icons[self.STATUS_DISABLED] = QIcon(red_icon)
        
        # Grey icon (error)
        grey_icon = QPixmap(size, size)
        grey_icon.fill(QColor(128, 128, 128))  # Grey
        self._icons[self.STATUS_ERROR] = QIcon(grey_icon)
    
    def _create_menu(self):
        """Create read-only tray menu."""
        menu = QMenu()
        
        # Status display (disabled - read-only)
        self.status_action = menu.addAction("Status: disabled")
        self.status_action.setEnabled(False)  # Read-only
        
        menu.addSeparator()
        
        # Open Dashboard (opens employee portal)
        open_dashboard_action = menu.addAction("Open Dashboard")
        open_dashboard_action.triggered.connect(self._on_open_dashboard)
        
        menu.addSeparator()
        
        # View Logs (opens log file)
        view_logs_action = menu.addAction("View Logs")
        view_logs_action.triggered.connect(self._on_view_logs)
        
        # Re-authenticate (triggers logout/login)
        reauth_action = menu.addAction("Re-authenticate")
        reauth_action.triggered.connect(self._on_reauth)
        
        menu.addSeparator()
        
        # Quit
        quit_action = menu.addAction("Quit")
        quit_action.triggered.connect(self._on_quit)
        
        self.setContextMenu(menu)
    
    def update_status(self, status: str):
        """
        Update tray icon status (READ-ONLY - only displays state).
        
        Args:
            status: One of "active", "paused", "disabled", "error"
        
        This method ONLY updates the display. It does NOT control monitoring.
        """
        if status not in [self.STATUS_ACTIVE, self.STATUS_PAUSED, self.STATUS_DISABLED, self.STATUS_ERROR]:
            logger.warning(f"Invalid tray status: {status}, using 'disabled'")
            status = self.STATUS_DISABLED
        
        self.current_status = status
        
        # Update icon
        self.setIcon(self._icons[status])
        
        # Update tooltip
        self.setToolTip(f"Observo DLP — Monitoring: {status}")
        
        # Update menu status text
        if self.status_action:
            self.status_action.setText(f"Status: {status}")
        
        logger.debug(f"Tray status updated to: {status}")
    
    def _on_tray_activated(self, reason):
        """
        Handle tray icon activation (click/double-click).
        
        Args:
            reason: Activation reason (QSystemTrayIcon.ActivationReason)
        """
        # On double-click, open dashboard
        if reason == QSystemTrayIcon.DoubleClick:
            self._on_open_dashboard()
    
    def _on_open_dashboard(self):
        """Open employee dashboard/main window."""
        try:
            import asyncio
            from frontend.employee.employee_main_window import EmployeeMainWindow
            from frontend.employee.employee_login import EmployeeLogin
            from frontend.employee.utils.token_storage import load_tokens
            from backend.api_client.base_client import BaseClient
            
            logger.info("Open Dashboard requested from tray icon")
            
            # Check if main window already exists and is visible
            if self._main_window is not None:
                try:
                    if self._main_window.isVisible():
                        # Window exists and is visible - just bring it to front
                        self._main_window.raise_()
                        self._main_window.activateWindow()
                        logger.debug("Main window already visible - brought to front")
                        return
                    else:
                        # Window exists but hidden - show it
                        self._main_window.show()
                        self._main_window.raise_()
                        self._main_window.activateWindow()
                        logger.debug("Main window was hidden - showing it")
                        return
                except Exception:
                    # Window was destroyed - create new one
                    self._main_window = None
            
            # Check if user is logged in
            try:
                access_token, refresh_token = load_tokens()
                if access_token:
                    # User is logged in - open main window directly
                    BaseClient.set_token(access_token)
                    if refresh_token:
                        BaseClient.set_refresh_token(refresh_token)
                    
                    # Create and show main window
                    main_window = EmployeeMainWindow()
                    main_window.show()
                    main_window.raise_()
                    main_window.activateWindow()
                    self._main_window = main_window
                    logger.info("Main window opened (user already logged in)")
                    
                    # Also store in QApplication for consistency
                    try:
                        app = QApplication.instance()
                        if app:
                            app._observo_main_window = main_window
                    except Exception:
                        pass
                    
                    return
            except Exception as e:
                logger.debug(f"Could not load tokens: {e}")
            
            # User not logged in - show login dialog
            # The login dialog will open the main window on successful login
            login_dialog = EmployeeLogin()
            login_dialog.show()
            login_dialog.raise_()
            login_dialog.activateWindow()
            
            # Store reference to login dialog so we can track when it opens main window
            # Note: The login dialog will create the main window on success
            logger.info("Login dialog shown (user not logged in)")
            
        except Exception as e:
            logger.error(f"Error opening dashboard: {e}", exc_info=True)
            QMessageBox.critical(
                None,
                "Error",
                f"Failed to open dashboard:\n{e}"
            )
    
    def _on_view_logs(self):
        """Open employee agent log file (read-only)."""
        try:
            # Get log file path
            if sys.platform == "win32":
                log_dir = os.path.join(os.getenv("LOCALAPPDATA", os.path.expanduser("~")), "Observo", "logs")
            else:
                log_dir = os.path.join(os.path.expanduser("~"), ".observo", "logs")
            
            log_file = os.path.join(log_dir, "employee_agent.log")
            
            if not os.path.exists(log_file):
                QMessageBox.information(
                    None,
                    "Log File",
                    f"Log file not found:\n{log_file}"
                )
                logger.warning(f"Log file not found: {log_file}")
                return
            
            # Open log file with default text editor (read-only)
            if sys.platform == "win32":
                os.startfile(log_file)  # Windows: opens with default editor
            elif sys.platform == "darwin":
                subprocess.run(["open", log_file])  # macOS
            else:
                subprocess.run(["xdg-open", log_file])  # Linux
            
            logger.info("Log file opened by user")
            
        except Exception as e:
            logger.error(f"Error opening log file: {e}", exc_info=True)
            QMessageBox.critical(
                None,
                "Error",
                f"Failed to open log file:\n{e}"
            )
    
    def _on_reauth(self):
        """Trigger re-authentication (logout and login)."""
        try:
            logger.info("Re-authentication requested by user")
            
            if not self._session_manager:
                QMessageBox.warning(
                    None,
                    "Re-authentication",
                    "Session manager not available."
                )
                return
            
            # Logout (clears tokens and session)
            self._session_manager.logout()
            
            # Show message
            QMessageBox.information(
                None,
                "Re-authentication",
                "You have been logged out.\n"
                "Please log in again to continue monitoring."
            )
            
            # Trigger re-initialization (this will show login dialog)
            # Note: This is handled by the main application flow
            # The orchestrator will detect session not ready and stop monitoring
            
            logger.info("Re-authentication completed - user logged out")
            
        except Exception as e:
            logger.error(f"Error during re-authentication: {e}", exc_info=True)
            QMessageBox.critical(
                None,
                "Error",
                f"Re-authentication failed:\n{e}"
            )
    
    def _on_quit(self):
        """Quit the employee agent."""
        try:
            logger.info("Quit requested by user from tray icon")
            
            # Show confirmation
            reply = QMessageBox.question(
                None,
                "Quit Observo",
                "Are you sure you want to quit the monitoring agent?\n\n"
                "The agent will stop monitoring and exit.\n"
                "If a watchdog is running, it will restart the agent.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            
            if reply == QMessageBox.Yes:
                logger.info("User confirmed quit - shutting down employee agent")
                
                # Stop orchestrator if available
                if self._orchestrator:
                    try:
                        self._orchestrator.stop()
                    except Exception as e:
                        logger.error(f"Error stopping orchestrator: {e}", exc_info=True)
                
                # Quit application
                QApplication.quit()
            else:
                logger.debug("User cancelled quit")
                
        except Exception as e:
            logger.error(f"Error during quit: {e}", exc_info=True)
            # Force quit on error
            QApplication.quit()



