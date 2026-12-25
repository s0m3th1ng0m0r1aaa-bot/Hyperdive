"""One temporary visual for the real Windows cursor. No changes to the cursor theme."""
from visual import QWidget,Qt,FLAGS,QTimer,QPainter,QPainterPath,QPen,QColor,QRadialGradient,QPointF,win
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
import sys,subprocess,threading

def restore():
    mag=c.WinDLL('Magnification.dll')
    if mag.MagInitialize():
        try:return bool(mag.MagShowSystemCursor(True))
        finally:mag.MagUninitialize()
    return False

position=win.user.SetWindowPos
position.argtypes=[w.HWND,w.HWND,c.c_int,c.c_int,c.c_int,c.c_int,w.UINT]
position.restype=w.BOOL

class Pointer(QWidget):
    def __init__(self,parent):
        super().__init__(parent,FLAGS|Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus)
        for attr in (Qt.WA_TranslucentBackground,Qt.WA_ShowWithoutActivating,Qt.WA_TransparentForMouseEvents):
            self.setAttribute(attr)
        self.setFixedSize(50,50)
        self.guard=None
        self.prepared=None
        self.last=None
        self.restored=True
        self.timer=QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(8)
        self.timer.timeout.connect(self.follow)
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        glow=QRadialGradient(23,23,23)
        glow.setColorAt(0,QColor(128,223,255,210))
        glow.setColorAt(.56,QColor(71,168,255,105))
        glow.setColorAt(1,QColor(41,141,255,0))
        p.setBrush(glow);p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(23,23),23,23)
        path=QPainterPath()
        path.moveTo(11,10)
        path.quadTo(9,9,9.6,12)
        path.lineTo(17.4,34.5)
        path.quadTo(19,38.5,21.2,34.5)
        path.lineTo(24.4,25.8)
        path.lineTo(33.8,22.8)
        path.quadTo(38,21.3,34,19.1)
        path.lineTo(11,10)
        path.closeSubpath()
        p.setPen(QPen(QColor(248,254,255),2.1,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        p.setBrush(QColor('#182d4a'))
        p.drawPath(path)
    def follow(self):
        if self.guard is None:return
        if self.guard.poll() is not None:
            self.stop()
            return
        try:
            x,y=win.pos()
            scale=self.devicePixelRatioF()
            if self.last==(x,y,scale):return
            offset=round(10*scale)
            if not position(int(self.winId()),-1,x-offset,y-offset,0,0,0x0011):
                self.stop()
                return
            self.last=(x,y,scale)
        except (OSError,win.ControlError):self.stop()
    def prepare(self):
        if self.prepared or self.guard:return
        exe=Path(sys.executable).with_name('python.exe')
        child=Path(__file__).resolve().with_name('cursor_guard.py')
        self.prepared=subprocess.Popen([str(exe),'-I','-S',str(child),'--prepare'],stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    def start(self):
        if self.guard:return
        try:
            self.prepare()
            self.guard,self.prepared=self.prepared,None
            self.guard.stdin.write(b'1')
            self.guard.stdin.flush()
            ready=threading.Event()
            childout=self.guard.stdout
            def wait_ready():
                if childout.read(1)==b'1':ready.set()
            threading.Thread(target=wait_ready,daemon=True).start()
            if not ready.wait(1.5):raise OSError()
            self.restored=False
            self.last=None
            self.follow()
            if not self.guard:raise OSError()
            self.show()
            self.timer.start()
        except Exception:
            self.stop()
            raise win.ControlError('O Windows não disponibilizou o ponteiro da sessão.') from None
    def stop(self):
        self.timer.stop()
        if self.prepared:
            pending,self.prepared=self.prepared,None
            pending.stdin.close()
            def reap():
                pending.wait()
                pending.stdout.close()
            threading.Thread(target=reap,daemon=True).start()
        proc,self.guard=self.guard,None
        if proc:
            try:
                proc.stdin.close()
                self.restored=proc.wait(timeout=.45)==0
            except (OSError,subprocess.TimeoutExpired):
                self.restored=False
            if not self.restored:self.restored=restore()
            if proc.poll() is not None:proc.stdout.close()
        self.hide()
        self.last=None

