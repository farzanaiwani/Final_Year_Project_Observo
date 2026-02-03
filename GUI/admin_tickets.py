import sys
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTableView,
    QHeaderView, QPushButton, QMenu, QSplitter, QTextEdit, QLineEdit,
    QGroupBox, QFormLayout, QSizePolicy, QScrollArea, QMainWindow
)
from PyQt5.QtCore import Qt, QTimer, QDateTime, QUrl
from PyQt5.QtGui import QFont, QDesktopServices, QTextOption
from backend.api_client.backend_tickets import TicketsBackend
from backend.models import TicketTableModel
import asyncio
from backend.schema import TicketType, TicketStatus

APP_FONT = "MS Shell Dlg 2"
COLOR_PRIMARY = "#007bff"
COLOR_TEXT_SOFT = "#6c757d"


# =========================================================================
# 1. UI CLASS (Ui_TicketsPage)
# =========================================================================
class Ui_TicketsPage(object):
    def setupUi(self, page_widget):
        self.main_layout = QVBoxLayout(page_widget)
        self.main_layout.setContentsMargins(30, 20, 30, 20)
        self.main_layout.setSpacing(10)

        # --- 1. Header Section ---
        header_layout = QHBoxLayout()
        self.title_label = QLabel("Tickets")
        self.title_label.setFont(QFont(APP_FONT, 28, QFont.Bold))
        self.title_label.setStyleSheet("color: #1a1a1a;")

        self.last_updated_label = QLabel("Last updated: --")
        self.last_updated_label.setFont(QFont(APP_FONT, 10))
        self.last_updated_label.setStyleSheet(f"color: {COLOR_TEXT_SOFT};")

        header_layout.addWidget(self.title_label, alignment=Qt.AlignLeft)
        header_layout.addStretch()
        header_layout.addWidget(self.last_updated_label, alignment=Qt.AlignRight)
        self.main_layout.addLayout(header_layout)

        # --- 2. Content Splitter (Table + Detail Panel) ---
        self.content_splitter = QSplitter(Qt.Horizontal)

        # LEFT: Ticket Table (QTableView using model)
        self.ticket_view = QTableView()
        self.ticket_view.setObjectName("ticketView")
        self.ticket_view.setSelectionBehavior(QTableView.SelectRows)
        self.ticket_view.setSelectionMode(QTableView.SingleSelection)
        self.ticket_view.setEditTriggers(QTableView.NoEditTriggers)
        self.ticket_view.setContextMenuPolicy(Qt.CustomContextMenu)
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

        # A. Incident Summary
        self.summary_group = QGroupBox("Incident Summary (Log Details)")
        self.summary_group.setFont(QFont(APP_FONT, 10, QFont.Bold))
        self.summary_form = QFormLayout(self.summary_group)

        self.lbl_log_id = QLabel("N/A")
        self.lbl_file_name = QLabel("N/A")
        self.lbl_destination = QLabel("N/A")
        self.lbl_sensitive_data = QLabel("N/A")
        for w in (self.lbl_log_id, self.lbl_file_name, self.lbl_destination, self.lbl_sensitive_data):
            w.setWordWrap(True)

        self.lbl_webcam_frame = QLabel("<a href=''>Click to view Frame</a>")
        self.lbl_webcam_frame.setOpenExternalLinks(True)

        self.summary_form.addRow("Log ID:", self.lbl_log_id)
        self.summary_form.addRow("File Name:", self.lbl_file_name)
        self.summary_form.addRow("Destination:", self.lbl_destination)
        self.summary_form.addRow("Data Snippet:", self.lbl_sensitive_data)
        self.summary_form.addRow("Webcam Frame:", self.lbl_webcam_frame)

        # B. User Report
        self.user_report = QTextEdit()
        self.user_report.setReadOnly(True)
        self.user_report.setPlaceholderText("User's description/reason for report.")
        self.user_report.setMinimumHeight(50)
        self.user_report.setLineWrapMode(QTextEdit.WidgetWidth)
        self.user_report.setWordWrapMode(QTextOption.WordWrap)

        # C. Conversation History
        self.conversation_history = QTextEdit()
        self.conversation_history.setReadOnly(True)
        self.conversation_history.setPlaceholderText("Conversation history...")
        self.conversation_history.setMinimumHeight(150)
        self.conversation_history.setLineWrapMode(QTextEdit.WidgetWidth)
        self.conversation_history.setWordWrapMode(QTextOption.WordWrap)

        # D. Admin Reply
        self.reply_input = QLineEdit()
        self.reply_input.setPlaceholderText("Type admin response here...")
        self.reply_input.setEnabled(False)

        self.reply_button = QPushButton("Send Response")
        self.reply_button.setStyleSheet(f"background-color: {COLOR_PRIMARY}; color: white; padding: 5px; border-radius: 4px;")
        self.reply_button.setEnabled(False)

        # Assemble Detail Layout
        self.detail_layout.addWidget(self.summary_group)
        self.detail_layout.addWidget(QLabel("User Report:"))
        self.detail_layout.addWidget(self.user_report)
        self.detail_layout.addWidget(QLabel("Conversation Thread:"))
        self.detail_layout.addWidget(self.conversation_history)
        self.detail_layout.addWidget(self.reply_input)
        self.detail_layout.addWidget(self.reply_button)
        self.detail_layout.addStretch(1)

        self.detail_scroll_area.setWidget(self.detail_content_widget)
        self.content_splitter.addWidget(self.detail_scroll_area)
        self.content_splitter.setSizes([600, 400])
        self.main_layout.addWidget(self.content_splitter, 1)


# =========================================================================
# 2. LOGIC CLASS (TicketsLogic)
class TicketsLogic:
    ADMIN_AUTHOR = "Admin Analyst"

    def __init__(self, ui_class, page_widget):
        self.ui = ui_class
        self.page_widget = page_widget
        self.CURRENT_SELECTED_INCIDENT_ID = None

        # Model setup
        self.model = TicketTableModel([])
        self.ui.ticket_view.setModel(self.model)

        # ✅ Cannot use await inside __init__, so wrap it in a task instead
        QTimer.singleShot(0,lambda:asyncio.create_task(self._refresh_tickets_async()))

        self._connect_signals()

        # Auto refresh every 5 minutes
        self.timer = QTimer(self.page_widget)
        self.timer.timeout.connect(lambda: asyncio.create_task(self._refresh_tickets_async()))
        self.timer.start(300000)

    # ----------------------------------------------------
    # SIGNAL CONNECTIONS
    # ----------------------------------------------------
    def _connect_signals(self):
        self.ui.ticket_view.customContextMenuRequested.connect(self._show_context_menu)
        self.ui.ticket_view.selectionModel().selectionChanged.connect(
            lambda: asyncio.create_task(self._show_details_panel_async())
        )
        self.ui.reply_button.clicked.connect(
            lambda: asyncio.create_task(self._send_admin_response_async())
        )

    # ----------------------------------------------------
    # FETCH & DISPLAY
    # ----------------------------------------------------
    async def _refresh_tickets_async(self):
        """Fetch tickets from API and update model."""
        try:
            tickets = await TicketsBackend.fetch_all_tickets()

            # Robust handling if client returns a dict wrapper (on error)
            if isinstance(tickets, dict) and "results" in tickets:
                tickets = tickets.get("results", [])

            normalized = []
            for t in tickets or []:
                # Map backend keys to table model expectations
                if "ticket_id" in t and "id" not in t:
                    t["id"] = t.get("ticket_id")
                if "ticket_type" in t and "type" not in t:
                    t["type"] = t.get("ticket_type")

                # Convert strings to enums when possible
                ttype = t.get("type")
                if isinstance(ttype, str):
                    try:
                        t["type"] = TicketType(ttype)
                    except ValueError:
                        pass

                tstatus = t.get("status")
                if isinstance(tstatus, str):
                    try:
                        t["status"] = TicketStatus(tstatus)
                    except ValueError:
                        pass

                normalized.append(t)

            self.model.update_data(normalized)
            self.update_timestamp()
        except Exception as e:
            print(f"[ERROR] Failed to refresh tickets: {e}")
            self.ui.last_updated_label.setText("Last updated: ERROR")

    # ----------------------------------------------------
    # DETAILS PANEL
    # ----------------------------------------------------
    async def _show_details_panel_async(self):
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
        self.CURRENT_SELECTED_INCIDENT_ID = ticket_id

        try:
            # Fetch full details + conversation via client helper
            data = await TicketsBackend.fetch_ticket_conversation(ticket_id)
            self._populate_details_panel(data)
        except Exception as e:
            print(f"[ERROR] Fetching ticket conversation: {e}")

    # ----------------------------------------------------
    # CONTEXT MENU FOR STATUS UPDATE
    # ----------------------------------------------------
    def _show_context_menu(self, pos):
        index = self.ui.ticket_view.indexAt(pos)
        if not index.isValid():
            return

        menu = QMenu(self.ui.ticket_view)
        actions = {
            "Open": TicketStatus.OPEN,
            "In Progress": TicketStatus.IN_PROGRESS,
            "Resolve: Confirmed Violation": TicketStatus.RESOLVED_CONFIRMED_VIOLATION,
            "Resolve: False Positive": TicketStatus.RESOLVED_FALSE_POSITIVE,
            "User Withdrew": TicketStatus.USER_WITHDREW,
            "Non-Actionable": TicketStatus.NON_ACTIONABLE,
            "Duplicate": TicketStatus.DUPLICATE,
        }
        acts = {menu.addAction(label): status for label, status in actions.items()}
        chosen = menu.exec_(self.ui.ticket_view.viewport().mapToGlobal(pos))
        if chosen and chosen in acts:
            asyncio.create_task(self._apply_status_update_async(acts[chosen]))

    async def _apply_status_update_async(self, new_status: TicketStatus):
        """Update selected ticket(s) to a new status."""
        rows = [idx.row() for idx in self.ui.ticket_view.selectionModel().selectedRows()]
        ids = []
        for r in rows:
            payload = self.model.row_payload(r)
            if payload:
                ids.append(payload.get("id"))
        if not ids:
            return

        try:
            for tid in ids:
                await TicketsBackend.update_ticket_status(tid, new_status.name)
                self.model.update_row_status_by_id(tid, new_status)
        except Exception as e:
            print(f"[ERROR] Updating ticket status: {e}")

    # ----------------------------------------------------
    # ADMIN REPLY
    # ----------------------------------------------------
    async def _send_admin_response_async(self):
        incident_id = self.CURRENT_SELECTED_INCIDENT_ID
        message = self.ui.reply_input.text().strip()
        if not incident_id or not message:
            return
        try:
            await TicketsBackend.send_admin_reply(incident_id, self.ADMIN_AUTHOR, message)
            await self._show_details_panel_async()  # refresh details
            self.ui.reply_input.clear()
            self.ui.reply_input.setFocus()
        except Exception as e:
            print(f"[ERROR] Sending admin response: {e}")

    # ----------------------------------------------------
    # UI HELPERS (no async)
    # ----------------------------------------------------
    def _reset_details_panel(self):
        for lbl in [self.ui.lbl_log_id, self.ui.lbl_file_name, self.ui.lbl_destination,
                    self.ui.lbl_sensitive_data, self.ui.lbl_webcam_frame]:
            lbl.setText("N/A" if lbl is not self.ui.lbl_webcam_frame else "<a href=''>Click to view Frame</a>")
        self.ui.user_report.setText("")
        self.ui.conversation_history.setText("Select an incident to view details.")
        self.ui.reply_input.setEnabled(False)
        self.ui.reply_button.setEnabled(False)

    def _populate_details_panel(self, data):
        details = data.get("log_details", {})
        self.ui.lbl_log_id.setText(str(details.get("log_id", "N/A")))
        self.ui.lbl_file_name.setText(details.get("file_name", "N/A"))
        self.ui.lbl_destination.setText(details.get("destination", "N/A"))
        self.ui.lbl_sensitive_data.setText(details.get("sensitive_data", "N/A"))

        # Populate user report area if available
        self.ui.user_report.setText(details.get("user_description", ""))

        frame_url = details.get("webcam_frame_url")
        if frame_url:
            self.ui.lbl_webcam_frame.setText(f"<a href='{frame_url}'>View Captured Frame</a>")
            self.ui.lbl_webcam_frame.linkActivated.connect(lambda url: QDesktopServices.openUrl(QUrl(url)))
        else:
            self.ui.lbl_webcam_frame.setText("No frame captured.")

        html_lines = [
            f"<div>[{m['timestamp']}] <b>{m['author']}:</b> {m['message']}</div>"
            for m in data.get("conversation", [])
        ]
        self.ui.conversation_history.setHtml("\n".join(html_lines) if html_lines else "No conversation yet.")
        self.ui.reply_input.setEnabled(True)
        self.ui.reply_button.setEnabled(True)

    def update_timestamp(self):
        formatted_time = QDateTime.currentDateTime().toString("yyyy-MM-dd hh:mm:ss")
        self.ui.last_updated_label.setText(f"Last updated: {formatted_time}")

class TicketsPage(QWidget):
    """Container widget that integrates the UI and Logic classes."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.ui = Ui_TicketsPage()
        self.ui.setupUi(self)
        self.logic = TicketsLogic(self.ui, self)
