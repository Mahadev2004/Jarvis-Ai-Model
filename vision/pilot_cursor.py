"""Non-interactive pointer overlay. No screenshots or input capture."""
from PyQt6.QtCore import Qt,QTimer,QPoint
from PyQt6.QtGui import QPainter,QColor,QPolygon,QPen
from PyQt6.QtWidgets import QWidget,QApplication


class Cursor(QWidget):
    def __init__(self):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.WindowStaysOnTopHint|
            Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowTransparentForInput|Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(90,52)
        self.expire=QTimer(self)
        self.expire.setSingleShot(True)
        self.expire.timeout.connect(self.hide)

    def mark(self,x,y):
        origin=QApplication.primaryScreen().geometry().topLeft()
        self.move(origin+QPoint(x-3,y-3))
        self.show()
        self.expire.start(650)

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#ffffff"),1))
        p.setBrush(QColor("#c32c65"))
        p.drawPolygon(QPolygon([QPoint(3,3),QPoint(11,31),QPoint(16,17),QPoint(31,12)]))
        p.drawRoundedRect(20,19,58,23,8,8)
        p.drawText(29,35,"PILOT")
        p.end()
