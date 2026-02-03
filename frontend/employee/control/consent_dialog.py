# ======================================================
# frontend/employee/control/consent_dialog.py
# Employee Monitoring Consent Dialog
# ======================================================

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTextEdit
)
from PyQt5.QtGui import QFont
from PyQt5.QtCore import Qt

APP_FONT = "MS Shell Dlg 2"
COLOR_PRIMARY = "#0078D7"
COLOR_DANGER = "#d9534f"


# ======================================================
# CONSENT DIALOG
# ======================================================
class ConsentDialog(QDialog):
    """
    Dialog for requesting employee consent for monitoring.
    Employee must explicitly grant consent before monitoring can start.
    """
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Monitoring Consent Required")
        self.setModal(True)
        self.setMinimumSize(500, 400)
        self.setStyleSheet("background-color: white; border-radius: 12px;")
        
        self.consent_granted = False
        self._build_ui()
    
    def _build_ui(self):
        """Build the consent dialog UI."""
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(30, 30, 30, 30)
        main_layout.setSpacing(20)
        
        # Title
        title_label = QLabel("Monitoring Consent Required")
        title_label.setFont(QFont(APP_FONT, 18, QFont.Bold))
        title_label.setStyleSheet("color: #1a1a1a;")
        title_label.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(title_label)
        
        # Information text
        info_text = QTextEdit()
        info_text.setReadOnly(True)
        info_text.setPlainText(
            "To enable monitoring on this device, you must grant explicit consent.\n\n"
            "By clicking 'Grant Consent', you acknowledge that:\n\n"
            "• Your device activity may be monitored for security and compliance purposes\n"
            "• Screen captures and application usage may be recorded\n"
            "• Detection logs may be created based on configured policies\n"
            "• Administrators may review your activity for policy violations\n\n"
            "This consent is required for the monitoring agent to function.\n"
            "If you decline, the monitoring agent will shut down.\n\n"
            "You can revoke this consent at any time by logging out or closing the application."
        )
        info_text.setFont(QFont(APP_FONT, 10))
        info_text.setStyleSheet("""
            QTextEdit {
                border: 1px solid #dcdcdc;
                border-radius: 6px;
                padding: 10px;
                background-color: #f8f9fa;
            }
        """)
        main_layout.addWidget(info_text, 1)
        
        # Buttons
        button_layout = QHBoxLayout()
        button_layout.setSpacing(15)
        
        # Decline button
        self.decline_button = QPushButton("Decline")
        self.decline_button.setFont(QFont(APP_FONT, 11, QFont.Bold))
        self.decline_button.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLOR_DANGER};
                color: white;
                padding: 10px 20px;
                border-radius: 6px;
            }}
            QPushButton:hover {{
                background-color: #c9302c;
            }}
        """)
        self.decline_button.clicked.connect(self._on_decline)
        
        # Grant button
        self.grant_button = QPushButton("Grant Consent")
        self.grant_button.setFont(QFont(APP_FONT, 11, QFont.Bold))
        self.grant_button.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLOR_PRIMARY};
                color: white;
                padding: 10px 20px;
                border-radius: 6px;
            }}
            QPushButton:hover {{
                background-color: #005a9e;
            }}
        """)
        self.grant_button.clicked.connect(self._on_grant)
        
        button_layout.addStretch()
        button_layout.addWidget(self.decline_button)
        button_layout.addWidget(self.grant_button)
        main_layout.addLayout(button_layout)
    
    def _on_grant(self):
        """Handle consent granted."""
        self.consent_granted = True
        self.accept()
    
    def _on_decline(self):
        """Handle consent declined."""
        self.consent_granted = False
        self.reject()
    
    def exec_(self):
        """
        Show dialog and return consent status.
        Returns True if consent granted, False if declined.
        """
        result = super().exec_()
        # If dialog was accepted (grant button clicked), consent_granted is True
        # If dialog was rejected (decline button clicked or closed), consent_granted is False
        return self.consent_granted

