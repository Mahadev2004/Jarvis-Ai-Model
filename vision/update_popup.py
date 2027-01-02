"""Non-blocking update receipt and explicit, single-attempt repair prompts."""
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel,
                             QPushButton, QVBoxLayout, QPlainTextEdit)
import windows_icon


class UpdatePopup(QDialog):
    def __init__(self, title, summary, details="", action=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("JARVIS updates")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        windows_icon.decorate(self)
        self.setStyleSheet("""
            QDialog { background:#12172c; color:#eff2ff }
            QLabel { background:transparent; color:#d7ddf7; font:14px 'Segoe UI' }
            QLabel#eyebrow { color:#86e6da; font:600 11px 'Segoe UI'; letter-spacing:2px }
            QLabel#heading { color:#fafaff; font:600 22px 'Segoe UI' }
            QPushButton { color:white; background:#333956; border-radius:8px; padding:8px 15px }
            QPushButton:hover { background:#485178 }
            QPushButton#repair { background:#5647ad }
            QPlainTextEdit { background:#0c1122; color:#cbd4ef; border-radius:9px; padding:8px }
        """)
        self.setFixedWidth(min(440,self.screen().availableGeometry().width()-30))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22,20,22,20)
        layout.setSpacing(12)
        def label(text,name):
            widget = QLabel()
            widget.setObjectName(name)
            widget.setTextFormat(Qt.TextFormat.PlainText)
            widget.setWordWrap(True)
            widget.setText(text)
            layout.addWidget(widget)
            return widget
        label("JARVIS   /   UPDATES","eyebrow")
        self.heading = label(title,"heading")
        self.summary = label(summary,"summary")
        if details:
            self.details = QPlainTextEdit()
            self.details.setReadOnly(True)
            self.details.setPlainText(details)
            self.details.setFixedHeight(122)
            layout.addWidget(self.details)
        row = QHBoxLayout()
        row.addStretch()
        self.dismiss = QPushButton("Continue" if action else "Close")
        self.dismiss.clicked.connect(self.reject)
        self.dismiss.setDefault(True)
        row.addWidget(self.dismiss)
        if action:
            self.repair = QPushButton(action)
            self.repair.setObjectName("repair")
            self.repair.setAutoDefault(False)
            self.repair.clicked.connect(self.accept)
            row.addWidget(self.repair)
        layout.addLayout(row)

    def timeout(self,seconds):
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(self.reject)
        timer.start(seconds*1000)


def ask(title,message,action=None,details=""):
    # Never hold up unattended sign-in or treat silence as consent.
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    popup = UpdatePopup(title,message,details,action)
    popup.timeout(30 if action else 12)
    return popup.exec() == QDialog.DialogCode.Accepted


def show_receipt(stage,warning=""):
    import github_update
    summary,details = github_update.receipt()
    if warning:
        summary += "\n\nSome checks need attention. Open F8 → System checks."
    popup = UpdatePopup("Update installed",summary,details)
    popup.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    popup.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    stage.update_receipt = popup
    popup.show()
    popup.raise_()
