"""Single full-monitor capture path for WebRTC, preview and action guards."""
import ctypes as c
from ctypes import wintypes as w
import os
import re
import threading

from PIL import Image, ImageDraw, ImageGrab

import controle as win

RESTRICTED=re.compile(r'\b(senhas?|passwords?|passcodes?|two.factor|2fa|pagamento|pagamentos|pix|checkout|payment|cofre|gerenciador de credenciais|controle de conta de usuario|powershell|command prompt|prompt de comando|terminal|cmd\.exe|regedit|executar|windows security|seguranca do windows)\b',re.I)
user=win.user
for name,args,rest in [('IsIconic',[w.HWND],w.BOOL),
                        ('MonitorFromWindow',[w.HWND,w.DWORD],w.HANDLE)]:
    f=getattr(user,name);f.argtypes=args;f.restype=rest

class Monitor(c.Structure):
    _fields_=[('size',w.DWORD),('monitor',w.RECT),('work',w.RECT),('flags',w.DWORD)]
user.GetMonitorInfoW.argtypes=[w.HANDLE,c.POINTER(Monitor)]
user.GetMonitorInfoW.restype=w.BOOL

def monitor_of(h):
    mi=Monitor()
    mi.size=c.sizeof(mi)
    if not user.GetMonitorInfoW(user.MonitorFromWindow(h,2),c.byref(mi)):
        raise win.ControlError('Monitor indisponível.')
    r=mi.monitor
    return (r.left,r.top,r.right,r.bottom)

def allowed(h, *, minimized=False):
    if not h or win.pid(h)==os.getpid() or (user.IsIconic(h) and not minimized) or not user.IsWindowVisible(h):
        raise win.ControlError('Selecione a janela que deseja controlar e abra a barra novamente.')
    name=c.create_unicode_buffer(128)
    user.GetClassNameW(h,name,128)
    if name.value in ('ConsoleWindowClass','CASCADIA_HOSTING_WINDOW_CLASS','Credential Dialog Xaml Host','TaskManagerWindow') or RESTRICTED.search(win.fold(win.title(h))):
        raise win.ControlError('Janela sensível. Assuma o controle manualmente.')

def blank_frame(image):
    # Check the interior too. GPU apps may paint just their window border.
    if min(image.size)<45:
        return True
    sample=image.resize((96,64),Image.Resampling.BOX).convert("L")
    low,high=sample.crop((2,4,94,62)).getextrema()
    return high<=10 or low>=250

_local = threading.local()


def region(box):
    """Read only the requested rectangle for composited windows."""
    try:
        import mss
    except ImportError:
        return ImageGrab.grab(bbox=box, all_screens=True)
    try:
        if not hasattr(_local, "screen"):
            _local.screen = mss.MSS()
        shot = _local.screen.grab(box)
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    except (mss.ScreenShotError, OSError):
        return ImageGrab.grab(bbox=box, all_screens=True)


def frame_for(box, overlay, *, max_size=(1440,1000)):
    im = region(box)
    if blank_frame(im):
        raise win.ControlError("O monitor está sem imagem. Confira se a tela está ativa.")
    if overlay:
        l,t,r,b=overlay
        ImageDraw.Draw(im).rectangle((l-box[0],t-box[1],r-box[0],b-box[1]),fill='#223047')
    if min(im.size)<45 or im.size!=(box[2]-box[0],box[3]-box[1]):
        raise win.ControlError("A janela mudou durante a captura.")
    im.thumbnail(max_size,Image.Resampling.BILINEAR)
    return im,box
