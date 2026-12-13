"""Setup windows: welcome / install with progress / uninstall with progress."""
import ctypes, os, queue, sys, threading, webbrowser
import tkinter as tk
from tkinter import ttk
from . import APP_NAME, APP_ID, VERSION, WEBSITE, paths, install
from .gui import F, enable_dpi_awareness, light_theme, MAGENTA


class SetupWindow:
    def __init__(self, title):
        enable_dpi_awareness()
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID + ".Setup")
        except Exception:
            pass
        self.root = r = tk.Tk()
        r.title(title)
        try:
            r.iconbitmap(default=paths.ICON_ICO)
        except tk.TclError:
            pass
        dpi = ctypes.windll.user32.GetDpiForSystem() or 96
        r.tk.call("tk", "scaling", dpi / 72)
        from . import theme
        theme.apply(r, not light_theme())
        import tkinter.font as tkfont
        for name in tkfont.names(r):           # theme fonts are in pixels -> points (DPI)
            try:
                f = tkfont.nametofont(name, root=r)
                if int(f.cget("size")) < 0:
                    f.configure(size=max(7, round(-int(f.cget("size")) * 72 / 96)))
            except (tk.TclError, ValueError):
                pass
        self.line = tkfont.nametofont("TkDefaultFont").metrics("linespace")
        theme.apply(r, not light_theme(), self.line)
        r.resizable(False, False)
        self.queue = queue.Queue()

        p = int(self.line * 1.4)
        self.frame = ttk.Frame(r, padding=(p, p, p, p))
        self.frame.pack(fill="both", expand=True)
        head = ttk.Frame(self.frame)
        head.pack(fill="x")
        try:
            from PIL import Image, ImageTk
            sz = int(self.line * 3.2)
            self.logo = ImageTk.PhotoImage(Image.open(paths.ICON_PNG).resize((sz, sz), Image.LANCZOS))
            ttk.Label(head, image=self.logo).pack(side="left", padx=(0, p))
        except Exception:
            pass
        col = ttk.Frame(head)
        col.pack(side="left", fill="x")
        ttk.Label(col, text=APP_NAME, font=F(18, True)).pack(anchor="w")
        ttk.Label(col, text=f"Version {VERSION}", foreground="gray").pack(anchor="w")
        self.body = ttk.Frame(self.frame)
        self.body.pack(fill="both", expand=True, pady=(p, 0))
        self.buttons = ttk.Frame(self.frame)
        self.buttons.pack(side="bottom", fill="x", pady=(p, 0))
        foot = ttk.Frame(self.frame)
        foot.pack(side="bottom", fill="x", pady=(p // 2, 0))
        link = ttk.Label(foot, text="made by kjubounmedia & AI", foreground="gray", cursor="hand2")
        link.pack(side="left")
        link.bind("<Button-1>", lambda e: webbrowser.open(WEBSITE))
        self.width = int(self.line * 30)

    def clear(self):
        for w in (*self.body.winfo_children(), *self.buttons.winfo_children()):
            w.destroy()

    def text(self, t, gray=False, big=False):
        ttk.Label(self.body, text=t, wraplength=self.width, justify="left",
                  foreground="gray" if gray else None, font=F(12, True) if big else None).pack(anchor="w", pady=(0, 6))

    def button(self, t, cmd, accent=False):
        b = ttk.Button(self.buttons, text=t, command=cmd, style="Accent.TButton" if accent else "TButton")
        b.pack(side="right", padx=(8, 0))
        return b

    def center(self):
        r = self.root
        r.update_idletasks()
        w = max(r.winfo_reqwidth(), self.width + int(self.line * 3))
        h = r.winfo_reqheight()
        x = (r.winfo_screenwidth() - w) // 2
        y = (r.winfo_screenheight() - h) // 3
        r.geometry(f"{w}x{h}+{x}+{y}")

    def progress_view(self, title):
        self.clear()
        self.text(title, big=True)
        self.bar = ttk.Progressbar(self.body, mode="determinate", maximum=1000, length=self.width)
        self.bar.pack(fill="x", pady=(8, 6))
        self.status = ttk.Label(self.body, text="", foreground="gray")
        self.status.pack(anchor="w")
        self.center()

    def run_steps(self, steps, done, failed):
        """Run a generator of (fraction, text) in a thread and show its progress."""
        def work():
            try:
                for frac, txt in steps:
                    self.queue.put(("step", frac, txt))
                self.queue.put(("done",))
            except Exception as e:
                self.queue.put(("error", str(e)))
        threading.Thread(target=work, daemon=True).start()

        def poll():
            try:
                while True:
                    m = self.queue.get_nowait()
                    if m[0] == "step":
                        self.bar["value"] = int(m[1] * 1000)
                        self.status.config(text=m[2])
                    elif m[0] == "done":
                        done(); return
                    else:
                        failed(m[1]); return
            except queue.Empty:
                pass
            self.root.after(40, poll)
        poll()

    def error_view(self, msg):
        self.clear()
        self.text("Something went wrong", big=True)
        self.text(msg, gray=True)
        self.button("Close", self.root.destroy, accent=True)
        self.center()


# ---------------------------------------------------------------------------- welcome
def run_welcome():
    """Shown when the exe is started from a download folder (not installed)."""
    w = SetupWindow(f"{APP_NAME} Setup")
    old = install.installed_version() if install.is_installed() else None

    def welcome():
        w.clear()
        if old:
            w.text(f"Version {old} is installed on this PC.", big=True)
            w.text(f"Click “Update” to replace it with version {VERSION}. Your settings are kept.")
        else:
            w.text("Control this PC with a TV remote.", big=True)
            w.text("Browse the web, control YouTube and other players, move the mouse pointer and "
                   "type with your voice – from the sofa.")
            w.text("Installing copies the app to Program Files, adds it to the Start menu and starts it "
                   "automatically when you sign in.", gray=True)
        w.button("Cancel", w.root.destroy)
        w.button("Run without installing", run_portable)
        w.button("Update" if old else "Install", start, accent=True)
        w.center()

    def run_portable():
        import subprocess
        w.root.destroy()
        subprocess.Popen(paths.self_command("--settings"))

    def start():
        exe = sys.executable
        if install.needs_local_copy():
            w.progress_view("Preparing…")
            def steps():
                holder["exe"] = install.local_copy(progress=lambda f: w.queue.put(("step", f, "Copying to this PC…")))
                yield 1.0, ""
            holder = {}
            w.run_steps(steps(), lambda: ask_admin(holder["exe"]), w.error_view)
        else:
            ask_admin(exe)

    def ask_admin(exe):
        w.progress_view("Waiting for permission…")
        w.status.config(text="Windows asks whether the app may make changes – click “Yes”.")
        w.bar.config(mode="indeterminate"); w.bar.start(12)
        w.root.update()
        ok = install.elevate(exe, "--install", install.user_sid())
        if ok:
            w.root.destroy()          # the elevated installer shows its own progress
        else:
            w.clear()
            w.text("Installation was cancelled.", big=True)
            w.text("Administrator permission is needed to install into Program Files. "
                   "You can still run the app without installing it.", gray=True)
            w.button("Close", w.root.destroy)
            w.button("Run without installing", run_portable)
            w.button("Try again", start, accent=True)
            w.center()

    welcome()
    w.root.mainloop()


# ---------------------------------------------------------------------------- install
def run_install(sid=None):
    if not install.is_admin():
        install.elevate(sys.executable, "--install", sid or install.user_sid())
        return
    w = SetupWindow(f"{APP_NAME} Setup")
    w.root.attributes("-topmost", True)
    w.root.after(800, lambda: w.root.attributes("-topmost", False))

    def done():
        w.clear()
        w.text("✓  Installed", big=True)
        w.text(f"{APP_NAME} is running in the background (look for its icon next to the clock) "
               "and starts automatically when you sign in.")
        w.text("Open the settings to choose your remote and set up its buttons. You can find "
               f"“{APP_NAME}” in the Start menu any time.", gray=True)
        w.button("Close", w.root.destroy)
        w.button("Open settings", open_settings, accent=True)
        w.center()

    def open_settings():
        install.launch_as_user(install.INSTALLED_EXE)
        w.root.destroy()

    w.progress_view("Installing…")
    w.run_steps(install.install_steps(sid), done, w.error_view)
    w.root.mainloop()


# ---------------------------------------------------------------------------- uninstall
def run_uninstall():
    if not install.is_admin():
        install.elevate(sys.executable, "--uninstall")
        return
    w = SetupWindow(f"Uninstall {APP_NAME}")

    def confirm():
        w.clear()
        w.text(f"Remove {APP_NAME} from this PC?", big=True)
        w.text("The remote will stop controlling this PC. Your button settings are kept, so they "
               "are back if you install the app again.", gray=True)
        w.button("Cancel", w.root.destroy)
        w.button("Uninstall", go, accent=True)
        w.center()

    def go():
        w.progress_view("Removing…")
        w.run_steps(install.uninstall_steps(), done, w.error_view)

    def done():
        w.clear()
        w.text("✓  Removed", big=True)
        w.text(f"{APP_NAME} has been removed. Your settings are in "
               f"{paths.DATA} – delete that folder to remove them too.", gray=True)
        w.button("Close", w.root.destroy, accent=True)
        w.center()

    confirm()
    w.root.mainloop()
