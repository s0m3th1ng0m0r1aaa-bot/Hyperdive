"""Window-directed input with an independent on-screen pointer."""
import ctypes as c
from ctypes import wintypes as w

import win32con as msg
import win32gui
import pywintypes
import controle as win


def post(hwnd, message, value, param):
    try:
        win32gui.PostMessage(hwnd, message, value, param)
    except pywintypes.error as error:
        raise win.ControlError('O aplicativo recusou a entrada virtual.') from error


def focus(root, owner):
    info = win.GUIThreadInfo()
    info.cbSize = c.sizeof(info)
    thread = win.user.GetWindowThreadProcessId(root, None)
    if not thread or not win.user.GetGUIThreadInfo(thread, c.byref(info)):
        raise win.ControlError('Campo de edição indisponível.')
    child = info.focus
    if not child or win.pid(child) != owner or win.user.GetAncestor(child, 2) != root:
        raise win.ControlError('O campo saiu da janela escolhida.')
    return child


def keyboard(action, root, owner, check):
    field = focus(root, owner)

    def verify():
        check()
        if focus(root, owner) != field:
            raise win.ControlError('O campo mudou durante a digitação.')

    if action.kind == 'type':
        for character in action.value:
            verify()
            for key in win.typed(character)[::2]:
                post(field, msg.WM_CHAR, key.data.key.scan, 1)
            yield 6
        return
    verify()
    name = win.shortcut(action.value)
    if name == 'ctrl+a' and win.focused_editor(root) == field:
        post(field, msg.EM_SETSEL, 0, -1)
    elif name and '+' not in name and name not in win.GLOBAL_KEYS:
        vk = win.key_sequence(name)[0].data.key.vk
        param = 1 | (win.user.MapVirtualKeyW(vk, 0) << 16)
        post(field, msg.WM_KEYDOWN, vk, param)
        post(field, msg.WM_KEYUP, vk, param | (3 << 30))
    else:
        # System and application shortcuts require real modifier state.
        win.send(win.key_sequence(action.value))
    yield 22


def packed(point):
    x, y = point
    return (x & 65535) | ((y & 65535) << 16)


def mouse(action, root, box, pointer, check):
    point = action.point or ((box[0]+box[2])//2, (box[1]+box[3])//2)
    check()
    if win.at(point) != root:
        raise win.ControlError('O alvo virtual ficou coberto.')
    try:
        child = win32gui.WindowFromPoint(point)
        if not child or win32gui.GetAncestor(child, 2) != root:
            raise win.ControlError('O destino virtual mudou.')
        owner = win.pid(child)
        def dispatch(where, event, flags=0):
            if win.pid(child) != owner or win32gui.GetAncestor(child, 2) != root:
                raise win.ControlError('O controle foi fechado.')
            coords = packed(win32gui.ScreenToClient(child, where))
            post(child, event, flags, coords)

        pointer.place(point)
        if action.kind == 'move':
            dispatch(point, msg.WM_MOUSEMOVE)
            yield 20
            return
        yield 12
        check()
        if win.at(point) != root or win32gui.WindowFromPoint(point) != child:
            raise win.ControlError('O alvo virtual mudou.')
        if action.kind == 'scroll':
            post(child, msg.WM_MOUSEWHEEL, (int(action.value)*120 & 65535) << 16, packed(point))
            return
        if action.kind not in ('click','right','double','drag'):
            raise win.ControlError('Ação virtual desconhecida.')
        right = action.kind == 'right'
        down = msg.WM_RBUTTONDOWN if right else msg.WM_LBUTTONDOWN
        up = msg.WM_RBUTTONUP if right else msg.WM_LBUTTONUP
        flag = msg.MK_RBUTTON if right else msg.MK_LBUTTON
        current = point
        dispatch(point, msg.WM_MOUSEMOVE)
        dispatch(point, down, flag)
        try:
            if action.kind == 'drag':
                for i in range(1, 13):
                    check()
                    next_point = tuple(round(a+(b-a)*i/12) for a,b in zip(point,action.end))
                    if win.at(next_point) != root:
                        raise win.ControlError('O arraste saiu da janela escolhida.')
                    current = next_point
                    pointer.place(current)
                    dispatch(current, msg.WM_MOUSEMOVE, flag)
                    yield 8
        finally:
            if win.pid(child) == owner:
                dispatch(current, up)
        if action.kind == 'double':
            yield 55
            check()
            if win32gui.WindowFromPoint(point) != child:
                raise win.ControlError('O alvo mudou entre os cliques.')
            dispatch(point, msg.WM_LBUTTONDBLCLK, flag)
            dispatch(point, up)
    except pywintypes.error as error:
        raise win.ControlError('O controle virtual ficou indisponível.') from error
