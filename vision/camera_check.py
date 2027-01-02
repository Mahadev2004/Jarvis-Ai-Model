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
        self.info.setGeometry(24,20,605,150)
        self.info.setWordWrap(True)
        self.state=QLabel(self)
        self.state.setGeometry(235,175,475,245)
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
        if not view.tracked:
            hint="Show one hand with your index finger raised."
        elif not view.recognized:
            hint="Point briefly, then hold two fingers up and swipe."
        else:
            hint="Gesture received. Close this check before opening JARVIS."
        if view.failed:hint="Click the camera to try again."
        self.state.setText(
            f"{a.source}  ·  {view.frames} frames\nVideo: {video}\nTracking: {model}\n"
            f"Hand seen: {'Yes' if view.tracked else 'Waiting'}\n"
            f"Last gesture: {view.recognized or 'Waiting'}\n\n{hint}\nPractice only · no desktop actions")

    def closeEvent(self,event):
        self.air.stop()
        event.accept()


if __name__=="__main__":
    app=QApplication(sys.argv)
    check=Check()
    check.show()
    QTimer.singleShot(100,check.toggle)
    sys.exit(app.exec())
