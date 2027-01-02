"""Main JARVIS window and first-run flow, built before the window is shown."""
import sys
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QFrame, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
                             QLineEdit, QWidget, QComboBox)
from desktop import Stage
from compact import Compact
from PyQt6.QtWidgets import QApplication


class Connection(QFrame):
    def __init__(self, win, reconnect):
        super().__init__(win.centralWidget())
        self.win=win
        self.setObjectName("connection")
        self.setStyleSheet("""
        QFrame#connection { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 rgba(50,45,93,226),stop:1 rgba(12,16,37,232)); border:1px solid rgba(218,213,255,85); border-radius:22px; }
        QLabel { background:transparent; color:#babbd0; font:14px "Segoe UI"; }
        QLabel#eyebrow { color:#b69bff; font:600 11px "Segoe UI"; letter-spacing:3px; }
        QLabel#title { color:#f5f5ff; font:500 26px "Segoe UI"; }
        QLineEdit,QComboBox { color:#e8e7ff;background:#181b29;border:1px solid #33364b;
                              border-radius:10px;padding:10px;font:14px "Segoe UI"; }
        QLineEdit:focus { border-color:#977bf7; }
        QPushButton {background:#1d2030;border:none;color:#dbdbf0;border-radius:10px;
                     padding:11px 15px;font:14px "Segoe UI"; }
        QPushButton#connect {background:#c0acff;color:#140d27;font-weight:600;}
        QPushButton:hover {background:#353853;}
        QPushButton#connect:hover {background:#d6caff;}
        """)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(28,26,28,26)
        layout.setSpacing(12)
        def label(text,name=""):
            w=QLabel(text)
            w.setObjectName(name)
            w.setWordWrap(True)
            layout.addWidget(w)
            return w
        label("JARVIS   /   VOICE","eyebrow")
        label("Reconnect Gemini" if reconnect else "Connect your voice assistant","title")
        self.hint=label("The voice session needs a new connection. Check your key and internet connection."
                        if reconnect else "Enter your Google AI Studio key to use Gemini Live. Voice and relevant context are sent to Google.")
        self.key=QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("Gemini API key")
        self.key.setAccessibleName("Gemini API key")
        self.key.returnPressed.connect(self.submit)
        layout.addWidget(self.key)
        self.system=QComboBox()
        self.system.setAccessibleName("Operating system")
        for text,code in (("Windows","windows"),("macOS","mac"),("Linux","linux")):
            self.system.addItem(text,code)
        self.system.setCurrentIndex(0 if sys.platform=="win32" else 1 if sys.platform=="darwin" else 2)
        layout.addWidget(self.system)
        row=QHBoxLayout()
        local=QPushButton("Local setup")
        local.clicked.connect(lambda:self.finish(""))
        go=QPushButton("Connect Gemini")
        go.setObjectName("connect")
        go.clicked.connect(self.submit)
        row.addWidget(local)
        row.addWidget(go)
        layout.addLayout(row)

    def submit(self):
        key=self.key.text().strip()
        if not key:
            self.hint.setText("Enter a Gemini key or choose Local setup.")
            return
        self.finish(key)

    def finish(self,key):
        try:
            self.win._on_setup_done(key,self.system.currentData())
        except Exception:
            self.hint.setText("Could not save the connection. Check your local configuration.")
            return
        self.key.clear()
        self.win.stage.enter()
        self.deleteLater()


def build_window(base,start_widget=False):
    class JarvisWindow(base):
        def __init__(self,*args,**kwargs):
            import page_theme
            page_theme.install()
            self.compact=None
            self._widget_first=start_widget
            self._quitting=False
            self.stage=None
            super().__init__(*args,**kwargs)
            self.setWindowTitle("JARVIS")
            from windows_icon import decorate
            decorate(self)
            for timer in (self._metric_tmr,self._clock_tmr,self._apps_tmr):
                timer.stop()
            # Keep the engine's existing signal targets alive but remove its entire
            # dashboard from the window before JarvisUI calls show().
            engine_widgets=self.takeCentralWidget()
            engine_widgets.hide()
            self.stage=Stage(self)
            self.setCentralWidget(self.stage)
            self.engine_widgets=engine_widgets
            engine_widgets.setParent(self.stage)
            engine_widgets.hide()
            for child in (self._lock_screen,self._cam_preview,self._clipboard_panel):
                engine_widgets.removeEventFilter(child)
                child.setParent(self.stage)
                self.stage.installEventFilter(child)
            self.stage.mount()
            if not self._ready:
                self._show_setup()

        def show(self):
            if self._widget_first and self.stage is not None:
                self._widget_first=False
                if self._ready and self._overlay is None:
                    self.compact=Compact(self)
                    self.compact.present()
                    return
            super().show()

        def closeEvent(self, event):
            if self._quitting or self.stage is None or QApplication.instance().isSavingSession():
                super().closeEvent(event)
                return
            if self.compact is None:
                self.compact = Compact(self)
            event.ignore()
            self.stage.settings_popup.hide()
            if self.stage.personal is not None:
                self.stage.personal.suspend()
                self.stage.personal.hide()
            if self.stage.projects is not None:
                self.stage.projects.hide()
            if self.stage.air.orbit and (self.stage.air.busy or self.stage.air.active):
                self.stage.air.stop()
            self.compact.present()
            self.hide()

        def showEvent(self, event):
            super().showEvent(event)
            if self.compact is not None:
                self.compact.hide()
            if self.stage and self.stage.personal:
                from PyQt6.QtCore import QTimer
                QTimer.singleShot(0,self.stage.personal.show_saved_review)

        def quit_jarvis(self):
            self._quitting = True
            if self.compact is not None:
                self.compact.hide()
            self.close()
            QApplication.instance().quit()

        def _poll_apps(self):
            # The live app list only fed the retired side panel.
            pass

        def _start_boot(self):
            # The runtime schedules its decorative console animation on a timer.
            pass

        def _show_setup(self):
            if self.stage is None:
                return
            if self._overlay is None:
                self._overlay=Connection(self,self.stage.started)
            self.stage.settings_popup.hide()
            self._close_popups()
            self.stage.control.setEnabled(False)
            self.stage.air.setEnabled(False)
            self.stage.air.stop()
            self.stage.close_result()
            self.stage.position_cards()
            self._overlay.show()
            self._overlay.raise_()
            self._overlay.key.setFocus()
            if self._lock_screen.isVisible():
                self._lock_screen.raise_()

        def _reveal_below_hud(self,panel,want):
            if self.stage is not None:
                self.stage.result_ready(panel)

    return JarvisWindow
