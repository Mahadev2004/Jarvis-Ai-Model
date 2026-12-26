"""On-demand JARVIS controls. No persistent sidebar or application log."""
from PyQt6.QtWidgets import QFrame, QVBoxLayout, QHBoxLayout, QPushButton, QLabel
from PyQt6.QtCore import Qt


class SettingsSheet(QFrame):
    def __init__(self, stage):
        super().__init__(stage)
        self.stage=stage
        self.setObjectName("jarvisSettings")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        self.setStyleSheet("""
          QFrame#jarvisSettings { background:#0f111b; border:1px solid #35364c; border-radius:18px; }
          QLabel { background:transparent; color:#eeedff; font:600 21px "Segoe UI"; }
          QLabel#category { color:#9d9ab8; font:600 10px "Segoe UI"; letter-spacing:2px; }
          QPushButton { padding:8px 10px; background:transparent; color:#d1cfea;
                        border:none; border-radius:8px; text-align:left; font:14px "Segoe UI"; }
          QPushButton:hover, QPushButton:focus { background:#242639; color:#fff; }
          QPushButton#mode { background:#1b1c2a; color:#a6a6bb; text-align:center; font:13px "Segoe UI"; }
          QPushButton#mode:checked { background:#403263; color:white; }
        """)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(18,14,18,18)
        layout.setSpacing(3)
        header=QHBoxLayout()
        header.addWidget(QLabel("Settings"))
        close=QPushButton("×")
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
        def item(label,fn):
            button=QPushButton(label)
            button.clicked.connect(lambda checked=False:(self.hide(),fn()))
            layout.addWidget(button)
        w=stage.win
        category("VOICE")
        item("Microphone and speakers",w._open_audio_devices)
        item("Voice and preferences",w._open_customize)
        item("AI providers",w._open_providers)
        item("Toggle wake word",w._toggle_wake_word)
        category("ASSISTANT")
        item("Pair phone",w._open_remote)
        item("Memory",w._open_memory_panel)
        item("Features",w._open_plugin_settings)
        item("Extensions",w._open_plugin_manager)
        item("Toggle morning briefing",w._toggle_brief)
        self.hide()

    def select(self,value):
        self.stage.choose(value)
        self.refresh()

    def refresh(self):
        for key,button in self.options.items():
            button.setChecked(key==self.stage.mode)

    def position(self):
        width=min(342,self.stage.width()-32)
        height=min(self.stage.height()-28,self.sizeHint().height())
        self.setGeometry(self.stage.width()-width-24,min(79,self.stage.height()-height-14),width,height)
