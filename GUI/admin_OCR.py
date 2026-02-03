

import sys
import datetime
import os
from datetime import datetime as dt
from PyQt5.QtWidgets import (
    QApplication, QWidget, QStyle,
    QVBoxLayout, QHBoxLayout, QLabel,
    QTableView, QAbstractItemView, QHeaderView, QComboBox, QLineEdit, QPushButton,
    QDialog, QFormLayout, QDialogButtonBox, QMessageBox, QTableWidget, QTableWidgetItem,
    QStyledItemDelegate
)
from PyQt5.QtCore import Qt, QTimer, QDateTime, QRect, QEvent, QSize, pyqtSignal
from PyQt5.QtGui import QFont, QIcon, QPixmap
from backend.models import OCRKeywordsModel
from backend.api_client.backend_ocr import BackendOCRMonitoring
import asyncio
from backend.enums import KeywordType

KEYWORDS_CATEGORIES = ["Watermark", "Contextual Keyword"]
APP_FONT = "MS Shell Dlg 2"


# ==============================================================
# 🔹 Delete Icon Delegate
# ==============================================================
class DeleteButtonDelegate(QStyledItemDelegate):
    deleteClicked = pyqtSignal(int)

    def __init__(self, parent=None, delete_col=2):
        super().__init__(parent)
        self.delete_col = delete_col
        # Try to load from assets folder
        icon_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'assets', 'delete.png')
        icon = QIcon(icon_path) if os.path.exists(icon_path) else QIcon()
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
            painter.setOpacity(0.7)
            self.icon.paint(painter, x, y, size, size)
        else:
            super().paint(painter, option, index)

    def editorEvent(self, event, model, option, index):
        if index.column() == self.delete_col and event.type() == QEvent.MouseButtonRelease:
            self.deleteClicked.emit(index.row())
            return True
        return super().editorEvent(event, model, option, index)


# --------------------------------------------------------------
# 🔹 UI Blueprint
# --------------------------------------------------------------
class OCRKeywordsPage(QWidget):
    """Top-level QWidget wrapper for the OCR Keywords page."""
    def __init__(self, parent=None):
        super().__init__(parent)

        # 1️⃣ Setup UI
        self.ui = Ui_OCRKeywordsPage()
        content_widget = QWidget()
        self.ui.setupUi(content_widget)

        # 2️⃣ Master Layout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(content_widget)

        # 3️⃣ Attach Logic
        self.logic = OCRKeywordsLogic(self.ui, self)


# --------------------------------------------------------------
# 🔹 UI Blueprint
# --------------------------------------------------------------
class Ui_OCRKeywordsPage(object):
    def setupUi(self, page_widget):
        self.main_layout = QVBoxLayout(page_widget)
        self.main_layout.setContentsMargins(30, 15, 30, 15)
        self.main_layout.setSpacing(18)

        # --- Header ---
        header_layout = QHBoxLayout()
        self.title_label = QLabel("Manage OCR Keywords")
        self.title_label.setFont(QFont(APP_FONT, 24, QFont.Bold))
        self.title_label.setStyleSheet("color: #1a1a1a; margin-bottom: 4px;")

        self.last_updated_label = QLabel("Last Updated: Never")
        self.last_updated_label.setFont(QFont(APP_FONT, 11))
        self.last_updated_label.setStyleSheet("color: #6c757d;")

        header_layout.addWidget(self.title_label)
        header_layout.addStretch()
        header_layout.addWidget(self.last_updated_label)
        self.main_layout.addLayout(header_layout)

        # --- Filter / Controls ---
        filter_layout = QHBoxLayout()
        filter_label = QLabel("Filter:")
        filter_label.setFont(QFont(APP_FONT, 12))

        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["All"] + KEYWORDS_CATEGORIES)
        self.filter_combo.setFixedWidth(250)
        self.filter_combo.setFont(QFont(APP_FONT, 12))

        self.search_bar = QLineEdit()
        self.search_bar.setPlaceholderText("Search keywords...")
        self.search_bar.setFixedWidth(300)
        self.search_bar.setFont(QFont(APP_FONT, 12))

        self.add_button = QPushButton("➕ Add Keyword")
        self.add_button.setFont(QFont(APP_FONT, 12))
        self.add_button.setStyleSheet("padding: 6px 20px; background-color: #8BC34A; color: white;")

        self.review_fp_button = QPushButton("🔍 Review False Positive Keywords")
        self.review_fp_button.setFont(QFont(APP_FONT, 12))
        self.review_fp_button.setStyleSheet("padding: 6px 20px; background-color: #f0ad4e; color: white;")

        filter_layout.addWidget(filter_label)
        filter_layout.addWidget(self.filter_combo)
        filter_layout.addWidget(self.search_bar)
        filter_layout.addWidget(self.add_button)
        filter_layout.addWidget(self.review_fp_button)
        filter_layout.addStretch()
        self.main_layout.addLayout(filter_layout)

        # --- Table ---
        self.table_view = QTableView()
        self.table_view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table_view.setSelectionBehavior(QAbstractItemView.SelectRows)
        # NOTE: we will configure exact column sizing in the Logic after model is set
        self.main_layout.addWidget(self.table_view, 1)


# --------------------------------------------------------------
# 🔹 Add Keyword Dialog
# --------------------------------------------------------------
class KeywordsHelperDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add New Keyword")
        self.setFixedSize(350, 150)
        self.setFont(QFont(APP_FONT))

        layout = QFormLayout(self)
        self.keyword_input = QLineEdit()
        self.category_combo = QComboBox()
        self.category_combo.addItems(KEYWORDS_CATEGORIES)

        layout.addRow("Keyword:", self.keyword_input)
        layout.addRow("Category:", self.category_combo)

        self.button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        layout.addWidget(self.button_box)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)

    def get_data(self):
        return (
            self.keyword_input.text().strip(),
            self.category_combo.currentText()
        )

from PyQt5.QtWidgets import (
    QApplication, QMessageBox, QLabel, QDialog, QHeaderView,
    QTableWidget, QTableWidgetItem
)
from PyQt5.QtCore import Qt, QTimer, QDateTime
from backend.api_client.backend_ocr import BackendOCRMonitoring
from backend.enums import KeywordType


# ==============================================================
# 🔹 False Positive Keywords Dialog
# ==============================================================
class FalsePositiveDialog(QDialog):
    """Dialog for reviewing and managing false positive keywords."""
    
    def __init__(self, fp_keywords, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Review False Positive Keywords")
        self.setMinimumSize(900, 500)
        self.fp_keywords = fp_keywords
        
        layout = QVBoxLayout(self)
        
        # Title
        title = QLabel("False Positive Keywords (Status: New)")
        title.setFont(QFont(APP_FONT, 14, QFont.Bold))
        layout.addWidget(title)
        
        # Info text
        info = QLabel("Review keywords reported as false positives. Update status to reactivate, delete, or mark as reviewed.")
        info.setStyleSheet("color: #666; margin-bottom: 10px;")
        layout.addWidget(info)
        
        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels([
            "FP ID", "Keyword", "Type", "Reported By", "Asset", "Source", "Status Action"
        ])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table)
        
        # Populate table
        self._populate_table()
        
        # Close button
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)
    
    def _populate_table(self):
        """Populate table with false positive keywords."""
        self.table.setRowCount(len(self.fp_keywords))
        
        for row, kw in enumerate(self.fp_keywords):
            # FP ID
            self.table.setItem(row, 0, QTableWidgetItem(str(kw.get("fp_id", ""))))
            
            # Keyword
            self.table.setItem(row, 1, QTableWidgetItem(kw.get("keyword_text", "")))
            
            # Type
            self.table.setItem(row, 2, QTableWidgetItem(kw.get("keyword_type", "")))
            
            # Reported By
            self.table.setItem(row, 3, QTableWidgetItem(kw.get("reported_by", "N/A")))
            
            # Asset
            asset_name = kw.get("asset_name", "")
            asset_type = kw.get("asset_type", "")
            self.table.setItem(row, 4, QTableWidgetItem(f"{asset_name} ({asset_type})"))
            
            # Source
            self.table.setItem(row, 5, QTableWidgetItem(kw.get("source", "")))
            
            # Status Action dropdown
            status_combo = QComboBox()
            status_combo.addItems(["new", "reactivate", "delete", "reviewed"])
            status_combo.setCurrentText(kw.get("review_status", "new"))
            # Use a wrapper function to properly schedule async task
            status_combo.currentTextChanged.connect(
                lambda text, r=row, k=kw: self._on_status_combo_changed(r, k, text)
            )
            self.table.setCellWidget(row, 6, status_combo)
    
    def _on_status_combo_changed(self, row, keyword, new_status):
        """Synchronous wrapper to schedule async status change handler."""
        print(f"[DEBUG] Status combo changed: row={row}, keyword={keyword.get('keyword_text')}, new_status={new_status}")
        asyncio.create_task(self._handle_status_change(row, keyword, new_status))
    
    async def _handle_status_change(self, row, keyword, new_status):
        """Handle status change for a false positive keyword."""
        print(f"[DEBUG] _handle_status_change called: row={row}, new_status={new_status}")
        fp_id = keyword.get("fp_id")
        keyword_id = keyword.get("keyword_id")
        keyword_text = keyword.get("keyword_text", "")
        
        if new_status == "new":
            # No action needed
            print(f"[DEBUG] Status is 'new', no action needed")
            return
        
        print(f"[DEBUG] Showing confirmation dialog for '{keyword_text}' -> '{new_status}'")
        confirm = QMessageBox.question(
            self,
            "Confirm Action",
            f"Are you sure you want to set '{keyword_text}' to '{new_status}'?",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if confirm != QMessageBox.Yes:
            print(f"[DEBUG] User cancelled action")
            # Reset combo to original value
            combo = self.table.cellWidget(row, 6)
            if combo:
                combo.blockSignals(True)  # Block signals to prevent recursion
                combo.setCurrentText("new")
                combo.blockSignals(False)
            return
        
        print(f"[DEBUG] User confirmed action, proceeding...")
        try:
            if new_status == "reactivate":
                print(f"[DEBUG] Calling reactivate_keyword API for keyword_id={keyword_id}")
                # Reactivate keyword: set is_active=true in ocr_keywords, delete from FP table
                result = await BackendOCRMonitoring.reactivate_keyword(keyword_id)
                print(f"[DEBUG] Reactivate result: {result}")
                if result.get("status") == "reactivated":
                    QMessageBox.information(self, "Success", f"Keyword '{keyword_text}' reactivated and restored to OCR keywords.")
                    # Remove row from table
                    self.table.removeRow(row)
                    self.fp_keywords.pop(row)
                else:
                    QMessageBox.warning(self, "Error", "Failed to reactivate keyword.")
                    
            elif new_status == "delete":
                print(f"[DEBUG] Calling delete_keyword_direct API for keyword_id={keyword_id}")
                # Delete from both ocr_keywords and false_positive_keywords
                # Use the direct delete endpoint
                result = await BackendOCRMonitoring.delete_keyword_direct(keyword_id)
                print(f"[DEBUG] Delete result: {result}")
                if result.get("status") in ("deleted_directly", "deleted_direct"):
                    QMessageBox.information(self, "Success", f"Keyword '{keyword_text}' deleted from both tables.")
                    # Remove row from table
                    self.table.removeRow(row)
                    self.fp_keywords.pop(row)
                else:
                    QMessageBox.warning(self, "Error", "Failed to delete keyword.")
                    
            elif new_status == "reviewed":
                print(f"[DEBUG] Calling mark_fp_as_reviewed API for fp_id={fp_id}")
                # Mark as reviewed: keep in FP table but hide from UI (status != 'new')
                result = await BackendOCRMonitoring.mark_fp_as_reviewed(fp_id)
                print(f"[DEBUG] Reviewed result: {result}")
                if result.get("status") == "reviewed":
                    QMessageBox.information(self, "Success", f"Keyword '{keyword_text}' marked as reviewed.")
                    # Remove row from table
                    self.table.removeRow(row)
                    self.fp_keywords.pop(row)
                else:
                    QMessageBox.warning(self, "Error", "Failed to mark as reviewed.")
                    
        except Exception as e:
            print(f"[DEBUG] Exception in _handle_status_change: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Error", f"Failed to update status:\n{e}")
            # Reset combo
            combo = self.table.cellWidget(row, 6)
            if combo:
                combo.blockSignals(True)
                combo.setCurrentText("new")
                combo.blockSignals(False)


class OCRKeywordsLogic:
    def __init__(self, ui_class, page_widget):
        self.ui = ui_class
        self.page_widget = page_widget
        self.full_data = []  # Store unfiltered data

        # --- Model setup ---
        self.model = OCRKeywordsModel()
        self.ui.table_view.setModel(self.model)

        # --- Column sizing rules ---
        header = self.ui.table_view.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.Stretch)  # Keyword
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)  # Category
        header.setSectionResizeMode(2, QHeaderView.Fixed)  # Delete
        self.ui.table_view.setColumnWidth(2, 70)  # Fixed width for delete column

        self.ui.table_view.setStyleSheet("QTableView::item:hover { background-color: #f8f9fa; }")
        self.ui.table_view.setMouseTracking(True)

        # --- Delete button delegate ---
        self.delete_delegate = DeleteButtonDelegate(self.ui.table_view, delete_col=2)
        self.ui.table_view.setItemDelegateForColumn(2, self.delete_delegate)
        self.delete_delegate.deleteClicked.connect(self._handle_delete_keyword_async_wrapper)

        # --- Timer ---
        self.timer = QTimer(self.page_widget)
        self.timer.timeout.connect(self._refresh_timestamp)
        self.timer.start(5000)

        # --- Load data immediately ---
        QTimer.singleShot(0,lambda: asyncio.create_task(self._load_data_async()))

        # --- Signals ---
        self.ui.add_button.clicked.connect(lambda: asyncio.create_task(self._show_add_keyword_dialog_async()))
        self.ui.review_fp_button.clicked.connect(lambda: asyncio.create_task(self._show_false_positive_dialog_async()))
        self.ui.search_bar.textChanged.connect(self._apply_filter)
        self.ui.filter_combo.currentIndexChanged.connect(self._apply_filter)

    # ----------------------------------------------------------
    # 🔹 Async Data Loading
    # ----------------------------------------------------------
    async def _load_data_async(self):
        """Fetch OCR keywords from backend asynchronously."""
        self.model.update_data([])
        self._set_placeholder("⏳ Loading keywords...")
        QApplication.processEvents()

        try:
            data = await BackendOCRMonitoring.fetch_ocr_keywords()
            print(f"[DEBUG] Fetched {len(data)} OCR keywords from API")
            if data:
                print(f"[DEBUG] First keyword sample: {data[0]}")
            
            # Store full data and apply filters
            self.full_data = data or []
            self._apply_filter()
            
            if not self.full_data:
                self._set_placeholder("No OCR keywords found.")
            
            self._refresh_timestamp()
        except Exception as e:
            print(f"[DEBUG] Error loading OCR keywords: {e}")
            self._set_placeholder("⚠️ Unable to load data — please check connection.")
            QMessageBox.warning(
                self.page_widget,
                "Connection Error",
                f"Could not reach OCR keyword service:\n\n{e}\n\n"
                "Make sure the backend server (FastAPI) is running.",
            )

    # ----------------------------------------------------------
    # 🔹 Search / Filter
    # ----------------------------------------------------------
    def _apply_filter(self):
        search = self.ui.search_bar.text().strip().lower()
        filter_cat = self.ui.filter_combo.currentText()
        
        # Start with full unfiltered data
        data = self.full_data

        # Apply category filter
        if filter_cat != "All":
            # Map UI filter to backend enum values
            category_map = {
                "Watermark": "WATERMARK",
                "Contextual Keyword": "CONTEXTUAL_KEYWORD"
            }
            expected_type = category_map.get(filter_cat)
            if expected_type:
                data = [d for d in data if d.get("keyword_type", d.get("category", "")) == expected_type]
        
        # Apply search filter
        if search:
            data = [
                d for d in data
                if search in str(d.get("keyword_text", d.get("keyword_value", ""))).lower()
                or search in str(d.get("keyword_type", d.get("category", ""))).lower()
            ]

        # Update model with filtered data
        self.model.update_data(data)
        
        if not data and self.full_data:
            self._set_placeholder("No results found for your filter.")
        elif not data:
            self._set_placeholder("No OCR keywords found.")

    # ----------------------------------------------------------
    # 🔹 Timestamp Updater
    # ----------------------------------------------------------
    def _refresh_timestamp(self):
        self.ui.last_updated_label.setText(
            f"Last Updated: {QDateTime.currentDateTime().toString('yyyy-MM-dd hh:mm:ss')}"
        )

    # ----------------------------------------------------------
    # 🔹 Table Placeholder
    # ----------------------------------------------------------
    def _set_placeholder(self, text):
        label = QLabel(text)
        label.setAlignment(Qt.AlignCenter)
        label.setStyleSheet("color: #6c757d; font-size: 14px;")
        self.ui.table_view.setIndexWidget(self.ui.table_view.rootIndex(), label)

    def _handle_delete_keyword_async_wrapper(self, row):
        """Wrapper to trigger async delete from delegate signal."""
        asyncio.create_task(self._handle_delete_keyword_async(row))
    # ----------------------------------------------------------
    async def _show_add_keyword_dialog_async(self):
        dialog = KeywordsHelperDialog(self.page_widget)
        if dialog.exec_() != QDialog.Accepted:
            return

        keyword, category = dialog.get_data()  # No more created_by input
        if not keyword:
            QMessageBox.warning(self.page_widget, "Input Error", "Keyword cannot be empty.")
            return

        # Map UI category names to enum values
        category_map = {
            "Watermark": "watermark",
            "Contextual Keyword": "contextual"
        }
        
        keyword_type_key = category_map.get(category)
        if not keyword_type_key:
            QMessageBox.warning(self.page_widget, "Error", f"Invalid category: {category}")
            return

        payload = {
            "keyword_text": keyword,
            "keyword_type": KeywordType[keyword_type_key].value
        }

        try:
            result = await BackendOCRMonitoring.create_ocr_keyword(payload)
            if result.get("status") == "duplicate":
                QMessageBox.warning(self.page_widget, "Duplicate", "Keyword already exists.")
            else:
                QMessageBox.information(self.page_widget, "Success", "Keyword added successfully.")
                await self._load_data_async()
        except Exception as e:
            QMessageBox.critical(self.page_widget, "Error", f"Failed to add keyword:\n{e}")

    # ----------------------------------------------------------
    # 🔹 Delete Keyword
    # ----------------------------------------------------------
    async def _handle_delete_keyword_async(self, row):
        keyword = self.model._data[row]
        keyword_id = keyword.get("keyword_id")
        name = keyword.get("keyword_text") or keyword.get("keyword_value")

        confirm = QMessageBox.question(
            self.page_widget, "Delete Keyword",
            f"Are you sure you want to delete '{name}'?",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm != QMessageBox.Yes:
            return

        try:
            result = await BackendOCRMonitoring.delete_keyword_direct(keyword_id)
            if result.get("status") in ("deleted", "deleted_directly", "success"):
                QMessageBox.information(self.page_widget, "Deleted", f"'{name}' has been removed.")
                await self._load_data_async()
            else:
                QMessageBox.warning(self.page_widget, "Error", "Keyword not found or not deleted.")
        except Exception as e:
            QMessageBox.critical(
                self.page_widget,
                "Error",
                f"Failed to delete keyword:\n{e}\n\nPlease verify the backend connection."
            )

    # ----------------------------------------------------------
    # 🔹 Review False Positives
    # ----------------------------------------------------------
    async def _show_false_positive_dialog_async(self):
        try:
            fp_keywords = await BackendOCRMonitoring.fetch_false_positive_keywords()
        except Exception as e:
            QMessageBox.critical(
                self.page_widget,
                "Error",
                f"Failed to fetch false positive keywords:\n{e}",
            )
            return

        # Show dialog even if no keywords found (empty window)
        dialog = FalsePositiveDialog(fp_keywords or [], self.page_widget)
        dialog.exec_()
