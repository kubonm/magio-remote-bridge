"""Watch the system volume while a volume button is used and show it on screen.

One thread lives for the whole agent run with the audio endpoint already open, so a press shows
the bar at once (no thread start / COM set-up / device lookup on the press itself).
"""
import threading, time
from . import osd
from .config import log

REFRESH_S = 15          # re-open the default output device this often while idle (device switch)


class VolumeWatcher:
    def __init__(self):
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.until = 0.0
        self.held = None
        threading.Thread(target=self._run, daemon=True).start()
        osd._ensure()                       # create the on-screen window now, not on the first press

    def trigger(self, held=None):
        """Call on a volume button press; held() -> True while the button is down."""
        with self.lock:
            self.until = time.time() + 1.0
            self.held = held
        self.wake.set()

    def _endpoint(self):
        from pycaw.pycaw import AudioUtilities
        return AudioUtilities.GetSpeakers().EndpointVolume

    def _run(self):
        try:
            import comtypes
            comtypes.CoInitialize()
        except Exception as e:
            log(f"volume display: {type(e).__name__}: {e}")
            return
        ep, opened = None, 0.0
        while True:
            try:
                if ep is None or time.time() - opened > REFRESH_S:
                    ep, opened = self._endpoint(), time.time()
                if not self.wake.wait(REFRESH_S):
                    continue
                self.wake.clear()
                last = None
                while True:
                    cur = (round(ep.GetMasterVolumeLevelScalar() * 100), bool(ep.GetMute()))
                    if cur != last:
                        osd.volume(*cur)
                        last = cur
                    with self.lock:
                        if self.held and self.held():
                            self.until = time.time() + 1.0
                        if time.time() > self.until:
                            break
                    time.sleep(0.02)
            except Exception as e:
                log(f"volume display: {type(e).__name__}: {e}")
                ep = None
                time.sleep(1)
