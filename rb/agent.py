"""Background agent: reads the remote, runs actions, tray icon.

run_supervisor() keeps a worker process alive (restarts it if it crashes);
run_worker() is the actual agent.
"""
import ctypes, os, subprocess, sys, threading, time, winsound
from . import APP_NAME, APP_ID, paths, actions, devices, osd, webreq
from .config import load, save, log, mtime, new_button, read_json, write_json
from .engine import Engine
from .usages import ASSISTANT_ID, parse_id, find
from .volume import VolumeWatcher

STARTED = time.time()


# ================================================================== supervisor
def run_supervisor():
    if not paths.single_instance(APP_ID + ".Supervisor"):
        return
    fails = []
    while True:
        t = time.time()
        p = subprocess.Popen(paths.self_command("--worker"))
        code = p.wait()
        if code == 0 or code == 3:          # 0 = quit by user, 3 = another worker already runs
            return
        log(f"agent exited with {code}, restarting")
        fails = [f for f in fails if time.time() - f < 300] + [time.time()]
        if len(fails) > 5:
            log("agent keeps crashing, giving up")
            return
        time.sleep(2 if time.time() - t > 30 else 10)


# ================================================================== worker
class Agent:
    def __init__(self):
        self.cfg = load()
        self.cfg_mtime = mtime()
        self.eng = Engine(self.cfg, on_press=self.on_press, suppressed=self.gui_in_front)
        self.connected = False
        self.device_name = ""
        self.voice = None
        self.voice_key = None
        self.icon = None
        self.reconnect = False
        self.volume = VolumeWatcher()
        actions.OSD_HOOK = self.action_osd
        actions.VOICE_HOOK = self.voice_hook
        actions.CURSOR_HOOK = self.set_cursor
        actions.VOICE_ENTER = self.cfg["voice"].get("press_enter", True)
        webreq.HA.update(self.cfg.get("homeassistant") or {})

    # -------------------------------------------------- config
    def maybe_reload(self):
        m = mtime()
        if m == self.cfg_mtime:
            return
        self.cfg_mtime = m
        old_dev = self.cfg["device"].get("match")
        cfg = load()
        self.cfg = cfg
        self.eng.cfg = cfg
        actions.VOICE_ENTER = cfg["voice"].get("press_enter", True)
        webreq.HA.update(cfg.get("homeassistant") or {})
        if cfg["device"].get("match") != old_dev:
            self.reconnect = True
        self.update_voice()
        log("config reloaded")

    def action_osd(self, text):
        if self.cfg["osd"].get("actions", True):
            osd.show(text, ms=1100, color=osd.DARK)

    def is_volume(self, bid):
        rid, code = parse_id(bid)
        if code in (0xE9, 0xEA, 0xE2):
            return True
        b = self.cfg["buttons"].get(find(self.cfg["buttons"], bid)) or {}
        return any("volume" in (b.get(k) or "").lower() for k in ("tap", "hold"))

    def on_press(self, bid):
        write_json(paths.LAST, {"id": bid, "t": time.time()})
        if self.cfg["osd"].get("volume", True) and self.is_volume(bid):
            self.volume.trigger(held=lambda: self.eng.held_id() == bid)
        if find(self.cfg["buttons"], bid) is None:
            self.cfg["buttons"][bid] = new_button(bid, with_actions=self.cfg.get("layout") != "empty")
            try:
                save(self.cfg)
                self.cfg_mtime = mtime()
                log(f"new button {bid} added")
            except OSError:
                pass

    def gui_in_front(self):
        g = read_json(paths.GUI_FOCUS, {})
        pid = g.get("pid")
        if not pid:
            return False
        u = ctypes.windll.user32
        fg = ctypes.c_ulong()
        u.GetWindowThreadProcessId(u.GetForegroundWindow(), ctypes.byref(fg))
        return fg.value == pid

    # -------------------------------------------------- cursor mode
    def set_cursor(self, on=None):
        self.eng.up()
        self.eng.cursor = (not self.eng.cursor) if on is None else bool(on)
        log(f"cursor mode {'on' if self.eng.cursor else 'off'}")
        if self.cfg["cursor"].get("show_osd", True):
            osd.show("Cursor mode on" if self.eng.cursor else "Cursor mode off",
                     color="#e20074" if self.eng.cursor else "#444444")
        self.update_icon()
        self.write_status()

    # -------------------------------------------------- voice
    def update_voice(self):
        key = self.cfg["device"].get("match", "")
        v = self.cfg["voice"]
        want = (key, v.get("capture_assistant", True)) if v.get("enabled") and devices.is_bluetooth_le(key) else None
        if want == self.voice_key:
            return
        if self.voice is not None:
            self.voice.stop()
            self.voice = None
        self.voice_key = want
        if want:
            from .voice import VoiceService
            self.voice = VoiceService(int(key, 16), capture_assistant=want[1], log=log,
                                      on_assistant=lambda: self.eng.down(ASSISTANT_ID, momentary=True))

    @staticmethod
    def sound(name):
        p = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Media", name)
        try:
            winsound.PlaySound(p, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except Exception:
            pass

    def voice_hook(self):
        if self.voice is None:
            log("voice: not available for this device")
            self.sound("Windows Background.wav")
            return None
        bid = self.eng.held_id()
        held = (lambda: self.eng.held_id() == bid) if bid else None

        def started():
            self.sound("Speech On.wav")
            osd.show("Listening…", ms=0)

        try:
            text = self.voice.listen(language=self.cfg["voice"].get("language", "en-US"),
                                     on_start=started,
                                     on_end=lambda: (self.sound("Speech Off.wav"), osd.hide()),
                                     held=held if held and held() else None)
        except Exception as e:
            osd.hide()
            log(f"voice failed: {type(e).__name__}: {e}")
            self.sound("Speech Misrecognition.wav")
            return None
        log(f"voice text: {text!r}")
        if not text:
            self.sound("Speech Misrecognition.wav")
        return text

    # -------------------------------------------------- status / control
    def ensure_assistant_button(self):
        """List the Assistant button once the remote turned out to have a microphone."""
        v = self.voice
        if v is None or v.state != "ready" or not v.capture or ASSISTANT_ID in self.cfg["buttons"]:
            return
        self.cfg["buttons"][ASSISTANT_ID] = new_button(ASSISTANT_ID, self.cfg.get("layout") != "empty")
        try:
            save(self.cfg)
            self.cfg_mtime = mtime()
            log("assistant button added")
        except OSError:
            pass

    def write_status(self, stopped=False):
        self.ensure_assistant_button()
        write_json(paths.STATUS, {
            "t": time.time(), "pid": os.getpid(), "paused": self.eng.paused, "cursor": self.eng.cursor,
            "connected": self.connected, "device": self.cfg["device"].get("match", ""),
            "device_name": self.device_name, "stopped": stopped,
            "voice": None if self.voice is None else self.voice.state,
        })

    def handle_control(self):
        c = read_json(paths.CONTROL)
        if not c:
            return
        try:
            os.remove(paths.CONTROL)
        except OSError:
            pass
        cmd = c.get("cmd")
        if cmd in ("pause", "resume"):
            self.eng.paused = cmd == "pause"
            self.eng.up()
            self.update_icon(); self.write_status(); log(cmd)
        elif cmd == "cursor":
            self.set_cursor(c.get("on"))
        elif cmd == "reconnect":
            self.reconnect = True
        elif cmd == "quit":
            self.quit()

    # -------------------------------------------------- threads
    def ticker(self):
        n = 0
        prev = time.time()
        while True:
            time.sleep(0.02)
            now = time.time()
            if now - prev > 5:                  # clock jumped: the PC was asleep
                actions.last_resume = now
                self.reconnect = True
                log("resumed from sleep")
            prev = now
            try:
                self.eng.tick()
            except Exception as e:
                log(f"tick error: {e}")
            n += 1
            if n % 10 == 0:
                self.handle_control()
            if n % 50 == 0:
                self.maybe_reload()
                self.write_status()

    def reader(self):
        while True:
            key = self.cfg["device"].get("match", "")
            hs = devices.open_device(key) if key else []
            if not hs:
                time.sleep(2)
                continue
            self.reconnect = False
            self.connected = True
            self.device_name = next((r["name"] for r in devices.list_remotes() if r["key"] == key), key)
            self.update_icon(); self.write_status()
            log(f"connected to {self.device_name} ({len(hs)} interfaces)")
            try:
                while not self.reconnect:
                    got = False
                    for h in hs:
                        r = h.read(64)
                        if not r:
                            continue
                        got = True
                        self.report(r)
                    if not got:
                        time.sleep(0.005)
            except Exception as e:
                log(f"disconnected: {e}")
            self.eng.up()
            self.connected = False
            self.update_icon(); self.write_status()
            for h in hs:
                try:
                    h.close()
                except Exception:
                    pass
            time.sleep(1)

    def report(self, r):
        """Consumer reports: [report id, usage low, usage high, ...]; 0 = all released."""
        rid = r[0]
        code = r[1] | (r[2] << 8 if len(r) >= 3 else 0) if len(r) >= 2 else 0
        if code:
            self.eng.down(f"{rid:02X}:{code:X}")
        else:
            self.eng.up()

    # -------------------------------------------------- tray
    def image(self):
        from PIL import Image
        active = self.connected and not self.eng.paused
        img = Image.open(paths.ICON_PNG if active else paths.ICON_INACTIVE_PNG).convert("RGBA").resize((64, 64))
        if self.eng.cursor and active:
            from PIL import ImageDraw
            d = ImageDraw.Draw(img)
            d.polygon([(34, 30), (34, 62), (42, 54), (48, 64), (53, 61), (47, 52), (58, 52)],
                      fill="white", outline="black")
        return img

    def update_icon(self):
        if self.icon is None:
            return
        if self.eng.paused:
            state = "paused"
        elif self.connected:
            state = f"connected to {self.device_name}" + (" · cursor mode" if self.eng.cursor else "")
        elif not self.cfg["device"].get("match"):
            state = "no remote selected"
        else:
            state = "waiting for the remote"
        self.icon.title = f"{APP_NAME} – {state}"[:127]
        self.icon.icon = self.image()

    def open_settings(self, *_):
        subprocess.Popen(paths.self_command("--settings"))

    def toggle_pause(self, *_):
        self.eng.paused = not self.eng.paused
        self.eng.up()
        self.update_icon(); self.write_status()

    def quit(self, *_):
        log("quit")
        if self.voice is not None:
            self.voice.stop()
        self.write_status(stopped=True)
        try:
            if self.icon is not None:
                self.icon.stop()
        finally:
            os._exit(0)

    def run(self):
        import pystray
        self.icon = pystray.Icon(APP_ID, self.image(), APP_NAME, menu=pystray.Menu(
            pystray.MenuItem("Settings", self.open_settings, default=True),
            pystray.MenuItem("Cursor mode", lambda *_: self.set_cursor(None), checked=lambda i: self.eng.cursor),
            pystray.MenuItem("Pause", self.toggle_pause, checked=lambda i: self.eng.paused),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", self.quit),
        ))
        try:
            os.remove(paths.CONTROL)
        except OSError:
            pass
        self.update_voice()
        self.write_status()
        threading.Thread(target=self.ticker, daemon=True).start()
        threading.Thread(target=self.reader, daemon=True).start()
        self.update_icon()
        self.icon.run()


def run_worker():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    if not paths.single_instance(APP_ID + ".Agent"):
        sys.exit(3)
    log(f"agent started (pid {os.getpid()})")
    Agent().run()


def agent_running():
    """True if a worker updated its status in the last few seconds."""
    s = read_json(paths.STATUS, {})
    return bool(s) and not s.get("stopped") and time.time() - s.get("t", 0) < 4


def send_command(cmd, **kw):
    write_json(paths.CONTROL, {"cmd": cmd, **kw})


def start_agent():
    """Start via the scheduled task when installed, else directly."""
    from . import install
    if install.task_exists():
        r = subprocess.run(["schtasks", "/run", "/tn", install.TASK], capture_output=True,
                           creationflags=0x08000000)
        if r.returncode == 0:
            return
    subprocess.Popen(paths.self_command("--agent"))
