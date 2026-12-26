"""Read-only background windows. Isolate blocking PrintWindow / UIA calls."""
import base64
import ctypes
from dataclasses import dataclass
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

from PIL import Image
import win32gui
import psutil
import captura
import controle as win


@dataclass(frozen=True)
class Target:
    hwnd: int
    pid: int
    name: str
    born: float

    def valid(self):
        try:
            return (win.pid(self.hwnd) == self.pid and
                    psutil.Process(self.pid).create_time() == self.born)
        except psutil.Error:
            return False


def readable(hwnd, pid):
    try:
        captura.allowed(hwnd, minimized=True)
        if win.pid(hwnd) != pid:
            return False
        affinity = ctypes.c_uint()
        known = win.user.GetWindowDisplayAffinity(ctypes.c_void_p(hwnd), ctypes.byref(affinity))
        return not known or affinity.value == 0
    except win.ControlError:
        return False


def choices():
    from descoberta import private, TOOLS
    result = []

    def visit(hwnd, _):
        pid = win.pid(hwnd)
        if not pid or pid == os.getpid() or not win.user.IsWindowVisible(hwnd):
            return
        title = win.title(hwnd)
        if title == 'Janela sem título' or private(title) or not readable(hwnd, pid):
            return
        try:
            proc = psutil.Process(pid)
            name = proc.name()
            if Path(name).stem.lower() in TOOLS or private(name):
                return
            if win32gui.GetClassName(hwnd) in ('Progman','WorkerW','Shell_TrayWnd'):
                return
            result.append((Target(hwnd, pid, name, proc.create_time()), title[:90]))
        except (psutil.Error, win32gui.error):
            return

    win32gui.EnumWindows(visit, None)
    return result


class Labels:
    """Static, non-password accessibility labels only. No writable fields."""
    def __init__(self):
        import comtypes.client as client
        u = client.GetModule('UIAutomationCore.dll')
        self.api = client.CreateObject(u.CUIAutomation, interface=u.IUIAutomation)
        self.condition = self.api.CreateOrCondition(
            self.api.CreatePropertyCondition(30003, u.UIA_TextControlTypeId),
            self.api.CreatePropertyCondition(30003, u.UIA_StatusBarControlTypeId))

    def read(self, hwnd):
        root = self.api.ElementFromHandle(hwnd)
        nodes = root.FindAll(4, self.condition)
        parts = []
        for i in range(min(nodes.Length, 100)):
            element = nodes.GetElement(i)
            if not element.CurrentIsPassword and element.CurrentProcessId == win.pid(hwnd):
                parts.append((element.CurrentName or '')[:180])
        return '\n'.join(parts)[:3000]


def client_image(hwnd):
    # Ask the application to render into a memory DC even if another window
    # covers its client area. Never bring it forward or unminimize it.
    _, _, width, height = win32gui.GetClientRect(hwnd)
    if min(width, height) < 45 or width * height > 16777216:
        return None
    handle = win32gui.GetDC(hwnd)
    memory = bitmap = previous = None
    try:
        memory = win32gui.CreateCompatibleDC(handle)
        bitmap = win32gui.CreateCompatibleBitmap(handle, width, height)
        previous = win32gui.SelectObject(memory, bitmap)
        rendered = win.user.PrintWindow(ctypes.c_void_p(hwnd),ctypes.c_void_p(memory),3)
        if rendered:
            data = ctypes.create_string_buffer(width*height*4)
            count = ctypes.windll.gdi32.GetBitmapBits(ctypes.c_void_p(int(bitmap)), len(data), data)
            if count == len(data):
                image = Image.frombytes('RGB',(width,height),data.raw,'raw','BGRX',0,1)
                if not captura.blank_frame(image):
                    return image
    finally:
        if previous:
            win32gui.SelectObject(memory,previous)
        if bitmap:
            win32gui.DeleteObject(bitmap)
        if memory:
            win32gui.DeleteDC(memory)
        win32gui.ReleaseDC(hwnd,handle)
    return None


def publish(hwnd, pid, with_labels):
    # Closing the parent's pipe also stops a child blocked on a hung game.
    def watch_parent():
        sys.stdin.buffer.read(1)
        os._exit(0)

    threading.Thread(target=watch_parent, daemon=True).start()
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    labels = None
    while win.pid(hwnd) == pid:
        started = time.perf_counter()
        pixels = text = ''
        minimized = bool(win.user.IsIconic(hwnd))
        if readable(hwnd, pid):
            text = win.title(hwnd)
            try:
                image = client_image(hwnd)
                if image is not None:
                    image.thumbnail((1080, 720), Image.Resampling.BILINEAR)
                    stream = io.BytesIO()
                    image.save(stream, 'JPEG', quality=86)
                    pixels = base64.b64encode(stream.getvalue()).decode('ascii')
            except (ValueError, OSError, win32gui.error):
                pass
            if with_labels and (minimized or not pixels):
                try:
                    labels = labels or Labels()
                    text += '\n' + labels.read(hwnd)
                except Exception:
                    pass
        if not readable(hwnd, pid):
            pixels = text = ''
        print(json.dumps([started, minimized, text, pixels]), flush=True)
        time.sleep(max(.05, .82 - (time.perf_counter()-started)))


class WindowFeed:
    def __init__(self, target, with_labels=True):
        self.target = target
        self.latest = None
        exe = Path(sys.executable).with_name('python.exe')
        self.child = subprocess.Popen(
            [str(exe), '-u', str(Path(__file__).resolve()), str(target.hwnd),
             str(target.pid), str(int(with_labels))],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW)
        self.thread = threading.Thread(target=self.receive, daemon=True)
        self.thread.start()

    def receive(self):
        with self.child.stdout as out:
            for line in out:
                try:
                    taken, minimized, text, data = json.loads(line)
                    image = None
                    if data:
                        with Image.open(io.BytesIO(base64.b64decode(data))) as frame:
                            image = frame.convert('RGB')
                    self.latest = taken, minimized, text, image
                except (OSError, ValueError):
                    self.latest = None

    def read(self):
        item = self.latest
        if not item or time.perf_counter() - item[0] > 2.5:
            return None
        if not self.target.valid() or not readable(self.target.hwnd, self.target.pid):
            return None
        return item

    def close(self):
        self.child.stdin.close()
        try:
            self.child.wait(.4)
        except subprocess.TimeoutExpired:
            self.child.kill()
            self.child.wait()
        self.thread.join(.5)
        self.latest = None


if __name__ == '__main__':
    publish(*map(int, sys.argv[1:]))
