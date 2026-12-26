"""Windows shell actions requested from the Hyperdive command bar."""
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import re
import threading
import time
import winreg
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import arquivos
import explorador
import instalados
import controle as win
import navegador
from terra import allowed, Question

WORKER=ThreadPoolExecutor(max_workers=2,thread_name_prefix='Hyperdive Windows')
DESKTOP='(?:area de trabalho(?: virtual)?|desktop(?: virtual)?)'
SWITCH={
    'win+ctrl+d':rf'(?:crie|criar|abra|abrir|abre|adicione|adicionar|faca)? ?(?:(?:uma?|outra?|mais uma) )?(?:nov[oa] {DESKTOP}|{DESKTOP} nov[oa])',
    'win+ctrl+esquerda':rf'(?:(?:volte|voltar|mude|troque|va|alterne|passe) (?:para |pra |a |para a |para o )?)?(?:{DESKTOP} (?:anterior|(?:da |a )?esquerda)|(?:anterior|outra) {DESKTOP})',
    'win+ctrl+direita':rf'(?:(?:mude|troque|va|alterne|passe) (?:para |pra |a |para a |para o )?)?(?:{DESKTOP} (?:seguinte|(?:da |a )?direita)|proxim[oa] {DESKTOP})',
    'win+tab':r'(?:abra|mostre|exiba|ver) (?:a |as )?(?:visao de tarefas|areas de trabalho|desktops virtuais)',
    'win+d':r'(?:mostrar|mostre|exiba|va para) (?:a )?area de trabalho',
    'win+e':r'(?:abre|abra|abrir|inicie) (?:o )?(?:explorador(?: de arquivos)?|explorer|gerenciador de arquivos)',
    'win':r'(?:abra|abrir|mostre|clique no) (?:o )?(?:menu )?iniciar',
    'win+s':r'(?:abra|abrir|mostre) (?:a )?(?:pesquisa|busca) do windows',
    'win+t':r'(?:use|focar|foque|va para|selecione|mostre|abra) (?:a |na )?barra de tarefas',
    'alt+tab':r'(?:troque|alterne|mude) (?:para a |de |entre )?(?:proxima )?(?:janela|aplicativo|janelas|aplicativos)',
    'win+i':r'(?:abra|abrir|mostre) (?:as )?configuracoes(?: do windows)?',
}
TASKBAR=re.compile(r'\b(?:barra de tarefas|taskbar)\b')
DESKTOP_KEYS={'win+ctrl+d','win+ctrl+f4','win+ctrl+esquerda','win+ctrl+direita'}
FIND=win.user.FindWindowW
FIND.argtypes=[w.LPCWSTR,w.LPCWSTR]
FIND.restype=w.HWND
APPS={'bloco de notas':'notepad.exe','notepad':'notepad.exe','calculadora':'calc.exe','paint':'mspaint.exe'}

class NoMatch(win.ControlError):
    # Nothing was opened. The model can try an alternative query.
    pass


@dataclass(frozen=True)
class Operation:
    kind: str
    value: object

def parse(text):
    raw=text.strip()
    label=win.fold(raw).strip(' .!').removeprefix('por favor, ').removeprefix('por favor ')
    if re.fullmatch(r'(?:abra|abre|abrir|mostre|mostrar|va|ir|acesse|acessar)\b[^,;?!]{0,85}\b(?:memoria virtual|paginacao(?: de memoria(?: virtual)?)?|pagefile)(?: do windows)?',label):
        return Operation('pagefile', None)
    for key,pattern in SWITCH.items():
        if re.fullmatch(pattern,label):
            return Operation('key',key)
    if re.fullmatch(r'(?:crie|criar|abra|abrir|abre|adicione) (?:um |uma |outra |outro )?'+DESKTOP,label):
        return Operation('key','win+ctrl+d')
    if TASKBAR.search(label):
        name=TASKBAR.sub('',label).strip()
        name=re.sub(r'^(?:(?:na|pela|da|usando a|atraves da)\s*,?\s*)?','',name)
        name=re.sub(r'^(?:clique|clica|clicar|abra|abre|abrir|selecione|ative|aponte|use|acesse|abra o app)\s+(?:(?:no|na|o|a|em|pelo|pela) )?', '',name)
        name=re.sub(r'^(?:icone|botao|aplicativo|app) (?:do |da |de )?', '',name)
        name=re.sub(r'\s+(?:na|pela|da|usando a|atraves da|fixado na|fixada na|pelo icone da)$','',name).strip(' ,."')
        if name:
            return Operation('point' if 'aponte' in label else 'taskbar',name)
    app=re.fullmatch(r'(?:abra|abrir|abre|inicie) (?:o |a )?(.+)',label)
    if app and app[1] in APPS:
        return Operation('app',APPS[app[1]])
    program=instalados.launch_request(raw)
    if program:return Operation('launcher',program)
    installation=instalados.request(raw)
    if installation:
        return Operation('folder',installation)
    file_request=arquivos.parse(raw)
    if file_request:
        return Operation('files',file_request)
    key=win.parse(raw)
    if key and key.kind=='key':
        return Operation('key',key.value)
    if key and key.kind=='type':
        return Operation('type',key.value)
    url=navegador.site(raw)
    if url:return Operation('site',url)

def plan(goal):
    parts=re.split(r'(?:\s*[,;]\s*(?:e\s+)?|\s+e\s+|\s+depois\s+)(?:depois\s+|em seguida\s+)?(?=(?:pressione|aperte|use|tecle|abra|clique|digite|escreva|crie|volte|mude|procure|busque|localize|selecione|ctrl\+|alt\+|win\+)\b)',goal,flags=re.I)
    if len(parts)>1 and (re.fullmatch(arquivos.VERB,win.fold(parts[0])) or win.fold(parts[-1]) in ('abra','abra ele','abra ela','abra o arquivo')):
        parts=[goal]
    if len(parts)>12:return []
    items=[]
    for part in parts:
        action=parse(part)
        if not action:return []
        items.append(action)
    if len(items)==1:
        op=items[0]
        if op.kind in ('site','type'):return []
        # A free-form description is not a literal filename or launcher name.
        if op.kind in ('files','folder','launcher','taskbar','point'):
            name=op.value.text if op.kind=='files' else op.value[0] if op.kind=='folder' else op.value
            if len(name.split())>8 or re.search(r'\b(?:que|onde|como|se|para eu|pra eu|depois|e me|e faca|e veja)\b',win.fold(goal)):
                return []
        if op.kind=='key' and '+' not in op.value and op.value!='win':return []
    return items

def desktop_state():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Explorer\VirtualDesktops') as reg:
            ids=winreg.QueryValueEx(reg,'VirtualDesktopIDs')[0]
            current=winreg.QueryValueEx(reg,'CurrentVirtualDesktop')[0]
            return current,[ids[i:i+16] for i in range(0,len(ids),16)]
    except OSError:
        return None,[]

def taskbar_buttons(hwnd):
    import comtypes.client as client
    u=client.GetModule('UIAutomationCore.dll')
    api=client.CreateObject(u.CUIAutomation,interface=u.IUIAutomation)
    root=api.ElementFromHandle(hwnd)
    buttons=root.FindAll(4,api.CreatePropertyCondition(30003,50000))
    result=[]
    for index in range(buttons.Length):
        button=buttons.GetElement(index)
        r=button.CurrentBoundingRectangle
        label=win.fold(button.CurrentName).strip()
        if label and r.right>r.left and r.bottom>r.top:
            result.append((label,button.CurrentAutomationId.startswith('Appid:'),((r.left+r.right)//2,(r.top+r.bottom)//2)))
    return result

def choose_button(buttons,name):
    ordinal=re.fullmatch(r'(?:(?:icone|item|aplicativo|app) )?(?:numero )?(\d+)[º°]?',name)
    if ordinal:
        items=[pt for _,app,pt in buttons if app]
        i=int(ordinal[1])-1
        return items[i] if 0<=i<len(items) else None
    aliases={'explorer':'explorador de arquivos','explorador':'explorador de arquivos','edge':'microsoft edge',
             'chrome':'google chrome','menu iniciar':'iniciar','som':'volume','wifi':'rede','wi-fi':'rede',
             'icones ocultos':'mostrar icones ocultos'}
    name=aliases.get(name,name)
    matches=[pt for title,_,pt in buttons if re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)',title)]
    if len(matches)==1:return matches[0]

def worker_call(fn,args):
    # ThreadPoolExecutor threads must initialize COM before using Windows shell objects.
    import comtypes
    comtypes.CoInitialize()
    try:return fn(*args)
    finally:comtypes.CoUninitialize()

def background(fn,*args,timeout=12):
    job=WORKER.submit(worker_call,fn,args)
    end=time.monotonic()+timeout
    try:
        while not job.done():
            if time.monotonic()>end:raise win.ControlError('A operação demorou. Tente uma pasta mais específica.')
            yield 20
        return job.result()
    finally:
        job.cancel()

def taskbar(panel,name,click):
    bar=FIND('Shell_TrayWnd',None)
    if not bar:raise win.ControlError('A barra de tarefas não está disponível.')
    l,t,r,b=win.rect(bar)
    width,height=win.user.GetSystemMetrics(0),win.user.GetSystemMetrics(1)
    if not panel.pointer.active:panel.pointer.start()
    if min(r,width)-max(l,0)<8 or min(b,height)-max(t,0)<8:
        edge=(min(max((l+r)//2,0),width-1),min(max((t+b)//2,0),height-1))
        if panel.pointer.virtual:
            raise win.ControlError('Mostre a barra de tarefas para apontar o ícone.')
        win.move(*edge)
        yield 350
    for attempt in range(4):
        buttons=yield from background(taskbar_buttons,bar,timeout=5)
        if len(buttons)>1:break
        yield 130
    point=choose_button(buttons,name)
    if not point:raise win.ControlError('Não encontrei um único ícone para “'+name+'” na barra de tarefas.')
    if panel.pointer.virtual:
        target = win.target(bar)
        def check_bar():
            if win.target(bar) != target or win.down(27):
                raise win.ControlError('A barra de tarefas mudou.')
        import entrada_virtual
        yield from entrada_virtual.mouse(win.Action('click' if click else 'move',point=point),
                                        bar, target[2], panel.pointer, check_bar)
        yield 340 if click else 15
        return
    start=win.pos()
    for i in range(1,7):
        if win.down(1) or win.down(2):raise win.ControlError('Mouse em uso.')
        win.move(*(round(v+(target-v)*i/6) for v,target in zip(start,point)))
        yield 12
    if win.at(point)!=bar or win.pos()!=point or FIND('Shell_TrayWnd',None)!=bar:
        raise win.ControlError('O ícone ficou coberto.')
    if click:
        win.send([win.mouse(2),win.mouse(4)])
        yield 340

def hotkey(key):
    if win.down(27) or any(win.down(k) for k in (16,17,18,91,92)):
        raise win.ControlError('Solte as teclas para continuar.')
    if key=='win+e':
        return (yield from explorador.open_home())
    current,_=desktop_state() if key in DESKTOP_KEYS else (None,[])
    win.send(win.key_sequence(key))
    if key in DESKTOP_KEYS:
        for _ in range(26):
            yield 60
            updated,_=desktop_state()
            if updated and updated!=current:
                yield 340
                return
        raise win.ControlError('A área de trabalho não mudou. Confira se há outra nessa direção.')
    yield 350 if key in win.GLOBAL_KEYS else 65

def activate(previous):
    if not previous or win.pid(previous[0])!=previous[1]:
        raise win.ControlError('Selecione a janela e volte com Ctrl + Alt + J.')
    h=previous[0]
    allowed(h)
    if win.foreground()!=h and not win.user.SetForegroundWindow(h):
        raise win.ControlError('O Windows não ativou a janela escolhida.')
    yield 55
    win.guard(h,previous[1])

def program_windows(path):
    windows=[]
    callback_type=c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    @callback_type
    def collect(hwnd,_):
        if win.user.IsWindowVisible(hwnd) and navegador.process_path(hwnd)==path:
            windows.append(hwnd)
        return True
    win.user.EnumWindows(collect,0)
    return windows


def open_program(panel,name):
    stop=threading.Event()
    try:
        choices=yield from background(instalados.launchers,name,stop)
    finally:
        stop.set()
    if not choices:
        raise NoMatch('Não encontrei um atalho de aplicativo para “'+name+'”.')
    path=next(iter(choices))
    if len(choices)>1:
        path=yield from select_result(list(choices))
    return (yield from launch_path(panel,path,choices[path]))


def launch_path(panel,path,link=None):
    existing=program_windows(path)
    if not existing:
        clicked=False
        if link and link.parent.name=='TaskBar':
            try:
                yield from taskbar(panel,win.fold(link.stem),True)
                clicked=True
            except win.ControlError as error:
                if not str(error).startswith('Não encontrei um único ícone'):raise
        if not clicked:
            os.startfile(str(path),cwd=str(path.parent))
    until=time.monotonic()+18
    while time.monotonic()<until:
        yield 120
        active=win.foreground()
        if navegador.process_path(active)==path and win.user.IsWindowVisible(active):
            yield 260
            if win.foreground()==active and navegador.process_path(active)==path:
                return path
        windows=program_windows(path)
        if windows:
            hwnd=windows[0]
            if win.user.IsIconic(hwnd):
                win.user.ShowWindowAsync(hwnd,9)
            win.user.SetForegroundWindow(hwnd)
    raise win.ControlError('Não consegui confirmar a janela de '+path.stem+'.')


def open_pagefile():
    """Navigate to the Windows paging dialog. Never edit or apply settings."""
    import win32gui
    import win32process
    import win32con
    import psutil

    def dialogs():
        found = []
        def visit(h, _):
            if not win32gui.IsWindowVisible(h) or win32gui.GetClassName(h) != '#32770':
                return
            try:
                pid = win32process.GetWindowThreadProcessId(h)[1]
                path = psutil.Process(pid).exe()
                if os.path.normcase(path) == os.path.normcase(executable):
                    found.append(h)
            except (psutil.Error, win32gui.error):
                return
        win32gui.EnumWindows(visit, None)
        return found

    executable = str(Path(os.environ['WINDIR'])/'System32'/'SystemPropertiesPerformance.exe')
    launched = pressed = False
    for attempt in range(60):
        if win.down(27):
            raise win.ControlError('Cancelado.')
        windows = dialogs()
        for h in windows:
            if win.fold(win.title(h)) in ('memoria virtual', 'virtual memory'):
                win.user.SetForegroundWindow(h)
                return 'Memória Virtual aberta.'
        if not pressed:
            for h in windows:
                if win.fold(win.title(h)) not in ('opcoes de desempenho','performance options'):
                    continue
                buttons = []
                def inspect(child, _):
                    if (win32gui.IsWindowVisible(child) and win32gui.GetClassName(child)=='Button'
                            and win32gui.GetDlgCtrlID(child)==201
                            and win.fold(win.title(child)).replace('&','').rstrip('.…') in ('alterar','change')):
                        buttons.append(child)
                win32gui.EnumChildWindows(h, inspect, None)
                if len(buttons)==1 and win32gui.IsWindowEnabled(buttons[0]):
                    win.user.SetForegroundWindow(h)
                    try:
                        win32gui.PostMessage(buttons[0],win32con.BM_CLICK,0,0)
                    except win32gui.error as error:
                        if error.winerror != 5:
                            raise win.ControlError('O Windows recusou a abertura do diálogo de paginação.') from error
                        return Question('Memória virtual está em Avançado. O Windows exige um clique seu em Alterar…', (), None, diagnostic=True)
                    pressed = True
                    break
            if not pressed and not launched:
                try:
                    os.startfile(executable,arguments='/pagefile')
                except OSError as error:
                    raise win.ControlError('O Windows não abriu Opções de Desempenho.') from error
                launched = True
        yield 100
    raise win.ControlError('Em Opções de Desempenho, abra Avançado e clique em Alterar na seção Memória virtual.')


def run(panel,items,previous):
    message='Concluído'
    for index,item in enumerate(items):
        if win.down(27):raise win.ControlError('Cancelado.')
        kind,value=item.kind,item.value
        if kind=='pagefile':
            message = yield from open_pagefile()
            if isinstance(message, Question):return message
        elif kind=='launcher':
            path=yield from open_program(panel,value)
            message=f'Aplicativo aberto · {path}'
        elif kind in ('folder','files'):
            stop=threading.Event()
            try:
                results=[]
                if kind=='folder':
                    query,explicit=value
                    if not query:
                        query=yield Question('Qual é o nome do jogo ou programa?',(),None)
                    results=yield from background(instalados.folders,query,stop)
                    value=arquivos.Search(query,None,'folder',True)
                if not results:
                    results=yield from background(arquivos.search,value,stop,timeout=65)
            finally:
                stop.set()
            if not results:raise NoMatch('Nenhum resultado para '+value.text+'.')
            selected=results[0]
            if len(results)>1:
                selected=yield from select_result(results)
            before=win.foreground()
            if selected.is_dir():
                yield from explorador.open_folder(selected)
                outcome='Pasta aberta'
            else:
                outcome=arquivos.show(selected,value.open)
                if index+1<len(items):
                    yield from wait_for_app(before)
            message=f'{outcome} · {selected}'
        elif kind=='app':
            before=win.foreground()
            os.startfile(str(Path(os.environ['WINDIR'])/'System32'/value))
            yield from wait_for_app(before)
        elif kind=='site':
            if not panel.pointer.active:panel.pointer.start()
            yield from navegador.navigate(value,previous)
        elif kind in ('taskbar','point'):
            yield from taskbar(panel,value,kind=='taskbar')
        elif kind in ('type','key'):
            global_key=kind=='key' and value in win.GLOBAL_KEYS
            if index==0 and (not global_key or value.startswith(('alt+','win+esquerda','win+direita','win+cima','win+baixo','win+shift+esquerda','win+shift+direita'))):
                yield from activate(previous)
            if not global_key:
                h=win.foreground()
                allowed(h)
                win.guard(h,win.pid(h))
            if kind=='key':
                if panel.pointer.virtual and not global_key:
                    yield from win.steps(win.Action('key',value),win.target(h),rapid=True)
                else:
                    yield from hotkey(value)
            else:
                yield from win.steps(win.Action('type',value),win.target(h),rapid=True)
        h=win.foreground()
        previous=(h,win.pid(h))
    return message

def wait_for_app(before):
    for _ in range(60):
        yield 60
        h=win.foreground()
        if h and h!=before and win.pid(h)!=os.getpid():
            yield 250
            return
    raise win.ControlError('Confira a janela aberta antes de continuar.')

def select_result(results):
    offset=0
    while True:
        group=results[offset:offset+3]
        names=[' · '.join([p.name,p.parent.name]) for p in group]
        labels=' '.join(f'{i+1}) {name[:56]}' for i,name in enumerate(names))
        options=[str(i+1) for i in range(len(group))]
        if len(results)>3:options.append('Mais')
        answer=yield Question('Qual resultado? '+labels,tuple(options),None)
        if answer in ('Mais','mais'):
            offset=offset+3 if offset+3<len(results) else 0
        elif answer in options:
            return group[int(answer)-1]
        else:
            for path in group:
                if win.fold(path.name)==win.fold(answer):return path
