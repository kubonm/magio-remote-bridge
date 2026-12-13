"""Microphone of Android-TV style Bluetooth remotes (ATVV voice service, IMA ADPCM 8 kHz)."""
import asyncio, time, uuid
from winrt.windows.devices.bluetooth import BluetoothLEDevice, BluetoothCacheMode
from winrt.windows.devices.bluetooth.genericattributeprofile import (
    GattClientCharacteristicConfigurationDescriptorValue as CCCD, GattWriteOption)
from winrt.windows.storage.streams import Buffer
from .adpcm import Decoder, to_wav
from . import paths

# Android-TV voice service (ATVV), used by many Bluetooth TV remotes with a microphone
SVC = uuid.UUID("ab5e0001-5a21-4f05-bc7d-af01f617b664")
TX, AUD, CTL = (uuid.UUID(f"ab5e000{i}-5a21-4f05-bc7d-af01f617b664") for i in (2, 3, 4))
FRAME = 134          # seq(2 BE) id(1) pred(2 BE) index(1) + 128 bytes ADPCM, high nibble first
RATE = 8000


def _buf(d):
    b = Buffer(len(d)); b.length = len(d)
    with memoryview(b) as mv:
        mv[:] = bytes(d)
    return b


class FrameAssembler:
    """Cut the byte stream into 134-byte frames, resyncing on the sequence number
    if foreign bytes (e.g. leftovers of another stream) get mixed in."""

    def __init__(self):
        self.buf = bytearray(); self.expect = None; self.skipped = 0

    def _valid(self, o):
        b = self.buf
        if o + FRAME > len(b) or b[o + 5] > 88:
            return False
        seq = (b[o] << 8) | b[o + 1]
        return seq == self.expect if self.expect is not None else seq < 4

    def feed(self, data):
        self.buf += data
        out = []
        while len(self.buf) >= FRAME:
            if self._valid(0):
                f = bytes(self.buf[:FRAME]); del self.buf[:FRAME]
                self.expect = (((f[0] << 8) | f[1]) + 1) & 0xFFFF
                out.append(f)
                continue
            # search for the next valid header
            for o in range(1, len(self.buf) - FRAME + 1):
                if self._valid(o):
                    self.skipped += o; del self.buf[:o]; break
            else:
                keep = FRAME - 1
                self.skipped += len(self.buf) - keep; del self.buf[:len(self.buf) - keep]
                break
        return out


def decode_frames(frames):
    samples = []; ok = 0; bad = 0; prev = None
    for f in frames:
        pred = int.from_bytes(f[3:5], "big", signed=True); idx = min(f[5], 88)
        if prev is not None:
            if abs(prev[0] - pred) <= 4 and prev[1] == idx: ok += 1
            else: bad += 1
        d = Decoder(pred, idx); samples += d.decode(f[6:]); prev = (d.pred, d.index)
    return samples, {"frames": len(frames), "ok": ok, "bad": bad}


def parse_frames(stream, high_first=True):
    """Split raw stream into 134-byte frames; return (samples, stats)."""
    samples = []; ok = 0; bad = 0; seqs = []
    for off in range(0, len(stream) - FRAME + 1, FRAME):
        f = stream[off:off + FRAME]
        seq = int.from_bytes(f[0:2], "big")
        pred = int.from_bytes(f[3:5], "big", signed=True)
        idx = min(f[5], 88)
        seqs.append(seq)
        dec = Decoder(pred, idx, high_first)
        if samples:
            # continuity check: header should equal state after previous frame
            if abs(prev_state[0] - pred) <= 4 and prev_state[1] == idx:
                ok += 1
            else:
                bad += 1
        samples += dec.decode(f[6:])
        prev_state = (dec.pred, dec.index)
    return samples, {"frames": len(seqs), "ok": ok, "bad": bad,
                     "seq_steps": sorted(set(b - a for a, b in zip(seqs, seqs[1:])))[:5]}


class NoVoiceService(Exception):
    pass


class RemoteMic:
    def __init__(self, address, capture_assistant=True):
        self.address = address
        self.capture = capture_assistant
        self.q = None; self.tx = None

    async def connect(self):
        loop = asyncio.get_running_loop(); self.q = asyncio.Queue()
        dev = await BluetoothLEDevice.from_bluetooth_address_async(self.address)
        if dev is None:
            raise NoVoiceService("not a Bluetooth LE device")
        ch = {}; empty = 0
        for attempt in range(20):
            mode = BluetoothCacheMode.CACHED if attempt % 2 == 0 else BluetoothCacheMode.UNCACHED
            res = await dev.get_gatt_services_for_uuid_async(SVC, mode)
            if res.services:
                svc = res.services[0]
                ch = {c.uuid: c for c in (await svc.get_characteristics_async(mode)).characteristics}
                if TX in ch and AUD in ch and CTL in ch:
                    break
            elif int(res.status) == 0:
                empty += 1
                if empty >= 2:             # device answered, but has no voice service
                    raise NoVoiceService("device has no voice service")
            await asyncio.sleep(1)
        else:
            raise RuntimeError("voice service not reachable (wake the remote)")
        self.tx, aud, ctl = ch[TX], ch[AUD], ch[CTL]
        self._keep = (dev, svc, aud, ctl)
        h = lambda n: (lambda s, a: loop.call_soon_threadsafe(
            self.q.put_nowait, (n, bytes(memoryview(a.characteristic_value)))))
        aud.add_value_changed(h("AUD")); ctl.add_value_changed(h("CTL"))
        for c in (ctl, aud):
            for _ in range(30):
                if int(await c.write_client_characteristic_configuration_descriptor_async(CCCD.NOTIFY)) == 0:
                    break
                await asyncio.sleep(1)
            else:
                raise RuntimeError("remote not reachable")
        await self.idle_mode()

    # Protocol modes
    #  idle  : ATVV v1.0 "on-request". The remote then keeps the Assistant button to
    #          itself (no HID Search key reaches Windows) and starts its own 16 kHz
    #          stream (AUDIO_START reason 0x01) when the button is pressed.
    #  record: ATVV v0.4, 8 kHz - the only rate this PC's Bluetooth adapter receives
    #          without losing packets.
    CAPS_V10 = [0x0A, 0x01, 0x00, 0x00, 0x01, 0x01]
    CAPS_V04 = [0x0A, 0x00, 0x04, 0x00, 0x01]

    active_sid = None

    async def idle_mode(self):
        await self.send(self.CAPS_V10 if self.capture else self.CAPS_V04)
        await self.drain(0.3)

    async def stop_stream(self, timeout=1.0):
        """Close the stream the remote started by itself; wait for AUDIO_STOP."""
        if self.active_sid is not None:
            await self.send([0x0D, self.active_sid])      # v1.0 MIC_CLOSE needs the stream id
        await self.send([0x0D])
        end = time.time() + timeout
        while time.time() < end:
            try:
                n, d = await asyncio.wait_for(self.q.get(), 0.1)
            except asyncio.TimeoutError:
                continue
            if n == "CTL" and d and d[0] == 0x00:     # AUDIO_STOP
                break
        self.active_sid = None
        await self.drain(0.15)

    async def send(self, d):
        await self.tx.write_value_async(_buf(d), GattWriteOption.WRITE_WITHOUT_RESPONSE)

    async def drain(self, sec):
        end = time.time() + sec
        while time.time() < end:
            try:
                await asyncio.wait_for(self.q.get(), 0.1)
            except asyncio.TimeoutError:
                pass

    async def record(self, max_sec=8.0, silence_stop=1.0, min_sec=1.0, on_level=None, held=None,
                     on_ready=None):
        """Open mic and record.

        held given  -> push-to-talk: record while held() is True (max_sec cap).
        held None   -> stop after silence_stop s of quiet following speech, or max_sec.
        """
        while not self.q.empty():
            self.q.get_nowait()
        # switch to v0.4 / 8 kHz and open the mic right away (no waiting for replies);
        # any 16 kHz leftovers are skipped by the FrameAssembler
        await self.send(self.CAPS_V04)
        await self.send([0x0C, 0x00, 0x01])                  # MIC_OPEN, ADPCM 8 kHz
        self.active_sid = None
        asm = FrameAssembler(); frames = []
        t0 = time.time(); last_loud = None; heard = False
        nframe = 0; floor = None; ready_at = None
        while time.time() - t0 < max_sec:
            if held is not None and time.time() - t0 > 0.3 and not held():
                break
            if held is None and not heard and time.time() - t0 > 6.5:
                break                     # nobody spoke
            try:
                n, d = await asyncio.wait_for(self.q.get(), 0.1)
            except asyncio.TimeoutError:
                continue
            if n == "CTL":
                if d and d[0] == 0x00 and frames:   # AUDIO_STOP from remote
                    break
                continue
            # live level per complete frame
            for f in asm.feed(d):
                frames.append(f); nframe += 1
                s = Decoder(int.from_bytes(f[3:5], "big", signed=True), min(f[5], 88)).decode(f[6:])
                rms = (sum(x * x for x in s) / len(s)) ** 0.5
                if ready_at is None:
                    # wait until the mic switch-on transient has died away (max ~0.6 s)
                    if rms < 300 or nframe >= 18:
                        ready_at = nframe
                        t0 = time.time()     # timers start when the mic is really ready
                        if on_ready:
                            on_ready()
                    continue
                if on_level:
                    on_level(rms)
                # background noise estimate: follows quiet frames, ignores loud ones
                if floor is None or rms < floor:
                    floor = rms
                elif rms < floor * 3:
                    floor = floor * 0.95 + rms * 0.05
                if rms > max(600, floor * 5):
                    heard = True; last_loud = time.time()
            if (held is None and heard and time.time() - t0 > min_sec
                    and time.time() - last_loud > silence_stop):
                break
        await self.send([0x0D])                              # MIC_CLOSE
        if self.capture:
            await self.send(self.CAPS_V10)                   # back to v1.0 (idle)
        await self.drain(0.1)
        samples, stats = decode_frames(frames)
        stats["skipped_bytes"] = asm.skipped
        stats["ready_frame"] = ready_at
        samples = samples[(ready_at or 0) * 256:]   # drop the switch-on transient
        return samples, stats


def recognize(samples, language="en-US"):
    """Google Web Speech (online). Returns text or '' if nothing understood."""
    import struct
    import speech_recognition as sr
    # Google ignores 8 kHz audio from this mic; it works after normalising the level,
    # padding with silence and upsampling to 16 kHz (verified on a real recording).
    pk = max(1, max(abs(v) for v in samples))
    g = min(8.0, 12000 / pk)
    x = [int(v * g) for v in samples]
    up = []
    for i, a in enumerate(x):
        b = x[i + 1] if i + 1 < len(x) else a
        up.append(a); up.append((a + b) // 2)
    z = [0] * 8000
    up = z + up + z
    pcm = struct.pack(f"<{len(up)}h", *[max(-32768, min(32767, v)) for v in up])
    audio = sr.AudioData(pcm, 16000, 2)
    try:
        return sr.Recognizer().recognize_google(audio, language=language)
    except sr.UnknownValueError:
        return ""


class VoiceService:
    """Runs the remote-mic connection on its own asyncio thread.

    on_ctl(bytes) is called for control messages that are not part of a recording
    (e.g. 0x08 START_SEARCH when the Assistant button is pressed while the voice
    service is active).
    """

    def __init__(self, address, capture_assistant=True, on_ctl=None, log=print, on_assistant=None):
        import threading
        self.address = address
        self.capture = capture_assistant
        self.on_ctl = on_ctl
        self.on_assistant = on_assistant
        self.log = log
        self.mic = None
        self.busy = False
        self.state = "connecting"          # connecting / ready / unsupported / error
        self.stopped = False
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        asyncio.run_coroutine_threadsafe(self._ctl_pump(), self.loop)
        asyncio.run_coroutine_threadsafe(self._keeper(), self.loop)

    async def _keeper(self):
        """Stay connected and keep the remote in idle (v1.0) mode, also after it reconnects."""
        last_status = None
        while not self.stopped:
            try:
                if self.mic is None:
                    await self._ensure()
                    last_status = 1
                st = int(self.mic._keep[0].connection_status)   # 1 = connected
                if st == 1 and last_status != 1 and not self.busy:
                    await self.mic.idle_mode()
                    self.log("voice: remote reconnected, idle mode restored")
                last_status = st
                self.state = "ready"
            except NoVoiceService as e:
                self.mic = None; self.state = "unsupported"
                self.log(f"voice: {e}")
                await asyncio.sleep(60)
            except Exception as e:
                self.mic = None; self.state = "error"
                self.log(f"voice keeper: {type(e).__name__}: {e}")
                await asyncio.sleep(5)
            await asyncio.sleep(1)

    def stop(self):
        self.stopped = True
        async def go():
            if self.mic is not None:
                try:
                    await self.mic.send(RemoteMic.CAPS_V04)   # give the Assistant key back to Windows
                except Exception:
                    pass
        try:
            asyncio.run_coroutine_threadsafe(go(), self.loop).result(3)
        except Exception:
            pass

    async def _ensure(self):
        if getattr(self, "_lock", None) is None:
            self._lock = asyncio.Lock()
        async with self._lock:
            return await self._ensure_locked()

    async def _ensure_locked(self):
        if self.mic is None:
            m = RemoteMic(self.address, self.capture)
            await m.connect()
            self.mic = m
            self.state = "ready"
            self.log("voice service connected" + (" (assistant button captured)" if self.capture else ""))
        return self.mic

    async def _ctl_pump(self):
        # forward control messages while idle
        while True:
            await asyncio.sleep(0.02)
            if self.busy or self.mic is None:
                continue
            while not self.mic.q.empty():
                n, d = self.mic.q.get_nowait()
                if n != "CTL" or not d:
                    continue
                if d[0] == 0x04 and len(d) >= 2 and d[1] == 0x01:
                    # Assistant pressed: the remote started its own 16 kHz stream
                    # (AUDIO_START: 04 reason codec stream_id). Remember the stream id,
                    # record() closes it before opening the 8 kHz mic.
                    # Keep it running: switching to 8 kHz while the mic is powered is
                    # ~280 ms vs ~2 s for close + reopen (measured).
                    self.mic.active_sid = d[3] if len(d) >= 4 else None
                    if self.on_assistant:
                        try:
                            self.on_assistant()
                        except Exception as e:
                            self.log(f"on_assistant error: {e}")
                    continue
                if self.on_ctl:
                    try:
                        self.on_ctl(d)
                    except Exception as e:
                        self.log(f"on_ctl error: {e}")

    def connect_async(self):
        async def go():
            try:
                await self._ensure()
            except Exception as e:
                self.log(f"voice connect failed: {e}")
        asyncio.run_coroutine_threadsafe(go(), self.loop)

    def listen(self, language="en-US", on_start=None, on_end=None, max_sec=None, held=None):
        """Blocking: record one utterance and return recognized text ('' if none)."""
        if self.busy:
            return None
        self.busy = True
        if max_sec is None:
            max_sec = 15.0 if held else 12.0
        try:
            async def go():
                try:
                    m = await self._ensure()
                except Exception:
                    self.mic = None
                    raise
                try:
                    return await m.record(max_sec=max_sec, held=held, on_ready=on_start)
                except Exception:
                    self.mic = None
                    raise
            samples, stats = asyncio.run_coroutine_threadsafe(go(), self.loop).result(max_sec + 40)
            if on_end:
                on_end()
            self.log(f"voice recorded {len(samples) / RATE:.1f}s {stats}")
            try:
                to_wav(samples, paths.VOICE_WAV, RATE)
            except Exception:
                pass
            if len(samples) < RATE * 0.3:
                return ""
            return recognize(samples, language)
        finally:
            self.busy = False
