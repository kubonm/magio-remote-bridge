"""File locations. Program files are read-only; user data lives in %APPDATA%."""
import os, sys
from . import APP_NAME

DATA = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_NAME)
os.makedirs(DATA, exist_ok=True)

CONFIG = os.path.join(DATA, "config.json")
LOG = os.path.join(DATA, "agent.log")
STATUS = os.path.join(DATA, "status.json")        # agent -> GUI, heartbeat every second
CONTROL = os.path.join(DATA, "control.json")      # GUI -> agent commands
LAST = os.path.join(DATA, "last_button.json")     # agent -> GUI, last pressed button
GUI_FOCUS = os.path.join(DATA, "gui_focus.json")  # GUI -> agent, "settings window is in front"
VOICE_WAV = os.path.join(DATA, "last_voice.wav")

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")   # also inside the frozen exe
ICON_ICO = os.path.join(ASSETS, "app.ico")
ICON_PNG = os.path.join(ASSETS, "app.png")
ICON_INACTIVE_PNG = os.path.join(ASSETS, "app_inactive.png")


_mutexes = []


def single_instance(name):
    """True if this is the only process holding the named mutex (kept for the process lifetime)."""
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = ctypes.c_void_p
    h = k.CreateMutexW(None, False, "Local\\" + name)
    already = ctypes.get_last_error() == 183
    if already or not h:
        if h:
            k.CloseHandle(ctypes.c_void_p(h))
        return False
    _mutexes.append(h)
    return True


def self_command(*args):
    """Command line that starts this app again (frozen exe or python + main.py)."""
    if getattr(sys, "frozen", False):
        return [sys.executable, *args]
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        w = exe[:-10] + "pythonw.exe"
        if os.path.exists(w):
            exe = w
    main = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")
    return [exe, main, *args]
