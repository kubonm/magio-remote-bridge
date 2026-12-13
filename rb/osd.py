"""Small on-screen messages near the bottom of the monitor the mouse pointer is on:
text ('Cursor mode on', 'Listening…') or a volume bar. Runs Tk in its own thread and never
takes focus or clicks."""
import ctypes, queue, threading
from . import mouse

_q = queue.Queue()
_started = False
MAGENTA = "#e20074"
DARK = "#202020"


def _ensure():
    global _started
    if not _started:
        _started = True
        threading.Thread(target=_loop, daemon=True).start()


def show(text, ms=1300, color=MAGENTA):
    _ensure()
    _q.put(("text", text, ms, color))


def volume(percent, muted=False, ms=1500):
    _ensure()
    _q.put(("volume", (percent, muted), ms, DARK))


def hide():
    _ensure()
    _q.put(("text", "", 0, None))


def _monitor_rect(x, y):
    mi = mouse.MONITORINFO(); mi.cbSize = ctypes.sizeof(mouse.MONITORINFO)
    h = mouse._user32.MonitorFromPoint(mouse.wt.POINT(x, y), 2)
    mouse._user32.GetMonitorInfoW(h, ctypes.byref(mi))
    r = mi.rcWork
    return r.left, r.top, r.right, r.bottom


def _monitor_scale(x, y):
    h = mouse._user32.MonitorFromPoint(mouse.wt.POINT(x, y), 2)
    dx, dy = ctypes.c_uint(), ctypes.c_uint()
    try:
        ctypes.windll.shcore.GetDpiForMonitor(ctypes.c_void_p(h), 0, ctypes.byref(dx), ctypes.byref(dy))
        return (dx.value or 96) / 96
    except Exception:
        return 1.0


def _loop():
    try:
        import tkinter as tk
        root = tk.Tk()
    except Exception:
        return
    root.withdraw()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    try:
        root.attributes("-alpha", 0.94)
    except Exception:
        pass
    box = tk.Frame(root)
    box.pack(fill="both", expand=True)
    lbl = tk.Label(box, fg="white")
    lbl.pack(fill="x")
    bar_bg = tk.Frame(box, bg="#505050")
    bar_fg = tk.Frame(bar_bg, bg=MAGENTA)
    state = {"after": None, "styled": False}

    def style_window():
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
        # WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT: no focus, no clicks, no taskbar
        st = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
        ctypes.windll.user32.SetWindowLongW(hwnd, -20, st | 0x08000000 | 0x80 | 0x20)
        # Windows 11 rounded corners
        pref = ctypes.c_int(2)
        try:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), 4)
        except Exception:
            pass

    def present(kind, data, ms, color):
        x, y = mouse.position()
        l, t, r, b = _monitor_rect(x, y)
        s = _monitor_scale(x, y)
        px = lambda v: int(v * s)
        for w in (root, box, lbl):
            w.config(bg=color)
        if kind == "volume":
            pct, muted = data
            icon = "🔇" if muted or pct == 0 else ("🔈" if pct < 34 else "🔉" if pct < 67 else "🔊")
            lbl.config(text=f"{icon}   {pct} %" if not muted else f"{icon}   Muted",
                       font=("Segoe UI Semibold", -px(22)), padx=px(26), pady=px(12), anchor="w")
            bar_bg.pack(fill="x", padx=px(26), pady=(0, px(20)))
            bar_bg.config(height=px(8), width=px(300))
            bar_fg.config(bg="#808080" if muted else MAGENTA)
            bar_fg.place(x=0, y=0, relheight=1, relwidth=max(0.0, min(1.0, pct / 100)))
        else:
            bar_bg.pack_forget()
            lbl.config(text=data, font=("Segoe UI Semibold", -px(20)), padx=px(28), pady=px(14), anchor="center")
        root.update_idletasks()
        w, h = root.winfo_reqwidth(), root.winfo_reqheight()
        root.geometry(f"{w}x{h}+{(l + r - w) // 2}+{b - h - px(64)}")
        root.deiconify()
        if not state["styled"]:
            style_window(); state["styled"] = True
        root.lift()
        if state["after"]:
            root.after_cancel(state["after"])
        state["after"] = root.after(ms, root.withdraw) if ms else None

    def poll():
        try:
            while True:
                kind, data, ms, color = _q.get_nowait()
                if kind == "text" and not data:
                    root.withdraw(); continue
                present(kind, data, ms, color)
        except queue.Empty:
            pass
        except Exception as e:
            from .config import log; log(f'osd: {type(e).__name__}: {e}')
        root.after(30, poll)

    poll()
    root.mainloop()
