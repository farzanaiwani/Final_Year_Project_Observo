# ======================================================
# frontend/employee/employee_login.py
# Employee Login Page (stand-alone dialog)
# ======================================================

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QLineEdit, QPushButton, QWidget, QApplication
)
from PyQt5.QtGui import QFont
from PyQt5.QtCore import Qt
import asyncio
import socket
import platform
from backend.api_client.backend_employee_auth import BackendEmployeeAuth
from frontend.employee.utils.token_storage import save_tokens
from frontend.employee.utils.email_validator import validate_email, sanitize_email


# ======================================================
# 1️⃣ WRAPPER CLASS
# ======================================================
class EmployeeLogin(QDialog):
    """
    Stand-alone dialog for Employee Login.
    This dialog appears before loading the employee main window.
    Attempts silent login on startup.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.ui = Ui_EmployeeLogin()
        self.ui.setupUi(self)

        self.logic = EmployeeLoginLogic(self.ui, self)
        self.setWindowTitle("Employee Login")
        self.resize(420, 400)
        self.setStyleSheet("background-color: white; border-radius: 12px;")
        
        # ✅ TEMPORARILY DISABLED FOR BRUTE FORCE TESTING
        # Silent login is disabled to allow testing of brute force prevention.
        # Uncomment the lines below to re-enable silent login:
        # Use QTimer to attempt silent login after dialog is shown (avoids async conflicts)
        # from PyQt5.QtCore import QTimer
        # QTimer.singleShot(100, self._start_silent_login)
    
    def _start_silent_login(self):
        """Start silent login attempt using QTimer to avoid async task conflicts."""
        try:
            asyncio.ensure_future(self.logic.attempt_silent_login())
        except RuntimeError:
            # If no event loop, skip silent login - user will need to log in manually
            pass


# ======================================================
# 2️⃣ UI CLASS
# ======================================================
class Ui_EmployeeLogin(object):
    def setupUi(self, dialog):
        main_layout = QVBoxLayout(dialog)
        main_layout.setContentsMargins(40, 40, 40, 40)
        main_layout.setSpacing(20)

        # --- Header ---
        title_label = QLabel("Employee Portal")
        title_label.setFont(QFont("MS Shell Dlg 2", 22, QFont.Bold))
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setStyleSheet("color: #1a1a1a;")
        main_layout.addWidget(title_label)

        subtitle_label = QLabel("Sign in to your account")
        subtitle_label.setFont(QFont("MS Shell Dlg 2", 11))
        subtitle_label.setAlignment(Qt.AlignCenter)
        subtitle_label.setStyleSheet("color: #6c757d;")
        main_layout.addWidget(subtitle_label)

        # --- Login Form ---
        login_widget = QWidget()
        login_layout = QVBoxLayout(login_widget)
        login_layout.setSpacing(12)

        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("Email Address")
        self.email_input.setFont(QFont("MS Shell Dlg 2", 11))
        self.email_input.setStyleSheet("padding: 8px; border: 1px solid #dcdcdc; border-radius: 6px;")

        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Password")
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setFont(QFont("MS Shell Dlg 2", 11))
        self.password_input.setStyleSheet("padding: 8px; border: 1px solid #dcdcdc; border-radius: 6px;")

        self.login_button = QPushButton("Login")
        self.login_button.setFont(QFont("MS Shell Dlg 2", 11, QFont.Bold))
        self.login_button.setStyleSheet("""
            QPushButton {
                background-color: #0078D7; color: white; padding: 8px; border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #005a9e;
            }
        """)

        login_layout.addWidget(self.email_input)
        login_layout.addWidget(self.password_input)
        login_layout.addWidget(self.login_button)
        main_layout.addWidget(login_widget)

        # --- Feedback Label ---
        self.feedback_label = QLabel("")
        self.feedback_label.setAlignment(Qt.AlignCenter)
        self.feedback_label.setStyleSheet("color: #d9534f; font-size: 11px;")
        self.feedback_label.setWordWrap(True)
        main_layout.addWidget(self.feedback_label)


# ======================================================
# 3️⃣ LOGIC CLASS
# ======================================================
class EmployeeLoginLogic:
    def __init__(self, ui_class, dialog):
        self.ui = ui_class
        self.dialog = dialog
        self.backend = BackendEmployeeAuth()

        # Connect signals
        self.ui.login_button.clicked.connect(lambda: asyncio.create_task(self.handle_login()))
        self.ui.password_input.returnPressed.connect(lambda: asyncio.create_task(self.handle_login()))

    # ------------------------------------------------
    # SILENT LOGIN (on startup)
    # ------------------------------------------------
    async def attempt_silent_login(self):
        """
        Attempt automatic login using device name and email.
        Called automatically on dialog startup.
        """
        try:
            # Get device name (hostname)
            device_name = socket.gethostname()
            
            # Try to get email from Windows username or use None
            # In production, you might extract from Windows logged-in user
            email = None  # Optional for silent login
            
            self._set_feedback("Attempting automatic login...", success=False)
            
            # Use sync version to avoid anyio/qasync conflicts
            response = BackendEmployeeAuth.silent_login_sync(device_name=device_name, email=email)
            
            if response.get("status") == "success":
                token = response.get("token")
                requires_password_change = response.get("requires_password_change", False)
                
                if token:
                    refresh_token = response.get("refresh_token", "")
                    save_tokens(token, refresh_token)
                
                self._set_feedback("Automatic login successful!", success=True)
                await asyncio.sleep(0.5)
                
                # Redirect based on password change requirement
                if requires_password_change:
                    await self.open_password_change_page()
                else:
                    await self.open_main_window()
            else:
                # Silent login failed - show login UI (already visible)
                self._set_feedback("")  # Clear message, show login form
                
        except Exception as e:
            # Silent login failed - show login UI
            self._set_feedback("")  # Clear message, show login form

    # ------------------------------------------------
    # MANUAL LOGIN
    # ------------------------------------------------
    async def handle_login(self):
        """
        Handle manual login with email and password.
        """
        email = self.ui.email_input.text().strip()
        password = self.ui.password_input.text().strip()

        if not email or not password:
            self._set_feedback("Please fill in all fields.", error=True)
            return
        
        # Validate email format
        is_valid, error_message = validate_email(email)
        if not is_valid:
            self._set_feedback(error_message, error=True)
            return
        
        # Sanitize email (lowercase, trimmed)
        email = sanitize_email(email)

        try:
            # Re-check backend connectivity right before login
            from frontend.employee.employee_agent_launcher import check_backend_health
            backend_running, backend_url = check_backend_health(timeout=2)
            if not backend_running:
                self._set_feedback(
                    "Backend server is not running. Please start the backend server first:\n"
                    "  uvicorn backend.main_api:app --host 127.0.0.1 --port 8001",
                    error=True
                )
                return
            
            self._set_feedback("Logging in...", success=False)
            # Use sync version to avoid anyio/qasync conflicts
            response = BackendEmployeeAuth.login_employee_sync(email, password)
            
            if response.get("status") == "success":
                token = response.get("token")
                requires_password_change = response.get("requires_password_change", False)
                
                if token:
                    refresh_token = response.get("refresh_token", "")
                    save_tokens(token, refresh_token)
                
                self._set_feedback("Login successful. Loading...", success=True)
                await asyncio.sleep(0.6)
                
                # Redirect based on password change requirement
                if requires_password_change:
                    await self.open_password_change_page()
                else:
                    await self.open_main_window()
            else:
                error_msg = response.get("message", "Login failed. Please check your credentials.")
                # Check if it's a connection error
                if "connection attempts failed" in error_msg.lower() or "all connection attempts failed" in error_msg.lower():
                    self._set_feedback(
                        "Cannot connect to backend server. Please ensure the backend server is running on port 8000 or 8001.",
                        error=True
                    )
                else:
                    self._set_feedback(error_msg, error=True)
                
        except Exception as e:
            # Sanitize error message - don't expose internal details
            logger.error(f"Login connection error: {e}", exc_info=True)
            self._set_feedback(
                "Cannot connect to backend server. Please ensure the backend server is running on port 8000 or 8001.",
                error=True
            )

    # ------------------------------------------------
    # PASSWORD CHANGE PAGE
    # ------------------------------------------------
    async def open_password_change_page(self):
        """
        Open password change dialog/page.
        """
        from frontend.employee.employee_password_change import EmployeePasswordChange
        
        # Close login dialog
        self.dialog.accept()
        
        # Open password change dialog (pass self as parent logic)
        password_dialog = EmployeePasswordChange(parent=self)
        
        # If password change is successful, it will redirect to main window
        # Otherwise, user can cancel and return to login
        result = password_dialog.exec_()
        
        # If dialog was accepted (password changed), main window should open
        # If rejected (cancelled), show login again
        if result == 1:  # QDialog.Accepted = 1
            # Password change successful - main window will be opened by password dialog
            pass
        else:
            # User cancelled - could show login again if needed
            # For now, just close (user can restart app)
            pass

    # ------------------------------------------------
    # MAIN WINDOW
    # ------------------------------------------------
    async def open_main_window(self):
        """
        Open employee main window after successful login.
        """
        from frontend.employee.employee_main_window import EmployeeMainWindow
        from frontend.employee.tray.employee_tray import EmployeeTrayIcon
        
        # Close login dialog
        self.dialog.accept()
        
        # Open main window
        main_window = EmployeeMainWindow()
        main_window.show()
        
        # Set main window reference in tray icon if available
        try:
            app = QApplication.instance()
            if app and hasattr(app, '_observo_tray_icon'):
                tray_icon = app._observo_tray_icon
                tray_icon.set_main_window(main_window)
        except Exception as e:
            # Non-critical - just log it
            import logging
            logging.getLogger(__name__).debug(f"Could not set main window reference in tray: {e}")

    # ------------------------------------------------
    # HELPER: Feedback Label
    # ------------------------------------------------
    def _set_feedback(self, message, success=False, error=False):
        """
        Update feedback label with message and appropriate color.
        """
        if not message:
            self.ui.feedback_label.setText("")
            return
            
        if success:
            color = "#28a745"  # Green
        elif error:
            color = "#d9534f"  # Red
        else:
            color = "#333333"  # Dark gray
            
        self.ui.feedback_label.setStyleSheet(f"color: {color}; font-size: 11px; font-weight: bold;")
        self.ui.feedback_label.setText(message)


