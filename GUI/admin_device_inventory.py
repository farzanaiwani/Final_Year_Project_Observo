# ================================================================
# GUI/admin_device_inventory.py
# Device Inventory Management Page
# Shows all registered DLP devices/endpoints with heartbeat status
# ================================================================

import asyncio
from datetime import datetime, timedelta
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QAbstractItemView
)
from PyQt5.QtGui import QFont, QColor
from PyQt5.QtCore import Qt, QTimer
import httpx
import logging

logger = logging.getLogger(__name__)

APP_FONT = "MS Shell Dlg 2"
BACKEND_URL = "http://127.0.0.1:8001"


# ================================================================
# Device Inventory Table Widget
# ================================================================
class DeviceInventoryTable(QTableWidget):
    """Custom table widget for device inventory"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        
        # Table configuration
        self.setColumnCount(8)
        self.setHorizontalHeaderLabels([
            "Device ID", "Hostname", "OS Version", "App Version",
            "IP Address", "Last Seen", "Status", "Actions"
        ])
        
        # Table styling
        self.setFont(QFont(APP_FONT, 10))
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        
        # Column widths
        header = self.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)  # Device ID
        header.setSectionResizeMode(1, QHeaderView.Stretch)  # Hostname
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)  # OS
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)  # App Version
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)  # IP
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)  # Last Seen
        header.setSectionResizeMode(6, QHeaderView.ResizeToContents)  # Status
        header.setSectionResizeMode(7, QHeaderView.ResizeToContents)  # Actions
        
        # Style
        self.setStyleSheet("""
            QTableWidget {
                background-color: white;
                border: 1px solid #ddd;
                gridline-color: #e0e0e0;
            }
            QTableWidget::item {
                padding: 8px;
            }
            QTableWidget::item:selected {
                background-color: #e3f2fd;
                color: black;
            }
            QHeaderView::section {
                background-color: #f5f5f5;
                padding: 8px;
                border: none;
                border-right: 1px solid #ddd;
                border-bottom: 2px solid #ddd;
                font-weight: bold;
            }
        """)


# ================================================================
# Device Inventory UI Class
# ================================================================
class Ui_DeviceInventoryPage(object):
    def setupUi(self, page_widget):
        # Root Layout
        self.main_layout = QVBoxLayout(page_widget)
        self.main_layout.setContentsMargins(30, 15, 30, 15)
        self.main_layout.setSpacing(18)
        
        # --- Header ---
        header_layout = QHBoxLayout()
        
        self.title_label = QLabel("Device Inventory")
        self.title_label.setFont(QFont(APP_FONT, 24, QFont.Bold))
        self.title_label.setStyleSheet("color: #1a1a1a;")
        
        self.last_updated_label = QLabel("Last Updated: Never")
        self.last_updated_label.setFont(QFont(APP_FONT, 10))
        self.last_updated_label.setStyleSheet("color: #6c757d;")
        
        header_layout.addWidget(self.title_label)
        header_layout.addStretch()
        header_layout.addWidget(self.last_updated_label)
        self.main_layout.addLayout(header_layout)
        
        # --- Stats Cards ---
        stats_layout = QHBoxLayout()
        
        # Total Devices Card
        self.total_devices_card = self._create_stat_card("Total Devices", "0", "#2196F3")
        stats_layout.addWidget(self.total_devices_card)
        
        # Online Devices Card
        self.online_devices_card = self._create_stat_card("Online", "0", "#4CAF50")
        stats_layout.addWidget(self.online_devices_card)
        
        # Offline Devices Card
        self.offline_devices_card = self._create_stat_card("Offline", "0", "#F44336")
        stats_layout.addWidget(self.offline_devices_card)
        
        stats_layout.addStretch()
        self.main_layout.addLayout(stats_layout)
        
        # --- Controls ---
        controls_layout = QHBoxLayout()
        
        self.refresh_btn = QPushButton("🔄 Refresh")
        self.refresh_btn.setFont(QFont(APP_FONT, 11))
        self.refresh_btn.setStyleSheet(
            "padding: 8px 16px; background-color: #2196F3; color: white; "
            "border-radius: 6px; font-weight: bold;"
        )
        
        self.auto_refresh_label = QLabel("Auto-refresh: 30s")
        self.auto_refresh_label.setFont(QFont(APP_FONT, 10))
        self.auto_refresh_label.setStyleSheet("color: #6c757d; margin-left: 10px;")
        
        controls_layout.addWidget(self.refresh_btn)
        controls_layout.addWidget(self.auto_refresh_label)
        controls_layout.addStretch()
        self.main_layout.addLayout(controls_layout)
        
        # --- Device Table ---
        self.device_table = DeviceInventoryTable()
        self.main_layout.addWidget(self.device_table)
    
    def _create_stat_card(self, title, value, color):
        """Create a statistics card widget"""
        card = QWidget()
        card.setFixedSize(180, 80)
        card.setStyleSheet(f"""
            QWidget {{
                background-color: {color};
                border-radius: 8px;
            }}
        """)
        
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 8, 12, 8)
        
        title_label = QLabel(title)
        title_label.setFont(QFont(APP_FONT, 10))
        title_label.setStyleSheet("color: white; font-weight: bold;")
        
        value_label = QLabel(value)
        value_label.setFont(QFont(APP_FONT, 24, QFont.Bold))
        value_label.setStyleSheet("color: white;")
        value_label.setObjectName(f"{title.lower().replace(' ', '_')}_value")
        
        layout.addWidget(title_label)
        layout.addWidget(value_label)
        layout.addStretch()
        
        return card


# ================================================================
# Device Inventory Page Logic
# ================================================================
class AdminDeviceInventoryPage(QWidget):
    def __init__(self):
        super().__init__()
        self.ui = Ui_DeviceInventoryPage()
        self.ui.setupUi(self)
        
        # Connect signals
        self.ui.refresh_btn.clicked.connect(self.load_devices)
        
        # Auto-refresh timer (every 30 seconds)
        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.load_devices)
        self.refresh_timer.start(30000)  # 30 seconds
        
        # Load initial data
        asyncio.create_task(self._async_load_devices())
    
    def load_devices(self):
        """Load devices (sync wrapper for async call)"""
        asyncio.create_task(self._async_load_devices())
    
    async def _async_load_devices(self):
        """Fetch and display device inventory"""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                # Get devices
                response = await client.get(f"{BACKEND_URL}/devices/")
                
                if response.status_code == 200:
                    devices = response.json()
                    self._populate_table(devices)
                    
                    # Get counts
                    count_response = await client.get(f"{BACKEND_URL}/devices/count")
                    if count_response.status_code == 200:
                        counts = count_response.json()
                        self._update_stats(counts)
                    
                    # Update timestamp
                    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    self.ui.last_updated_label.setText(f"Last Updated: {now}")
                    
                else:
                    logger.error(f"Failed to load devices: {response.status_code}")
                    QMessageBox.warning(
                        self,
                        "Error",
                        f"Failed to load devices: {response.status_code}"
                    )
                    
        except Exception as e:
            logger.error(f"Error loading devices: {e}")
            QMessageBox.warning(
                self,
                "Error",
                f"Failed to load devices: {str(e)}"
            )
    
    def _populate_table(self, devices):
        """Populate the device table with data"""
        self.ui.device_table.setRowCount(0)
        
        for device in devices:
            row = self.ui.device_table.rowCount()
            self.ui.device_table.insertRow(row)
            
            # Device ID (truncated)
            device_id = device.get("device_id", "")
            device_id_display = device_id[:8] + "..." if len(device_id) > 8 else device_id
            self.ui.device_table.setItem(row, 0, QTableWidgetItem(device_id_display))
            
            # Hostname
            hostname = device.get("hostname", "Unknown")
            self.ui.device_table.setItem(row, 1, QTableWidgetItem(hostname))
            
            # OS Version
            os_version = device.get("os_version", "Unknown")
            self.ui.device_table.setItem(row, 2, QTableWidgetItem(os_version))
            
            # App Version
            app_version = device.get("app_version", "Unknown")
            self.ui.device_table.setItem(row, 3, QTableWidgetItem(app_version))
            
            # IP Address
            ip_address = device.get("ip_address", "N/A")
            self.ui.device_table.setItem(row, 4, QTableWidgetItem(ip_address))
            
            # Last Seen (formatted)
            last_seen = device.get("last_seen", "")
            if last_seen:
                try:
                    dt = datetime.fromisoformat(last_seen.replace("Z", "+00:00"))
                    time_ago = self._format_time_ago(dt)
                    self.ui.device_table.setItem(row, 5, QTableWidgetItem(time_ago))
                except:
                    self.ui.device_table.setItem(row, 5, QTableWidgetItem(last_seen))
            else:
                self.ui.device_table.setItem(row, 5, QTableWidgetItem("Never"))
            
            # Status (with color)
            status = device.get("status", "unknown")
            status_item = QTableWidgetItem(status.upper())
            if status == "online":
                status_item.setForeground(QColor("#4CAF50"))  # Green
                status_item.setFont(QFont(APP_FONT, 10, QFont.Bold))
            else:
                status_item.setForeground(QColor("#F44336"))  # Red
                status_item.setFont(QFont(APP_FONT, 10, QFont.Bold))
            self.ui.device_table.setItem(row, 6, status_item)
            
            # Actions (placeholder)
            actions_item = QTableWidgetItem("View")
            actions_item.setTextAlignment(Qt.AlignCenter)
            self.ui.device_table.setItem(row, 7, actions_item)
    
    def _update_stats(self, counts):
        """Update statistics cards"""
        total = counts.get("total", 0)
        online = counts.get("online", 0)
        offline = counts.get("offline", 0)
        
        # Find and update value labels in cards
        total_card = self.ui.total_devices_card
        online_card = self.ui.online_devices_card
        offline_card = self.ui.offline_devices_card
        
        total_label = total_card.findChild(QLabel, "total_devices_value")
        online_label = online_card.findChild(QLabel, "online_value")
        offline_label = offline_card.findChild(QLabel, "offline_value")
        
        if total_label:
            total_label.setText(str(total))
        if online_label:
            online_label.setText(str(online))
        if offline_label:
            offline_label.setText(str(offline))
    
    def _format_time_ago(self, dt):
        """Format datetime as humanized 'time ago' string"""
        if not dt:
            return "Unknown"
        
        now = datetime.now(dt.tzinfo)
        diff = now - dt
        
        # Just now (< 10 seconds)
        if diff < timedelta(seconds=10):
            return "Just now"
        
        # Seconds ago (< 1 minute)
        if diff < timedelta(minutes=1):
            return f"{int(diff.total_seconds())} seconds ago"
        
        # Minutes ago (< 1 hour)
        if diff < timedelta(hours=1):
            return f"{int(diff.total_seconds() // 60)} minutes ago"
        
        # Hours ago (< 1 day)
        if diff < timedelta(days=1):
            return f"{int(diff.total_seconds() // 3600)} hours ago"
        
        # More than 1 day - show formatted date/time
        return dt.strftime("%Y-%m-%d %H:%M")

