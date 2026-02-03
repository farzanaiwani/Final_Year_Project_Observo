from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QVBoxLayout
import datetime, json
from backend.api_client.backend_settings import SettingsBackend
import asyncio
from PyQt5.QtCore import Qt

SETTINGS_FILE = "app_settings.json"

class SettingsPage(QtWidgets.QWidget):  # QWidget wrapper
    def __init__(self):
        super().__init__()

        # 1️⃣ Instantiate the UI Blueprint
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)

        # 2️⃣ Attach layout to wrapper
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.ui.centralwidget)

        # 3️⃣ Link logic class
        self.logic = SettingsPageLogic(self.ui, self)


class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
        APP_FONT = "MS Shell Dlg 2"

        self.centralwidget = QtWidgets.QWidget(MainWindow)
        self.centralwidget.setObjectName("centralwidget")

        self.gridLayout_4 = QtWidgets.QGridLayout(self.centralwidget)
        self.gridLayout_4.setObjectName("gridLayout_4")

        # ---------------- HEADER ----------------
        self.frame_3 = QtWidgets.QFrame(self.centralwidget)
        self.frame_3.setStyleSheet("font: 75 11pt 'MS Shell Dlg 2';")
        self.frame_3.setFrameShape(QtWidgets.QFrame.StyledPanel)
        self.frame_3.setFrameShadow(QtWidgets.QFrame.Raised)
        self.frame_3.setObjectName("frame_3")

        self.gridLayout_6 = QtWidgets.QGridLayout(self.frame_3)
        self.gridLayout_6.setObjectName("gridLayout_6")

        self.label_57 = QtWidgets.QLabel(self.frame_3)
        self.label_57.setStyleSheet(f"""
            color: #1a1a1a;
            font-family: "{APP_FONT}";
            font-size: 28pt;
            font-weight: bold;
        """)
        self.label_57.setObjectName("label_57")
        self.gridLayout_6.addWidget(self.label_57, 0, 0, 1, 1)

        self.label_56 = QtWidgets.QLabel(self.frame_3)
        self.label_56.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self.label_56.setObjectName("label_56")
        self.gridLayout_6.addWidget(self.label_56, 0, 1, 1, 1)

        self.gridLayout_4.addWidget(self.frame_3, 0, 0, 1, 1)

        # ---------------- SETTINGS SCROLL AREA ----------------
        self.scrollArea = QtWidgets.QScrollArea(self.centralwidget)
        self.scrollArea.setWidgetResizable(True)
        self.scrollAreaWidgetContents = QtWidgets.QWidget()
        self.scrollArea.setWidget(self.scrollAreaWidgetContents)
        self.gridLayout_2 = QtWidgets.QGridLayout(self.scrollAreaWidgetContents)

        # ---------------- SETTINGS SLIDERS ----------------
        from PyQt5.QtWidgets import QLabel, QSlider, QFrame, QGridLayout

        content_frame = QFrame(self.scrollAreaWidgetContents)
        content_layout = QGridLayout(content_frame)
        content_layout.setColumnStretch(0, 2)  # label/description
        content_layout.setColumnStretch(1, 6)  # slider
        content_layout.setColumnStretch(2, 2)  # value label

        def section_header(text):
            lbl = QLabel(text)
            lbl.setStyleSheet("font-size: 16pt; font-weight: bold; color: #222;")
            return lbl

        def section_subtitle(text):
            lbl = QLabel(text)
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: #555; font-size: 10pt;")
            return lbl

        def configure_slider(slider):
            slider.setMinimum(1)
            slider.setMaximum(5)
            slider.setSingleStep(1)
            slider.setPageStep(1)
            slider.setTickInterval(1)
            slider.setTickPosition(QSlider.TicksBelow)

        def add_slider_row(row_index, title, description, slider, value_label):
            title_label = QLabel(title)
            title_label.setStyleSheet("font-size: 11pt; font-weight: 600; color: #333;")
            desc_label = QLabel(description)
            desc_label.setWordWrap(True)
            desc_label.setStyleSheet("color: #666; font-size: 9pt;")

            value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            value_label.setStyleSheet("color: #333; font-size: 10pt;")

            content_layout.addWidget(title_label, row_index, 0, 1, 1)
            content_layout.addWidget(slider, row_index, 1, 1, 1)
            content_layout.addWidget(value_label, row_index, 2, 1, 1)

            content_layout.addWidget(desc_label, row_index + 1, 0, 1, 3)

        # Top description under header
        top_desc = section_subtitle("Configure detection sensitivity and monitoring parameters.")
        content_layout.addWidget(top_desc, 0, 0, 1, 3)

        # Row start offset (we add 2 rows per slider for title+slider+value and description)
        row = 1

        # YOLO Confidence
        self.horizontalSlider = QSlider(Qt.Horizontal)
        configure_slider(self.horizontalSlider)
        self.SliderLabelRisk1 = QLabel("80%")
        add_slider_row(
            row,
            "YOLO Confidence",
            "Adjust the detection confidence threshold for YOLO object detection.",
            self.horizontalSlider,
            self.SliderLabelRisk1,
        )
        row += 2

        # OCR Confidence
        self.horizontalSlider_7 = QSlider(Qt.Horizontal)
        configure_slider(self.horizontalSlider_7)
        self.SliderLabelRisk2 = QLabel("80%")
        add_slider_row(
            row,
            "OCR Confidence",
            "Adjust the detection confidence threshold for OCR keyword recognition.",
            self.horizontalSlider_7,
            self.SliderLabelRisk2,
        )
        row += 2

        # YOLO Interval
        self.horizontalSlider_3 = QSlider(Qt.Horizontal)
        configure_slider(self.horizontalSlider_3)
        self.SliderLabelYOLOInterval = QLabel("0.5s")
        add_slider_row(
            row,
            "YOLO Scan Interval",
            "Control how frequently YOLO scans run. Lower values scan more often.",
            self.horizontalSlider_3,
            self.SliderLabelYOLOInterval,
        )
        row += 2

        # OCR Interval
        self.horizontalSlider_4 = QSlider(Qt.Horizontal)
        configure_slider(self.horizontalSlider_4)
        self.SliderLabelOCRInterval = QLabel("3s")
        add_slider_row(
            row,
            "OCR Scan Interval",
            "Control how frequently OCR checks run. Lower values scan more often.",
            self.horizontalSlider_4,
            self.SliderLabelOCRInterval,
        )
        row += 2

        # Section: Data Management
        data_hdr = section_header("Data Management")
        data_sub = section_subtitle("Configure data retention and risk assessment parameters.")
        content_layout.addWidget(data_hdr, row, 0, 1, 3)
        row += 1
        content_layout.addWidget(data_sub, row, 0, 1, 3)
        row += 1

        # Data Retention
        self.horizontalSlider_5 = QSlider(Qt.Horizontal)
        configure_slider(self.horizontalSlider_5)
        self.SliderLabelData1 = QLabel("30 days")
        add_slider_row(
            row,
            "Data Retention Period",
            "Adjust how long to keep detection logs before automatic deletion.",
            self.horizontalSlider_5,
            self.SliderLabelData1,
        )
        row += 2

        # High Risk Threshold
        self.horizontalSlider_6 = QSlider(Qt.Horizontal)
        configure_slider(self.horizontalSlider_6)
        self.SliderLabelData2 = QLabel("3 detections")
        add_slider_row(
            row,
            "High-Risk User Threshold",
            "Number of detections before a user is flagged as high risk. Lower values means stricter monitoring.",
            self.horizontalSlider_6,
            self.SliderLabelData2,
        )

        self.gridLayout_2.addWidget(content_frame, 0, 0)


        # ---------------- FOOTER BUTTONS ----------------
        self.frame_10 = QtWidgets.QFrame(self.centralwidget)
        self.frame_10.setFrameShape(QtWidgets.QFrame.StyledPanel)
        self.frame_10.setFrameShadow(QtWidgets.QFrame.Raised)
        self.frame_10.setObjectName("frame_10")

        self.horizontalLayout_7 = QtWidgets.QHBoxLayout(self.frame_10)
        self.horizontalLayout_7.setObjectName("horizontalLayout_7")

        spacer = QtWidgets.QSpacerItem(40, 20, QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Minimum)
        self.horizontalLayout_7.addItem(spacer)

        # 🔘 Reset Defaults Button
        self.btnResetDefaults = QtWidgets.QPushButton(self.frame_10)
        self.btnResetDefaults.setMaximumSize(QtCore.QSize(250, 250))
        self.btnResetDefaults.setStyleSheet("background-color: rgb(193, 193, 193);")
        self.btnResetDefaults.setObjectName("btnResetDefaults")
        self.horizontalLayout_7.addWidget(self.btnResetDefaults)

        # 💾 Save Changes Button
        self.btnSaveChanges = QtWidgets.QPushButton(self.frame_10)
        self.btnSaveChanges.setMaximumSize(QtCore.QSize(250, 250))
        self.btnSaveChanges.setStyleSheet("background-color: rgb(141, 199, 141); font-weight: bold;")
        self.btnSaveChanges.setObjectName("btnSaveChanges")
        self.horizontalLayout_7.addWidget(self.btnSaveChanges)

        self.gridLayout_4.addWidget(self.scrollArea, 1, 0, 1, 1)
        self.gridLayout_4.addWidget(self.frame_10, 2, 0, 1, 1)

        self.retranslateUi(MainWindow)
        QtCore.QMetaObject.connectSlotsByName(MainWindow)

    def retranslateUi(self, MainWindow):
        _translate = QtCore.QCoreApplication.translate
        MainWindow.setWindowTitle(_translate("MainWindow", "Settings"))
        self.label_57.setText(_translate("MainWindow", "Settings"))
        self.label_56.setText(_translate("MainWindow", "Last Updated:"))
        self.btnResetDefaults.setText(_translate("MainWindow", "Reset Defaults"))
        self.btnSaveChanges.setText(_translate("MainWindow", "Save Changes"))



import datetime
from PyQt5 import QtWidgets
try:
    import sip
except Exception:
    sip = None
from backend.api_client.backend_settings import SettingsBackend


class SettingsPageLogic:
    MAPPINGS = {
        "yolo_confidence": {1: 0.60, 2: 0.70, 3: 0.80, 4: 0.90, 5: 0.95},
        "ocr_confidence": {1: 0.60, 2: 0.70, 3: 0.80, 4: 0.90, 5: 0.95},
        "yolo_interval_s": {1: 1.0, 2: 0.8, 3: 0.5, 4: 0.3, 5: 0.1},
        "ocr_interval_s": {1: 5, 2: 4, 3: 3, 4: 2, 5: 1},
        "data_retention_days": {1: 7, 2: 14, 3: 30, 4: 60, 5: 90},
        "high_risk_threshold": {1: 5, 2: 4, 3: 3, 4: 2, 5: 1},
    }

    DEFAULT_SLIDER_VALUES = {
        "yolo_confidence": 3,
        "ocr_confidence": 3,
        "yolo_interval_s": 3,
        "ocr_interval_s": 3,
        "data_retention_days": 3,
        "high_risk_threshold": 3,
    }

    def _map_slider_value(self, key, slider_value):
        """Clamp slider values and return their mapped config."""
        mapping = self.MAPPINGS[key]
        min_key = min(mapping.keys())
        max_key = max(mapping.keys())
        # Ensure slider_value is within valid range (1-5)
        if slider_value < min_key or slider_value > max_key:
            print(f"[WARNING] Slider value {slider_value} out of range for {key}, clamping to [{min_key}, {max_key}]")
        normalized = max(min(slider_value, max_key), min_key)
        return mapping[normalized]

    def __init__(self, ui_class, MainWindow):
        self.ui = ui_class
        self.MainWindow = MainWindow
        self.settings = {}
        self._alive = True
        try:
            self.MainWindow.destroyed.connect(self._on_widget_destroyed)
        except Exception:
            pass

        # 🔹 Initial async load
        QTimer.singleShot(0,lambda:asyncio.create_task(self._load_settings_from_api_async()))

        self._initialize_ui_from_settings()
        self._connect_signals()
        self._update_timestamp_label()

    # ------------------------------------------------------------
    # 1️⃣ API Communication (Async)
    # ------------------------------------------------------------
    async def _load_settings_from_api_async(self):
        """Load settings from FastAPI."""
        try:
            data = await SettingsBackend.fetch_all_settings()
            print("✅ Settings loaded from API.")

            self.settings = {
                item["setting_key"].lower(): float(item["setting_value"])
                for item in data
            }

            # You can apply loaded values to sliders here if needed
            if self._ui_safe():
                self._initialize_ui_from_settings()

        except Exception as e:
            print(f"⚠️ Failed to load from API: {e}")
            self._show_popup("Error", f"Could not load settings:\n{e}", error=True)

    async def _save_settings_async(self):
        """Triggered when admin clicks 'Save Changes'."""
        try:
            if not self._ui_safe():
                return
            payload = {
                "YOLO_SENSITIVITY_THRESHOLD": self._map_slider_value("yolo_confidence", self.ui.horizontalSlider.value()),
                "OCR_SENSITIVITY_THRESHOLD": self._map_slider_value("ocr_confidence", self.ui.horizontalSlider_7.value()),
                "YOLO_SCAN_INTERVAL": self._map_slider_value("yolo_interval_s", self.ui.horizontalSlider_3.value()),
                "OCR_SCAN_INTERVAL": self._map_slider_value("ocr_interval_s", self.ui.horizontalSlider_4.value()),
                "DATA_RETENTION_PERIOD_DAYS": self._map_slider_value("data_retention_days", self.ui.horizontalSlider_5.value()),
                "HIGH_RISK_THRESHOLD": self._map_slider_value("high_risk_threshold", self.ui.horizontalSlider_6.value()),
            }

            await SettingsBackend.update_bulk_settings(payload)
            self._show_popup("Settings Saved", "✅ System settings updated successfully.")
            self._update_timestamp_label()

        except Exception as e:
            self._show_popup("Error", f"❌ Failed to save settings:\n{e}", error=True)

    async def _reset_defaults_async(self):
        """Triggered when admin clicks 'Reset Defaults'."""
        try:
            await SettingsBackend.reset_to_defaults()
            if self._ui_safe():
                self._initialize_ui_from_settings()
            self._show_popup("Defaults Restored", "✅ Settings reset to factory defaults.")
            self._update_timestamp_label()
        except Exception as e:
            self._show_popup("Error", f"❌ Failed to reset defaults:\n{e}", error=True)

    # ------------------------------------------------------------
    # 2️⃣ Connect Buttons → Async Tasks
    # ------------------------------------------------------------
    def _connect_signals(self):
        """Connects sliders + buttons."""
        self.ui.horizontalSlider.valueChanged.connect(self._update_yolo_conf_label)
        self.ui.horizontalSlider_7.valueChanged.connect(self._update_ocr_conf_label)
        self.ui.horizontalSlider_3.valueChanged.connect(self._update_yolo_interval_label)
        self.ui.horizontalSlider_4.valueChanged.connect(self._update_ocr_interval_label)
        self.ui.horizontalSlider_5.valueChanged.connect(self._update_data_retention_label)
        self.ui.horizontalSlider_6.valueChanged.connect(self._update_risk_threshold_label)

        # 🔹 Convert buttons to async calls
        self.ui.btnResetDefaults.clicked.connect(lambda: asyncio.create_task(self._reset_defaults_async()))
        self.ui.btnSaveChanges.clicked.connect(lambda: asyncio.create_task(self._save_settings_async()))

    # ------------------------------------------------------------
    # 3️⃣ UI Initialization
    # ------------------------------------------------------------
    def _initialize_ui_from_settings(self):
        """Set slider defaults and update labels."""
        if not self._ui_safe():
            return
        self.ui.horizontalSlider.setValue(self.DEFAULT_SLIDER_VALUES["yolo_confidence"])
        self.ui.horizontalSlider_7.setValue(self.DEFAULT_SLIDER_VALUES["ocr_confidence"])
        self.ui.horizontalSlider_3.setValue(self.DEFAULT_SLIDER_VALUES["yolo_interval_s"])
        self.ui.horizontalSlider_4.setValue(self.DEFAULT_SLIDER_VALUES["ocr_interval_s"])
        self.ui.horizontalSlider_5.setValue(self.DEFAULT_SLIDER_VALUES["data_retention_days"])
        self.ui.horizontalSlider_6.setValue(self.DEFAULT_SLIDER_VALUES["high_risk_threshold"])
        self._update_all_labels()

    def _update_all_labels(self):
        if not self._ui_safe():
            return
        self._update_yolo_conf_label(self.ui.horizontalSlider.value())
        self._update_ocr_conf_label(self.ui.horizontalSlider_7.value())
        self._update_yolo_interval_label(self.ui.horizontalSlider_3.value())
        self._update_ocr_interval_label(self.ui.horizontalSlider_4.value())
        self._update_data_retention_label(self.ui.horizontalSlider_5.value())
        self._update_risk_threshold_label(self.ui.horizontalSlider_6.value())

    # ------------------------------------------------------------
    # 4️⃣ Label Updates
    # ------------------------------------------------------------
    def _update_yolo_conf_label(self, value):
        confidence = self._map_slider_value("yolo_confidence", value)
        self.ui.SliderLabelRisk1.setText(f"{confidence*100:.0f}%")

    def _update_ocr_conf_label(self, value):
        confidence = self._map_slider_value("ocr_confidence", value)
        self.ui.SliderLabelRisk2.setText(f"{confidence*100:.0f}%")

    def _update_yolo_interval_label(self, value):
        interval = self._map_slider_value("yolo_interval_s", value)
        self.ui.SliderLabelYOLOInterval.setText(f"{interval:.1f}s")

    def _update_ocr_interval_label(self, value):
        interval = self._map_slider_value("ocr_interval_s", value)
        self.ui.SliderLabelOCRInterval.setText(f"{interval}s")

    def _update_data_retention_label(self, value):
        days = self._map_slider_value("data_retention_days", value)
        self.ui.SliderLabelData1.setText(f"{days} days")

    def _update_risk_threshold_label(self, value):
        count = self._map_slider_value("high_risk_threshold", value)
        self.ui.SliderLabelData2.setText(f"{count} detection{'s' if count > 1 else ''}")

    # ------------------------------------------------------------
    # 5️⃣ Misc Helpers
    # ------------------------------------------------------------
    def _show_popup(self, title, message, error=False):
        msg = QtWidgets.QMessageBox()
        msg.setWindowTitle(title)
        msg.setText(message)
        msg.setIcon(QtWidgets.QMessageBox.Critical if error else QtWidgets.QMessageBox.Information)
        msg.exec_()

    def _update_timestamp_label(self):
        current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.ui.label_56.setText(f"Last Updated: {current_time}")

    def _on_widget_destroyed(self, *args):
        self._alive = False

    def _ui_safe(self):
        try:
            if not self._alive:
                return False
            objs = [
                getattr(self.ui, "horizontalSlider", None),
                getattr(self.ui, "horizontalSlider_7", None),
                getattr(self.ui, "horizontalSlider_3", None),
                getattr(self.ui, "horizontalSlider_4", None),
                getattr(self.ui, "horizontalSlider_5", None),
                getattr(self.ui, "horizontalSlider_6", None),
            ]
            for obj in objs:
                if obj is None:
                    return False
                if sip and hasattr(sip, "isdeleted"):
                    if sip.isdeleted(obj):
                        return False
            return True
        except Exception:
            return False
