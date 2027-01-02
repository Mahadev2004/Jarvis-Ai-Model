"""Local, structured startup results shared by preflight and the settings panel."""
from datetime import datetime
import json
import os
from pathlib import Path
import tempfile

HOME = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "JarvisAbhay"
REPORT = HOME / "last-check.json"
# Display label, success detail, suggested fix. Never store raw subprocess output.
CHECKS = {
    "desktop": ("Desktop", "Core dependencies available", "Connect to the internet and relaunch."),
    "TinyASR": ("Offline speech", "TinyASR files and runtime verified", "Reconnect and relaunch to repair TinyASR."),
    "Hey Jarvis": ("Wake word", "Detected a synthetic “Hey Jarvis” sample", "Reconnect and relaunch to repair the wake model."),
    "hand tracking": ("Hand tracking", "Hand model and preview encoder passed", "Reconnect and relaunch to repair gesture tools."),
    "camera": ("Camera", "Changing video frames reached the preview", "Open the shutter, close camera apps and check Windows camera access."),
    "microphone": ("Microphone", "Read audio from the selected input", "Check Windows microphone access and select an input in F8."),
}
COLORS = {"Ready":"#77e4c1", "Check":"#ffc680", "Skipped":"#ffc680",
          "Waiting":"#909ab2", "Checking":"#aac4ff", "Installing":"#d1adff"}
DONE = {"Ready", "Check", "Skipped"}


def save(results):
    REPORT.parent.mkdir(exist_ok=True, parents=True)
    data = {"time": datetime.now().astimezone().isoformat(timespec="seconds"), "results":results}
    with tempfile.NamedTemporaryFile(mode="w", dir=REPORT.parent, delete=False) as f:
        json.dump(data, f)
    Path(f.name).replace(REPORT)


def read():
    try:
        data = json.loads(REPORT.read_text())
        stamp = datetime.fromisoformat(data["time"]).strftime("%d %b %Y  %H:%M")
        rows = {key: (state, detail) for key, (state, detail) in data["results"].items()
                if key in CHECKS and state in DONE and isinstance(detail, str)}
        return stamp, rows
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return "", {}


def panel(parent=None, running=False):
    from PyQt6.QtWidgets import (QDialog, QGridLayout, QLabel, QPushButton,
                                 QVBoxLayout, QProgressBar, QScrollArea, QWidget)
    from PyQt6.QtCore import Qt

    class HealthPanel(QDialog):
        def __init__(self):
            super().__init__(parent)
            self.setWindowTitle("JARVIS  /  System checks")
            self.setStyleSheet("""
                QDialog, QWidget { background:#101425; color:#f0f3ff; font:14px 'Segoe UI' }
                QScrollArea { border:0 }
                QLabel#title { font:600 25px 'Segoe UI' }
                QLabel#hint { color:#b6c0da; font:13px 'Segoe UI' }
                QPushButton { background:#293354; border-radius:8px; padding:9px 18px }
                QPushButton:hover { background:#37446b }
                QProgressBar { border:0; background:#252d47; border-radius:3px }
                QProgressBar::chunk { background:#82dcd0; border-radius:3px }
            """)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(24,20,24,20)
            layout.setSpacing(12)
            self.heading = QLabel()
            self.heading.setObjectName("title")
            layout.addWidget(self.heading)
            self.subtitle = QLabel()
            layout.addWidget(self.subtitle)
            self.bar = QProgressBar()
            self.bar.setTextVisible(False)
            self.bar.setFixedHeight(6)
            self.bar.setRange(0,len(CHECKS))
            layout.addWidget(self.bar)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            content = QWidget()
            scroll.setWidget(content)
            layout.addWidget(scroll)
            grid = QGridLayout(content)
            grid.setContentsMargins(0,4,8,4)
            grid.setColumnStretch(0,1)
            grid.setVerticalSpacing(4)
            self.cells, self.results = {}, {}
            for i,(key,(name,_,_)) in enumerate(CHECKS.items()):
                label, state, hint = QLabel(name), QLabel(), QLabel()
                state.setAlignment(Qt.AlignmentFlag.AlignRight)
                hint.setWordWrap(True)
                hint.setObjectName("hint")
                hint.setTextFormat(Qt.TextFormat.PlainText)
                grid.addWidget(label,3*i,0)
                grid.addWidget(state,3*i,1)
                grid.addWidget(hint,3*i+1,0,1,2)
                grid.setRowMinimumHeight(3*i+2,10)
                self.cells[key] = (state,hint)
            grid.setRowStretch(3*len(CHECKS),1)
            self.footer = QLabel()
            self.footer.setWordWrap(True)
            self.footer.setObjectName("hint")
            layout.addWidget(self.footer)
            if not running:
                import github_update
                self.update_status = QLabel("GitHub · "+github_update.status())
                self.update_status.setTextFormat(Qt.TextFormat.PlainText)
                self.update_status.setWordWrap(True)
                self.update_status.setObjectName("hint")
                layout.addWidget(self.update_status)
                retry = QPushButton("Run checks on next launch")
                def schedule():
                    import update_check
                    try:
                        update_check.request()
                        retry.setText("Scheduled · quit from widget and relaunch")
                        retry.setEnabled(False)
                    except OSError:
                        self.footer.setText("Cannot schedule checks. Check folder permissions.")
                retry.clicked.connect(schedule)
                layout.addWidget(retry)
            btn = QPushButton("Hide checks" if running else "Close")
            btn.clicked.connect(self.hide if running else self.close)
            layout.addWidget(btn,alignment=Qt.AlignmentFlag.AlignRight)
            area = self.screen().availableGeometry()
            self.resize(min(510,area.width()-32), min(630,area.height()-70))
            stamp, rows = ("",{}) if running else read()
            for key in CHECKS:
                self.update_row(key,*rows.get(key,("Waiting","") if running else ("Skipped","No saved result")))
            if running:
                self.footer.setText("The camera and mic open briefly. No recordings are saved. Hiding this window keeps setup running.")
            else:
                self.complete(stamp)
                if not stamp:
                    self.heading.setText("No checks saved yet")
                    self.subtitle.setText("Schedule checks below, quit from the widget and relaunch.")

        def update_row(self,key,status,detail):
            if key not in self.cells:
                return
            self.results[key] = (status,detail)
            state,hint = self.cells[key]
            state.setText(status)
            state.setStyleSheet("font-weight:600;color:"+COLORS[status])
            hint.setText(detail)
            count = sum(s in DONE for s,_ in self.results.values())
            self.bar.setValue(count)
            self.heading.setText("Getting JARVIS ready")
            self.subtitle.setText(f"{count} of {len(CHECKS)} checks complete")

        def complete(self,stamp):
            issues = sum(s != "Ready" for s,_ in self.results.values())
            self.heading.setText("Review system checks" if issues else "All checks passed")
            self.subtitle.setText(f"{len(CHECKS)-issues} of {len(CHECKS)} ready   ·   {stamp}")
            self.footer.setText("Last saved results. Automatic checks run after updates. Wake activation is separate in F8.")
    return HealthPanel()


def show_saved(stage):
    previous = getattr(stage, "health_panel", None)
    if previous is not None:
        previous.deleteLater()
    stage.health_panel = panel(stage.win)
    stage.health_panel.show()
    stage.health_panel.raise_()


def preflight():
    import launch_checks
    from PyQt6.QtCore import QThread, QTimer, pyqtSignal
    from PyQt6.QtWidgets import QApplication

    class Worker(QThread):
        changed = pyqtSignal(str,str,str)
        result = (False, "startup checks")

        def run(self):
            try:
                self.result = launch_checks.run(self.changed.emit)
            except Exception as exc:
                print("Startup checks failed", type(exc).__name__)

    import windows_icon
    windows_icon.identify()
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    import page_theme
    page_theme.install()
    view = panel(running=True)
    windows_icon.decorate(view)
    worker = Worker()
    worker.changed.connect(view.update_row)
    view.update_row("desktop", "Ready", CHECKS["desktop"][1])

    retried = False

    def finish():
        nonlocal retried
        for key,(state,_) in list(view.results.items()):
            if state not in DONE:
                view.update_row(key,"Skipped","Check interrupted. Quit and relaunch.")
        view.complete("Just now")
        try:
            save(view.results)
        except OSError:
            view.footer.setText("Could not save results. Check free disk space and folder permissions.")
        if worker.result[1] and not retried and os.getenv("JARVIS_UPDATED")=="1":
            from update_popup import ask
            issues = "\n".join(CHECKS[key][0]+" · "+detail
                for key,(state,detail) in view.results.items() if state!="Ready")
            if ask("Update installed · checks need attention",
                   "Retry setup once? JARVIS will repair missing components and briefly reopen the camera and microphone.",
                   "Try repair", issues):
                retried = True
                for key in CHECKS:
                    if key!="desktop":
                        view.update_row(key,"Waiting","")
                view.show()
                worker.result = (False,"startup checks")
                QTimer.singleShot(0,worker.start)
                return
        if retried:
            from update_popup import ask
            ask("Some checks still need attention" if worker.result[1] else "All checks passed",
                "See F8 → System checks for details." if worker.result[1] else "JARVIS is ready.")
        QTimer.singleShot(2000 if worker.result[1] else 700,app.quit)

    worker.finished.connect(finish)
    view.show()
    worker.start()
    app.exec()
    worker.wait()
    print("Startup dashboard rendered",len(view.results),"results",flush=True)
    return 11 if not worker.result[0] else (10 if worker.result[1] else 0)


if __name__ == "__main__":
    raise SystemExit(preflight())
