"""Local diagnostic. Same preview and worker as JARVIS, without OS actions."""
from pathlib import Path
import sys
from PyQt6.QtWidgets import QApplication, QWidget, QLabel
from PyQt6.QtCore import QTimer
from air_button import AirButton

sys.path.insert(1,str(Path.cwd()))


class Check(QWidget):
    def __init__(self):
        super().__init__()
        self.win=self
        self.mode="wave"
        self.tint="Iris"
        self.opacity=180
        self.setWindowTitle("JARVIS | Gesture camera check")
        self.setFixedSize(740,430)
        self.setStyleSheet("QWidget{background:#111527;color:#eff1ff;} QLabel{font-size:16px;}")
        self.info=QLabel(self)
        self.info.setGeometry(24,20,605,170)
        self.info.setWordWrap(True)
        self.state=QLabel(self)
        self.state.setGeometry(235,210,475,190)
        self.state.setWordWrap(True)
        self.air=AirButton(self)
        self.air.move(670,24)
        self.air.clicked.disconnect()
        self.air.clicked.connect(self.toggle)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(200)

    def toggle(self):
        if self.air.proc is not None:
            self.air.stop()
        else:
            self.air.start(practice=True)

    def notice(self,text):
        if not text.startswith("Practice"):
            self.info.setText(text)

    def refresh(self):
        a=self.air
        view=a.preview
        video="Waiting" if view.image.isNull() else "Connected"
        if a.proc is None:video="Stopped"
        model="Ready" if a.active else a.model_status or "Waiting"
        self.state.setText(f"{a.source}\nVideo: {video}\nHand tracking: {model}\n{view.status}\n\nPractice only. Close this window before starting JARVIS.")

    def closeEvent(self,event):
        self.air.stop()
        event.accept()


if __name__=="__main__":
    app=QApplication(sys.argv)
    check=Check()
    check.show()
    QTimer.singleShot(100,check.toggle)
    sys.exit(app.exec())
