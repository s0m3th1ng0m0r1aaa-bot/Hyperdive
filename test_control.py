"""Run only on an interactive Windows desktop. Operates solely on a temporary test window."""
import sys,os,subprocess,json,time,tempfile
from pathlib import Path

def fixture(folder):
    from tkinter import Tk,Entry,Label,StringVar
    import ctypes
    ctypes.windll.user32.SetProcessDPIAware()
    app=Tk()
    app.title('Teste isolado da ponte')
    app.geometry('460x225+420+410')
    state={'click':0,'double':0,'right':0,'scroll':0,'drag':0}
    value=StringVar()
    entry=Entry(app,textvariable=value,font=('Segoe UI',15))
    entry.pack(fill='x',padx=12,pady=12)
    lab=Label(app,text='Área de teste local',bg='#224567',fg='white',font=('Segoe UI',14))
    lab.pack(fill='both',expand=True,padx=12,pady=8)
    def save(*a):
        state['text']=value.get()
        tmp=folder/'current.json'
        tmp.write_text(json.dumps(state),encoding='utf8')
    def hit(key):
        state[key]+=1
        save()
    value.trace_add('write',save)
    for key,event in [('click','<Button-1>'),('double','<Double-Button-1>'),('right','<Button-3>'),('scroll','<MouseWheel>'),('drag','<B1-Motion>')]:
        lab.bind(event,lambda e,k=key:hit(k))
    app.update()
    entry.focus_force()
    save()
    (folder/'coords.json').write_text(json.dumps([lab.winfo_rootx()+60,lab.winfo_rooty()+40]),encoding='utf8')
    app.after(30000,app.destroy)
    app.mainloop()

def run():
    from painel import Panel,QApplication,win,locate
    from PySide6.QtTest import QTest
    from PySide6.QtCore import Qt
    from unittest.mock import patch
    from dataclasses import replace
    app=QApplication([])
    app.setQuitOnLastWindowClosed(False)
    p=Panel()
    p.pointer.virtual=False  # Exercise the physical fallback and verify actual cursor positions.
    before=win.pos()
    out=[]
    def wait(cond,timeout=3):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            QTest.qWait(25)
            if cond():return
        raise AssertionError('Tempo excedido. '+p.body.toPlainText())
    with tempfile.TemporaryDirectory() as d:
        folder=Path(d)
        # The Windows venv launcher owns a different PID than the Tk window.
        # This isolated fixture uses only the standard library.
        proc=subprocess.Popen([sys._base_executable,str(Path(__file__).resolve()),'--fixture',d],
                              creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            wait(lambda:(folder/'coords.json').exists())
            x,y=json.loads((folder/'coords.json').read_text())
            wait(lambda:win.pid(win.at((x,y)))==proc.pid)
            hwnd=win.at((x,y))
            assert hwnd and win.pid(hwnd)==proc.pid
            p.show()
            p.activateWindow()
            def snap():
                # The fixture writes on every character. A fast input packet can
                # update the file while it is being read.
                for attempt in range(40):
                    try:return json.loads((folder/'current.json').read_text(encoding='utf8'))
                    except (PermissionError,json.JSONDecodeError):
                        if attempt==39:raise
                        time.sleep(.002)
            def start(s):
                p.reset()
                p.raise_()
                p.activateWindow()
                p.bar.edit.setFocus()
                QTest.qWait(90)
                p.last=(hwnd,proc.pid)
                p.bar.edit.setText(s)
                QTest.keyClick(p.bar.edit,Qt.Key_Return)
                if s.lower().startswith(('digite ','pressione ctrl+')):
                    assert p.running and p.card.isHidden()
                    return
                assert p.callback and p.heading.text().startswith('Confirmar em Teste isolado'),p.body.toPlainText()
                assert win.pid(hwnd)==proc.pid
                p.ok.click()
            def finish(name):
                wait(lambda:not p.running)
                assert not p.bar.alert and p.card.isHidden(),p.body.toPlainText()
                QTest.qWait(90)
                out.append(name)
            if p.hotkey:
                win.user.SetForegroundWindow(hwnd)
                QTest.qWait(160)
                assert win.foreground()==hwnd
                win.send(win.chord([17,18,74]))
                wait(lambda:win.foreground()==int(p.winId()))
                assert p.last and p.last[0]==hwnd
                out.append('Ctrl+Alt+J')
            from PySide6.QtCore import QPoint
            screen=app.primaryScreen()
            if screen.devicePixelRatio()==1 and screen.geometry().contains(x,y):
                assert win.at((x+80,y+32))==hwnd and win.at((x,y))==hwnd
                p.last=(hwnd,proc.pid)
                p.preview_monitor()
                assert p.active_image
                from captura import monitor_of
                box=monitor_of(hwnd)
                assert p.active_image[1]==(box[:2],(box[2]-box[0],box[3]-box[1]))
                p.reset()
                out.append('monitor inteiro')
            start('Digite Olá, João!');finish('Unicode')
            assert snap()['text']=='Olá, João!',snap()
            start('Pressione Ctrl+A');finish('Ctrl+A')
            start('Digite Teste');finish('substituição')
            assert snap()['text']=='Teste',snap()
            start('digite '+'abc'*70)
            wait(lambda:len(snap()['text'])>9)
            with patch.object(win,'down',side_effect=lambda v:v==27):p.poll()
            QTest.qWait(80)
            assert len(snap()['text'])<215 and not p.running
            out.append('cancelamento ao detectar Esc simulado')
            for cmd,key in [('clique','click'),('clique duplo','double'),('clique direito','right')]:
                start(f'{cmd} em {x}, {y}')
                finish(cmd)
                assert snap()[key]>0,snap()
                QTest.qWait(500)
            start('role para baixo 2');finish('rolagem')
            assert snap()['scroll']>0,snap()
            start(f'arraste de {x} {y} para {x+130} {y+10}');finish('arraste')
            assert snap()['drag']>0 and not win.down(1),snap()
            start(f'mova para {x+120} {y}');finish('movimento')
            assert win.pos()==(x+120,y)
            assert locate('{"x":350,"y":504}')==(.35,.504)
            assert locate('{"x":-1,"y":2}') is None and locate('{"x":10,"y":20,"command":"delete"}') is None
            try:win.guard(hwnd,proc.pid+1);raise AssertionError('PID não conferido')
            except win.ControlError:out.append('rejeição de destino diferente')
            out.append('validação de coordenadas do modelo')
            print(json.dumps(out,ensure_ascii=False))
            path=Path(__file__).resolve().parent.parent/'evidence'/'windows-control.json'
            if path.parent.is_dir():
                path.write_text(json.dumps(dict(destination='isolated Tk test window',passed=out,escape_simulated=True),ensure_ascii=False,indent=2),encoding='utf8')
        finally:
            p.close()
            if proc.poll() is None:proc.terminate()
            proc.wait(timeout=4)
            if abs(win.pos()[0]-x)<220 and abs(win.pos()[1]-y)<120:win.user.SetCursorPos(*before)

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--fixture':fixture(Path(sys.argv[2]))
    else:run()

