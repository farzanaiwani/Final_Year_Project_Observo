# ======================================================
# frontend/employee/employee_profile_dialog.py
# Employee Profile Dialog - Displays Account Information
# ======================================================

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QWidget, QFrame
)
from PyQt5.QtGui import QFont
from PyQt5.QtCore import Qt
import asyncio
from backend.api_client.backend_employee_auth import BackendEmployeeAuth


# ======================================================
# 1️⃣ WRAPPER CLASS
# ======================================================
class EmployeeProfileDialog(QDialog):
    """
    Dialog showing employee profile information.
    Fetches data from user_profile table via backend API.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.ui = Ui_EmployeeProfileDialog()
        self.ui.setupUi(self)

        self.logic = EmployeeProfileDialogLogic(self.ui, self)
        self.setWindowTitle("My Profile")
        self.resize(500, 600)
        self.setStyleSheet("background-color: white; border-radius: 12px;")
        self.setModal(True)
        
        # Load profile data on startup - schedule on event loop
        self._schedule_profile_load()
    
    def _schedule_profile_load(self):
        """Schedule profile loading on the event loop."""
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.logic.load_profile())
        except RuntimeError:
            # No running loop, try to get event loop
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    loop.create_task(self.logic.load_profile())
                else:
                    asyncio.ensure_future(self.logic.load_profile())
            except:
                # Fallback: use QTimer to schedule after dialog is shown
                from PyQt5.QtCore import QTimer
                QTimer.singleShot(0, self._load_profile_async)
    
    def _load_profile_async(self):
        """Fallback method to load profile asynchronously when event loop is not available."""
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(self.logic.load_profile())
            else:
                asyncio.ensure_future(self.logic.load_profile())
        except:
            # Last resort: run synchronously (will block UI briefly)
            try:
                response = BackendEmployeeAuth.get_employee_profile()
                if response.get("status") == "success":
                    profile = response.get("profile", {})
                    self.logic._populate_profile(profile)
                    self.logic._set_feedback("", success=True)
                else:
                    error_msg = response.get("message", "Failed to load profile.")
                    self.logic._set_feedback(error_msg, error=True)
            except Exception as e:
                self.logic._set_feedback("Connection error. Please check your network and try again.", error=True)


# ======================================================
# 2️⃣ UI CLASS
# ======================================================
class Ui_EmployeeProfileDialog(object):
    def setupUi(self, dialog):
        main_layout = QVBoxLayout(dialog)
        main_layout.setContentsMargins(30, 30, 30, 30)
        main_layout.setSpacing(20)

        # --- Header ---
        title_label = QLabel("My Profile")
        title_label.setFont(QFont("MS Shell Dlg 2", 22, QFont.Bold))
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setStyleSheet("color: #1a1a1a;")
        main_layout.addWidget(title_label)

        # --- Profile Info Container ---
        info_widget = QWidget()
        info_layout = QVBoxLayout(info_widget)
        info_layout.setSpacing(15)

        # Profile fields (will be populated by logic)
        self.full_name_label = self._create_info_row("Full Name:", "")
        self.email_label = self._create_info_row("Email:", "")
        self.user_id_label = self._create_info_row("User ID:", "")
        self.phone_label = self._create_info_row("Phone:", "")
        self.department_label = self._create_info_row("Department:", "")
        self.job_position_label = self._create_info_row("Job Position:", "")
        self.device_name_label = self._create_info_row("Device Name:", "")
        self.account_status_label = self._create_info_row("Account Status:", "")

        info_layout.addWidget(self.full_name_label)
        info_layout.addWidget(self.email_label)
        info_layout.addWidget(self.user_id_label)
        info_layout.addWidget(self.phone_label)
        info_layout.addWidget(self.department_label)
        info_layout.addWidget(self.job_position_label)
        info_layout.addWidget(self.device_name_label)
        info_layout.addWidget(self.account_status_label)

        main_layout.addWidget(info_widget)

        # --- Loading/Error Label ---
        self.feedback_label = QLabel("")
        self.feedback_label.setAlignment(Qt.AlignCenter)
        self.feedback_label.setStyleSheet("color: #d9534f; font-size: 11px;")
        self.feedback_label.setWordWrap(True)
        main_layout.addWidget(self.feedback_label)

        # --- Buttons ---
        button_widget = QWidget()
        button_layout = QHBoxLayout(button_widget)
        button_layout.setContentsMargins(0, 0, 0, 0)
        button_layout.setSpacing(10)

        self.change_password_button = QPushButton("Change Password")
        self.change_password_button.setFont(QFont("MS Shell Dlg 2", 11, QFont.Bold))
        self.change_password_button.setStyleSheet("""
            QPushButton {
                background-color: #28a745; color: white; padding: 8px; border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #218838;
            }
        """)

        self.close_button = QPushButton("Close")
        self.close_button.setFont(QFont("MS Shell Dlg 2", 11, QFont.Bold))
        self.close_button.setStyleSheet("""
            QPushButton {
                background-color: #0078D7; color: white; padding: 8px; border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #005a9e;
            }
        """)

        button_layout.addStretch()
        button_layout.addWidget(self.change_password_button)
        button_layout.addWidget(self.close_button)
        button_layout.addStretch()
        main_layout.addWidget(button_widget)

    def _create_info_row(self, label_text, value_text):
        """Create a row with label and value."""
        row_widget = QFrame()
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(10, 8, 10, 8)
        row_layout.setSpacing(15)

        label = QLabel(label_text)
        label.setFont(QFont("MS Shell Dlg 2", 11, QFont.Bold))
        label.setStyleSheet("color: #333333; min-width: 120px;")
        label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        value = QLabel(value_text if value_text else "N/A")
        value.setFont(QFont("MS Shell Dlg 2", 11))
        value.setStyleSheet("color: #666666;")
        value.setWordWrap(True)

        row_layout.addWidget(label)
        row_layout.addWidget(value, 1)

        return row_widget


# ======================================================
# 3️⃣ LOGIC CLASS
# ======================================================
class EmployeeProfileDialogLogic:
    def __init__(self, ui_class, dialog):
        self.ui = ui_class
        self.dialog = dialog
        self.backend = BackendEmployeeAuth()

        # Connect signals
        self.ui.close_button.clicked.connect(self.dialog.accept)
        self.ui.change_password_button.clicked.connect(self._show_change_password_dialog)

    async def load_profile(self):
        """Load employee profile from backend API."""
        self._set_feedback("Loading profile...", success=False)
        
        try:
            # Run synchronous API call in executor to avoid blocking event loop
            # get_employee_profile is a classmethod, so call it on the class
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(
                None, 
                BackendEmployeeAuth.get_employee_profile
            )
            
            if response.get("status") == "success":
                profile = response.get("profile", {})
                self._populate_profile(profile)
                self._set_feedback("", success=True)
            else:
                error_msg = response.get("message", "Failed to load profile.")
                self._set_feedback(error_msg, error=True)
                
        except Exception as e:
            # Sanitize error message - don't expose internal details
            from frontend.employee.utils.logger import get_logger
            logger = get_logger(__name__)
            logger.error(f"Profile load connection error: {e}", exc_info=True)
            self._set_feedback("Connection error. Please check your network and try again.", error=True)

    def _populate_profile(self, profile):
        """Populate UI with profile data."""
        # Update each field
        self._update_info_row(self.ui.full_name_label, profile.get("full_name"))
        self._update_info_row(self.ui.email_label, profile.get("email"))
        self._update_info_row(self.ui.user_id_label, profile.get("user_id"))
        self._update_info_row(self.ui.phone_label, profile.get("phone_number"))
        self._update_info_row(self.ui.department_label, profile.get("department"))
        self._update_info_row(self.ui.job_position_label, profile.get("job_position"))
        self._update_info_row(self.ui.device_name_label, profile.get("device_name"))
        self._update_info_row(self.ui.account_status_label, profile.get("account_status"))

    def _update_info_row(self, row_widget, value):
        """Update value in an info row widget."""
        layout = row_widget.layout()
        if layout and layout.count() >= 2:
            value_label = layout.itemAt(1).widget()
            if value_label:
                value_label.setText(value if value else "N/A")

    def _set_feedback(self, message, success=False, error=False):
        """Update feedback label with message and appropriate color."""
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
    
    def _show_change_password_dialog(self):
        """Show password change dialog."""
        from frontend.employee.employee_password_change import EmployeePasswordChange
        
        # Open password change dialog (pass None as parent since we're already in main window)
        # The logic class will handle parent=None correctly (no redirect needed)
        password_dialog = EmployeePasswordChange(parent=self.dialog.parent())
        result = password_dialog.exec_()
        
        # If password change was successful, show success message
        if result == 1:  # QDialog.Accepted
            self._set_feedback("Password changed successfully!", success=True)



