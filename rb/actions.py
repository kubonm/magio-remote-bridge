"""Action strings -> things that happen.

Syntax (one action, or several joined with ' ; '):
  Ctrl+Shift+T, F5, Up, A, 5        key or key combination
  MediaPlayPause, VolumeUp, ...     named keys (see NAMED_VK)
  https://...  /  url:...           open a web page
  "C:\\path\\app.exe" --args / run:  start a program / command
  Sleep, Lock, MonitorOff           system actions
  Voice                             voice typing at the caret
  voice:https://...{q}              voice -> fill {q} in a template, type it, press Enter
  Refocus                           Chrome/Edge: move focus from address bar back to the page
  request:{"method": "POST", "url": ...}   web request (REST API, webhook)
  ha:light.toggle light.kitchen     Home Assistant service call
"""
import ctypes, ctypes.wintypes as wt, os, subprocess, threading, time, webbrowser
from urllib.parse import quote_plus
from .config import log
from . import mouse, webreq

# ---------------------------------------------------------------- keyboard
NAMED_VK = {
    "UP": 0x26, "DOWN": 0x28, "LEFT": 0x25, "RIGHT": 0x27, "ENTER": 0x0D, "TAB": 0x09,
    "ESC": 0x1B, "SPACE": 0x20, "BACKSPACE": 0x08, "DELETE": 0x2E, "INSERT": 0x2D,
    "HOME": 0x24, "END": 0x23, "PAGEUP": 0x21, "PAGEDOWN": 0x22, "APPS": 0x5D,
    "SHIFT": 0x10, "CTRL": 0x11, "ALT": 0x12, "WIN": 0x5B,
    "MEDIAPLAYPAUSE": 0xB3, "MEDIANEXT": 0xB0, "MEDIAPREV": 0xB1, "MEDIASTOP": 0xB2,
    "VOLUMEUP": 0xAF, "VOLUMEDOWN": 0xAE, "VOLUMEMUTE": 0xAD,
    "BROWSERBACK": 0xA6, "BROWSERFORWARD": 0xA7, "BROWSERREFRESH": 0xA8, "BROWSERHOME": 0xAC,
    "BROWSERSEARCH": 0xAA,
    "/": 0xBF, ",": 0xBC, ".": 0xBE, "-": 0xBD, "=": 0xBB, ";": 0xBA, "[": 0xDB, "]": 0xDD,
    "'": 0xDE, "\\": 0xDC, "`": 0xC0,
    **{f"F{i}": 0x6F + i for i in range(1, 25)},
    **{f"NUM{i}": 0x60 + i for i in range(10)},
}
EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B, 0x5D}


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _U)]


_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.VkKeyScanW.restype = ctypes.c_short


def _send(vk, up):
    flags = (2 if up else 0) | (1 if vk in EXTENDED else 0)
    scan = _user32.MapVirtualKeyW(vk, 0)
    inp = INPUT(type=1, u=_U(ki=KEYBDINPUT(vk, scan, flags, 0, 0)))
    _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def tap_vk(vk):
    _send(vk, False); _send(vk, True)


_user32.VkKeyScanExW.restype = ctypes.c_short
_user32.GetKeyboardLayout.restype = ctypes.c_void_p
_user32.VkKeyScanExW.argtypes = [wt.WCHAR, ctypes.c_void_p]


def _foreground_layout():
    tid = _user32.GetWindowThreadProcessId(_user32.GetForegroundWindow(), None)
    return _user32.GetKeyboardLayout(tid)


def _char_vks(ch, layout):
    """Keys that produce character ch on the given keyboard layout (e.g. '1' is Shift+1 on Czech/Slovak/French layouts)."""
    if ch.isalpha() and ch.isascii():
        return [ord(ch.upper())]                    # letters: plain key, used as shortcuts
    r = _user32.VkKeyScanExW(ch, layout)
    if r == -1:
        if ch.isdigit():
            return [0x60 + int(ch)]                 # numpad digit as fallback
        raise ValueError(f"unknown key: {ch}")
    mods = [vk for bit, vk in ((0x100, 0x10), (0x200, 0x11), (0x400, 0x12)) if r & bit]
    return mods + [r & 0xFF]


def parse_keys(spec, layout=None):
    """'Shift+Tab' -> [0x10, 0x09]. Single characters follow the active keyboard layout.
    Raises ValueError on unknown key."""
    if layout is None:
        layout = _foreground_layout()
    vks = []
    parts = ["+"] if spec.strip() == "+" else spec.split("+")
    for part in parts:
        p = part.strip()
        if not p:
            continue
        up = p.upper()
        if up in NAMED_VK and len(p) > 1:
            vks.append(NAMED_VK[up])
        elif len(p) == 1:
            for v in _char_vks(p, layout):
                if v not in vks:
                    vks.append(v)
        else:
            raise ValueError(f"unknown key: {p}")
    return vks


def type_text(text):
    """Type any Unicode text (accents included) at the caret."""
    for ch in text:
        for up in (False, True):
            inp = INPUT(type=1, u=_U(ki=KEYBDINPUT(0, ord(ch), 0x0004 | (2 if up else 0), 0, 0)))
            _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        time.sleep(0.004)


# ---------------------------------------------------------------- system
last_resume = 0.0          # set by the agent when it notices the PC woke up
VOICE_HOOK = None          # set by the agent: callable() -> recognised text or None
VOICE_ENTER = True


def _sleep():
    if time.time() - last_resume < 15:
        log("sleep ignored: just woke up")
        return
    time.sleep(1.0)
    ctypes.windll.powrprof.SetSuspendState(False, False, False)


def _lock():
    ctypes.windll.user32.LockWorkStation()


def _monitor_off():
    ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)


def _foreground_class():
    buf = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(_user32.GetForegroundWindow(), buf, 256)
    return buf.value


def _refocus():
    time.sleep(0.25)
    if _foreground_class() != "Chrome_WidgetWin_1":
        return
    for _ in range(2):
        tap_vk(0x1B); time.sleep(0.08)


def _voice():
    if VOICE_HOOK is None:
        log("voice: not available"); return
    text = VOICE_HOOK()
    if text:
        type_text(text)
        if VOICE_ENTER:
            time.sleep(0.05); tap_vk(0x0D)


def _voice_template(template):
    if VOICE_HOOK is None:
        return
    text = VOICE_HOOK()
    if not text:
        tap_vk(0x1B); return
    q = quote_plus(text) if "://" in template or template.startswith("www.") else text
    type_text(template.replace("{q}", q))
    time.sleep(0.05); tap_vk(0x0D)


CURSOR_HOOK = None         # set by the agent: callable(on: bool|None) toggles cursor mode


def _cursor_mode(state=None):
    if CURSOR_HOOK:
        CURSOR_HOOK(state)


def _double_click():
    mouse.click(); time.sleep(0.05); mouse.click()


SPECIAL = {"sleep": _sleep, "lock": _lock, "monitoroff": _monitor_off,
           "voice": _voice, "refocus": _refocus,
           "cursormode": lambda: _cursor_mode(None),
           "cursoron": lambda: _cursor_mode(True), "cursoroff": lambda: _cursor_mode(False),
           "leftclick": lambda: mouse.click("left"), "rightclick": lambda: mouse.click("right"),
           "middleclick": lambda: mouse.click("middle"), "doubleclick": _double_click,
           "scrollup": lambda: mouse.scroll(1), "scrolldown": lambda: mouse.scroll(-1),
           "scrollleft": lambda: mouse.hscroll(-1), "scrollright": lambda: mouse.hscroll(1),
           **{k: (lambda d=d: mouse.move(d[0] * 20, d[1] * 20)) for k, d in mouse.DIRS.items()}}

# special actions that need their own thread (they block)
BLOCKING = {"sleep", "voice", "refocus"}

# ---------------------------------------------------------------- parsing / running
CHAIN = " ; "


def split_chain(action):
    return [p.strip() for p in (action or "").split(CHAIN) if p.strip()]


def classify(action):
    a = (action or "").strip()
    if not a:
        return "", ""
    low = a.lower()
    if low in SPECIAL:
        return "special", low
    if low.startswith("request:"):
        return "request", a[8:].strip()
    if low.startswith("ha:"):
        return "ha", a[3:].strip()
    if low.startswith("voice:"):
        return "voicetpl", a[6:].strip()
    if low.startswith("url:"):
        return "url", a[4:].strip()
    if low.startswith("run:"):
        return "run", a[4:].strip()
    if low.startswith(("http://", "https://", "www.")):
        return "url", a
    if a.startswith('"') or "\\" in a and len(a) > 1 or ".exe" in low or (len(a) > 2 and a[1] == ":"):
        return "run", a
    return "keys", a


def validate(action):
    """Error text or None."""
    for part in split_chain(action):
        kind, val = classify(part)
        if kind == "keys":
            try:
                parse_keys(val)
            except ValueError as e:
                return str(e)
        elif kind in ("request", "ha"):
            try:
                webreq.parse_request(val) if kind == "request" else webreq.parse_ha(val)
            except ValueError as e:
                return str(e)
    return None


def _run_cmd(cmd):
    try:
        subprocess.Popen(cmd, cwd=os.path.expanduser("~"))
    except OSError:
        subprocess.Popen(cmd, shell=True, cwd=os.path.expanduser("~"))


def _web(kind, a):
    t0 = time.time()
    try:
        code, text = webreq.run_request(a) if kind == "request" else webreq.run_ha(a)
    except ValueError as e:
        code, text = None, str(e)
    except Exception as e:
        code, text = None, f"cannot connect: {getattr(e, 'reason', e)}"
    ms = round((time.time() - t0) * 1000)
    if code is not None and 200 <= code < 300:
        log(f"  {kind}: OK {code} in {ms} ms")
        return
    msg = f"failed ({code})" if code else text
    log(f"  {kind}: {msg} after {ms} ms" + (f" - {text.strip()[:300]}" if code else ""))
    if OSD_HOOK:
        try:
            OSD_HOOK(("Home Assistant: " if kind == "ha" else "Web request: ") + msg)
        except Exception:
            pass


def _run_one(action):
    kind, a = classify(action)
    if not kind:
        return
    try:
        if kind == "special":
            SPECIAL[a]()
        elif kind == "voicetpl":
            _voice_template(a)
        elif kind in ("request", "ha"):
            _web(kind, a)
        elif kind == "url":
            webbrowser.open(a if "://" in a else "https://" + a)
        elif kind == "run":
            _run_cmd(a)
        else:
            vks = parse_keys(a)
            for v in vks:
                _send(v, False)
            for v in reversed(vks):
                _send(v, True)
    except Exception as e:
        log(f"action '{a}' failed: {e}")


# ---------------------------------------------------------------- on-screen labels
OSD_HOOK = None            # set by the agent: callable(text)

# Shown on screen when the action runs. Left out on purpose: navigation (arrows, Tab, Enter,
# Esc), seeking (J/L), play/pause and clicks - they happen often and the effect is visible anyway.
LABELS = {
    "f": "⛶   Full screen", "f11": "⛶   Full screen",
    "c": "Subtitles", "m": "Mute / unmute video",
    "shift+n": "⏭   Next video", "shift+p": "⏮   Previous video",
    "medianext": "⏭   Next", "mediaprev": "⏮   Previous", "mediastop": "⏹   Stop",
    "shift+.": "Faster", "shift+,": "Slower",
    "browserback": "←   Back", "browserforward": "→   Forward",
    "browserrefresh": "⟳   Reload", "f5": "⟳   Reload", "browserhome": "Home page",
    "ctrl+t": "New tab", "ctrl+w": "Close tab", "ctrl+tab": "Next tab", "ctrl+shift+tab": "Previous tab",
    "alt+tab": "Switch window", "alt+f4": "Close window", "win+d": "Show desktop", "win": "Start",
    "sleep": "Going to sleep…", "lock": "Locking…",
}


def label_for(action):
    parts = split_chain(action)
    if len(parts) != 1:
        return None
    a = parts[0]
    kind, val = classify(a)
    if kind == "url":
        host = val.split("://", 1)[-1].split("/", 1)[0]
        return "Opening " + (host[4:] if host.startswith("www.") else host)
    if kind == "run":
        exe = val.strip()
        exe = exe[1:exe.index('"', 1)] if exe.startswith('"') and '"' in exe[1:] else exe.split()[0]
        name = os.path.splitext(os.path.basename(exe))[0]
        return "Starting " + name[:1].upper() + name[1:]
    return LABELS.get(a.replace(" ", "").lower())


def run(action):
    parts = split_chain(action)
    if not parts:
        return
    if OSD_HOOK:
        lbl = label_for(action)
        if lbl:
            try:
                OSD_HOOK(lbl)
            except Exception:
                pass
    if len(parts) == 1:
        kind, val = classify(parts[0])
        if kind not in ("voicetpl", "request", "ha") and not (kind == "special" and val in BLOCKING):
            _run_one(parts[0]); return

    def seq():
        for i, p in enumerate(parts):
            if i:
                time.sleep(0.12)
            _run_one(p)
    threading.Thread(target=seq, daemon=True).start()


def uses_voice(action):
    return any(classify(p)[0] in ("voicetpl",) or p.strip().lower() == "voice" for p in split_chain(action))


# ---------------------------------------------------------------- catalogue for the GUI
CATALOG = {
    "Navigation": [
        ("Up", "Arrow up"), ("Down", "Arrow down"), ("Left", "Arrow left"), ("Right", "Arrow right"),
        ("Enter", "Enter / confirm"), ("Esc", "Escape / close"), ("Space", "Space"),
        ("Tab", "Next link or control"), ("Shift+Tab", "Previous link or control"),
        ("PageUp", "Page up"), ("PageDown", "Page down"), ("Home", "Top of page"), ("End", "End of page"),
        ("Backspace", "Backspace"), ("Alt+Tab", "Switch window"), ("Apps", "Context menu"),
    ],
    "Media": [
        ("MediaPlayPause", "Play / Pause"), ("MediaNext", "Next track"), ("MediaPrev", "Previous track"),
        ("MediaStop", "Stop"), ("VolumeUp", "Volume up"), ("VolumeDown", "Volume down"),
        ("VolumeMute", "Mute"),
    ],
    "Browser": [
        ("BrowserBack", "Back"), ("BrowserForward", "Forward"), ("BrowserRefresh", "Reload"),
        ("BrowserHome", "Home page"), ("Ctrl+T", "New tab"), ("Ctrl+W", "Close tab"),
        ("Ctrl+Tab", "Next tab"), ("Ctrl+Shift+Tab", "Previous tab"), ("F11", "Full screen"),
        ("Ctrl+L", "Focus address bar"), ("Refocus", "Return focus from address bar to the page"),
    ],
    "YouTube": [
        ("K", "Play / Pause"), ("J", "Back 10 s"), ("L", "Forward 10 s"), ("F", "Full screen"),
        ("C", "Subtitles"), ("M", "Mute"), ("Shift+N", "Next video"), ("Shift+P", "Previous video"),
        ("/", "Focus search"), ("Shift+.", "Faster"), ("Shift+,", "Slower"),
        ("https://www.youtube.com", "Open YouTube"),
    ],
    "Cursor": [
        ("CursorMode", "Toggle cursor mode (arrows move the mouse)"),
        ("PointerUp", "Move pointer up"), ("PointerDown", "Move pointer down"),
        ("PointerLeft", "Move pointer left"), ("PointerRight", "Move pointer right"),
        ("LeftClick", "Left click"), ("RightClick", "Right click"), ("DoubleClick", "Double click"),
        ("MiddleClick", "Middle click"), ("ScrollUp", "Scroll up"), ("ScrollDown", "Scroll down"),
        ("ScrollLeft", "Scroll left"), ("ScrollRight", "Scroll right"),
    ],
    "System": [
        ("Sleep", "Put the PC to sleep"), ("Lock", "Lock the PC"), ("MonitorOff", "Turn the display off"),
        ("Win", "Start menu"), ("Win+D", "Show desktop"), ("Alt+F4", "Close window"),
    ],
    "Voice": [
        ("Voice", "Voice typing at the caret"),
        ("Ctrl+L ; voice:https://www.youtube.com/results?search_query={q}", "Voice search on YouTube"),
        ("Ctrl+L ; voice:https://www.google.com/search?q={q}", "Voice search on Google"),
    ],
}

DESCRIPTIONS = {v: d for items in CATALOG.values() for v, d in items}


def describe(action):
    a = (action or "").strip()
    if not a:
        return ""
    if a in DESCRIPTIONS:
        return DESCRIPTIONS[a]
    kind, val = classify(a) if CHAIN not in a else ("chain", a)
    if kind == "url":
        return f"Open {val}"
    if kind == "run":
        return f"Run {val}"
    if kind == "request":
        try:
            r = webreq.parse_request(val)
            return f"{r['method']} {r['url'].split('://', 1)[-1]}"
        except ValueError:
            return "Web request"
    if kind == "ha":
        return f"Home Assistant: {val}"
    if kind == "chain":
        return " → ".join(describe(p) or p for p in split_chain(a))
    if kind == "keys":
        return f"Key {val}"
    return a
