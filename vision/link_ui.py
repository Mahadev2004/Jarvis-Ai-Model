"""Visible, time-limited desktop sharing for a paired Android device."""
import base64
import os
import queue
import threading
import time
from PyQt6.QtCore import pyqtSignal, Qt, QTimer, QBuffer, QIODevice
from PyQt6.QtGui import QImage, QPixmap, QCursor, QImageReader
from PyQt6.QtWidgets import (QApplication, QDialog, QPushButton, QCheckBox, QGridLayout,
                             QFileDialog, QLabel, QVBoxLayout, QComboBox, QMessageBox)
from link_exchange import MEDIA
from phone_shortcuts import launch


def show_panel(stage):
    panel=getattr(stage,"sharing",None)
    if panel is None:
        stage.sharing=panel=Panel(stage)
    panel.show()
    panel.raise_()
    panel.activateWindow()


def control(kind,data):
    import win32api
    x,y,text=data
    if kind=="move":
        p=QCursor.pos()
        QCursor.setPos(p.x()+x,p.y()+y)
    elif kind=="tap":
        win32api.mouse_event(2,0,0)
        win32api.mouse_event(4,0,0)
    elif kind=="scroll":win32api.mouse_event(2048,0,0,120*int(y))
    elif kind=="lock":
        import ctypes
        ctypes.windll.user32.LockWorkStation()
    elif kind=="ring":QApplication.beep()
    elif kind=="text":
        import pyautogui
        if not text.isascii():raise ValueError("Use clipboard for Unicode")
        pyautogui.write(text,interval=0)
    else:
        vk={"louder":175,"quieter":174,"mute":173,"play":179,"previous":177,"next":176,
            "enter":13,"backspace":8}[kind]
        win32api.keybd_event(vk,0,0,0)
        win32api.keybd_event(vk,0,2,0)


class Panel(QDialog):
    vpn_result=pyqtSignal(str,str)
    def __init__(self,stage):
        super().__init__(stage)
        self.stage=stage
        self.ex=stage.phone.exchange
        self.cam=self.audio=self.source=None
        self.last=self.last_sent=self.last_image=0
        self.setWindowTitle("JARVIS Link · shared devices")
        self.setAcceptDrops(True)
        self.setStyleSheet("QDialog{background:#101829} QLabel,QCheckBox{color:#cdf4ff;padding:4px} QPushButton{background:#253453;color:white;border-radius:10px;padding:7px}")
        layout=QVBoxLayout(self)
        self.live=QLabel()
        layout.addWidget(self.live)
        layout.addWidget(QLabel("Only enable what you need. Only the webcam can exceed 10 minutes.\nRemote input can control your unlocked laptop. Close to stop sharing."))
        grid=QGridLayout()
        layout.addLayout(grid)
        self.boxes={}
        for i,(k,label) in enumerate([("files","Receive files"),("clip","Manual clipboard"),("media","Media & lock"),
                                     ("camera","Phone camera"),("screen","Phone screen"),("mic","Phone mic to speakers"),
                                     ("desktop","Share desktop"),("webcam","Share webcam"),("control","Remote input"),
                                     ("ollama","Local Ollama"),("listen","Share laptop mic")]):
            box=self.boxes[k]=QCheckBox(label)
            grid.addWidget(box,i//3,i%3)
            box.toggled.connect(lambda enabled,key=k:self.toggle(key,enabled))
        self.duration=QComboBox()
        self.duration.addItems(["Webcam · 10 minutes","Webcam · 1 hour","Webcam · 4 hours","Webcam · 8 hours"])
        self.duration.setStyleSheet("color:white;background:#253453;padding:5px")
        grid.addWidget(self.duration,3,2)
        self.vpn=QPushButton("Set up Tailscale")
        self.vpn.setAutoDefault(False)
        self.vpn.setVisible(os.name=="nt")
        self.vpn.clicked.connect(self.start_vpn)
        self.vpn_result.connect(self.finish_vpn)
        self.vpn_state="check"
        layout.addWidget(self.vpn)
        self.watch=QCheckBox("Notify paired phone on Windows unlock · until disabled or unpaired")
        self.watch.setVisible(os.name=="nt")
        self.watch.clicked.connect(lambda on:self.perform(lambda:self.ex.link.watch_unlocks(on)))
        layout.addWidget(self.watch)
        self.preview=QLabel("Drop files here to offer them to your phone")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setFixedHeight(170)
        layout.addWidget(self.preview)
        buttons=QGridLayout()
        layout.addLayout(buttons)
        for i,(name,act) in enumerate([
            ("Offer files",self.pick),("Open inbox",self.inbox),("Clear offers",self.clear),
            ("Offer copied text",self.offer_text),("Copy phone text",self.copy_text),("Phone Link",lambda:launch("phone_link")),
            ("Phone gestures",self.gestures),("Connected devices",lambda:launch("mobile_devices")),("Stop all",self.close)]):
            b=QPushButton(name)
            b.setAutoDefault(False)
            buttons.addWidget(b,i//3,i%3)
            b.clicked.connect(lambda _,fn=act:self.perform(fn))
        self.status=QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(60)

    def perform(self,fn):
        try:
            result=fn()
            if isinstance(result,str):self.ex.status=result
        except Exception as err:self.ex.status="Action unavailable · "+type(err).__name__

    def start_vpn(self):
        if self.vpn_state=="manual":
            os.startfile("https://tailscale.com/download/windows")
            self.vpn_state="check"
            self.vpn.setText("Check Tailscale")
            return
        install=self.vpn_state=="missing"
        if install and QMessageBox.question(self,"Install Tailscale?",
            "Use Windows Package Manager to install Tailscale? Approve the Windows installer and sign in yourself.",
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.vpn.setEnabled(False)
        self.vpn.setText("Installing Tailscale…" if install else "Checking Tailscale…")
        def work():
            try:
                from link_vpn import setup
                state,value=setup(install)
            except Exception:
                state,value="manual","Could not check Tailscale. Check its service or use the official installer."
            self.vpn_result.emit(state,value)
        threading.Thread(target=work,daemon=True).start()

    def finish_vpn(self,state,value):
        self.vpn_state=state
        self.vpn.setEnabled(True)
        self.vpn.setText({"missing":"Install Tailscale","manual":"Open official Tailscale download"}.get(state,"Check Tailscale"))
        if state!="ready":
            self.ex.status=value
            return
        self.ex.status="Tailscale · "+value+" · On Android use Devices → Remote address / VPN → Verify"
        if not self.isVisible() or self.ex.link.locked():return
        choice=QMessageBox.question(self,"Tailscale connected",
            "Laptop VPN address "+value+"\nConnect Android to the same Tailscale network. Open a VPN pairing QR now? "
            "Scanning it replaces the existing pairing and resets Link preferences. Choose No to keep pairing and enter the address in Devices → Remote address / VPN.",
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
        if choice==QMessageBox.StandardButton.Yes:
            self.close()
            self.ex.link.vpn_pair=(value,time.monotonic()+60)
            self.stage.win._open_remote()

    def toggle(self,key,on):
        if on and (not self.ex.link.credential or self.ex.link.locked()):
            self.boxes[key].setChecked(False)
            self.ex.status="Pair and unlock first"
            return
        if on and ((key=="webcam" and self.duration.currentIndex() and self.ex.active("control")) or
                   (key=="control" and self.duration.currentIndex() and self.ex.active("webcam"))):
            self.boxes[key].setChecked(False)
            self.ex.status="Turn off Remote input before long webcam sessions"
            return
        seconds=600
        if key=="webcam":
            if on:
                seconds=(600,3600,14400,28800)[self.duration.currentIndex()]
                if seconds>600:
                    credential=self.ex.link.credential
                    choice=QMessageBox.question(self,"Start visible webcam sharing?",
                        f"Stream your laptop webcam to the paired phone for up to {seconds//3600} hours? "
                        "The camera will stay on. Inform anyone in view. Closing this panel or locking Windows ends sharing.",
                        QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
                    if (choice!=QMessageBox.StandardButton.Yes or not self.isVisible() or
                        self.ex.link.locked() or self.ex.link.credential!=credential or not self.boxes[key].isChecked()):
                        self.boxes[key].setChecked(False)
                        return
            self.duration.setEnabled(not on)
        self.ex.grant(key,on,seconds=seconds)
        try:
            if key=="webcam":
                if on:
                    from PyQt6.QtMultimedia import QCamera,QMediaCaptureSession,QVideoSink
                    self.cam=QCamera(self)
                    if not self.cam.isAvailable():raise RuntimeError()
                    self.session=QMediaCaptureSession(self.cam)
                    self.sink=QVideoSink(self.cam)
                    self.session.setCamera(self.cam)
                    self.session.setVideoSink(self.sink)
                    self.sink.videoFrameChanged.connect(self.frame)
                    self.cam.errorOccurred.connect(self.camera_error)
                    self.cam.start()
                elif self.cam:
                    cam,self.cam=self.cam,None
                    cam.stop()
                    cam.deleteLater()
            if key=="listen":
                if on:
                    import sounddevice
                    samples=self.ex.samples
                    def capture(data,frames,timing,status):
                        try:samples.put_nowait((time.monotonic(),bytes(data)))
                        except queue.Full:pass
                    self.source=sounddevice.RawInputStream(samplerate=16000,channels=1,dtype="int16",blocksize=2400,callback=capture)
                    self.source.start()
                elif self.source:
                    self.source.close()
                    self.source=None
            if key=="mic":
                if on:
                    import sounddevice
                    self.audio=sounddevice.RawOutputStream(samplerate=16000,latency=0.4,channels=1,dtype="int16")
                    self.audio.start()
                elif self.audio:
                    self.audio.close()
                    self.audio=None
            if key=="camera" and not on and getattr(self.stage.air,"phone_feed",False):self.stage.air.stop()
        except Exception:
            self.boxes[key].setChecked(False)
            self.ex.status="Check device, permissions and dependencies for "+key

    def camera_error(self,*args):
        self.boxes["webcam"].setChecked(False)
        self.ex.status="Webcam unavailable · close other camera apps and check Windows privacy settings"

    def frame(self,frame):
        if self.ex.active("webcam") and time.monotonic()-self.last>.15:
            self.last=time.monotonic()
            self.publish("webcam",frame.toImage())

    def publish(self,key,image):
        if image.isNull():return
        buf=QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        if image.scaled(960,640,Qt.AspectRatioMode.KeepAspectRatio).save(buf,"JPEG",64):
            with self.ex.link.lock:
                if self.ex.active(key):self.ex.frames[key]=(time.monotonic(),bytes(buf.data()))

    def gestures(self):
        if not self.ex.active("camera") or time.monotonic()-self.ex.frames.get("camera",(0,))[0]>1:
            return "Start sharing the phone camera first"
        air=self.stage.air
        if air.proc is not None:
            air.stop()
            return "Gesture control stopped"
        air.start(phone=True)
        return "Phone gestures requested · Esc stops pointer control"

    def pick(self):
        self.offer(QFileDialog.getOpenFileNames(self,"Offer to paired phone")[0])

    def offer(self,paths):
        for p in paths:
            self.ex.offer(p)
            self.ex.status="Offered · "+os.path.basename(p)
        if paths:self.ex.link.request({"action":"share"})

    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls():e.acceptProposedAction()

    def dropEvent(self,e):
        self.perform(lambda:self.offer([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]))

    def clear(self):
        with self.ex.link.lock:self.ex.outgoing.clear()
        return "Offers cleared"

    def inbox(self):
        self.ex.root.mkdir(exist_ok=True,parents=True)
        os.startfile(str(self.ex.root))

    def offer_text(self):
        if not self.ex.active("clip"):return "Enable Manual clipboard first"
        s=QApplication.clipboard().text()
        if not 0<len(s)<=4096:return "Copy 1–4096 characters first"
        self.ex.clip=s
        return "Text ready for phone"

    def copy_text(self):
        if not self.ex.active("clip") or not self.ex.received:return "No shared text"
        QApplication.clipboard().setText(self.ex.received)
        return "Copied"

    def tick(self):
        if not self.isVisible():return
        ex=self.ex
        now=time.monotonic()
        self.watch.setChecked(ex.link.watch)
        self.watch.setEnabled(bool(ex.link.credential) and not ex.link.locked())
        if ex.link.locked() or not ex.link.credential:ex.stop()
        for k,b in self.boxes.items():
            if b.isChecked() and not ex.active(k):b.setChecked(False)
        active=[k for k,b in self.boxes.items() if b.isChecked()]
        self.live.setText("Sharing · "+", ".join(active) if active else "JARVIS Link · devices")
        if "webcam" in active:
            left=max(0,int(ex.grants.get("webcam",0)-now))
            self.live.setText(f"● Webcam sharing · {left//3600}:{left//60%60:02}:{left%60:02} left   "+", ".join(k for k in active if k!="webcam"))
        self.status.setText(f"{len(ex.outgoing)} offered   /   {ex.status}"+("   ·   Text received" if ex.received else ""))
        if ex.active("desktop") and now-self.last_sent>.16:
            self.last_sent=now
            self.publish("desktop",QApplication.primaryScreen().grabWindow(0).toImage())
        for _ in range(12):
            try:when,k,data=ex.events.get_nowait()
            except queue.Empty:break
            if now-when>1:continue
            if k=="mic":
                if ex.active(k) and self.audio and self.audio.write_available>=len(data)//2:
                    self.perform(lambda:self.audio.write(data))
            elif ex.active("media" if k in MEDIA else "control") and not self.stage.air.blocked():
                self.perform(lambda:control(k,data))
        when,raw=max([ex.frames.get(k,(0,b"")) for k in ("screen","camera","webcam") if ex.active(k)],default=(0,b""))
        if now-when>2:
            self.preview.setText("Waiting for video…" if set(active)&{"screen","camera","webcam"} else "Drop files here to offer them to your phone")
        elif when!=self.last_image:
            self.last_image=when
            buf=QBuffer()
            buf.setData(raw)
            buf.open(QIODevice.OpenModeFlag.ReadOnly)
            reader=QImageReader(buf,b"jpeg")
            size=reader.size()
            if size.isValid() and max(size.width(),size.height())<=1536:
                self.preview.setPixmap(QPixmap.fromImage(reader.read()).scaled(410,165,Qt.AspectRatioMode.KeepAspectRatio))

    def hideEvent(self,e):
        self.ex.stop()
        for b in self.boxes.values():b.setChecked(False)
        self.preview.clear()
        super().hideEvent(e)
