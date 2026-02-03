# ======================================================
# frontend/employee/employee_tickets.py
# Employee Tickets Page
# ======================================================

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTableView,
    QHeaderView, QPushButton, QSplitter, QTextEdit, QLineEdit,
    QGroupBox, QFormLayout, QSizePolicy, QScrollArea, QDialog,
    QComboBox, QDialogButtonBox, QMessageBox
)
from PyQt5.QtCore import Qt, QTimer, QDateTime, QUrl
from PyQt5.QtGui import QFont, QTextOption, QDesktopServices
from backend.api_client.backend_employee_tickets import BackendEmployeeTickets
from backend.models import TicketTableModel
import asyncio
from backend.enums import TicketType, TicketStatus
from datetime import datetime
from frontend.employee.utils.qt_safe import safe_timer_start, safe_timer_stop

APP_FONT = "MS Shell Dlg 2"
COLOR_PRIMARY = "#0078D7"
COLOR_TEXT_SOFT = "#6c757d"
COLOR_SUCCESS = "#28a745"
COLOR_WARNING = "#ffc107"
COLOR_DANGER = "#d9534f"


# ======================================================
# 1️⃣ CREATE TICKET DIALOG
# ======================================================
class CreateTicketDialog(QDialog):
    """Dialog for creating a new ticket."""
    
    def __init__(self, parent=None, detection_logs=None):
        super().__init__(parent)
        self.setWindowTitle("Create New Ticket")
        self.setMinimumSize(500, 400)
        self.detection_logs = detection_logs or []
        self.selected_log_id = None
        
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Title
        title_label = QLabel("Create New Ticket")
        title_label.setFont(QFont(APP_FONT, 16, QFont.Bold))
        title_label.setStyleSheet("color: #1a1a1a;")
        layout.addWidget(title_label)
        
        # Form
        form_layout = QFormLayout()
        form_layout.setSpacing(10)
        
        # Ticket Category
        self.category_combo = QComboBox()
        self.category_combo.addItems([
            "GENERAL",
            "ENQUIRY",
            "FALSPOSITIVE_REPORT",
            "EXCEPTION_REQUEST",
            "SUGGESTION"
        ])
        self.category_combo.setFont(QFont(APP_FONT, 10))
        form_layout.addRow("Category:", self.category_combo)
        
        # Reference Detection Log (Optional)
        self.log_combo = QComboBox()
        self.log_combo.addItem("None (No reference)", None)
        for log in self.detection_logs:
            log_text = f"Log #{log.get('log_id')} - {log.get('asset_name', 'Unknown')} ({log.get('trigger_type', 'N/A')})"
            self.log_combo.addItem(log_text, log.get('log_id'))
        self.log_combo.setFont(QFont(APP_FONT, 10))
        form_layout.addRow("Reference Detection Log:", self.log_combo)
        
        # Description
        self.description_input = QTextEdit()
        self.description_input.setPlaceholderText("Describe your issue or request (minimum 10 characters)...")
        self.description_input.setMinimumHeight(120)
        self.description_input.setFont(QFont(APP_FONT, 10))
        form_layout.addRow("Description:", self.description_input)
        
        layout.addLayout(form_layout)
        
        # Error label
        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: red;")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)
        
        # Buttons
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.button(QDialogButtonBox.Ok).setText("Create Ticket")
        button_box.button(QDialogButtonBox.Ok).setStyleSheet(
            f"background-color: {COLOR_PRIMARY}; color: white; padding: 6px 12px; border-radius: 4px;"
        )
        button_box.accepted.connect(self.validate_and_accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
    
    def validate_and_accept(self):
        """Validate inputs before accepting."""
        description = self.description_input.toPlainText().strip()
        
        if len(description) < 10:
            self.error_label.setText("Description must be at least 10 characters long.")
            return
        
        self.selected_log_id = self.log_combo.currentData()
        self.accept()
    
    def get_ticket_data(self):
        """Get ticket data from dialog."""
        category_text = self.category_combo.currentText()
        try:
            # Try to create enum from value (string enum allows this)
            ticket_type = TicketType(category_text)
        except (ValueError, KeyError) as e:
            # Fallback: try to find by value manually
            ticket_type = None
            for enum_member in TicketType:
                if enum_member.value == category_text:
                    ticket_type = enum_member
                    break
            if ticket_type is None:
                # Last resort: use general
                ticket_type = TicketType.general
        
        return {
            "ticket_type": ticket_type,
            "description": self.description_input.toPlainText().strip(),
            "related_log_id": self.selected_log_id
        }


# ======================================================
# 2️⃣ UI CLASS
# ======================================================
class Ui_EmployeeTicketsPage(object):
    def setupUi(self, page_widget):
        self.main_layout = QVBoxLayout(page_widget)
        self.main_layout.setContentsMargins(30, 20, 30, 20)
        self.main_layout.setSpacing(10)

        # --- Header Section ---
        header_layout = QHBoxLayout()
        self.title_label = QLabel("My Tickets")
        self.title_label.setFont(QFont(APP_FONT, 28, QFont.Bold))
        self.title_label.setStyleSheet("color: #1a1a1a;")

        self.last_updated_label = QLabel("Last updated: --")
        self.last_updated_label.setFont(QFont(APP_FONT, 10))
        self.last_updated_label.setStyleSheet(f"color: {COLOR_TEXT_SOFT};")

        # Create Ticket Button
        self.create_ticket_button = QPushButton("➕ Create Ticket")
        self.create_ticket_button.setFont(QFont(APP_FONT, 10, QFont.Bold))
        self.create_ticket_button.setStyleSheet(
            f"background-color: {COLOR_PRIMARY}; color: white; padding: 6px 12px; border-radius: 6px;"
        )

        header_layout.addWidget(self.title_label, alignment=Qt.AlignLeft)
        header_layout.addStretch()
        header_layout.addWidget(self.last_updated_label, alignment=Qt.AlignRight)
        header_layout.addWidget(self.create_ticket_button)
        self.main_layout.addLayout(header_layout)

        # --- Content Splitter (Table + Detail Panel) ---
        self.content_splitter = QSplitter(Qt.Horizontal)

        # LEFT: Ticket Table
        self.ticket_view = QTableView()
        self.ticket_view.setObjectName("ticketView")
        self.ticket_view.setSelectionBehavior(QTableView.SelectRows)
        self.ticket_view.setSelectionMode(QTableView.SingleSelection)
        self.ticket_view.setEditTriggers(QTableView.NoEditTriggers)
        self.ticket_view.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.content_splitter.addWidget(self.ticket_view)

        # RIGHT: Detail Panel
        self.detail_scroll_area = QScrollArea()
        self.detail_scroll_area.setFixedWidth(400)
        self.detail_scroll_area.setWidgetResizable(True)

        self.detail_content_widget = QWidget()
        self.detail_content_widget.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.MinimumExpanding)
        self.detail_layout = QVBoxLayout(self.detail_content_widget)
        self.detail_layout.setContentsMargins(10, 10, 10, 10)

        # A. Detection Log Summary (if referenced)
        self.log_summary_group = QGroupBox("Referenced Detection Log")
        self.log_summary_group.setFont(QFont(APP_FONT, 10, QFont.Bold))
        self.log_summary_form = QFormLayout(self.log_summary_group)

        self.lbl_log_id = QLabel("N/A")
        self.lbl_asset_name = QLabel("N/A")
        self.lbl_trigger_type = QLabel("N/A")
        self.lbl_severity = QLabel("N/A")
        for w in (self.lbl_log_id, self.lbl_asset_name, self.lbl_trigger_type, self.lbl_severity):
            w.setWordWrap(True)

        self.lbl_webcam_frame = QLabel("No frame available")
        self.lbl_webcam_frame.setOpenExternalLinks(True)

        self.log_summary_form.addRow("Log ID:", self.lbl_log_id)
        self.log_summary_form.addRow("Asset Name:", self.lbl_asset_name)
        self.log_summary_form.addRow("Trigger Type:", self.lbl_trigger_type)
        self.log_summary_form.addRow("Severity:", self.lbl_severity)
        self.log_summary_form.addRow("Webcam Frame:", self.lbl_webcam_frame)

        # B. Ticket Description
        self.ticket_description = QTextEdit()
        self.ticket_description.setReadOnly(True)
        self.ticket_description.setPlaceholderText("Ticket description...")
        self.ticket_description.setMinimumHeight(80)
        self.ticket_description.setLineWrapMode(QTextEdit.WidgetWidth)
        self.ticket_description.setWordWrapMode(QTextOption.WordWrap)

        # C. Conversation History
        self.conversation_history = QTextEdit()
        self.conversation_history.setReadOnly(True)
        self.conversation_history.setPlaceholderText("Conversation history...")
        self.conversation_history.setMinimumHeight(200)
        self.conversation_history.setLineWrapMode(QTextEdit.WidgetWidth)
        self.conversation_history.setWordWrapMode(QTextOption.WordWrap)

        # D. Employee Reply
        self.reply_input = QLineEdit()
        self.reply_input.setPlaceholderText("Type your reply here...")
        self.reply_input.setEnabled(False)

        self.reply_button = QPushButton("Send Reply")
        self.reply_button.setStyleSheet(
            f"background-color: {COLOR_PRIMARY}; color: white; padding: 5px; border-radius: 4px;"
        )
        self.reply_button.setEnabled(False)

        # Assemble Detail Layout
        self.detail_layout.addWidget(self.log_summary_group)
        self.detail_layout.addWidget(QLabel("Ticket Description:"))
        self.detail_layout.addWidget(self.ticket_description)
        self.detail_layout.addWidget(QLabel("Conversation Thread:"))
        self.detail_layout.addWidget(self.conversation_history)
        self.detail_layout.addWidget(self.reply_input)
        self.detail_layout.addWidget(self.reply_button)
        self.detail_layout.addStretch(1)

        self.detail_scroll_area.setWidget(self.detail_content_widget)
        self.content_splitter.addWidget(self.detail_scroll_area)
        self.content_splitter.setSizes([600, 400])
        self.main_layout.addWidget(self.content_splitter, 1)


# ======================================================
# 3️⃣ LOGIC CLASS
# ======================================================
class EmployeeTicketsLogic:
    def __init__(self, ui_class, page_widget):
        self.ui = ui_class
        self.page_widget = page_widget
        self.backend = BackendEmployeeTickets()
        self.current_selected_ticket_id = None

        # Model setup
        self.model = TicketTableModel([])
        self.ui.ticket_view.setModel(self.model)

        # Connect signals
        self._connect_signals()

        # Auto refresh every 5 minutes
        self.timer = QTimer(self.page_widget)
        self.timer.timeout.connect(
            lambda: asyncio.create_task(self._refresh_tickets_async())
        )
        safe_timer_start(self.timer, 300000, "EmployeeTickets.timer")  # 5 minutes

        # Initial load
        QTimer.singleShot(0, lambda: asyncio.create_task(self._refresh_tickets_async()))

    def _connect_signals(self):
        """Connect UI signals to handlers."""
        self.ui.create_ticket_button.clicked.connect(
            lambda: asyncio.create_task(self._show_create_ticket_dialog_async())
        )
        self.ui.ticket_view.selectionModel().selectionChanged.connect(
            lambda: asyncio.create_task(self._show_details_panel_async())
        )
        self.ui.reply_button.clicked.connect(
            lambda: asyncio.create_task(self._send_employee_reply_async())
        )

    async def _refresh_tickets_async(self):
        """Fetch tickets from API and update model."""
        try:
            response = await self.backend.get_tickets(include_closed=False)

            if response.get("status") == "success":
                tickets = response.get("tickets", [])
                
                # Normalize tickets for table model
                normalized = []
                for t in tickets:
                    # Map to table model format
                    normalized.append({
                        "id": t.get("ticket_id"),
                        "type": t.get("ticket_type", "GENERAL"),
                        "user_name": "Me",  # Employee sees their own tickets
                        "status": t.get("status", "OPEN"),
                        "created_at": t.get("created_at"),
                        "description": t.get("description", ""),
                        "related_log_id": t.get("related_log_id")
                    })

                self.model.update_data(normalized)
                self._update_timestamp()
            else:
                error_msg = response.get("message", "Failed to load tickets.")
                self.ui.last_updated_label.setText(f"Error: {error_msg}")

        except Exception as e:
            from frontend.employee.utils.logger import get_logger
            logger = get_logger(__name__)
            logger.error(f"Failed to refresh tickets: {e}", exc_info=True)
            self.ui.last_updated_label.setText("Last updated: ERROR")

    async def _show_create_ticket_dialog_async(self):
        """Show create ticket dialog."""
        try:
            # Fetch detection logs for reference
            logs_response = await self.backend.get_detection_logs_for_reference(limit=50)
            detection_logs = []
            if logs_response.get("status") == "success":
                detection_logs = logs_response.get("logs", [])

            # Show dialog
            dialog = CreateTicketDialog(parent=self.page_widget, detection_logs=detection_logs)
            if dialog.exec_() == QDialog.Accepted:
                ticket_data = dialog.get_ticket_data()
                
                # Create ticket
                create_response = await self.backend.create_ticket(
                    ticket_type=ticket_data["ticket_type"],
                    description=ticket_data["description"],
                    related_log_id=ticket_data["related_log_id"]
                )

                if create_response.get("status") == "success":
                    QMessageBox.information(
                        self.page_widget,
                        "Success",
                        f"Ticket #{create_response.get('ticket_id')} created successfully!"
                    )
                    # Refresh tickets
                    await self._refresh_tickets_async()
                else:
                    QMessageBox.critical(
                        self.page_widget,
                        "Error",
                        create_response.get("message", "Failed to create ticket.")
                    )

        except Exception as e:
            from frontend.employee.utils.logger import get_logger
            logger = get_logger(__name__)
            logger.error(f"Failed to create ticket: {e}", exc_info=True)
            error_msg = str(e)
            # Provide more specific error message
            if "ticket_type" in error_msg.lower() or "enum" in error_msg.lower():
                error_msg = "Invalid ticket type. Please select a valid category."
            elif "connection" in error_msg.lower() or "network" in error_msg.lower():
                error_msg = "Connection error. Please check your network and try again."
            else:
                error_msg = f"Failed to create ticket: {error_msg}"
            QMessageBox.critical(
                self.page_widget,
                "Error",
                error_msg
            )

    async def _show_details_panel_async(self):
        """Show ticket details in right panel."""
        sel = self.ui.ticket_view.selectionModel().selectedRows()
        if not sel:
            self._reset_details_panel()
            return

        row = sel[0].row()
        payload = self.model.row_payload(row)
        if not payload:
            self._reset_details_panel()
            return

        ticket_id = payload.get("id")
        self.current_selected_ticket_id = ticket_id

        try:
            response = await self.backend.get_ticket_details(ticket_id)

            if response.get("status") == "success":
                ticket = response.get("ticket", {})
                self._populate_details_panel(ticket)
            else:
                error_msg = response.get("message", "Failed to load ticket details.")
                QMessageBox.warning(self.page_widget, "Error", error_msg)
                self._reset_details_panel()

        except Exception as e:
            from frontend.employee.utils.logger import get_logger
            logger = get_logger(__name__)
            logger.error(f"Failed to fetch ticket details: {e}", exc_info=True)
            self._reset_details_panel()

    async def _send_employee_reply_async(self):
        """Send employee reply to ticket."""
        ticket_id = self.current_selected_ticket_id
        message = self.ui.reply_input.text().strip()

        if not ticket_id or not message:
            return

        try:
            response = await self.backend.send_reply(ticket_id, message)

            if response.get("status") == "success":
                # Refresh details panel
                await self._show_details_panel_async()
                self.ui.reply_input.clear()
                self.ui.reply_input.setFocus()
            else:
                QMessageBox.warning(
                    self.page_widget,
                    "Error",
                    response.get("message", "Failed to send reply.")
                )

        except Exception as e:
            from frontend.employee.utils.logger import get_logger
            logger = get_logger(__name__)
            logger.error(f"Failed to send ticket reply: {e}", exc_info=True)
            QMessageBox.critical(
                self.page_widget,
                "Error",
                "Failed to send reply. Please check your connection and try again."
            )

    def _reset_details_panel(self):
        """Reset detail panel to empty state."""
        self.ui.lbl_log_id.setText("N/A")
        self.ui.lbl_asset_name.setText("N/A")
        self.ui.lbl_trigger_type.setText("N/A")
        self.ui.lbl_severity.setText("N/A")
        self.ui.lbl_webcam_frame.setText("No frame available")
        self.ui.ticket_description.setText("")
        self.ui.conversation_history.setText("Select a ticket to view details.")
        self.ui.reply_input.setEnabled(False)
        self.ui.reply_button.setEnabled(False)
        self.current_selected_ticket_id = None

    def _populate_details_panel(self, ticket_data):
        """Populate detail panel with ticket data."""
        # Detection log summary (if referenced)
        detection_log = ticket_data.get("related_detection_log")
        if detection_log:
            self.ui.lbl_log_id.setText(str(detection_log.get("log_id", "N/A")))
            self.ui.lbl_asset_name.setText(detection_log.get("asset_name", "N/A"))
            self.ui.lbl_trigger_type.setText(detection_log.get("trigger_type", "N/A"))
            self.ui.lbl_severity.setText(detection_log.get("severity", "N/A"))
            
            webcam_url = detection_log.get("webcam_url")
            if webcam_url:
                self.ui.lbl_webcam_frame.setText(
                    f"<a href='{webcam_url}'>View Captured Frame</a>"
                )
                self.ui.lbl_webcam_frame.linkActivated.connect(
                    lambda url: QDesktopServices.openUrl(QUrl(url))
                )
            else:
                self.ui.lbl_webcam_frame.setText("No frame available")
            
            self.ui.log_summary_group.show()
        else:
            self.ui.log_summary_group.hide()

        # Ticket description
        self.ui.ticket_description.setText(ticket_data.get("description", ""))

        # Conversation thread
        conversation = ticket_data.get("conversation_thread", [])
        html_lines = []
        for msg in conversation:
            timestamp = msg.get("sent_at", "")
            author = msg.get("sender_name", "Unknown")
            sender_type = msg.get("sender_type", "USER")
            message = msg.get("message", "")
            
            # Format timestamp
            if timestamp:
                try:
                    dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                    ts_fmt = dt.strftime("%Y-%m-%d %H:%M")
                except:
                    ts_fmt = timestamp[:16] if len(timestamp) > 16 else timestamp
            else:
                ts_fmt = "N/A"
            
            # Color code by sender type
            color = "#0078D7" if sender_type == "ADMIN" else "#6c757d"
            html_lines.append(
                f"<div style='margin-bottom: 8px;'>"
                f"<span style='color: {color}; font-weight: bold;'>[{ts_fmt}] {author}:</span> "
                f"<span>{message}</span>"
                f"</div>"
            )
        
        self.ui.conversation_history.setHtml(
            "\n".join(html_lines) if html_lines else "No conversation yet."
        )

        # Enable reply input
        self.ui.reply_input.setEnabled(True)
        self.ui.reply_button.setEnabled(True)

    def _update_timestamp(self):
        """Update last updated timestamp."""
        formatted_time = QDateTime.currentDateTime().toString("yyyy-MM-dd hh:mm:ss")
        self.ui.last_updated_label.setText(f"Last updated: {formatted_time}")


# ======================================================
# 4️⃣ WRAPPER CLASS
# ======================================================
class EmployeeTicketsPage(QWidget):
    """Container widget that integrates the UI and Logic classes."""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.ui = Ui_EmployeeTicketsPage()
        self.ui.setupUi(self)
        self.logic = EmployeeTicketsLogic(self.ui, self)
