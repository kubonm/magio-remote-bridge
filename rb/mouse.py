"""Virtual mouse: move the pointer, click and scroll."""
import ctypes, ctypes.wintypes as wt


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _U)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.MonitorFromPoint.restype = wt.HMONITOR
_user32.MonitorFromPoint.argtypes = [wt.POINT, wt.DWORD]
_user32.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.POINTER(MONITORINFO)]

LDOWN, LUP, RDOWN, RUP, MDOWN, MUP, WHEEL, HWHEEL = 0x2, 0x4, 0x8, 0x10, 0x20, 0x40, 0x800, 0x1000


def _send(flags, data=0):
    inp = INPUT(type=0, u=_U(mi=MOUSEINPUT(0, 0, ctypes.c_uint32(data).value, flags, 0, 0)))
    _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def position():
    p = wt.POINT()
    _user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def monitor_scale(x, y):
    """Monitor height / 1080, so speed feels the same on a laptop and a 4K TV."""
    mi = MONITORINFO(); mi.cbSize = ctypes.sizeof(MONITORINFO)
    h = _user32.MonitorFromPoint(wt.POINT(x, y), 2)
    if h and _user32.GetMonitorInfoW(h, ctypes.byref(mi)):
        return max(0.5, (mi.rcMonitor.bottom - mi.rcMonitor.top) / 1080)
    return 1.0


def move(dx, dy):
    x, y = position()
    _user32.SetCursorPos(int(round(x + dx)), int(round(y + dy)))


def click(button="left"):
    d, u = {"left": (LDOWN, LUP), "right": (RDOWN, RUP), "middle": (MDOWN, MUP)}[button]
    _send(d); _send(u)


def scroll(notches):
    """Positive = up."""
    _send(WHEEL, int(notches * 120))


def hscroll(notches):
    """Positive = right."""
    _send(HWHEEL, int(notches * 120))


DIRS = {"pointerup": (0, -1), "pointerdown": (0, 1), "pointerleft": (-1, 0), "pointerright": (1, 0)}


def speed(held_for, base=1.0):
    """Pixels per 20 ms tick at 1080p: slow start for precision, then accelerate."""
    start, top, accel = 2.0 * base, 26.0 * base, 1.4
    f = min(1.0, max(0.0, held_for - 0.12) / accel)
    return start + (top - start) * f * f
