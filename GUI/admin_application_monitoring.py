import os
import asyncio
from datetime import datetime
import pytz
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QTableWidget, QAbstractItemView, QHeaderView, QComboBox,
    QLineEdit, QPushButton, QDialog, QFormLayout, QDialogButtonBox,
    QTableWidgetItem, QMessageBox, QTableView, QStyle,
)
from PyQt5.QtCore import Qt, QTimer, QSize
from PyQt5.QtGui import QFont, QPalette, QColor, QIcon
from backend.models import ApplicationMonitoringTableModel
from backend.api_client.backend_app_monitoring import BackendAppMonitoring
from backend.enums import AppCategory, BlurringStatus

# ==============================================================
# Exclusion Dialog (for excluded apps)
# ==============================================================
class ExclusionListDialog(QDialog):
    def __init__(self, excluded_applications, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Manage Excluded Applications")
        self.setMinimumSize(550, 300)
        self.layout = QVBoxLayout(self)
        self.current_excluded_list = excluded_applications[:]

        # --- Table ---
        self.exclusion_table = QTableWidget()
        self.exclusion_table.setColumnCount(2)
        self.exclusion_table.setHorizontalHeaderLabels(["Application Name", "File Path"])
        self.exclusion_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.exclusion_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.exclusion_table.setSelectionMode(QAbstractItemView.SingleSelection)

        header = self.exclusion_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setStretchLastSection(False)
        # Ensure proper sizing for the name column
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.layout.addWidget(self.exclusion_table)

        # --- Input + Add Button ---
        input_layout = QHBoxLayout()
        self.new_app_input = QLineEdit()
        self.new_app_input.setPlaceholderText("Enter Full Application Path (e.g., C:\\Windows\\System32\\app.exe)")
        self.add_app_btn = QPushButton("Exclude App")
        self.add_app_btn.setStyleSheet("background-color: #f0ad4e; color: white;")
        # Live-derived filename from the input path
        self.derived_name_label = QLabel("Filename: -")
        input_layout.addWidget(self.new_app_input)
        input_layout.addWidget(self.derived_name_label)
        input_layout.addWidget(self.add_app_btn)
        self.layout.addLayout(input_layout)

        # --- Remove + Close ---
        self.remove_btn = QPushButton("Remove Selected from Exclusion")
        self.remove_btn.setStyleSheet("background-color: #d9534f; color: white;")
        self.layout.addWidget(self.remove_btn)
        self.button_box = QDialogButtonBox(QDialogButtonBox.Close)
        self.layout.addWidget(self.button_box)

        # --- Connections ---
        self.add_app_btn.clicked.connect(self._add_exclusion)
        self.remove_btn.clicked.connect(self._remove_exclusion)
        self.button_box.rejected.connect(self.reject)
        self.button_box.clicked.connect(
            lambda button: self.accept()
            if button == self.button_box.button(QDialogButtonBox.Close)
            else None
        )

        # Update derived filename label as admin types a path
        self.new_app_input.textChanged.connect(self._update_derived_name)

        self._populate_table()

    def _populate_table(self):
        """Fills the QTableWidget with the current list of excluded applications."""
        self.exclusion_table.setRowCount(len(self.current_excluded_list))
        for row, app_data in enumerate(self.current_excluded_list):
            name_item = QTableWidgetItem(app_data.get("name", os.path.basename(app_data.get("path", "Error"))))
            path_item = QTableWidgetItem(app_data.get("path", "Path Not Found"))
            name_item.setTextAlignment(Qt.AlignVCenter)
            path_item.setTextAlignment(Qt.AlignVCenter)
            self.exclusion_table.setItem(row, 0, name_item)
            self.exclusion_table.setItem(row, 1, path_item)

    def _add_exclusion(self):
        """Handles locally adding (UI-only) — replaced dynamically in logic."""
        QMessageBox.warning(self, "Disabled", "Backend-managed only. Please use connected API logic.")

    def _remove_exclusion(self):
        """Handles locally removing (UI-only) — replaced dynamically in logic."""
        QMessageBox.warning(self, "Disabled", "Backend-managed only. Please use connected API logic.")

    def get_excluded_list(self):
        """Returns the modified exclusion list upon dialog close."""
        return self.current_excluded_list

    def _update_derived_name(self, text: str):
        base = os.path.basename(text.strip()) if text else ""
        self.derived_name_label.setText(f"Filename: {base or '-'}")


# ==============================================================
# Main Page Wrapper
# ==============================================================
class ApplicationMonitoringPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.ui = Ui_ApplicationMonitoring()
        self.ui.setupUi(self)
        self.logic = ApplicationMonitoringLogic(self.ui, self)


# ==============================================================
# UI Blueprint
# ==============================================================
class Ui_ApplicationMonitoring(object):
    def setupUi(self, page_widget):
        self.root_content = QWidget(page_widget)
        self.main_layout = QVBoxLayout(self.root_content)
        self.main_layout.setContentsMargins(30, 15, 30, 15)
        self.main_layout.setSpacing(8)

        # Header
        header_layout = QHBoxLayout()
        self.title_label = QLabel("Application Monitoring")
        self.title_label.setFont(QFont("MS Shell Dlg 2", 28, QFont.Bold))
        self.title_label.setStyleSheet("color: #1a1a1a; margin-bottom: 4px;")

        self.last_updated_label = QLabel("Last updated: N/A")
        self.last_updated_label.setFont(QFont("MS Shell Dlg 2", 11))
        self.last_updated_label.setStyleSheet("color: #666; padding: 4px 8px; border-radius: 4px;")
        header_layout.addWidget(self.title_label)
        header_layout.addWidget(self.last_updated_label, alignment=Qt.AlignRight)
        self.main_layout.addLayout(header_layout)

        # Filters + Buttons
        filter_layout = QHBoxLayout()
        filter_label = QLabel("Filter:")
        filter_label.setFont(QFont("MS Shell Dlg 2", 12))

        self.filter_combo = QComboBox()
        self.filter_combo.setFont(QFont("MS Shell Dlg 2", 12))
        self.filter_combo.addItems([
            "All Categories", "-- Filter by Category --",
            "Communication", "Productivity", "Browser", "Development", "Social Media",
            "-- Filter by Status --",
            "Screen Blurring (Enabled)", "Screen Blurring (Disabled)",
            "-- Sort Data --",
            "Last Updated (Latest)", "Last Updated (Oldest)"
        ])
        self.filter_combo.setItemData(1, 0, Qt.UserRole - 1)
        self.filter_combo.setItemData(7, 0, Qt.UserRole - 1)
        self.filter_combo.setItemData(10, 0, Qt.UserRole - 1)
        self.filter_combo.setCurrentIndex(0)

        self.search_bar = QLineEdit()
        self.search_bar.setPlaceholderText("Search application...")
        self.search_bar.setFixedWidth(300)
        self.search_bar.setFont(QFont("MS Shell Dlg 2", 12))
        self.search_bar.setStyleSheet("padding: 6px;")

        self.add_button = QPushButton("➕ Add Application")
        self.add_button.setFont(QFont("MS Shell Dlg 2", 12))
        self.add_button.setStyleSheet("padding: 6px 20px; background-color: #8BC34A;")

        self.exclude_button = QPushButton("🚫 Manage Excluded Applications")
        self.exclude_button.setFont(QFont("MS Shell Dlg 2", 12))
        self.exclude_button.setStyleSheet("padding: 6px 20px; background-color: #f0f0f0; color: #333;")

        filter_layout.addWidget(filter_label)
        filter_layout.addWidget(self.filter_combo)
        filter_layout.addWidget(self.search_bar)
        filter_layout.addWidget(self.add_button)
        filter_layout.addWidget(self.exclude_button)
        filter_layout.addStretch()
        self.main_layout.addLayout(filter_layout)

        # Table
        self.table_view = QTableView()
        self.table_view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table_view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_view.setSelectionMode(QAbstractItemView.SingleSelection)
        self.main_layout.addWidget(self.table_view, 1)
        self.main_layout.addStretch()
        page_widget.setLayout(self.main_layout)


class ApplicationMonitoringLogic:
    def __init__(self, ui_class, page_widget: QWidget):
        self.ui = ui_class
        self.page_widget = page_widget
        self.full_data = []
        self.excluded_cache = []
        self.model = ApplicationMonitoringTableModel(self.full_data)
        self.ui.table_view.setModel(self.model)
        self._adjust_table_columns()

        # Bind UI signals
        self.ui.add_button.clicked.connect(self._open_add_application_dialog)
        self.ui.exclude_button.clicked.connect(self._open_exclusion_dialog)
        # Use backend-powered filtering (async) on search/filter changes
        self.ui.search_bar.textChanged.connect(lambda *_: asyncio.create_task(self._apply_filters_async()))
        self.ui.filter_combo.currentIndexChanged.connect(lambda *_: asyncio.create_task(self._apply_filters_async()))

        # Initial async load
        QTimer.singleShot(0, lambda: asyncio.create_task(self._initial_load_async()))

    def _open_add_application_dialog(self, *_):
        asyncio.create_task(self._show_add_application_dialog())

    def _open_exclusion_dialog(self, *_):
        asyncio.create_task(self._show_exclusion_dialog())


    # ───────────────────────────────
    # Normalization helper
    # ───────────────────────────────
    def normalize_app_row(self, api_row: dict) -> dict:
        # Format last_updated to Malaysia timezone (UTC+8) with minutes precision
        last_updated_str = str(api_row.get("last_updated") or "")
        if last_updated_str:
            try:
                # Parse the datetime string
                dt_obj = datetime.fromisoformat(last_updated_str.replace('Z', '+00:00'))
                # Convert to Malaysia timezone
                malaysia_tz = pytz.timezone('Asia/Kuala_Lumpur')
                dt_malaysia = dt_obj.astimezone(malaysia_tz)
                # Format to minutes precision
                last_updated_str = dt_malaysia.strftime('%Y-%m-%d %H:%M')
            except Exception as e:
                print(f"[DEBUG] Failed to parse last_updated: {e}")
                last_updated_str = str(api_row.get("last_updated") or "")
        
        return {
            "hash_id": api_row.get("hash_id"),
            "name": api_row.get("asset_name", "N/A"),
            "category": api_row.get("category", "").capitalize() or "Unknown",
            "path": api_row.get("file_path", ""),
            "blurring": "Enabled" if api_row.get("blur_enabled", "").upper() == "ENABLED" else "Disabled",
            "last_updated": last_updated_str,
        }

    # ───────────────────────────────
    # Load data (async)
    # ───────────────────────────────
    async def _initial_load_async(self):
        try:
            api_rows = await BackendAppMonitoring.fetch_apps()
            print(f"[DEBUG] Fetched {len(api_rows)} applications from API")
            if api_rows:
                print(f"[DEBUG] First app sample: {api_rows[0]}")
            self.full_data = [self.normalize_app_row(r) for r in api_rows]
            print(f"[DEBUG] Normalized to {len(self.full_data)} items")
            self.model.set_data(self.full_data)
            self._populate_widgets()
            self._apply_filters()  # Apply filters after loading
            self._update_last_modified_label(now=True)
        except Exception as e:
            print(f"[DEBUG] Error loading applications: {e}")
            QMessageBox.critical(self.page_widget, "API Error", f"Failed to load applications:\n{e}")

    # ───────────────────────────────
    # Table formatting
    # ───────────────────────────────
    def _adjust_table_columns(self):
        header = self.ui.table_view.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        # Determine columns by header positions
        BLURRING_COL = 4  # "Screen Blurring"
        ACTIONS_COL = self.model.columnCount() - 1  # "Actions"
        header.setSectionResizeMode(BLURRING_COL, QHeaderView.Fixed)
        self.ui.table_view.setColumnWidth(BLURRING_COL, 120)
        header.setSectionResizeMode(ACTIONS_COL, QHeaderView.Fixed)
        self.ui.table_view.setColumnWidth(ACTIONS_COL, 170)

    # ───────────────────────────────
    # Populate row action buttons
    # ───────────────────────────────
    def _populate_widgets(self):
        """Embed edit/remove buttons and color rows by blurring status."""
        # Embed action widgets into the last column
        ACTIONS_COL = self.model.columnCount() - 1
        BLURRING_COL = 4
        for row in range(self.model.rowCount()):
            app = self.model.get_application_at_row(row)
            if not app:
                continue

            # --- Color the row based on blurring status ---
            # (Removed coloring to revert UI changes)

            # --- Embed action buttons ---
            action_widget = QWidget()
            layout = QHBoxLayout(action_widget)
            layout.setContentsMargins(5, 0, 5, 0)
            layout.setSpacing(4)

            edit_btn = QPushButton("Edit")
            rm_btn = QPushButton()
            rm_btn.setToolTip("Remove")
            rm_btn.setIcon(self._get_delete_icon())
            rm_btn.setIconSize(QSize(16, 16))
            rm_btn.setFixedSize(28, 24)
            rm_btn.setStyleSheet(
                "QPushButton { border: none; }\n"
                "QPushButton:hover { background-color: #ffecec; }"
            )

            layout.addWidget(edit_btn)
            layout.addWidget(rm_btn)

            idx = self.model.index(row, ACTIONS_COL)
            self.ui.table_view.setIndexWidget(idx, action_widget)

            app_hash = app.get("hash_id")
            edit_btn.clicked.connect(lambda _, h=app_hash: asyncio.create_task(self._edit_application_async(h)))
            rm_btn.clicked.connect(lambda _, h=app_hash: asyncio.create_task(self._remove_application_async(h)))

    # ───────────────────────────────
    # Filtering + search
    # ───────────────────────────────
    async def _apply_filters_async(self):
        """Apply filters by querying backend, then sort if needed."""
        text = self.ui.search_bar.text().strip()  # Case-insensitive search
        opt = self.ui.filter_combo.currentText()

        # Map filters to backend params (using enum values from AppCategory)
        # AppCategory enum values: browser, productivity, communication, development, social_media
        category_map = {
            "Communication": "communication",
            "Productivity": "productivity",
            "Browser": "browser",
            "Development": "development",
            "Social Media": "social_media",
        }
        category = category_map.get(opt) if opt in category_map else None
        blur_enabled = None
        sort_latest = False
        sort_oldest = False

        # BlurringStatus enum values: ENABLED, DISABLED
        if opt == "Screen Blurring (Enabled)":
            blur_enabled = "ENABLED"
        elif opt == "Screen Blurring (Disabled)":
            blur_enabled = "DISABLED"
        elif opt == "Last Updated (Latest)":
            sort_latest = True
        elif opt == "Last Updated (Oldest)":
            sort_oldest = True

        try:
            api_rows = await BackendAppMonitoring.fetch_apps(category=category, blur_enabled=blur_enabled, search=text or None)
            normalized = [self.normalize_app_row(r) for r in (api_rows or [])]
            if sort_latest:
                normalized.sort(key=lambda x: str(x.get("last_updated", "")), reverse=True)
            elif sort_oldest:
                normalized.sort(key=lambda x: str(x.get("last_updated", ""))) 
            self.full_data = normalized
            self.model.set_data(normalized)
            self._populate_widgets()
            self._update_last_modified_label(now=True)
        except Exception as e:
            # Fall back to client-side filtering if backend call fails
            filtered = [a for a in self.full_data]
            t = text.lower()  # Case-insensitive
            if t:
                filtered = [a for a in filtered if t in str(a.get("name", "")).lower() or t in str(a.get("path", "")).lower()]
            if category:
                # Display uses capitalized category, compare case-insensitively
                filtered = [a for a in filtered if str(a.get("category", "")).lower() == category.lower()]
            if blur_enabled:
                desired = "Enabled" if blur_enabled == "ENABLED" else "Disabled"
                filtered = [a for a in filtered if a.get("blurring") == desired]
            if sort_latest:
                filtered.sort(key=lambda x: str(x.get("last_updated", "")), reverse=True)
            elif sort_oldest:
                filtered.sort(key=lambda x: str(x.get("last_updated", ""))) 
            self.model.set_data(filtered)
            self._populate_widgets()

    def _apply_filters(self):
        """Wrapper to trigger async filtering from sync contexts."""
        asyncio.create_task(self._apply_filters_async())

    def _get_delete_icon(self) -> QIcon:
        """Return the delete icon from assets, with a Qt fallback."""
        try:
            # c:\FYP\assets\delete.png
            root = os.path.dirname(os.path.dirname(__file__))
            icon_path = os.path.join(root, 'assets', 'delete.png')
            if os.path.exists(icon_path):
                return QIcon(icon_path)
        except Exception:
            pass
        # Fallback to a standard trash icon
        return self.page_widget.style().standardIcon(QStyle.SP_TrashIcon)

    # ───────────────────────────────
    # CRUD ops (async)
    # ───────────────────────────────
    async def _remove_application_async(self, hash_id: str):
        reply = QMessageBox.question(
            self.page_widget, "Confirm Deletion",
            "Remove this application from monitoring?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply == QMessageBox.No:
            return
        try:
            await BackendAppMonitoring.delete_app(hash_id)
            self.full_data = [a for a in self.full_data if a.get("hash_id") != hash_id]
            self.model.set_data(self.full_data)
            self._populate_widgets()  # Re-populate action buttons after deletion
            self._update_last_modified_label(now=True)
            QMessageBox.information(self.page_widget, "Removed", "Application removed successfully.")
        except Exception as e:
            QMessageBox.critical(self.page_widget, "API Error", f"Failed to delete:\n{e}")

    async def _edit_application_async(self, hash_id: str):
        app = next((a for a in self.full_data if a["hash_id"] == hash_id), None)
        if not app:
            QMessageBox.warning(self.page_widget, "Error", "Record not found.")
            return

        dlg = self._build_edit_dialog(app)
        if dlg.exec_() != dlg.Accepted:
            return
        new_data = dlg.get_data()
        # Map display categories to enum keys
        category_mapping = {
            "Communication": "communication",
            "Productivity": "productivity",
            "Browser": "browser",
            "Development": "development",
            "Social Media": "social_media"
        }
        category_key = category_mapping.get(new_data["category"], new_data["category"].lower())
        payload = {
            "hash_id": hash_id,
            "asset_name": new_data["name"],
            "file_path": new_data["path"],
            "is_application": True,
            "category": AppCategory[category_key].value,
            "blur_enabled": BlurringStatus[new_data["blurring"].lower()].value,
        }
        await BackendAppMonitoring.update_app(payload)
        await self._refresh_from_backend_async()
        QMessageBox.information(self.page_widget, "Success", "Application updated successfully.")

    async def _show_add_application_dialog(self):
        dlg = self._build_edit_dialog(None)
        dlg.setWindowTitle("Add New Application")
        if dlg.exec_() != dlg.Accepted:
            return
        new_data = dlg.get_data()
        # Map display categories to enum keys
        category_mapping = {
            "Communication": "communication",
            "Productivity": "productivity",
            "Browser": "browser",
            "Development": "development",
            "Social Media": "social_media"
        }
        category_key = category_mapping.get(new_data["category"], new_data["category"].lower())
        payload = {
            "asset_name": new_data["name"],
            "file_path": new_data["path"],
            "is_application": True,
            "category": AppCategory[category_key].value,
            "blur_enabled": BlurringStatus[new_data["blurring"].lower()].value,
        }
        await BackendAppMonitoring.create_app(payload)
        await self._refresh_from_backend_async()
        QMessageBox.information(self.page_widget, "Success", "Application added successfully.")
        await self._apply_filters_async()  # Ensure the filters are applied to show the new app

    # ───────────────────────────────
    # Exclusions (async)
    # ───────────────────────────────
    async def _show_exclusion_dialog(self):
        try:
            api_rows = await BackendAppMonitoring.fetch_excluded()
            self.excluded_cache = [
                {"hash_id": r.get("hash_id"), "name": r.get("asset_name"), "path": r.get("file_path")}
                for r in api_rows
            ]
        except Exception as e:
            QMessageBox.critical(self.page_widget, "API Error", f"Failed to load exclusions:\n{e}")
            return

        dlg = ExclusionListDialog(self.excluded_cache, self.page_widget)
        dlg._add_exclusion = lambda: asyncio.create_task(self._exclusion_add_from_dialog(dlg))
        dlg._remove_exclusion = lambda: asyncio.create_task(self._exclusion_remove_from_dialog(dlg))
        dlg.exec_()

    async def _exclusion_add_from_dialog(self, dlg):
        path = dlg.new_app_input.text().strip()
        if not path:
            QMessageBox.warning(dlg, "Input Error", "Application path cannot be empty.")
            return
        payload = {"asset_name": os.path.basename(path), "file_path": path}
        await BackendAppMonitoring.create_excluded(payload)
        QMessageBox.information(dlg, "Success", "Application excluded successfully.")
        await self._refresh_exclusion_list_async(dlg)

    async def _exclusion_remove_from_dialog(self, dlg):
        sel = dlg.exclusion_table.selectionModel().selectedRows()
        if not sel:
            QMessageBox.warning(dlg, "Selection Error", "Select an application to remove.")
            return
        row = sel[0].row()
        path = dlg.exclusion_table.item(row, 1).text()
        rec = next((r for r in dlg.current_excluded_list if r["path"] == path), None)
        if not rec:
            QMessageBox.warning(dlg, "Error", "Could not locate record.")
            return
        await BackendAppMonitoring.delete_excluded(rec["hash_id"])
        QMessageBox.information(dlg, "Removed", "Application removed from exclusion.")
        await self._refresh_exclusion_list_async(dlg)

    async def _refresh_exclusion_list_async(self, dlg):
        api_rows = await BackendAppMonitoring.fetch_excluded()
        dlg.current_excluded_list = [
            {"hash_id": r.get("hash_id"), "name": r.get("asset_name"), "path": r.get("file_path")}
            for r in api_rows
        ]
        dlg._populate_table()

    async def _refresh_from_backend_async(self):
        api_rows = await BackendAppMonitoring.fetch_apps()
        self.full_data = [self.normalize_app_row(r) for r in api_rows]
        self.model.set_data(self.full_data)
        self._populate_widgets()
        self._apply_filters()  # Reapply current filters
        self._update_last_modified_label(now=True)

    def _update_last_modified_label(self, now=False):
        if now:
            malaysia_tz = pytz.timezone('Asia/Kuala_Lumpur')
            ts = datetime.now(malaysia_tz).strftime("%Y-%m-%d %H:%M")
        else:
            ts = "N/A"
        self.ui.last_updated_label.setText(f"Last updated: {ts}")

    # ───────────────────────────────
    # Dialog builder (unchanged)
    # ───────────────────────────────
    def _build_edit_dialog(self, app):
        from PyQt5.QtWidgets import QDialog, QFormLayout, QLineEdit, QComboBox, QDialogButtonBox

        class _Dlg(QDialog):
            def __init__(self, parent=None):
                super().__init__(parent)
                self.setFixedSize(400, 260)
                form = QFormLayout(self)
                self.n, self.p, self.c, self.b = QLineEdit(), QLineEdit(), QComboBox(), QComboBox()
                self.c.addItems(["Communication", "Productivity", "Browser", "Development", "Social Media"])
                self.b.addItems(["Enabled", "Disabled"])
                form.addRow("Name:", self.n)
                form.addRow("Path:", self.p)
                form.addRow("Category:", self.c)
                form.addRow("Screen Blurring:", self.b)
                btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
                form.addRow(btns)
                btns.accepted.connect(self.accept)
                btns.rejected.connect(self.reject)

                # Live autofill the Name from the Path input
                self._auto_named = False
                self.p.textChanged.connect(self._on_path_changed)

            def _on_path_changed(self, text: str):
                base = os.path.basename(text.strip()) if text else ""
                # Prefer filename stem if it looks like a file
                stem = base.rsplit('.', 1)[0] if '.' in base else base
                if not self.n.text() or self._auto_named:
                    self._auto_named = True
                    self.n.setText(stem)

            def load(self, d):
                self.n.setText(d["name"])
                self.p.setText(d["path"])
                self.c.setCurrentText(d["category"])
                self.b.setCurrentText(d["blurring"])

            def get_data(self):
                return {
                    "name": self.n.text(),
                    "path": self.p.text(),
                    "category": self.c.currentText(),
                    "blurring": self.b.currentText()
                }

        dlg = _Dlg(self.page_widget)
        if app:
            dlg.load(app)
        return dlg
