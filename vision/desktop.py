"""The JARVIS central widget. All widget work stays on the Qt thread."""
import sys
import glass
from sakha import view_command
from air_button import AirButton
from settings_sheet import SettingsSheet
from lab_sites import launch, control
import time
from pathlib import Path
from PyQt6.QtCore import pyqtSignal, Qt, QTimer, QSettings, QRectF, QPointF
from PyQt6.QtGui import QPainter, QColor, QPen, QFont, QShortcut, QKeySequence
from PyQt6.QtWidgets import (QWidget, QPushButton, QMenu, QDialog, QVBoxLayout,
                             QPlainTextEdit, QLabel, QHBoxLayout, QFileDialog)
from visual import Wave, Face, Core

STYLE = """
QMenu, QDialog, QPlainTextEdit { background:#121328; color:#f3f2ff; font-size:15px;
 border:1px solid #3c3457; padding:8px; }
QMenu::item {padding:9px 20px;}
QMenu::item:selected, QPushButton:hover {background:#35245d;}
QMenu::separator {height:1px; margin:4px; background:#302c44;}
QLabel {color:#dad4f2; padding:6px;}
QPushButton {background:rgba(104,107,172,72); border:1px solid rgba(223,220,255,80); border-radius:14px;
 font-size:14px; padding:8px 15px; color:#efeaff;}
"""


class Controls(QPushButton):
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        stage=self.parent()
        glass.surface(p,QRectF(1,1,42,42),stage.tint,220 if self.underMouse() else stage.opacity,21)
        p.setBrush(QColor("#262543"))
        p.setPen(QPen(QColor('#eeeaff'),1.25))
        for y,x in [(16,26),(22,18),(28,24)]:
            p.drawLine(13,y,31,y)
            p.drawEllipse(QPointF(x,y),2,2)
        p.end()


class Stage(QWidget):
    offline_notice=pyqtSignal(str)
    incoming=pyqtSignal(str)
    tool_call=pyqtSignal(dict)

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

    identity_request=pyqtSignal()
    def voice_identity(self):
        import voice_identity
        voice_identity.show(self)

    def link_controls(self):
        if not getattr(self,"phone",None):
            self.notice("Start Live to use JARVIS Link")
            return
        from link_ui import show_panel
        show_panel(self)

    def disconnect_phone(self):
        self.phone.forget()
        self.notice("Android companion disconnected")

    def __init__(self, win):
        super().__init__()
        self.phone_tray=self.phone=None
        self.offline_notice.connect(self.notice)
        self.incoming.connect(self.phone_notice)
        self.win, self.hud = win, win.hud
        self.settings = QSettings("JarvisAbhay","Vision")
        self.tint = self.settings.value("glassTint", "Iris")
        if self.tint not in glass.TINTS:
            self.tint = "Iris"
        self.opacity = max(125, min(230, self.settings.value("glassOpacity", 164, type=int)))
        self.wall = None
        self.mode = self.settings.value("mode","wave")
        if self.mode not in ("face","wave","orb"):
            self.mode="wave"
        self.wave, self.face = None, None
        self.orb = Core()
        self.lab = None
        self.anchor = None
        self.can_paint = getattr(self.hud, "_on_screen", None)
        self.started = False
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
        self.control.setToolTip("JARVIS controls · F8 for settings")
        self.control.clicked.connect(self.menu)
        self.result = None
        self.media = win._hud_cam_stack
        self.settings_popup=SettingsSheet(self)
        self.results = QPushButton("View result",self)
        self.results.setFixedSize(134,36)
        self.results.clicked.connect(self.open_result)
        self.results.hide()
        self.dismiss_result = QPushButton("Close",self)
        self.dismiss_result.setFixedSize(84,36)
        self.dismiss_result.clicked.connect(self.close_result)
        self.dismiss_result.hide()
        self.frame = QTimer(self)
        self.frame.timeout.connect(self.tick)
        self.jobs = QTimer(self)
        self.jobs.timeout.connect(self.poll)
        self.jobs.start(1400)
        self.shortcut = QShortcut(QKeySequence("F8"),win)
        self.shortcut.activated.connect(self.settings_menu)
        self.grabGesture(Qt.GestureType.PinchGesture)
        self.tool_call.connect(self.local_tool)
        self.personal=None
        self.personal_allowed=False
        self.watch_worker=None
        self.personal_key=QShortcut(QKeySequence("F10"),win)
        self.personal_key.activated.connect(self.open_personal)
        self.monitor=QTimer(self)
        self.monitor.timeout.connect(self.poll_personal)
        self.monitor.start(60000)
        self.recovery=QTimer(self)
        self.recovery.timeout.connect(self.resume_upgrade)
        self.recovery.start(2500)
        self.projects = None
        self.daily_worker = None
        self.reminders = QTimer(self)
        self.reminders.timeout.connect(self.check_reminders)
        self.reminders.start(15000)
        self.project_key = QShortcut(QKeySequence("F9"), win)
        self.project_key.activated.connect(self.open_projects)
        win._codejob_sig.connect(self.code_job)
        win._log_sig.connect(self.log)
        win._state_sig.connect(self.state)

    def mount(self):
        for panel in (self.win._content_panel,self.win._quiz_panel,self.media):
            panel.setParent(self)
            panel.hide()
        self.media.currentChanged.connect(self.media_changed)
        self.win._quiz_hide_sig.connect(self.quiz_closed)
        self.position_cards()
        self.enter()

    def enter(self):
        self.started = self.started or self.win._ready
        self.hud.hud_style = "face" if self.mode == "face" else "core"
        if self.can_paint:
            self.hud._on_screen = lambda: False
        self.show()
        self.control.setEnabled(self.win._ready)
        self.air.setEnabled(self.win._ready)
        if self.win._ready:
            self.setFocus()
        self.frame.start(48)
        self.poll()

    def position_cards(self):
        w,h=self.width(),self.height()
        self.settings_popup.position()
        self.wall = None
        self.control.move(w-72,23)
        self.air.move(w-126,23)
        self.air.preview.place()
        self.results.move((w-134)//2,h-70)
        self.dismiss_result.move(w-118,84)
        self.media.setGeometry(24,82,max(1,w-48),max(1,h-105))
        for panel in (self.win._content_panel,self.win._quiz_panel):
            panel.setGeometry(30,126,max(1,w-60),max(1,h-160))
        card=self.win._overlay
        if card is not None:
            width=min(448,w-44)
            height=max(340,card.sizeHint().height())
            card.setGeometry((w-width)//2,(h-height)//2,width,height)

    def resizeEvent(self,event):
        self.position_cards()

    def media_changed(self,index):
        if index:
            self.close_result()
        self.media.setVisible(index!=0)
        if not index and self.result is not None and self.win._ready:
            self.results.show()

    def result_ready(self,panel):
        if self.result is not None and self.result is not panel:
            self.close_result()
        self.result=panel
        import page_theme
        page_theme.install().apply(panel)
        if self.win._ready and self.media.isHidden() and self.dismiss_result.isHidden():
            self.results.setText("Open quiz" if panel is self.win._quiz_panel else "View result")
            self.results.show()

    def quiz_closed(self):
        if self.result is self.win._quiz_panel:
            self.close_result()
            self.result=None
            self.results.hide()

    def open_result(self):
        if self.result is None or not self.win._ready or self.win._lock_screen.isVisible():
            return
        self.results.hide()
        self.result.show()
        self.dismiss_result.show()

    def close_result(self):
        self.win._content_panel.hide()
        self.win._quiz_panel.hide()
        self.dismiss_result.hide()
        self.results.hide()

    def check_reminders(self):
        if not self.win._ready or not self.win._lock_screen.isHidden() or self.win._overlay is not None:
            return
        import sqlite3, os
        from project_hub import Notebook
        from operations import due_now
        db=Path(os.getenv("LOCALAPPDATA") or Path.home())/"JarvisAbhay"/"projects.sqlite3"
        if db.is_file():
            try:
                for task in due_now(Notebook(db),int(time.time())):
                    self.phone_notice(task["project"]+" · "+task["body"][:88])
                if not self.daily_worker or not self.daily_worker.is_alive():
                    from threading import Thread
                    def local_jobs():
                        from native_workspace import run_due
                        try:
                            for project in run_due(Notebook(db),int(time.time())):
                                self.incoming.emit(project+" · Daily review ready in F9")
                        except (OSError,sqlite3.Error,ValueError):
                            self.incoming.emit("Check daily reviews in Projects")
                    self.daily_worker=Thread(target=local_jobs,daemon=True)
                    self.daily_worker.start()
            except (sqlite3.Error,OSError):
                self.notice("Reminder storage unavailable")

    def ready_personal(self):
        return self.win._ready and self.win._lock_screen.isHidden() and self.win._overlay is None

    def local_tool(self,req):
        if not self.ready_personal():return
        compact=getattr(self.win,'compact',None)
        if compact and compact.isVisible():compact.restore()
        self.open_personal()
        ui=self.personal
        page={'personal':0,'pilot':1,'automation':2,'accounts':3,'devices':4}.get(req['action'],5)
        ui.tabs.setCurrentIndex(page)
        if page==1:ui.goal.setPlainText(req.get('text',''))
        if page==5:
            import tool_center
            ui.safe(lambda:tool_center.dispatch(ui,req))

    def open_personal(self,*,background=False):
        if not self.ready_personal():return
        self.personal_allowed=True
        if self.personal is None:
            from personal_ui import Center
            self.personal=Center(self)
        self.personal.safe(self.personal.reload)
        if background:return
        self.personal.show()
        self.personal.raise_()
        self.personal.activateWindow()

    def resume_upgrade(self):
        compact=getattr(self.win,'compact',None)
        if not self.ready_personal() or not (self.win.isVisible() or (compact and compact.isVisible())):return
        if self.personal is not None and self.personal.busy:return
        import tool_center
        self.recovery.stop()
        try:tool_center.recover(self)
        except Exception:self.notice('Could not read saved upgrade. Check local storage.')

    def poll_personal(self):
        self.personal_allowed=self.ready_personal()
        if not self.personal_allowed or self.watch_worker and self.watch_worker.is_alive():return
        from threading import Thread
        import os
        db=Path(os.getenv('LOCALAPPDATA') or Path.home())/'JarvisAbhay'/'projects.sqlite3'
        if not db.exists():return
        def poll():
            import personal,project_hub
            try:
                jobs=personal.Jobs(project_hub.Notebook(db))
                jobs.tick(personal.event,self.incoming.emit)
            except Exception:self.incoming.emit('Check F10 automation settings')
        self.watch_worker=Thread(target=poll,daemon=True)
        self.watch_worker.start()

    def open_projects(self):
        if not self.win._ready or not self.win._lock_screen.isHidden() or self.win._overlay is not None:
            return
        if self.projects is None:
            import sqlite3
            from projects_ui import Projects
            try:
                self.projects = Projects(self)
            except (OSError, sqlite3.Error):
                self.notice("Project storage unavailable")
                return
        self.projects.guard(self.projects.reload)
        self.projects.show()
        self.projects.raise_()
        self.projects.activateWindow()

    def settings_menu(self):
        if not self.win._ready or self.win._lock_screen.isVisible():
            return
        if self.settings_popup.isVisible():
            self.settings_popup.hide()
            return
        self.win._close_popups()
        self.settings_popup.refresh()
        self.settings_popup.position()
        self.settings_popup.capture()
        self.settings_popup.show()
        self.settings_popup.raise_()

    def tick(self):
        self.personal_allowed=self.ready_personal()
        if self.personal is not None:
            if not self.personal_allowed:
                self.personal.suspend()
                self.personal.hide()
        if self.projects is not None and self.projects.isVisible() and (
                not self.win._lock_screen.isHidden() or self.win._overlay is not None):
            self.projects.hide()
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
        if (self.air.active or self.air.busy) and (mode=="orb") != (self.mode=="orb"):
            self.air.stop()
        if not self.isHidden():
            self.hud.hud_style = "face" if mode == "face" else "core"
        if mode != "face":
            self.face = None
        else:
            self.wave = None
        if mode != "wave": self.wave = None
        self.mode=mode
        self.settings.setValue("mode",mode)
        self.settings_popup.refresh()
        self.update()

    def notice(self,msg):
        self.note,self.until = msg[:88],time.monotonic()+4
        self.update()

    def log(self,msg):
        if msg.startswith("You:"):
            command=msg[4:].lower().strip(" .,!?" )
            if command.removeprefix("jarvis, ").removeprefix("jarvis ") in (
                    "stop hand mouse","turn off hand mouse","stop hand gestures","turn off hand gestures","stop desktop gestures","turn off camera","close camera"):
                self.air.stop()
                return
            spoken=command.removeprefix("jarvis, ").removeprefix("jarvis ")
            if spoken in ("learn my voice","test my voice","forget my voice","open voice id","open voice settings"):
                if self.ready_personal():self.voice_identity()
                return
            if spoken in ("start hand mouse","turn on hand mouse","practise hand mouse","practice hand mouse",
                          "start hand gestures","turn on hand gestures","practice hand gestures","practise hand gestures",
                          "start automatic gestures","start auto gestures"):
                if self.ready_personal():self.air.start(practice=spoken.startswith("pract"))
                return
            if spoken in ("open personal","open automations","open connected accounts","open continuous pilot"):
                if not self.ready_personal():return
                widget=getattr(self.win,"compact",None)
                if widget and widget.isVisible():widget.restore()
                self.open_personal()
                self.personal.tabs.setCurrentIndex({"open continuous pilot":1,"open automations":2,"open connected accounts":3}.get(spoken,0))
                return
            if spoken=="stop pilot":
                if self.personal:self.personal.stop.set()
                if self.projects:
                    self.projects.stop.set()
                return
            if command in ("jarvis, open pilot", "jarvis open pilot", "open pilot", "pilot mode"):
                if self.win._ready and self.win._lock_screen.isHidden() and self.win._overlay is None:
                    widget=getattr(self.win,"compact",None)
                    if widget and widget.isVisible():
                        widget.restore()
                    self.open_projects()
                    if self.projects:
                        self.projects.operation.setCurrentText("Pilot routine")
                        self.projects.state.setText("Enter actions in the editor, one per line. Review with Run…")
                return
            mode=view_command(msg[4:])
            compact = getattr(self.win, "compact", None)
            if mode in ("maximize", "widget") or (compact and compact.isVisible() and
                    mode in ("projects", "settings", "controls", "write", "attach", "face", "wave", "orb")):
                if not self.win._ready or not self.win._lock_screen.isHidden() or self.win._overlay is not None:
                    return
                if mode == "widget":
                    if self.win.isVisible():
                        self.win.close()
                    return
                if compact and compact.isVisible():
                    compact.restore()
                if mode == "maximize":
                    self.win.showMaximized()
                    return
            if mode and mode.startswith("site/"):
                self.notice(launch(mode[5:], connected=True))
            elif mode=="projects":
                self.open_projects()
            elif mode=="settings":
                self.settings_menu()
            elif mode=="controls":
                self.menu()
            elif mode=="attach":
                self.attach()
            elif mode=="write":
                self.compose()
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

    def keyPressEvent(self,event):
        if self.mode=="orb" and self.win._ready and self.win._lock_screen.isHidden() and self.win._overlay is None:
            key=event.key()
            if key==Qt.Key.Key_R:
                self.orb=Core()
                return
            if key in (Qt.Key.Key_Plus,Qt.Key.Key_Equal,Qt.Key.Key_Minus):
                self.orb.zoom=max(.4,min(1.8,self.orb.zoom*(.9 if key==Qt.Key.Key_Minus else 1.1)))
                return
            if key==Qt.Key.Key_G and not event.isAutoRepeat():
                self.air.toggle()
                return
        super().keyPressEvent(event)

    def event(self,event):
        from PyQt6.QtCore import QEvent
        if event.type()==QEvent.Type.Gesture and getattr(self,'mode',None)=='orb':
            pinch=event.gesture(Qt.GestureType.PinchGesture)
            if pinch:
                self.orb.zoom=max(.4,min(1.8,self.orb.zoom*pinch.scaleFactor()))
                event.accept(pinch)
                return True
        return super().event(event)

    def mousePressEvent(self,event):
        self.settings_popup.hide()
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
        if not self.win._ready or self.win._lock_screen.isVisible():
            return
        self.settings_popup.hide()
        m=QMenu(self)
        m.setStyleSheet(STYLE)
        def item(title,cb):
            m.addAction(title).triggered.connect(lambda checked=False:cb())
        item("Particle wave" if self.mode=="face" else "Humanoid",
             lambda:self.choose("wave" if self.mode=="face" else "face"))
        if sys.platform=="win32" and not (self.air.active or self.air.busy):
            item("Automatic hand controls",lambda:self.air.start())
            item("Practise automatic gestures",lambda:self.air.start(practice=True))
            item("Swipes only",lambda:self.air.start(mouse=False))
            item("Classic hand mouse",lambda:self.air.start(mouse=True))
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
        item("Link controls",self.link_controls)
        if self.phone:
            item("Find phone",lambda:self.notice(self.phone.request({"action":"find"})))
            item("Phone battery",lambda:self.notice(self.phone.request({"action":"battery"})))
            item("Disconnect Android",self.disconnect_phone)
        m.addSeparator()
        if self.result is not None:
            item("Latest result",self.open_result)
        item("Projects   F9",self.open_projects)
        item("Settings   F8",self.settings_menu)
        item("Background widget",self.win.close)
        item("Quit JARVIS",self.win.quit_jarvis)
        m.exec(self.control.mapToGlobal(self.control.rect().bottomRight()))
        m.deleteLater()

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
            if self.wall is None or self.wall.size()!=self.size():
                self.wall=glass.backdrop(self.size(),self.tint)
            p.drawPixmap(0,0,self.wall)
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
            p.save()
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Screen)
            p.setOpacity(.38 if self.win._muted else 1.)
            if self.mode=="face":
                p.translate(0,h*.045)
                self.face.paint(p,w,h*.82)
            elif self.mode=="orb":
                self.orb.paint(p,w,h,t,self.hud._amp_disp,self.tint)
            else:
                if self.wave is None:
                    self.wave = Wave()
                self.wave.paint(p,w,h,t,self.hud._amp_disp,self.hud.state in ("THINKING","PROCESSING"))
            p.restore()
            glass.chrome(p,self,w,h,t)
            font=QFont("Segoe UI")
            font.setPixelSize(14)
            p.setFont(font)
            if self.pending:
                width=min(w-56, max(320,p.fontMetrics().horizontalAdvance(self.pending)+90))
                left=(w-width)/2
                glass.surface(p,QRectF(left,h-82,width,48),self.tint,self.opacity,24)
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
