"""Cooperative control. Activity and tiny visual samples stay on this PC."""
import time
from PIL import Image, ImageChops

import controle as win
import captura

IDLE = 1.25
SAMPLE_GAP = .14


def quiet(a, b):
    # A caret, progress indicator, clock or minor encoder noise should not block.
    histogram = ImageChops.difference(a, b).histogram()
    return sum(histogram[16:]) < a.width * a.height * .08


class Activity:
    def __init__(self):
        self.previous = win.input_stamp()
        self.own_seen = win.own_input
        self.paused_at = None
        self.interactions = 0
        self.duration = 0
        self.last_input = self.next_sample = 0
        self.previous_frame = None
        self.focus = None
        self.next_focus = 0

    def busy(self, now):
        stamp = win.input_stamp()
        # Compare with the latest packet once. Windows can reuse a tick value.
        own = self.own_seen is not win.own_input and stamp == win.own_input
        self.own_seen = win.own_input
        moved = self.previous != stamp and not own
        self.previous = stamp
        held = (not win.own_drag and win.down(1)) or any(
            win.down(k) for k in (2, 4, 5, 6, 16, 17, 18, 91, 92))
        if moved or held:
            if self.paused_at is None:
                self.paused_at = now
                self.interactions += 1
            self.last_input = now
            self.previous_frame = None
            self.next_sample = now + IDLE - SAMPLE_GAP
            return True
        return False

    def stable(self, now, target, monitor):
        """Two local observations after input stops, then recheck before resuming."""
        if now < self.next_sample:
            return False
        self.next_sample = now + SAMPLE_GAP
        try:
            h = win.foreground()
            captura.allowed(h)
            if target and h != target[0]:
                self.previous_frame = None
                if now < self.last_input + IDLE or now < self.next_focus:
                    return False
                original, owner = target
                if win.pid(original) != owner:
                    return False
                captura.allowed(original)
                self.next_focus = now + 2
                win.user.SetForegroundWindow(original)
                return False
            if target and win.pid(h) != target[1]:
                return False
            box = captura.monitor_of(h)
            if monitor and box != monitor:
                return False
            # No encoding or remote requests while the user owns the desktop.
            sample = captura.region(box).resize((96, 60), Image.Resampling.BOX).convert('L')
            focus = h, win.pid(h), box
            if win.foreground() != h or self.busy(time.perf_counter()):
                return False
            ok = (focus == self.focus and self.previous_frame is not None
                  and quiet(self.previous_frame, sample))
            self.previous_frame, self.focus = sample, focus
            if not ok or now < self.last_input + IDLE:
                return False
        except (OSError, ValueError, win.ControlError):
            self.previous_frame = None
            return False
        self.duration += now - self.paused_at
        self.paused_at = self.previous_frame = None
        return True
