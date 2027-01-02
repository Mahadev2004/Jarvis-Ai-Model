"""Desktop gesture toggle. Camera inference runs independently of Qt and voice."""
from pathlib import Path
import sys
import os
import glass
from PyQt6.QtCore import QRectF
import threading
import time
from hand_mouse import Pointer,MOUSE_SWIPES
from PyQt6.QtCore import QTimer
from PyQt6.QtCore import QProcess, QStandardPaths, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QPushButton
from air_preview import CameraPreview
from air_actions import shortcut, screenshot
from air_camera import PYTHON, ENV, sources
from swipes import ACTIONS

VALID={a for m in ACTIONS.values() for a in m.values()}
WORKER=str(Path(__file__).with_name("air_camera.py"))


class AirButton(QPushButton):
    feedback=pyqtSignal(str)

    def __init__(self,stage):
        super().__init__(stage)
        self.stage=stage
        self.preview=CameraPreview(stage)
        self.timeout=QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.stalled)
        self.proc=None
        self.phone_feed=False
        self.phone_timer=QTimer(self)
        self.phone_timer.timeout.connect(self.feed_phone)
        self.active=self.busy=self.practice=self.saving=False
        self.failure=""
        self.orbit=False
        self.mouse=self.automatic=False
        self.pointer=None
        self.last_frame=0
        self.slot=-1
        self.source="Camera"
        self.model_status=""
        self.guard=QTimer(self)
        self.guard.timeout.connect(self.watch_mouse)
        self.setFixedSize(44,44)
        self.setAccessibleName("Desktop hand gestures")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(self.toggle)
        self.feedback.connect(stage.notice)
        QApplication.instance().aboutToQuit.connect(self.stop)
        self.refresh()

    def refresh(self):
        self.setToolTip(("Stop gesture camera" if self.active else
                         "Cancel camera startup" if self.busy else "Start automatic hand mouse and gestures")+
                        (" · Practice only" if self.practice else ""))
        self.update()

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color=("#ffc878" if self.practice else "#61efc1") if self.active else ("#ffcb7d" if self.busy else "#aaa3cc")
        p.setPen(QPen(QColor(color),1.4))
        p.setBrush(QColor("#152e32" if self.active else "#181326" if self.underMouse() else "#0b0a10"))
        if not (self.active or self.busy):
            glass.surface(p,QRectF(1,1,42,42),self.stage.tint,self.stage.opacity,21)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor('#eeeaff'),1.4))
        else:
            p.drawEllipse(1,1,42,42)
        p.drawRoundedRect(11,15,22,15,3,3)
        p.drawEllipse(18,18,8,8)
        p.drawLine(18,12,25,12)
        if not (self.active or self.busy):
            p.drawLine(12,32,31,12)
        else:
            p.setBrush(QColor(color))
            p.drawEllipse(32,4,7,7)
        p.end()

    def toggle(self):
        if self.busy or self.active:
            self.stop()
        else:
            self.start(orbit=self.stage.mode=="orb")

    def blocked(self):
        return QApplication.activeModalWidget() is not None or any(
            getattr(self.stage.win,n,None) is not None and not getattr(self.stage.win,n).isHidden()
            for n in ("_lock_screen","_confirm_overlay","_overlay","_remote_overlay"))

    def watch_mouse(self):
        if not self.pointer:return
        if self.pointer.api.GetAsyncKeyState(0x1B)&0x8000:
            self.stop()
        elif self.blocked() or time.monotonic()-self.last_frame>.4:
            self.pointer.release()

    def release_mouse(self):
        self.guard.stop()
        if self.pointer:self.pointer.release()
        self.pointer=None
        self.mouse=self.automatic=False

    def error(self,text):
        self.preview.message(text,failed=True)
        self.stage.notice(text)

    def feed_phone(self):
        import base64
        ex=self.stage.phone.exchange
        when,frame=ex.frames.get("camera",(0,b""))
        if not ex.active("camera") or time.monotonic()-when>1 or not self.proc:
            self.stop()
            return
        if self.sent_frame!=when and not self.proc.bytesToWrite():
            self.sent_frame=when
            self.proc.write(base64.b64encode(frame)+b"\n")

    def retry_source(self):
        if self.phone_feed:return False
        if self.slot<0:return False
        same_device=self.active and not self.reopened
        if not same_device and self.slot+1>=len(list(sources(self.preferred))):
            return False
        self.timeout.stop()
        proc,self.proc=self.proc,None
        if proc is not None:
            proc.kill()
            proc.waitForFinished(1000)
            proc.deleteLater()
        if self.pointer:self.pointer.release()
        if same_device:self.reopened=True
        else:self.slot+=1
        self.active=False
        self.busy=True
        self.failure=""
        self.refresh()
        self.spawn(False)
        return True

    def stalled(self):
        if self.opening and self.retry_source():return
        text=("Camera stopped responding. Close other camera apps, check Windows camera access and retry."
              if self.active or self.opening else "Gesture setup timed out. Check your internet and retry.")
        self.stop()
        self.error(text)

    def start(self,practice=False,orbit=False,mouse=None,phone=False):
        if self.proc is not None:
            return
        if sys.platform!="win32":
            self.stage.notice("Desktop swipes require Windows")
            return
        self.automatic=mouse is None and not orbit
        mouse=self.automatic or bool(mouse)
        if self.blocked():
            self.stage.notice("Unlock JARVIS and close any open dialog to start the camera")
            return
        self.mouse=mouse
        if mouse and not practice:
            try:import win32api
            except ImportError:
                self.error("Windows mouse controls unavailable. Run Start-JARVIS.cmd setup to repair.")
                self.mouse=False
                return
            self.pointer=Pointer(win32api)
            self.guard.start(80)
        self.slot=-1
        self.reopened=False
        try:
            from memory.config_manager import load_api_keys
            self.preferred=max(0,int(load_api_keys().get("camera_index",0)))
        except Exception:
            self.preferred=0
        # Hand the device over when the ordinary Live stream is still running.
        if getattr(self.stage,"media",None) is not None and self.stage.media.currentIndex()==1:
            self.stage.win.stop_camera_stream()
        self.phone_feed=phone
        self.orbit=orbit
        self.practice=practice
        self.busy=True
        self.failure=""
        self.refresh()
        needs_setup=not (PYTHON.is_file() and (ENV/"ready").is_file())
        self.spawn(needs_setup)

    def spawn(self,setup):
        self.partial=b""
        self.tracker_ready=False
        self.model_status=""
        self.source="Camera"
        proc=self.proc=QProcess(self)
        self.opening=False
        text="Installing gesture tools… First use may take a few minutes." if setup else "Starting camera…"
        self.preview.message(text)
        self.stage.notice(text)
        self.timeout.start(480000 if setup else 100000)
        if not self.phone_feed or setup:proc.setStandardInputFile(QProcess.nullDevice())
        if os.getenv("GITHUB_ACTIONS")=="true":
            proc.setProcessChannelMode(QProcess.ProcessChannelMode.ForwardedErrorChannel)
        else:
            proc.setStandardErrorFile(QProcess.nullDevice())
        proc.readyReadStandardOutput.connect(lambda:self.read(proc))
        proc.finished.connect(lambda code,status:self.finished(proc,setup,code))
        proc.errorOccurred.connect(lambda err:self.finished(proc,setup,1)
            if err==QProcess.ProcessError.FailedToStart else None)
        flags=["--orb"] if self.orbit else ["--auto"] if self.automatic else ["--mouse"] if self.mouse else []
        if self.phone_feed and not setup:
            flags+=["--phone"]
            self.source="Phone camera"
            self.sent_frame=0
            self.phone_timer.start(90)
        flags+=["--source",str(self.preferred),str(max(0,self.slot))]
        launcher=Path(sys.executable).with_name("python.exe")
        proc.start(str(launcher if setup else PYTHON),
                   ["-I","-X","utf8",WORKER]+(["--prepare"] if setup else ["--parent",str(os.getpid()),"--preview"]+flags))

    def read(self,proc):
        if self.proc is not proc:return
        lines=(self.partial+bytes(proc.readAllStandardOutput())).split(b"\n")
        self.partial=lines.pop()
        if len(self.partial)>160000:self.partial=b""
        for raw in lines:
            if self.proc is not proc:return
            line=raw.decode("utf8","replace").strip()
            if not line.startswith("AIR "):
                continue
            msg=line[4:]
            if msg=="BOOT":
                self.timeout.start(20000)
                self.preview.message("Camera process connected…")
                continue
            if msg.startswith("TRY "):
                _,slot,index,backend=msg.split()
                self.slot=int(slot)
                self.source=f"Camera {int(index)+1} · {backend}"
                self.opening=True
                self.preview.message(self.source+" · waiting for live video…")
                self.timeout.start(8500)
                continue
            if msg=="LOADING":
                self.model_status="Loading gestures"
                self.timeout.start(8000)
                continue
            if msg.startswith("MODEL_ERROR "):
                self.model_status="Tracking offline"
                self.stage.notice("Preview only · "+msg.split()[1]+" · run Camera-Check.cmd")
                if msg.split()[1] in ("ImportError","ModuleNotFoundError"):
                    try:(ENV/"ready").unlink(missing_ok=True)
                    except OSError:pass
                continue
            if msg=="READY":
                # Inference alone doesn't prove the JPEG reached this UI.
                self.tracker_ready=True
                self.timeout.start(8000)
                continue
            if msg.startswith("FRAME "):
                mode=("Practice" if self.practice else "Core" if self.orbit else "Auto" if self.automatic
                      else "Mouse" if self.mouse else "Swipes")
                if self.preview.frame(msg,mode if self.tracker_ready else "Video"):
                    self.timeout.start(8000)
                    if not self.tracker_ready:
                        self.preview.status=self.model_status
                    elif not self.active:
                        self.model_status=""
                        self.active=True
                        self.busy=False
                        self.refresh()
                        label={"Core":"Pinch to spin or zoom","Auto":"Point or swipe · Esc stops",
                               "Mouse":"Hand mouse · Esc stops","Swipes":"Swipes enabled",
                               "Practice":"Practice only · no desktop input"}[mode]
                        self.stage.notice(self.source+" · "+label)
                continue
            if self.active and not self.blocked():
                self.preview.event_label(msg)
            if msg.startswith(("SPIN ", "ZOOM ")) and self.active and self.orbit:
                stage=self.stage
                if stage.mode!="orb" or not stage.isVisible() or not stage.win._lock_screen.isHidden() or stage.win._overlay is not None:
                    continue
                parts=msg.split()
                if parts[0]=="SPIN" and len(parts)==3:
                    stage.orb.yaw+=float(parts[1])*5
                    stage.orb.pitch+=float(parts[2])*5
                elif parts[0]=="ZOOM" and len(parts)==2:
                    stage.orb.zoom=max(.4,min(1.8,stage.orb.zoom*float(parts[1])))
            elif self.active and self.mouse and (msg.startswith("MOVE ") or msg in ("DOWN","RIGHT","RELEASE")):
                if self.practice:
                    if msg.startswith("MOVE "):self.stage.notice("Practice · cursor")
                    if msg in ("DOWN","RIGHT"):self.stage.notice("Practice · "+msg)
                elif self.pointer:
                    self.last_frame=time.monotonic()
                    try:
                        if self.blocked():self.pointer.release()
                        else:self.pointer.apply(msg)
                    except Exception:
                        self.stop()
                        self.stage.notice("Mouse control stopped")
            elif msg.startswith("DO ") and self.active and not self.orbit:
                self.perform(msg[3:])
            elif msg.startswith("ERROR "):
                self.failure=msg[6:]
            elif msg!="INSTALLED":
                if msg.startswith("Trying camera"):
                    self.opening=True
                    self.timeout.start(15000)
                if self.busy and self.preview.image.isNull():self.preview.message(msg)
                self.stage.notice(msg)

    def perform(self,action):
        if not self.active or self.blocked() or (action not in VALID and not (self.mouse and action in MOUSE_SWIPES.values())):
            return
        if self.practice:
            self.stage.notice("Practice · "+action)
            return
        if action=="screenshot":
            if self.saving:
                return
            self.saving=True
            folder=QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
            def capture():
                try:
                    result="Saved · "+screenshot(folder).name
                except Exception:
                    result="Screenshot could not be saved"
                finally:
                    self.saving=False
                self.feedback.emit(result)
            threading.Thread(target=capture,daemon=True).start()
            return
        try:
            import win32api
            self.stage.notice(action.title() if shortcut(action,win32api) else "Release modifier keys")
        except Exception:
            self.stage.notice("Windows shortcut unavailable")

    def finished(self,proc,setup,code):
        if self.proc is not proc:
            return
        self.read(proc)
        if self.proc is not proc:return
        self.timeout.stop()
        self.proc=None
        proc.deleteLater()
        if (self.failure in ("BlankFeed","FrozenFeed") or (self.active and code!=0)) and self.retry_source():return
        if setup and code==0:
            self.spawn(False)
            return
        self.phone_timer.stop()
        self.phone_feed=False
        self.release_mouse()
        self.active=self.busy=False
        self.refresh()
        if setup or self.failure in ("URLError","HTTPError","TimeoutError","ValueError"):
            self.error("Setup failed. Check internet access and retry the camera button.")
        elif self.failure in ("BlankFeed","FrozenFeed"):
            self.error("Blank or frozen video. Close the voice camera, open the webcam shutter and run Camera-Check.cmd.")
        elif self.opening:
            self.error("Close other camera apps. In Windows Settings → Privacy & security → Camera, allow desktop apps. Then retry.")
        else:
            if self.failure in ("ImportError","ModuleNotFoundError"):
                try:(ENV/"ready").unlink(missing_ok=True)
                except OSError:pass
            self.error("Gesture worker failed ("+(self.failure or str(code))+"). Click the camera to retry.")

    def stop(self):
        self.phone_timer.stop()
        self.phone_feed=False
        self.timeout.stop()
        self.preview.clear()
        self.release_mouse()
        proc,self.proc=self.proc,None
        self.active=self.busy=self.practice=self.tracker_ready=False
        self.refresh()
        if proc is not None:
            proc.kill()
            proc.waitForFinished(1000)
            proc.deleteLater()
            self.stage.notice("Gesture camera off")
