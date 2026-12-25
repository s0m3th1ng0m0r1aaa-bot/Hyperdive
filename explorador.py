"""Confirm Explorer navigation by window handle and actual shell location."""
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
import os
import time
import subprocess
import controle as win

user=win.user
user.GetClassNameW.argtypes=[w.HWND,w.LPWSTR,c.c_int]
user.GetClassNameW.restype=c.c_int
user.ShowWindowAsync.argtypes=[w.HWND,c.c_int]


def is_explorer(hwnd):
    name=c.create_unicode_buffer(64)
    return bool(hwnd and user.IsWindowVisible(hwnd)
                and user.GetClassNameW(hwnd,name,len(name))
                and name.value in ('CabinetWClass','ExploreWClass'))


def locations():
    import comtypes.client as client
    shell=client.CreateObject('Shell.Application',dynamic=True)
    windows=shell.Windows()
    result=[]
    for i in range(windows.Count):
        try:
            window=windows.Item(i)
            handle=int(window.HWND)
            if is_explorer(handle) and not window.Busy:
                path=window.Document.Folder.Self.Path
                if path:result.append((handle,Path(path)))
        except (OSError,AttributeError,TypeError,ValueError):
            continue
    return result


def wait_ready(path=None,previous=(),timeout=6):
    # Poll on the Qt timer. Don't bind a new task to a random foreground window.
    until=time.monotonic()+timeout
    fallback_at=time.monotonic()+2.2
    retried=False
    stable=None
    while time.monotonic()<until:
        yield 80
        try:
            windows=locations()
        except (OSError,AttributeError):
            continue
        candidates=[h for h,p in windows if (p==path if path is not None else h not in previous)]
        active=win.foreground()
        if active in candidates and not user.IsIconic(active):
            if stable==active:
                return active
            stable=active
            continue
        stable=None
        if candidates:
            h=candidates[-1]
            if user.IsIconic(h):user.ShowWindowAsync(h,9)
            user.SetForegroundWindow(h)
        elif not retried and time.monotonic()>=fallback_at:
            retried=True
            # If Windows ignored Win+E or ShellExecute, ask Explorer directly.
            destination=str(path) if path else 'shell:MyComputerFolder'
            subprocess.Popen([str(Path(os.environ['WINDIR'])/'explorer.exe'),destination])
    raise win.ControlError('O Windows não ativou a pasta solicitada no Explorador. Tente novamente.')


def open_home():
    existing={h for h,_ in locations()}
    win.send(win.key_sequence('win+e'))
    return (yield from wait_ready(previous=existing))


def open_folder(path):
    path=Path(path).resolve(strict=True)
    if not path.is_dir():raise win.ControlError('Pasta indisponível.')
    if not any(p==path for _,p in locations()):
        os.startfile(str(path))
    return (yield from wait_ready(path=path))
