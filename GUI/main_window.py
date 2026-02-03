# GUI/main_window.py
import sys
import builtins
import asyncio
from qasync import QEventLoop

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, 
    QListWidget, QListWidgetItem, QStackedWidget, QLabel, QVBoxLayout
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont

# --- Import All Page Classes ---
from GUI.admin_settings import SettingsPage
from GUI.high_risk_user import HighRiskUserPage
from GUI.detection_logs import DetectionLogsPage
from GUI.admin_application_monitoring import ApplicationMonitoringPage
from GUI.admin_doc_monitoring import DocumentMonitoringPage
from GUI.admin_user import UsersPage
from GUI.admin_OCR import OCRKeywordsPage
from GUI.admin_dashboard import DashboardPage
from GUI.admin_tickets import TicketsPage
from GUI.admin_device_inventory import AdminDeviceInventoryPage
from backend.api_client.backend_admin_auth import BackendAuthAdmin

# --- Color Constant ---
COLOR_SIDEBAR_BACKGROUND = "#002C5B"


class AdminMainWindow(QMainWindow):
    PAGE_CONFIG = [
        {"name": "Dashboard", "class": DashboardPage},
        {"name": "Users", "class": UsersPage},
        {"name": "Application Monitoring", "class": ApplicationMonitoringPage},
        {"name": "Document Monitoring", "class": DocumentMonitoringPage},
        {"name": "Manage OCR Keywords", "class": OCRKeywordsPage},
        {"name": "High-Risk Users", "class": HighRiskUserPage},
        {"name": "Detection Logs", "class": DetectionLogsPage},
        {"name": "Tickets", "class": TicketsPage},
        {"name": "Devices", "class": AdminDeviceInventoryPage},
        {"name": "Settings", "class": SettingsPage},
    ]

    def __init__(self):
        super().__init__()
        # Ensure a saved admin token is loaded so API calls are authenticated
        try:
            BackendAuthAdmin.load_token_from_file()
        except Exception:
            # Non-fatal; the login page will set token on successful auth
            pass
        self.setWindowTitle("Endpoint DLP - Admin Console")
        self.setWindowState(Qt.WindowMaximized)
        self._build_ui_frame()
        self._setup_navigation()
        self.sidebar.setCurrentRow(0)

    def _build_ui_frame(self):
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)

        sidebar_container = QWidget()
        sidebar_vbox = QVBoxLayout(sidebar_container)
        sidebar_vbox.setContentsMargins(0, 0, 0, 0)
        sidebar_vbox.setSpacing(0)

        app_title_label = QLabel("OBSERVO")
        app_title_label.setFixedWidth(330)
        app_title_label.setFont(QFont("STHupo", 15, QFont.Bold))
        app_title_label.setStyleSheet(f"""
            color: white;
            padding: 20px 0px 20px 15px;
            background: {COLOR_SIDEBAR_BACKGROUND};
        """)

        self.sidebar = QListWidget()
        self.sidebar.setFixedWidth(330)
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

        sidebar_vbox.addWidget(app_title_label)
        sidebar_vbox.addWidget(self.sidebar)

        root_layout.addWidget(sidebar_container)

        self.content_stack = QStackedWidget()
        self.content_stack.setStyleSheet("background-color: white;")
        root_layout.addWidget(self.content_stack, 1)
        self.setCentralWidget(root)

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


# -------------------------------------------------------------
# MAIN ENTRYPOINT WITH QASYNC
# -------------------------------------------------------------
if __name__ == "__main__":
    from GUI.admin import AdminAuthPage
    
    # Create QApplication
    app = QApplication(sys.argv)
    
    # Create and set the qasync event loop
    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)
    
    # Create and show login window
    login_window = AdminAuthPage()
    login_window.show()
    
    # Run the event loop
    with loop:
        loop.run_forever()


# -------------------------------------------------------------
# DEBUG IMPORT TRACER (Optional - comment out if not needed)
# -------------------------------------------------------------
# _real_import = builtins.__import__

# def traced_import(name, *args, **kwargs):
#     if name.startswith("GUI") or name.startswith("backend"):
#         print(f"📦 Importing: {name}")
#     return _real_import(name, *args, **kwargs)

# builtins.__import__ = traced_import