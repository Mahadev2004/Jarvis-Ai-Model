"""Draggable background controller with a saved always-on-top preference."""
import math
import glass
from PyQt6.QtCore import Qt, QTimer, QRectF, QPointF, QPoint, QSettings
from PyQt6.QtGui import QColor, QPainter, QPen, QLinearGradient
from PyQt6.QtWidgets import QWidget, QPushButton, QMenu, QApplication


class Icon(QPushButton):
    def __init__(self, parent, x, kind, label, action):
        super().__init__(parent)
        self.kind = kind
        self.setGeometry(round(x*288/344), 14, 30, 30)
        self.setAccessibleName(label)
        self.setToolTip(label)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(action)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(30/36, 30/36)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(glass.TINTS[self.parent().win.stage.tint][0] if self.kind == 'expand' else '#45b49ded' if self.underMouse() or self.hasFocus() else '#18cec2ff'))
        p.drawEllipse(0, 0, 36, 36)
        p.setPen(QPen(QColor('#231933' if self.kind == 'expand' else '#f4efff'), 1.6,
                      Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        if self.kind == 'mic':
            p.drawRoundedRect(15, 9, 6, 12, 3, 3)
            p.drawArc(11, 11, 14, 14, 180*16, 180*16)
            p.drawLine(18, 25, 18, 28)
            if self.parent().win._muted:
                p.setPen(QPen(QColor('#ff9eac'), 2))
                p.drawLine(9, 9, 27, 27)
        elif self.kind == 'stop':
            p.setBrush(QColor('#f4efff'))
            p.drawRoundedRect(13, 13, 10, 10, 2, 2)
        elif self.kind == 'more':
            p.setBrush(QColor('#f4efff'))
            for x in (12, 18, 24):
                p.drawEllipse(QPointF(x, 18), 1, 1)
        else:
            for x, y, d in [(25, 11, -6), (11, 25, 6)]:
                p.drawLine(x, y, x+d, y)
                p.drawLine(x, y, x, y-d)
                p.drawLine(x, y, x+d, y-d)
        p.end()


class Compact(QWidget):
    def __init__(self, win):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.win = win
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle('JARVIS')
        self.setWindowIcon(win.windowIcon())
        self.setFixedSize(288, 58)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.drag_offset = None
        self.prefs = QSettings("JarvisAbhay", "Vision")
        self.saved = self.prefs.value("widgetPosition")
        if not isinstance(self.saved, QPoint):
            self.saved = None
        self.status = "Ready"
        self.mic = Icon(self, 160, 'mic', 'Mute', self.mute)
        self.stop = Icon(self, 203, 'stop', 'Stop speaking', win._do_interrupt)
        self.more = Icon(self, 246, 'more', 'More controls', self.menu)
        self.expand = Icon(self, 292, 'expand', 'Maximize JARVIS', lambda: self.restore())
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.sync)
        self.phase = 0
        self.target = None
        QApplication.instance().screenRemoved.connect(self.screen_removed)

    def screen_removed(self, screen):
        if screen == self.target:
            self.place(QApplication.primaryScreen())

    def place(self, screen):
        if screen != self.target:
            if self.target is not None:
                self.target.availableGeometryChanged.disconnect(self.anchor)
            self.target = screen
            screen.availableGeometryChanged.connect(self.anchor)
        self.anchor()

    def anchor(self):
        r = self.target.availableGeometry()
        if self.saved is not None:
            self.move(self.bounded(self.saved, r))
            return
        self.move(max(r.left(), r.right()+1-self.width()-20),
                  max(r.top(), r.bottom()+1-self.height()-18))

    def bounded(self, pos, rect):
        return QPoint(max(rect.left(), min(pos.x(), rect.right()+1-self.width())),
                      max(rect.top(), min(pos.y(), rect.bottom()+1-self.height())))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_offset = event.globalPosition().toPoint() - self.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.drag_offset is None or not event.buttons() & Qt.MouseButton.LeftButton:
            return
        cursor = event.globalPosition().toPoint()
        screen = QApplication.screenAt(cursor) or self.target
        self.saved = self.bounded(cursor-self.drag_offset, screen.availableGeometry())
        self.place(screen)

    def mouseReleaseEvent(self, event):
        if self.drag_offset is not None and self.saved is not None:
            self.prefs.setValue("widgetPosition", self.saved)
        self.drag_offset = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def present(self):
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,
                           self.prefs.value("widgetAboveApps", True, type=bool))
        screen = QApplication.screenAt(self.saved) if self.saved is not None else None
        if screen is None:
            self.saved = None
        self.place(screen or self.win.screen() or QApplication.primaryScreen())
        self.sync()
        self.showNormal()
        self.raise_()
        self.timer.start(125)

    def hideEvent(self, event):
        self.drag_offset = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.timer.stop()
        super().hideEvent(event)

    def closeEvent(self, event):
        event.ignore()
        self.win.quit_jarvis()

    def restore(self, maximized=True):
        self.win.showMaximized() if maximized else self.win.showNormal()
        self.hide()
        self.win.raise_()
        self.win.activateWindow()

    def mouseDoubleClickEvent(self, event):
        self.restore()

    def allowed(self):
        return self.win._ready and self.win._overlay is None and self.win._lock_screen.isHidden()

    def mute(self):
        if self.allowed():
            self.win._toggle_mute()
            self.sync()

    def sync(self):
        allowed = self.allowed()
        self.mic.setEnabled(allowed)
        self.stop.setEnabled(allowed)
        label = 'Unmute' if self.win._muted else 'Mute'
        self.mic.setToolTip(label)
        self.mic.setAccessibleName(label)
        panel=self.win.stage.personal
        self.status = ('Open to continue' if not allowed else
                       'Review ready' if panel and panel.saved_review else
                       'Resuming' if panel and panel.recovering else
                       'Review request' if self.win._confirm_overlay is not None else
                       'Mic off' if self.win._muted else
                       'Speaking' if self.win.hud.speaking else
                       str(self.win.hud.state or 'Ready').replace('_', ' ').capitalize())
        import speaker,time
        result,stamp=speaker.last_result
        if allowed and speaker.required() and not self.win._muted and time.monotonic()-stamp<3:
            self.status=result
        self.mic.setToolTip(label+(" · Voice ID on" if speaker.required() else " · Voice ID off"))
        self.phase += .45
        self.update()

    def menu(self):
        menu = QMenu(self)
        menu.setStyleSheet(self.win.stage.styleSheet())
        normal = menu.addAction('Open window')
        settings = menu.addAction('Settings')
        settings.setEnabled(self.allowed())
        menu.addSeparator()
        quit_action = menu.addAction('Quit JARVIS')
        action = menu.exec(self.more.mapToGlobal(self.more.rect().topLeft()))
        menu.deleteLater()
        if action == quit_action:
            self.win.quit_jarvis()
        elif action in (normal, settings):
            self.restore(False)
            if action == settings and not self.win.stage.settings_popup.isVisible():
                self.win.stage.settings_menu()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(288/344, 58/70)
        stage = self.win.stage
        glass.surface(p, QRectF(1, 1, 342, 68), stage.tint, stage.opacity-28, 24)
        light,mid,cool=glass.TINTS[stage.tint]
        for i, col in enumerate((light,light,'#ffffff',light,cool,light,light)):
            a = (2 if self.win._muted else 3+(1+math.cos((i-3)*.86))*(4+3*math.sin(self.phase+i)))
            p.setPen(QPen(QColor(col), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(19+i*4.5, 35-a), QPointF(19+i*4.5, 35+a))
        f = p.font()
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor('#faf7ff'))
        p.drawText(60, 31, 'J A R V I S')
        f.setPixelSize(12)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor('#f1edff'))
        p.drawText(60, 49, p.fontMetrics().elidedText(self.status, Qt.TextElideMode.ElideRight, 97))
        p.end()
