import os
import random
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QLineEdit, QPushButton,
    QTableView, QAbstractItemView, QMessageBox, QFileDialog, QMenu, QDialog, QHeaderView,
    QFormLayout, QDialogButtonBox, QStyledItemDelegate, QApplication, QStyle, QStyleOptionButton
)
from PyQt5.QtGui import QFont, QIcon, QPixmap
from PyQt5.QtCore import Qt, QTimer, QDateTime, QRect, QEvent, pyqtSignal

from backend.api_client.backend_users import BackendUserMonitoring
import asyncio
from backend.models import EmployeeTableModel

APP_FONT = "MS Shell Dlg 2"
DEPARTMENTS = ["All", "Engineering", "Finance", "HR", "Sales", "IT", "Marketing"]
STATUS = ["All", "Active", "Inactive"]


# ==============================================================
# 🔹 Delete Icon Delegate
# ==============================================================
class DeleteButtonDelegate(QStyledItemDelegate):
    deleteClicked = pyqtSignal(int)

    def __init__(self, parent=None, delete_col=9):  # Changed to column 9 (last column)
        super().__init__(parent)
        self.delete_col = delete_col
        icon = QIcon("assets/delete.png")
        if icon.isNull():
            pm = QPixmap(16, 16)
            pm.fill(Qt.red)
            icon = QIcon(pm)
        self.icon = icon

    def paint(self, painter, option, index):
        if index.column() == self.delete_col:
            rect = option.rect
            size = 16
            x = rect.center().x() - size // 2
            y = rect.center().y() - size // 2
            painter.setOpacity(0.35)
            self.icon.paint(painter, x, y, size, size)
        else:
            super().paint(painter, option, index)

    def editorEvent(self, event, model, option, index):
        if index.column() == self.delete_col and event.type() == QEvent.MouseButtonRelease:
            self.deleteClicked.emit(index.row())
            return True
        return super().editorEvent(event, model, option, index)


# ==============================================================
# 🔹 Add User Dialog (Manual Add)
# ==============================================================
class AddUserDialog(QDialog):
    """Dialog for adding a single user manually."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add User Manually")
        self.setFixedSize(400, 400)
        self.setFont(QFont(APP_FONT, 10))

        layout = QFormLayout(self)

        # Removed user_id field since it's auto-generated
        self.full_name = QLineEdit()
        self.email = QLineEdit()
        self.phone = QLineEdit()
        self.department = QComboBox()
        self.department.addItems(DEPARTMENTS[1:])
        self.job_position = QLineEdit()
        self.device_name = QLineEdit()
        self.account_status = QComboBox()
        self.account_status.addItems(["Active", "Disabled"])

        layout.addRow("Full Name:", self.full_name)
        layout.addRow("Email:", self.email)
        layout.addRow("Phone:", self.phone)
        layout.addRow("Department:", self.department)
        layout.addRow("Job Position:", self.job_position)
        layout.addRow("Device Name:", self.device_name)
        layout.addRow("Account Status:", self.account_status)

        self.button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        layout.addWidget(self.button_box)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)

    def get_data(self):
        return {
            # Removed user_id since it's auto-generated
            "full_name": self.full_name.text().strip(),
            "email": self.email.text().strip(),
            "phone_number": self.phone.text().strip(),
            "department": self.department.currentText(),
            "job_position": self.job_position.text().strip(),
            "device_name": self.device_name.text().strip(),
            "account_status": self.account_status.currentText()
        }


# ==============================================================
# 🔹 UI Class
# ==============================================================
class Ui_UsersPage(object):
    def setupUi(self, page_widget):
        # Root Layout
        self.main_layout = QVBoxLayout(page_widget)
        self.main_layout.setContentsMargins(30, 15, 30, 15)
        self.main_layout.setSpacing(18)

        # --- Header ---
        header_layout = QHBoxLayout()
        self.title_label = QLabel("Users Management")
        self.title_label.setFont(QFont(APP_FONT, 24, QFont.Bold))
        self.title_label.setStyleSheet("color: #1a1a1a;")
        self.last_updated_label = QLabel("Last Updated: Never")
        self.last_updated_label.setFont(QFont(APP_FONT, 10))
        self.last_updated_label.setStyleSheet("color: #6c757d;")
        header_layout.addWidget(self.title_label)
        header_layout.addStretch()
        header_layout.addWidget(self.last_updated_label)
        self.main_layout.addLayout(header_layout)

        # --- Filter / Controls ---
        filter_row = QHBoxLayout()
        dept_label = QLabel("Department:")
        dept_label.setFont(QFont(APP_FONT, 11))
        self.dept_filter = QComboBox()
        self.dept_filter.setFont(QFont(APP_FONT, 11))

        status_label = QLabel("Status:")
        status_label.setFont(QFont(APP_FONT, 11))
        self.status_filter = QComboBox()
        self.status_filter.setFont(QFont(APP_FONT, 11))

        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Search by name or ID...")
        self.search_box.setFixedWidth(300)
        self.search_box.setFont(QFont(APP_FONT, 11))
        self.search_box.setStyleSheet("padding: 6px;")

        # Add Users button with dropdown menu
        self.add_user_btn = QPushButton("➕ Add Users")
        self.add_user_btn.setFont(QFont(APP_FONT, 11))
        self.add_user_btn.setStyleSheet(
            "padding: 6px 14px; background-color: #8BC34A; color: black; border-radius: 6px;"
        )

        filter_row.addWidget(dept_label)
        filter_row.addWidget(self.dept_filter)
        filter_row.addWidget(status_label)
        filter_row.addWidget(self.status_filter)
        filter_row.addWidget(self.search_box)
        filter_row.addWidget(self.add_user_btn)
        filter_row.addStretch()
        self.main_layout.addLayout(filter_row)

        # --- Table ---
        self.table_view = QTableView()
        self.table_view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.main_layout.addWidget(self.table_view, 1)


# ==============================================================
# 🔹 Wrapper Class
# ==============================================================
class UsersPage(QWidget):
    """Main page container."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.ui = Ui_UsersPage()
        content_widget = QWidget()
        self.ui.setupUi(content_widget)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(content_widget)
        self.logic = UserMonitoringLogic(self.ui, self, EmployeeTableModel)


# ==============================================================
# 🔹 Logic Class
# ==============================================================
from PyQt5.QtWidgets import QMessageBox, QFileDialog, QDialog
from datetime import datetime
from backend.api_client.backend_users import BackendUserMonitoring

class UserMonitoringLogic:
    def __init__(self, ui_class, page_widget, user_model_class):
        self.ui = ui_class
        self.page_widget = page_widget
        self.UserTableModel = user_model_class
        self.full_data = []

        # Init combo filters
        self.ui.dept_filter.addItems(["All", "Engineering", "Finance", "HR", "Sales", "IT", "Marketing"])
        self.ui.status_filter.addItems(["All", "Active", "Inactive"])

        # Model setup
        self.model = self.UserTableModel(self.full_data)
        self.ui.table_view.setModel(self.model)

        # Delete button delegate (now at column 9 - last column)
        self.delete_delegate = DeleteButtonDelegate(self.ui.table_view, delete_col=9)
        self.ui.table_view.setItemDelegateForColumn(9, self.delete_delegate)
        self.delete_delegate.deleteClicked.connect(self._handle_delete_user)

        # Adjust column widths - make columns stretch to fill space
        header = self.ui.table_view.horizontalHeader()
        # Use Stretch mode for most columns to fill available space
        header.setSectionResizeMode(QHeaderView.Stretch)
        
        # Set fixed width only for specific columns
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)  # UID
        header.setSectionResizeMode(8, QHeaderView.ResizeToContents)  # Monitoring Status
        header.setSectionResizeMode(9, QHeaderView.Fixed)  # Delete button
        self.ui.table_view.setColumnWidth(9, 70)  # Delete column fixed width

        # Signals
        self.ui.dept_filter.currentIndexChanged.connect(self._apply_filter)
        self.ui.status_filter.currentIndexChanged.connect(self._apply_filter)
        self.ui.search_box.textChanged.connect(self._apply_filter)

        # Dropdown menu
        self._setup_add_menu()

        # Start periodic refresh
        self.timer = QTimer(self.page_widget)
        self.timer.timeout.connect(lambda: asyncio.create_task(self._load_data_async()))
        self.timer.start(60000)

        # Initial load
        QTimer.singleShot(0, lambda: asyncio.create_task(self._load_data_async()))


    # ---------------------------
    # UI Setup Helpers
    # ---------------------------
    def _setup_add_menu(self):
        menu = QMenu()
        import_action = menu.addAction("📂 Import from Excel")
        manual_action = menu.addAction("👤 Add User Manually")
        self.ui.add_user_btn.setMenu(menu)
        import_action.triggered.connect(self._handle_bulk_import)
        manual_action.triggered.connect(self._handle_add_manual_user)

    def _update_timestamp(self):
        self.ui.last_updated_label.setText(
            f"Last Updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )

    # ---------------------------
    # Core async data ops
    # ---------------------------
    async def _load_data_async(self):
        try:
            department = self.ui.dept_filter.currentText()
            monitoring_status = self.ui.status_filter.currentText()
            search = self.ui.search_box.text().strip()

            data = await BackendUserMonitoring.fetch_all_users(
                department=department,
                monitoring_status=monitoring_status,
                search=search
            )
            self.full_data = data.get("results", data)  # fallback if plain list
            self._apply_filter()
            self._update_timestamp()
        except Exception as e:
            QMessageBox.critical(self.page_widget, "Error", f"Failed to load users:\n{e}")

    def _apply_filter(self):
        dept_sel = self.ui.dept_filter.currentText()
        status_sel = self.ui.status_filter.currentText()
        search_term = self.ui.search_box.text().lower()

        filtered = self.full_data
        if dept_sel != "All":
            filtered = [u for u in filtered if (u.get("department") or "").lower() == dept_sel.lower()]
        if status_sel != "All":
            filtered = [u for u in filtered if (u.get("account_status") or "").lower() == status_sel.lower()]
        if search_term:
            filtered = [
                u for u in filtered
                if search_term in u.get("full_name", "").lower()
                or search_term in u.get("user_id", "").lower()
            ]
        self.model.set_data(filtered)

    # ---------------------------
    # Add / Delete / Import actions
    # ---------------------------
    def _handle_add_manual_user(self):
        dialog = AddUserDialog(self.page_widget)
        if dialog.exec_() != QDialog.Accepted:
            return
        data = dialog.get_data()
        if not data["full_name"] or not data["email"]:
            QMessageBox.warning(self.page_widget, "Missing Data",
                                "Full Name and Email are required.")
            return
        asyncio.create_task(self._add_user_async(data))

    async def _add_user_async(self, data):
        try:
            result = await BackendUserMonitoring.create_user(data)
            QMessageBox.information(self.page_widget, "Success",
                                    f"User {data['full_name']} added successfully.")
            await self._load_data_async()
        except Exception as e:
            QMessageBox.critical(self.page_widget, "Error", f"Failed to add user:\n{e}")

    def _handle_delete_user(self, row):
        user = self.model._data[row]
        user_id = user.get("user_id")
        name = user.get("full_name")
        confirm = QMessageBox.question(
            self.page_widget, "Confirm Deletion",
            f"Delete user '{name}' ({user_id})?",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm == QMessageBox.Yes:
            asyncio.create_task(self._delete_user_async(user_id, name))

    async def _delete_user_async(self, user_id, name):
        try:
            await BackendUserMonitoring.delete_user(user_id)
            QMessageBox.information(self.page_widget, "Deleted",
                                    f"User '{name}' removed.")
            await self._load_data_async()
        except Exception as e:
            QMessageBox.critical(self.page_widget, "Error", f"Failed to delete user:\n{e}")

    def _handle_bulk_import(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self.page_widget, "Select Excel File", "", "Excel Files (*.xlsx *.xls)"
        )
        if file_path:
            # Additional validation to ensure it's an Excel file
            if not file_path.lower().endswith(('.xlsx', '.xls')):
                QMessageBox.warning(
                    self.page_widget, "Invalid File Type",
                    "Please select a valid Excel file (.xlsx or .xls)"
                )
                return
            asyncio.create_task(self._bulk_import_async(file_path))

    async def _bulk_import_async(self, file_path):
        try:
            result = await BackendUserMonitoring.bulk_import_users(file_path)
            
            # Build user-friendly message
            if result.get("status") == "success":
                summary = result.get("summary", {})
                added = summary.get("added", 0)
                skipped_list = summary.get("skipped", [])
                failed_count = len(skipped_list)
                
                message = f"✅ Bulk Import Complete!\n\n"
                message += f"Successfully imported: {added} user(s)\n"
                
                if failed_count > 0:
                    message += f"Failed: {failed_count} user(s)\n\n"
                    message += "Failed user emails:\n"
                    for email, error in skipped_list[:10]:  # Show max 10
                        message += f"  • {email}: {error}\n"
                    if failed_count > 10:
                        message += f"  ... and {failed_count - 10} more"
                else:
                    message += "Failed: 0"
                
                QMessageBox.information(self.page_widget, "Import Success", message)
            else:
                # Handle error status from backend
                error_msg = result.get("message", "Unknown error occurred")
                QMessageBox.critical(self.page_widget, "Import Failed", 
                                   f"Failed to import users:\n{error_msg}")
            
            await self._load_data_async()
        except Exception as e:
            QMessageBox.critical(self.page_widget, "Error", f"Failed to import:\n{e}")
