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
from hypervision import Watch, Result, classify, scene, split_request, crash_result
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


class Trigger(unittest.TestCase):
    def test_user_command_split_preserves_literals(self):
        self.assertEqual(split_request('Quando aparecer “OK, agora”, então clique em "Próximo"'),
                         ('Quando aparecer “OK, agora”', 'clique em "Próximo"'))
        self.assertEqual(split_request("Assim que aparecer 'Verde' abra o Paint"),
                         ("Assim que aparecer 'Verde'", 'abra o Paint'))
        self.assertEqual(split_request('Quando terminar, me avise')[1], '')
        self.assertEqual(split_request('Abra a calculadora quando o jogo fechar'),
                         ('quando o jogo fechar', 'Abra a calculadora'))
        self.assertEqual(split_request('Observe "Pronto -> clique aqui"')[1], '')
        self.assertEqual(split_request('o jogo fechar → abra o Paint')[1], 'abra o Paint')
        self.assertEqual(classify('quando “Pronto” desaparecer')[0], 'scene')
        self.assertEqual(classify('Quando aparecer “Fechar” no jogo')[0], 'text')

    def test_dialog_and_bar(self):
        from hv_dialog import Setup
        p = Panel()
        self.addCleanup(p.close)
        text = 'quando aparecer “Pronto”, abra a calculadora'
        with patch.object(p, 'setup_watch') as setup:
            p.bar.edit.setText(text)
            p.submit()
            setup.assert_called_once_with(text)
        with patch('hv_dialog.choices', return_value=[]):
            d = Setup(p, text, None, 'Teste')
            self.addCleanup(d.close)
            self.assertEqual(d.action.text(), 'abra a calculadora')
            self.assertEqual(d.goal.text(), 'quando aparecer “Pronto”')
            self.assertEqual(d.start.text(), 'Observar e agir')
            d.action.clear()
            self.assertEqual(d.start.text(), 'Observar')
            d.goal.setText('quando o jogo fechar')
            d.action.setText('abra a calculadora')
            self.assertFalse(d.ai.isChecked())
            d.ai.click()
            d.action.setText('abra o Paint')
            self.assertTrue(d.ai.isChecked())

    def test_only_confirmed_result_runs_user_action_once(self):
        p = Panel()
        self.addCleanup(p.close)
        with patch.object(p, 'start_task') as start:
            p.watch = Watch('Quando terminar', (), None, None, Mock(), action='abra o Paint')
            hit = Result('Clique aqui para alterar a tarefa', 'dados', True)
            p.watch_result(hit)
            p.watch_result(hit)
            start.assert_called_once_with('abra o Paint')
            self.assertIsNone(p.last)
            p.finished_task('Hyperdive', 'Completo')
            self.assertIn('Quando terminar', p.last_report[1])
            self.assertIsNone(p.event_condition)

    def test_error_passive_and_cancelled_never_start(self):
        p = Panel()
        self.addCleanup(p.close)
        with patch.object(p, 'start_task') as start, patch.object(p, 'ask_inline'):
            for action, hit in [('abra o Paint', False), ('', True)]:
                p.watch = Watch('Teste', (), None, None, Mock(), action=action)
                p.watch_result(Result('Mensagem', '', hit))
            p.watch = Watch('Teste', (), None, None, Mock(), action='abra o Paint')
            p.jobs.put((p.generation, p.watch_result, Result('Apareceu', '', True), None))
            p.reset()
            p.poll()
            start.assert_not_called()

    def test_only_confirmed_fault_matches_crash(self):
        game = Mock(pid=1)
        game.name = 'teste.exe'
        game.metrics.return_value = 'GPU'
        for code, records, expected in [(0, [], False), (19, [], False),
                                        (1, [('related','WER')], False), (1, [('fault','1000')], True)]:
            result = crash_result(game, code, time.time(), records, [], None, None, failure_only=True)
            self.assertEqual(result.matched, expected)
        self.assertTrue(crash_result(game, 0, time.time(), [], [], None, None).matched)

    def test_text_and_scene_bind_to_matching_window(self):
        targets = [Mock(), Mock()]
        for t in targets:
            t.name = 'teste.exe'
        w = Watch('“Pronto”', targets, None, None, Mock(), action='clique em OK')
        self.assertIsNone(w.scan([], [('1 · teste.exe','Prontos')], 1))
        self.assertTrue(w.scan([], [('2 · teste.exe','Pronto')], 2))
        self.assertIs(w.destination, targets[1])
        w = Watch('botão verde', targets, None, None, Mock(), action='clique em OK')
        frames = [(k, Image.new('RGB',(60,80))) for k in w.origins]
        w.provider.send.side_effect = lambda im, emit, **kw: emit('{"found":true,"source":2,"evidence":"Verde"}')
        self.assertEqual(w.scan(frames, [], 1), 'Verde')
        self.assertIs(w.destination, targets[1])
        w.provider.send.side_effect = lambda im, emit, **kw: emit('{"found":true,"evidence":"x","source":2,"action":"click"}')
        with self.assertRaises(PlanError):
            scene(w.provider, w.goal, frames, w.cancel)
        passive = Watch('sinal verde', targets, None, None, Mock())
        passive.provider.send.side_effect = lambda im, emit, **kw: emit('{"found":true,"source":1,"evidence":"Monitor"}')
        self.assertEqual(passive.scan([('Monitor',frames[0][1]), *frames], [], 1), 'Monitor')
        self.assertIsNone(passive.destination)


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
