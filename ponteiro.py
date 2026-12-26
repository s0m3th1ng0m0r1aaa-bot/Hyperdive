"""One temporary visual for the real Windows cursor. No changes to the cursor theme."""
from visual import QWidget, Qt, FLAGS, QTimer, QPainter, win
from PySide6.QtGui import QImage, qRgba
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
import sys,subprocess,threading
import math

def restore():
    mag=c.WinDLL('Magnification.dll')
    if mag.MagInitialize():
        try:return bool(mag.MagShowSystemCursor(True))
        finally:mag.MagUninitialize()
    return False

position=win.user.SetWindowPos
position.argtypes=[w.HWND,w.HWND,c.c_int,c.c_int,c.c_int,c.c_int,w.UINT]
position.restype=w.BOOL

HOTSPOT = (34, 47)


def cursor_texture():
    # The supplied screenshot is composited over black. Preserve its actual
    # premultiplied RGB, reconstructing only coverage for desktop compositing.
    source = QImage(str(Path(__file__).with_name('cursor-computer-use.png')))
    if source.isNull() or (source.width(), source.height()) != (78, 91):
        raise win.ControlError('Confira o arquivo cursor-computer-use.png do Hyperdive.')
    texture = QImage(source.size(), QImage.Format_ARGB32_Premultiplied)
    for y in range(source.height()):
        for x in range(source.width()):
            r, g, b, _ = source.pixelColor(x, y).getRgb()
            # The blue halo is translucent. Its blue-red difference decreases
            # as the opaque neutral pointer and its antialiased edge cover it.
            alpha = max(r, g, b)
            if 32 <= x <= 53 and 45 <= y <= 66 and r > .22*b+1:
                # A neutral pixel inside the arrow is opaque, even at RGB 8.
                coverage = min(1, max(0, (r-.19*b)/164))
                alpha = 255 if b-r < 3 else max(alpha, round(98 + 157*coverage))
            distance = math.hypot(x-39, y-54)
            fade = max(0, min(1, (36-distance)/12))
            fade = fade * fade * (3 - 2 * fade)
            texture.setPixel(x, y, qRgba(round(r*fade), round(g*fade), round(b*fade), round(alpha*fade)))
    return texture


class Pointer(QWidget):
    def __init__(self,parent):
        super().__init__(parent,FLAGS|Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus)
        for attr in (Qt.WA_TranslucentBackground,Qt.WA_ShowWithoutActivating,Qt.WA_TransparentForMouseEvents):
            self.setAttribute(attr)
        self.texture = cursor_texture()
        self.setFixedSize(self.texture.size())
        self.virtual = True
        self.guard=None
        self.prepared=None
        self.last=None
        self.restored=True
        self.timer=QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(8)
        self.timer.timeout.connect(self.follow)
    def paintEvent(self,event):
        with QPainter(self) as painter:
            painter.drawImage(0, 0, self.texture)

    def follow(self):
        if self.guard is None:return
        if self.guard.poll() is not None:
            self.stop()
            return
        try:
            self.place(win.pos())
        except (OSError,win.ControlError):self.stop()
    @property
    def active(self):
        return win.virtual_pointer is self or self.guard is not None

    def place(self, point):
        x, y = point
        scale = self.devicePixelRatioF()
        if self.last == (x, y, scale):
            return
        dx, dy = (round(value*scale) for value in HOTSPOT)
        if not position(int(self.winId()),-1,x-dx,y-dy,0,0,0x0011):
            raise win.ControlError('O Windows recusou o ponteiro da sessão.')
        self.last = (x,y,scale)
        if self.virtual:
            self.show()

    def prepare(self):
        if self.virtual:return
        if self.prepared or self.guard:return
        exe=Path(sys.executable).with_name('python.exe')
        child=Path(__file__).resolve().with_name('cursor_guard.py')
        self.prepared=subprocess.Popen([str(exe),'-I','-S',str(child),'--prepare'],stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    def start(self):
        if self.active:return
        if self.virtual:
            win.virtual_pointer = self
            return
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
        if win.virtual_pointer is self:win.virtual_pointer = None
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

