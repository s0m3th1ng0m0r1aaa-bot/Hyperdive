"""Local-only checks for Windows text recognition, plan validation and UI alpha."""
import unittest, json, ctypes as c
from unittest.mock import patch
from pathlib import Path
from painel import Panel,QApplication,win
from terra import Question,RESTRICTED,DANGER,Live
from visual import Qt
from PySide6.QtTest import QTest
import rapido as fast
import primeira
from PIL import Image,ImageDraw,ImageFont

app=QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)
class Fast(unittest.TestCase):
    def test_frame_reader(self):
        im=Image.new('RGB',(8,8),'white')
        reader=fast.FrameReader()
        with patch.object(fast,'read',return_value=[('teste',(1,1,5,5))]) as read:
            reader(im)
            self.assertEqual(fast.locate(im.copy(),fast.Step('move','Teste'),reader),(3,3))
            self.assertEqual(read.call_count,1)
            im.putpixel((1,1),(255,254,255))
            reader(im)
            reader(im.resize((4,16)))
            fast.FrameReader()(im)
            self.assertEqual(read.call_count,4)
    def test_pointer_phrases(self):
        for phrase in ('Posicione o cursor em Fotos','Leve o mouse até Fotos','Passe o mouse sobre Fotos'):
            self.assertEqual(fast.steps(phrase),[fast.Step('move','Fotos')])
        self.assertEqual(fast.steps('Leve o mouse até onde vejo imagens'),[])
    def test_local_motion(self):
        motion=fast.steps('Mova o ponteiro até Início, arraste de Origem até Destino, role para baixo 2 passos, pressione Tab e confira Pronto')
        self.assertEqual([s.kind for s in motion],['move','drag','scroll','key','check'])
        self.assertEqual(motion[1].text,'Destino')
        self.assertEqual(fast.steps('Aponte onde encontro os downloads'),[])
        self.assertEqual(fast.steps('Arraste de 30, 20 até 20, 10'),[])
    def test_multi_turn(self):
        import threading
        from unittest.mock import Mock
        session=primeira.Session.__new__(primeira.Session)
        session.in_use=threading.Lock()
        session.stop=threading.Event()
        session.available=lambda:not session.stop.is_set()
        session.tid='fixture'
        session.turn_count=0
        session._rpc=Mock(side_effect=[{'turn':{'id':k}} for k in ['a','b']])
        events=[]
        for key in ['a','b']:
            events.extend([{'method':'item/completed','params':{'threadId':'fixture','turnId':key,'item':{'type':'agentMessage','phase':'final_answer','text':key}}},
                {'method':'turn/completed','params':{'threadId':'fixture','turn':{'id':key,'status':'completed'}}}])
        session._next=Mock(side_effect=events)
        self.assertEqual(session.decide('um',keep=True),'a')
        self.assertFalse(session.stop.is_set())
        self.assertEqual(session.decide('dois',keep=True),'b')
        self.assertEqual([x.args[-1] for x in session._rpc.call_args_list],[3,4])
        session.close()
        with self.assertRaises(primeira.PlanError):session.decide('fim')
    def test_new_target(self):
        self.assertEqual(primeira.selector('Aponte onde ajusto o áudio'),'move')
        self.assertEqual(primeira.selector('Clique na guia Fotos'),'click')
        self.assertTrue(primeira.visual('Aponte a opção azul'))
        self.assertIsNone(primeira.selector('Clique em Fotos e depois clique em Editar'))
        self.assertIsNone(primeira.selector('Não clique em Editar'))
        self.assertIsNone(primeira.selector('Arraste de Arquivos para Destino'))
    def test_selection_is_closed(self):
        im=Image.new('RGB',(201,101))
        opts=[('som',(40,20,60,40)),('hora',(100,60,120,80))]
        for value in ('0','3','-1','2 extra','01','1.0','1\n2'):
            self.assertIsNone(primeira.selection(value,opts,im,'move'))
        result=json.loads(primeira.selection('1',opts,im,'move'))
        self.assertEqual(result,dict(action='move',label='som',x=250,y=300))
    def test_preparation_cancelled(self):
        from unittest.mock import Mock
        session=Mock()
        session.closed=False
        p=Panel()
        try:
            with patch('primeira.Session',return_value=session) as prepare:
                p.preconnect()
                p.preconnect()
                prepare.assert_called_once_with()
                session.decide.assert_not_called()
                p.reset()
                session.close.assert_called_once_with()
        finally:p.close()
    def test_parse(self):
        seq=fast.steps('Preencha o campo Cidade com Recife, clique em Verificar e confira se apareceu Concluído.')
        self.assertEqual([s.kind for s in seq],['field','click','check'])
        self.assertEqual(seq[0].text,'Recife')
        self.assertEqual(fast.steps('Clique na aba Fotos e depois clique em Editar')[-1].label,'Editar')
        self.assertEqual(fast.steps('Compare os preços destes itens'),[])
        self.assertEqual(fast.steps('clique em 12, 18'),[])
    def test_sensitive(self):
        for goal in ['Clique em Excluir','Clique em Enviar','Preencha o campo Senha com teste']:
            with self.assertRaises(win.ControlError):fast.validate(fast.steps(goal),DANGER,RESTRICTED)
    def test_untrusted_plan(self):
        for steps in [[{'click':'Fotos'}],[{'click':'Fotos'},{'exec':'x'}],[{'field':'Nome','text':'Não solicitado'},{'click':'Verificar'}],[{'click':'Editar','x':1},{'click':'Opções'}]]:
            with self.assertRaises(win.ControlError):fast.model_steps(dict(action='plan',steps=steps),'Nome de teste')
    def test_reject_duplicates(self):
        self.assertIsNone(fast.find([('nome',(1,2,3,4)),('nome',(40,50,60,70))],'Nome'))
        self.assertIsNone(fast.find([('revisar nome',(1,2,3,4))],'Nome'))
    def test_local_ocr(self):
        im=Image.new('RGB',(360,160),'white')
        d=ImageDraw.Draw(im)
        d.text((40,50),'Fotografias',font=ImageFont.truetype('segoeui.ttf',24),fill='black')
        pt=fast.pool.submit(fast.locate,im,fast.Step('click','Fotografias')).result(4)
        self.assertTrue(40<pt[0]<180 and 50<pt[1]<85)
        self.assertIsNone(fast.field(im,(40,50,175,80)))
    def test_changed_frame(self):
        from concurrent.futures import Future
        p=Panel()
        try:
            with patch('terra.monitor_of',return_value=(0,0,170,70)),patch('terra.allowed'),patch.object(win,'pid',return_value=1):
                live=Live(p,'Clique em Fotos',123)
                p.live=live
                current=(Image.new('RGB',(170,70),'blue'),(0,0,170,70),123,1)
                old=(Image.new('RGB',(170,70),'white'),*current[1:])
                live.local_frame=old
                live.local_job=Future()
                live.local_job.set_result((40,30))
                live.latest=current
                with patch.object(live,'capture'),patch.object(win,'steps') as dispatch:
                    live.local(1)
                    dispatch.assert_not_called()
                    self.assertTrue(live.local_error)
        finally:p.close()
    def test_panel(self):
        p=Panel()
        try:
            p.show()
            QTest.qWait(120)
            def probe(widget):
                app.processEvents()
                q=p.grab().toImage()
                d=p.devicePixelRatioF()
                return q.pixelColor(round((widget.x()+widget.width()/2)*d),round((widget.y()+6)*d)).alpha()
            self.assertEqual(p.bar.edit.placeholderText(),'Control device')
            alpha=probe(p.bar)
            self.assertTrue(0<alpha<255)
            self.assertEqual(p.grab().toImage().pixelColor(1,1).alpha(),0)
            self.assertFalse(p.mask().contains(p.rect().topLeft()))
            self.assertFalse(p.windowFlags() & Qt.WindowTitleHint)
            p.details('Teste','Exemplo')
            card=probe(p.card)
            self.assertEqual(card,255)
            p.reset()
            p.busy(True,'Terra')
            p.ask_inline(Question('Escolha uma cor',('Verde','Azul'),None))
            self.assertTrue(p.bubble.isWindow() and p.bubble.mic.isVisible())
            img=p.bubble.grab().toImage()
            bubble=img.pixelColor(img.width()//2,7).alpha()
            self.assertTrue(0<bubble<=255)
            self.assertEqual(img.pixelColor(1,1).alpha(),0)
            p.reset()
            mods={name:bool(c.windll.kernel32.GetModuleHandleW(name)) for name in
                  ['windhawk.dll','dark-menus_1.4.2_592217.dll','macos-minimize-animation_3.1.6_212585.dll','translucent-windows_1.8.2_124607.dll']}
            print(json.dumps(dict(bar_alpha=alpha,card_alpha=card,question_alpha=bubble,outside_alpha=0,modules=mods)))
        finally:p.close()

if __name__=='__main__':unittest.main(verbosity=2)

