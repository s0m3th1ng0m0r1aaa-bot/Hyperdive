"""Small floating controls. All geometry expressed in device-independent pixels."""
import math
from bridge import Image
from PySide6.QtCore import Qt,QPointF,QRectF,QRect,QTimer,Signal
from PySide6.QtGui import (QPainter,QBrush,QPen,QColor,QLinearGradient,QRadialGradient,
    QPainterPath,QRegion,QPixmap,QImage,QFont,QCursor,QGuiApplication,QKeySequence,QShortcut)
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QLineEdit,QPushButton,QVBoxLayout,
    QHBoxLayout,QMenu,QFileDialog,QFrame,QTextBrowser,QSizePolicy)
import controle as win

FLAGS=Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.Tool|Qt.NoDropShadowWindowHint
def font(px=13,bold=False):
    f=QFont('Segoe UI')
    f.setPixelSize(px)
    f.setWeight(QFont.DemiBold if bold else QFont.Normal)
    return f

def pixmap(im):
    im=im.convert('RGB')
    return QPixmap.fromImage(QImage(im.tobytes(),im.width,im.height,3*im.width,QImage.Format_RGB888).copy())

def photo(pm):
    q=pm.toImage().convertToFormat(QImage.Format_RGBA8888)
    return Image.frombytes('RGBA',(q.width(),q.height()),bytes(q.constBits())).convert('RGB')

def shadow(p,r,radius):
    for d in range(10,0,-1):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(10,23,52,max(1,10-d)))
        p.drawRoundedRect(r.adjusted(-d,-d+2,d,d+2),radius+d,radius+d)

def blossom(p,x,y,scale=1,phase=0):
    p.save()
    p.translate(x,y)
    p.scale(scale,scale)
    path=QPainterPath()
    for i in range(201):
        a=i*math.pi/100
        r=22+2.25*math.cos(a*7+phase)+.7*math.cos(a*3-phase)
        xx,yy=r*math.cos(a),r*math.sin(a)
        if not i:path.moveTo(xx,yy)
        else:path.lineTo(xx,yy)
    path.closeSubpath()
    g=QRadialGradient(-4,-9,36)
    for at,c in [(0,'#d6faff'),(.32,'#94d9ff'),(.6,'#5998ea'),(.8,'#9fbdf9'),(1,'#e1f4ff')]:
        g.setColorAt(at,QColor(c))
    p.setPen(QPen(QColor(244,252,255,205),1.5))
    p.setBrush(g)
    p.drawPath(path)
    p.setBrush(QColor('#182d4a'))
    p.setPen(Qt.NoPen)
    a=QPainterPath()
    a.moveTo(-8,-5)
    a.quadTo(-9,-10,-4,-8)
    a.lineTo(8,-3)
    a.quadTo(12,0,7,2)
    a.lineTo(3,3)
    a.lineTo(1,8)
    a.quadTo(-2,12,-4,7)
    a.closeSubpath()
    p.drawPath(a)
    p.restore()

class Glyph(QPushButton):
    def __init__(self,kind,tip,parent=None):
        super().__init__(parent)
        self.kind=kind
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setFixedSize(26,26)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
    def paintEvent(self,ev):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(13,13)
        solid=self.kind in ('send','stop')
        p.setPen(Qt.NoPen)
        if solid or self.underMouse():
            p.setBrush(QColor('#fafafa' if solid and not self.underMouse() else '#dadfe7' if solid else '#585a60'))
            p.drawEllipse(QPointF(0,0),11.7,11.7)
        pen=QPen(QColor('#222327' if solid else '#f4f6fb'),1.5,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin)
        p.setBrush(Qt.NoBrush)
        p.setPen(pen)
        def line(a,b,c,d):p.drawLine(QPointF(a,b),QPointF(c,d))
        if self.kind=='mic':
            p.drawRoundedRect(QRectF(-3,-7,6,10),3,3)
            p.drawArc(QRectF(-5.7,-5.5,11.4,11.4),180*16,180*16)
            line(0,5.8,0,8)
            line(-2.3,8,2.3,8)
        elif self.kind=='send':
            line(0,5,0,-5);line(-4,-1,0,-5);line(0,-5,4,-1)
        elif self.kind=='stop':
            p.fillRect(QRectF(-3.5,-3.5,7,7),QColor("#1c1d21"))
        elif self.kind=='close':
            line(-3,-3,3,3);line(-3,3,3,-3)
        else:
            line(-5,0,5,0);line(0,-5,0,5)

class Composer(QWidget):
    def __init__(self,parent):
        super().__init__(parent)
        self.setFixedHeight(42)
        self.setCursor(Qt.SizeAllCursor)
        self.edit=QLineEdit(self)
        self.edit.setPlaceholderText('Control device')
        self.edit.setMaxLength(1010)
        self.edit.setFont(font(14))
        self.edit.setStyleSheet('QLineEdit {background:transparent;border:0;color:#ffffff;selection-background-color:#246bb1;}')
        palette=self.edit.palette()
        palette.setColor(palette.ColorRole.PlaceholderText,QColor('#f1f3f7'))
        self.edit.setPalette(palette)
        self.edit.setToolTip('Digite um pedido. Enter envia, Esc cancela. Clique direito para opções.')
        self.more=Glyph('plus','Opções, imagens e conta',self)
        self.go=Glyph('mic','Ditado do Windows',self)
        layout=QHBoxLayout(self)
        layout.setContentsMargins(8,6,8,6)
        layout.setSpacing(3)
        layout.addWidget(self.more)
        layout.addWidget(self.edit,1)
        layout.addWidget(self.go)
        self.edit.textChanged.connect(self.sync)
        self.alert=False
        self.busy=False
        self.drag=None
    def sync(self):
        self.go.kind='send' if getattr(self.window(),'inline',False) and self.edit.text().strip() else 'stop' if self.busy else ('send' if self.edit.text().strip() or getattr(self.window(),'active_image',None) else 'mic')
        tip={'stop':'Parar (Esc)','send':'Enviar (Enter)','mic':'Ditado do Windows (Win + H)'}[self.go.kind]
        self.go.setToolTip(tip)
        self.go.setAccessibleName(tip)
        self.go.update()
        self.update()
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r=QRectF(1.5,1.5,self.width()-3,self.height()-3)
        active=self.edit.hasFocus() or self.underMouse()
        p.setBrush(QColor(37,38,42,237 if active else 201))
        p.setPen(QPen(QColor('#4fa2eb') if self.edit.hasFocus() else QColor(220,231,245,96),1.7 if self.edit.hasFocus() else 1))
        p.drawRoundedRect(r,19.5,19.5)
        if self.alert and not self.edit.text():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor('#ffbf69'))
            p.drawEllipse(QPointF(self.width()-43,21),3,3)
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:self.drag=e.globalPosition().toPoint()-self.window().pos()
    def mouseMoveEvent(self,e):
        if self.drag is not None:self.window().move(e.globalPosition().toPoint()-self.drag)
    def mouseReleaseEvent(self,e):self.drag=None

class Orb(QWidget):
    def __init__(self,parent):
        super().__init__(parent)
        self.setFixedSize(58,56)
        self.phase=0
        self.clock=QTimer(self)
        self.clock.setInterval(45)
        self.clock.timeout.connect(self.tick)
    def tick(self):self.phase+=.16;self.update()
    def showEvent(self,e):self.clock.start()
    def hideEvent(self,e):self.clock.stop()
    def paintEvent(self,e):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        blossom(p,29,28,.82+.035*math.sin(self.phase),self.phase*.5)

class Picker(QWidget):
    picked=Signal(object)
    def __init__(self,screen,area):
        super().__init__(None,FLAGS)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setGeometry(screen.geometry())
        self.screen_ref=screen
        self.area=area
        self.a=self.b=None
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)
        self.tip='Arraste para selecionar a área  ·  Esc cancela' if area else 'Marque o ponto  ·  Esc cancela'
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(),QColor(19,26,50,48))
        if self.a and self.b and self.area:
            box=QRect(self.a,self.b).normalized()
            p.setCompositionMode(QPainter.CompositionMode_Source)
            p.fillRect(box,QColor(0,0,0,1))
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            p.setPen(QPen(QColor('#86d9ff'),2))
            p.drawRect(box)
        r=QRectF(self.width()/2-176,16,352,37)
        p.setBrush(QColor('#1b283d'));p.setPen(Qt.NoPen);p.drawRoundedRect(r,18,18)
        p.setPen(Qt.white);p.setFont(font(13,True));p.drawText(r,Qt.AlignCenter,self.tip)
    def finish(self,val):
        self.hide()
        self.picked.emit(val)
        self.deleteLater()
    def closeEvent(self,e):
        if self.isVisible():self.finish(None)
        e.accept()
    def keyPressEvent(self,e):
        if e.key()==Qt.Key_Escape:self.finish(None)
    def mousePressEvent(self,e):
        if e.button()!=Qt.LeftButton:self.finish(None);return
        self.a=e.position().toPoint()
    def mouseMoveEvent(self,e):
        if self.a is not None:self.b=e.position().toPoint();self.update()
    def mouseReleaseEvent(self,e):
        if self.a is None:return
        if not self.area:self.finish(win.pos());return
        r=QRect(self.a,e.position().toPoint()).normalized().intersected(self.rect())
        if min(r.width(),r.height())<16:self.finish(None);return
        x,y=win.pos()
        q=e.position()
        d=self.screen_ref.devicePixelRatio()
        origin=(round(x+(r.x()-q.x())*d),round(y+(r.y()-q.y())*d))
        self.finish((self.screen_ref,r,origin,d))



class Pin(QWidget):
    def __init__(self,parent):
        super().__init__(parent,FLAGS|Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(38,38)
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for r,color,width in [(13,'#ffffff',4),(13,'#2785eb',2),(3,'#137ae6',2)]:
            p.setPen(QPen(QColor(color),width))
            p.drawEllipse(QPointF(19,19),r,r)
