"""Shared glass surfaces and a cached, locally drawn wallpaper for Vision."""
import math, time
import random
from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import (QColor, QPainter, QPen, QPixmap, QLinearGradient,
                         QRadialGradient, QPainterPath, QFont)

TINTS = {'Iris': ('#bd9dff','#7350ec','#489bf8'),
         'Ocean': ('#72e6ff','#117fa7','#4755eb'),
         'Mint': ('#89ffdc','#198679','#318fbf'),
         'Amber': ('#ffe2a2','#db8127','#ae464b'),
         'Rose': ('#ffc1dc','#c84e95','#7658d4'),
         'Ice': ('#f3faff','#738daa','#38679e'),
         'Ember': ('#ffad99','#c84178','#8835dd')}


def alpha(color, a):
    c = QColor(color)
    c.setAlpha(a)
    return c


def surface(p, rect, tint, opacity, radius):
    light, mid, cool = TINTS[tint]
    g = QLinearGradient(rect.topLeft(), rect.bottomRight())
    g.setColorAt(0, alpha(QColor(mid).darker(260), opacity))
    g.setColorAt(1, alpha('#090d21', opacity))
    rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
    rim.setColorAt(0, alpha('#ffffff', 144))
    rim.setColorAt(.42, alpha(light, 54))
    rim.setColorAt(1, alpha(cool, 113))
    p.setPen(QPen(rim,1))
    p.setBrush(g)
    p.drawRoundedRect(rect,radius,radius)
    shine = QLinearGradient(rect.topLeft(),rect.bottomLeft())
    shine.setColorAt(0,alpha('#ffffff',24))
    shine.setColorAt(1,alpha('#ffffff',3))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(shine)
    p.drawRoundedRect(rect.adjusted(1,1,-1,-1),radius-1,radius-1)


def backdrop(size, tint):
    light, mid, cool = TINTS[tint]
    img = QPixmap(size)
    img.fill(QColor('#06081a'))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size.width()/1200, size.height()/760)
    for x,y,r,col,a in [(1050,40,565,cool,80),(110,530,550,mid,125),
                        (1050,780,590,mid,65),(520,390,440,cool,30)]:
        g = QRadialGradient(x,y,r)
        g.setColorAt(0,alpha(col,a))
        g.setColorAt(1,alpha(col,0))
        p.fillRect(0,0,1200,760,g)
    rng = random.Random(11)
    for _ in range(460):
        p.setPen(QPen(alpha('#dadbff',rng.randrange(22,115)),rng.uniform(.4,1.7)))
        p.drawPoint(QPointF(rng.random()*1200,rng.random()*760))
    for flip in (False,True):
        p.save()
        if flip:
            p.translate(1200,760)
            p.rotate(180)
        for i in range(165):
            t=i/164
            path=QPainterPath(QPointF(-8,308+t*427))
            path.cubicTo(96+285*t,630-145*t,214,802-164*t,810-400*t,785)
            col=light if not flip else cool
            g=QLinearGradient(0,440,350,735)
            g.setColorAt(0,alpha(col,int(10+48*(1-t)**6)))
            g.setColorAt(.54,alpha(mid,12))
            g.setColorAt(1,alpha(mid,0))
            p.setPen(QPen(g,1.4))
            p.drawPath(path)
        p.restore()
    p.end()
    return img


def chrome(p,stage,w,h,t):
    tint=stage.tint
    light, mid, cool = TINTS[tint]
    for i,dy in enumerate((4,10,15,9,5)):
        p.setPen(QPen(QColor((cool,light,'#ffffff',light,cool)[i]),3,
                      Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
        p.drawLine(34+5*i,45-dy,34+5*i,45+dy)
    font=QFont('Segoe UI')
    font.setPixelSize(16)
    font.setWeight(QFont.Weight.DemiBold)
    p.setFont(font)
    p.setPen(QColor('#f7f6ff'))
    p.drawText(69,51,'J  A  R  V  I  S')
    if stage.pending or stage.until>time.monotonic() or stage.results.isVisible():
        return
    label=('Mic off' if stage.win._muted else 'Speaking' if stage.hud.speaking
           else str(stage.hud.state or 'Ready').replace('_',' ').capitalize())
    font.setPixelSize(13)
    font.setWeight(QFont.Weight.Medium)
    p.setFont(font)
    width=p.fontMetrics().horizontalAdvance(label)+72
    left=(w-width)/2
    surface(p,QRectF(left,h-73,width,42),tint,stage.opacity,21)
    p.setPen(QColor('#f7f6ff'))
    p.drawText(QPointF(left+49,h-47),label)
    for i in range(5):
        v=1 if stage.win._muted else 2+(2+6*min(1,stage.hud._amp_disp))*(1+math.sin(i*1.8+t*4))
        p.setPen(QPen(QColor(light),2.3,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(left+17+i*4,h-52-v),QPointF(left+17+i*4,h-52+v))
