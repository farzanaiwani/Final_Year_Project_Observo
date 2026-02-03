# ======================================================
# frontend/employee/employee_main_window.py
# Employee Main Window with Collapsible Sidebar
# ======================================================

import sys
import asyncio

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QListWidget, QListWidgetItem, QStackedWidget, QLabel, QPushButton,
    QFrame, QToolButton
)
from PyQt5.QtCore import Qt, QPropertyAnimation, QEasingCurve, QRect
from PyQt5.QtGui import QFont, QIcon
from backend.api_client.backend_employee_auth import BackendEmployeeAuth

# Import page classes
from frontend.employee.employee_dashboard import EmployeeDashboardPage
from frontend.employee.employee_tickets import EmployeeTicketsPage
from frontend.employee.employee_profile_dialog import EmployeeProfileDialog

# Color Constants
COLOR_SIDEBAR_BACKGROUND = "#002C5B"
SIDEBAR_WIDTH_EXPANDED = 330
SIDEBAR_WIDTH_COLLAPSED = 60


class EmployeeMainWindow(QMainWindow):
    PAGE_CONFIG = [
        {"name": "Dashboard", "class": EmployeeDashboardPage},
        {"name": "Tickets", "class": EmployeeTicketsPage},
    ]

    def __init__(self):
        super().__init__()
        # Ensure a saved employee token is loaded so API calls are authenticated
        try:
            from frontend.employee.utils.token_storage import load_tokens
            from backend.api_client.base_client import BaseClient
            access_token, refresh_token = load_tokens()
            if access_token:
                BaseClient.set_token(access_token)
                if refresh_token:
                    BaseClient.set_refresh_token(refresh_token)
        except Exception:
            # Non-fatal; the login page will set token on successful auth
            pass
        self.setWindowTitle("Endpoint DLP - Employee Portal")
        self.setWindowState(Qt.WindowMaximized)
        self.sidebar_expanded = True  # Track sidebar state
        self._build_ui_frame()
        self._setup_navigation()
        self.sidebar.setCurrentRow(0)

    def _build_ui_frame(self):
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)

        # --- Sidebar Container ---
        self.sidebar_container = QWidget()
        self.sidebar_container.setFixedWidth(SIDEBAR_WIDTH_EXPANDED)
        sidebar_vbox = QVBoxLayout(self.sidebar_container)
        sidebar_vbox.setContentsMargins(0, 0, 0, 0)
        sidebar_vbox.setSpacing(0)

        # App Title with Toggle Button
        title_frame = QFrame()
        title_frame.setFixedHeight(60)
        title_frame.setStyleSheet(f"background: {COLOR_SIDEBAR_BACKGROUND};")
        title_layout = QHBoxLayout(title_frame)
        title_layout.setContentsMargins(15, 0, 15, 0)
        title_layout.setSpacing(10)

        # Toggle Button (Hamburger Menu)
        self.toggle_button = QToolButton()
        self.toggle_button.setText("☰")
        self.toggle_button.setFont(QFont("MS Shell Dlg 2", 16))
        self.toggle_button.setStyleSheet("""
            QToolButton {
                background-color: transparent;
                color: white;
                border: none;
                padding: 5px;
            }
            QToolButton:hover {
                background-color: rgba(255, 255, 255, 0.1);
                border-radius: 4px;
            }
        """)
        self.toggle_button.clicked.connect(self._toggle_sidebar)
        title_layout.addWidget(self.toggle_button)

        # App Title Label
        self.app_title_label = QLabel("OBSERVO")
        self.app_title_label.setFont(QFont("STHupo", 15, QFont.Bold))
        self.app_title_label.setStyleSheet("color: white;")
        title_layout.addWidget(self.app_title_label)
        title_layout.addStretch()

        sidebar_vbox.addWidget(title_frame)

        # Sidebar List Widget
        self.sidebar = QListWidget()
        self.sidebar.setStyleSheet(f"""
            QListWidget {{
                background: {COLOR_SIDEBAR_BACKGROUND};
                border: none;
                color: white;
                font-family: "MS Shell Dlg 2";
                font-size: 13pt;
            }}
            QListWidget::item {{
                padding: 12px 15px;
                color: white;
                font-weight: bold;
            }}
            QListWidget::item:selected {{
                background: rgba(255, 255, 255, 0.1);
                border-left: 5px solid #ffc107;
            }}
        """)
        sidebar_vbox.addWidget(self.sidebar)

        root_layout.addWidget(self.sidebar_container)

        # --- Content Area with Header ---
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        # Top Header Bar
        header_frame = QFrame()
        header_frame.setFixedHeight(60)
        header_frame.setStyleSheet("background-color: white; border-bottom: 1px solid #e0e0e0;")
        header_layout = QHBoxLayout(header_frame)
        header_layout.setContentsMargins(20, 0, 20, 0)
        header_layout.setSpacing(15)

        header_layout.addStretch()

        # Exit Button
        self.exit_button = QPushButton("Exit")
        self.exit_button.setFont(QFont("MS Shell Dlg 2", 10))
        self.exit_button.setStyleSheet("""
            QPushButton {
                background-color: #dc3545;
                color: white;
                padding: 6px 16px;
                border: none;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #c82333;
            }
        """)
        self.exit_button.setToolTip("Exit Application")
        self.exit_button.clicked.connect(self._on_exit)
        header_layout.addWidget(self.exit_button)

        # Profile Icon Button
        self.profile_button = QPushButton()
        self.profile_button.setFixedSize(40, 40)
        self.profile_button.setStyleSheet("""
            QPushButton {
                background-color: #0078D7;
                border: none;
                border-radius: 20px;
                color: white;
                font-weight: bold;
                font-size: 14pt;
            }
            QPushButton:hover {
                background-color: #005a9e;
            }
        """)
        self.profile_button.setText("👤")
        self.profile_button.setToolTip("View Profile")
        self.profile_button.clicked.connect(self._show_profile_dialog)
        header_layout.addWidget(self.profile_button)

        content_layout.addWidget(header_frame)

        # Content Stack
        self.content_stack = QStackedWidget()
        self.content_stack.setStyleSheet("background-color: white;")
        content_layout.addWidget(self.content_stack, 1)

        root_layout.addWidget(content_widget, 1)
        self.setCentralWidget(root)

    def _toggle_sidebar(self):
        """Toggle sidebar expanded/collapsed state with animation."""
        self.sidebar_expanded = not self.sidebar_expanded
        
        # Remove fixed width temporarily for animation
        current_width = self.sidebar_container.width()
        self.sidebar_container.setMinimumWidth(current_width)
        self.sidebar_container.setMaximumWidth(current_width)
        
        # Animate sidebar width
        animation = QPropertyAnimation(self.sidebar_container, b"minimumWidth")
        animation.setDuration(300)
        animation.setEasingCurve(QEasingCurve.InOutQuad)
        
        if self.sidebar_expanded:
            animation.setStartValue(SIDEBAR_WIDTH_COLLAPSED)
            animation.setEndValue(SIDEBAR_WIDTH_EXPANDED)
            self.app_title_label.show()
            target_width = SIDEBAR_WIDTH_EXPANDED
        else:
            animation.setStartValue(SIDEBAR_WIDTH_EXPANDED)
            animation.setEndValue(SIDEBAR_WIDTH_COLLAPSED)
            self.app_title_label.hide()
            target_width = SIDEBAR_WIDTH_COLLAPSED
        
        # Also animate maximum width
        animation_max = QPropertyAnimation(self.sidebar_container, b"maximumWidth")
        animation_max.setDuration(300)
        animation_max.setEasingCurve(QEasingCurve.InOutQuad)
        animation_max.setStartValue(current_width)
        animation_max.setEndValue(target_width)
        
        animation.start()
        animation_max.start()
        
        # Set fixed width after animation completes
        def set_fixed_width():
            self.sidebar_container.setFixedWidth(target_width)
            self.sidebar_container.setMinimumWidth(0)
            self.sidebar_container.setMaximumWidth(16777215)  # Qt default
        
        # Use QTimer to set fixed width after animation
        from PyQt5.QtCore import QTimer
        QTimer.singleShot(310, set_fixed_width)

    def _setup_navigation(self):
        for config in self.PAGE_CONFIG:
            QListWidgetItem(config["name"], self.sidebar)
            # Only create page instances when needed to avoid concurrent async tasks
            self.content_stack.addWidget(QWidget())  # Placeholder

        self.sidebar.currentRowChanged.connect(self._on_page_changed)
        self.page_instances = {}

    def _on_page_changed(self, index):
        if index not in self.page_instances:
            # Create page instance only when first accessed
            config = self.PAGE_CONFIG[index]
            page_instance = config["class"]()
            self.page_instances[index] = page_instance
            self.content_stack.removeWidget(self.content_stack.widget(index))
            self.content_stack.insertWidget(index, page_instance)

        self.content_stack.setCurrentIndex(index)

    def _show_profile_dialog(self):
        """Show employee profile dialog."""
        profile_dialog = EmployeeProfileDialog(parent=self)
        profile_dialog.exec_()
    
    def _on_exit(self):
        """Handle exit button click."""
        from PyQt5.QtWidgets import QMessageBox
        
        reply = QMessageBox.question(
            self,
            "Exit Application",
            "Are you sure you want to exit the Employee Portal?\n\n"
            "The monitoring agent will continue running in the background.\n"
            "To stop monitoring, use the tray icon menu.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            self.close()


# -------------------------------------------------------------
# MAIN ENTRYPOINT WITH QASYNC
# -------------------------------------------------------------
if __name__ == "__main__":
    from qasync import QEventLoop
    from frontend.employee.employee_login import EmployeeLogin
    
    # Create QApplication
    app = QApplication(sys.argv)
    
    # Create and set the qasync event loop
    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)
    
    # Create and show login window
    login_window = EmployeeLogin()
    login_window.show()
    
    # Run the event loop
    with loop:
        loop.run_forever()

