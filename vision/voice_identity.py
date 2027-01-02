"""Local-only enrollment with a visible mic interlock and a live verification test."""
import os
import time
import threading
import speaker
from PyQt6.QtCore import QTimer,pyqtSignal
from PyQt6.QtWidgets import QComboBox,QDialog,QLabel,QVBoxLayout,QPushButton,QDoubleSpinBox,QMessageBox


def onboard(stage):
    stage.identity_request.connect(stage.voice_identity)
    if os.environ.get("GITHUB_ACTIONS")=="true":return
    def check():
        if speaker.required() or stage.settings.value("voiceOffered",False,type=bool):return
        if not stage.win._ready or not stage.isVisible() or not stage.win.isActiveWindow():
            QTimer.singleShot(3000,check)
            return
        stage.settings.setValue("voiceOffered",True)
        show(stage)
    QTimer.singleShot(2500,check)


def show(stage):
    if not hasattr(stage,"identity_dialog"):stage.identity_dialog=Identity(stage)
    panel=stage.identity_dialog
    panel.show()
    panel.raise_()
    panel.activateWindow()


class Identity(QDialog):
    done_work=pyqtSignal(str)
    def __init__(self,stage):
        super().__init__(stage)
        self.stage=stage
        self.setWindowTitle("JARVIS · Voice & identity")
        self.setMinimumWidth(438)
        layout=QVBoxLayout(self)
        self.state=QLabel()
        layout.addWidget(self.state)
        label=QLabel("Use your default microphone in a quiet room. Mute Live before recording. Only the voiceprint is saved. A voice match can be fooled by playback. Typed and paired phone commands use separate controls.")
        label.setWordWrap(True)
        layout.addWidget(label)
        self.buttons=[]
        for name,action in [("Prepare local model","setup"),("Learn my voice · 15 s","record"),("Test voice · 4 s","sample"),("Forget my voice","forget")]:
            b=QPushButton(name)
            b.clicked.connect(lambda _,a=action:self.start(a))
            self.buttons.append(b)
            layout.addWidget(b)
        layout.addWidget(QLabel("Minimum similarity · higher rejects more voices"))
        self.level=QDoubleSpinBox()
        self.level.setRange(.25,.75)
        self.level.setSingleStep(.01)
        self.level.setValue(speaker.threshold())
        self.level.valueChanged.connect(self.change)
        layout.addWidget(self.level)
        self.note=QLabel("Prepare the model, then learn your voice. Test another voice before relying on the filter.")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        for key,title,items in [("barge","Interrupt Live by speaking · offline use Hey Jarvis",["On","Off"]),("tone","Live speaker effect",["Natural","Metallic"]),
                                ("language","Offline recognition · next session",["auto","en","hi","pt","es","it"])]:
            layout.addWidget(QLabel(title))
            combo=QComboBox()
            combo.addItems(items)
            combo.setCurrentText(speaker.preference(key,items[0]))
            combo.currentTextChanged.connect(lambda value,k=key:self.option(k,value))
            layout.addWidget(combo)
        self.done_work.connect(self.finish)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(500)
        self.refresh()

    def option(self,key,value):
        try:speaker.save_option(key,value)
        except OSError:self.note.setText("Cannot save voice option. Check profile permissions.")
        else:self.note.setText("Saved · "+value)

    def refresh(self):
        text="Off · anyone can speak"
        if speaker.required():
            text="On · owner filtering" if speaker.MODEL.exists() and speaker.PRINT.exists() else "Voice blocked · repair model or profile"
        last,stamp=speaker.last_result
        self.state.setText(text+(" · "+last if last and time.monotonic()-stamp<10 else ""))

    def change(self,value):
        try:speaker.set_threshold(value)
        except OSError:self.note.setText("Cannot save threshold. Check profile permissions.")
        else:self.note.setText("Minimum saved. Test your voice and a different speaker.")

    def start(self,action):
        if action in ("record","sample"):
            if not self.stage.win._muted:
                self.note.setText("Mute Live using the microphone button first.")
                return
            if not speaker.MODEL.exists():
                self.note.setText("Prepare the local model first.")
                return
        if action in ("record","forget"):
            prompt="Replace the voiceprint? Speak continuously for 15 seconds after Yes." if action=="record" else "Delete the owner profile? Other voices will be accepted unless forced filtering is enabled."
            if QMessageBox.question(self,"Voice ID",prompt,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.note.setText({"setup":"Downloading and verifying WeSpeaker…","record":"Speak now · 15 seconds","sample":"Speak now · 4 seconds","forget":"Removing voiceprint…"}[action])
        for b in self.buttons:b.setEnabled(False)
        def work():
            try:
                result=getattr(speaker,action)()
                message=str(result) if isinstance(result,str) else ("Profile removed." if action=="forget" else "Model verified. Mute Live and select Learn my voice.")
            except ValueError as exc:message=str(exc)[:160]
            except Exception:message="Check the default microphone, model download and profile permissions. Retry setup."
            self.done_work.emit(message)
        threading.Thread(target=work,daemon=True).start()

    def finish(self,message):
        for b in self.buttons:b.setEnabled(True)
        self.note.setText(message)
        self.refresh()
