from PyQt5 import QtCore, QtGui, QtWidgets
from backend.models import EmployeeTableModel 
from PyQt5.QtCore import QTimer
from PyQt5.QtGui import QFont
import datetime
import asyncio
from backend.api_client.backend_high_risk_user import BackendHighRiskUserMonitoring

class HighRiskUserPage(QtWidgets.QWidget): #QWidget wrapper
    
    def __init__(self):
        super().__init__()
        
        # 1. Instantiate the UI Blueprint
        self.ui = Ui_MainWindow()
        
        # 2. Build the UI inside THIS QWidget instance
        self.ui.setupUi(self)

        # 3. FIX: Add a layout to the QWidget wrapper to manage its content
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        # Add the 'centralwidget' created by the blueprint to this wrapper's layout
        layout.addWidget(self.ui.centralwidget)
        
        # 4. Instantiate the Logic Handler, passing the UI object and THIS QWidget
        # We pass 'self' (the QWidget wrapper) to the logic class
        self.logic = HighRiskUserPageLogic(self.ui, self)

class Ui_MainWindow(object):
    def setupUi(self, MainWindow):
            
        APP_FONT = "MS Shell Dlg 2"
        
        self.centralwidget = QtWidgets.QWidget(MainWindow)
        self.centralwidget.setObjectName("centralwidget")

        self.gridLayout_4 = QtWidgets.QGridLayout(self.centralwidget)
        self.gridLayout_4.setObjectName("gridLayout_4")

        self.frame_2 = QtWidgets.QFrame(self.centralwidget)
        sizePolicy = QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        sizePolicy.setHeightForWidth(self.frame_2.sizePolicy().hasHeightForWidth())
        self.frame_2.setSizePolicy(sizePolicy)
        self.frame_2.setFrameShape(QtWidgets.QFrame.StyledPanel)
        self.frame_2.setFrameShadow(QtWidgets.QFrame.Raised)
        self.frame_2.setObjectName("frame_2")
        self.gridLayout_3 = QtWidgets.QGridLayout(self.frame_2)
        self.gridLayout_3.setObjectName("gridLayout_3")
        self.frame_3 = QtWidgets.QFrame(self.frame_2)
        self.frame_3.setStyleSheet("font: 75 11pt \"MS Shell Dlg 2\";")
        self.frame_3.setFrameShape(QtWidgets.QFrame.StyledPanel)
        self.frame_3.setFrameShadow(QtWidgets.QFrame.Raised)
        self.frame_3.setObjectName("frame_3")
        self.gridLayout_6 = QtWidgets.QGridLayout(self.frame_3)
        self.gridLayout_6.setObjectName("gridLayout_6")
        self.label_57 = QtWidgets.QLabel(self.frame_3)
        self.label_57.setObjectName("label_57")
        self.label_57.setStyleSheet("""
            color: #1a1a1a;
            font-family: "%s"; 
            font-size: 28pt; 
            font-weight: bold; 
        """ % APP_FONT)
        
        self.gridLayout_6.addWidget(self.label_57, 0, 0, 1, 1)
        self.label_56 = QtWidgets.QLabel(self.frame_3)
        self.label_56.setAlignment(QtCore.Qt.AlignRight|QtCore.Qt.AlignTrailing|QtCore.Qt.AlignVCenter)
        self.label_56.setObjectName("label_56")
        self.label_56.setFont(QtGui.QFont("MS Shell Dlg 2", 11))
        self.label_56.setStyleSheet("color: #666; padding: 4px 8px; border-radius: 4px;")
        self.gridLayout_6.addWidget(self.label_56, 0, 1, 1, 1)
        self.DescLabel = QtWidgets.QLabel(self.frame_3)
        self.DescLabel.setWordWrap(True)
        self.DescLabel.setObjectName("DescLabel")
        self.gridLayout_6.addWidget(self.DescLabel, 1, 0, 1, 2)
        self.gridLayout_3.addWidget(self.frame_3, 0, 0, 1, 1)
        self.tableView = QtWidgets.QTableView(self.frame_2)
        self.tableView.setObjectName("tableView")
        self.gridLayout_3.addWidget(self.tableView, 1, 0, 1, 1)
        self.gridLayout_4.addWidget(self.frame_2, 0, 0, 1, 1)


        self.retranslateUi(MainWindow)
        QtCore.QMetaObject.connectSlotsByName(MainWindow)

    def retranslateUi(self, MainWindow):
        _translate = QtCore.QCoreApplication.translate
        self.label_57.setText(_translate("HighRiskUserPage", "High-Risk User"))
        self.label_56.setText(_translate("HighRiskUserPage", "Last Updated : "))
        self.DescLabel.setText(_translate("HighRiskUserPage", "Displays users with a high number of detections within a specific timeframe based on admin's settings"))





class HighRiskUserPageLogic:
    def __init__(self, ui_class: QtWidgets.QWidget, page_widget: QtWidgets.QWidget):
        self.ui = ui_class
        self.page_widget = page_widget
        self.backend = BackendHighRiskUserMonitoring()
        self.data = []

        # --- Table setup ---
        self.model = EmployeeTableModel(self.data)
        self.ui.tableView.setModel(self.model)
        self.adjust_table_columns()

        # --- Add Reload button beside "Last Updated" label ---
        self.reload_button = QtWidgets.QPushButton("🔄 Reload")
        self.reload_button.setFont(QFont("MS Shell Dlg 2", 11))
        self.reload_button.setStyleSheet(
            "padding: 4px 12px; background-color: #0275d8; color: white; border-radius: 6px;"
        )
        self.reload_button.setCursor(QtCore.Qt.PointingHandCursor)

        # Insert next to label_56 (the "Last Updated" label)
        parent_layout = self.ui.label_56.parentWidget().layout()
        parent_layout.addWidget(self.reload_button)

        # Connect Reload button
        self.reload_button.clicked.connect(lambda: asyncio.create_task(self._refresh_table_async()))

        # --- Timer for auto-refresh (5 minutes) ---
        self.timer = QtCore.QTimer(self.page_widget)
        self.timer.timeout.connect(lambda: asyncio.create_task(self._refresh_table_async()))
        self.timer.start(300000)  # 5 minutes

        # --- Initial load ---
        QTimer.singleShot(0, lambda: asyncio.create_task(self._refresh_table_async()))

    # ---------------------------------------------------
    async def _refresh_table_async(self):
        """Fetch latest high-risk users from FastAPI."""
        try:
            data = await self.backend.fetch_high_risk_users(threshold=3)
            if not isinstance(data, list):
                data = data.get("results", [])
            self.data = data
            self.model.set_data(data)
            self._update_timestamp_label()
            print(f"[HighRisk] Refreshed: {len(data)} records")
        except Exception as e:
            QtWidgets.QMessageBox.critical(
                self.page_widget,
                "Connection Error",
                f"Failed to load high-risk users:\n{e}",
            )

    # ---------------------------------------------------
    def adjust_table_columns(self):
        """Adjusts column stretch/fit behavior."""
        header = self.ui.tableView.horizontalHeader()
        header.setSectionResizeMode(QtWidgets.QHeaderView.Stretch)

    # ---------------------------------------------------
    def _update_timestamp_label(self):
        current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.ui.label_56.setText(f"Last Updated: {current_time}")
