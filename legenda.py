"""Borderless, independently positioned subtitles with an explicit reply field."""
from visual import *
from PySide6.QtGui import QTextLayout,QTextOption

class Caption(QWidget):
    def __init__(self,parent):
        super().__init__(parent)
        self.setFont(font(19,True))
        self.lines=[]
    def setText(self,text):
        fmt=QTextOption()
        fmt.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.flow=QTextLayout(text,self.font())
        self.flow.setTextOption(fmt)
        self.flow.beginLayout()
        self.lines=[]
        while True:
            line=self.flow.createLine()
            if not line.isValid():break
            line.setLineWidth(self.width()-26)
            self.lines.append(line)
        self.flow.endLayout()
        self.setFixedHeight(32*len(self.lines)+4)
        self.update()
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(self.font())
        for index,line in enumerate(self.lines):
            y=2+32*index
            w=line.naturalTextWidth()
            x=(self.width()-w)/2
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(7,8,10,222))
            p.drawRoundedRect(QRectF(x-10,y,w+20,31),8,8)
            p.setPen(Qt.white)
            line.draw(p,QPointF(x,y+(31-line.height())/2))

class FloatingReply(QWidget):
    def __init__(self,panel):
        super().__init__(panel,FLAGS)
        self.panel=panel
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle('Hyperdive · Responder')
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(7)
        self.caption=Caption(self)
        layout.addWidget(self.caption)
        self.row=QHBoxLayout()
        self.row.setSpacing(7)
        self.row.setAlignment(Qt.AlignHCenter)
        layout.addLayout(self.row)
        self.choices=[]
        self.box=QFrame()
        self.box.setObjectName('reply')
        self.box.setStyleSheet('QFrame#reply{background:rgba(25,26,30,238);border:1px solid #828b98;border-radius:20px;} QLineEdit{color:white;background:transparent;border:0;selection-background-color:#246bb1;}')
        line=QHBoxLayout(self.box)
        line.setContentsMargins(14,7,8,7)
        self.edit=QLineEdit()
        self.edit.setFont(font(15))
        self.edit.setMaxLength(500)
        self.edit.setPlaceholderText('Digite ou use o microfone')
        self.edit.setAccessibleName('Responder ao Hyperdive')
        self.mic=Glyph('mic','Falar pelo ditado do Windows',self.box)
        self.send=Glyph('send','Enviar resposta',self.box)
        line.addWidget(self.edit,1)
        line.addWidget(self.mic)
        line.addWidget(self.send)
        layout.addWidget(self.box,0,Qt.AlignHCenter)
        self.edit.returnPressed.connect(self.submit)
        self.send.clicked.connect(self.submit)
        self.mic.clicked.connect(self.listen)
        self.edit.textChanged.connect(lambda t:self.send.setVisible(bool(t.strip())))
        self.esc=QShortcut(QKeySequence('Esc'),self)
        self.esc.activated.connect(panel.reset)
    def listen(self):
        self.activateWindow()
        self.edit.setFocus()
        QTimer.singleShot(140,self.dictate)
    def dictate(self):
        if not (self.panel.inline and self.isVisible() and self.edit.hasFocus()
                and win.foreground()==int(self.winId())):return
        try:win.send(win.chord([91,72]))
        except Exception:self.edit.setPlaceholderText('Digite a resposta ou pressione Win + H')
    def submit(self):
        if self.edit.text().strip():self.panel.answer(self.edit.text())
    def clear(self):
        self.hide()
        self.edit.clear()
        for b in self.choices:
            self.row.removeWidget(b)
            b.hide()
            b.deleteLater()
        self.choices.clear()
    def present(self,q,screen):
        self.clear()
        area=screen.availableGeometry()
        width=min(820,area.width()-36)
        self.setFixedWidth(width)
        self.caption.setFixedWidth(width)
        self.caption.setText(q.text)
        self.box.setVisible(not q.diagnostic)
        self.setAttribute(Qt.WA_ShowWithoutActivating, q.diagnostic)
        self.box.setFixedWidth(min(404,width))
        self.send.hide()
        for option in (('Entendi',) if q.diagnostic else q.options):
            b=QPushButton(option.replace('&','&&'))
            b.setFont(font(14,True))
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet('QPushButton{background:#23262c;color:white;border:1px solid #757e8b;border-radius:15px;padding:6px 14px} QPushButton:hover{background:#334f72}')
            if q.diagnostic:b.clicked.connect(self.panel.reset)
            else:b.clicked.connect(lambda checked=False,v=option:self.panel.answer(v))
            self.row.addWidget(b,0,Qt.AlignCenter)
            self.choices.append(b)
        self.layout().activate()
        self.setFixedHeight(self.layout().sizeHint().height())
        y=area.bottom()-self.height()-34
        if q.point and self.panel.pin.isVisible() and self.panel.pin.y()>y-45:y=area.top()+96
        self.move(area.center().x()-width//2,y)
        self.show()
        self.raise_()
