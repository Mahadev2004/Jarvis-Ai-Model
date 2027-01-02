"""On-demand JARVIS controls. No persistent sidebar or application log."""
from PyQt6.QtWidgets import QFrame, QGridLayout, QVBoxLayout, QHBoxLayout, QPushButton, QLabel
from PyQt6.QtCore import Qt, QRectF, QObject, QRunnable, QThreadPool, pyqtSignal
from PyQt6.QtGui import QPainter, QPainterPath
from PyQt6.QtWidgets import QSlider, QScrollArea, QWidget
import glass
import os
import subprocess


class UpdateResult(QObject):
    received = pyqtSignal(str)


class UpdateQuery(QRunnable):
    def __init__(self):
        super().__init__()
        self.result = UpdateResult()

    def run(self):
        import github_update
        self.result.received.emit(github_update.check_only())


class SettingsSheet(QFrame):
    def __init__(self, stage):
        super().__init__(stage)
        self.stage=stage
        self.setObjectName("jarvisSettings")
        self.frost = None
        self.setStyleSheet("""
          QFrame#jarvisSettings { background:transparent; border:none; border-radius:18px; }
          QLabel { background:transparent; color:#eeedff; font:600 21px "Segoe UI"; }
          QLabel#category { color:#c4c7e4; font:600 10px "Segoe UI"; letter-spacing:2px; }
          QCheckBox { color:#e5e8ff; font:13px "Segoe UI"; padding:4px 0; }
          QPushButton { padding:6px 10px; background:transparent; color:#d1cfea;
                        border:none; border-radius:8px; text-align:left; font:14px "Segoe UI"; }
          QPushButton:hover, QPushButton:focus { background:#242639; color:#fff; }
          QPushButton#mode { background:rgba(12,16,40,108); color:#d6d6ef; text-align:center; font:13px "Segoe UI"; }
          QPushButton#mode:checked { background:rgba(213,210,255,65); border:1px solid rgba(238,233,255,100);color:white; }
        """)
        frame=QVBoxLayout(self)
        frame.setContentsMargins(10,12,10,12)
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea {background:transparent;border:none} QScrollBar:vertical {width:5px;background:transparent} QScrollBar::handle:vertical {background:#8588ad;border-radius:2px}")
        frame.addWidget(scroll)
        content=QWidget()
        scroll.setWidget(content)
        scroll.viewport().setAutoFillBackground(False)
        content.setAutoFillBackground(False)
        layout=QVBoxLayout(content)
        self.inner=content
        layout.setContentsMargins(8,0,8,0)
        layout.setSpacing(3)
        header=QHBoxLayout()
        import windows_icon
        from PyQt6.QtGui import QIcon
        self.logo = QLabel()
        self.logo.setAccessibleName("JARVIS waveform")
        self.logo.setPixmap(QIcon(str(windows_icon.ICON)).pixmap(32,32))
        header.addWidget(self.logo)
        header.addWidget(QLabel("Settings"))
        header.addStretch()
        close=QPushButton("×")
        close.setFixedWidth(36)
        close.setAccessibleName("Close settings")
        close.clicked.connect(self.hide)
        header.addWidget(close)
        layout.addLayout(header)
        def category(title):
            layout.addSpacing(9)
            caption=QLabel(title)
            caption.setObjectName("category")
            layout.addWidget(caption)
        category("APPEARANCE")
        row=QHBoxLayout()
        self.options={}
        for value,label in [("wave","Wave"),("face","Fragments"),("orb","Core")]:
            b=QPushButton(label)
            b.setObjectName("mode")
            b.setCheckable(True)
            b.clicked.connect(lambda checked=False,v=value:self.select(v))
            self.options[value]=b
            row.addWidget(b)
        layout.addLayout(row)
        category("GLASS")
        colors=QGridLayout()
        self.tints={}
        for index,name in enumerate(glass.TINTS):
            b=QPushButton(name)
            b.setObjectName("mode")
            b.setCheckable(True)
            b.clicked.connect(lambda checked=False,n=name:self.apply_tint(n))
            colors.addWidget(b,index//3,index%3)
            self.tints[name]=b
        layout.addLayout(colors)
        line=QHBoxLayout()
        caption=QLabel("Transparency")
        caption.setStyleSheet("font: 13px 'Segoe UI';")
        line.addWidget(caption)
        self.slider=QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName("Glass transparency")
        self.slider.setRange(25,130)
        self.slider.setValue(255-stage.opacity)
        import page_theme
        self.slider.sliderReleased.connect(lambda: page_theme.install().refresh())
        self.slider.setStyleSheet("QSlider::groove:horizontal {height:4px;background:#555873;border-radius:2px} QSlider::sub-page:horizontal {background:#c6c0ff;border-radius:2px} QSlider::handle:horizontal {background:#fff;width:14px;margin:-5px 0;border-radius:7px}")
        self.slider.valueChanged.connect(self.transparency)
        line.addWidget(self.slider)
        layout.addLayout(line)
        def item(label,fn):
            button=QPushButton(label)
            button.clicked.connect(lambda checked=False:(self.hide(),fn()))
            layout.addWidget(button)
            return button
        w=stage.win
        category("VOICE")
        item("Voice & identity",stage.voice_identity)
        item("Microphone and speakers",w._open_audio_devices)
        item("Voice and preferences",w._open_customize)
        item("AI providers",w._open_providers)
        self.wake=item("Hey Jarvis",w._toggle_wake_word)
        if os.name=='nt':
            from PyQt6.QtWidgets import QCheckBox,QMessageBox
            import signin
            from health import show_saved
            import github_update
            category("UPDATES")
            self.version_label = QLabel("Current version · " + github_update.version())
            self.version_label.setStyleSheet("color:#e0e6ff; font:600 14px 'Segoe UI'")
            layout.addWidget(self.version_label)
            self.check_button = QPushButton("Check for updates")
            self.check_button.setObjectName("mode")
            self.check_button.clicked.connect(self.check_updates)
            layout.addWidget(self.check_button)
            self.update_message = QLabel(github_update.status())
            self.update_message.setTextFormat(Qt.TextFormat.PlainText)
            self.update_message.setWordWrap(True)
            self.update_message.setStyleSheet("color:#c4c7e4; font:12px 'Segoe UI'")
            layout.addWidget(self.update_message)
            auto = QCheckBox("Update from GitHub at startup")
            paused = github_update.HOME / "paused"
            auto.setChecked(not paused.exists())
            def change_updates(enabled):
                try:
                    if enabled:
                        paused.unlink(missing_ok=True)
                    else:
                        github_update.atomic(paused,b"paused")
                    stage.notice("Updates enabled for next launch" if enabled else "Automatic updates paused")
                except OSError:
                    auto.setChecked(not paused.exists())
                    stage.notice("Could not change updates. Check folder permissions.")
            auto.clicked.connect(change_updates)
            layout.addWidget(auto)
            category("WINDOWS")
            self.diagnostics = item("System checks", lambda: show_saved(stage))
            self.pin_status = QLabel(getattr(windows_icon,"last_pin_status",""))
            self.pin_status.setWordWrap(True)
            self.pin_status.setStyleSheet("color:#c4c7e4; font:12px 'Segoe UI'")
            def repair_shortcut():
                try:
                    windows_icon.install(force=True)
                    windows_icon.last_pin_status = windows_icon.sync_pin(force=True)
                    self.pin_status.setText(windows_icon.last_pin_status)
                    QMessageBox.information(self,"JARVIS shortcut refreshed",
                        "The waveform icon is ready in Start. "+windows_icon.last_pin_status)
                except FileExistsError:
                    stage.notice("A different shortcut already uses the name JARVIS")
                except Exception:
                    stage.notice("Check Python and extract the full update, then retry")
            item("Repair shortcut", repair_shortcut)
            layout.addWidget(self.pin_status)
            self.above = QCheckBox("Keep widget above other apps")
            self.above.setChecked(stage.settings.value("widgetAboveApps", True, type=bool))
            self.above.toggled.connect(lambda on:stage.settings.setValue("widgetAboveApps",on))
            layout.addWidget(self.above)
            self.login=QCheckBox("Start as widget at sign-in")
            self.login.setChecked(signin.enabled())
            def change(checked):
                try:signin.set_enabled(stage,checked)
                except (OSError,subprocess.SubprocessError):
                    self.login.setChecked(signin.enabled())
                    QMessageBox.warning(self,'JARVIS','Unable to change the Windows Startup shortcut.')
            self.login.clicked.connect(change)
            layout.addWidget(self.login)
        category("ASSISTANT")
        item("Pair phone",w._open_remote)
        item("Link controls",stage.link_controls)
        item("Memory",w._open_memory_panel)
        item("Features",w._open_plugin_settings)
        item("Extensions",w._open_plugin_manager)
        item("Toggle morning briefing",w._toggle_brief)
        layout.addStretch()
        self.hide()

    def check_updates(self):
        self.check_button.setEnabled(False)
        self.update_message.setText("Checking GitHub…")
        job = UpdateQuery()
        job.result.received.connect(self.update_finished)
        QThreadPool.globalInstance().start(job)

    def update_finished(self,message):
        self.update_message.setText(message)
        self.check_button.setEnabled(True)

    def apply_tint(self,name):
        self.stage.tint=name
        self.stage.settings.setValue("glassTint",name)
        import page_theme
        page_theme.install().refresh()
        self.stage.wall=None
        if self.stage.projects is not None:
            self.stage.projects.apply_theme(self.stage)
        self.frost=None
        self.refresh()
        self.stage.update()
        self.update()

    def transparency(self,v):
        self.stage.opacity=255-v
        self.stage.settings.setValue("glassOpacity",255-v)
        self.stage.update()
        self.update()

    def capture(self):
        # Downsample once on open. Never capture other applications.
        if self.isHidden() and self.stage.isVisible():
            self.frost=self.stage.grab(self.geometry()).scaled(14,24,Qt.AspectRatioMode.IgnoreAspectRatio,Qt.TransformationMode.SmoothTransformation)

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect=QRectF(self.rect()).adjusted(1,1,-1,-1)
        path=QPainterPath()
        path.addRoundedRect(rect,22,22)
        p.setClipPath(path)
        if self.frost is not None:
            p.drawPixmap(self.rect(),self.frost)
        glass.surface(p,rect,self.stage.tint,min(242,self.stage.opacity+26),22)
        p.end()

    def select(self,value):
        self.stage.choose(value)
        self.refresh()

    def refresh(self):
        state=self.stage.win._wake_state() if getattr(self.stage.win,"wake_get_state",None) else {}
        label="On" if state.get("enabled") else "Off"
        self.wake.setText("Hey Jarvis · "+(label if state.get("ready") else "Set up"))
        if os.name=='nt':
            import signin
            self.login.setChecked(signin.enabled())
        for key,button in self.tints.items():
            button.setChecked(key==self.stage.tint)
        for key,button in self.options.items():
            button.setChecked(key==self.stage.mode)

    def position(self):
        width=min(362,self.stage.width()-32)
        height=min(self.stage.height()-96,self.inner.sizeHint().height()+28)
        self.setGeometry(self.stage.width()-width-24,min(79,self.stage.height()-height-14),width,height)
