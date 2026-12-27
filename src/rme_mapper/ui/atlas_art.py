"""Scalable landscape illustration for the project launcher and About."""
from __future__ import annotations

from math import sin,cos
from random import Random
from PySide6.QtCore import Qt,QPointF,QRectF
from PySide6.QtGui import (QColor,QLinearGradient,QPainter,QPainterPath,QPen,QPolygonF,QRadialGradient,
    QPixmap)
from PySide6.QtWidgets import QFrame,QWidget,QSizePolicy


def gradient(x,y,x2,y2,colors):
    g=QLinearGradient(x,y,x2,y2)
    for i,c in enumerate(colors):
        g.setColorAt(i/(len(colors)-1),QColor(c))
    return g


def landscape(p,width,height):
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(width/1100,height/285)
    rand=Random(311)
    p.fillRect(QRectF(0,0,1100,285),gradient(500,0,510,210,["#485ab4","#938ad5","#ffb5a2","#ffe5ae"]))
    p.setPen(Qt.NoPen)
    glow=QRadialGradient(814,109,184)
    glow.setColorAt(0,QColor(255,230,167,235))
    glow.setColorAt(.65,QColor(255,181,137,72))
    glow.setColorAt(1,QColor(255,181,137,0))
    p.setBrush(glow)
    p.drawEllipse(QPointF(814,109),184,184)
    p.setBrush(QColor("#ffebba"))
    p.drawEllipse(QPointF(814,109),41,41)
    def poly(pts,color):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color) if isinstance(color,str) else color)
        p.drawPolygon(QPolygonF([QPointF(*pt) for pt in pts]))
    for i in range(31):
        x=rand.randint(400,1100)
        y=rand.randint(50,148)
        length=rand.randint(16,123)
        poly([(x,y),(x+length*.27,y-2.5),(x+length,y),(x+length*.68,y+1)],QColor(255,222,191,70))
    def ridge(anchors,color,rough=3):
        pts=[]
        for (x,y),(u,v) in zip(anchors,anchors[1:]):
            for dx in range(0,u-x,4):
                dy=rand.uniform(-rough,rough)*min(1,dx/8,(u-x-dx)/8)
                pts.append((x+dx,y+dy+(v-y)*dx/(u-x)))
        poly(pts+[anchors[-1],(1100,290),(0,290)],color)
    ridge([(0,90),(390,101),(503,71),(659,135),(702,115),(778,137),(856,109),(905,121),
           (977,72),(1020,98),(1100,87)],"#a885bb")
    ridge([(0,86),(320,89),(408,134),(488,97),(519,108),(608,42),(633,66),(651,57),(756,150),
           (840,167),(986,106),(1054,48),(1100,79)],gradient(620,55,620,194,["#595aab","#8277bd"]))
    poly([(479,137),(608,42),(583,91),(571,84),(559,100),(551,95)],"#f7c5c6")
    poly([(608,42),(640,92),(608,76),(598,94),(584,110)],"#c3aedf")
    poly([(613,102),(651,57),(632,98),(624,91),(596,134)],"#fbd4c8")
    poly([(651,57),(711,110),(683,96),(674,101)],"#b6a1d6")
    poly([(950,141),(1054,48),(1032,97),(1023,84)],"#f6b8bf")
    ridge([(0,85),(300,70),(430,131),(522,102),(634,158),(698,143),(809,192),(941,138),(1010,118),
           (1100,72)],"#4e589c",2)
    ridge([(0,120),(400,93),(460,122),(560,148),(658,193),(793,197),(939,153),(1024,144),(1100,110)],"#374f89",2)
    poly([(400,190),(1100,190),(1100,290),(400,290)],gradient(750,190,750,282,["#a69bdb","#637fc8","#3d61a0"]))
    for i in range(115):
        y=rand.uniform(190,285)
        x=rand.gauss(811,34+(y-190)*.46)
        p.setPen(QPen(QColor(255,216,185,rand.randint(35,145)),rand.choice([.65,1,1.8])))
        p.drawLine(QPointF(x,y),QPointF(x+rand.uniform(4,27),y))
    def shore(points,ink,scale):
        poly(points+[(1100,290),(0,290)],ink)
        for (x,y),(u,v) in zip(points,points[1:]):
            for xx in range(x,u,3):
                if 728<xx<900:
                    continue
                h=scale*rand.uniform(5,37)*min(1,abs((xx-812)/230))
                yy=y+(v-y)*(xx-x)/(u-x)
                poly([(xx-h*.25,yy+3),(xx,yy-h),(xx+h*.24,yy+3)],ink)
    shore([(0,72),(320,119),(478,166),(578,185),(719,213),(476,221),(856,302),(1100,305)],"#253d70",.77)
    shore([(0,290),(900,285),(1027,234),(854,212),(972,190),(1100,133)],"#203467",.98)
    shore([(0,140),(447,178),(551,230),(669,250),(736,285),(939,292),(1100,206)],"#142950",1.4)
    for x,y,size in [(512,253,75),(560,255,48),(1059,242,94),(1016,268,69),(993,259,45),(580,260,40)]:
        for i in range(4):
            h=size*(.35+.17*i)
            poly([(x-.22*h,y-size+.92*h),(x,y-size+i*h*.13),(x+.22*h,y-size+.92*h)],"#142950")
    p.fillRect(QRectF(0,0,740,290),gradient(0,0,713,0,["#111e41","#f5192850","#b8233364","#00223355"]))
    p.setPen(QPen(QColor(167,197,255,35),.9))
    p.setBrush(Qt.NoBrush)
    for i in range(26):
        line=QPainterPath(QPointF(-20,122+9*i))
        line.cubicTo(105,40+11*i,321,195+i*8,362+7*i,-30)
        p.drawPath(line)
    p.setPen(QPen(QColor("#ffdc99"),2,Qt.DashLine,Qt.RoundCap))
    trail=QPainterPath(QPointF(496,232))
    trail.cubicTo(605,235,550,171,663,166)
    trail.cubicTo(708,164,730,146,702,121)
    p.drawPath(trail)
    p.setPen(QPen(QColor("#fff6e2"),2.4))
    p.setBrush(QColor("#ffad6e"))
    for v in (0,.43,.75):
        p.drawEllipse(trail.pointAtPercent(v),4,4)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255,244,217,60))
    p.drawEllipse(QPointF(702,121),18,9)
    pin=QPainterPath(QPointF(702,121))
    pin.cubicTo(702,120,685,105,685,95)
    pin.arcTo(QRectF(685,78,34,34),180,-180)
    pin.cubicTo(719,105,702,120,702,121)
    p.fillPath(pin,QColor("#ffca7b"))
    p.setBrush(QColor("#3b4275"))
    p.drawEllipse(QPointF(702,95),6,6)
    p.restore()


class Panorama(QFrame):
    def __init__(self,parent=None,rounded=True):
        super().__init__(parent)
        self.rounded=rounded
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        self.cache=None

    def paintEvent(self,event):
        dpr=self.devicePixelRatioF()
        key=(self.width(),self.height(),dpr)
        if not self.cache or self.cache[0]!=key:
            pm=QPixmap(int(self.width()*dpr),int(self.height()*dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            p=QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            if self.rounded:
                mask=QPainterPath()
                mask.addRoundedRect(QRectF(self.rect()),18,18)
                p.setClipPath(mask)
            landscape(p,self.width(),self.height())
            p.end()
            self.cache=(key,pm)
        p=QPainter(self)
        p.drawPixmap(0,0,self.cache[1])
        p.end()


class DropMap(QFrame):
    def paintEvent(self,event):
        super().paintEvent(event)
        from .theme_manager import get_theme_manager
        c=get_theme_manager().get_palette()
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(self.width()/2,self.height()/2-18)
        p.setPen(QPen(QColor(c.ACCENT),1.9,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        p.setBrush(QColor(c.ACCENT_LIGHT))
        poly=QPolygonF([QPointF(x,y) for x,y in [(-32,-13),(-11,-21),(11,-13),(32,-21),(32,13),(11,21),(-11,13),(-32,21)]])
        p.drawPolygon(poly)
        p.drawLine(-11,-20,-11,13)
        p.drawLine(11,-12,11,20)
        p.setBrush(QColor(c.BG_PANEL))
        p.drawEllipse(QPointF(14,-13),14,14)
        p.drawLine(14,-20,14,-6)
        p.drawLine(7,-13,21,-13)
        p.end()
