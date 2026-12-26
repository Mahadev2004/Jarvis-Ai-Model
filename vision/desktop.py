"""Minimal front layer for the pinned Live window. All widget work stays on Qt."""
import sys
from sakha import view_command
from air_button import AirButton
from lab_sites import launch, control
import time
from pathlib import Path
from PyQt6.QtCore import pyqtSignal, Qt, QEvent, QTimer, QSettings, QRectF, QPointF
from PyQt6.QtGui import QPainter, QColor, QPen, QFont, QShortcut, QKeySequence
from PyQt6.QtWidgets import (QWidget, QPushButton, QMenu, QDialog, QVBoxLayout,
                             QPlainTextEdit, QLabel, QHBoxLayout, QFileDialog)
from visual import Wave, Face, Core

STYLE = """
QMenu, QDialog, QPlainTextEdit { background:#101019; color:#f3f2ff; font-size:15px;
 border:1px solid #3c3457; padding:8px; }
QMenu::item {padding:9px 20px;}
QMenu::item:selected, QPushButton:hover {background:#35245d;}
QMenu::separator {height:1px; margin:4px; background:#302c44;}
QLabel {color:#dad4f2; padding:6px;}
QPushButton {background:#151323; border:1px solid #50446c; border-radius:14px;
 font-size:14px; padding:8px 15px; color:#efeaff;}
"""


class Controls(QPushButton):
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor('#181326' if self.underMouse() else '#0b0a10'))
        p.setPen(QPen(QColor('#7864aa' if self.underMouse() else '#494354'),1))
        p.drawEllipse(QRectF(1,1,42,42))
        p.setPen(QPen(QColor('#eeeaff'),1.25))
        for y,x in [(16,26),(22,18),(28,24)]:
            p.drawLine(13,y,31,y)
            p.drawEllipse(QPointF(x,y),2,2)
        p.end()


class Stage(QWidget):
    incoming=pyqtSignal(str)

    def phone_notice(self,text):
        self.notice(text)
        if self.win.isMinimized() or not self.win.isActiveWindow() or self.isHidden():
            from PyQt6.QtWidgets import QSystemTrayIcon
            from PyQt6.QtGui import QIcon
            if QSystemTrayIcon.isSystemTrayAvailable():
                if self.phone_tray is None:
                    self.phone_tray=QSystemTrayIcon(QIcon(str(Path(__file__).with_name("portrait.png"))),self)
                    self.phone_tray.setToolTip("JARVIS Link")
                    self.phone_tray.show()
                self.phone_tray.showMessage("JARVIS",text)

    def disconnect_phone(self):
        self.phone.forget()
        self.notice("Android companion disconnected")

    def __init__(self, win):
        super().__init__(win.centralWidget())
        self.phone_tray=self.phone=None
        self.incoming.connect(self.phone_notice)
        self.win, self.hud = win, win.hud
        self.settings = QSettings("JarvisAbhay","Vision")
        self.mode = self.settings.value("mode","wave")
        self.wave, self.face = None, None
        self.orb = Core()
        self.lab = None
        self.anchor = None
        self.can_paint = getattr(self.hud, "_on_screen", None)
        self.original = self.hud.hud_style
        self.t0 = time.monotonic()
        self.job = self.pending = self.note = ""
        self.until = 0
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet(STYLE)
        self.air = AirButton(self)
        self.air.setVisible(sys.platform=="win32")
        self.control = Controls(self)
        self.control.setFixedSize(44,44)
        self.control.setAccessibleName("JARVIS controls")
        self.control.setToolTip("Controls · F8 opens the full console")
        self.control.clicked.connect(self.menu)
        self.setGeometry(self.parent().rect())
        self.parent().installEventFilter(self)
        self.frame = QTimer(self)
        self.frame.timeout.connect(self.tick)
        self.jobs = QTimer(self)
        self.jobs.timeout.connect(self.poll)
        self.jobs.start(1400)
        self.shortcut = QShortcut(QKeySequence("F8"),win)
        self.shortcut.activated.connect(self.toggle)
        win._codejob_sig.connect(self.code_job)
        win._log_sig.connect(self.log)
        win._state_sig.connect(self.state)
        for signal in ("_content_sig","_video_open_sig","_image_open_sig",
                       "_quiz_sig","_review_sig","_reconfig_sig","_camera_sig"):
            getattr(win,signal).connect(self.console)
        win._cam_stream_sig.connect(lambda on: self.console() if on else None)
        # Start only after first-run setup has left the screen.
        self.hide()
        self.start_when_ready()

    def start_when_ready(self):
        if self.win._ready:
            self.enter()
        else:
            QTimer.singleShot(350,self.start_when_ready)

    def enter(self):
        if not self.win._ready:
            return
        self.original = self.hud.hud_style
        self.hud.hud_style = "face" if self.mode == "face" else "core"
        if self.can_paint:
            self.hud._on_screen = lambda: False
        self.setGeometry(self.parent().rect())
        self.show()
        self.raise_()
        self.setFocus()
        for name in ("_lock_screen","_confirm_overlay","_overlay","_remote_overlay"):
            overlay = getattr(self.win,name,None)
            if overlay is not None and overlay.isVisible():
                overlay.raise_()
        self.frame.start(48)
        self.poll()

    def console(self,*args):
        self.frame.stop()
        if self.can_paint:
            self.hud._on_screen = self.can_paint
        self.hud.hud_style = self.original
        self.hide()

    def toggle(self):
        if self.isHidden():
            self.enter()
        else:
            self.console()

    def eventFilter(self,obj,event):
        if event.type()==QEvent.Type.Resize and obj is self.parent():
            self.setGeometry(obj.rect())
        return False

    def resizeEvent(self,event):
        self.control.move(self.width()-72,23)
        self.air.move(self.width()-126,23)

    def tick(self):
        if self.win.isMinimized() or not self.isVisible():
            self.frame.setInterval(400)
            return
        fast = self.hud.speaking or self.hud._amp_disp>.04
        delay = 33 if fast else (125 if self.hud.state=="SLEEPING" else 63)
        if self.frame.interval()!=delay:
            self.frame.setInterval(delay)
        self.update()

    def state(self,state):
        if state in ("SLEEPING","LISTENING","MUTED"):
            self.hud._visemes = None
            self.hud._vis_i = None

    def choose(self,mode):
        if not self.isHidden():
            self.hud.hud_style = "face" if mode == "face" else "core"
        if mode != "face":
            self.face = None
        else:
            self.wave = None
        if mode != "wave": self.wave = None
        self.mode=mode
        self.settings.setValue("mode",mode)
        self.update()

    def notice(self,msg):
        self.note,self.until = msg[:88],time.monotonic()+4
        self.update()

    def log(self,msg):
        if msg.startswith("You:"):
            command=msg[4:].lower().strip(" .,!?" )
            if command.removeprefix("jarvis, ").removeprefix("jarvis ") in (
                    "stop hand gestures","turn off hand gestures","stop desktop gestures","turn off camera","close camera"):
                self.air.stop()
                return
            mode=view_command(msg[4:])
            if mode and mode.startswith("site/"):
                self.notice(launch(mode[5:], connected=True))
            elif mode=="lab":
                if self.lab is None:
                    self.open_lab()
                else:
                    self.notice("Science Lab is running in your browser")
            elif mode:
                self.choose(mode)
            elif (status := control(msg[4:])):
                self.notice(status)
        elif msg.startswith(("ERR:","SYS: I'm asleep","SYS: Interrupted")):
            self.notice(msg)

    def code_job(self,job):
        if not job:
            return
        status=job.get("status","")
        self.job = "" if job.get("finished") or status in (
            "done","failed","cancelled","error","completed") else "Code  ·  "+status
        self.poll()

    def poll(self):
        if self.isHidden() or self.win.isMinimized():
            return
        try:
            from core.tasks import desktop
            engine=desktop.engine()
            active=[str(t.get("title") or "Running task") for t in
                    (engine.list(40) if engine else []) if t.get("status")=="running"]
        except (ImportError,AttributeError,RuntimeError,OSError):
            active=[]
        workflow = sys.modules.get("features.workflow_jobs")
        if workflow and any(t.is_alive() for t in tuple(getattr(workflow, "_threads", {}).values())):
            active.append("Running workflow")
        if self.job:
            active.insert(0,self.job)
        self.pending = active[0][:48] if active else ""
        if len(active)>1:
            self.pending += f"   +{len(active)-1}"

    def mousePressEvent(self,event):
        if self.mode=="orb": self.anchor=event.position()

    def mouseMoveEvent(self,event):
        if self.mode=="orb" and self.anchor is not None:
            delta=event.position()-self.anchor
            self.anchor=event.position()
            self.orb.yaw+=delta.x()*.009
            self.orb.pitch+=delta.y()*.009

    def mouseReleaseEvent(self,event):
        self.anchor=None

    def wheelEvent(self,event):
        if self.mode=="orb":
            self.orb.zoom=max(.4,min(1.8,self.orb.zoom+event.angleDelta().y()/1200))

    def open_lab(self):
        from PyQt6.QtCore import QProcess, QProcessEnvironment
        if self.lab is not None:
            self.lab.kill()
            return
        self.lab=QProcess(self)
        env=QProcessEnvironment.systemEnvironment()
        assets=Path.cwd()/"features/_virtual_lab_assets/vendor"
        if not (assets/"hand_landmarker.task").is_file():
            assets=Path.cwd().parent/"standalone-assets/features/_virtual_lab_assets/vendor"
        env.insert("JARVIS_HAND_ASSETS",str(assets))
        env.insert("JARVIS_LAB_DATA",str(Path.cwd()/"mark-science-lab/data"))
        self.lab.setProcessEnvironment(env)
        self.lab.setProcessChannelMode(QProcess.ProcessChannelMode.ForwardedErrorChannel)
        self.lab.readyReadStandardOutput.connect(self.lab_messages)
        self.lab.finished.connect(self.lab_closed)
        self.lab.start(sys.executable,["-u",str(Path(__file__).resolve().parents[1]/"online/mark-science-lab/server.py"),"--open-browser","--vision"])

    def lab_closed(self,*args):
        self.lab.deleteLater()
        self.lab=None
        self.notice("Lab server stopped. Check port 8765 if it failed to open.")

    def lab_messages(self):
        import json
        while self.lab and self.lab.canReadLine():
            line=bytes(self.lab.readLine())
            if not line.startswith(b"GESTURE ") or self.isHidden():continue
            event=json.loads(line[8:])
            mode=event["mode"]
            if mode=="palm":
                self.win._do_interrupt()
            elif mode=="two":
                self.choose({"wave":"face","face":"orb","orb":"wave"}.get(self.mode,"wave"))
            elif self.mode=="orb":
                if mode=="rotate":
                    self.orb.yaw-=event["dx"]*5
                    self.orb.pitch+=event["dy"]*4
                elif mode=="drag":
                    for i,key in enumerate(("dx","dy")):
                        self.orb.offset[i]=max(-.3,min(.3,self.orb.offset[i]+event[key]*(-1 if i==0 else 1)))
                elif mode=="zoom":
                    self.orb.zoom=max(.4,min(1.8,self.orb.zoom*event["zoomFactor"]))
                elif mode=="fist":
                    self.orb.fixed=time.monotonic()-self.t0 if self.orb.fixed is None else None

    def menu(self):
        m=QMenu(self)
        m.setStyleSheet(STYLE)
        def item(title,cb):
            m.addAction(title).triggered.connect(lambda checked=False:cb())
        item("Particle wave" if self.mode=="face" else "Humanoid",
             lambda:self.choose("wave" if self.mode=="face" else "face"))
        if sys.platform=="win32" and not (self.air.active or self.air.busy):
            item("Practise hand gestures",lambda:self.air.start(practice=True))
        item("Holographic core",lambda:self.choose("orb"))
        if self.mode=="orb":
            item("Particle wave",lambda:self.choose("wave"))
        item("Stop lab server" if self.lab else "Science Lab…",self.open_lab)
        item("Unmute" if self.win._muted else "Mute",self.win._toggle_mute)
        item("Stop speaking",self.win._do_interrupt)
        m.addSeparator()
        item("Type or paste text…",self.compose)
        item("Attach file…",self.attach)
        if self.win._drop_zone.current_file():
            item("Remove attachment",self.clear)
        item("Pair phone…",self.win._open_remote)
        if self.phone:
            item("Find phone",lambda:self.notice(self.phone.request({"action":"find"})))
            item("Phone battery",lambda:self.notice(self.phone.request({"action":"battery"})))
            item("Disconnect Android",self.disconnect_phone)
        m.addSeparator()
        item("Full console   F8",self.console)
        item("Close JARVIS",self.win.close)
        m.exec(self.control.mapToGlobal(self.control.rect().bottomRight()))

    def clear(self):
        self.win._drop_zone.clear_file()
        self.win._current_file=None
        self.win._file_hint.clear()
        self.notice("Attachment removed")

    def attach(self):
        path,_=QFileDialog.getOpenFileName(self,"Attach file to Live session")
        if path and Path(path).is_file():
            self.win._drop_zone._set_file(path)
            self.notice("Attached  ·  "+Path(path).name)

    def compose(self):
        dlg=QDialog(self)
        dlg.setStyleSheet(STYLE)
        dlg.setWindowTitle("Message JARVIS")
        dlg.resize(540,280)
        layout=QVBoxLayout(dlg)
        entry=QPlainTextEdit()
        entry.setPlaceholderText("Type or paste your instructions…")
        layout.addWidget(entry)
        info=QLabel()
        info.setTextFormat(Qt.TextFormat.PlainText)
        def refresh():
            f=self.win._drop_zone.current_file()
            info.setText("Attached: "+Path(f).name if f else "Live sends submitted content to your configured provider.")
        refresh()
        layout.addWidget(info)
        row=QHBoxLayout()
        layout.addLayout(row)
        def send():
            value=entry.toPlainText().strip()
            if not value:
                return
            if len(value)>self.win._input.maxLength():
                info.setText("Too long. Attach the text as a file.")
                return
            if not self.win.on_text_command or self.hud.state=="SLEEPING":
                info.setText("Connect and wake JARVIS before sending.")
                return
            self.win._input.setText(value)
            self.win._send()
            dlg.accept()
        for text,fn in [("Attach file",lambda:(self.attach(),refresh())),("Send",send)]:
            b=QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        dlg.exec()

    def paintEvent(self,event):
        p=QPainter(self)
        try:
            p.fillRect(self.rect(),QColor("black"))
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            w,h=self.width(),self.height()
            t=time.monotonic()-self.t0
            if self.mode=="face" and self.face is None:
                try:
                    self.face=Face(self.hud._avatar)
                except Exception as exc:
                    print("Humanoid unavailable:",exc)
                    self.choose("wave")
                    self.notice("Humanoid unavailable · check mesh and portrait")
            p.setOpacity(.38 if self.win._muted else 1.)
            if self.mode=="face":
                self.face.paint(p,w,h*.88 if self.pending else h)
            elif self.mode=="orb":
                self.orb.paint(p,w,h,t,self.hud._amp_disp)
            else:
                if self.wave is None:
                    self.wave = Wave()
                self.wave.paint(p,w,h,t,self.hud._amp_disp,self.hud.state in ("THINKING","PROCESSING"))
            p.setOpacity(1.)
            p.setPen(QColor("#f1eff8"))
            font=QFont("Segoe UI")
            font.setPixelSize(19)
            p.setFont(font)
            p.drawText(35,52,"J  A  R  V  I  S")
            font.setPixelSize(14)
            p.setFont(font)
            if self.win._muted:
                p.drawText(35,78,"Mic off")
            if self.pending:
                width=min(w-56, max(320,p.fontMetrics().horizontalAdvance(self.pending)+90))
                left=(w-width)/2
                p.setBrush(QColor("#12101b"))
                p.setPen(QPen(QColor("#433452"),1))
                p.drawRoundedRect(QRectF(left,h-82,width,48),24,24)
                p.setPen(QColor("#f3eefa"))
                p.drawText(QPointF(left+42,h-54),self.pending)
                p.setPen(QPen(QColor("#b989ff"),2))
                p.drawArc(QRectF(left+15,h-66,16,16),int(-t*360*16),4100)
            if self.until>time.monotonic():
                p.setPen(QColor("#dbccff"))
                p.drawText(QRectF(8,h-118 if self.pending else h-54,w-16,32),
                           Qt.AlignmentFlag.AlignCenter,self.note)
        finally:
            p.end()
