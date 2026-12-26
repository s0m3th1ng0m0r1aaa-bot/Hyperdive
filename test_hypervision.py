"""Passive session, input and event regression tests. No network or global input."""
from datetime import datetime, timezone
import time
import unittest
from unittest.mock import Mock, patch

from PIL import Image
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

import controle as win
import hv_diagnostics as diag
from hypervision import Watch, classify, scene
from chatgpt_plan import PlanError
from painel import Panel
import ponteiro
import sistema

app = QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)


class Passive(unittest.TestCase):
    def watch(self, goal):
        return Watch(goal, (), (0,0,800,600), (0,None), Mock())

    def test_observation_kind(self):
        self.assertEqual(classify('Avise quando aparecer “Pronto”'), ('text','Pronto'))
        self.assertEqual(classify('Observe a GPU do jogo "Teste" até crashar')[0], 'crash')
        self.assertEqual(classify('Quando o download terminar')[0], 'scene')

    def test_background_label_is_local(self):
        watch = self.watch('Quando aparecer “Missão concluída”')
        with patch.object(win,'send') as input_packet, patch.object(win,'move') as pointer:
            self.assertIsNone(watch.scan([], [('Monitor','Menu')], 1))
            self.assertIn('Jogo',watch.scan([], [('Jogo','Missão Concluída')], 2))
            input_packet.assert_not_called()
            pointer.assert_not_called()
            watch.provider.send.assert_not_called()

    def test_scene_uses_updated_images_only(self):
        watch = self.watch('Avise quando o céu ficar verde')
        im = Image.new('RGB',(300,100),'red')
        with patch('hypervision.scene',return_value=None) as model:
            watch.scan([('Monitor',im)],[],1)
            watch.scan([('Monitor',im)],[],14)
            watch.scan([('Monitor',Image.new('RGB',im.size,'green'))],[],15)
            self.assertEqual(model.call_count,2)

    def test_scene_never_executes_an_action(self):
        watch = self.watch('Observe')
        watch.provider.send.side_effect=lambda im,emit,**kw:emit('{"action":"click"}')
        with self.assertRaisesRegex(PlanError,'condição'):
            scene(watch.provider,watch.goal,[('Monitor',Image.new('RGB',(20,20)))],watch.cancel)

    def test_minimized_frozen_image_excluded(self):
        watch = self.watch('Cena')
        feed = Mock()
        feed.target.name = 'Janela'
        feed.read.return_value=(12,True,'Status',Image.new('RGB',(100,90),'green'))
        watch.feeds=[feed]
        with patch('captura.frame_for',side_effect=OSError()),patch('captura.allowed'):
            frames,labels=watch.sources()
        self.assertFalse(frames)
        self.assertEqual(labels[0][1],'Status')

    def test_crash_pid_time_and_code(self):
        now=time.time()
        stamp=datetime.fromtimestamp(now,timezone.utc).isoformat()
        xml=f'''<Event><System><Provider Name="Application Error"/><EventID>1000</EventID>
            <TimeCreated SystemTime="{stamp}"/></System><EventData>
            <Data Name="AppName">Game.exe</Data><Data Name="ProcessId">0x2a</Data>
            <Data Name="ModuleName">test.dll</Data><Data Name="ExceptionCode">c0000005</Data>
            <Data Name="AppPath">secret-path</Data></EventData></Event>'''
        event=diag.parse_event(xml,'game.exe',42,now-2,now+2)
        self.assertEqual(event[0],'fault')
        self.assertIn('test.dll',event[1])
        self.assertNotIn('secret-path',event[1])
        self.assertIsNone(diag.parse_event(xml,'game.exe',43,now-2,now+2))
        self.assertIsNone(diag.parse_event(xml,'game.exe',42,now+1,now+2))
        self.assertIn('código zero',diag.diagnosis(0,[],[])[0])

    def test_stop_does_not_dispatch_late_result(self):
        watch = self.watch('Aguardar')
        callback=Mock()
        watch.stop()
        watch.start(callback)
        self.assertTrue(watch.done.wait(2))
        callback.assert_not_called()


class Input(unittest.TestCase):
    def test_cursor_matches_supplied_pixels(self):
        cursor=ponteiro.Pointer(None)
        self.addCleanup(cursor.close)
        image=cursor.texture
        self.assertEqual(image.pixelColor(0,0).alpha(),0)
        painted=QImage(image.size(),QImage.Format_RGB32)
        painted.fill(0)
        with QPainter(painted) as painter:
            painter.drawImage(0,0,image)
        ref=QImage(str(ponteiro.Path(ponteiro.__file__).with_name('cursor-computer-use.png')))
        for y in range(44,69):
            for x in range(28,58):
                self.assertEqual(painted.pixel(x,y),ref.pixel(x,y))

    def test_virtual_dispatch_and_cleanup(self):
        p=Panel()
        self.addCleanup(p.close)
        p.pointer.start()
        with patch.object(win,'guard'),patch.object(win,'rect',return_value=(0,0,100,100)), \
                patch.object(win,'move') as move,patch.object(win,'send') as send, \
                patch('entrada_virtual.mouse',return_value=iter(())) as pointer, \
                patch('entrada_virtual.keyboard',return_value=iter(())) as keyboard:
            target=(10,11,(0,0,100,100))
            list(win.steps(win.Action('click',point=(10,10)),target))
            list(win.steps(win.Action('type','Teste'),target))
            pointer.assert_called_once()
            keyboard.assert_called_once()
            move.assert_not_called()
            send.assert_not_called()
        p.reset()
        self.assertIsNone(win.virtual_pointer)

    def test_paging_intent(self):
        self.assertEqual(sistema.plan('abre o lugar de paginação de memoria virtual')[0].kind,'pagefile')
        self.assertNotEqual(getattr(sistema.parse('Explique a memória virtual'),'kind',None),'pagefile')
