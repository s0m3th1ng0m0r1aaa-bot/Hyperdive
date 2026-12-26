"""Offline tests for the automatic controller. No real desktop actions or screen captures."""
import json,unittest,threading,time
from unittest.mock import patch,Mock
from painel import QApplication,Panel,win
from PySide6.QtTest import QTest
from terra import unpack,Question,Live,Image,decision,stale,frame_for,MAX_CALLS,MODEL

app=QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)
box=(20,30,420,230)
def decode(**data):return decision(json.dumps(data),box)[0]
def image():return Image.new('RGB',(400,200),'#287ab0')
class Controls(unittest.TestCase):
    def test_coordinate_mapping(self):
        self.assertEqual(decode(action='click',label='OK',x=1000,y=0).point,(419,30))
        a=decode(action='drag',label='figura',x=0,y=0,x2=1000,y2=1000)
        self.assertEqual((a.point,a.end),((20,30),(419,229)))
        self.assertEqual(decode(action='scroll',steps=-2,label='Descer').value,'-2')
    def test_reject(self):
        for item in [dict(action='exec'),dict(action='type',label='senha',text='abc'),
            dict(action='click',label='Excluir',x=1,y=2),dict(action='key',label='Tecla',key='win+r'),
            dict(action='type',label='Nome',text='abc\nx'),dict(action='click',x=True,y=0,label='A'),
            dict(action='click',label='OK',x=500,y=1001),dict(action='wait',extra=1),
            dict(action='move',label='Ponto',x=-1,y=400),dict(action='done',message='')]:
            with self.subTest(item=item),self.assertRaises(win.ControlError):decode(**item)
    def test_changed_target(self):
        a=decode(action='click',label='OK',x=500,y=500)
        old=image()
        updated=old.copy()
        updated.paste('white',(194,93,208,108))
        self.assertTrue(stale(old,updated,a,box))
        self.assertFalse(stale(old,old.copy(),a,box))
    def test_ask(self):
        obj=dict(action='ask',message='Como devo chamar?',x=500,y=500,options=['Terra','Sol'])
        q,step=unpack(json.dumps(obj),box,'Nome')
        self.assertIsInstance(q,Question)
        self.assertEqual(q.point,(220,130))
        self.assertIsNone(step)
        for bad in [dict(message='Qual é a senha?'),dict(options=['a']*4),dict(y=-3),dict(x=False),dict(extra='x')]:
            with self.assertRaises(win.ControlError):unpack(json.dumps({**obj,**bad}),box,'Nome')
    def test_follow(self):
        obj=dict(action='type',text='Terra',label='Nome',then=dict(action='click',label='Verificar',x=250,y=500))
        self.assertIsNotNone(unpack(json.dumps(obj),box,'clique em Verificar')[1])
        self.assertIsNone(unpack(json.dumps(obj),box,'digite só o nome')[1])
        obj['then']['label']='Excluir'
        with self.assertRaises(win.ControlError):unpack(json.dumps(obj),box,'Excluir')
    def test_monitor(self):
        with patch('captura.region',return_value=image()) as grab:
            im,b=frame_for(box,(25,35,45,55))
            self.assertEqual(b,box)
            self.assertEqual(im.getpixel((10,10)),(34,48,71))
            self.assertNotEqual(im.getpixel((350,10)),(34,48,71))
            grab.assert_called_once_with(box)

class Discovery(unittest.TestCase):
    def test_descriptions_go_to_model(self):
        import sistema
        self.assertFalse(sistema.plan('procure o arquivo que eu baixei e me explique'))
        self.assertFalse(sistema.plan('abra o jogo que está na minha pasta de jogos'))
        self.assertEqual(sistema.plan('abre o porte de shadow of the colossus')[0].kind,'launcher')
        self.assertTrue(sistema.plan('abra a pasta do minecraft'))

    def test_result_scope(self):
        import descoberta as d
        search=d.Search()
        search.record({},[d.Hit('window','Teste',42)],False)
        operation={'action':'use','mode':'open','id':'r1'}
        with self.assertRaises(StopIteration) as ended:
            next(d.Search().perform(None,operation))
        self.assertIn('erro',ended.exception.value)
        with self.assertRaises(ValueError):d.validate(dict(operation,path='C:/temp'))
        with self.assertRaises(win.ControlError):d.validate(dict(action='find',kind='file',query='senha'))
        with self.assertRaises(ValueError):search.roots('r1')

    def test_stale_results(self):
        import descoberta as d,tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'teste.txt'
            path.write_text('abc')
            search=d.Search()
            search.record({},[d.Hit('file',path.name,path,stamp=d.snapshot(path))],False)
            path.write_text('changed')
            with patch('os.startfile') as launch,self.assertRaises(StopIteration) as ended:
                next(search.perform(None,dict(action='use',mode='open',id='r1')))
            self.assertIn('erro',ended.exception.value)
            launch.assert_not_called()

class Session(unittest.TestCase):
    def setUp(self):
        self.p=Panel()
        self.p.pointer.start=Mock()
        self.h=1001
        for obj,name,v in [(win,'foreground',self.h),(win,'pid',50),(win,'down',False)]:
            mock=patch.object(obj,name,return_value=v)
            mock.start();self.addCleanup(mock.stop)
        mock=patch('terra.monitor_of',return_value=box)
        mock.start();self.addCleanup(mock.stop)
        mock=patch('terra.allowed')
        mock.start();self.addCleanup(mock.stop)
        self.live=Live(self.p,'Preencher nome',self.h)
        self.p.live=self.live
        self.p.busy(True,'Terra')
        self.live.start-=1
        self.live.latest=(image(),box,self.h,50)
    def tearDown(self):self.p.close()
    def test_manual_input_discards_old_reply(self):
        from atividade import Activity
        with patch.object(win,'input_stamp',return_value=(123,(1,2))) as stamp:
            gate=self.live.activity=Activity()
            self.live.pending=self.live.latest
            self.live.answers.put(('{"action":"click","label":"OK","x":200,"y":300}',None))
            stamp.return_value=(125,(4,5))
            with patch.object(win,'steps') as steps,patch.object(self.live,'acquire',return_value=False):
                self.live.cycle()
                self.assertIsNotNone(gate.paused_at)
                self.assertTrue(self.p.running)
                self.assertTrue(self.live.ignore_pending)
                with patch('captura.allowed'),patch('captura.monitor_of',return_value=box),patch('captura.region',return_value=image()):
                    gate.paused_at-=310
                    gate.last_input-=310
                    gate.next_sample=0
                    self.live.cycle()
                    self.assertIsNotNone(gate.paused_at)
                    gate.next_sample=0
                    self.live.cycle()
                    self.live.cycle()
                self.assertTrue(self.p.running)
                self.assertIsNone(gate.paused_at)
                self.assertGreater(gate.duration,300)
                self.assertTrue(self.live.answers.empty())
                steps.assert_not_called()

    def test_own_input_and_keyboard_activity(self):
        from atividade import Activity,quiet
        with patch.object(win,'input_stamp',return_value=(1,(3,4))) as stamp:
            gate=Activity()
            stamp.return_value=(2,(4,5))
            with patch.object(win,'own_input',stamp.return_value):
                self.assertFalse(gate.busy(1))
                stamp.return_value=(3,(4,5))
                self.assertTrue(gate.busy(2))
            with patch.object(win,'down',side_effect=lambda key:key==1):
                self.assertTrue(gate.busy(3))
                self.assertEqual(gate.last_input,3)
        self.assertFalse(quiet(Image.new('L',(96,60)),Image.new('L',(96,60),255)))

    def test_blank_monitor_blocks_input(self):
        with patch.object(win,'rect',return_value=box),patch('captura.region',return_value=Image.new('RGB',(400,200))),self.assertRaises(win.ControlError):
            self.live.capture()

    def test_retry_then_retarget(self):
        import descoberta as d
        hit=d.Hit('window','Relatório',1002,stamp=(50,'Relatório'))
        self.live.hwnd=None
        self.live.route.clear()
        def inline(fn,*args):
            yield from ()
            return fn(*args)
        with patch('sistema.background',inline),patch.object(self.live.discovery,'find',side_effect=[([],False),([hit],False)]),patch('descoberta.activate',return_value=iter(())),patch.object(win,'title',return_value='Relatório'),patch.object(win,'foreground',return_value=1002),patch.object(win,'rect',return_value=box),patch('terra.frame_for',return_value=(image(),box)) as grab:
            for action in [dict(action='find',kind='window',query='balanço'),dict(action='find',kind='window',query='relatório'),dict(action='use',mode='open',id='r1')]:
                self.live.capture()
                self.live.pending=self.live.latest
                self.live.apply(json.dumps(action))
                self.live.cycle()
            self.assertEqual(self.live.history[0]['resultados'],[])
            self.assertEqual(self.live.history[1]['resultados'][0]['id'],'r1')
            self.assertEqual(self.live.hwnd,1002)
            self.live.capture()
            self.assertEqual(grab.call_args.args[0],box)
            self.assertEqual(self.live.actions,1)

    def test_stop_with_pending_request(self):
        start=threading.Event()
        ended=threading.Event()
        def blocked(im,delta,*,decision,cancel):
            start.set()
            cancel.wait(3)
            delta('{"action":"click","x":200,"y":400,"label":"OK"}')
            ended.set()
        self.live.model.send=blocked
        with patch.object(win,'steps') as steps:
            self.live.ask()
            self.assertTrue(start.wait(2))
            with patch.object(win,'down',side_effect=lambda key:key==27):self.p.poll()
            self.assertTrue(ended.wait(2))
            self.assertTrue(self.live.cancel.is_set())
            self.live.cycle()
            self.assertIsNone(self.p.live)
            self.assertIsNone(self.live.pending)
            self.assertTrue(self.live.answers.empty())
            steps.assert_not_called()
    def test_changed_window(self):
        with patch.object(win,'foreground',return_value=2),patch('terra.monitor_of',return_value=(1,2,3,4)),patch('terra.frame_for') as grab:
            with self.assertRaises(win.ControlError):self.live.capture()
            grab.assert_not_called()
    def test_stale_before_execution(self):
        self.live.pending=self.live.latest
        self.live.latest=(Image.new('RGB',(400,200),'yellow'),box,self.h,50)
        with patch.object(self.live,'capture'),patch.object(win,'steps') as steps:
            self.live.apply('{"action":"click","label":"OK","x":200,"y":300}')
            self.assertEqual(self.live.discarded,1)
            steps.assert_not_called()
    def test_limits_and_no_capture_after_end(self):
        self.live.calls=MAX_CALLS
        with self.assertRaises(win.ControlError):self.live.ask()
        self.live.start-=400
        with patch.object(self.live,'capture') as capture:
            self.live.cycle()
            self.assertTrue(self.live.cancel.is_set())
            self.live.cycle()
            capture.assert_not_called()
    def test_diagnostic(self):
        self.live.pending=self.live.latest
        with patch.object(self.live,'capture') as capture:
            self.live.apply('{"action":"diagnosis","message":"A janela está sem conexão. Confira a rede antes de continuar."}')
            self.live.cycle()
            self.assertTrue(self.live.question.diagnostic)
            self.assertTrue(self.p.bubble.isWindow())
            self.assertEqual(capture.call_count,1)
            self.p.choices[0].click()
            self.assertTrue(self.live.cancel.is_set())
    def test_steering(self):
        self.live.pending=self.live.latest
        with patch.object(self.live,'capture'),patch.object(win.user,'SetForegroundWindow',return_value=True),patch.object(win,'steps') as steps:
            self.live.interrupt_for_guidance()
            self.live.cycle()
            self.assertTrue(self.p.inline)
            self.live.answers.put(('{"action":"click","x":200,"y":400,"label":"OK"}',None))
            self.p.answer('Só observe')
            self.live.cycle()
            steps.assert_not_called()
            self.assertTrue(self.live.answers.empty())
    def test_voice_button(self):
        self.p.ask_inline(Question('Qual nome?',(),None))
        view=self.p.bubble
        with patch.object(win,'send') as send,patch.object(view.edit,'hasFocus',return_value=True),patch.object(win,'foreground',return_value=int(view.winId())):
            view.mic.click()
            QTest.qWait(200)
            send.assert_called_once()
            self.p.reset()
            view.dictate()
            send.assert_called_once()
    def test_inline_reply(self):
        self.live.pending=self.live.latest
        with patch.object(self.live,'capture') as capture,patch.object(win.user,'SetForegroundWindow',return_value=True):
            self.live.apply('{"action":"ask","message":"Qual nome?","options":[]}')
            self.live.cycle()
            self.assertEqual(capture.call_count,1)
            self.assertTrue(self.p.inline)
            self.p.bubble.edit.setText('João')
            self.p.bubble.submit()
            self.assertFalse(self.p.inline)
            self.assertIsNone(self.live.question)
            self.assertEqual(self.live.history[-1]['resposta'],'João')
    def test_quick_question(self):
        self.p.reset()
        self.p.last=(self.h,50)
        self.p.bar.edit.setText('? Qual a cor?')
        with patch('painel.allowed'),patch('painel.monitor_of',return_value=box),patch('painel.frame_for',return_value=(image(),box)) as grab,patch('painel.ChatGPTPlan.send',side_effect=lambda im,emit,**kw:emit('Azul')) as model,patch.object(win,'steps') as steps:
            self.p.submit()
            for i in range(50):
                if not self.p.running:break
                QTest.qWait(15)
            self.assertEqual(self.p.body.toPlainText(),'Azul')
            self.assertEqual(grab.call_args.args[0],box)
            self.assertEqual(model.call_args.kwargs['question'],'Qual a cor?')
            steps.assert_not_called()
    def test_pause(self):
        self.live.pending=self.live.latest
        with patch.object(win,'steps') as steps:
            self.live.apply('{"action":"pause","message":"Faça login manualmente."}')
            self.assertFalse(self.p.running)
            self.assertTrue(self.live.cancel.is_set())
            steps.assert_not_called()
if __name__=='__main__':unittest.main(verbosity=2)

