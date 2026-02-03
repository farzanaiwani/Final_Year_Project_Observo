from PyQt5 import QtCore, QtGui, QtWidgets
from backend.models import DetectionLogsTableModel
import datetime
import sys
import asyncio
from backend.api_client.backend_detection_log import DetectionLogsBackend
from PyQt5.QtCore import QTimer


# -------------------- wrapper --------------------
class DetectionLogsPage(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.ui.centralwidget)

        # attach logic
        self.logic = DetectionLogsPageLogic(self.ui, self)

# -------------------- UI Blueprint --------------------
class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        APP_FONT = "MS Shell Dlg 2"
        self.centralwidget = QtWidgets.QWidget(MainWindow)
        self.gridLayout_4 = QtWidgets.QGridLayout(self.centralwidget)

        self.frame_2 = QtWidgets.QFrame(self.centralwidget)
        self.gridLayout_3 = QtWidgets.QGridLayout(self.frame_2)

        # --- Title bar frame ---
        self.frame_3 = QtWidgets.QFrame(self.frame_2)
        self.gridLayout_6 = QtWidgets.QGridLayout(self.frame_3)
        self.label_56 = QtWidgets.QLabel(self.frame_3)
        self.label_56.setAlignment(QtCore.Qt.AlignRight|QtCore.Qt.AlignVCenter)
        self.label_56.setFont(QtGui.QFont("MS Shell Dlg 2", 11))
        self.label_56.setStyleSheet("color: #666; padding: 4px 8px; border-radius: 4px;")
        self.gridLayout_6.addWidget(self.label_56, 0, 1, 1, 1)
        self.label_57 = QtWidgets.QLabel(self.frame_3)
        self.label_57.setStyleSheet(f"color:#1a1a1a;font-family:'{APP_FONT}';font-size:28pt;font-weight:bold;")
        self.gridLayout_6.addWidget(self.label_57, 0, 0, 1, 1)
        self.gridLayout_3.addWidget(self.frame_3, 0, 0, 1, 1)

        # --- Filter bar ---
        self.frame = QtWidgets.QFrame(self.frame_2)
        self.horizontalLayout = QtWidgets.QHBoxLayout(self.frame)
        spacerItem = QtWidgets.QSpacerItem(70, 20, QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Minimum)
        self.horizontalLayout.addItem(spacerItem)
        self.filter_input = QtWidgets.QLineEdit(self.frame)
        self.filter_input.setStyleSheet("font:11pt 'MS Shell Dlg 2';")
        self.filter_input.setClearButtonEnabled(True)
        self.horizontalLayout.addWidget(self.filter_input)

        self.comboBox = QtWidgets.QComboBox(self.frame)
        self.comboBox.setStyleSheet("font:11pt 'MS Shell Dlg 2';")
        self.horizontalLayout.addWidget(self.comboBox)
        self.gridLayout_3.addWidget(self.frame, 1, 0, 1, 1)

        # --- Detection table ---
        self.tableView = QtWidgets.QTableView(self.frame_2)
        self.tableView.setAlternatingRowColors(True)
        self.tableView.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.tableView.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.tableView.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.tableView.verticalHeader().setVisible(False)
        self.tableView.horizontalHeader().setStretchLastSection(True)
        self.tableView.horizontalHeader().setDefaultSectionSize(150)
        self.tableView.setShowGrid(False)
        self.tableView.setStyleSheet("""
            QHeaderView::section {
                background-color:#f2f2f2;font-weight:bold;border:1px solid #d0d0d0;padding:6px;
            }
            QTableView { gridline-color:#e0e0e0; selection-background-color:#d7ebf9; font:10pt 'MS Shell Dlg 2'; }
        """)
        self.gridLayout_3.addWidget(self.tableView, 2, 0, 1, 1)

        # --- Export button ---
        self.export_button = QtWidgets.QPushButton(self.frame_2)
        self.export_button.setStyleSheet("font:11pt 'MS Shell Dlg 2';")
        self.gridLayout_3.addWidget(self.export_button, 3, 0, 1, 1, QtCore.Qt.AlignRight)

        self.gridLayout_4.addWidget(self.frame_2, 0, 0, 1, 1)
        MainWindow.setObjectName("DetectionLogsPage")
        self.retranslateUi(MainWindow)
        QtCore.QMetaObject.connectSlotsByName(MainWindow)

    def retranslateUi(self, MainWindow):
        _t = QtCore.QCoreApplication.translate
        self.label_56.setText(_t("DetectionLogsPage", "Last Updated :"))
        self.label_57.setText(_t("DetectionLogsPage", "Detection Logs"))
        self.filter_input.setPlaceholderText(_t("DetectionLogsPage", "Search..."))
        self.comboBox.addItems([
            "All", "Most Recent", "Oldest",
            "OCR-based Detection", "Monitoring List Detection",
            "New Detections", "Reviewed Detections",
            "False Positive Detections"
        ])
        self.export_button.setText(_t("DetectionLogsPage", "Export Logs"))



class DetectionLogsPageLogic:
    def __init__(self, ui_class, main_window):
        self.ui = ui_class
        self.page = main_window
        self.backend = DetectionLogsBackend()
        self.data = []

        # Table + model
        self.model = DetectionLogsTableModel(self.data)
        self.ui.tableView.setModel(self.model)
        self.adjust_table_columns()

        # Connect UI events
        self.ui.tableView.doubleClicked.connect(self.open_link)
        self.ui.filter_input.textChanged.connect(self.apply_filter)
        self.ui.comboBox.currentIndexChanged.connect(self.apply_filter)
        self.ui.export_button.clicked.connect(lambda: asyncio.create_task(self._export_logs_async()))

        # Periodic refresh
        self.timer = QtCore.QTimer(main_window)
        self.timer.timeout.connect(lambda: asyncio.create_task(self._refresh_table_async()))
        self.timer.start(300000)  # refresh every 5 minutes

        # Initial load
        QTimer.singleShot(0,lambda:asyncio.create_task(self._refresh_table_async()))

    def open_link(self, index):
        # The column indices for webcam_url and screen_url might need adjustment
        # depending on the final model structure. Assuming 11 and 12 for now.
        if index.column() in (11, 12):
            url_variant = self.model.data(index, QtCore.Qt.UserRole)
            if url_variant:
                url_str = str(url_variant)  # Convert QVariant to string
                QtGui.QDesktopServices.openUrl(QtCore.QUrl(url_str))

    # ---------------------------------------------------
    async def _refresh_table_async(self):
        """Fetch detection logs from FastAPI."""
        try:
            data = await self.backend.fetch_logs()
            if not isinstance(data, list):
                data = data.get("results", [])
            print(f"[DEBUG] Fetched {len(data)} detection logs from API")
            if data:
                print(f"[DEBUG] First log sample: {data[0]}")
            self.data = data
            self.model.set_data(self.data)
            print(f"[DEBUG] DetectionLogs model updated with {len(data)} items")
            self.apply_filter()
            current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self.ui.label_56.setText(f"Last Updated: {current_time}")
            print(f"[DetectionLogs] Refreshed {len(self.data)} rows.")
        except Exception as e:
            print(f"[DEBUG] DetectionLogs refresh failed: {e}")
            print(f"[DetectionLogs] Refresh failed: {e}")

    # ---------------------------------------------------
    def apply_filter(self):
        """Applies text + combo filters on the detection logs table."""
        search_text = self.ui.filter_input.text().lower()
        selected_index = self.ui.comboBox.currentIndex()
        filtered = self._filter_data(self.data, search_text, selected_index)
        self.model.set_data(filtered)

    def _filter_data(self, data, search_text, selected_index):
        """Handles search, category filters, and sorting."""
        filtered = []

        for row in data:
            # text match
            if not any(
                search_text in str(row.get(k, "")).lower()
                for k in ("user_name", "device", "app_doc")
            ):
                continue

            # category filter
            trigger = row.get("trigger_type", "").lower()
            status = row.get("status", "").lower()
            match = False
            if selected_index <= 2:
                match = True
            elif selected_index == 3 and trigger == "ocr":
                match = True
            elif selected_index == 4 and trigger == "monitoring":
                match = True
            elif selected_index == 5 and status == "new":
                match = True
            elif selected_index == 6 and status == "reviewed":
                match = True
            elif selected_index == 7 and status == "false positive":
                match = True

            if match:
                filtered.append(row)

        # Sort
        if selected_index == 1:
            filtered.sort(
                key=lambda x: datetime.datetime.strptime(
                    x["timestamp"], "%Y-%m-%d %H:%M:%S"
                ),
                reverse=True,
            )
        elif selected_index == 2:
            filtered.sort(
                key=lambda x: datetime.datetime.strptime(
                    x["timestamp"], "%Y-%m-%d %H:%M:%S"
                )
            )
        return filtered

    # ---------------------------------------------------
    def adjust_table_columns(self):
        header = self.ui.tableView.horizontalHeader()
        header.setSectionResizeMode(QtWidgets.QHeaderView.Stretch)

    # ---------------------------------------------------
    async def _export_logs_async(self):
        """Fetches CSV content from backend and lets admin save to file."""
        try:
            csv_data = await self.backend.export_logs()
            filename, _ = QtWidgets.QFileDialog.getSaveFileName(
                self.page,
                "Export Detection Logs",
                "detection_logs.csv",
                "CSV Files (*.csv);;All Files (*)",
            )
            if not filename:
                return
            if not filename.lower().endswith(".csv"):
                filename += ".csv"
            with open(filename, "w", encoding="utf-8") as f:
                f.write(csv_data)
            QtWidgets.QMessageBox.information(
                self.page, "Export Complete", f"Logs exported to:\n{filename}"
            )
        except Exception as e:
            QtWidgets.QMessageBox.critical(
                self.page, "Export Failed", f"Failed to export logs:\n{e}"
            )
