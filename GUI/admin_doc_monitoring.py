import os
from datetime import datetime
import pytz
# At the top of your main file:
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QComboBox, 
    QLineEdit, QPushButton, QTableView, QAbstractItemView, QHeaderView, 
    QMessageBox, QDialog, QFrame, QSizePolicy, QDialogButtonBox, QFormLayout,QTableWidget, QTableWidgetItem, QStyle
)
from PyQt5.QtGui import QFont, QColor, QPalette, QIcon, QPixmap
from PyQt5.QtCore import Qt, QTimer, QCoreApplication, QMetaObject, QSize
from backend.models import DocumentMonitoringTableModel
from backend.api_client.backend_doc_monitoring import BackendDocMonitoring
import asyncio
from backend.enums import DocCategory, BlurringStatus


def normalize_doc_row(row: dict) -> dict:
    """Convert API response keys into UI-friendly names."""
    # Format last_updated to Malaysia timezone (UTC+8) with minutes precision
    last_updated_str = str(row.get("last_updated") or "")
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
            last_updated_str = str(row.get("last_updated") or "")
    
    return {
        "name": row.get("asset_name", "N/A"),
        "path": row.get("file_path", "N/A"),
        "category": row.get("category", "Unknown"),
        "blurring": "Enabled" if row.get("blur_enabled", "").upper() == "ENABLED" else "Disabled",
        "hash_id": row.get("hash_id", ""),
        "last_updated": last_updated_str,
    }

# import your backend API caller
from backend.api_client.backend_doc_monitoring import BackendDocMonitoring
class DocumentMonitoringPage(QWidget): #QWidget Wrapper
    def __init__(self):
        super().__init__()
        
        # 1. Instantiate the UI Blueprint
        self.ui = Ui_DocumentMonitoring()
        
        # 2. Dedicated widget for UI elements
        content_widget = QWidget() 
        self.ui.setupUi(content_widget) # Build UI elements onto the content_widget
        
        # 3. FIX: Create the master layout for this QWidget (the page itself)
        # This layout simply holds the content_widget and nothing else.
        master_page_layout = QVBoxLayout(self) # Use QVBoxLayout since there's no sidebar to the left
        master_page_layout.setContentsMargins(0, 0, 0, 0)
        
        # 4. Add the content widget. It will automatically stretch to fill the QWidget wrapper.
        master_page_layout.addWidget(content_widget) 
        
        # 5. Instantiate Logic
        # Pass 'self' (the QWidget wrapper) as the page_widget for dialog parenting
        self.logic = DocumentMonitoringLogic(self.ui, self)
        
        self._apply_styles() 
        
        # The following methods are DELETED/REMOVED:
        # self._build_sidebar()
        # self.sidebar
        # master_page_layout.addWidget(self.sidebar)

    def _apply_styles(self):
        # Note: We keep the styles, but they will only apply to the main QWidget background, 
        # not the sidebar QListWidget (which is now gone).
        pal = self.palette()
        pal.setColor(QPalette.Window, QColor("#F7F8FA"))
        self.setPalette(pal)
       

class Ui_DocumentMonitoring(object):
    """Refined UI blueprint for the Document Monitoring page (static Screen Blurring column)."""

    def setupUi(self, page_widget):
        # Root container
        self.root_content = QWidget(page_widget)
        self.main_layout = QVBoxLayout(self.root_content)
        self.main_layout.setContentsMargins(30, 15, 30, 15)
        self.main_layout.setSpacing(8)

        # ----------------------------------------
        # 1. Header
        # ----------------------------------------
        header_layout = QHBoxLayout()
        self.title_label = QLabel("Document Monitoring")
        self.title_label.setFont(QFont("MS Shell Dlg 2", 28, QFont.Bold))
        self.title_label.setStyleSheet("color: #1a1a1a; margin-bottom: 4px;")

        self.last_updated_label = QLabel("Last updated: N/A")
        self.last_updated_label.setFont(QFont("MS Shell Dlg 2", 11))
        self.last_updated_label.setStyleSheet(
            "color: #666; padding: 4px 8px; border-radius: 4px;"
        )

        header_layout.addWidget(self.title_label, alignment=Qt.AlignLeft)
        header_layout.addWidget(self.last_updated_label, alignment=Qt.AlignRight)
        self.main_layout.addLayout(header_layout)

        # ----------------------------------------
        # 2. Filter + Search Bar
        # ----------------------------------------
        filter_layout = QHBoxLayout()

        filter_label = QLabel("Filter:")
        filter_label.setFont(QFont("MS Shell Dlg 2", 12))

        self.filter_combo = QComboBox()
        self.filter_combo.setFont(QFont("MS Shell Dlg 2", 12))
        self.filter_combo.setFixedWidth(350)
        self.filter_combo.addItems([
            "All Categories",
            "-- Filter by Category --",
            "Documentation",
            "Project",
            "Policy",
            "Legal",
            "Technical",
            "Finance",
            "-- Filter by Status --",
            "Screen Blurring (Enabled)",
            "Screen Blurring (Disabled)",
            "-- Sort Data --",
            "Last Updated (Latest)",
            "Last Updated (Oldest)",
            "Document Name (A-Z)"
        ])
        # disable separators
        self.filter_combo.setItemData(1, 0, Qt.UserRole - 1)
        self.filter_combo.setItemData(8, 0, Qt.UserRole - 1)
        self.filter_combo.setItemData(11, 0, Qt.UserRole - 1)
        self.filter_combo.setCurrentIndex(0)

        self.search_bar = QLineEdit()
        self.search_bar.setPlaceholderText("Search document...")
        self.search_bar.setFixedWidth(300)
        self.search_bar.setFont(QFont("MS Shell Dlg 2", 12))
        self.search_bar.setStyleSheet("padding: 6px;")

        self.add_button = QPushButton("➕ Add Document")
        self.add_button.setFont(QFont("MS Shell Dlg 2", 12))
        self.add_button.setStyleSheet("padding: 6px 20px; background-color: #8BC34A;")

        self.manage_exclusion_button = QPushButton("🚫 Manage Excluded Documents")
        self.manage_exclusion_button.setFont(QFont("MS Shell Dlg 2", 12))
        self.manage_exclusion_button.setStyleSheet(
            "padding: 6px 20px; background-color: #f0f0f0; color: #333;"
        )

        filter_layout.addWidget(filter_label, alignment=Qt.AlignLeft)
        filter_layout.addWidget(self.filter_combo, alignment=Qt.AlignLeft)
        filter_layout.addWidget(self.search_bar, alignment=Qt.AlignLeft)
        filter_layout.addWidget(self.add_button, alignment=Qt.AlignLeft)
        filter_layout.addWidget(self.manage_exclusion_button, alignment=Qt.AlignLeft)
        filter_layout.addStretch()
        self.main_layout.addLayout(filter_layout)

        # ----------------------------------------
        # 3. Document Table (STATIC SCREEN BLURRING COLUMN)
        # ----------------------------------------
        self.table_view = QTableView()
        self.table_view.setObjectName("tableView")
        self.table_view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table_view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table_view.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table_view.setAlternatingRowColors(True)

        header = self.table_view.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setHighlightSections(False)
        header.setMinimumSectionSize(120)

        self.main_layout.addWidget(self.table_view, 1)

        # ----------------------------------------
        # 4. UX Hint (optional)
        # ----------------------------------------
        hint_label = QLabel("ℹ️  Screen blurring status can only be changed via the Edit dialog.")
        hint_label.setStyleSheet("color: #777; font-size: 11px; margin-top: 5px;")
        self.main_layout.addWidget(hint_label, alignment=Qt.AlignLeft)

        # ----------------------------------------
        # 5. Layout Finalization
        # ----------------------------------------
        self.main_layout.addStretch()
        page_widget.setLayout(self.main_layout)






# ───────────────────────────────────────────────────────────────
# Helper: normalize API row → GUI row
# ───────────────────────────────────────────────────────────────
def normalize_doc_row(row: dict):
    """Convert backend JSON into GUI-friendly keys."""
    # Format last_updated to Malaysia timezone (UTC+8) with minutes precision
    last_updated_str = str(row.get("last_updated") or "")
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
            last_updated_str = str(row.get("last_updated") or "")
    
    return {
        "hash_id": row.get("hash_id", ""),
        "name": row.get("asset_name", ""),
        "category": row.get("category", "").title(),
        "path": row.get("file_path", ""),
        "blurring": "Enabled" if row.get("screen_blurring_status") else "Disabled",
        "last_updated": last_updated_str,
    }



class DocumentMonitoringLogic:
    def __init__(self, ui_class, page_widget: QWidget):
        self.ui = ui_class
        self.page_widget = page_widget
        self.full_data = []

        # Model binding
        self.model = DocumentMonitoringTableModel(self.full_data)
        self.ui.table_view.setModel(self.model)

        self.adjust_table_columns()

        # Load data immediately (async)
        QTimer.singleShot(0, lambda: asyncio.create_task(self._initial_load_async()))


        # Bind UI signals
        self.ui.add_button.clicked.connect(lambda: asyncio.create_task(self._show_add_document_dialog_async()))
        self.ui.manage_exclusion_button.clicked.connect(lambda: asyncio.create_task(self._show_exclusion_dialog_async()))
        self.ui.search_bar.textChanged.connect(self._apply_filters)
        self.ui.filter_combo.currentIndexChanged.connect(self._apply_filters)

    # ───────────────────────────────
    # Async Data Loading
    # ───────────────────────────────
    async def _initial_load_async(self):
        try:
            api_rows = await BackendDocMonitoring.fetch_documents()
            self.full_data = [normalize_doc_row(r) for r in api_rows]
            self.model.set_data(self.full_data)
            self._update_last_modified_label(now=True)
            self._populate_widgets()
        except Exception as e:
            QMessageBox.critical(
                self.page_widget,
                "Load Error",
                f"Failed to load monitored documents:\n{e}"
            )

    # ───────────────────────────────
    # Table Formatting
    # ───────────────────────────────
    def adjust_table_columns(self):
        header = self.ui.table_view.horizontalHeader()
        header.setSectionResizeMode(header.Stretch)
        self.model.ACTIONS_COL = 5
        self.ui.table_view.setColumnWidth(5, 150)
        self.model.BLURRING_COL = 4
        self.ui.table_view.setColumnWidth(4, 120)

    # ───────────────────────────────
    # Populate Buttons Per Row
    # ───────────────────────────────
    def _populate_widgets(self):
        ACTIONS_COL = 5
        BLURRING_COL = 4
        for row in range(self.model.rowCount()):
            doc = self.model.get_document_at_row(row)
            if not doc:
                continue

            for col in range(self.model.columnCount()):
                idx = self.model.index(row, col)
                self.model.setData(idx, None, Qt.BackgroundRole)

            # --- Embed action buttons (matching Application Monitoring) ---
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

            doc_hash = doc.get("hash_id")
            edit_btn.clicked.connect(lambda _, h=doc_hash: asyncio.create_task(self._edit_document_async(h)))
            rm_btn.clicked.connect(lambda _, h=doc_hash: asyncio.create_task(self._remove_document_async(h)))
    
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
    # Filtering + Search
    # ───────────────────────────────
    def _apply_filters(self):
        search_text = self.ui.search_bar.text().strip().lower()  # Case-insensitive
        filter_option = self.ui.filter_combo.currentText()
        filtered = self.full_data

        # Case-insensitive search
        if search_text:
            filtered = [
                d for d in filtered
                if search_text in str(d.get("name", "")).lower()
                or search_text in str(d.get("category", "")).lower()
                or search_text in str(d.get("path", "")).lower()
            ]

        # Category filtering (using enum-defined values from DocCategory)
        # DocCategory values: DOCUMENTATION, PROJECT, POLICY, LEGAL, TECHNICAL, FINANCE
        cats = ["Documentation", "Project", "Policy", "Legal", "Technical", "Finance"]
        if filter_option in cats:
            # Case-insensitive comparison with normalized category names
            filtered = [d for d in filtered if str(d.get("category", "")).lower() == filter_option.lower()]
        elif filter_option == "Screen Blurring (Enabled)":
            filtered = [d for d in filtered if d.get("blurring") == "Enabled"]
        elif filter_option == "Screen Blurring (Disabled)":
            filtered = [d for d in filtered if d.get("blurring") == "Disabled"]
        elif filter_option == "Last Updated (Latest)":
            filtered.sort(key=lambda x: str(x.get("last_updated", "")), reverse=True)
        elif filter_option == "Last Updated (Oldest)":
            filtered.sort(key=lambda x: str(x.get("last_updated", "")))

        self.model.set_data(filtered)
        self._populate_widgets()

    # ───────────────────────────────
    # CRUD: Add / Edit / Delete
    # ───────────────────────────────
    async def _show_add_document_dialog_async(self):
        dialog = EditDocumentDialog(self.page_widget)
        dialog.setWindowTitle("Add New Document")
        if dialog.exec_() != dialog.Accepted:
            return
        new = dialog.get_data()

        payload = {
            "asset_name": new["name"],
            "file_path": new["path"],
            "is_application": False,
            "category": DocCategory[new["category"].lower()].value,
            "blur_enabled": BlurringStatus[new["blurring"].lower()].value,
        }

        try:
            await BackendDocMonitoring.create_document(payload)
            await self._initial_load_async()
            QMessageBox.information(self.page_widget, "Success",
                                    f"Document '{new['name']}' added successfully.")
        except Exception as e:
            QMessageBox.critical(self.page_widget, "API Error",
                                 f"Failed to add document:\n{e}")

    async def _remove_document_async(self, hash_id):
        reply = QMessageBox.question(
            self.page_widget, "Confirm Deletion",
            "Remove this document from monitoring?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.No:
            return
        try:
            await BackendDocMonitoring.delete_document(hash_id)
            await self._initial_load_async()
            QMessageBox.information(self.page_widget, "Removed", "Document removed successfully.")
        except Exception as e:
            QMessageBox.critical(self.page_widget, "API Error",
                                 f"Failed to delete document:\n{e}")

    async def _edit_document_async(self, hash_id):
        existing = next((d for d in self.full_data if d["hash_id"] == hash_id), None)
        if not existing:
            QMessageBox.warning(self.page_widget, "Error", "Record not found.")
            return

        dialog = EditDocumentDialog(self.page_widget)
        dialog.load_data(existing)
        if dialog.exec_() != dialog.Accepted:
            return
        new = dialog.get_data()

        payload = {
            "hash_id": hash_id,
            "asset_name": new["name"],
            "file_path": new["path"],
            "is_application": False,
            "category": DocCategory[new["category"].lower()].value,
            "blur_enabled": BlurringStatus[new["blurring"].lower()].value,
        }

        try:
            await BackendDocMonitoring.update_document(payload)
            await self._initial_load_async()
            QMessageBox.information(self.page_widget, "Success",
                                    f"Document '{new['name']}' updated successfully.")
        except Exception as e:
            QMessageBox.critical(self.page_widget, "API Error",
                                 f"Failed to update document:\n{e}")

    # ───────────────────────────────
    # Exclusion Dialog
    # ───────────────────────────────
    async def _show_exclusion_dialog_async(self):
        try:
            api_rows = await BackendDocMonitoring.fetch_excluded_documents()
            excluded = [
                {"hash_id": r["hash_id"], "path": r["file_path"], "name": r["asset_name"]}
                for r in api_rows
            ]
        except Exception as e:
            QMessageBox.critical(self.page_widget, "Load Error",
                                 f"Could not fetch excluded docs:\n{e}")
            return

        dialog = ExclusionListDialog(excluded, self.page_widget)
        if dialog.exec_() == dialog.Accepted:
            updated = dialog.get_excluded_list()
            try:
                # simple sync: delete all, recreate new
                for d in api_rows:
                    await BackendDocMonitoring.delete_excluded_document(d["hash_id"])
                for d in updated:
                    await BackendDocMonitoring.create_excluded_document({
                        "asset_name": d["name"],
                        "file_path": d["path"]
                    })
                self._update_last_modified_label(now=True)
            except Exception as e:
                QMessageBox.critical(self.page_widget, "API Error",
                                     f"Failed to sync exclusion list:\n{e}")

    # ───────────────────────────────
    # Timestamp Helpers
    # ───────────────────────────────
    def _update_last_modified_label(self, now=False):
        if now:
            malaysia_tz = pytz.timezone('Asia/Kuala_Lumpur')
            ts = datetime.now(malaysia_tz).strftime("%Y-%m-%d %H:%M")
        else:
            ts = "N/A"
        self.ui.last_updated_label.setText(f"Last updated: {ts}")


class ExclusionListDialog(QDialog):
    """Dialog for viewing and managing excluded documents via FastAPI backend."""

    def __init__(self, excluded_documents, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Manage Excluded Documents")
        self.setMinimumSize(550, 300)

        # Keep a local cache of excluded docs fetched from backend
        self.current_excluded_list = excluded_documents[:] or []

        main_layout = QVBoxLayout(self)

        # ---------- Input row ----------
        input_layout = QHBoxLayout()
        self.new_path_input = QLineEdit()
        self.new_path_input.setPlaceholderText(
            "Enter Full Document Path (e.g., C:\\Docs\\Private.pdf)"
        )
        
        # Live-derived filename from the input path
        self.derived_name_label = QLabel("Filename: -")
        self.derived_name_label.setStyleSheet("color: #666; font-size: 10pt;")

        self.exclude_btn = QPushButton("Exclude Document")
        self.exclude_btn.setStyleSheet("background-color: #f0ad4e; color: white;")

        input_layout.addWidget(self.new_path_input)
        input_layout.addWidget(self.derived_name_label)
        input_layout.addWidget(self.exclude_btn)
        main_layout.addLayout(input_layout)
        
        # Update derived filename label as admin types a path
        self.new_path_input.textChanged.connect(self._update_derived_name)

        # ---------- Table ----------
        self.exclusion_table = QTableWidget()
        self.exclusion_table.setColumnCount(2)
        self.exclusion_table.setHorizontalHeaderLabels(["Document Name", "File Path"])

        header = self.exclusion_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)

        self.exclusion_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.exclusion_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.exclusion_table.setSelectionMode(QAbstractItemView.SingleSelection)
        main_layout.addWidget(self.exclusion_table)

        # ---------- Remove button + Close ----------
        self.remove_btn = QPushButton("Remove Selected from Exclusion")
        self.remove_btn.setStyleSheet("background-color: #d9534f; color: white;")
        main_layout.addWidget(self.remove_btn)

        self.button_box = QDialogButtonBox(QDialogButtonBox.Close)
        main_layout.addWidget(self.button_box)

        # ---------- Connections ----------
        self.exclude_btn.clicked.connect(self._add_exclusion)
        self.remove_btn.clicked.connect(self._remove_exclusion)
        self.button_box.rejected.connect(self.reject)
        self.button_box.clicked.connect(
            lambda button: self.accept()
            if button == self.button_box.button(QDialogButtonBox.Close)
            else None
        )

        self._populate_table()
    
    def _update_derived_name(self, text: str):
        """Update the derived filename label based on the input path."""
        base = os.path.basename(text.strip()) if text else ""
        self.derived_name_label.setText(f"Filename: {base or '-'}")

    # ----------------------------------------------------------
    # Backend-linked methods
    # ----------------------------------------------------------
    def _populate_table(self):
        """Refreshes the table with excluded docs currently in memory."""
        self.exclusion_table.setRowCount(len(self.current_excluded_list))
        for row, doc in enumerate(self.current_excluded_list):
            name = doc.get("asset_name") or os.path.basename(doc.get("file_path", ""))
            path = doc.get("file_path", "")

            name_item = QTableWidgetItem(name)
            path_item = QTableWidgetItem(path)
            name_item.setTextAlignment(Qt.AlignVCenter)
            path_item.setTextAlignment(Qt.AlignVCenter)

            self.exclusion_table.setItem(row, 0, name_item)
            self.exclusion_table.setItem(row, 1, path_item)

    def _add_exclusion(self):
        """Send new exclusion to backend API (no local hash calculation)."""
        file_path = self.new_path_input.text().strip()
        if not file_path:
            QMessageBox.warning(self, "Input Error", "Please enter a valid file path.")
            return

        doc_name = os.path.basename(file_path)
        payload = {"asset_name": doc_name, "file_path": file_path}

        try:
            result = BackendDocMonitoring.create_excluded_document(payload)
            if result.get("status") == "duplicate":
                QMessageBox.warning(self, "Duplicate", "This document is already excluded.")
                return

            QMessageBox.information(
                self, "Success", f"'{doc_name}' has been added to the exclusion list."
            )
            self.refresh_exclusion_list()
            self.new_path_input.clear()

        except Exception as e:
            QMessageBox.critical(self, "API Error", f"Failed to add exclusion:\n{e}")

    def _remove_exclusion(self):
        """Remove the selected exclusion via backend API."""
        selected_rows = self.exclusion_table.selectionModel().selectedRows()
        if not selected_rows:
            QMessageBox.warning(self, "Selection Error", "Please select a document to remove.")
            return

        row = selected_rows[0].row()
        selected_name = self.exclusion_table.item(row, 0).text()

        reply = QMessageBox.question(
            self,
            "Confirm Removal",
            f"Are you sure you want to remove '{selected_name}' from the exclusion list?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )

        if reply == QMessageBox.No:
            return

        # Get hash_id or path from cached data
        selected_doc = self.current_excluded_list[row]
        hash_id = selected_doc.get("hash_id")

        try:
            BackendDocMonitoring.delete_excluded_document(hash_id)
            QMessageBox.information(
                self, "Removed", f"'{selected_name}' has been removed from the exclusion list."
            )
            self.refresh_exclusion_list()
        except Exception as e:
            QMessageBox.critical(self, "API Error", f"Failed to remove exclusion:\n{e}")

    def refresh_exclusion_list(self):
        """Re-fetch the exclusion list from backend."""
        try:
            self.current_excluded_list = BackendDocMonitoring.fetch_excluded_documents()
            self._populate_table()
        except Exception as e:
            QMessageBox.critical(self, "API Error", f"Failed to refresh exclusion list:\n{e}")

    def get_excluded_list(self):
        """Returns the updated exclusion list."""
        return self.current_excluded_list

class EditDocumentDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Edit Document Details")
        self.setFixedSize(350, 250)
        self.layout = QFormLayout(self)

        self.doc_name_input = QLineEdit(self)
        self.file_path_input = QLineEdit(self)

        # Dropdown for Category
        self.category_combo = QComboBox(self)
        self.category_combo.addItems([
            "Documentation", "Project", "Policy", "Legal", "Technical", "Finance"
        ])

        # Dropdown for Screen Blurring
        self.screen_blurring_combo = QComboBox(self)
        self.screen_blurring_combo.addItems(["Enabled", "Disabled"])

        self.layout.addRow("Document Name:", self.doc_name_input)
        self.layout.addRow("File Path:", self.file_path_input)
        self.layout.addRow("Category:", self.category_combo)
        self.layout.addRow("Screen Blurring:", self.screen_blurring_combo)

        self.button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.layout.addWidget(self.button_box)

        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        
        # Stored internally for reference
        self.original_hash = None 
        self.original_path = None
        
        # Live autofill the Document Name from the File Path input
        self._auto_named = False
        self.file_path_input.textChanged.connect(self._on_path_changed)
    
    def _on_path_changed(self, text: str):
        """Auto-fill document name based on file path."""
        base = os.path.basename(text.strip()) if text else ""
        # Prefer filename stem if it looks like a file
        stem = base.rsplit('.', 1)[0] if '.' in base else base
        if not self.doc_name_input.text() or self._auto_named:
            self._auto_named = True
            self.doc_name_input.setText(stem)

    def load_data(self, doc_data):
        """Pre-fills the dialog fields with existing document data for editing."""
        self.original_hash = doc_data["hash_id"]
        self.original_path = doc_data["path"]
        
        self.doc_name_input.setText(doc_data["name"])
        self.file_path_input.setText(doc_data["path"])
        self.category_combo.setCurrentText(doc_data["category"])
        self.screen_blurring_combo.setCurrentText(doc_data["blurring"])

    def get_data(self):
        """Returns all collected data from the dialog."""
        return {
            "name": self.doc_name_input.text(),
            "path": self.file_path_input.text(),
            "category": self.category_combo.currentText(),
            "blurring": self.screen_blurring_combo.currentText()
        }
