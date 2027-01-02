"""Ephemeral, mirrored view of the same frames used for gesture inference."""
import base64
import time
from PyQt6.QtCore import Qt, QRect, QTimer
from PyQt6.QtGui import QColor, QPainter, QImage, QFont
from PyQt6.QtWidgets import QWidget


class CameraPreview(QWidget):
    def __init__(self, stage):
        super().__init__(stage)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.dismiss = QTimer(self)
        self.dismiss.setSingleShot(True)
        self.dismiss.timeout.connect(self.clear)
        self.clear()

    def clear(self):
        self.dismiss.stop()
        self.hide()
        self.image = QImage()
        self.action = self.status = self.mode = ""
        self.until = 0
        self.failed = False
        self.frames = 0
        self.tracked = False
        self.recognized = ""

    def place(self):
        stage = self.parentWidget()
        width = min(242, max(178, stage.width()//4))
        height = min(208, max(134, stage.height()//3))
        self.setGeometry(18, stage.height()-height-18, width, height)

    def message(self, text, failed=False):
        self.clear()
        self.failed = failed
        self.status = text
        self.place()
        self.show()
        self.raise_()
        self.update()
        if failed:
            self.dismiss.start(15000)

    def frame(self, packet, mode):
        try:
            _, count, data = packet.split(" ", 2)
            if count not in ("0", "1", "2") or len(data)>150000:
                return False
            image = QImage.fromData(base64.b64decode(data, validate=True), "JPEG")
        except ValueError:
            return False
        if image.isNull():
            return False
        self.frames += 1
        self.tracked |= count == "1" and mode != "Video"
        self.image = image
        self.mode = mode
        self.status = ("No hand in view", "Hand tracked", "Two hands" if mode=="Core" else "Show one hand")[int(count)]
        self.update()
        return True

    def event_label(self, msg):
        name = msg.partition(" ")[0]
        if name=="MOVE" and time.monotonic()<self.until:
            return
        label = {"MOVE":"Cursor", "DOWN":"Pinch held", "RIGHT":"Right click",
                 "ZOOM":"Zoom", "SPIN":"Rotate"}.get(name)
        if name=="DO":
            label = msg[3:].capitalize()
        if label:
            self.action = label
            self.recognized = label
            self.until = time.monotonic()+(.25 if name=="MOVE" else .9)
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setBrush(QColor(13,16,28,236))
        p.setPen(QColor(212,225,255,90))
        p.drawRoundedRect(self.rect().adjusted(1,1,-1,-1),14,14)
        accent = QColor("#ffbb85" if self.failed or self.mode=="Practice" else "#71ebc5")
        p.setPen(accent)
        p.setFont(QFont("Segoe UI",9,QFont.Weight.DemiBold))
        center = Qt.AlignmentFlag.AlignCenter
        if self.image.isNull():
            p.drawText(12,12,self.width()-24,26,center,"Camera unavailable" if self.failed else "Gesture camera")
            p.setPen(QColor("#eef2ff"))
            p.drawText(self.rect().adjusted(12,38,-12,-12),int(center) | int(Qt.TextFlag.TextWordWrap),self.status)
        else:
            box = self.rect().adjusted(6,6,-6,-32)
            size = self.image.size().scaled(box.size(),Qt.AspectRatioMode.KeepAspectRatio)
            target = QRect(0,0,size.width(),size.height())
            target.moveCenter(box.center())
            p.drawImage(target,self.image)
            label = self.action if time.monotonic()<self.until else self.status
            text = p.fontMetrics().elidedText(f"{self.mode}  ·  {label}",Qt.TextElideMode.ElideRight,self.width()-14)
            p.drawText(6,self.height()-32,self.width()-12,28,center,text)
        p.end()
