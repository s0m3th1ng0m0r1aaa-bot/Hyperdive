"""Hyperdive for Windows. Only explicit actions and user-approved frames."""
from visual import *
from ponteiro import Pointer
import rapido,primeira,Integracoes,navegador,sistema
from rtc_video import Video
from captura import monitor_of
from terra import Live,Question,allowed,MODEL,MAX_CALLS,frame_for
from bridge import prepare,MAX_BYTES
from diagnostic_input import watch
from chatgpt_plan import ChatGPTPlan,PlanError,connected,sign_in
from mock_server import synthetic
from dataclasses import replace
from pathlib import Path
import sys,os,json,time,threading,re
from queue import Queue,Empty

NAMES={'click':'Clique','double':'Clique duplo','right':'Clique direito','move':'Mover cursor',
       'drag':'Arrastar','scroll':'Rolar','type':'Digitar','key':'Pressionar'}
HELP=('Hyperdive 1.3.1 · O vídeo WebRTC local começa com a tarefa visual. Use + para ligar ou desligar.\n\nEm + → Hypervision, preencha a condição e a tarefa e escolha Observar e agir. Deixe a tarefa vazia para só receber um aviso. Ctrl + Alt + J traz a barra de volta.\n\nDurante uma tarefa, Ctrl + Alt + J pausa para ajustar o pedido. F2 mostra o último resultado.\n\nDigite ? e uma pergunta para consultar a tela inteira. Responda às perguntas na própria tela.\n\nA leitura abrange o monitor inteiro. Esc encerra.\n\nDigite um pedido e pressione Enter.\n\n'
      '• Digite Olá, João!\n• Clique  (marque o ponto na tela)\n• Clique duplo em 420, 300\n'
      '• Clique direito\n• Mova para 540, 300\n• Arraste de 250, 180 até 450, 300\n'
      '• Procure e abra o arquivo notas.txt em Documentos\n• Clique no Edge na barra de tarefas\n'
      '• Crie uma nova área de trabalho\n• Win + Ctrl + Esquerda\n• Abra a calculadora\n'
      '• Role para baixo 3\n• Pressione Ctrl+A\n\n'
      'Para perguntar ao ChatGPT ou localizar um botão pelo nome, confira a imagem do monitor. '
      'Esc cancela. Arraste a borda da barra para mover.')

def locate(reply):
    s=reply.strip()
    if s.startswith(chr(96)*3):s=s.strip(chr(96)).removeprefix('json').strip()
    try:point=json.loads(s)
    except ValueError:return None
    if not isinstance(point,dict) or set(point)!={'x','y'}:return None
    if not all(type(v) is int and 0<=v<=1000 for v in point.values()):return None
    return point['x']/1000,point['y']/1000

class Panel(QWidget):
    def __init__(self):
        super().__init__(None,FLAGS)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle('Hyperdive')
        icon = Path(os.environ.get('LOCALAPPDATA',''))/'Hyperdive'/'skydive.ico'
        if icon.is_file():
            from PySide6.QtGui import QIcon
            self.setWindowIcon(QIcon(str(icon)))
        self.provider=None
        rapido.warmup()
        self.early=None
        self.prepare_connection=True
        self.use_video = True
        self.warm_video = None
        self.last_plan=None
        self.last_report=None
        self.live=None
        self.watch = None
        self.event_report = None
        self.event_condition = None
        self.after_activation = None
        self.inline=False
        self.home=None
        self.pin=Pin(self)
        self.pointer=Pointer(self)
        QApplication.instance().aboutToQuit.connect(self.pointer.stop)
        self.ask_cancel=None
        self.jobs=Queue()
        self.generation=0
        self.last=None
        self.picker=None
        self.action_task=None
        self.system_goal=None
        self.running=False
        from PySide6.QtCore import QSharedMemory
        self.running_flag=QSharedMemory('ControlDevice.Terra.Working')
        self.callback=None
        self.active_image=None
        self.hotkey=False
        self.track()
        self.orb=Orb(self)
        self.orb.hide()
        self.bar=Composer(self)
        self.bar.edit.returnPressed.connect(self.submit)
        self.bar.edit.textEdited.connect(self.fresh_edit)
        self.bar.edit.textChanged.connect(self.resize_bar)
        self.bar.more.clicked.connect(self.menu)
        self.bar.go.clicked.connect(self.submit)
        self.bar.setContextMenuPolicy(Qt.CustomContextMenu)
        self.bar.customContextMenuRequested.connect(self.menu)
        self.closebtn=Glyph('close','Fechar a ponte',self)
        self.closebtn.setStyleSheet('background:#292b30;')
        self.closebtn.clicked.connect(self.close)
        self.closebtn.hide()
        self.card=QFrame(self)
        self.card.setObjectName('details')
        self.card.setStyleSheet('QFrame#details{background:#202124;border:1px solid rgba(255,255,255,62);border-radius:18px;}'
          'QLabel,QTextBrowser{color:#fafafa;background:transparent;border:0;}'
          'QPushButton{background:#36383d;color:#eff3fb;border:none;border-radius:13px;padding:6px 13px;}'
          'QPushButton:hover{background:#4c5056;} QPushButton#ok{background:#2166a4;color:white;}'
          'QPushButton#ok:hover{background:#174d82;}')
        layout=QVBoxLayout(self.card)
        layout.setContentsMargins(15,12,15,12);layout.setSpacing(8)
        self.heading=QLabel()
        self.heading.setTextFormat(Qt.PlainText)
        self.heading.setFont(font(13,True))
        self.heading.setWordWrap(True)
        self.preview=QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.body=QTextBrowser()
        self.body.setOpenLinks(False);self.body.setFont(font(13))
        self.body.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body.setFrameStyle(0)
        layout.addWidget(self.heading);layout.addWidget(self.preview);layout.addWidget(self.body)
        row=QHBoxLayout()
        row.addStretch()
        self.back=QPushButton('Fechar')
        self.back.clicked.connect(self.reset)
        self.ok=QPushButton()
        self.ok.setObjectName('ok')
        self.ok.clicked.connect(self.accept)
        for button in [self.back,self.ok]:
            row.addWidget(button);button.setFont(font(12,True));button.setCursor(Qt.PointingHandCursor)
        layout.addLayout(row)
        self.card.hide()
        self.notice=QLabel(self)
        self.notice.setTextFormat(Qt.PlainText)
        self.notice.setFont(font(12,True))
        self.notice.setStyleSheet('background:rgba(24,25,28,226);color:#ffffff;border:1px solid rgba(255,255,255,42);border-radius:13px;padding:4px 12px;')
        self.notice.hide()
        from legenda import FloatingReply
        self.bubble=FloatingReply(self)
        self.choices=self.bubble.choices
        self.clear_notice=QTimer(self)
        self.clear_notice.setSingleShot(True)
        self.clear_notice.timeout.connect(self.unnotice)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(35)
        self.key=QShortcut(QKeySequence('Esc'),self)
        self.key.activated.connect(self.reset)
        self.reportkey=QShortcut(QKeySequence('F2'),self)
        self.reportkey.activated.connect(self.report)
        self.helpkey=QShortcut(QKeySequence('F1'),self)
        self.helpkey.activated.connect(self.help)
        self.reset()
        s=QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        a=s.availableGeometry()
        self.move(a.center().x()-self.width()//2,a.top()+16)
        self.hotkey=bool(win.user.RegisterHotKey(int(self.winId()),49,0x4003,0x4a))
        self.bar.edit.setToolTip(self.hint())

    def nativeEvent(self,kind,message):
        if getattr(self,'hotkey',False) or getattr(self,'live',None) is not None:
            msg=win.w.MSG.from_address(int(message))
            if msg.message==0x0312 and msg.wParam==50 and self.live is not None:
                self.reset()
                return True,0
            if msg.message==0x0312 and msg.wParam==49 and self.hotkey:
                if self.inline:
                    self.bubble.activateWindow();self.bubble.edit.setFocus()
                elif self.watch:
                    self.show()
                    self.raise_()
                    self.activateWindow()
                    self.bar.edit.setToolTip(self.watch.state + ' · Esc encerra')
                elif self.live:self.live.interrupt_for_guidance()
                elif not self.picker and not self.running:
                    self.track()
                    self.preconnect()
                    self.show();self.raise_();self.activateWindow()
                    win.user.SetForegroundWindow(int(self.winId()))
                    self.bar.edit.setFocus()
                return True,0
        return super().nativeEvent(kind,message)

    def track(self):
        h=win.foreground()
        if h and win.pid(h)!=os.getpid() and win.user.IsWindowVisible(h):
            self.last=(h,win.pid(h))
    def poll(self):
        if self.running and not self.watch and win.down(27):
            self.reset();return
        if self.watch:
            self.bar.edit.setToolTip(self.watch.state + ' · Ctrl + Alt + J para voltar')
        if not self.running and self.card.isHidden() and not self.picker:self.track()
        try:g,fn,result,error=self.jobs.get_nowait()
        except Empty:return
        if self.generation!=g:return
        self.busy(False)
        if error:self.problem(PlanError(error))
        else:
            try:fn(result)
            except Exception as e:self.problem(e)

    def display(self):
        wide=not self.card.isHidden()
        w=402 if wide else ((350 if self.bar.edit.text() else 256))
        cx=self.x()+self.width()//2
        top=58 if not self.orb.isHidden() else 11
        self.bar.setGeometry(14,top,w-28,42)
        self.orb.move((w-58)//2,1)
        self.closebtn.move(w-28,top-10)
        self.closebtn.raise_()
        bottom=top+42
        if wide:
            self.card.setFixedWidth(w-28)
            self.card.setFixedHeight(self.card.layout().sizeHint().height())
            self.card.move(14,bottom+5)
            bottom+=self.card.height()+5
        if not self.notice.isHidden():
            self.notice.adjustSize()
            self.notice.move((w-self.notice.width())//2,bottom+4)
            bottom+=self.notice.height()+4
        self.setFixedSize(w,bottom+14)
        self.clip_panel()
        if self.isVisible():
            a=self.screen().availableGeometry()
            self.move(max(a.left(),min(cx-w//2,a.right()-w)),max(a.top(),min(self.y(),a.bottom()-self.height())))
        self.update()

    def clip_panel(self):
        # Limit native window effects and pointer hits to the actual controls.
        region=QRegion()
        for widget,radius in [(self.bar,21),(self.card,18),(self.notice,13),(self.orb,28),(self.closebtn,13)]:
            if widget.isHidden():continue
            path=QPainterPath()
            path.addRoundedRect(QRectF(widget.geometry()),radius,radius)
            region=region.united(QRegion(path.toFillPolygon().toPolygon()))
        if not region.isEmpty() and region!=self.mask():self.setMask(region)
    def preconnect(self):
        if self.use_video and self.prepare_connection and not self.running:
            self.pointer.prepare()
            if self.warm_video is None or self.warm_video.closed.is_set():
                self.warm_video = Video()
        if self.provider is None and self.prepare_connection and not self.running and (self.early is None or self.early.closed):
            self.early=primeira.Session()
    def fresh_edit(self):
        if not self.active_image and not self.running and self.bar.edit.text().strip() and not self.bar.edit.text().startswith('?'):
            self.preconnect()
        self.bar.alert=False
        self.bar.update()
        if not self.active_image and not self.running:
            self.card.hide()
            self.callback=None
            self.notice.hide()
            self.display()
    def resize_bar(self):self.display()
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        if self.closebtn.isVisible():
            p.setPen(QPen(QColor('#cbd2df'),1));p.setBrush(QColor('#f9fafc'))
            p.drawEllipse(QPointF(self.closebtn.geometry().center()),9.5,9.5)
    def enterEvent(self,e):self.closebtn.setVisible(not self.running);self.clip_panel();self.update()
    def leaveEvent(self,e):self.closebtn.hide();self.clip_panel();self.update()
    def busy(self,value,label=''):
        self.running=value
        self.bar.alert=False
        if value and not self.running_flag.isAttached():self.running_flag.create(1)
        elif not value and self.running_flag.isAttached():self.running_flag.detach()
        self.bar.busy=value
        self.bar.edit.setReadOnly(value)
        self.bar.more.setEnabled(not value)
        self.orb.hide()
        self.bar.more.setVisible(not value)
        if value:
            self.closebtn.hide();self.card.hide();self.notice.hide()
            self.bar.edit.clear()
        self.bar.edit.setPlaceholderText('Control device' if not value or self.live else label)
        if value and self.live:
            self.clear_notice.stop()
            self.progress(self.live.goal)
        self.bar.sync()
        self.display()

    def progress(self,text):
        if self.running and not self.inline:
            self.bar.go.setAccessibleDescription(text)

    def finished_task(self,title,message,info='',*,failed=False):
        if self.event_report:
            info = (info + '\n\n' + self.event_report).strip()
        self.reset()
        self.last_report=(title,(message+'\n\n'+info).strip())
        self.heading.setText(title)
        self.body.setPlainText(self.last_report[1])
        self.card.hide()
        self.bar.alert=failed
        self.bar.edit.setPlaceholderText('Pausado · F2' if failed else 'Control device')
        self.bar.edit.setToolTip(message+'  ·  F2' if failed else self.hint())
        self.bar.update()
        self.display()

    def hint(self):
        scope=self.provider.label if self.provider else 'GPT-6.1 Terra · Fast'
        return f'{scope}  ·  Monitor inteiro  ·  Esc para parar  ·  F2 resultado'

    def report(self):
        if not self.running and self.last_report:
            self.clear_inline()
            self.details(*self.last_report)

    def ask_inline(self,q):
        self.notice.hide()
        self.pointer.stop()
        self.inline=True
        self.bar.edit.setPlaceholderText('Control device')
        self.bar.sync()
        self.display()
        target=self.screen()
        if self.live and getattr(self.live,'hwnd',0):
            try:
                l,t,r,b=win.rect(self.live.hwnd)
                target=QGuiApplication.screenAt(QPointF((l+r)/2,(t+b)/2).toPoint()) or target
            except Exception:pass
        if q.point:
            for screen in QGuiApplication.screens():
                geo=screen.geometry()
                d=screen.devicePixelRatio()
                x=geo.x()+round((q.point[0]-geo.x())/d)
                y=geo.y()+round((q.point[1]-geo.y())/d)
                if not geo.contains(x,y):continue
                target=screen
                self.pin.move(x-19,y-19);self.pin.show()
                break
        self.bubble.present(q,target)

    def clear_inline(self):
        if not self.inline:return
        self.inline=False
        self.pin.hide()
        self.bubble.clear()
        self.display()
    def answer(self,text):
        if not self.inline or not text.strip():return
        if self.action_task is not None:
            self.clear_inline()
            self.advance(text.strip())
            return
        if not self.live:return
        try:
            self.clear_inline()
            self.busy(True,'Retomando…')
            self.live.respond(text.strip())
            self.pointer.start()
        except Exception as e:self.problem(e)
    def reset(self,*,keep_prepared=False,keep_event=False):
        if not keep_event:
            self.event_report = self.event_condition = None
        self.after_activation = None
        if self.watch:
            self.watch.stop()
            self.watch = None
            self.bar.edit.setToolTip(self.hint())
        if self.live is not None:
            self.live.stop()
            self.live=None
        if self.warm_video:
            self.warm_video.close()
            self.warm_video = None
        if self.early:
            self.early.close()
            self.early=None
        if not keep_prepared:self.pointer.stop()
        self.clear_notice.stop()
        self.clear_inline()
        if self.ask_cancel:
            self.ask_cancel.set()
            self.ask_cancel=None
        self.system_goal=None
        self.generation+=1
        if self.action_task is not None:
            self.action_task.close()
            self.action_task=None
        self.callback=None
        self.card.hide();self.notice.hide();self.preview.clear();self.body.clear()
        self.active_image=None
        self.bar.edit.clear()
        self.busy(False)
        self.display()

    def unnotice(self):
        self.notice.hide();self.display()
    def toast(self,text):
        self.reset()
        self.notice.setText(text);self.notice.show()
        self.clear_notice.start(2400);self.display()
    def closeEvent(self,e):
        if self.hotkey:win.user.UnregisterHotKey(int(self.winId()),49)
        self.hotkey=False
        self.reset()
        if self.picker:self.picker.close()
        e.accept()
    def problem(self,e):
        message=str(e) if isinstance(e,(ValueError,win.ControlError,PlanError)) else 'Confira a janela ou a imagem e tente novamente.'
        self.finished_task('Ação interrompida',message,failed=True)
    def details(self,title,text,action='',fn=None,pm=None):
        if pm is None:self.active_image=None
        self.notice.hide()
        self.callback=fn
        self.bar.sync()
        self.heading.setText(title)
        self.body.setPlainText(text)
        self.body.document().setTextWidth(332)
        self.body.setFixedHeight(max(32,min(310,round(self.body.document().size().height())+6)))
        self.preview.setVisible(pm is not None)
        if pm is not None:self.preview.setPixmap(pm.scaled(338,173,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        else:self.preview.clear()
        self.back.setText('Cancelar' if fn else 'Fechar')
        self.ok.setText(action);self.ok.setVisible(fn is not None)
        self.card.show()
        self.display()
        self.raise_()
    def accept(self):
        if not self.callback:return
        f=self.callback;self.callback=None
        try:f()
        except Exception as e:self.problem(e)
    def task(self,label,worker,done):
        self.generation+=1
        g=self.generation
        self.busy(True,label)
        def run():
            try:self.jobs.put((g,done,worker(),None))
            except PlanError as e:self.jobs.put((g,None,None,str(e)))
            except Exception:self.jobs.put((g,None,None,'Confira o arquivo ou a conexão e tente de novo.'))
        threading.Thread(target=run,daemon=False).start()
    def help(self):
        if not self.running:
            self.reset()
            self.details('Como controlar',('Ctrl + Alt + J traz a barra para a frente.\n' if self.hotkey else '')+HELP)
    def menu(self,*a):
        if self.running:return
        m=QMenu(self)
        m.setStyleSheet('QMenu{background:#fafbff;color:#222833;border:1px solid #bec8d7;padding:6px;} QMenu::item{padding:7px 20px;} QMenu::item:selected{background:#e0e8f4;border-radius:6px;} QMenu::separator{height:1px;background:#d8dde5;margin:4px;}')
        m.setFont(font(13))
        m.addAction('Hypervision…', lambda:self.setup_watch(self.bar.edit.text().strip()))
        virtual = m.addAction('Mouse e teclado virtuais')
        virtual.setCheckable(True)
        virtual.setChecked(self.pointer.virtual)
        virtual.toggled.connect(lambda on:setattr(self.pointer, 'virtual', on))
        m.addSeparator()
        streaming = m.addAction('Vídeo em tempo real · WebRTC')
        streaming.setCheckable(True)
        streaming.setChecked(self.use_video)
        streaming.toggled.connect(self.select_video)
        providers=m.addMenu('Inteligência artificial')
        def add_provider(label,profile):
            action=providers.addAction(label.replace('&','&&'))
            action.setCheckable(True)
            action.setChecked(profile==self.provider)
            action.triggered.connect(lambda checked=False:self.select_provider(profile))
        add_provider('GPT-6.1 Terra · ChatGPT',None)
        for filename,profile in Integracoes.profiles():
            if profile:
                add_provider(profile.label,profile)
            else:
                providers.addAction(filename+' · configuração inválida').setEnabled(False)
        providers.addSeparator()
        providers.addAction('Abrir pasta de integrações',lambda:os.startfile(str(Integracoes.FOLDER)))
        for name,fn in [('Perguntar sobre a tela  ·  ?',self.prepare_question),('Conferir monitor inteiro…',self.preview_monitor),('',''),('Abrir imagem…',self.file),('Abrir pasta .frames…',self.folder),('Imagem de teste',lambda:self.picture(prepare(synthetic(),None),'',None)),('',''),('Marcar um clique',lambda:self.pick(win.Action('click'))),('Último resultado    F2',self.report),('Comandos e atalhos    F1',self.help),('Conta do ChatGPT',self.account),('',''),('Fechar a ponte',self.close)]:
            if not name:m.addSeparator()
            else:m.addAction(name,fn)
        m.exec(self.bar.mapToGlobal(self.bar.rect().bottomLeft()))
        m.deleteLater()
    def setup_watch(self, goal):
        from hv_dialog import Setup
        previous = self.last
        self.reset()
        provider = self.provider.name if self.provider else 'GPT-6.1 Terra'
        dialog = Setup(self, goal, previous, provider)
        try:
            if dialog.exec():
                self.begin_watch(dialog.goal.text().strip(), dialog.targets,
                                 previous, dialog.ai.isChecked(), dialog.action.text().strip())
        finally:
            dialog.deleteLater()

    def begin_watch(self, goal, targets, previous, enrich, action=''):
        from hypervision import Watch
        self.reset()
        anchor = targets[0].hwnd if targets else previous[0] if previous else int(self.winId())
        box = monitor_of(anchor)
        self.busy(True, 'Hypervision → ação' if action else 'Hypervision')
        handle = int(self.winId())
        generation = self.generation
        self.watch = Watch(goal, tuple(targets), box, (handle, win.rect(handle)),
                           self.provider or ChatGPTPlan(), enrich=enrich, action=action)
        self.watch.start(lambda result:self.jobs.put(
            (generation, self.watch_result, result, None)))

    def watch_result(self, result):
        session = self.watch
        if not session or session.cancel.is_set():
            return
        if session.action and result.matched:
            self.reset()
            if win.down(27):
                return
            self.event_report = f'Hypervision · {session.goal}\n{result.message}\n{result.detail}'
            self.last_report = ('Hypervision', self.event_report)
            self.event_condition = {'condição': session.goal}
            if session.kind == 'crash' and session.targets:
                self.event_condition['processo encerrado'] = session.targets[0].name
            # A closed process has no input destination. Never reuse the window
            # that happened to be active when the watch was armed.
            self.last = None
            target = result.target
            items = sistema.plan(session.action)
            needs_target = not items or items[0].kind in ('key', 'type')
            if target and needs_target:
                if not target.valid():
                    raise win.ControlError('A janela observada mudou. Ação cancelada.')
                allowed(target.hwnd, minimized=True)
                if win.user.IsIconic(target.hwnd) or win.foreground() != target.hwnd:
                    import descoberta
                    self.busy(True, 'Hypervision')
                    self.after_activation = (target, session.action)
                    self.action_task = descoberta.activate(target.hwnd)
                    self.schedule(1)
                    return
                self.last = (target.hwnd, target.pid)
            self.start_task(session.action)
            return
        if session.action:
            result = replace(result, message='Ação não iniciada. ' + result.message)
        self.finished_task('Hypervision', result.message, result.detail)
        self.bubble.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.ask_inline(Question(result.message[:360], (), None, diagnostic=True))

    def select_video(self, enabled):
        if self.running:
            return
        self.use_video = enabled
        if not enabled and self.warm_video:
            self.warm_video.close()
            self.warm_video = None

    def select_provider(self,profile):
        if self.running:return
        if self.early:
            self.early.close()
            self.early=None
        self.last_plan=None
        self.provider=profile
        self.bar.edit.setToolTip(self.hint())
        self.bar.edit.setFocus()

    def prepare_question(self):
        text=self.bar.edit.text().strip().lstrip('?').strip()
        self.reset()
        self.bar.edit.setText('? '+text)
        self.bar.edit.setFocus()
    def monitor_frame(self):
        if not self.last or win.pid(self.last[0])!=self.last[1]:
            raise ValueError('Selecione a janela e volte com Ctrl + Alt + J.')
        h=self.last[0]
        allowed(h)
        return frame_for(monitor_of(h), win.rect(int(self.winId())))

    def preview_monitor(self):
        try:
            image, box = self.monitor_frame()
            self.picture(image, self.bar.edit.text(), (box[:2], (box[2]-box[0], box[3]-box[1])))
        except Exception as error:
            self.problem(error)

    def question(self,question):
        im,_ = self.monitor_frame()
        cancel=threading.Event()
        self.ask_cancel=cancel
        def worker():
            out=[]
            (self.provider or ChatGPTPlan()).send(im,out.append,question=question,cancel=cancel)
            return ''.join(out)
        self.task('Lendo a tela…',worker,lambda answer:self.details(question[:80],answer))
    def system_task(self,goal):
        items=sistema.plan(goal)
        if not items:return False
        previous=self.last
        self.reset(keep_event=True)
        self.busy(True,'Control device')
        self.system_goal=goal if len(items)==1 else None
        if self.pointer.virtual:self.pointer.start()
        self.action_task=sistema.run(self,items,previous)
        self.schedule(15)
        return True

    def open_site(self,url):
        previous=self.last
        self.reset(keep_event=True)
        self.busy(True,'Control device')
        self.pointer.start()
        self.action_task=navegador.navigate(url,previous)
        self.schedule(20)

    def start_task(self,goal=None):
        if goal is None:
            goal=self.bar.edit.text().strip()
        if not goal:
            self.bar.edit.setFocus()
            return
        if not self.event_condition and goal.startswith("?") and goal[1:].strip():
            self.question(goal[1:].strip())
            return
        if self.system_task(goal):return
        url=navegador.site(goal)
        if url:
            self.open_site(url)
            return
        self.begin_agent(goal)

    def begin_agent(self,goal,*,search_only=False):
        h=None
        if not search_only and self.last and win.pid(self.last[0])==self.last[1]:
            h=self.last[0]
            try:allowed(h)
            except win.ControlError:h=None
        self.preconnect()
        self.pointer.prepare()
        started=time.perf_counter()
        early,self.early=self.early,None
        video, self.warm_video = self.warm_video, None
        if self.use_video and video is None:
            video = Video()
        self.reset(keep_prepared=True,keep_event=True)
        try:
            self.live = Live(self, goal, h, early=early, model=self.provider, video=video)
        except Exception:
            if early:early.close()
            if video:video.close()
            raise
        self.live.start=started
        self.busy(True,'Terra  ·  Iniciando  ·  Esc')
        self.live.begin()
        self.pointer.start()

    def account(self):
        def state(ok):
            if ok:self.details('GPT-6.1 Terra · Conectado','Plano ChatGPT via Codex. O modo automático consulta o Terra durante a tarefa. Esc encerra a sessão.')
            else:self.details('Conectar ao ChatGPT','Conclua o login oficial no navegador.','Entrar',lambda:self.task('Conectando…',sign_in,state))
        self.task('Verificando conta…',connected,state)
    def file(self):
        f=QFileDialog.getOpenFileName(self,'Abrir imagem','','Imagens (*.jpg *.png *.jpeg)')[0]
        if not f:return
        try:
            with Path(f).open('rb') as data:self.picture(prepare(data.read(MAX_BYTES+1),None),self.bar.edit.text(),None)
        except Exception as e:self.problem(e)
    def folder(self):
        f=QFileDialog.getExistingDirectory(self,'Selecionar pasta .frames')
        if not f:return
        ask=self.bar.edit.text()
        self.task('Carregando quadro…',lambda:prepare(next(watch(f)),None),lambda im:self.picture(im,ask,None))
    def pick(self,request):
        s=QGuiApplication.screenAt(QCursor.pos()) or self.screen()
        self.card.hide()
        self.hide()
        self.picker=Picker(s)
        self.picker.picked.connect(lambda val:QTimer.singleShot(150,lambda:self.picked(val,request)))
        self.picker.show();self.picker.raise_();self.picker.activateWindow()
    def picked(self,val,request):
        self.picker=None
        try:
            if not val:self.reset();return
            self.review(replace(request,point=val))
        except Exception as e:self.problem(e)
        finally:
            self.show();self.display();self.raise_();self.activateWindow()

    def picture(self,im,ask,context):
        self.active_image=(im,context)
        self.bar.edit.setText(ask)
        self.bar.edit.setFocus()
        name=self.provider.name if self.provider else 'ChatGPT'
        self.details('Enviar esta imagem para '+name+'?', 'Você pode editar o pedido acima.',
                     'Enviar',lambda:self.analyze(im,self.bar.edit.text().strip(),context),pixmap(im))

    def analyze(self,im,ask,context):
        a=win.parse(ask)
        find=bool(a and a.kind=='locate' and context)
        cancel=threading.Event()
        self.ask_cancel=cancel
        client=self.provider or ChatGPTPlan()
        def worker():
            chunks=[]
            client.send(im,chunks.append,question=ask,locate=find,cancel=cancel)
            return ''.join(chunks)
        def done(reply):
            self.active_image=None
            if not find:self.details(self.provider.name if self.provider else 'ChatGPT',reply);return
            xy=locate(reply)
            if not xy:self.details('Alvo não identificado','Use “clique” e marque o ponto.');return
            origin,size=context
            point=tuple(origin[i]+round(xy[i]*(size[i]-1)) for i in (0,1))
            kind='right' if 'direito' in ask.lower() else 'double' if 'duplo' in ask.lower() or 'duas vezes' in ask.lower() else 'move' if win.fold(ask).startswith('mov') else 'click'
            pm=pixmap(im).scaled(338,173,Qt.KeepAspectRatio,Qt.SmoothTransformation)
            p=QPainter(pm);p.setRenderHint(QPainter.Antialiasing)
            x,y=xy[0]*(pm.width()-1),xy[1]*(pm.height()-1)
            p.setPen(QPen(QColor('#ffffff'),4));p.drawEllipse(QPointF(x,y),7,7)
            p.setPen(QPen(QColor('#006cff'),2));p.drawEllipse(QPointF(x,y),7,7);p.end()
            self.review(win.Action(kind,point=point),pm)
        self.task('Localizando…' if find else 'Analisando…',worker,done)

    def review(self,a,pm=None):
        if a.point:h=win.at(a.point)
        elif self.last and win.pid(self.last[0])==self.last[1]:h=self.last[0]
        else:h=None
        if not h or win.pid(h)==os.getpid():
            raise ValueError('Clique primeiro na janela de destino e volte à barra. O ponto precisa estar fora da ponte.')
        destination=win.target(h)
        what=NAMES[a.kind]
        if a.kind=='type':what+=' “'+a.value+'”'
        elif a.kind=='key':what+=' '+a.value.upper()
        elif a.kind=='scroll':what+=f' {abs(int(a.value))} passos para '+('cima' if int(a.value)>0 else 'baixo')
        else:what+=' em '+str(a.point)+(' até '+str(a.end) if a.end else '')
        before=win.title(h)
        self.active_image=None
        self.bar.edit.clear()
        self.pointer.prepare()
        self.details('Confirmar em '+before[:60]+'?',what+'\nEsc interrompe a ação.', 'Executar',
                     lambda:self.execute(a,destination,before),pm)
    def execute(self,a,destination,before):
        h,process,box=destination
        if win.target(h)!=destination or win.title(h)!=before:raise win.ControlError('A janela mudou. Confirme novamente.')
        self.generation+=1
        self.busy(True,NAMES[a.kind]+'…')
        if win.foreground()!=h and not win.user.SetForegroundWindow(h):
            raise win.ControlError('Não consegui ativar a janela. Selecione o destino novamente.')
        self.pointer.start()
        self.action_task=win.steps(a,destination,rapid=True)
        self.schedule(55)
    def schedule(self,ms):
        g=self.generation
        QTimer.singleShot(ms,lambda:self.advance() if self.generation==g else None)
    def advance(self,answer=None):
        try:
            step=self.action_task.send(answer)
            if isinstance(step,Question):
                self.ask_inline(step)
            else:self.schedule(step)
        except StopIteration as completed:
            if self.after_activation:
                target, goal = self.after_activation
                self.after_activation = self.action_task = None
                try:
                    if not target.valid() or win.foreground() != target.hwnd:
                        raise win.ControlError('O destino mudou. Ação cancelada.')
                    allowed(target.hwnd)
                    self.last = (target.hwnd, target.pid)
                    self.start_task(goal)
                except Exception as e:
                    self.problem(e)
                return
            if isinstance(completed.value, Question):
                self.finished_task('Hyperdive', completed.value.text)
                self.ask_inline(completed.value)
            else:
                self.finished_task('Hyperdive',completed.value or 'Concluído')
        except sistema.NoMatch as error:
            if not self.system_goal:
                self.problem(error)
                return
            try:self.begin_agent(self.system_goal,search_only=True)
            except Exception as cause:self.problem(cause)
        except Exception as e:self.problem(e)
    def submit(self):
        if self.inline:
            if self.sender()==self.bar.go:self.reset()
            return
        if self.running:self.reset();return
        try:
            text=self.bar.edit.text().strip()
            request = re.fullmatch(r'hypervision\b\s*:?\s*(.*)', text, re.I)
            if request:
                self.setup_watch(request[1].strip())
                return
            if self.active_image:
                im,ctx=self.active_image
                self.analyze(im,text,ctx);return
            from hypervision import conditional
            if conditional(text):
                self.setup_watch(text)
                return
            if not text and self.callback:
                return
            if not text:
                self.bar.edit.setFocus()
                QTimer.singleShot(140,self.dictate)
                return
            if win.fold(text).strip(' !.,') in ('oi','ola','bom dia','boa tarde','boa noite'):
                self.reset()
                self.bar.edit.setPlaceholderText('Como posso ajudar?')
                self.bar.edit.setFocus()
                return
            if win.fold(text) in ('ajuda','comandos','?'):self.help();return
            if text.startswith('?') and text[1:].strip():
                self.question(text[1:].strip());return
            if text.endswith('?') and not text.lower().startswith(('auto:','terra:','tela:')):
                if re.match(r'^(?:voce |vc )?(?:pode|poderia|consegue|da pra|da para|seria possivel|por favor)\b',win.fold(text)):
                    self.begin_agent(text)
                    return
                self.details('Perguntar sobre a tela?', 'Envia uma imagem do monitor inteiro ao provedor selecionado. Para enviar direto, comece com ? .','Perguntar',lambda:self.question(text))
                return
            if text.lower().startswith(('auto:', 'tela:', 'terra:')):
                self.bar.edit.setText(text.split(':',1)[1].strip())
                self.start_task()
                return
            if self.system_task(text):return
            if len(rapido.steps(text))>1:self.start_task();return
            a=win.parse(text)
            if not a or a.kind in ('locate','type'):self.start_task()
            elif a.kind in ('click','double','right','move') and not a.point:self.pick(a)
            else:self.review(a)
        except Exception as e:self.problem(e)
    def dictate(self):
        if self.bar.edit.hasFocus() and not self.running:
            try:win.send(win.chord([91,72]))
            except Exception as e:self.problem(e)

def unique_bar():
    # At most one interactive instance in this Windows logon session.
    import ctypes as c
    api=c.WinDLL('kernel32',use_last_error=True)
    api.CreateMutexW.argtypes=[c.c_void_p,c.c_int,c.c_wchar_p]
    api.CreateMutexW.restype=c.c_void_p
    mutex=api.CreateMutexW(None,False,r'Local\ControlDevice.Terra.Single')
    if not mutex:raise c.WinError(c.get_last_error())
    if c.get_last_error()==183:
        find=win.user.FindWindowW
        find.argtypes=[c.c_wchar_p,c.c_wchar_p]
        find.restype=c.c_void_p
        h=find(None,'Hyperdive')
        if h and not win.down(27):
            # Do not steal focus from an active task.
            from PySide6.QtCore import QSharedMemory
            active=QSharedMemory('ControlDevice.Terra.Working')
            if not active.attach():win.user.SetForegroundWindow(h)
            else:active.detach()
        sys.exit(0)
    return mutex

if __name__=='__main__':
    import ctypes
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Hyperdive.Windows')
    app=QApplication(sys.argv)
    app.setApplicationName('Hyperdive')
    app.setApplicationVersion('1.3.1')
    singleton=unique_bar()
    app.setQuitOnLastWindowClosed(False)
    panel=Panel()
    panel.setAttribute(Qt.WA_DeleteOnClose)
    panel.destroyed.connect(app.quit)
    panel.show()
    sys.exit(app.exec())

