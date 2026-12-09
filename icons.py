"""Consistent native vector icons, drawn locally with Qt."""
from pathlib import Path
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QIcon, QImage, QPainter, QPen, QColor, QPixmap, QPainterPath, QPolygonF


def icon_image(name, color='#215d87', size=64):
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(size / 24, size / 24)
    painter.setPen(QPen(QColor(color), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    def line(x1,y1,x2,y2): painter.drawLine(QPointF(x1,y1),QPointF(x2,y2))
    def poly(points): painter.drawPolyline(QPolygonF([QPointF(*p) for p in points]))
    if name == 'logo':
        painter.setPen(Qt.NoPen); painter.setBrush(QColor('#172a3b'))
        painter.drawRoundedRect(QRectF(0,0,24,24),5,5)
        painter.setBrush(QColor('#e8f4ff'))
        painter.drawPolygon(QPolygonF([QPointF(6,5),QPointF(6,19),QPointF(15,12)]))
        painter.setPen(QPen(QColor('#70b9e5'),1.5,Qt.SolidLine,Qt.RoundCap))
        for x,y,h in [(17,8,8),(20,10,4)]: line(x,y,x,y+h)
    elif name in ('video','library'):
        painter.drawRoundedRect(QRectF(3,4,18,16),2,2)
        line(3,8,21,8);line(7,4,9,8);line(13,4,15,8);poly([(10,11),(15,14),(10,17),(10,11)])
    elif name == 'edit':
        poly([(5,15),(15,5),(19,9),(9,19),(4,20),(5,15)]);line(13,7,17,11)
    elif name == 'add':
        painter.drawRoundedRect(QRectF(3,3,18,18),3,3);line(7,12,17,12);line(12,7,12,17)
    elif name == 'folder':
        poly([(3,19),(3,6),(9,6),(11,8),(21,8),(21,19),(3,19)])
    elif name == 'search':
        painter.drawEllipse(QRectF(4,3,12,12));line(14,14,21,21)
    elif name == 'compare':
        poly([(4,7),(19,7),(16,4)]);poly([(20,17),(5,17),(8,20)]);line(19,7,16,10);line(5,17,8,14)
    elif name == 'queue':
        for y in (6,12,18):
            painter.drawEllipse(QRectF(3,y-1,2,2));line(8,y,21,y)
    elif name == 'history':
        painter.drawArc(QRectF(4,4,16,16),35*16,290*16);poly([(3,5),(3,10),(8,10)]);line(12,7,12,12);line(12,12,16,14)
    elif name == 'settings':
        for x,y in [(6,8),(12,16),(18,8)]:
            line(x,3,x,y-2);line(x,y+2,x,21);painter.drawEllipse(QRectF(x-2,y-2,4,4))
    elif name in ('audio','voice','mic'):
        painter.drawRoundedRect(QRectF(9,3,6,12),3,3)
        painter.drawArc(QRectF(6,7,12,12),180*16,180*16);line(12,19,12,22);line(9,22,15,22)
    elif name == 'music':
        poly([(9,17),(9,5),(20,3),(20,15)]);line(9,8,20,6)
        painter.drawEllipse(QRectF(3,16,6,4));painter.drawEllipse(QRectF(14,14,6,4))
    elif name == 'export':
        poly([(12,3),(12,15)]);poly([(7,10),(12,15),(17,10)]);poly([(4,15),(4,21),(20,21),(20,15)])
    elif name == 'play':
        poly([(7,4),(20,12),(7,20),(7,4)])
    elif name == 'pause':
        line(8,5,8,19);line(16,5,16,19)
    elif name == 'close':
        line(6,6,18,18);line(18,6,6,18)
    elif name == 'clean':
        poly([(4,19),(9,11),(16,15),(12,21),(4,19)]);line(12,13,18,3);line(6,19,9,14)
    elif name == 'text':
        line(4,5,20,5);line(12,5,12,20);line(8,20,16,20)
    elif name == 'image':
        painter.drawRoundedRect(QRectF(3,3,18,18),2,2);painter.drawEllipse(QRectF(6,6,3,3));poly([(4,18),(10,12),(14,16),(17,12),(21,17)])
    elif name == 'more':
        for x in (5,12,19): painter.drawEllipse(QRectF(x-1,11,2,2))
    elif name == 'next': poly([(8,4),(16,12),(8,20)])
    elif name == 'back': poly([(16,4),(8,12),(16,20)])
    elif name == 'save':
        poly([(4,3),(17,3),(21,7),(21,21),(3,21),(3,3),(4,3)]);painter.drawRect(QRectF(7,3,9,6));painter.drawRect(QRectF(7,14,10,7))
    elif name == 'retry':
        painter.drawArc(QRectF(4,4,16,16),40*16,290*16);poly([(20,3),(20,9),(14,9)])
    else:
        painter.drawRoundedRect(QRectF(4,4,16,16),3,3);line(8,12,16,12)
    painter.end()
    return image


def icon(name, color='#215d87'):
    return QIcon(QPixmap.fromImage(icon_image(name,color)))


def app_icon():
    return icon('logo')
