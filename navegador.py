"""Navigate explicit site requests using the browser's real address field."""
import ctypes as c
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes as w
from pathlib import Path
from urllib.parse import urlsplit

import controle as win

SITES = {
    "youtube":"www.youtube.com", "you tube":"www.youtube.com",
    "google":"www.google.com", "gmail":"mail.google.com",
    "wikipedia":"pt.wikipedia.org", "github":"github.com",
    "chatgpt":"chatgpt.com", "spotify":"open.spotify.com",
    "netflix":"www.netflix.com", "instagram":"www.instagram.com",
}
worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="Barra do navegador")


def site(text):
    request = win.fold(text).strip().rstrip(".!")
    match = re.fullmatch(
        r"(?:por favor,? )?(?:abra|abre|abrir|acesse|acessar|entre|va|ir|entre no) "
        r"(?:(?:no|na|o|a|para|para o|pro) )?(?:site (?:do |da )?)?"
        r"(.+?)(?: (?:pra mim|para mim|por favor|no navegador))?", request)
    if not match:
        return None
    name = match[1]
    host = SITES.get(name)
    if not host and re.fullmatch(r"(?:https://)?(?:[a-z0-9][a-z0-9-]{0,62}\.)+[a-z]{2,24}/?",name):
        host = name.removeprefix("https://").rstrip("/")
    if host:
        return "https://" + host + "/"


def process_path(hwnd):
    if not hwnd:
        return None
    kernel = c.WinDLL("kernel32")
    kernel.OpenProcess.restype = w.HANDLE
    handle = kernel.OpenProcess(0x1000, False, win.pid(hwnd))
    if not handle:
        return None
    try:
        size = w.DWORD(32768)
        buf = c.create_unicode_buffer(size.value)
        if kernel.QueryFullProcessImageNameW(w.HANDLE(handle),0,buf,c.byref(size)):
            return Path(buf.value)
    finally:
        kernel.CloseHandle(w.HANDLE(handle))


def browser_path(hwnd):
    path = process_path(hwnd)
    if path and path.name.lower() in {"msedge.exe","chrome.exe","brave.exe"}:
        return path


def address_field(hwnd):
    import comtypes.client as client
    u = client.GetModule("UIAutomationCore.dll")
    automation = client.CreateObject(u.CUIAutomation, interface=u.IUIAutomation)
    root = automation.ElementFromHandle(hwnd)
    if root.CurrentClassName != "Chrome_WidgetWin_1":
        return None
    condition = automation.CreatePropertyCondition(30012, "OmniboxViewViews")
    field = root.FindFirst(4,condition)
    if not field or field.CurrentIsOffscreen:
        return None
    bounds = field.CurrentBoundingRectangle
    if bounds.right - bounds.left < 60:
        return None
    point = ((bounds.left+bounds.right)//2,(bounds.top+bounds.bottom)//2)
    value = field.GetCurrentPattern(10002).QueryInterface(u.IUIAutomationValuePattern)
    focused = automation.GetFocusedElement()
    return point, bool(focused and automation.CompareElements(field,focused)), value.CurrentValue


def read_bar(hwnd,owner):
    win.guard(hwnd,owner)
    task = worker.submit(address_field,hwnd)
    until = time.monotonic()+4
    while not task.done():
        if time.monotonic()>until:
            raise win.ControlError("A barra de endereços demorou para responder.")
        yield 12
    win.guard(hwnd,owner)
    try:
        return task.result()
    except Exception:
        raise win.ControlError("O navegador não disponibilizou a barra de endereços.") from None


def navigate(url,previous):
    hwnd = previous[0] if previous and win.pid(previous[0])==previous[1] else None
    existing = browser_path(hwnd)
    if existing:
        if win.foreground()!=hwnd and not win.user.SetForegroundWindow(hwnd):
            raise win.ControlError("Selecione o navegador e tente de novo.")
        owner = win.pid(hwnd)
        yield 60
        field = yield from read_bar(hwnd,owner)
        if not field or field[2] not in ("about:blank","edge://newtab/","chrome://newtab/"):
            win.send(win.chord([17,ord("T")]))
            yield 240
    else:
        edge = Path(os.environ["ProgramFiles(x86)"])/"Microsoft/Edge/Application/msedge.exe"
        if not edge.is_file():
            raise win.ControlError("Abra uma janela do Edge, Chrome ou Brave.")
        subprocess.Popen([str(edge),"--new-window","about:blank"])
        until = time.monotonic()+7
        while time.monotonic()<until:
            yield 75
            hwnd = win.foreground()
            if browser_path(hwnd)==edge and "about:blank" in win.title(hwnd).lower():
                break
        else:
            raise win.ControlError("A nova janela do Edge não ficou ativa.")
        owner = win.pid(hwnd)
    for _ in range(12):
        field = yield from read_bar(hwnd,owner)
        if field and field[2] in ("","about:blank","edge://newtab/","chrome://newtab/"):
            break
        yield 65
    else:
        raise win.ControlError("Abra uma nova guia para continuar.")
    destination = win.target(hwnd)
    yield from win.steps(win.Action("click",point=field[0]),destination,rapid=True)
    yield 55
    field = yield from read_bar(hwnd,owner)
    if not field or not field[1]:
        raise win.ControlError("A barra de endereços perdeu o foco.")
    yield from win.steps(win.Action("key","ctrl+a"),destination,rapid=True)
    yield 25
    yield from win.steps(win.Action("type",url),destination,rapid=True)
    yield 90
    field = yield from read_bar(hwnd,owner)
    if not field or not field[1] or field[2].rstrip("/")!=url.rstrip("/"):
        raise win.ControlError("O texto do endereço mudou. Confira a barra do navegador.")
    yield from win.steps(win.Action("key","enter"),destination,rapid=True)
    host = urlsplit(url).hostname
    for _ in range(25):
        yield 100
        field = yield from read_bar(hwnd,owner)
        if field and not field[1]:
            actual = urlsplit(field[2] if "://" in field[2] else "https://"+field[2]).hostname
            if actual and actual.removeprefix("www.")==host.removeprefix("www."):
                return
    raise win.ControlError("O navegador recebeu o endereço. Confira o carregamento da página.")
