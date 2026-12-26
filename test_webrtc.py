"""Local WebRTC lifecycle, timing and action validation. No model or API usage."""
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from painel import QApplication, Panel
from PySide6.QtTest import QTest
from PIL import Image

import captura
import controle as win
import descoberta
import rapido
import rtc_video
import terra


app = QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)


class Transport(unittest.TestCase):
    def wait(self, test, seconds=4):
        until = time.perf_counter() + seconds
        while time.perf_counter() < until:
            app.processEvents()
            value = test()
            if value:
                return value
            time.sleep(.005)
        self.fail(f"Tempo excedido. {self.video.stats()}")

    def setUp(self):
        self.video = rtc_video.Video()

    def tearDown(self):
        self.video.close()
        self.assertTrue(self.video.done.wait(5))
        self.assertIsNone(self.video.latest(0))

    def test_cancel_preparation(self):
        self.video.close()
        self.video.close()
        self.assertTrue(self.video.done.wait(5))
        self.assertEqual(self.video.count, 0)

    def test_real_peer_and_frame_fences(self):
        # Observe local frames only. Never create a surface or claim foreground.
        def scope_now():
            h = win.foreground()
            try:
                captura.allowed(h)
                return h, win.pid(h), captura.monitor_of(h), None
            except win.ControlError:
                return None

        self.wait(self.video.ready.is_set, 8)
        self.assertEqual(self.video.count, 0)
        def receive(fence):
            scope = scope_now()
            if scope:
                self.video.select(scope)
                return self.video.latest(fence)
        first = self.wait(lambda: receive(0))
        h, owner, box, _ = scope_now()
        self.assertAlmostEqual(first.image.width/first.image.height,(box[2]-box[0])/(box[3]-box[1]),places=2)
        self.assertFalse(captura.blank_frame(first.image))
        self.wait(lambda: self.video.packets > 0)
        self.assertIsNone(self.video.latest(time.perf_counter()+1))

        self.video.select(None)
        count = self.video.count
        QTest.qWait(160)
        self.assertEqual(self.video.count, count)
        self.assertIsNone(self.video.latest(0))
        self.video.select((h, win.pid(h)+1, box, None))
        QTest.qWait(210)
        self.assertIsNone(self.video.latest(0))

        fence = time.perf_counter()
        second = self.wait(lambda: receive(fence))
        self.assertGreater(second.revision, first.revision)
        self.assertGreater(second.captured, first.captured)
        self.assertGreater(second.captured, fence)
        self.assertIsNone(self.video.error)


class Controller(unittest.TestCase):
    def setUp(self):
        self.panel = Panel()
        self.addCleanup(self.panel.close)
        self.live = terra.Live(self.panel, 'Consultar janela', None)
        self.panel.live = self.live

    def test_ready_video_supplies_model_image(self):
        self.live.hwnd = 88
        image = Image.new("RGB", (160, 80))
        video = self.live.video = Mock()
        video.ready.is_set.return_value = True
        video.latest.return_value = rtc_video.Picture(1, time.perf_counter(), image, True)
        with patch.object(self.live, "watch", return_value=((0, 0, 160, 80), 88, 30)), \
                patch.object(self.live, "capture") as direct:
            self.assertTrue(self.live.acquire())
            direct.assert_not_called()
            self.assertIs(self.live.latest[0], image)
            video.latest.assert_called_once_with(self.live.after)
            self.live.pause_video()
            video.select.assert_called_with(None)

    def test_new_window_settles_then_falls_back_on_timeout(self):
        self.live.hwnd = 88
        video = self.live.video = Mock()
        video.ready.is_set.return_value = True
        video.latest.return_value = rtc_video.Picture(2, time.perf_counter(), Image.new('RGB', (96, 80)), False)
        with patch.object(self.live, "watch", return_value=((0, 0, 96, 80), 88, 30)), \
                patch.object(self.live, "capture") as direct:
            self.assertFalse(self.live.acquire())
            video.latest.return_value = None
            self.assertFalse(self.live.acquire())
            direct.assert_not_called()
            self.live.waiting_since -= 1
            self.assertTrue(self.live.acquire())
            direct.assert_called_once()
            self.assertEqual(self.live.direct_reads, 1)

    def test_changed_focus_stops_batched_input(self):
        with patch.object(win, "guard"), patch.object(win, "send") as send, \
                patch.object(win, "focused_editor", side_effect=[55, 55, 66]), \
                patch.object(win.user, "GetWindowThreadProcessId", return_value=1):
            steps = win.steps(win.Action("type", "AB"), (99, 88, (0, 0, 100, 100)), rapid=True, editor=55)
            next(steps)
            with self.assertRaises(win.ControlError):
                next(steps)
            self.assertEqual(send.call_count, 1)

    def test_editor_plan_checks_user_intent(self):
        def plan(goal, steps):
            return rapido.model_steps({"action": "plan", "steps": steps}, goal)
        pair = [{"key": "ctrl+a"}, {"type": "novo"}]
        self.assertEqual(len(plan("Ctrl+A e digite novo", pair)), 2)
        for goal, steps in [
            ("Ctrl+A e digite antigo", pair), ("digite novo", pair),
            ("Não use Ctrl+A para digitar novo", pair),
            ("digite novo", [{"click":"campo"}, {"type":"novo"}]),
            ("Ctrl+A e digite novo", [{"type":"novo"}, {"key":"ctrl+a"}]),
        ]:
            with self.subTest(goal=goal), self.assertRaises(win.ControlError):
                plan(goal, steps)

    def test_single_match_requires_exact_name_and_full_search(self):
        action = dict(action="find", kind="app", query="Desenho", openIfUnique=True)
        with self.assertRaises(ValueError):
            descoberta.validate({**action, "kind": "file"})

        def immediate(fn, *args):
            yield from ()
            return fn(*args)

        live = SimpleNamespace(hwnd=None, cancel=self.live.cancel, pause_video=Mock())
        match = descoberta.Hit("app", "Desenho", "mock")
        other = descoberta.Hit("app", "Desenho 2", "other")
        for results, partial in [([match, other], False), ([other], False), ([match], True)]:
            search = descoberta.Search()
            with patch("sistema.background", immediate), \
                    patch.object(search, "find", return_value=(results, partial)), \
                    patch("os.startfile") as launch, self.assertRaises(StopIteration):
                next(search.perform(live, action))
            launch.assert_not_called()
        live.pause_video.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
