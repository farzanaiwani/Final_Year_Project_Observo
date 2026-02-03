# GUI/admin_dashboard.py
import sys
from datetime import datetime as dt
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSizePolicy, QFrame,
    QComboBox, QScrollArea, QGridLayout, QApplication, QMessageBox
)
from PyQt5.QtCore import Qt, QTimer, QDateTime
from PyQt5.QtGui import QFont
import numpy as np

import asyncio
from backend.api_client.backend_dashboard import DashboardBackend

# External deps (no seaborn)
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure


# --- CONSTANTS & STYLES ---
APP_FONT = "MS Shell Dlg 2"
COLOR_PRIMARY = "#053D7A"
COLOR_ACCENT = "#ffc107"
COLOR_TEXT_SOFT = "#6c757d"


# =========================================================================
# 0. HELPER WIDGETS (MetricCard, Charts)
# =========================================================================
class MetricCard(QFrame):
    def __init__(self, title: str, value: str = "0", color=COLOR_PRIMARY, height=140,
                 show_filter=False, show_breakdown=False, value_font_size=28, tickets_warning=False):
        super().__init__()
        self.setObjectName("metricCard")
        self.setMaximumHeight(height)
        self.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Maximum)

        self.setStyleSheet("""
            QFrame#metricCard {
                background: white;
                border: 1px solid #e6e9ef;
                border-radius: 10px;
            }
        """)

        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(18, 18, 18, 18)
        self.layout.setSpacing(6)

        # Title
        title_label = QLabel(title)
        title_label.setFont(QFont(APP_FONT, 11))
        title_label.setStyleSheet(f"color: {COLOR_TEXT_SOFT};")
        self.layout.addWidget(title_label)

        # Main number
        self.value_label = QLabel(value)
        self.value_label.setFont(QFont(APP_FONT, value_font_size, QFont.Bold))
        self.value_label.setStyleSheet(f"color: {color}; line-height: 1.2;")
        self.value_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.value_label.setWordWrap(True)
        self.layout.addWidget(self.value_label)

        # Optional filter (only total alerts)
        self.filter_combo = None
        if show_filter:
            self.filter_combo = QComboBox()
            self.filter_combo.addItems(["Today", "This Week", "This Month"])
            self.filter_combo.setCurrentText("Today")
            self.filter_combo.setFont(QFont(APP_FONT, 12))
            self.filter_combo.setStyleSheet("""
                QComboBox {
                    background: #f0f8ff;
                    border: 1px solid #dee2e6;
                    border-radius: 4px;
                    padding: 4px 10px;
                    min-width: 110px;
                }
            """)
            self.layout.addWidget(self.filter_combo)

        # Optional breakdown (OCR vs Monitored) for Total Alerts
        self.ocr_value = None
        self.monitored_value = None
        if show_breakdown:
            self.breakdown_layout = QVBoxLayout()
            self.breakdown_layout.setContentsMargins(0, 10, 0, 0)
            self.breakdown_layout.setSpacing(3)

            def add_row(label_text, ref_attr):
                row = QHBoxLayout()
                label = QLabel(label_text)
                label.setFont(QFont(APP_FONT, 11))
                label.setStyleSheet("color: #666;")
                val = QLabel("0")
                val.setFont(QFont(APP_FONT, 11, QFont.Bold))
                val.setStyleSheet("color: #333;")
                row.addWidget(label)
                row.addWidget(val)
                row.addStretch()
                setattr(self, ref_attr, val)
                self.breakdown_layout.addLayout(row)

            add_row("OCR Alerts:", "ocr_value")
            add_row("Monitored Alerts:", "monitored_value")
            self.layout.addLayout(self.breakdown_layout)

        # Optional tickets warning label (kept, but dynamic)
        self.tickets_warning_label = None
        if tickets_warning:
            self.tickets_warning_label = QLabel("")
            self.tickets_warning_label.setFont(QFont(APP_FONT, 11))
            self.layout.addWidget(self.tickets_warning_label)

        self.layout.addStretch()


class HeatmapChartCanvas(FigureCanvas):
    def __init__(self, parent=None, dpi=100):
        fig = Figure(dpi=dpi, figsize=(8, 6))  # Set a fixed figure size
        self.axes = fig.add_subplot(111)
        super().__init__(fig)
        fig.tight_layout()

        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumHeight(350)
        self.updateGeometry()

    def plot(self, data, row_labels, col_labels, title="Alert Frequency by Channel and Day"):
        self.axes.clear()
        if data is None or data.size == 0:
            self.draw()
            return

        im = self.axes.imshow(data)  # default colormap, no explicit color

        # Ticks & labels
        self.axes.set_xticks(np.arange(len(col_labels)))
        self.axes.set_yticks(np.arange(len(row_labels)))
        self.axes.set_xticklabels(col_labels, rotation=45, ha="right", fontsize=9)
        self.axes.set_yticklabels(row_labels, fontsize=9)

        self.axes.tick_params(axis='x', labelsize=9)
        self.axes.tick_params(axis='y', labelsize=9)

        # Annotations
        max_val = np.max(data) if data.size else 0
        for i in range(len(row_labels)):
            for j in range(len(col_labels)):
                val = int(data[i, j]) if data[i, j] is not None else 0
                color = "w" if (max_val and val > max_val * 0.6) else "black"
                self.axes.text(j, i, val, ha="center", va="center", color=color, fontsize=8)

        self.axes.set_title(title, fontsize=11, pad=10, loc='left')

        # Remove any existing colorbars before adding a new one
        for cbar in self.figure.get_axes():
            if cbar != self.axes:
                cbar.remove()

        self.figure.colorbar(im, ax=self.axes, label='Alert Count', shrink=0.8)
        self.figure.tight_layout()
        self.draw()


class LineChartCanvas(FigureCanvas):
    def __init__(self, parent=None, width=None, height=None, dpi=100):
        fig = Figure(dpi=dpi)
        self.axes = fig.add_subplot(111)
        super().__init__(fig)
        fig.tight_layout()

        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumHeight(150)
        self.updateGeometry()

    def plot(self, labels, values, title=""):
        self.axes.clear()
        if labels and values:
            self.axes.plot(labels, values, marker='o')  # no explicit color
        self.axes.set_title(title, fontsize=9, pad=10)
        self.axes.tick_params(axis='x', rotation=30, labelsize=7)
        self.axes.tick_params(axis='y', labelsize=7)
        self.axes.grid(True, linestyle='--', alpha=0.6)
        self.figure.tight_layout()
        self.draw()


# =========================================================================
# 1. UI CLASS (Ui_DashboardPage) - Keep ALL elements, kill mocks
# =========================================================================
class Ui_DashboardPage(object):
    def setupUi(self, page_widget):
        self.main_layout = QVBoxLayout(page_widget)
        self.main_layout.setContentsMargins(30, 20, 30, 20)
        self.main_layout.setSpacing(25)

        # Header
        header_layout = QHBoxLayout()
        self.title_label = QLabel("Dashboard")
        self.title_label.setFont(QFont(APP_FONT, 28, QFont.Bold))
        self.title_label.setStyleSheet("color: #1a1a1a;")

        self.last_updated_label = QLabel(f"Last updated: {dt.now().strftime('%Y-%m-%d %H:%M:%S')}")
        self.last_updated_label.setFont(QFont("MS Shell Dlg 2", 11))
        self.last_updated_label.setStyleSheet("color: #666; padding: 4px 8px; border-radius: 4px;")

        header_layout.addWidget(self.title_label, alignment=Qt.AlignLeft)
        header_layout.addStretch()
        header_layout.addWidget(self.last_updated_label, alignment=Qt.AlignRight)
        self.main_layout.addLayout(header_layout)

        # Top Metrics Grid
        self.metrics_grid = QGridLayout()
        self.metrics_grid.setSpacing(15)

        # A. Total Alerts (with filter + breakdown)
        self.total_alerts_card = MetricCard(
            "Total Alerts Triggered", "0",
            color=COLOR_PRIMARY,
            height=300,
            show_filter=True,
            show_breakdown=True
        )
        self.metrics_grid.addWidget(self.total_alerts_card, 0, 0, 2, 1)

        # B. Simple Metrics (kept; values start empty/zero)
        simple_metrics_titles = [
            "Application in Monitoring",
            "Document in Monitoring",
            "Users in Monitoring",
            "Tickets Open"
        ]
        self.simple_cards = []
        for i, title in enumerate(simple_metrics_titles):
            font_size = 28 if title != "Tickets Open" else 16
            card = MetricCard(
                title,
                "0" if title != "Tickets Open" else "0 Total",
                color=COLOR_PRIMARY,
                height=150,
                show_filter=False,
                show_breakdown=False,
                value_font_size=font_size,
                tickets_warning=(title == "Tickets Open")
            )
            # Keep the warning label element, but empty; will set via logic.
            if title == "Tickets Open" and card.tickets_warning_label:
                card.tickets_warning_label.setText("")
            row = i // 2
            col = (i % 2) + 1
            self.metrics_grid.addWidget(card, row, col)
            self.simple_cards.append(card)

        self.main_layout.addLayout(self.metrics_grid)

        # Body: Left lists + Right charts
        self.body_layout = QHBoxLayout()
        self.body_layout.setSpacing(30)
        self.main_layout.addLayout(self.body_layout, 2)

        # Left: 4 list cards (kept), start empty
        self.list_container = QWidget()
        self.list_container.setMaximumWidth(400)
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(20)

        list_cards_data = [
            ("Top 5 Users by Alert Count", []),
            ("Top 5 Monitored App/Doc", []),
            ("Top 5 OCR Keywords Triggered", []),
            ("Top 5 OCR False Positives", [])
        ]

        # store references to list content labels for updates
        self._list_content_labels = []

        for title, items in list_cards_data:
            list_card_frame = QFrame()
            list_card_frame.setObjectName("listCard")
            list_card_frame.setStyleSheet(
                "QFrame#listCard { background: #f8f9fa; border: none; border-radius: 8px; padding: 10px; }"
            )
            list_card_frame.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Maximum)

            card_layout = QVBoxLayout(list_card_frame)
            card_layout.setContentsMargins(8, 8, 8, 8)
            card_layout.setSpacing(4)

            title_label = QLabel(title)
            title_label.setFont(QFont(APP_FONT, 10, QFont.Bold))
            title_label.setStyleSheet("color: #1a1a1a; margin-bottom: 4px;")
            card_layout.addWidget(title_label)

            list_content = QLabel("\n".join(items))
            list_content.setFont(QFont(APP_FONT, 9))
            list_content.setStyleSheet("color: #333333; line-height: 1.4;")
            list_content.setAlignment(Qt.AlignTop | Qt.AlignLeft)
            card_layout.addWidget(list_content, 1)

            self._list_content_labels.append(list_content)
            self.list_layout.addWidget(list_card_frame)

        self.list_layout.addStretch()
        self.body_layout.addWidget(self.list_container, 1)

        # Right: Heatmap + Line chart (kept)
        self.charts_container = QFrame()
        self.charts_container.setStyleSheet("QFrame { background: white; border: 1px; border-radius: 10px; padding: 8px; }")

        self.charts_layout = QVBoxLayout(self.charts_container)
        self.charts_layout.setSpacing(5)

        heatmap_header = QLabel("Alert Frequency by Channel and Day")
        heatmap_header.setFont(QFont(APP_FONT, 11, QFont.Bold))
        self.charts_layout.addWidget(heatmap_header)
        self.heatmap_canvas = HeatmapChartCanvas()
        self.charts_layout.addWidget(self.heatmap_canvas, 1)

        trend_header = QLabel("Monthly Alerts Trend (Last 6 Months)")
        trend_header.setFont(QFont(APP_FONT, 11, QFont.Bold))
        self.charts_layout.addWidget(trend_header)
        self.monthly_chart_canvas = LineChartCanvas()
        self.charts_layout.addWidget(self.monthly_chart_canvas, 1)

        self.body_layout.addWidget(self.charts_container, 3)
        self.main_layout.addStretch(1)


# =========================================================================
# 2. LOGIC CLASS (DashboardLogic)
# =========================================================================
class DashboardLogic:
    def __init__(self, ui_class, page_widget):
        self.ui = ui_class
        self.page_widget = page_widget
        self.current_period = "today"

        if self.ui.total_alerts_card and self.ui.total_alerts_card.filter_combo:
            self.ui.total_alerts_card.filter_combo.currentTextChanged.connect(self._on_filter_changed)

        # scheduled after Qt event loop starts
        QTimer.singleShot(0, lambda: asyncio.create_task(self.refresh_dashboard_async(self.current_period)))

        # auto-refresh every 5 min
        self.timer = QTimer(self.page_widget)
        self.timer.timeout.connect(lambda: asyncio.create_task(self.refresh_dashboard_async(self.current_period)))
        self.timer.start(300000)

    async def refresh_dashboard_async(self, period: str = "today"):
        """Fetch live dashboard data from FastAPI and render on UI."""
        try:
            data = await DashboardBackend.fetch_dashboard_data(period.lower())
        except Exception as e:
            QMessageBox.warning(self.page_widget, "Dashboard Error", f"Unable to reach backend:\n{e}")
            return

        if not data:
            # reset to zeros/empty if nothing
            self._render_zero_state()
            return

        try:
            # 1) Totals + breakdown
            total_alerts = int(data.get("total_alerts", 0) or 0)
            ocr_alerts = int(data.get("alert_breakdown", {}).get("ocr_alerts", 0) or 0)
            monitoring_alerts = int(data.get("alert_breakdown", {}).get("monitoring_alerts", 0) or 0)

            card = self.ui.total_alerts_card
            card.value_label.setText(str(total_alerts))
            if getattr(card, "ocr_value", None):
                card.ocr_value.setText(str(ocr_alerts))
            if getattr(card, "monitored_value", None):
                card.monitored_value.setText(str(monitoring_alerts))

            # 2) Small metric cards (in order kept)
            sc = getattr(self.ui, "simple_cards", [])
            if len(sc) >= 4:
                sc[0].value_label.setText(f"{data.get('apps_in_monitoring', 0)}/{data.get('total_apps', 0)}")
                sc[1].value_label.setText(f"{data.get('docs_in_monitoring', 0)}/{data.get('total_docs', 0)}")
                sc[2].value_label.setText(f"{data.get('users_in_monitoring', 0)}/{data.get('total_users', 0)}")
                sc[3].value_label.setText(f"{data.get('tickets_open', 0)} Total")

                # Tickets warning (kept element, dynamic text)
                warn = int(data.get("tickets_open_4h_plus", 0) or 0)
                if sc[3].tickets_warning_label is not None:
                    if warn > 0:
                        sc[3].tickets_warning_label.setText(
                            f"<span style='color: orange; font-weight: bold;'>{warn} Tickets &gt; 4 Hours ⚠️</span>"
                        )
                    else:
                        sc[3].tickets_warning_label.setText("")

            # 3) Top lists
            lists = [
                (data.get("top_users_by_alert", []), 0),
                (data.get("top_assets_by_alert", []), 1),
                (data.get("top_ocr_keywords_triggered", []), 2),
                (data.get("top_ocr_false_positives", []), 3),
            ]
            for items, idx in lists:
                if 0 <= idx < len(self.ui._list_content_labels):
                    text = "\n".join([f"{str(x.get('name',''))} ({int(x.get('count',0) or 0)})" for x in items]) if items else ""
                    self.ui._list_content_labels[idx].setText(text)

            # 4) Heatmap
            heatmap_data = data.get("heatmap_data", [])
            if heatmap_data:
                # Expect rows like: {"channel": "Email", "2025-11-06": 3, "2025-11-07": 5}
                row_labels = [r.get("channel", "") for r in heatmap_data]
                # keep all keys except 'channel' as columns, preserve incoming order
                col_labels = [k for k in heatmap_data[0].keys() if k != "channel"]
                # build numeric matrix safely
                matrix = []
                for r in heatmap_data:
                    row_vals = []
                    for c in col_labels:
                        v = r.get(c, 0)
                        try:
                            row_vals.append(int(v or 0))
                        except Exception:
                            row_vals.append(0)
                    matrix.append(row_vals)
                np_matrix = np.array(matrix, dtype=int) if matrix else np.array([])
                self.ui.heatmap_canvas.plot(np_matrix, row_labels, col_labels)
            else:
                self.ui.heatmap_canvas.plot(np.array([]), [], [], "Alert Frequency by Channel and Day")

            # 5) Trend (day/week/month flexible)
            # Accept either [{"date": "...", "count": N}] or [{"month": "...", "count": N}]
            trend = data.get("monthly_trend_data") or data.get("trend_data") or []
            labels = [str(x.get("date") or x.get("month") or x.get("label") or "") for x in trend]
            values = []
            for x in trend:
                try:
                    values.append(int(x.get("count", 0) or 0))
                except Exception:
                    values.append(0)
            self.ui.monthly_chart_canvas.plot(labels, values, "Monthly Alerts Trend (6 Months)")

            # 6) Timestamp
            formatted_time = QDateTime.currentDateTime().toString("yyyy-MM-dd hh:mm:ss")
            self.ui.last_updated_label.setText(f"Last updated: {formatted_time}")

        except Exception as e:
            QMessageBox.critical(self.page_widget, "Render Error", f"Failed to render dashboard:\n{e}")

    def _render_zero_state(self):
        # totals
        card = self.ui.total_alerts_card
        card.value_label.setText("0")
        if getattr(card, "ocr_value", None):
            card.ocr_value.setText("0")
        if getattr(card, "monitored_value", None):
            card.monitored_value.setText("0")

        # small metrics
        sc = getattr(self.ui, "simple_cards", [])
        if len(sc) >= 4:
            sc[0].value_label.setText("0/0")
            sc[1].value_label.setText("0/0")
            sc[2].value_label.setText("0/0")
            sc[3].value_label.setText("0 Total")
            if sc[3].tickets_warning_label is not None:
                sc[3].tickets_warning_label.setText("")

        # lists
        for lbl in getattr(self.ui, "_list_content_labels", []):
            lbl.setText("")

        # charts
        self.ui.heatmap_canvas.plot(np.array([]), [], [], "Alert Frequency by Channel and Day")
        self.ui.monthly_chart_canvas.plot([], [], "Monthly Alerts Trend (6 Months)")

        # timestamp
        formatted_time = QDateTime.currentDateTime().toString("yyyy-MM-dd hh:mm:ss")
        self.ui.last_updated_label.setText(f"Last updated: {formatted_time}")

    def _on_filter_changed(self, period_text):
        mapping = {
            "Today": "today",
            "This Week": "week",
            "This Month": "month"
        }
        self.current_period = mapping.get(period_text, "today")
        QTimer.singleShot(0, lambda: asyncio.create_task(self.refresh_dashboard_async(self.current_period)))


# =========================================================================
# 3. WRAPPER/PAGE CLASS (DashboardPage)
# =========================================================================
class DashboardPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.content_widget = QWidget()
        self.content_widget.setStyleSheet("background-color: white;")

        self.ui = Ui_DashboardPage()
        self.ui.setupUi(self.content_widget)

        self.global_scroll_area = QScrollArea()
        self.global_scroll_area.setWidgetResizable(True)
        self.global_scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.global_scroll_area.setWidget(self.content_widget)

        master_page_layout = QVBoxLayout(self)
        master_page_layout.setContentsMargins(0, 0, 0, 0)
        master_page_layout.addWidget(self.global_scroll_area)

        self.logic = DashboardLogic(self.ui, self)
