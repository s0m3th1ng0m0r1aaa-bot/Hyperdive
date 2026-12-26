"""Hidden, task-scoped Windows screen publisher. Signaling uses inherited pipes."""
import asyncio
import ctypes
from fractions import Fraction
import json
import sys
import time

from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription, VideoStreamTrack
from aiortc.mediastreams import MediaStreamError
from av import VideoFrame
from PIL import Image

import captura
import controle as win


def grab(scope):
    """Run outside the RTC event loop. Discard frames across any focus or size change."""
    hwnd, owner, box, overlay = scope
    box = tuple(box)

    def matches():
        if win.foreground() != hwnd or win.pid(hwnd) != owner or win.down(27):
            return False
        captura.allowed(hwnd)
        return captura.monitor_of(hwnd) == box

    try:
        if not matches():
            return None
        taken = time.perf_counter()
        image, bounds = captura.frame_for(box, overlay)
        if bounds != box or not matches():
            return None
    except (OSError, win.ControlError):
        return None

    width, height = image.size
    if width % 2 or height % 2:
        # 4:2:0 needs even dimensions. Padding is removed before coordinate mapping.
        padded = Image.new("RGB", (width + width % 2, height + height % 2))
        padded.paste(image)
        image = padded
    return VideoFrame.from_image(image), taken, width, height


class DesktopTrack(VideoStreamTrack):
    kind = "video"

    def __init__(self, channel):
        super().__init__()
        self.channel = channel
        self.changed = asyncio.Event()
        self.selection = None
        self.origin = None
        self.next_at = 0
        self.contentHint = "detail"

    def select(self, message):
        self.selection = json.loads(message)
        self.changed.set()

    async def recv(self):
        if self.origin is None:
            # Establish the 90 kHz RTP origin without reading any screen pixels.
            self.origin = time.perf_counter()
            frame = VideoFrame.from_image(Image.new("RGB", (64, 64)))
            frame.pts = 0
            frame.time_base = Fraction(1, 90000)
            return frame

        while self.readyState == "live":
            self.changed.clear()
            selection = self.selection
            if not selection:
                await self.changed.wait()
                continue
            delay = self.next_at - time.perf_counter()
            if delay > .001:
                # time.sleep uses a high-resolution waitable timer on Windows (Python 3.11+).
                await asyncio.to_thread(time.sleep, delay)
            if self.channel.readyState != "open":
                raise MediaStreamError
            if selection is not self.selection:
                continue
            revision, scope = selection
            self.next_at = time.perf_counter() + 1 / 30
            if self.channel.bufferedAmount > 4096:
                continue
            result = await asyncio.to_thread(grab, scope)
            if not result or selection is not self.selection or self.readyState != 'live':
                continue
            frame, taken, width, height = result
            frame.pts = round((taken - self.origin) * 90000)
            frame.time_base = Fraction(1, 90000)
            self.channel.send(json.dumps([frame.pts, revision, taken, width, height]))
            return frame
        raise MediaStreamError


async def publish():
    # The receiver is the only signaling partner. No discovery server or microphone.
    pc = RTCPeerConnection(RTCConfiguration(iceServers=[]))
    channel = pc.createDataChannel("frames", negotiated=True, id=0)
    track = DesktopTrack(channel)
    channel.on("message", track.select)
    try:
        offer = await asyncio.to_thread(sys.stdin.buffer.readline)
        if not offer:
            return
        await pc.setRemoteDescription(RTCSessionDescription(sdp=json.loads(offer), type="offer"))
        pc.addTrack(track)
        await pc.setLocalDescription(await pc.createAnswer())
        print(json.dumps(pc.localDescription.sdp), flush=True)
        # EOF also tears down the stream if the controller crashes.
        await asyncio.to_thread(sys.stdin.buffer.readline)
    finally:
        track.stop()
        await pc.close()


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    asyncio.run(publish())
