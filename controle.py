"""Interactive Windows input. No hooks, background recording or credential handling."""
import ctypes as c
from ctypes import wintypes as w
from dataclasses import dataclass
import re,sys,unicodedata

@dataclass(frozen=True)
class Action:
    kind:str
    value:str=''
    point:tuple|None=None
    end:tuple|None=None

KEYS={'enter':13,'tab':9,'esc':27,'escape':27,'espaco':32,'space':32,
      'backspace':8,'delete':46,'del':46,'home':36,'end':35,'cima':38,
      'baixo':40,'esquerda':37,'direita':39,'pageup':33,'pagedown':34,'f5':116}
KEYS.update({f'f{i}':111+i for i in range(1,25)})
KEYS.update({'insert':45,'prtsc':44,'menu':93,'mais':187,'menos':189})
MODS={'ctrl':17,'alt':18,'shift':16,'win':91}
GLOBAL_KEYS={
    'win','win+e','win+d','win+tab','win+s','win+t','win+shift+t','win+b','win+i',
    'win+a','win+n','win+m','win+shift+m','win+home','win+ctrl+d','win+ctrl+f4',
    'win+ctrl+esquerda','win+ctrl+direita','alt+tab','alt+shift+tab','ctrl+esc',
    'ctrl+shift+esc','win+shift+s','win+v','win+espaco','win+p','win+k',
    'win+esquerda','win+direita','win+cima','win+baixo','win+shift+esquerda','win+shift+direita',
}
GLOBAL_KEYS.update(f'win+{i}' for i in range(10))
GLOBAL_KEYS.update(f'win+shift+{i}' for i in range(10))
KEY_ALIASES={'control':'ctrl','controle':'ctrl','windows':'win','winkey':'win',
             'left':'esquerda','right':'direita','up':'cima','down':'baixo','return':'enter',
             'pagina acima':'pageup','pagina abaixo':'pagedown','pgup':'pageup','pgdn':'pagedown',
             '←':'esquerda','→':'direita','↑':'cima','↓':'baixo','esq':'esquerda','dir':'direita',
             'barra de espaco':'espaco','plus':'mais','minus':'menos'}
def shortcut(value):
    value=fold(value).strip().rstrip('.')
    value=re.sub(r'\bseta (?:para (?:a |o )?)?', '', value)
    value=re.sub(r'\s*\+\s*', '+',value).replace('++','+mais').replace('+-','+menos')
    value=re.sub(r'\b(win|windows|ctrl|control|alt|shift)\s+(?:e\s+)?', r'\1+',value)
    parts=[KEY_ALIASES.get(key,key) for key in value.split('+')]
    if len(parts)==1:
        return parts[0] if parts[0] in KEYS or parts[0]=='win' else None
    mods,base=parts[:-1],parts[-1]
    if len(set(mods))!=len(mods) or any(key not in MODS for key in mods):return None
    name='+'.join([k for k in ('win','ctrl','alt','shift') if k in mods]+[base])
    if 'win' in mods:return name if name in GLOBAL_KEYS else None
    if base not in KEYS and not re.fullmatch('[a-z0-9]',base):return None
    if name in ('ctrl+alt+delete','ctrl+alt+del','ctrl+alt+j'):return None
    return name

def fold(s):
    return ''.join(ch for ch in unicodedata.normalize('NFD',s.lower()) if not unicodedata.combining(ch))

def parse(text):
    s=text.strip()
    m=re.fullmatch(r'(?:digite|digitar|escreva|escrever|tecle o texto)\s+(.+)',s,re.I)
    if m:
        value=m[1]
        if len(value)>1000 or any(ord(ch)<32 or ord(ch)==127 for ch in value):
            raise ValueError('Use até mil caracteres em uma linha.')
        return Action('type',value)
    s=fold(s).strip().rstrip('.')
    aliases={'copie':'ctrl+c','copiar':'ctrl+c','cole':'ctrl+v','colar':'ctrl+v','selecione tudo':'ctrl+a',
             'selecionar tudo':'ctrl+a','desfaca':'ctrl+z','desfazer':'ctrl+z','salve':'ctrl+s','salvar':'ctrl+s'}
    if s in aliases:return Action('key',aliases[s])
    key=shortcut(s)
    if key:return Action('key',key)
    m=re.fullmatch(r'(?:pressione|pressionar|aperte|apertar|tecle|use|usar|atalho|tecla)\s+(?:(?:as teclas|o atalho|a tecla)\s+)?(.+)',s)
    if m:
        key=shortcut(m[1])
        if key:return Action('key',key)
        if m[1].startswith(('ctrl','alt','win','shift','control')):
            raise ValueError('Atalho não reconhecido. Confira as teclas.')
    if s.startswith(('role ','rolar ','scroll ')):s=re.sub(r'(?<=\d) passos?\b','',s)
    m=re.fullmatch(r'(?:role|rolar|scroll)(?: (?:para |pra )?(baixo|cima))?(?: (\d+))?(?: (?:para |pra )?(baixo|cima))?',s)
    if m:
        steps=int(m[2] or 3)
        if not 1<=steps<=20:raise ValueError('Escolha entre 1 e 20 passos de rolagem.')
        return Action('scroll',str(steps if (m[1] or m[3])=='cima' else -steps))
    m=re.fullmatch(r'(?:arraste|arrastar)(?: de)?\s+(-?\d+)[, ]+\s*(-?\d+)\s+(?:para|ate)\s+(-?\d+)[, ]+\s*(-?\d+)',s)
    if m:
        x,y,a,b=map(int,m.groups())
        return Action('drag',point=(x,y),end=(a,b))
    m=re.fullmatch(r'(duplo clique|clique duplo|clique duas vezes|clique direito|clique com o botao direito|clique|clicar|mova|mover)(?: (?:em |no |na |para )?(.+))?',s)
    if m:
        kind=('double' if 'duplo' in m[1] or 'duas' in m[1] else 'right' if 'direito' in m[1] else 'move' if m[1].startswith('mov') else 'click')
        if not m[2]:return Action(kind)
        coords=re.fullmatch(r'(-?\d+)[, ]+\s*(-?\d+)',m[2])
        if coords:return Action(kind,point=tuple(map(int,coords.groups())))
        return Action('locate',text.strip())
    return None

class ControlError(RuntimeError):pass
class MOUSE(c.Structure):
    _fields_=[('dx',w.LONG),('dy',w.LONG),('data',w.DWORD),('flags',w.DWORD),('time',w.DWORD),('extra',c.c_size_t)]
class KEY(c.Structure):
    _fields_=[('vk',w.WORD),('scan',w.WORD),('flags',w.DWORD),('time',w.DWORD),('extra',c.c_size_t)]
class EVENT(c.Union):
    _fields_=[('mouse',MOUSE),('key',KEY)]
class INPUT(c.Structure):
    _fields_=[('kind',w.DWORD),('data',EVENT)]
def k(v,up=False,scan=0):
    flags=(2 if up else 0)|(4 if not v else 0)|(1 if 33<=v<=40 or v in (45,46,91,92,93) else 0)
    return INPUT(1,EVENT(key=KEY(v,scan,flags,0,0)))
def mouse(flags,data=0):
    return INPUT(0,EVENT(mouse=MOUSE(0,0,data&0xffffffff,flags,0,0)))
def chord(vkeys):
    return [k(v) for v in vkeys]+[k(v,True) for v in reversed(vkeys)]
def typed(ch):
    b=ch.encode('utf-16-le')
    return [k(0,up,int.from_bytes(b[i:i+2],'little')) for i in range(0,len(b),2) for up in (False,True)]
def key_sequence(name):
    name=shortcut(name)
    if not name:raise ControlError('Tecla não permitida.')
    return chord([MODS.get(x,KEYS.get(x,ord(x.upper()) if len(x)==1 else 0)) for x in name.split('+')])

if sys.platform=='win32':
    user=c.WinDLL('user32',use_last_error=True)
    for name,rest,args in [
        ('GetGUIThreadInfo', w.BOOL, [w.DWORD,c.c_void_p]),
        ('GetWindowLongW', w.LONG, [w.HWND,c.c_int]),
        ('GetClassNameW', c.c_int, [w.HWND,w.LPWSTR,c.c_int]),
        ('GetKeyboardLayout', w.HANDLE, [w.DWORD]),
        ('VkKeyScanExW', c.c_short, [w.WCHAR, w.HANDLE]),
        ('SendInput',w.UINT,[w.UINT,c.POINTER(INPUT),c.c_int]),
        ('RegisterHotKey',w.BOOL,[w.HWND,c.c_int,w.UINT,w.UINT]),('UnregisterHotKey',w.BOOL,[w.HWND,c.c_int]),
        ('GetForegroundWindow',w.HWND,[]),('WindowFromPoint',w.HWND,[w.POINT]),
        ('GetAncestor',w.HWND,[w.HWND,w.UINT]),('SetForegroundWindow',w.BOOL,[w.HWND]),
        ('IsWindow',w.BOOL,[w.HWND]),('IsWindowVisible',w.BOOL,[w.HWND]),
        ('GetWindowTextW',c.c_int,[w.HWND,w.LPWSTR,c.c_int]),
        ('GetWindowThreadProcessId',w.DWORD,[w.HWND,c.POINTER(w.DWORD)]),
        ('GetAsyncKeyState',c.c_short,[c.c_int]),('GetCursorPos',w.BOOL,[c.POINTER(w.POINT)]),
        ('SetCursorPos',w.BOOL,[c.c_int,c.c_int]),('GetWindowRect',w.BOOL,[w.HWND,c.POINTER(w.RECT)]),
        ('MonitorFromPoint',w.HANDLE,[w.POINT,w.DWORD])]:
        fn=getattr(user,name)
        fn.restype,fn.argtypes=rest,args

class GUIThreadInfo(c.Structure):
    _fields_ = [
        ("cbSize", w.DWORD), ("flags", w.DWORD),
        ("active", w.HWND), ("focus", w.HWND), ("capture", w.HWND),
        ("menu", w.HWND), ("move", w.HWND), ("caret", w.HWND),
        ("rectangle", w.RECT),
    ]


def focused_editor(hwnd):
    """Identify a native writable editor without reading its contents."""
    info = GUIThreadInfo()
    info.cbSize = c.sizeof(info)
    thread = user.GetWindowThreadProcessId(hwnd, None)
    if not thread or not user.GetGUIThreadInfo(thread, c.byref(info)):
        return None
    if (info.active != hwnd or not info.focus or info.caret not in (None, info.focus)
            or (info.flags & ~1) or pid(info.focus) != pid(hwnd)):
        return None
    name = c.create_unicode_buffer(128)
    user.GetClassNameW(info.focus, name, len(name))
    kind = name.value.casefold()
    if kind != "edit" and not kind.startswith("richedit"):
        return None
    style = user.GetWindowLongW(info.focus, -16)
    if not style or style & (0x20 | 0x800):  # ES_PASSWORD or ES_READONLY
        return None
    return info.focus


def foreground():return user.GetForegroundWindow()
def pid(hwnd):
    p=w.DWORD()
    user.GetWindowThreadProcessId(hwnd,c.byref(p))
    return p.value
def title(hwnd):
    t=c.create_unicode_buffer(300)
    user.GetWindowTextW(hwnd,t,len(t))
    return t.value.strip() or 'Janela sem título'
def rect(hwnd):
    r=w.RECT()
    if not user.GetWindowRect(hwnd,c.byref(r)):raise ControlError('A janela foi fechada.')
    return (r.left,r.top,r.right,r.bottom)
def at(point):
    if not point or any(abs(v)>100000 for v in point) or not user.MonitorFromPoint(w.POINT(*point),0):return 0
    h=user.WindowFromPoint(w.POINT(*point))
    return user.GetAncestor(h,2) if h else 0
def pos():
    p=w.POINT()
    if not user.GetCursorPos(c.byref(p)):raise ControlError('Cursor indisponível.')
    return p.x,p.y
def down(v):return bool(user.GetAsyncKeyState(v)&0x8000)
def guard(hwnd,process):
    if not hwnd or foreground()!=hwnd or pid(hwnd)!=process:
        raise ControlError('A janela ativa mudou. Ação interrompida.')
    if down(27) or any(down(v) for v in (16,17,18,91,92)):
        raise ControlError('Ação interrompida pelo teclado.')


virtual_pointer = None


def move(x, y):
    if user.SetCursorPos(x, y):
        return True
    # Some desktops reject SetCursorPos. Try one absolute move across the
    # virtual desktop, leaving any application-imposed clipping in place.
    left, top, width, height = (user.GetSystemMetrics(i) for i in (76, 77, 78, 79))
    if not (left <= x < left+width and top <= y < top+height):
        raise ControlError('O ponto está fora dos monitores disponíveis.')
    dx = int((x-left+.5)*65536/width)
    dy = int((y-top+.5)*65536/height)
    packet = INPUT(0, EVENT(mouse=MOUSE(dx, dy, 0, 0x8000 | 0x4000 | 1, 0, 0)))
    send([packet])
    if pos() != (x, y):
        raise ControlError('O cursor ficou preso fora do ponto indicado. Libere o mouse no aplicativo.')
    return True


def send(events):
    array=(INPUT*len(events))(*events)
    n=user.SendInput(len(array),array,c.sizeof(INPUT))
    if n!=len(array):
        releases=[e for e in events[n:] if (e.kind==1 and e.data.key.flags&2) or (e.kind==0 and e.data.mouse.flags in (4,16))]
        if releases:user.SendInput(len(releases),(INPUT*len(releases))(*releases),c.sizeof(INPUT))
        raise ControlError('O Windows recusou a entrada. Verifique a janela de destino.')
def target(hwnd):
    if not hwnd or not user.IsWindow(hwnd) or not user.IsWindowVisible(hwnd):
        raise ControlError('Selecione primeiro a janela que deseja controlar.')
    return hwnd,pid(hwnd),rect(hwnd)

def steps(action,destination,*,rapid=False,editor=None):
    """Advance one small input packet per UI tick. Always release a held mouse button."""
    hwnd,process,box=destination
    def check():
        guard(hwnd,process)
        if editor and focused_editor(hwnd) != editor:
            raise ControlError('O campo de edição mudou. Ação interrompida.')
        if action.point and rect(hwnd)!=box:raise ControlError('A janela mudou de posição.')
    check()
    if virtual_pointer is not None:
        import entrada_virtual
        if action.kind in ('key','type'):
            yield from entrada_virtual.keyboard(action, hwnd, process, check)
        else:
            yield from entrada_virtual.mouse(action, hwnd, box, virtual_pointer, check)
        return
    if action.kind=='type':
        # Some Windows editors coalesce adjacent VK_PACKET events into the
        # last digit. Yield to the message loop between Unicode characters.
        thread = user.GetWindowThreadProcessId(hwnd, None)
        layout = user.GetKeyboardLayout(thread)
        for character in action.value:
            check()
            # Prefer a physical digit only when this layout maps it directly.
            if '0' <= character <= '9' and user.VkKeyScanExW(character, layout) == ord(character):
                send(chord([ord(character)]))
            else:
                send(typed(character))
            yield 5 if rapid else 14
    elif action.kind=='key':
        send(key_sequence(action.value))
    elif action.kind=='scroll':
        l,t,r,b=box
        point=((l+r)//2,(t+b)//2)
        if at(point)!=hwnd:raise ControlError('A janela de destino está coberta.')
        move(*point)
        yield 14 if rapid else 60
        check()
        if at(pos())!=hwnd:raise ControlError('O cursor mudou de janela.')
        send([mouse(0x800,int(action.value)*120)])
    else:
        if action.kind not in ('move','click','double','right','drag'):raise ControlError('Ação desconhecida.')
        if at(action.point)!=hwnd:raise ControlError('O ponto ficou coberto. Selecione novamente.')
        def glide(start,end,n,settle=5):
            for i in range(1,n+1):
                check()
                t=i/n
                t=t*t*(3-2*t)
                x,y=[round(a+(b-a)*t) for a,b in zip(start,end)]
                move(x,y)
                yield (settle if i==n else 5) if rapid else 14
        start=pos()
        distance=max(abs(x-y) for x,y in zip(action.point,start))
        if rapid and distance>4:
            # Reach the last few pixels inside the target before the final mouse move.
            approach=tuple(round(a+(b-a)*3/distance) for a,b in zip(action.point,start))
            yield from glide(start,approach,min(4,1+distance//325),15 if action.kind=='move' else 5)
            yield from glide(approach,action.point,1)
        else:yield from glide(start,action.point,1 if rapid else 14)
        check()
        if pos()!=action.point or at(action.point)!=hwnd:raise ControlError('O ponto mudou. Ação cancelada.')
        if action.kind=='move':return
        if action.kind=='drag':
            if at(action.end)!=hwnd:raise ControlError('Arraste dentro da mesma janela.')
            send([mouse(2)])
            try:yield from glide(action.point,action.end,12 if rapid else 22,12)
            finally:send([mouse(4)])
        else:
            pair=(8,16) if action.kind=='right' else (2,4)
            send([mouse(i) for i in pair])
            if action.kind=='double':
                yield 65
                check()
                if at(action.point)!=hwnd or pos()!=action.point:raise ControlError('O alvo mudou.')
                send([mouse(2),mouse(4)])

