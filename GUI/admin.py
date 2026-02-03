# ======================================================
# GUI/admin_auth.py
# Admin Login & Registration Page (stand-alone dialog)
# ======================================================

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTabWidget, QWidget
)
from PyQt5.QtGui import QFont
from PyQt5.QtCore import Qt
import asyncio
from backend.api_client.backend_admin_auth import BackendAuthAdmin
from GUI.main_window import AdminMainWindow
import asyncio


# ======================================================
# 1️⃣ WRAPPER CLASS
# ======================================================
class AdminAuthPage(QDialog):
    """
    Stand-alone dialog for Admin Login and Registration.
    This dialog appears before loading the main window.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.ui = Ui_AdminAuthPage()
        self.ui.setupUi(self)

        self.logic = AdminAuthLogic(self.ui, self)
        self.setWindowTitle("Admin Authentication")
        self.resize(420, 450)
        self.setStyleSheet("background-color: white; border-radius: 12px;")



# ======================================================
# 2️⃣ UI CLASS
# ======================================================
class Ui_AdminAuthPage(object):
    def setupUi(self, dialog):
        main_layout = QVBoxLayout(dialog)
        main_layout.setContentsMargins(40, 40, 40, 40)
        main_layout.setSpacing(20)

        # --- Header ---
        title_label = QLabel("Admin Portal")
        title_label.setFont(QFont("MS Shell Dlg 2", 22, QFont.Bold))
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setStyleSheet("color: #1a1a1a;")
        main_layout.addWidget(title_label)

        subtitle_label = QLabel("Sign in or create an admin account")
        subtitle_label.setFont(QFont("MS Shell Dlg 2", 11))
        subtitle_label.setAlignment(Qt.AlignCenter)
        subtitle_label.setStyleSheet("color: #6c757d;")
        main_layout.addWidget(subtitle_label)

        # --- Tabs (Login / Register) ---
        self.tab_widget = QTabWidget()
        self.tab_widget.setFont(QFont("MS Shell Dlg 2", 11))
        main_layout.addWidget(self.tab_widget)

        # --- Login Tab ---
        self.login_tab = QWidget()
        login_layout = QVBoxLayout(self.login_tab)
        login_layout.setSpacing(12)

        self.login_email = QLineEdit()
        self.login_email.setPlaceholderText("Email Address")
        self.login_password = QLineEdit()
        self.login_password.setPlaceholderText("Password")
        self.login_password.setEchoMode(QLineEdit.Password)

        for w in (self.login_email, self.login_password):
            w.setFont(QFont("MS Shell Dlg 2", 11))
            w.setStyleSheet("padding: 8px; border: 1px solid #dcdcdc; border-radius: 6px;")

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

        login_layout.addWidget(self.login_email)
        login_layout.addWidget(self.login_password)
        login_layout.addWidget(self.login_button)
        self.tab_widget.addTab(self.login_tab, "Login")

        # --- Register Tab ---
        self.register_tab = QWidget()
        register_layout = QVBoxLayout(self.register_tab)
        register_layout.setSpacing(12)

        self.reg_name = QLineEdit()
        self.reg_name.setPlaceholderText("Full Name")
        self.reg_email = QLineEdit()
        self.reg_email.setPlaceholderText("Email Address")
        self.reg_password = QLineEdit()
        self.reg_password.setPlaceholderText("Password")
        self.reg_password.setEchoMode(QLineEdit.Password)
        self.reg_confirm_password = QLineEdit()
        self.reg_confirm_password.setPlaceholderText("Confirm Password")
        self.reg_confirm_password.setEchoMode(QLineEdit.Password)

        for w in (self.reg_name, self.reg_email, self.reg_password, self.reg_confirm_password):
            w.setFont(QFont("MS Shell Dlg 2", 11))
            w.setStyleSheet("padding: 8px; border: 1px solid #dcdcdc; border-radius: 6px;")

        self.register_button = QPushButton("Register")
        self.register_button.setFont(QFont("MS Shell Dlg 2", 11, QFont.Bold))
        self.register_button.setStyleSheet("""
            QPushButton {
                background-color: #0078D7; color: white; padding: 8px; border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #005a9e;
            }
        """)

        register_layout.addWidget(self.reg_name)
        register_layout.addWidget(self.reg_email)
        register_layout.addWidget(self.reg_password)
        register_layout.addWidget(self.reg_confirm_password)
        register_layout.addWidget(self.register_button)
        self.tab_widget.addTab(self.register_tab, "Register")

        # --- Feedback Label ---
        self.feedback_label = QLabel("")
        self.feedback_label.setAlignment(Qt.AlignCenter)
        self.feedback_label.setStyleSheet("color: #d9534f; font-size: 11px;")
        main_layout.addWidget(self.feedback_label)




class AdminAuthLogic:
    def __init__(self, ui_class, dialog):
        self.ui = ui_class
        self.dialog = dialog
        self.backend = BackendAuthAdmin()

        # Connect signals
        self.ui.login_button.clicked.connect(lambda: asyncio.create_task(self._handle_login_async()))
        self.ui.register_button.clicked.connect(lambda: asyncio.create_task(self._handle_register_async()))

    # ------------------------------------------------
    # LOGIN
    # ------------------------------------------------
    async def _handle_login_async(self):
        email = self.ui.login_email.text().strip()
        password = self.ui.login_password.text().strip()

        if not email or not password:
            self._set_feedback("Please fill in all fields.", error=True)
            return

        try:
            response = await self.backend.login_admin(email, password)
            if response.get("status") == "success":
                token = response.get("token")
                self.backend.save_token_to_file(token)  # optional, for reuse
                self._set_feedback("Login successful. Loading dashboard...", success=True)
                await asyncio.sleep(0.6)
                self.main_window = AdminMainWindow()
                self.main_window.show()
                self.dialog.accept()
            else:
                self._set_feedback(response.get("message", "Login failed."), error=True)
        except Exception as e:
            self._set_feedback(f"Connection error: {e}", error=True)

    # ------------------------------------------------
    # REGISTER
    # ------------------------------------------------
    async def _handle_register_async(self):
        name = self.ui.reg_name.text().strip()
        email = self.ui.reg_email.text().strip()
        pw = self.ui.reg_password.text().strip()
        confirm_pw = self.ui.reg_confirm_password.text().strip()

        if not all([name, email, pw, confirm_pw]):
            self._set_feedback("Please fill in all fields.", error=True)
            return
        if pw != confirm_pw:
            self._set_feedback("Passwords do not match.", error=True)
            return

        try:
            response = await self.backend.register_admin(name, email, pw)
            if response.get("status") == "success":
                self._set_feedback("Registration successful! You can now log in.", success=True)
                await asyncio.sleep(0.5)
                self.ui.tab_widget.setCurrentIndex(0)  # Switch to Login tab
            else:
                self._set_feedback(response.get("message", "Registration failed."), error=True)
        except Exception as e:
            self._set_feedback(f"Connection error: {e}", error=True)

    # ------------------------------------------------
    # Helper: feedback label
    # ------------------------------------------------
    def _set_feedback(self, message, success=False, error=False):
        color = "green" if success else "red" if error else "#333"
        self.ui.feedback_label.setStyleSheet(f"color: {color}; font-weight: bold;")
        self.ui.feedback_label.setText(message)
