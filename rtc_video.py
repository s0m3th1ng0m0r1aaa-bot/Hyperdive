"""Receive H.264 from a dedicated Windows capture process, off the Qt thread."""
import asyncio
from collections import deque
from dataclasses import dataclass
import json
from pathlib import Path
import statistics
import subprocess
import sys
import threading
import time

from PIL import Image, ImageChops, ImageStat

MAX_AGE = 0.160


@dataclass(frozen=True)
class Picture:
    revision: int
    captured: float
    image: Image.Image
    settled: bool


class Video:
    """One stream per task. Only the latest decoded picture reaches the controller."""

    def __init__(self):
        self.ready = threading.Event()
        self.closed = threading.Event()
        self.done = threading.Event()
        self._lock = threading.Lock()
        self._revision = 0
        self._scope = None
        self._latest = None
        self._thumbnail = None
        self._delays = deque(maxlen=512)
        self.count = 0
        self.packets = 0
        self.lost = 0
        self.error = None
        self.first_at = self.last_at = None
        self.started = time.perf_counter()
        threading.Thread(target=self._run, name="WebRTC", daemon=True).start()

    def select(self, scope):
        with self._lock:
            if self._scope != scope and not self.closed.is_set():
                self._revision += 1
                self._scope = scope
                self._latest = self._thumbnail = None

    def latest(self, after):
        with self._lock:
            pic = self._latest
            if pic and pic.captured >= max(after, time.perf_counter() - MAX_AGE):
                return pic
        return None

    def stats(self):
        with self._lock:
            duration = (self.last_at or 0) - (self.first_at or 0)
            delays = sorted(self._delays)
            return dict(frames=self.count, packets=self.packets, lost=self.lost,
                        fps=round((self.count-1)/duration, 1) if duration else 0,
                        median_ms=round(statistics.median(delays), 1) if delays else None,
                        p95_ms=round(delays[int(.95*(len(delays)-1))], 1) if delays else None,
                        error=self.error)

    def close(self):
        with self._lock:
            self.closed.set()
            self._scope = self._latest = self._thumbnail = None

    def _accept(self, frame, meta):
        revision, taken, w, h = meta
        if revision != self._revision or not self._scope:
            return
        if (frame.width, frame.height) != (w + w % 2, h + h % 2):
            return
        now = time.perf_counter()
        if not 0 <= now - taken <= MAX_AGE:
            return
        image = frame.to_image()
        if image.size != (w, h):
            image = image.crop((0, 0, w, h))
        # Windows animates the background on activation. Look for two frames
        # with similar colors before sending the very first view of a window.
        thumb = image.resize((96, 60), Image.Resampling.NEAREST)
        # A solid splash screen can remain still while the application loads.
        has_detail = ImageStat.Stat(thumb.convert("L")).stddev[0] >= 5
        now = time.perf_counter()
        with self._lock:
            if revision != self._revision or not self._scope or now - taken > MAX_AGE:
                return
            if self._latest and self._latest.captured >= taken:
                return
            settled = False
            if has_detail and self._thumbnail is not None:
                delta = ImageChops.difference(thumb, self._thumbnail).convert('L')
                settled = ImageStat.Stat(delta).mean[0] < .8
            self._thumbnail = thumb
            self._latest = Picture(revision, taken, image, settled)
            self._delays.append((now - taken) * 1000)
            self.count += 1
            self.first_at = self.first_at or now
            self.last_at = now

    def _run(self):
        try:
            asyncio.run(self._connect())
        except Exception as exc:
            if not self.closed.is_set():
                self.error = type(exc).__name__
        finally:
            self.close()
            self.done.set()

    async def _connect(self):
        from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription

        if self.closed.is_set():
            return
        pc = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        video = pc.addTransceiver("video", direction="recvonly")
        codecs = video.receiver.getCapabilities("video").codecs
        video.setCodecPreferences([c for c in codecs if c.mimeType == "video/H264"])
        channel = pc.createDataChannel("frames", negotiated=True, id=0)
        source = Path(__file__).with_name("rtc_source.py")
        python = Path(sys.executable).with_name("python.exe")
        child = receiver = None
        try:
            child = await asyncio.create_subprocess_exec(
                str(python), "-u", str(source), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
            await pc.setLocalDescription(await pc.createOffer())
            child.stdin.write((json.dumps(pc.localDescription.sdp) + "\n").encode())
            await child.stdin.drain()
            answer = await asyncio.wait_for(child.stdout.readline(), 5)
            if not answer:
                raise ConnectionError("Capturador indisponível")
            await pc.setRemoteDescription(RTCSessionDescription(sdp=json.loads(answer), type="answer"))
            receiver = asyncio.create_task(self._receive(video.receiver.track, channel))
            sent = 0
            next_stats = 0
            while not self.closed.is_set():
                if receiver.done():
                    receiver.result()
                    raise ConnectionError("Vídeo encerrado")
                if child.returncode is not None or pc.connectionState in ("closed", "failed"):
                    raise ConnectionError("Conexão WebRTC interrompida")
                now = time.perf_counter()
                if not self.ready.is_set() and now - self.started > 6:
                    raise TimeoutError("Conexão WebRTC indisponível")
                with self._lock:
                    revision, scope = self._revision, self._scope
                if not revision and now - self.started > 60:
                    return
                if self.ready.is_set() and channel.readyState == "open" and sent != revision:
                    channel.send(json.dumps([revision, scope] if scope else None))
                    sent = revision
                if now > next_stats:
                    await self._stats(video.receiver)
                    next_stats = now + .25
                await asyncio.sleep(.008)
            await self._stats(video.receiver)
        finally:
            if child:
                child.stdin.close()
            if receiver:
                receiver.cancel()
                await asyncio.gather(receiver, return_exceptions=True)
            await pc.close()
            if child:
                try:
                    await asyncio.wait_for(child.wait(), 1)
                except TimeoutError:
                    child.kill()
                    await child.wait()

    async def _stats(self, receiver):
        for report in (await receiver.getStats()).values():
            if report.type == "inbound-rtp" and report.kind == "video":
                self.packets, self.lost = report.packetsReceived, report.packetsLost

    async def _receive(self, track, channel):
        # RTP and SCTP may arrive in either order. Never infer the window from
        # arrival order. Both the presentation timestamp and scope must match.
        metadata, frames = {}, {}

        def pair(pts):
            if pts in metadata and pts in frames:
                self._accept(frames.pop(pts), metadata.pop(pts))
            for waiting in (metadata, frames):
                while len(waiting) > 4:
                    del waiting[next(iter(waiting))]

        @channel.on("message")
        def info(message):
            pts, *meta = json.loads(message)
            metadata[pts] = meta
            pair(pts)

        anchor = await track.recv()
        if anchor.pts != 0 or (anchor.width, anchor.height) != (64, 64):
            raise ValueError("Referência RTP inválida")
        self.ready.set()
        while True:
            frame = await track.recv()
            frames[frame.pts] = frame
            pair(frame.pts)
