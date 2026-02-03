# ================================================================
# backend/models/table_models.py
# Unified, cleaned PyQt5 table models for all admin pages
# ================================================================

import csv
from datetime import datetime, timezone
from typing import List, Dict, Optional

from PyQt5.QtCore import (
    QAbstractTableModel, Qt, QVariant, QModelIndex
)
from PyQt5 import QtGui

from backend.schema import TicketType, TicketStatus


# ================================================================
# 1️⃣ USER MANAGEMENT TABLE MODEL
# ================================================================
class EmployeeTableModel(QAbstractTableModel):
    """Model for displaying real-time user data in the Users Page table."""

    HEADERS = [
        "UID", "Name", "Department", "Role", "Device",
        "Email", "Phone", "Account Status", "Monitoring Status", "Delete"
    ]
    FIELD_KEYS = [
        "user_id", "full_name", "department", "job_position", "device_name",
        "email", "phone_number", "account_status", "monitoring_status", ""  # Empty for delete column
    ]

    def __init__(self, data=None):
        super().__init__()
        self._data = data or []

    def rowCount(self, parent=None):
        return len(self._data)

    def columnCount(self, parent=None):
        return len(self.HEADERS)

    def data(self, index, role):
        if not index.isValid():
            return QVariant()

        row = self._data[index.row()]
        col = index.column()

        # Delete column - don't display text, button will be rendered by delegate
        if col == 9:  # Delete column
            return QVariant()

        if role == Qt.DisplayRole:
            key = self.FIELD_KEYS[col]
            value = row.get(key, "")
            return str(value) if value is not None else ""

        if role == Qt.ForegroundRole and self.HEADERS[col] == "Monitoring Status":
            status = row.get("monitoring_status", "").upper()
            color_map = {
                "ACTIVE": QtGui.QColor("green"),
                "IDLE": QtGui.QColor("orange"),
                "OFFLINE": QtGui.QColor("red")
            }
            return color_map.get(status, QtGui.QColor("black"))

        return QVariant()

    def headerData(self, section, orientation, role):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.HEADERS[section]
        return QVariant()

    def set_data(self, data):
        self.beginResetModel()
        self._data = data or []
        self.endResetModel()


# ================================================================
# 2️⃣ DETECTION LOGS TABLE MODEL
# ================================================================
class DetectionLogsTableModel(QAbstractTableModel):
    """Table model for Detection Logs page (YOLO + OCR combined)."""

    HEADERS = [
        "User ID", "User Name", "Department", "Timestamp",
        "Device Name", "Asset Name", "Trigger Type",
        "Confidence", "Review Status", "Notes",
        "Origin", "Webcam Link", "Screen Link"
    ]

    def __init__(self, data=None):
        super().__init__()
        self._data = data or []

    def rowCount(self, parent=None):
        return len(self._data)

    def columnCount(self, parent=None):
        return len(self.HEADERS)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return QVariant()

        row = self._data[index.row()]
        col = index.column()

        # Hyperlink visual cues for webcam/screen link
        if role == Qt.TextColorRole and col in (11, 12):
            return QtGui.QColor("blue")

        if role == Qt.FontRole and col in (11, 12):
            font = QtGui.QFont()
            font.setUnderline(True)
            return font

        if role == Qt.UserRole and col in (11, 12):
            key = "webcam_url" if col == 11 else "screen_url"
            return row.get(key)

        if role == Qt.DisplayRole:
            try:
                key_map = [
                    "user_id", "user_name", "department", "timestamp",
                    "device_name", "asset_name", "trigger_type",
                    "confidence_score", "review_status", "review_notes",
                    "detection_source", "webcam_url", "screen_url"
                ]
                key = key_map[col]
                val = row.get(key, "")

                # Format datetime
                if key == "timestamp" and isinstance(val, datetime):
                    return val.strftime("%Y-%m-%d %H:%M:%S")
                # Format confidence
                if key == "confidence_score" and isinstance(val, (float, int)):
                    return f"{val * 100:.1f}%"
                return val
            except Exception as e:
                print(f"[Error] DetectionLogsTableModel row {index.row()}: {e}")
                return QVariant()

        return QVariant()

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.HEADERS[section]
        return QVariant()

    def set_data(self, data):
        self.beginResetModel()
        self._data = data or []
        self.endResetModel()

    def export_to_csv(self, filename):
        """Exports current table data to CSV."""
        if not self._data:
            print("No data to export.")
            return
        try:
            with open(filename, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=self.HEADERS)
                writer.writeheader()
                for r in self._data:
                    writer.writerow({
                        "User ID": r.get("user_id", ""),
                        "User Name": r.get("user_name", ""),
                        "Department": r.get("department", ""),
                        "Timestamp": r.get("timestamp", ""),
                        "Device Name": r.get("device_name", ""),
                        "Asset Name": r.get("asset_name", ""),
                        "Trigger Type": r.get("trigger_type", ""),
                        "Confidence": r.get("confidence_score", ""),
                        "Review Status": r.get("review_status", ""),
                        "Notes": r.get("review_notes", ""),
                        "Origin": r.get("detection_source", ""),
                        "Webcam Link": r.get("webcam_url", ""),
                        "Screen Link": r.get("screen_url", ""),
                    })
            print(f"✅ Exported {len(self._data)} logs to {filename}")
        except Exception as e:
            print(f"❌ CSV export failed: {e}")


# ================================================================
# 3️⃣ DOCUMENT MONITORING TABLE MODEL
# ================================================================
class DocumentMonitoringTableModel(QAbstractTableModel):
    HEADERS = [
        "Document Name", "Category", "File Path",
        "Last Updated", "Screen Blurring", "Actions"
    ]

    def __init__(self, data=None):
        super().__init__()
        self._data = data or []

    def rowCount(self, parent=None):
        return len(self._data)

    def columnCount(self, parent=None):
        return len(self.HEADERS)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return QVariant()
        if role == Qt.DisplayRole:
            row = self._data[index.row()]
            col = index.column()
            keys = ["name", "category", "path", "last_updated", "blurring"]
            if col < len(keys):
                return row.get(keys[col], "")
        return QVariant()

    def headerData(self, section, orientation, role):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.HEADERS[section]
        return QVariant()

    def set_data(self, data):
        self.beginResetModel()
        self._data = data or []
        self.endResetModel()

    def get_document_at_row(self, row_index):
        if 0 <= row_index < len(self._data):
            return self._data[row_index]
        return None


# ================================================================
# 4️⃣ APPLICATION MONITORING TABLE MODEL
# ================================================================
class ApplicationMonitoringTableModel(QAbstractTableModel):
    HEADERS = [
        "Application Name", "Category", "Executable Path",
        "Last Updated", "Screen Blurring", "Actions"
    ]

    def __init__(self, data=None):
        super().__init__()
        self._data = data or []

    def rowCount(self, parent=None):
        return len(self._data)

    def columnCount(self, parent=None):
        return len(self.HEADERS)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return QVariant()
        if role == Qt.DisplayRole:
            row = self._data[index.row()]
            col = index.column()
            keys = ["name", "category", "path", "last_updated", "blurring"]
            if col < len(keys):
                return row.get(keys[col], "")
        return QVariant()

    def headerData(self, section, orientation, role):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.HEADERS[section]
        return QVariant()

    def set_data(self, data):
        self.beginResetModel()
        self._data = data or []
        self.endResetModel()

    def get_application_at_row(self, row_index):
        if 0 <= row_index < len(self._data):
            return self._data[row_index]
        return None


# ================================================================
# 5️⃣ OCR KEYWORDS TABLE MODEL
# ================================================================
class OCRKeywordsModel(QAbstractTableModel):
    """Table model for OCR Keywords in admin_ocr.py."""
    HEADERS = ["Keyword", "Category", "Delete"]  # Removed "Created By"

    def __init__(self, data=None, parent=None):
        super().__init__(parent)
        self._data = data or []

    def rowCount(self, parent=None):
        return len(self._data)

    def columnCount(self, parent=None):
        return len(self.HEADERS)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return QVariant()

        record = self._data[index.row()]
        col = index.column()

        if role == Qt.DisplayRole:
            if col == 0:
                # Try keyword_text first, then keyword_value for API compatibility
                return record.get("keyword_text", record.get("keyword_value", ""))
            elif col == 1:
                # Try keyword_type first, then category for API compatibility
                return record.get("keyword_type", record.get("category", ""))
            elif col == 2:
                return ""  # Delete column - icon will be rendered by delegate
        return QVariant()

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.HEADERS[section]
        return QVariant()

    def update_data(self, data):
        self.beginResetModel()
        self._data = data or []
        self.endResetModel()


# ================================================================
# 6️⃣ TICKETS TABLE MODEL
# ================================================================
def _parse_iso(ts: str) -> Optional[datetime]:
    try:
        try:
            return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)
        except Exception:
            return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except Exception:
        return None


def humanize_age(ts: Optional[datetime]) -> str:
    if not ts:
        return "--"
    now = datetime.now(timezone.utc)
    delta = now - ts
    s = int(delta.total_seconds())
    if s < 60:
        return f"{s}s"
    m = s // 60
    if m < 60:
        return f"{m}m"
    h = m // 60
    if h < 24:
        return f"{h}h"
    d = h // 24
    return f"{d}d"


class TicketTableModel(QAbstractTableModel):
    """Table model for DLP Tickets (Admin Review Panel)."""
    HEADERS = ["Ticket ID", "Ticket Type", "User Name", "Status", "Ticket Age"]

    def __init__(self, data=None, parent=None):
        super().__init__(parent)
        self._rows = data or []

    def rowCount(self, parent=None):
        return len(self._rows)

    def columnCount(self, parent=None):
        return len(self.HEADERS)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return QVariant()
        row = self._rows[index.row()]
        col = index.column()

        if role == Qt.DisplayRole:
            if col == 0:
                return str(row.get("id", ""))
            elif col == 1:
                t = row.get("type", "")
                # Use user-friendly labels for ticket type
                raw = t.name if isinstance(t, TicketType) else str(t)
                friendly = str(raw).replace("-", " ").replace("_", " ").lower().title()
                return friendly
            elif col == 2:
                return row.get("user_name", "")
            elif col == 3:
                s = row.get("status", "")
                return s.name if isinstance(s, TicketStatus) else str(s)
            elif col == 4:
                ts = _parse_iso(row.get("created_at", ""))
                return humanize_age(ts)

        elif role == Qt.TextAlignmentRole:
            return Qt.AlignCenter

        return QVariant()

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.HEADERS[section]
        return QVariant()

    def update_data(self, new_rows: List[Dict]):
        self.beginResetModel()
        self._rows = new_rows or []
        self.endResetModel()

    def row_payload(self, row: int) -> Optional[Dict]:
        if 0 <= row < len(self._rows):
            return self._rows[row]
        return None

    def update_row_status_by_id(self, ticket_id, new_status: TicketStatus | str):
        """Update a ticket’s status cell in-place."""
        for i, r in enumerate(self._rows):
            if str(r.get("id")) == str(ticket_id):
                self._rows[i]["status"] = new_status
                top_left = self.index(i, 3)
                bottom_right = self.index(i, 3)
                self.dataChanged.emit(top_left, bottom_right, [Qt.DisplayRole])
                break
