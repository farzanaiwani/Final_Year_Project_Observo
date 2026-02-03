# ======================================================
# frontend/employee/employee_dashboard.py
# Employee Dashboard Page
# ======================================================

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QScrollArea,
    QTableWidget, QTableWidgetItem, QHeaderView, QPushButton
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont, QColor
import asyncio
from datetime import datetime
from backend.api_client.backend_employee_auth import BackendEmployeeAuth
from frontend.employee.utils.qt_safe import safe_timer_start, safe_timer_stop

APP_FONT = "MS Shell Dlg 2"
COLOR_PRIMARY = "#0078D7"
COLOR_SUCCESS = "#28a745"
COLOR_WARNING = "#ffc107"
COLOR_DANGER = "#d9534f"
COLOR_INFO = "#17a2b8"


# ======================================================
# 1️⃣ UI CLASS
# ======================================================
class Ui_EmployeeDashboardPage(object):
    def setupUi(self, page_widget):
        self.main_layout = QVBoxLayout(page_widget)
        self.main_layout.setContentsMargins(30, 20, 30, 20)
        self.main_layout.setSpacing(25)

        # --- Header ---
        header_layout = QHBoxLayout()
        self.title_label = QLabel("Dashboard")
        self.title_label.setFont(QFont(APP_FONT, 28, QFont.Bold))
        self.title_label.setStyleSheet("color: #1a1a1a;")

        self.last_updated_label = QLabel("Last updated: Loading...")
        self.last_updated_label.setFont(QFont(APP_FONT, 11))
        self.last_updated_label.setStyleSheet("color: #666; padding: 4px 8px; border-radius: 4px;")

        # Refresh button
        self.refresh_button = QPushButton("🔄 Refresh")
        self.refresh_button.setFont(QFont(APP_FONT, 10))
        self.refresh_button.setStyleSheet("""
            QPushButton {
                background-color: #0078D7; color: white; padding: 6px 12px; border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #005a9e;
            }
        """)

        header_layout.addWidget(self.title_label, alignment=Qt.AlignLeft)
        header_layout.addStretch()
        header_layout.addWidget(self.last_updated_label, alignment=Qt.AlignRight)
        header_layout.addWidget(self.refresh_button)
        self.main_layout.addLayout(header_layout)

        # --- Top Cards Row ---
        cards_layout = QHBoxLayout()
        cards_layout.setSpacing(20)

        # Monitoring Status Card
        self.monitoring_status_card = self._create_status_card("Monitoring Status", "OFFLINE")
        cards_layout.addWidget(self.monitoring_status_card, 1)

        # Recent Asset Card
        self.recent_asset_card = self._create_info_card("Recent Monitored Asset", "No asset data")
        cards_layout.addWidget(self.recent_asset_card, 1)

        self.main_layout.addLayout(cards_layout)

        # --- Bottom Section: Detection History and Tickets ---
        bottom_layout = QHBoxLayout()
        bottom_layout.setSpacing(20)

        # Detection History Section
        detection_frame = QFrame()
        detection_frame.setStyleSheet("""
            QFrame {
                background: #f8f9fa;
                border: none;
                border-radius: 8px;
                padding: 15px;
            }
        """)
        detection_layout = QVBoxLayout(detection_frame)
        detection_layout.setContentsMargins(10, 10, 10, 10)
        detection_layout.setSpacing(10)

        detection_title = QLabel("Detection History")
        detection_title.setFont(QFont(APP_FONT, 14, QFont.Bold))
        detection_title.setStyleSheet("color: #1a1a1a; margin-bottom: 8px;")
        detection_layout.addWidget(detection_title)

        self.detection_table = QTableWidget()
        self.detection_table.setColumnCount(5)
        self.detection_table.setHorizontalHeaderLabels(["Timestamp", "Asset", "Type", "Severity", "Status"])
        self.detection_table.horizontalHeader().setFont(QFont(APP_FONT, 10, QFont.Bold))
        self.detection_table.horizontalHeader().setStyleSheet("background-color: #e9ecef;")
        self.detection_table.setAlternatingRowColors(True)
        self.detection_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.detection_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.detection_table.verticalHeader().setVisible(False)
        self.detection_table.setShowGrid(False)
        self.detection_table.setStyleSheet("""
            QTableWidget {
                background-color: white;
                border: 1px solid #dee2e6;
                border-radius: 4px;
            }
            QTableWidget::item {
                padding: 8px;
            }
        """)
        
        # Set column widths
        header = self.detection_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)  # Timestamp
        header.setSectionResizeMode(1, QHeaderView.Stretch)  # Asset
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)  # Type
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)  # Severity
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)  # Status

        detection_layout.addWidget(self.detection_table, 1)
        bottom_layout.addWidget(detection_frame, 1)

        # Tickets Section
        tickets_frame = QFrame()
        tickets_frame.setStyleSheet("""
            QFrame {
                background: #f8f9fa;
                border: none;
                border-radius: 8px;
                padding: 15px;
            }
        """)
        tickets_layout = QVBoxLayout(tickets_frame)
        tickets_layout.setContentsMargins(10, 10, 10, 10)
        tickets_layout.setSpacing(10)

        tickets_title = QLabel("Tickets Summary")
        tickets_title.setFont(QFont(APP_FONT, 14, QFont.Bold))
        tickets_title.setStyleSheet("color: #1a1a1a; margin-bottom: 8px;")
        tickets_layout.addWidget(tickets_title)

        self.tickets_table = QTableWidget()
        self.tickets_table.setColumnCount(4)
        self.tickets_table.setHorizontalHeaderLabels(["Title", "Category", "Status", "Created"])
        self.tickets_table.horizontalHeader().setFont(QFont(APP_FONT, 10, QFont.Bold))
        self.tickets_table.horizontalHeader().setStyleSheet("background-color: #e9ecef;")
        self.tickets_table.setAlternatingRowColors(True)
        self.tickets_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.tickets_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tickets_table.verticalHeader().setVisible(False)
        self.tickets_table.setShowGrid(False)
        self.tickets_table.setStyleSheet("""
            QTableWidget {
                background-color: white;
                border: 1px solid #dee2e6;
                border-radius: 4px;
            }
            QTableWidget::item {
                padding: 8px;
            }
        """)
        
        # Set column widths
        tickets_header = self.tickets_table.horizontalHeader()
        tickets_header.setSectionResizeMode(0, QHeaderView.Stretch)  # Title
        tickets_header.setSectionResizeMode(1, QHeaderView.ResizeToContents)  # Category
        tickets_header.setSectionResizeMode(2, QHeaderView.ResizeToContents)  # Status
        tickets_header.setSectionResizeMode(3, QHeaderView.ResizeToContents)  # Created

        tickets_layout.addWidget(self.tickets_table, 1)
        bottom_layout.addWidget(tickets_frame, 1)

        self.main_layout.addLayout(bottom_layout, 1)
        self.main_layout.addStretch()

    def _create_status_card(self, title, status):
        """Create a status card with color coding."""
        card = QFrame()
        card.setStyleSheet("""
            QFrame {
                background: white;
                border: 2px solid #dee2e6;
                border-radius: 8px;
                padding: 15px;
            }
        """)
        layout = QVBoxLayout(card)
        layout.setSpacing(8)

        title_label = QLabel(title)
        title_label.setFont(QFont(APP_FONT, 12))
        title_label.setStyleSheet("color: #6c757d;")
        layout.addWidget(title_label)

        self.status_value_label = QLabel(status)
        self.status_value_label.setFont(QFont(APP_FONT, 18, QFont.Bold))
        layout.addWidget(self.status_value_label)

        return card

    def _create_info_card(self, title, info):
        """Create an info card."""
        card = QFrame()
        card.setStyleSheet("""
            QFrame {
                background: white;
                border: 2px solid #dee2e6;
                border-radius: 8px;
                padding: 15px;
            }
        """)
        layout = QVBoxLayout(card)
        layout.setSpacing(8)

        title_label = QLabel(title)
        title_label.setFont(QFont(APP_FONT, 12))
        title_label.setStyleSheet("color: #6c757d;")
        layout.addWidget(title_label)

        self.info_value_label = QLabel(info)
        self.info_value_label.setFont(QFont(APP_FONT, 11))
        self.info_value_label.setStyleSheet("color: #333333;")
        self.info_value_label.setWordWrap(True)
        layout.addWidget(self.info_value_label)

        return card


# ======================================================
# 2️⃣ LOGIC CLASS
# ======================================================
class EmployeeDashboardLogic:
    def __init__(self, ui_class, page_widget):
        self.ui = ui_class
        self.page_widget = page_widget
        self.backend = BackendEmployeeAuth()

        # Connect refresh button
        self.ui.refresh_button.clicked.connect(
            lambda: asyncio.create_task(self._refresh_dashboard_async())
        )

        # Auto-refresh every 5 minutes (300000 ms)
        self.timer = QTimer(self.page_widget)
        self.timer.timeout.connect(
            lambda: asyncio.create_task(self._refresh_dashboard_async())
        )
        safe_timer_start(self.timer, 300000, "EmployeeDashboard.timer")  # 5 minutes

        # Initial load
        QTimer.singleShot(0, lambda: asyncio.create_task(self._refresh_dashboard_async()))

    async def _refresh_dashboard_async(self):
        """Fetch dashboard data from backend and update UI."""
        from frontend.employee.utils.logger import get_logger
        logger = get_logger(__name__)
        
        try:
            # Update last updated label to show loading
            self.ui.last_updated_label.setText("Last updated: Loading...")
            self.ui.refresh_button.setEnabled(False)

            # Check if we have a token before making the request
            from backend.api_client.base_client import BaseClient
            token = BaseClient.TOKEN
            if not token:
                error_msg = "No authentication token. Please login again."
                logger.warning("Dashboard refresh failed: No token")
                self.ui.last_updated_label.setText(f"Error: {error_msg}")
                self._clear_ui()
                return

            logger.debug("Fetching dashboard data...")
            # Run synchronous API call in executor to avoid blocking event loop
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(None, self.backend.get_dashboard_data)

            logger.debug(f"Dashboard API response status: {response.get('status')}")

            if response.get("status") == "success":
                dashboard = response.get("dashboard", {})
                logger.debug(f"Dashboard data received: {list(dashboard.keys()) if isinstance(dashboard, dict) else 'not a dict'}")
                self._update_ui(dashboard)
                
                # Update last updated timestamp
                last_updated = dashboard.get("last_updated", "")
                if last_updated:
                    try:
                        # Parse ISO format and format for display
                        dt = datetime.fromisoformat(last_updated.replace('Z', '+00:00'))
                        formatted_time = dt.strftime('%Y-%m-%d %H:%M:%S')
                        self.ui.last_updated_label.setText(f"Last updated: {formatted_time}")
                    except:
                        self.ui.last_updated_label.setText(f"Last updated: {last_updated}")
            else:
                error_msg = response.get("message", "Failed to load dashboard data.")
                logger.error(f"Dashboard API error: {error_msg}")
                self.ui.last_updated_label.setText(f"Error: {error_msg}")
                self._clear_ui()

        except Exception as e:
            # Log full error details for debugging
            logger.error(f"Dashboard refresh error: {e}", exc_info=True)
            error_display = "Failed to load dashboard. Please check backend connection."
            self.ui.last_updated_label.setText(f"Error: {error_display}")
            self._clear_ui()
        finally:
            self.ui.refresh_button.setEnabled(True)

    def _update_ui(self, dashboard):
        """Update UI elements with dashboard data."""
        # Update monitoring status
        monitoring_status = dashboard.get("monitoring_status", "OFFLINE")
        self.ui.status_value_label.setText(monitoring_status)
        
        # Set color based on status
        if monitoring_status == "ACTIVE":
            color = COLOR_SUCCESS
        elif monitoring_status == "IDLE":
            color = COLOR_WARNING
        else:
            color = COLOR_DANGER
        
        self.ui.status_value_label.setStyleSheet(f"color: {color}; font-weight: bold;")

        # Update recent asset
        recent_asset = dashboard.get("recent_monitored_asset")
        if recent_asset:
            asset_name = recent_asset.get("asset_name", "Unknown")
            asset_type = "Application" if recent_asset.get("is_application") else "Document"
            category = recent_asset.get("category", "N/A")
            info_text = f"{asset_name}\nType: {asset_type}\nCategory: {category}"
        else:
            info_text = "No monitored assets"
        
        self.ui.info_value_label.setText(info_text)

        # Update detection history
        detection_history = dashboard.get("detection_history", [])
        self._populate_detection_table(detection_history)

        # Update tickets
        tickets = dashboard.get("open_tickets_summary", [])
        self._populate_tickets_table(tickets)

    def _populate_detection_table(self, detections):
        """Populate detection history table."""
        self.ui.detection_table.setRowCount(len(detections))
        
        for row, detection in enumerate(detections):
            # Timestamp
            timestamp = detection.get("timestamp", "")
            if timestamp:
                try:
                    dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                    timestamp_str = dt.strftime('%Y-%m-%d %H:%M')
                except:
                    timestamp_str = timestamp[:16] if len(timestamp) > 16 else timestamp
            else:
                timestamp_str = "N/A"
            
            self.ui.detection_table.setItem(row, 0, QTableWidgetItem(timestamp_str))

            # Asset name
            asset_name = detection.get("asset_name", "N/A")
            self.ui.detection_table.setItem(row, 1, QTableWidgetItem(asset_name))

            # Type
            trigger_type = detection.get("trigger_type", "N/A")
            self.ui.detection_table.setItem(row, 2, QTableWidgetItem(trigger_type))

            # Severity
            severity = detection.get("severity", "N/A")
            severity_item = QTableWidgetItem(severity)
            if severity == "High":
                severity_item.setForeground(QColor(COLOR_DANGER))
            elif severity == "Low":
                severity_item.setForeground(QColor(COLOR_INFO))
            self.ui.detection_table.setItem(row, 3, severity_item)

            # Review status
            review_status = detection.get("review_status", "New")
            status_item = QTableWidgetItem(review_status)
            if review_status == "True Positive":
                status_item.setForeground(QColor(COLOR_DANGER))
            elif review_status == "False Positive":
                status_item.setForeground(QColor(COLOR_SUCCESS))
            else:
                status_item.setForeground(QColor(COLOR_WARNING))
            self.ui.detection_table.setItem(row, 4, status_item)

    def _populate_tickets_table(self, tickets):
        """Populate tickets table."""
        self.ui.tickets_table.setRowCount(len(tickets))
        
        for row, ticket in enumerate(tickets):
            # Title
            title = ticket.get("title", "No title")
            if len(title) > 50:
                title = title[:47] + "..."
            self.ui.tickets_table.setItem(row, 0, QTableWidgetItem(title))

            # Category
            category = ticket.get("category", "N/A")
            self.ui.tickets_table.setItem(row, 1, QTableWidgetItem(category))

            # Status
            status = ticket.get("current_status", "N/A")
            status_item = QTableWidgetItem(status)
            if status in ["OPEN", "IN_PROGRESS"]:
                status_item.setForeground(QColor(COLOR_WARNING))
            elif "RESOLVED" in status:
                status_item.setForeground(QColor(COLOR_SUCCESS))
            else:
                status_item.setForeground(QColor(COLOR_INFO))
            self.ui.tickets_table.setItem(row, 2, status_item)

            # Created date
            created_at = ticket.get("created_at", "")
            if created_at:
                try:
                    dt = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                    created_str = dt.strftime('%Y-%m-%d')
                except:
                    created_str = created_at[:10] if len(created_at) > 10 else created_at
            else:
                created_str = "N/A"
            self.ui.tickets_table.setItem(row, 3, QTableWidgetItem(created_str))

    def _clear_ui(self):
        """Clear UI when data load fails."""
        self.ui.status_value_label.setText("OFFLINE")
        self.ui.status_value_label.setStyleSheet(f"color: {COLOR_DANGER}; font-weight: bold;")
        self.ui.info_value_label.setText("No data available")
        self.ui.detection_table.setRowCount(0)
        self.ui.tickets_table.setRowCount(0)


# ======================================================
# 3️⃣ WRAPPER CLASS
# ======================================================
class EmployeeDashboardPage(QWidget):
    """Employee Dashboard Page with auto-refresh."""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        
        self.content_widget = QWidget()
        self.content_widget.setStyleSheet("background-color: white;")
        
        self.ui = Ui_EmployeeDashboardPage()
        self.ui.setupUi(self.content_widget)
        
        # Scroll area for content
        self.global_scroll_area = QScrollArea()
        self.global_scroll_area.setWidgetResizable(True)
        self.global_scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.global_scroll_area.setWidget(self.content_widget)
        
        master_page_layout = QVBoxLayout(self)
        master_page_layout.setContentsMargins(0, 0, 0, 0)
        master_page_layout.addWidget(self.global_scroll_area)
        
        # Initialize logic
        self.logic = EmployeeDashboardLogic(self.ui, self)
