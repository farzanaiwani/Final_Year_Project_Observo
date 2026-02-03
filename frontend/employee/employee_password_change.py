# ======================================================
# frontend/employee/employee_password_change.py
# Employee Password Change Dialog
# ======================================================

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QWidget
)
from PyQt5.QtGui import QFont
from PyQt5.QtCore import Qt
import asyncio
from backend.api_client.backend_employee_auth import BackendEmployeeAuth


# ======================================================
# 1️⃣ WRAPPER CLASS
# ======================================================
class EmployeePasswordChange(QDialog):
    """
    Dialog for Employee Password Change.
    Appears when requires_password_change = True after login,
    or when user manually wants to change password.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.ui = Ui_EmployeePasswordChange()
        self.ui.setupUi(self)

        self.logic = EmployeePasswordChangeLogic(self.ui, self, parent)
        self.setWindowTitle("Change Password")
        self.resize(420, 450)
        self.setStyleSheet("background-color: white; border-radius: 12px;")
        self.setModal(True)  # Block interaction with parent window


# ======================================================
# 2️⃣ UI CLASS
# ======================================================
class Ui_EmployeePasswordChange(object):
    def setupUi(self, dialog):
        main_layout = QVBoxLayout(dialog)
        main_layout.setContentsMargins(40, 40, 40, 40)
        main_layout.setSpacing(20)

        # --- Header ---
        title_label = QLabel("Change Password")
        title_label.setFont(QFont("MS Shell Dlg 2", 22, QFont.Bold))
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setStyleSheet("color: #1a1a1a;")
        main_layout.addWidget(title_label)

        subtitle_label = QLabel("Please update your password to continue")
        subtitle_label.setFont(QFont("MS Shell Dlg 2", 11))
        subtitle_label.setAlignment(Qt.AlignCenter)
        subtitle_label.setStyleSheet("color: #6c757d;")
        main_layout.addWidget(subtitle_label)

        # --- Password Form ---
        form_widget = QWidget()
        form_layout = QVBoxLayout(form_widget)
        form_layout.setSpacing(12)

        # Old Password
        self.old_password_input = QLineEdit()
        self.old_password_input.setPlaceholderText("Current Password")
        self.old_password_input.setEchoMode(QLineEdit.Password)
        self.old_password_input.setFont(QFont("MS Shell Dlg 2", 11))
        self.old_password_input.setStyleSheet("padding: 8px; border: 1px solid #dcdcdc; border-radius: 6px;")

        # New Password
        self.new_password_input = QLineEdit()
        self.new_password_input.setPlaceholderText("New Password (minimum 8 characters)")
        self.new_password_input.setEchoMode(QLineEdit.Password)
        self.new_password_input.setFont(QFont("MS Shell Dlg 2", 11))
        self.new_password_input.setStyleSheet("padding: 8px; border: 1px solid #dcdcdc; border-radius: 6px;")

        # Confirm New Password
        self.confirm_password_input = QLineEdit()
        self.confirm_password_input.setPlaceholderText("Confirm New Password")
        self.confirm_password_input.setEchoMode(QLineEdit.Password)
        self.confirm_password_input.setFont(QFont("MS Shell Dlg 2", 11))
        self.confirm_password_input.setStyleSheet("padding: 8px; border: 1px solid #dcdcdc; border-radius: 6px;")

        form_layout.addWidget(self.old_password_input)
        form_layout.addWidget(self.new_password_input)
        form_layout.addWidget(self.confirm_password_input)
        main_layout.addWidget(form_widget)

        # --- Buttons ---
        button_widget = QWidget()
        button_layout = QHBoxLayout(button_widget)
        button_layout.setSpacing(12)

        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setFont(QFont("MS Shell Dlg 2", 11))
        self.cancel_button.setStyleSheet("""
            QPushButton {
                background-color: #6c757d; color: white; padding: 8px; border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #5a6268;
            }
        """)

        self.update_button = QPushButton("Update Password")
        self.update_button.setFont(QFont("MS Shell Dlg 2", 11, QFont.Bold))
        self.update_button.setStyleSheet("""
            QPushButton {
                background-color: #0078D7; color: white; padding: 8px; border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #005a9e;
            }
            QPushButton:disabled {
                background-color: #cccccc; color: #666666;
            }
        """)

        button_layout.addWidget(self.cancel_button)
        button_layout.addWidget(self.update_button)
        main_layout.addWidget(button_widget)

        # --- Feedback Label ---
        self.feedback_label = QLabel("")
        self.feedback_label.setAlignment(Qt.AlignCenter)
        self.feedback_label.setStyleSheet("color: #d9534f; font-size: 11px;")
        self.feedback_label.setWordWrap(True)
        main_layout.addWidget(self.feedback_label)


# ======================================================
# 3️⃣ LOGIC CLASS
# ======================================================
class EmployeePasswordChangeLogic:
    def __init__(self, ui_class, dialog, parent=None):
        self.ui = ui_class
        self.dialog = dialog
        self.parent_window = parent  # Reference to parent (login window or main window)
        self.backend = BackendEmployeeAuth()

        # Connect signals
        self.ui.update_button.clicked.connect(self._on_update_clicked)
        self.ui.cancel_button.clicked.connect(self.dialog.reject)
        self.ui.new_password_input.returnPressed.connect(self._on_update_clicked)
        self.ui.confirm_password_input.returnPressed.connect(self._on_update_clicked)
    
    def _on_update_clicked(self):
        """Handle update button click - safely create async task."""
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.submit_password_change())
        except RuntimeError:
            # No running loop, try to get event loop
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    loop.create_task(self.submit_password_change())
                else:
                    asyncio.ensure_future(self.submit_password_change())
            except RuntimeError:
                # No event loop available - show error
                self._set_feedback("Error: Event loop not available. Please try again.", error=True)
                from frontend.employee.utils.logger import get_logger
                logger = get_logger(__name__)
                logger.error("Failed to create async task for password change - no event loop")

    # ------------------------------------------------
    # VALIDATION
    # ------------------------------------------------
    def validate_inputs(self):
        """
        Validate all input fields.
        Returns error message string or None if valid.
        """
        old_password = self.ui.old_password_input.text().strip()
        new_password = self.ui.new_password_input.text().strip()
        confirm_password = self.ui.confirm_password_input.text().strip()

        # Check all fields filled
        if not old_password or not new_password or not confirm_password:
            return "Please fill in all fields."

        # Check new password length
        if len(new_password) < 8:
            return "New password must be at least 8 characters long."

        # Check passwords match
        if new_password != confirm_password:
            return "New password and confirmation do not match."

        # Check new password is different from old
        if old_password == new_password:
            return "New password must be different from current password."

        return None  # Validation passed

    # ------------------------------------------------
    # SUBMIT PASSWORD CHANGE
    # ------------------------------------------------
    async def submit_password_change(self):
        """
        Submit password change request to backend.
        Uses same async pattern as employee_login.py
        """
        from frontend.employee.utils.logger import get_logger
        logger = get_logger(__name__)
        
        try:
            # Validate inputs first
            validation_error = self.validate_inputs()
            if validation_error:
                self._set_feedback(validation_error, error=True)
                return

            old_password = self.ui.old_password_input.text().strip()
            new_password = self.ui.new_password_input.text().strip()

            # Disable button during API call
            self.ui.update_button.setEnabled(False)
            self._set_feedback("Updating password...", success=False)
            logger.info("Starting password change request...")

            # Run synchronous API call in executor to avoid blocking event loop
            # change_password is a classmethod, so call it on the class
            from backend.api_client.backend_employee_auth import BackendEmployeeAuth
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(
                None,
                lambda: BackendEmployeeAuth.change_password(old_password, new_password)
            )
            
            logger.info(f"Password change API response: {response.get('status')}")

            if response.get("status") == "success":
                self._set_feedback("Password changed successfully!", success=True)
                await asyncio.sleep(1.0)

                # After successful password change, token should still be valid
                # Close dialog - if called from login, redirect to main window
                # If called from profile dialog, just close (user is already in main window)
                self.dialog.accept()
                
                # Only redirect if we have a parent_window that is EmployeeLoginLogic (called from login)
                # Check if parent_window has open_main_window method (it's EmployeeLoginLogic)
                if self.parent_window and hasattr(self.parent_window, 'open_main_window'):
                    await self._redirect_to_main_window()
                # Otherwise, we're already in main window, just close the dialog

            else:
                error_msg = response.get("message", "Password change failed. Please try again.")
                self._set_feedback(error_msg, error=True)
                self.ui.update_button.setEnabled(True)  # Re-enable on error

        except Exception as e:
            # Log and show error
            logger.error(f"Password change error: {e}", exc_info=True)
            error_msg = str(e)
            if "connection" in error_msg.lower() or "network" in error_msg.lower() or "ConnectError" in error_msg:
                self._set_feedback("Connection error. Please check your network and try again.", error=True)
            else:
                self._set_feedback(f"Error: {error_msg}", error=True)
            self.ui.update_button.setEnabled(True)  # Re-enable on error

    # ------------------------------------------------
    # REDIRECT TO MAIN WINDOW
    # ------------------------------------------------
    async def _redirect_to_main_window(self):
        """
        Redirect to employee main window after successful password change.
        """
        # If parent is EmployeeLoginLogic, call its open_main_window method
        if self.parent_window and hasattr(self.parent_window, 'open_main_window'):
            await self.parent_window.open_main_window()
        else:
            # TODO: Import and create employee main window directly
            # from frontend.employee.employee_main_window import EmployeeMainWindow
            # main_window = EmployeeMainWindow()
            # main_window.show()
            pass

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

