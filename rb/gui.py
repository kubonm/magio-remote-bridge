"""Settings window."""
import ctypes, json, os, subprocess, sys, threading, time, webbrowser
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox
from . import APP_NAME, APP_ID, VERSION, WEBSITE, paths, actions, devices, agent, install, webreq, theme, layouts
from .config import load, save, mtime, new_button, read_json, write_json
from .usages import ASSISTANT_ID, windows_handles, parse_id, find
from .helptext import HELP

TITLE = f"{APP_NAME} – Settings"
MAGENTA = "#e20074"

LANGUAGES = [
    ("en-US", "English (US)"), ("en-GB", "English (UK)"), ("sk-SK", "Slovak"), ("cs-CZ", "Czech"),
    ("de-DE", "German"), ("hu-HU", "Hungarian"), ("pl-PL", "Polish"), ("fr-FR", "French"),
    ("es-ES", "Spanish"), ("it-IT", "Italian"), ("uk-UA", "Ukrainian"), ("ru-RU", "Russian"),
]


def light_theme():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 1
    except OSError:
        return True


# ====================================================================== suggestions
class Suggest:
    """Drop-down suggestions under an entry that narrow down while typing.

    source() -> [(value, label)]; every typed word must appear in the value or the label.
    Down / Up choose, Enter or Tab or a click accepts, Escape closes."""

    def __init__(self, entry, source, var, rows=9):
        self.entry, self.source, self.var, self.rows = entry, source, var, rows
        self.pop = None
        self.items = []
        entry.bind("<KeyRelease>", self.on_key, add="+")
        entry.bind("<Down>", lambda e: self.move(1))
        entry.bind("<Up>", lambda e: self.move(-1))
        entry.bind("<Return>", self.accept, add="+")
        entry.bind("<Tab>", self.accept, add="+")
        entry.bind("<Escape>", lambda e: self.hide() if self.pop else None, add="+")
        entry.bind("<FocusOut>", lambda e: entry.after(200, self.hide_if_unfocused), add="+")
        entry.bind("<Button-1>", lambda e: entry.after(10, self.show), add="+")
        entry.bind("<Destroy>", lambda e: self.hide(), add="+")

    def matches(self):
        q = self.var.get().lower().split()
        out = []
        for value, label in self.source():
            hay = (value + " " + label).lower()
            if all(w in hay for w in q):
                out.append((value, label))
        typed = self.var.get().lower().strip()
        out.sort(key=lambda it: not it[0].lower().startswith(typed))     # stable: keeps source order
        return out[:300]

    def on_key(self, e):
        if e.keysym in ("Down", "Up", "Return", "Tab", "Escape", "Shift_L", "Shift_R",
                        "Control_L", "Control_R", "Alt_L", "Alt_R"):
            return
        self.show()

    def show(self):
        try:
            if not self.entry.winfo_exists():
                return
        except tk.TclError:
            return
        self.items = self.matches()
        if not self.items or (len(self.items) == 1 and self.items[0][0] == self.var.get()):
            self.hide(); return
        e = self.entry
        if self.pop is None:
            c = theme.current
            self.pop = tk.Toplevel(e)
            self.pop.overrideredirect(True)
            self.pop.attributes("-topmost", True)
            self.lb = tk.Listbox(self.pop, activestyle="none", exportselection=False, borderwidth=0,
                                 highlightthickness=1, highlightbackground=c["border_hi"],
                                 background=c["surface"], foreground=c["fg"], font=F(10),
                                 selectbackground=MAGENTA, selectforeground="white")
            self.lb.pack(fill="both", expand=True)
            self.lb.bind("<ButtonRelease-1>", self.accept)
            self.lb.bind("<Motion>", lambda ev: (self.lb.selection_clear(0, "end"),
                                                self.lb.selection_set(self.lb.nearest(ev.y))))
        self.lb.delete(0, "end")
        for v, label in self.items:
            self.lb.insert("end", f"{v}   –  {label}" if label and label != v else v)
        self.lb.configure(height=min(self.rows, len(self.items)))
        self.pop.update_idletasks()
        width = max(e.winfo_width(), self.lb.winfo_reqwidth())
        self.pop.geometry(f"{width}x{self.lb.winfo_reqheight()}+{e.winfo_rootx()}+{e.winfo_rooty() + e.winfo_height()}")

    def move(self, d):
        if self.pop is None:
            self.show()
            if self.pop is not None:
                self.lb.selection_set(0)
            return "break"
        cur = self.lb.curselection()
        i = (cur[0] + d) if cur else (0 if d > 0 else len(self.items) - 1)
        i = max(0, min(len(self.items) - 1, i))
        self.lb.selection_clear(0, "end"); self.lb.selection_set(i); self.lb.see(i)
        return "break"

    def accept(self, e=None):
        if self.pop is None:
            return None
        cur = self.lb.curselection()
        if cur:
            self.var.set(self.items[cur[0]][0])
            self.entry.icursor("end")
        self.hide()
        self.entry.focus_set()
        return "break" if cur else None

    def hide_if_unfocused(self):
        try:
            f = self.entry.focus_get()
        except (KeyError, tk.TclError):
            f = None
        if f is not self.entry and f is not getattr(self, "lb", None):
            self.hide()

    def hide(self):
        if self.pop is not None:
            try:
                self.pop.destroy()
            except tk.TclError:
                pass
            self.pop = None


# ====================================================================== action picker
class ActionPicker(tk.Toplevel):
    """Modal dialog to choose an action. self.result = action string or None (cancel)."""

    KINDS = ["Nothing", "Keyboard shortcut", "Website", "Program", *actions.CATALOG.keys(),
             "Home Assistant", "Web request"]

    def __init__(self, master, current="", title="Choose an action"):
        super().__init__(master)
        self.title(title)
        self.transient(master.winfo_toplevel())
        self.resizable(True, True)
        self.result = None
        self.combo = []
        pad = dict(padx=10, pady=6)

        bottom = ttk.Frame(self)
        bottom.pack(side="bottom", fill="x", **pad)
        ttk.Button(bottom, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(bottom, text="OK", style="Accent.TButton", command=self.ok).pack(side="right", padx=8)
        self.preview = ttk.Label(bottom, text="", foreground="gray")
        self.preview.pack(side="left")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, **pad)
        leftcol = ttk.Frame(body)
        leftcol.pack(side="left", fill="y")
        self.search = tk.StringVar()
        se = ttk.Entry(leftcol, textvariable=self.search, width=18)
        se.pack(fill="x", pady=(0, 8))
        self.search_hint = ttk.Label(leftcol, text="Search all actions…", foreground="gray")
        self.search_hint.place(in_=se, x=8, rely=0.5, anchor="w")
        self.search_hint.bind("<Button-1>", lambda e: se.focus_set())
        self.search.trace_add("write", lambda *a: self.on_search())
        self.kinds = tk.Listbox(leftcol, exportselection=False, activestyle="none", width=18,
                                highlightthickness=0, borderwidth=0, font=F(11),
                                selectbackground=MAGENTA, selectforeground="white")
        try:
            self.kinds.config(bg=ttk.Style().lookup("TFrame", "background"),
                              fg=ttk.Style().lookup("TLabel", "foreground"))
        except tk.TclError:
            pass
        for k in self.KINDS:
            self.kinds.insert("end", "  " + k + "  ")
        self.kinds.config(height=len(self.KINDS))
        self.kinds.pack(side="top", fill="y", expand=True)
        self.kinds.bind("<<ListboxSelect>>", lambda e: (self.search.get() and self.search.set(""), self.show_kind()))
        self.right = ttk.Frame(body)
        self.right.pack(side="left", fill="both", expand=True, padx=(12, 0))

        self.value = tk.StringVar(value=current)
        self.value.trace_add("write", lambda *a: self.update_preview())
        kind = self.kind_of(current)
        i = self.KINDS.index(kind)
        self.kinds.selection_set(i)
        self.show_kind()
        self.update_preview()
        self.bind("<Escape>", lambda e: self.destroy())
        place_dialog(self, master, 0.6, 0.7)
        self.grab_set()

    def on_search(self):
        q = self.search.get().lower().split()
        if q:
            self.search_hint.place_forget()
        else:
            self.search_hint.place(in_=self.search_hint.master.winfo_children()[0], x=8, rely=0.5, anchor="w")
            sel = self.kinds.curselection()
            if not sel:
                self.kinds.selection_set(0)
            self.show_kind()
            return
        self.kinds.selection_clear(0, "end")
        for w in self.right.winfo_children():
            w.destroy()
        found = [(cat, v, d) for cat, items in actions.CATALOG.items() for v, d in items
                 if all(w in f"{cat} {v} {d}".lower() for w in q)]
        extra = [("Home Assistant", "Home Assistant", "Call a Home Assistant service (lights, scenes, scripts…)"),
                 ("Web request", "Web request", "Send an HTTP request to any URL / API / webhook"),
                 ("Website", "Website", "Open a web page"), ("Program", "Program", "Start a program"),
                 ("Keyboard shortcut", "Keyboard shortcut", "Record any key or key combination")]
        found += [x for x in extra if all(w in f"{x[0]} {x[2]} light lamp api http url key".lower() for w in q)]
        if not found:
            ttk.Label(self.right, text="Nothing found.", foreground="gray").pack(anchor="w")
            return
        tv = ttk.Treeview(self.right, columns=("d", "c"), show="tree", selectmode="browse")
        tv.column("#0", width=10, stretch=False)
        tv.column("d", width=320)
        tv.column("c", width=120, stretch=False)
        tv.pack(fill="both", expand=True)
        for i, (cat, v, d) in enumerate(found):
            tv.insert("", "end", iid=str(i), values=(d, cat))

        def pick(e=None, go=False):
            if not tv.selection():
                return
            cat, v, d = found[int(tv.selection()[0])]
            if cat == v:                       # a whole kind: open its page
                self.search.set("")
                self.kinds.selection_clear(0, "end")
                self.kinds.selection_set(self.KINDS.index(cat))
                self.show_kind()
            else:
                self.value.set(v)
                if go:
                    self.ok()
        tv.bind("<<TreeviewSelect>>", lambda e: pick())
        tv.bind("<Double-1>", lambda e: pick(go=True))

    def kind_of(self, a):
        a = (a or "").strip()
        if not a:
            return "Nothing"
        for cat, items in actions.CATALOG.items():
            if any(v == a for v, _ in items):
                return cat
        kind, _ = actions.classify(a) if actions.CHAIN not in a else ("chain", a)
        return {"url": "Website", "run": "Program", "ha": "Home Assistant",
                "request": "Web request"}.get(kind, "Keyboard shortcut")

    def show_kind(self):
        for w in self.right.winfo_children():
            w.destroy()
        sel = self.kinds.curselection()
        kind = self.KINDS[sel[0]] if sel else "Nothing"
        r = self.right
        if kind == "Nothing":
            ttk.Label(r, text="The button does nothing.", wraplength=360).pack(anchor="w")
            self.value.set("")
        elif kind == "Keyboard shortcut":
            ttk.Label(r, text="Click the box and press the keys (e.g. Ctrl+Shift+T),\n"
                              "or type the combination by hand.").pack(anchor="w")
            e = ttk.Entry(r, textvariable=self.value, font=F(14))
            e.pack(fill="x", pady=10)
            self.capture = tk.BooleanVar(value=True)
            ttk.Checkbutton(r, text="Record keys pressed in the box", variable=self.capture).pack(anchor="w")
            e.bind("<KeyPress>", self.on_key)
            e.focus_set()
            ttk.Label(r, text="Names: Enter, Esc, Tab, Space, Up, Down, Left, Right, PageUp, PageDown,\n"
                              "Home, End, F1–F24, Win, Apps, MediaPlayPause, VolumeUp, …\n"
                              "Several steps: separate with  ;  (e.g. Ctrl+L ; Voice)",
                      foreground="gray").pack(anchor="w", pady=(10, 0))
        elif kind == "Website":
            ttk.Label(r, text="Web address to open in your default browser:").pack(anchor="w")
            if not actions.classify(self.value.get())[0] == "url":
                self.value.set("https://")
            e = ttk.Entry(r, textvariable=self.value)
            e.pack(fill="x", pady=10); e.focus_set(); e.icursor("end")
        elif kind == "Program":
            ttk.Label(r, text="Program to start, with arguments if needed:").pack(anchor="w")
            if actions.classify(self.value.get())[0] != "run":
                self.value.set("")
            row = ttk.Frame(r); row.pack(fill="x", pady=10)
            ttk.Entry(row, textvariable=self.value).pack(side="left", fill="x", expand=True)
            ttk.Button(row, text="Browse…", command=self.browse).pack(side="left", padx=(8, 0))
            ttk.Label(r, text='Example: "C:\\Program Files\\App\\app.exe" --option', foreground="gray").pack(anchor="w")
        elif kind == "Home Assistant":
            self.build_ha(r)
        elif kind == "Web request":
            self.build_request(r)
        else:
            items = actions.CATALOG[kind]
            tv = ttk.Treeview(r, columns=("d",), show="tree", selectmode="browse")
            tv.column("#0", width=10, stretch=False)
            tv.column("d", width=320)
            sb = ttk.Scrollbar(r, orient="vertical", command=tv.yview)
            tv.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
            tv.pack(fill="both", expand=True)
            for v, d in items:
                iid = tv.insert("", "end", values=(d,), iid=v)
                if v == self.value.get():
                    tv.selection_set(iid); tv.see(iid)
            tv.bind("<<TreeviewSelect>>", lambda e: self.value.set(tv.selection()[0] if tv.selection() else ""))
            tv.bind("<Double-1>", lambda e: self.ok())
            if not tv.selection():
                self.value.set("")
            tv.focus_set()

    # ---------------------------------------------------------- Home Assistant
    HA_COMMON = ["light.toggle", "light.turn_on", "light.turn_off", "switch.toggle", "scene.turn_on",
                 "script.turn_on", "automation.trigger", "media_player.media_play_pause",
                 "media_player.volume_up", "media_player.volume_down", "cover.toggle", "fan.toggle"]

    def build_ha(self, r):
        if not (webreq.HA.get("url") and webreq.HA.get("token")):
            ttk.Label(r, text="Set the Home Assistant address and token first:\n"
                              "Options tab → Home Assistant.", wraplength=420).pack(anchor="w")
        svc, ent, extra = "light.toggle", "", ""
        kind, val = actions.classify(self.value.get())
        if kind == "ha":
            try:
                d, s, data = webreq.parse_ha(val)
                svc = f"{d}.{s}"
                data = dict(data)
                ent = str(data.pop("entity_id", ""))
                extra = json.dumps(data, ensure_ascii=False) if data else ""
            except ValueError:
                pass
        self.ha_svc, self.ha_ent, self.ha_extra = tk.StringVar(value=svc), tk.StringVar(value=ent), tk.StringVar(value=extra)
        g = ttk.Frame(r); g.pack(fill="x", pady=(8, 0)); g.columnconfigure(1, weight=1)
        ttk.Label(g, text="Service").grid(row=0, column=0, sticky="w", pady=4)
        cs = ttk.Entry(g, textvariable=self.ha_svc)
        cs.grid(row=0, column=1, sticky="we", padx=(10, 0))
        ttk.Label(g, text="Entity").grid(row=1, column=0, sticky="w", pady=4)
        ce = ttk.Entry(g, textvariable=self.ha_ent)
        ce.grid(row=1, column=1, sticky="we", padx=(10, 0))
        self.ha_lists = {"svc": [], "ent": []}

        def services():
            return self.ha_lists["svc"] or [(x, "") for x in self.HA_COMMON]

        def entities():
            dom = self.ha_svc.get().split(".")[0]
            ents = self.ha_lists["ent"]
            if dom in ("homeassistant", ""):
                return ents
            return [e for e in ents if e[0].startswith(dom + ".")] + [e for e in ents if not e[0].startswith(dom + ".")]
        Suggest(cs, services, self.ha_svc)
        Suggest(ce, entities, self.ha_ent)
        self.ha_info = ttk.Label(r, text="Loading entities from Home Assistant…" if webreq.HA.get("token") else "",
                                 foreground="gray")
        self.ha_info.pack(anchor="w")
        ttk.Label(g, text="Extra data").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Entry(g, textvariable=self.ha_extra).grid(row=2, column=1, sticky="we", padx=(10, 0))
        ttk.Label(r, text='Optional, as JSON – e.g. {"brightness_pct": 40}', foreground="gray").pack(anchor="w")
        for v in (self.ha_svc, self.ha_ent, self.ha_extra):
            v.trace_add("write", lambda *a: self.compose_ha())
        self.compose_ha()
        self.test_row(r)

        def load_lists():                       # fill the drop-downs from Home Assistant
            ents, svcs = webreq.ha_entities(), webreq.ha_services()
            def apply():
                if svcs:
                    self.ha_lists["svc"] = [(x, "") for x in svcs]
                if ents:
                    self.ha_lists["ent"] = ents
                try:
                    self.ha_info.config(text=f"{len(ents)} entities and {len(svcs)} services – type to search"
                                        if ents else "Could not load the list from Home Assistant (check Options)")
                except tk.TclError:
                    pass
            try:
                self.after(0, apply)
            except (RuntimeError, tk.TclError):      # dialog already closed
                pass
        threading.Thread(target=load_lists, daemon=True).start()

    def compose_ha(self):
        svc, ent, extra = self.ha_svc.get().strip(), self.ha_ent.get().strip(), self.ha_extra.get().strip()
        if extra:
            try:
                data = json.loads(extra)
                if not isinstance(data, dict):
                    raise ValueError
            except ValueError:
                self.value.set("ha:" + svc + " " + extra)       # shows the JSON error in the preview
                return
            if ent:
                data = {"entity_id": ent, **data}
            self.value.set(f"ha:{svc} " + json.dumps(data, ensure_ascii=False))
        else:
            self.value.set(f"ha:{svc} {ent}".rstrip())

    # ---------------------------------------------------------- web request
    def build_request(self, r):
        method, url, headers, body = "POST", "https://", "", ""
        kind, val = actions.classify(self.value.get())
        if kind == "request":
            try:
                q = webreq.parse_request(val)
                method, url = q["method"], q["url"]
                headers = "\n".join(f"{k}: {v}" for k, v in q["headers"].items())
                b = q["body"]
                body = "" if b is None else (b if isinstance(b, str) else json.dumps(b, ensure_ascii=False, indent=2))
            except ValueError:
                pass
        g = ttk.Frame(r); g.pack(fill="both", expand=True); g.columnconfigure(1, weight=1)
        self.rq_method = tk.StringVar(value=method)
        self.rq_url = tk.StringVar(value=url)
        ttk.Combobox(g, textvariable=self.rq_method, values=["GET", "POST", "PUT", "PATCH", "DELETE"],
                     state="readonly", width=8).grid(row=0, column=0, sticky="w")
        ttk.Entry(g, textvariable=self.rq_url).grid(row=0, column=1, sticky="we", padx=(8, 0))
        ttk.Label(g, text="Headers – one per line, e.g.  Authorization: Bearer abc123").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(10, 2))
        self.rq_headers = tk.Text(g, height=3, font=F(10, family="Consolas"), wrap="none")
        self.rq_headers.grid(row=2, column=0, columnspan=2, sticky="we")
        self.rq_headers.insert("1.0", headers)
        ttk.Label(g, text="Body – JSON is sent as application/json").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(10, 2))
        self.rq_body = tk.Text(g, height=5, font=F(10, family="Consolas"), wrap="word")
        self.rq_body.grid(row=4, column=0, columnspan=2, sticky="nsew")
        self.rq_body.insert("1.0", body)
        g.rowconfigure(4, weight=1)
        for v in (self.rq_method, self.rq_url):
            v.trace_add("write", lambda *a: self.compose_request())
        for t in (self.rq_headers, self.rq_body):
            t.bind("<KeyRelease>", lambda e: self.compose_request())
        self.compose_request()
        self.test_row(r)

    def compose_request(self):
        headers = {}
        for line in self.rq_headers.get("1.0", "end").splitlines():
            k, sep, v = line.partition(":")
            if sep and k.strip():
                headers[k.strip()] = v.strip()
        body = self.rq_body.get("1.0", "end").strip()
        try:
            body = json.loads(body) if body[:1] in "{[" and body else body
        except ValueError:
            pass
        self.value.set(webreq.make_request(self.rq_method.get(), self.rq_url.get().strip(), headers, body or None))

    def test_row(self, r):
        row = ttk.Frame(r); row.pack(fill="x", pady=(10, 0))
        res = ttk.Label(row, text="", foreground="gray", wraplength=380, justify="left")

        def test():
            a = self.value.get()
            err = actions.validate(a)
            if err:
                res.config(text="⚠ " + err, foreground="#c42b1c"); return
            res.config(text="Sending…", foreground="gray")
            kind, val = actions.classify(a)

            def work():
                try:
                    code, text = webreq.run_request(val) if kind == "request" else webreq.run_ha(val)
                    ok = 200 <= code < 300
                    msg = f"{code} – " + ("OK" if ok else (text.strip()[:120] or "error"))
                except Exception as e:
                    ok, msg = False, str(getattr(e, "reason", e))
                try:
                    self.after(0, lambda: res.winfo_exists() and res.config(
                        text=("✓ " if ok else "⚠ ") + msg, foreground="#0f7b0f" if ok else "#c42b1c"))
                except (RuntimeError, tk.TclError):
                    pass
            threading.Thread(target=work, daemon=True).start()
        ttk.Button(row, text="Test now", command=test).pack(side="left")
        res.pack(side="left", padx=10)

    MOD = {"Control_L": "Ctrl", "Control_R": "Ctrl", "Shift_L": "Shift", "Shift_R": "Shift",
           "Alt_L": "Alt", "Alt_R": "Alt", "Win_L": "Win", "Win_R": "Win"}
    KEYS = {"Return": "Enter", "Escape": "Esc", "Prior": "PageUp", "Next": "PageDown",
            "BackSpace": "Backspace", "space": "Space", "Delete": "Delete", "Insert": "Insert",
            "Home": "Home", "End": "End", "Up": "Up", "Down": "Down", "Left": "Left", "Right": "Right",
            "Tab": "Tab", "App": "Apps", "minus": "-", "equal": "=", "comma": ",", "period": ".",
            "slash": "/", "semicolon": ";", "bracketleft": "[", "bracketright": "]"}

    def on_key(self, e):
        if not self.capture.get():
            return
        if e.keysym in self.MOD:
            return "break"
        mods = []
        if e.state & 0x4: mods.append("Ctrl")
        if e.state & 0x1: mods.append("Shift")
        if e.state & 0x20000 or e.state & 0x8 and e.keysym not in ("Num_Lock",): mods.append("Alt")
        key = self.KEYS.get(e.keysym)
        if key is None:
            if e.keysym.startswith("F") and e.keysym[1:].isdigit():
                key = e.keysym
            elif e.keycode and 0x30 <= e.keycode <= 0x5A:
                key = chr(e.keycode)
            elif len(e.char) == 1 and e.char.isprintable():
                key = e.char.upper()
            else:
                return "break"
        if key in ("Tab",) and not mods:
            pass
        self.value.set("+".join(mods + [key]))
        return "break"

    def browse(self):
        p = filedialog.askopenfilename(parent=self, title="Choose a program",
                                       filetypes=[("Programs", "*.exe *.bat *.cmd *.lnk"), ("All files", "*.*")])
        if p:
            self.value.set(f'"{os.path.normpath(p)}"')

    def update_preview(self):
        a = self.value.get().strip()
        err = actions.validate(a) if a else None
        self.preview.config(text=("⚠ " + err) if err else (actions.describe(a) or "Nothing"),
                            foreground="#c42b1c" if err else "gray")

    def ok(self):
        a = self.value.get().strip()
        if a in ("https://", "http://"):
            a = ""
        if actions.validate(a):
            return
        self.result = a
        self.destroy()


def place_dialog(win, master, fw, fh):
    win.update_idletasks()
    top = master.winfo_toplevel()
    sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
    w = max(win.winfo_reqwidth(), min(int(sw * fw), int(top.winfo_width() * 0.95)))
    h = max(win.winfo_reqheight(), min(int(sh * fh), int(top.winfo_height() * 0.95)))
    w, h = min(w, sw - 40), min(h, sh - 80)
    x = top.winfo_rootx() + (top.winfo_width() - w) // 2
    y = top.winfo_rooty() + (top.winfo_height() - h) // 2
    win.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")


# ====================================================================== action field
class ActionField(ttk.Frame):
    """Shows an action + 'Change…' button. on_change(new_action) is called after a change."""

    def __init__(self, master, label, on_change, help_text=""):
        super().__init__(master)
        self.on_change = on_change
        self.action = ""
        ttk.Label(self, text=label, font=F(10, True)).grid(row=0, column=0, sticky="w")
        if help_text:
            ttk.Label(self, text=help_text, foreground="gray").grid(row=0, column=1, sticky="w", padx=8)
        row = ttk.Frame(self)
        row.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 0))
        self.desc = ttk.Label(row, text="", width=1, anchor="w")
        self.desc.pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Clear", command=lambda: self.set_and_notify("")).pack(side="right")
        ttk.Button(row, text="Change…", command=self.pick).pack(side="right", padx=6)
        self.raw = ttk.Label(self, text="", foreground="gray")
        self.raw.grid(row=2, column=0, columnspan=2, sticky="w")
        self.columnconfigure(1, weight=1)

    def set(self, action):
        self.action = action or ""
        d = actions.describe(self.action)
        self.desc.config(text=d or "— nothing —")
        self.raw.config(text=self.action if self.action and self.action != d else "")

    def set_and_notify(self, a):
        self.set(a)
        self.on_change(a)

    def pick(self):
        p = ActionPicker(self, self.action)
        self.wait_window(p)
        if p.result is not None and p.result != self.action:
            self.set_and_notify(p.result)


# ====================================================================== wizard
class MapWizard(tk.Toplevel):
    """Press a button on the remote, then choose what it does."""

    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("Map a button")
        self.transient(app.root)
        self.since = time.time()
        self.bid = None
        self.body = ttk.Frame(self, padding=20)
        self.body.pack(fill="both", expand=True)
        self.step_wait()
        place_dialog(self, app.root, 0.5, 0.75)
        self.grab_set()
        self.poll()

    def clear(self):
        for w in self.body.winfo_children():
            w.destroy()

    def step_wait(self):
        self.clear()
        self.bid = None
        self.since = time.time()
        b = self.body
        ttk.Label(b, text="Press a button on your remote", font=F(18, True)).pack(pady=(30, 10))
        ttk.Label(b, text="Keep this window in front. While it is, buttons only select themselves\n"
                          "here and do nothing else.", justify="center", foreground="gray").pack()
        self.dots = ttk.Label(b, text="", font=F(24), foreground=MAGENTA)
        self.dots.pack(pady=20)
        ttk.Button(b, text="Cancel", command=self.destroy).pack(side="bottom", anchor="e")

    def poll(self):
        if not self.winfo_exists():
            return
        if self.bid is None:
            n = int(time.time() * 2) % 4
            try:
                self.dots.config(text="●" * n + "○" * (3 - n))
            except tk.TclError:
                pass
            last = read_json(paths.LAST, {})
            if last.get("t", 0) > self.since and last.get("id"):
                self.step_choose(find(load()["buttons"], last["id"]) or last["id"])
        self.after(150, self.poll)

    def step_choose(self, bid):
        self.bid = bid
        cfg = load()
        b = dict(cfg["buttons"].get(bid) or new_button(bid))
        self.data = b
        self.clear()
        f = self.body
        bottom = ttk.Frame(f)
        bottom.pack(side="bottom", fill="x", pady=(12, 0))
        ttk.Button(bottom, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(bottom, text="Save", style="Accent.TButton", command=lambda: self.save(False)).pack(side="right", padx=8)
        ttk.Button(bottom, text="Save and map another", command=lambda: self.save(True)).pack(side="right")

        ttk.Label(f, text="Button detected", foreground="gray").pack(anchor="w")
        self.name = tk.StringVar(value=b.get("name", bid))
        ttk.Entry(f, textvariable=self.name, font=F(16, True)).pack(fill="x", pady=(2, 4))
        note = f"ID {bid}"
        if windows_handles(bid):
            note += " · Windows also reacts to this button by itself"
        ttk.Label(f, text=note, foreground="gray").pack(anchor="w", pady=(0, 10))

        ttk.Label(f, text="What should it do?", font=F(12, True)).pack(anchor="w", pady=(4, 4))
        self.fields = {}
        for key, label, hint in (("tap", "When pressed", ""),
                                 ("hold", "When held", "optional"),
                                 ("double", "When pressed twice", "optional")):
            af = ActionField(f, label, lambda a, k=key: self.data.__setitem__(k, a), hint)
            af.set(b.get(key, ""))
            af.pack(fill="x", pady=4)
        self.rep = tk.BooleanVar(value=b.get("repeat", False))
        ttk.Checkbutton(f, text="Repeat while held (arrows, volume…)", variable=self.rep).pack(anchor="w", pady=4)

        ttk.Separator(f).pack(fill="x", pady=8)
        ttk.Label(f, text="In cursor mode (optional)", font=F(12, True)).pack(anchor="w")
        ttk.Label(f, text="Leave empty to do the same as above.", foreground="gray").pack(anchor="w")
        for key, label in (("cursor_tap", "When pressed"), ("cursor_hold", "When held")):
            af = ActionField(f, label, lambda a, k=key: self.data.__setitem__(k, a))
            af.set(b.get(key, ""))
            af.pack(fill="x", pady=4)
        self.update_idletasks()
        place_dialog(self, self.app.root, 0.5, 0.85)

    def save(self, again):
        bid = self.bid
        self.data["name"] = self.name.get().strip() or bid
        self.data["repeat"] = self.rep.get()
        self.app.mutate(lambda c: c["buttons"].__setitem__(bid, self.data))
        self.app.refresh_buttons(select=bid)
        if again:
            self.step_wait()
        else:
            self.destroy()


# ====================================================================== layouts
class LayoutDialog(tk.Toplevel):
    """Choose the button layout: ready-made for this remote, common buttons, or empty."""

    def __init__(self, app, remote_name="", remote_model="", first=False):
        super().__init__(app.root)
        self.app = app
        self.title("Button layout")
        self.transient(app.root)
        self.result = None
        f = ttk.Frame(self, padding=(app.line, app.line))
        f.pack(fill="both", expand=True)
        wrap = int(app.line * 30)
        ttk.Label(f, text="How should the buttons be set up?", style="Big.TLabel").pack(anchor="w")
        if remote_name:
            ttk.Label(f, text=f"Remote: {remote_name}" + (f"  ({remote_model})" if remote_model and
                                                           remote_model != remote_name else ""),
                      foreground="gray").pack(anchor="w", pady=(0, 10))
        n = len(app.cfg["buttons"])
        options = []
        fitting = layouts.for_remote(remote_name, remote_model)
        for lay in fitting:
            options.append((lay["id"], f"Ready-made layout for {lay['name']}  (recommended)", lay["about"]))
        options.append(("common", "Common buttons",
                        "Arrows, OK, Back, Home, volume, channel, numbers, power… with sensible actions. "
                        "Works with most remotes; other buttons appear in the list when you press them."))
        options.append(("empty", "Empty – I will map the buttons myself",
                        "Nothing is set up. Press buttons on the remote and choose what each one does "
                        "(Buttons → Map a button…)."))
        for lay in layouts.READY:
            if lay not in fitting:
                options.append((lay["id"], f"Ready-made layout for {lay['name']}", lay["about"]))
        if n and not first:
            options.insert(0, ("keep", f"Keep my current buttons ({n})", "Nothing changes."))
        self.choice = tk.StringVar(value=options[0][0])
        for oid, text, about in options:
            ttk.Radiobutton(f, text=text, value=oid, variable=self.choice).pack(anchor="w", pady=(6, 0))
            ttk.Label(f, text=about, foreground="gray", wraplength=wrap, justify="left").pack(
                anchor="w", padx=(int(app.line * 1.6), 0))
        if n and not first:
            ttk.Label(f, text="Choosing a layout replaces your current button settings "
                              "(export them first on the Options tab if you want to keep a copy).",
                      foreground="#c42b1c", wraplength=wrap, justify="left").pack(anchor="w", pady=(12, 0))
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(app.line, 0))
        ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(bar, text="Apply", style="Accent.TButton", command=self.apply).pack(side="right", padx=8)
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        place_dialog(self, app.root, 0.4, 0.5)
        self.grab_set()

    def apply(self):
        lid = self.choice.get()
        if lid != "keep":
            buttons = layouts.buttons_for(lid)

            def fn(c):
                c["buttons"] = buttons
                c["layout"] = lid
            self.app.mutate(fn)
            self.app.sel = None
            self.app.refresh_buttons()
            self.app.update_layout_label()
        self.result = lid
        self.destroy()


# ====================================================================== DPI helpers
_fonts = {}


def F(size, bold=False, family=None):
    """Named font (points), so it follows DPI changes."""
    fam = family or ("Segoe UI Semibold" if bold else "Segoe UI")
    key = (fam, size)
    if key not in _fonts or _fonts[key]._tk is not tk._default_root.tk:     # new window: new fonts
        _fonts[key] = tkfont.Font(name=f"rb_{fam.replace(' ', '_')}_{size}", family=fam, size=size)
    return _fonts[key]


def fit_width(canvas, win, delay=80):
    """Keep a canvas window as wide as the canvas. Re-flowing a big form on every pixel of a window
    drag is slow, so the width follows only once the size stops changing for a moment."""
    state = {"after": None, "w": 0}

    def apply():
        state["after"] = None
        canvas.itemconfigure(win, width=state["w"])

    def on_configure(e):
        if e.width == state["w"]:
            return
        first = state["w"] == 0
        state["w"] = e.width
        if state["after"]:
            canvas.after_cancel(state["after"])
        if first:
            apply()
        else:
            state["after"] = canvas.after(delay, apply)
    canvas.bind("<Configure>", on_configure)


def refresh_fields(w):
    """ttk text fields keep the font metrics from when they were created and do not follow later
    changes of a named font (DPI change, theme set-up): text then sits too low and gets cut off.
    Setting the font again makes them re-measure."""
    for c in w.winfo_children():
        if c.winfo_class() in ("TEntry", "TSpinbox", "TCombobox"):
            try:
                c.configure(font=c.cget("font"))
            except tk.TclError:
                pass
        refresh_fields(c)


def enable_dpi_awareness():
    """Per-monitor v2: Windows does not bitmap-stretch (blur) the window; we scale ourselves."""
    try:
        if ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass


def monitor_dpi(x, y):
    from . import mouse
    import ctypes.wintypes as wt
    h = mouse._user32.MonitorFromPoint(wt.POINT(x, y), 2)
    dx, dy = ctypes.c_uint(), ctypes.c_uint()
    try:
        ctypes.windll.shcore.GetDpiForMonitor(ctypes.c_void_p(h), 0, ctypes.byref(dx), ctypes.byref(dy))
        return dx.value or 96
    except Exception:
        return 96


def monitor_work_area(x, y):
    from . import osd
    return osd._monitor_rect(x, y)


# ====================================================================== main window
class App:
    TREE_COLS = (("name", 140), ("tap", 160), ("hold", 110), ("double", 110), ("cursor", 110))

    def __init__(self):
        enable_dpi_awareness()
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass
        self.cfg = load()
        webreq.HA.update(self.cfg.get("homeassistant") or {})
        self.cfg_mtime = mtime()
        self.root = root = tk.Tk()
        root.withdraw()
        root.title(TITLE)
        try:
            root.iconbitmap(default=paths.ICON_ICO)
        except tk.TclError:
            pass
        self.user_scale = (self.cfg["ui"].get("scale") or 100) / 100
        self.dark = not light_theme()
        theme.apply(root, self.dark)
        # theme fonts are in pixels (negative sizes) and would not follow the DPI: convert to points
        for name in tkfont.names(root):
            try:
                fnt = tkfont.nametofont(name, root=root)
                sz = int(fnt.cget("size"))
                if sz < 0:
                    fnt.configure(size=max(7, round(-sz * 72 / 96)))
            except (tk.TclError, ValueError):
                pass
        # start with the DPI of the monitor the window will open on (where the mouse is)
        from . import mouse
        self.dpi = monitor_dpi(*mouse.position())
        self.set_scaling(self.dpi)
        st = ttk.Style()
        st.configure("Big.TLabel", font=F(15, True))
        self.update_metrics()

        # size and place on that monitor (physical pixels)
        l, t, r, b = monitor_work_area(*mouse.position())
        sw, sh = r - l, b - t
        line = self.line
        w, h = min(int(line * 70), int(sw * 0.92)), min(int(line * 46), int(sh * 0.88))
        self.units = (70, 46)          # preferred size in text lines; fitted to each monitor
        self._resizing = True
        root.after(800, lambda: setattr(self, "_resizing", False))
        root.geometry(f"{w}x{h}+{l + (sw - w) // 2}+{t + max(0, (sh - h) // 3)}")
        root.minsize(min(w, int(line * 30)), min(h, int(line * 20)))

        self._scrollers = []
        root.bind_all("<MouseWheel>", self._wheel_any)
        self.build_header()
        self.build_footer()
        body = ttk.Frame(root)
        body.pack(fill="both", expand=True, padx=(8, 12), pady=(0, 4))
        self.nav = tk.Frame(body, background=theme.current["bg"])
        self.nav.pack(side="left", fill="y", padx=(0, 10))
        self.nb = ttk.Notebook(body, style="Hidden.TNotebook")
        self.nb.pack(side="left", fill="both", expand=True)
        self.build_device_tab()
        self.build_buttons_tab()
        self.build_voice_tab()
        self.build_options_tab()
        self.build_log_tab()
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self.update_log(force=True), add="+")
        self.build_help_tab()
        self.build_nav()
        self.nb.select(self.buttons_tab)

        root.bind("<FocusIn>", lambda e: self.focus_changed())
        root.bind("<Configure>", self.on_configure)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.deiconify()
        root.after(0, lambda: refresh_fields(root))
        self.last_seen = time.time()
        self.refresh_buttons()
        self.poll()
        if not self.cfg["device"].get("match"):
            self.nb.select(self.device_tab)
        if not agent.agent_running():
            agent.start_agent()

    # ------------------------------------------------------------- DPI
    def set_scaling(self, dpi):
        """Tk pixels-per-point for this DPI (and the user's size setting); re-resolve all fonts."""
        self.root.tk.call("tk", "scaling", dpi / 72 * self.user_scale)
        for name in tkfont.names(self.root):
            try:
                fnt = tkfont.nametofont(name, root=self.root)
                fnt.configure(size=fnt.cget("size"))      # recompute pixel size at new scaling
            except tk.TclError:
                pass

    def update_metrics(self):
        self.line = tkfont.nametofont("TkDefaultFont").metrics("linespace")
        theme.apply(self.root, self.dark, self.line)
        ttk.Style().configure("Treeview", rowheight=int(self.line * 1.9))
        ttk.Style().configure("Treeview.Heading", padding=(int(self.line * 0.3), int(self.line * 0.2)))
        k = self.line / 18
        if hasattr(self, "tree"):
            for c, w in self.TREE_COLS:
                self.tree.column(c, width=int(w * k), minwidth=int(60 * k))
        if hasattr(self, "logo_label"):
            self.make_logo()

    def hwnd(self):
        return ctypes.windll.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()

    def check_dpi(self):
        try:
            dpi = ctypes.windll.user32.GetDpiForWindow(self.hwnd())
        except Exception:
            return
        if not dpi or dpi == self.dpi:
            return
        self.dpi = dpi
        self.set_scaling(dpi)
        self.update_metrics()
        refresh_fields(self.root)
        self.apply_size()

    def apply_size(self):
        """Window size from the remembered size in text-line units, fitted to its monitor."""
        r = self.root
        x, y = r.winfo_rootx(), r.winfo_rooty()
        l, t, rr, b = monitor_work_area(x + r.winfo_width() // 2, y + r.winfo_height() // 2)
        w = min(int(self.units[0] * self.line), rr - l)
        h = min(int(self.units[1] * self.line), b - t)
        x = min(max(r.winfo_x(), l), rr - w)
        y = min(max(r.winfo_y(), t), b - h)
        r.minsize(min(w, int(self.line * 30)), min(h, int(self.line * 20)))
        self._resizing = True
        r.geometry(f"{w}x{h}+{x}+{y}")
        r.after(500, lambda: setattr(self, "_resizing", False))

    def on_configure(self, e):
        if e.widget is not self.root:
            return
        self.check_dpi()
        if not self._resizing and self.root.winfo_ismapped() and e.width > 1:
            if self.root.state() == "zoomed":
                return
            self.units = (e.width / self.line, e.height / self.line)   # user resized the window

    # ------------------------------------------------------------- data
    def mutate(self, fn):
        cfg = load()
        fn(cfg)
        save(cfg)
        self.cfg = cfg
        self.cfg_mtime = mtime()
        self.saved_flash()

    def saved_flash(self):
        self.saved.config(text="✓ Saved")
        self.root.after(1500, lambda: self.saved.config(text=""))

    def focus_changed(self):
        write_json(paths.GUI_FOCUS, {"pid": os.getpid()})

    # ------------------------------------------------------------- header / footer
    def make_logo(self):
        try:
            from PIL import Image, ImageTk
            sz = int(self.line * 2.2)
            self.logo = ImageTk.PhotoImage(Image.open(paths.ICON_PNG).resize((sz, sz), Image.LANCZOS))
            self.logo_label.config(image=self.logo)
        except Exception:
            pass

    def build_header(self):
        top = ttk.Frame(self.root, padding=(14, 12, 14, 8))
        top.pack(side="top", fill="x")
        self.logo_label = ttk.Label(top)
        self.logo_label.pack(side="left", padx=(0, 12))
        self.make_logo()
        col = ttk.Frame(top)
        col.pack(side="left", fill="x", expand=True)
        ttk.Label(col, text=APP_NAME, style="Big.TLabel").pack(anchor="w")
        row = ttk.Frame(col)
        row.pack(anchor="w")
        self.dot = tk.Label(row, text="●", font=F(11), fg="gray")
        self.dot.pack(side="left")
        try:
            self.dot.config(bg=ttk.Style().lookup("TFrame", "background"))
        except tk.TclError:
            pass
        self.status = ttk.Label(row, text="…")
        self.status.pack(side="left", padx=4)
        self.b_stop = ttk.Button(top, text="Stop", command=self.toggle_run)
        self.b_stop.pack(side="right")
        self.b_pause = ttk.Button(top, text="Pause", command=self.toggle_pause)
        self.b_pause.pack(side="right", padx=6)
        self.b_cursor = ttk.Button(top, text="Cursor mode", command=lambda: agent.send_command("cursor"))
        self.b_cursor.pack(side="right")

    NAV_ICONS = {"Remote": "\uE702", "Buttons": "\uE765", "Voice": "\uE720", "Options": "\uE713",
                 "Log": "\uE8A5", "Help": "\uE897"}

    def build_nav(self):
        """Side navigation (like Windows Settings) for the notebook, whose own tabs are hidden."""
        c = theme.current
        fams = set(tkfont.families(self.root))
        icon_font = "Segoe Fluent Icons" if "Segoe Fluent Icons" in fams else "Segoe MDL2 Assets"
        self.nav_items = {}
        pad = max(4, round(self.line * 0.45))
        for tab_id in self.nb.tabs():
            text = self.nb.tab(tab_id, "text").strip()
            item = tk.Frame(self.nav, background=c["bg"], cursor="hand2")
            item.pack(fill="x", pady=1)
            bar = tk.Frame(item, background=c["bg"], width=max(3, round(self.line * 0.18)))
            bar.pack(side="left", fill="y", pady=pad)
            icon = tk.Label(item, text=self.NAV_ICONS.get(text, ""), font=(icon_font, 12),
                            background=c["bg"], foreground=c["fg"])
            icon.pack(side="left", padx=(pad * 2, pad * 2), pady=pad)
            lbl = tk.Label(item, text=text, font=F(11), background=c["bg"], foreground=c["fg"], anchor="w")
            lbl.pack(side="left", fill="x", expand=True, padx=(0, pad * 6), pady=pad)
            parts = (item, icon, lbl)
            for w in parts:
                w.bind("<Button-1>", lambda e, t=tab_id: self.nb.select(t))
                w.bind("<Enter>", lambda e, t=tab_id: self.paint_nav(hover=t))
                w.bind("<Leave>", lambda e: self.paint_nav())
            self.nav_items[tab_id] = (item, bar, icon, lbl)
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self.paint_nav(), add="+")
        self.paint_nav()

    def paint_nav(self, hover=None):
        c = theme.current
        sel = self.nb.select()
        for tab_id, (item, bar, icon, lbl) in self.nav_items.items():
            on = tab_id == sel
            bg = c["surface"] if on else (c["hover"] if tab_id == hover else c["bg"])
            for w in (item, icon, lbl):
                w.configure(background=bg)
            bar.configure(background=MAGENTA if on else bg)
            lbl.configure(font=F(11, True) if on else F(11))

    def build_footer(self):
        bot = ttk.Frame(self.root, padding=(14, 6, 14, 12))
        bot.pack(side="bottom", fill="x")
        ttk.Button(bot, text="Close", command=self.close).pack(side="right")
        self.saved = ttk.Label(bot, text="", foreground="#0f7b0f")
        self.saved.pack(side="right", padx=12)
        ttk.Label(bot, text="Changes are saved and applied automatically.", foreground="gray").pack(side="left")

    def toggle_pause(self):
        s = read_json(paths.STATUS, {})
        agent.send_command("resume" if s.get("paused") else "pause")

    def toggle_run(self):
        if agent.agent_running():
            agent.send_command("quit")
        else:
            agent.start_agent()

    # ------------------------------------------------------------- buttons tab
    def build_buttons_tab(self):
        tab = ttk.Frame(self.nb, padding=10)
        self.nb.add(tab, text="  Buttons  ")
        self.buttons_tab = tab
        bar = ttk.Frame(tab)
        bar.pack(side="top", fill="x", pady=(0, 8))
        ttk.Button(bar, text="＋  Map a button…", style="Accent.TButton",
                   command=lambda: MapWizard(self)).pack(side="left")
        ttk.Button(bar, text="Remove", command=self.remove_button).pack(side="left", padx=6)
        ttk.Button(bar, text="Reset to default", command=self.reset_button).pack(side="left")
        ttk.Button(bar, text="Layout…", command=lambda: self.choose_layout()).pack(side="right")
        self.layout_lbl = ttk.Label(bar, text="", foreground="gray")
        self.layout_lbl.pack(side="right", padx=10)
        self.update_layout_label()

        pw = ttk.PanedWindow(tab, orient="horizontal")
        pw.pack(fill="both", expand=True)
        left = ttk.Frame(pw)
        cols = ("name", "tap", "hold", "double", "cursor")
        self.tree = ttk.Treeview(left, columns=cols, show="headings", selectmode="browse")
        for c, t in (("name", "Button"), ("tap", "Press"), ("hold", "Hold"), ("double", "Twice"),
                     ("cursor", "Cursor mode")):
            self.tree.heading(c, text=t, anchor="w")
            self.tree.column(c, anchor="w")
        self.update_metrics()
        sb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.load_editor())
        pw.add(left, weight=3)

        # editor in a scrollable canvas so it never gets cut off
        outer = ttk.Frame(pw)
        pw.add(outer, weight=2)
        self.root.after(150, lambda: pw.sashpos(0, int(pw.winfo_width() * 0.58)))
        canvas = tk.Canvas(outer, highlightthickness=0, borderwidth=0)
        try:
            canvas.config(bg=ttk.Style().lookup("TFrame", "background"))
        except tk.TclError:
            pass
        vs = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        ed = ttk.Frame(canvas, padding=(14, 0, 8, 0))
        win = canvas.create_window(0, 0, window=ed, anchor="nw")
        ed.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        fit_width(canvas, win)
        self._scrollers.append((canvas, ed))
        self.editor = ed

        self.ed_title = ttk.Label(ed, text="Select a button", style="Big.TLabel")
        self.ed_title.pack(anchor="w")
        self.ed_note = ttk.Label(ed, text="", foreground="gray", wraplength=360)
        self.ed_note.pack(anchor="w", pady=(0, 8))
        ttk.Label(ed, text="Name").pack(anchor="w")
        self.ed_name = tk.StringVar()
        e = ttk.Entry(ed, textvariable=self.ed_name)
        e.pack(fill="x", pady=(2, 10))
        e.bind("<FocusOut>", lambda ev: self.set_field("name", self.ed_name.get().strip()))
        e.bind("<Return>", lambda ev: self.set_field("name", self.ed_name.get().strip()))
        self.ed_fields = {}
        for key, label, hint in (("tap", "When pressed", ""), ("hold", "When held", "optional"),
                                 ("double", "When pressed twice", "optional")):
            af = ActionField(ed, label, lambda a, k=key: self.set_field(k, a), hint)
            af.pack(fill="x", pady=5)
            self.ed_fields[key] = af
        self.ed_rep = tk.BooleanVar()
        ttk.Checkbutton(ed, text="Repeat while held", variable=self.ed_rep,
                        command=lambda: self.set_field("repeat", self.ed_rep.get())).pack(anchor="w", pady=4)
        ttk.Separator(ed).pack(fill="x", pady=10)
        ttk.Label(ed, text="In cursor mode", font=F(11, True)).pack(anchor="w")
        ttk.Label(ed, text="Empty = same as above.", foreground="gray").pack(anchor="w")
        for key, label in (("cursor_tap", "When pressed"), ("cursor_hold", "When held")):
            af = ActionField(ed, label, lambda a, k=key: self.set_field(k, a))
            af.pack(fill="x", pady=5)
            self.ed_fields[key] = af
        self.sel = None

    def _wheel(self, e, canvas, ed):
        w = e.widget
        try:
            while w is not None:
                if w == ed or w == canvas:
                    canvas.yview_scroll(int(-e.delta / 120), "units")
                    return
                w = w.master
        except Exception:
            pass

    def sort_key(self, item):
        bid, b = item
        rid, code = parse_id(bid)
        digit = code is not None and code < 0x20
        return (digit, bid == ASSISTANT_ID, code or 0, rid or 99)

    def refresh_buttons(self, select=None):
        select = select or self.sel
        self.tree.delete(*self.tree.get_children())
        for bid, b in sorted(self.cfg["buttons"].items(), key=self.sort_key):
            cur = " / ".join(x for x in (b.get("cursor_tap"), b.get("cursor_hold")) if x)
            self.tree.insert("", "end", iid=bid,
                             values=(b.get("name", bid), actions.describe(b.get("tap", "")),
                                     actions.describe(b.get("hold", "")),
                                     actions.describe(b.get("double", "")),
                                     actions.describe(cur.split(" / ")[0]) if cur else ""))
        if select and self.tree.exists(select):
            self.tree.selection_set(select)
            self.tree.see(select)
        else:
            self.load_editor()

    def load_editor(self):
        sel = self.tree.selection()
        self.sel = sel[0] if sel else None
        b = self.cfg["buttons"].get(self.sel) if self.sel else None
        state = "normal" if b else "disabled"
        if not b:
            self.ed_title.config(text="Select a button")
            self.ed_note.config(text="Choose one in the list, press it on the remote, "
                                     "or use “Map a button…”.")
            self.ed_name.set("")
            for af in self.ed_fields.values():
                af.set("")
            return
        self.ed_title.config(text=b.get("name", self.sel))
        note = f"ID {self.sel}"
        if self.sel == ASSISTANT_ID:
            note += " · reported by the voice service"
        elif windows_handles(self.sel):
            note += " · Windows also reacts to this button by itself (e.g. volume). " \
                    "Leave it empty to keep only the Windows behaviour."
        self.ed_note.config(text=note)
        self.ed_name.set(b.get("name", ""))
        for k, af in self.ed_fields.items():
            af.set(b.get(k, ""))
        self.ed_rep.set(bool(b.get("repeat")))

    def set_field(self, key, value):
        bid = self.sel
        if not bid or bid not in self.cfg["buttons"]:
            return
        if self.cfg["buttons"][bid].get(key) == value:
            return
        if key == "name" and not value:
            return

        def fn(c):
            c["buttons"].setdefault(bid, new_button(bid))[key] = value
        self.mutate(fn)
        self.refresh_buttons(select=bid)

    def remove_button(self):
        bid = self.sel
        if not bid:
            return
        self.mutate(lambda c: c["buttons"].pop(bid, None))
        self.sel = None
        self.refresh_buttons()

    def reset_button(self):
        bid = self.sel
        if not bid:
            return
        name = self.cfg["buttons"].get(bid, {}).get("name")
        def fn(c):
            nb = new_button(bid)
            if name:
                nb["name"] = name
            c["buttons"][bid] = nb
        self.mutate(fn)
        self.refresh_buttons(select=bid)

    # ------------------------------------------------------------- device tab
    def build_device_tab(self):
        tab = ttk.Frame(self.nb, padding=14)
        self.nb.add(tab, text="  Remote  ")
        self.device_tab = tab
        ttk.Label(tab, text="Which remote should be used?", style="Big.TLabel").pack(anchor="w")
        ttk.Label(tab, text="Pair the remote first in Windows Settings → Bluetooth & devices "
                            "(or plug in its USB receiver). Then select it here.",
                  foreground="gray", wraplength=700).pack(anchor="w", pady=(2, 10))
        bar = ttk.Frame(tab)
        bar.pack(side="bottom", fill="x", pady=(10, 0))
        ttk.Button(bar, text="Use this remote", style="Accent.TButton", command=self.use_device).pack(side="left")
        ttk.Button(bar, text="Refresh", command=self.refresh_devices).pack(side="left", padx=6)
        ttk.Button(bar, text="Bluetooth settings…",
                   command=lambda: os.startfile("ms-settings:bluetooth")).pack(side="left")
        self.dev_tree = ttk.Treeview(tab, columns=("model", "type", "id", "state"), show="tree headings",
                                     selectmode="browse")
        self.dev_tree.heading("#0", text="Device")
        self.dev_tree.heading("model", text="Model")
        self.dev_tree.column("model", width=130)
        self.dev_tree.heading("type", text="Connection")
        self.dev_tree.heading("id", text="ID")
        self.dev_tree.heading("state", text="")
        self.dev_tree.column("#0", width=220)
        self.dev_tree.column("type", width=120)
        self.dev_tree.column("id", width=150)
        self.dev_tree.column("state", width=120)
        self.dev_tree.pack(fill="both", expand=True)
        self.dev_tree.bind("<Double-1>", lambda e: self.use_device())
        ttk.Label(tab, text="Listed are all devices with media / remote-control buttons. Keyboards and "
                            "mice can appear here too – pick your remote.",
                  foreground="gray", wraplength=700).pack(anchor="w", pady=(8, 0))
        self.refresh_devices()

    def refresh_devices(self):
        self.dev_tree.delete(*self.dev_tree.get_children())
        cur = self.cfg["device"].get("match", "")
        for r in devices.list_remotes():
            self.dev_tree.insert("", "end", iid=r["key"], text=r["name"],
                                 values=(r["model"] if r["model"] != r["name"] else "",
                                         "Bluetooth LE" if r["bluetooth"] else "USB / other", r["key"],
                                         "✓ in use" if r["key"] == cur else ""))
        if cur and self.dev_tree.exists(cur):
            self.dev_tree.selection_set(cur)

    def use_device(self):
        sel = self.dev_tree.selection()
        if not sel:
            return
        key = sel[0]
        name = self.dev_tree.item(key, "text")
        model = self.dev_tree.set(key, "model")
        changed = key != self.cfg["device"].get("match")
        def fn(c):
            c["device"] = {"match": key, "name": name}
        self.mutate(fn)
        agent.send_command("reconnect")
        self.refresh_devices()
        if changed or not self.cfg.get("layout"):
            d = self.choose_layout(name, model, first=not self.cfg["buttons"])
            if d.result:
                self.nb.select(self.buttons_tab)

    def choose_layout(self, name=None, model=None, first=False):
        if name is None:                              # the remote in use
            cur = self.cfg["device"].get("match", "")
            r = next((r for r in devices.list_remotes() if r["key"] == cur), None)
            name, model = (r["name"], r["model"]) if r else (self.cfg["device"].get("name", ""), "")
        d = LayoutDialog(self, name, model, first)
        self.root.wait_window(d)
        return d

    def update_layout_label(self):
        if hasattr(self, "layout_lbl"):
            lid = self.cfg.get("layout") or ""
            self.layout_lbl.config(text=f"Layout: {layouts.title(lid)}" if lid else "No layout chosen yet")

    # ------------------------------------------------------------- voice tab
    def build_voice_tab(self):
        tab = ttk.Frame(self.nb, padding=14)
        self.nb.add(tab, text="  Voice  ")
        v = self.cfg["voice"]
        ttk.Label(tab, text="Voice typing with the remote's microphone", style="Big.TLabel").pack(anchor="w")
        ttk.Label(tab, text="Works with Bluetooth remotes that have an Android-TV style microphone. "
                            "Speech is recognised online by Google and typed where the text cursor is.",
                  foreground="gray", wraplength=700).pack(anchor="w", pady=(2, 12))
        self.v_enabled = tk.BooleanVar(value=v.get("enabled", True))
        self.v_enter = tk.BooleanVar(value=v.get("press_enter", True))
        self.v_capture = tk.BooleanVar(value=v.get("capture_assistant", True))
        ttk.Checkbutton(tab, text="Use the remote's microphone", variable=self.v_enabled,
                        command=self.save_voice).pack(anchor="w", pady=3)
        ttk.Checkbutton(tab, text="Press Enter after typing the text", variable=self.v_enter,
                        command=self.save_voice).pack(anchor="w", pady=3)
        ttk.Checkbutton(tab, text="Handle the Assistant / microphone button here "
                                  "(Windows and browsers won't see it)",
                        variable=self.v_capture, command=self.save_voice).pack(anchor="w", pady=3)
        row = ttk.Frame(tab)
        row.pack(anchor="w", pady=(12, 3))
        ttk.Label(row, text="Language").pack(side="left")
        names = [f"{n}  ({c})" for c, n in LANGUAGES]
        self.v_lang = ttk.Combobox(row, values=names, width=28)
        cur = v.get("language", "en-US")
        self.v_lang.set(next((x for x in names if x.endswith(f"({cur})")), cur))
        self.v_lang.pack(side="left", padx=8)
        self.v_lang.bind("<<ComboboxSelected>>", lambda e: self.save_voice())
        self.v_lang.bind("<FocusOut>", lambda e: self.save_voice())
        self.v_state = ttk.Label(tab, text="", foreground="gray")
        self.v_state.pack(anchor="w", pady=(12, 3))
        ttk.Button(tab, text="▶  Play last recording", command=self.play_last).pack(anchor="w", pady=6)

    def save_voice(self):
        lang = self.v_lang.get().strip()
        if lang.endswith(")") and "(" in lang:
            lang = lang[lang.rfind("(") + 1:-1]
        vals = {"enabled": self.v_enabled.get(), "press_enter": self.v_enter.get(),
                "capture_assistant": self.v_capture.get(), "language": lang or "en-US"}
        if vals == {k: self.cfg["voice"].get(k) for k in vals}:
            return
        self.mutate(lambda c: c["voice"].update(vals))

    def play_last(self):
        if os.path.exists(paths.VOICE_WAV):
            import winsound
            winsound.PlaySound(paths.VOICE_WAV, winsound.SND_FILENAME | winsound.SND_ASYNC)

    # ------------------------------------------------------------- options tab
    def scrollable(self, outer, padding=14):
        """Frame inside a vertically scrolling canvas, so content is never cut off."""
        canvas = tk.Canvas(outer, highlightthickness=0, borderwidth=0)
        try:
            canvas.config(bg=ttk.Style().lookup("TFrame", "background"))
        except tk.TclError:
            pass
        vs = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        inner = ttk.Frame(canvas, padding=padding)
        win = canvas.create_window(0, 0, window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        fit_width(canvas, win)
        self._scrollers.append((canvas, inner))
        return inner

    def _wheel_any(self, e):
        w = e.widget
        try:
            while w is not None:
                for canvas, inner in self._scrollers:
                    if w in (canvas, inner):
                        if canvas.yview() != (0.0, 1.0):
                            canvas.yview_scroll(int(-e.delta / 120), "units")
                        return
                w = w.master
        except Exception:
            pass

    def build_options_tab(self):
        outer = ttk.Frame(self.nb)
        self.nb.add(outer, text="  Options  ")
        tab = self.scrollable(outer)
        t = self.cfg["timing"]
        ttk.Label(tab, text="Timing", style="Big.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        self.spins = {}
        for i, (k, label, lo, hi) in enumerate((("hold_ms", "Hold after (ms)", 200, 2000),
                                                ("repeat_delay_ms", "Repeat starts after (ms)", 100, 2000),
                                                ("repeat_rate_ms", "Repeat every (ms)", 20, 1000),
                                                ("double_ms", "Double press within (ms)", 150, 1000)), start=1):
            ttk.Label(tab, text=label).grid(row=i, column=0, sticky="w", pady=4)
            var = tk.IntVar(value=t.get(k, 350))
            sp = ttk.Spinbox(tab, from_=lo, to=hi, increment=10, textvariable=var, width=8,
                             command=self.save_options)
            sp.grid(row=i, column=1, sticky="w", padx=10)
            sp.bind("<FocusOut>", lambda e: self.save_options())
            self.spins[k] = var

        ttk.Label(tab, text="Cursor mode", style="Big.TLabel").grid(row=5, column=0, columnspan=3, sticky="w", pady=(18, 0))
        ttk.Label(tab, text="Pointer speed").grid(row=6, column=0, sticky="w", pady=4)
        self.c_speed = tk.DoubleVar(value=self.cfg["cursor"].get("speed", 1.0))
        ttk.Scale(tab, from_=0.3, to=3.0, variable=self.c_speed, length=220,
                  command=lambda v: self.speed_lbl.config(text=f"{float(v):.1f}×")).grid(row=6, column=1, sticky="w", padx=10)
        self.speed_lbl = ttk.Label(tab, text=f"{self.c_speed.get():.1f}×")
        self.speed_lbl.grid(row=6, column=2, sticky="w")
        self.c_speed_after = None
        self.c_speed.trace_add("write", lambda *a: self._debounce_speed())
        self.c_osd = tk.BooleanVar(value=self.cfg["cursor"].get("show_osd", True))
        row7 = ttk.Frame(tab)
        row7.grid(row=7, column=0, columnspan=3, sticky="w")
        ttk.Checkbutton(row7, text="Show a message on screen when switching",
                        variable=self.c_osd, command=self.save_options).pack(anchor="w")
        self.o_volume = tk.BooleanVar(value=self.cfg["osd"].get("volume", True))
        ttk.Checkbutton(row7, text="Show the volume level on screen when changing it",
                        variable=self.o_volume, command=self.save_options).pack(anchor="w", pady=(4, 0))
        self.o_actions = tk.BooleanVar(value=self.cfg["osd"].get("actions", True))
        ttk.Checkbutton(row7, text="Show actions on screen (full screen, next video, opening a page…)",
                        variable=self.o_actions, command=self.save_options).pack(anchor="w", pady=(4, 0))

        ttk.Label(tab, text="This window", style="Big.TLabel").grid(row=8, column=0, columnspan=3, sticky="w", pady=(18, 0))
        ttk.Label(tab, text="Size").grid(row=9, column=0, sticky="w", pady=4)
        opts = ["Automatic", "100 %", "125 %", "150 %", "175 %", "200 %", "250 %"]
        self.ui_scale = ttk.Combobox(tab, values=opts, state="readonly", width=12)
        s = self.cfg["ui"].get("scale") or 0
        self.ui_scale.set("Automatic" if not s else f"{s} %")
        self.ui_scale.grid(row=9, column=1, sticky="w", padx=10)
        self.ui_scale.bind("<<ComboboxSelected>>", lambda e: self.save_options(restart=True))

        ttk.Label(tab, text="Home Assistant", style="Big.TLabel").grid(row=10, column=0, columnspan=3, sticky="w", pady=(18, 0))
        ttk.Label(tab, text="For buttons that call Home Assistant services (Choose an action → Home Assistant). "
                            "Create the token in Home Assistant: your profile → Security → Long-lived access tokens.",
                  foreground="gray", wraplength=600).grid(row=11, column=0, columnspan=3, sticky="w")
        ha = ttk.Frame(tab)
        ha.grid(row=12, column=0, columnspan=3, sticky="we", pady=8)
        hcfg = self.cfg.get("homeassistant") or {}
        self.ha_url = tk.StringVar(value=hcfg.get("url", ""))
        self.ha_token = tk.StringVar(value=hcfg.get("token", ""))
        ttk.Label(ha, text="Address").grid(row=0, column=0, sticky="w", pady=3)
        e = ttk.Entry(ha, textvariable=self.ha_url, width=40)
        e.grid(row=0, column=1, sticky="w", padx=10)
        e.bind("<FocusOut>", lambda ev: self.save_ha())
        ttk.Label(ha, text="e.g. http://homeassistant.local:8123", foreground="gray").grid(row=0, column=2, sticky="w")
        ttk.Label(ha, text="Token").grid(row=1, column=0, sticky="w", pady=3)
        e = ttk.Entry(ha, textvariable=self.ha_token, width=40, show="•")
        e.grid(row=1, column=1, sticky="w", padx=10)
        e.bind("<FocusOut>", lambda ev: self.save_ha())
        ttk.Button(ha, text="Test connection", command=self.test_ha).grid(row=1, column=2, sticky="w")
        self.ha_status = ttk.Label(ha, text="", foreground="gray")
        self.ha_status.grid(row=2, column=1, columnspan=2, sticky="w", padx=10)

        ttk.Label(tab, text="Backup", style="Big.TLabel").grid(row=13, column=0, columnspan=3, sticky="w", pady=(18, 0))
        ttk.Label(tab, text="Save all button mappings and options to a file, or load them – "
                            "e.g. to move them to another PC or share them.",
                  foreground="gray", wraplength=600).grid(row=14, column=0, columnspan=3, sticky="w")
        row = ttk.Frame(tab)
        row.grid(row=15, column=0, columnspan=3, sticky="w", pady=8)
        ttk.Button(row, text="Export settings…", command=self.export_settings).pack(side="left")
        ttk.Button(row, text="Import settings…", command=self.import_settings).pack(side="left", padx=6)

        ttk.Label(tab, text="Background agent", style="Big.TLabel").grid(row=16, column=0, columnspan=3, sticky="w", pady=(18, 0))
        auto = install.task_exists()
        frozen = getattr(sys, "frozen", False)
        installed = frozen and os.path.normcase(os.path.dirname(sys.executable)) == os.path.normcase(install.TARGET)
        if auto:
            txt = "✓ Installed. Starts automatically when you sign in, and restarts if it stops."
        elif frozen:
            txt = "Not installed – it does not start automatically. Install it to run it at every sign-in."
        else:
            txt = "Running from source – it does not start automatically."
        ttk.Label(tab, text=txt, foreground="gray", wraplength=600).grid(row=17, column=0, columnspan=3, sticky="w")
        row = ttk.Frame(tab)
        row.grid(row=18, column=0, columnspan=3, sticky="w", pady=8)
        if frozen and not (auto and installed):
            ttk.Button(row, text="Install on this PC…", style="Accent.TButton",
                       command=lambda: subprocess.Popen(paths.self_command("--setup"))).pack(side="left", padx=(0, 6))
        ttk.Button(row, text="Open settings folder", command=lambda: os.startfile(paths.DATA)).pack(side="left")
        ttk.Button(row, text="Show log", command=lambda: os.startfile(paths.LOG) if os.path.exists(paths.LOG) else None).pack(side="left", padx=6)

        ttk.Label(tab, text="About", style="Big.TLabel").grid(row=19, column=0, columnspan=3, sticky="w", pady=(18, 0))
        ttk.Label(tab, text=f"{APP_NAME} {VERSION}").grid(row=20, column=0, columnspan=3, sticky="w")
        about = ttk.Frame(tab)
        about.grid(row=21, column=0, columnspan=3, sticky="w", pady=(0, 10))
        ttk.Label(about, text="Made by ", foreground="gray").pack(side="left")
        link = ttk.Label(about, text="kjubounmedia", foreground=MAGENTA, cursor="hand2")
        link.pack(side="left")
        link.bind("<Button-1>", lambda e: webbrowser.open(WEBSITE))
        ttk.Label(about, text=" & AI", foreground="gray").pack(side="left")

    def save_ha(self):
        url, token = self.ha_url.get().strip().rstrip("/"), self.ha_token.get().strip()
        if url and "://" not in url:
            url = "http://" + url
            self.ha_url.set(url)
        cur = self.cfg.get("homeassistant") or {}
        if cur.get("url") == url and cur.get("token") == token:
            return
        self.mutate(lambda c: c.__setitem__("homeassistant", {"url": url, "token": token}))
        webreq.HA.update(url=url, token=token)

    def test_ha(self):
        self.save_ha()
        self.ha_status.config(text="Connecting…", foreground="gray")
        url, token = self.ha_url.get().strip(), self.ha_token.get().strip()

        def work():
            ok, msg = webreq.ha_check(url, token)
            self.root.after(0, lambda: self.ha_status.config(
                text=("✓ " if ok else "⚠ ") + msg, foreground="#0f7b0f" if ok else "#c42b1c"))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------- export / import
    def export_settings(self):
        p = filedialog.asksaveasfilename(parent=self.root, title="Export settings",
                                         defaultextension=".json",
                                         initialfile=f"{APP_ID}-settings.json",
                                         filetypes=[("Settings", "*.json")])
        if not p:
            return
        data = load()
        data["_app"] = {"name": APP_NAME, "version": VERSION, "exported": time.strftime("%Y-%m-%d %H:%M")}
        if data.get("homeassistant", {}).get("token"):
            data["homeassistant"]["token"] = ""        # a secret: never in a file meant for sharing
        import json
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        messagebox.showinfo(APP_NAME, f"Settings exported to\n{p}", parent=self.root)

    def import_settings(self):
        p = filedialog.askopenfilename(parent=self.root, title="Import settings",
                                       filetypes=[("Settings", "*.json"), ("All files", "*.*")])
        if not p:
            return
        import json
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or not isinstance(data.get("buttons"), dict):
                raise ValueError("this is not a settings file")
            for bid, b in data["buttons"].items():
                if not isinstance(b, dict):
                    raise ValueError(f"button {bid} is invalid")
                for k in ("tap", "hold", "double", "cursor_tap", "cursor_hold"):
                    err = actions.validate(b.get(k) or "")
                    if err:
                        raise ValueError(f"button {b.get('name', bid)}: {err}")
        except (OSError, ValueError) as e:
            messagebox.showerror(APP_NAME, f"Could not import the file:\n{e}", parent=self.root)
            return
        n = len(data["buttons"])
        if not messagebox.askyesno(APP_NAME, f"Replace your current settings with the {n} buttons and "
                                             "options from this file?", parent=self.root):
            return
        present = {r["key"] for r in devices.list_remotes()}

        def fn(c):
            for k in ("buttons", "voice", "timing", "cursor", "osd"):
                if k in data:
                    c[k] = data[k] if k == "buttons" else {**c[k], **data[k]}
            ha = {k: v for k, v in (data.get("homeassistant") or {}).items() if v}
            c["homeassistant"] = {**c.get("homeassistant", {}), **ha}    # empty token keeps yours
            dev = data.get("device") or {}
            if dev.get("match") in present:          # use the file's remote only if it is here
                c["device"] = dev
        self.mutate(fn)
        agent.send_command("reconnect")
        self.reopen()                                       # rebuild the window with the new values

    def _debounce_speed(self):
        if self.c_speed_after:
            self.root.after_cancel(self.c_speed_after)
        self.c_speed_after = self.root.after(400, self.save_options)

    def save_options(self, restart=False):
        try:
            timing = {k: int(v.get()) for k, v in self.spins.items()}
        except (tk.TclError, ValueError):
            return
        s = self.ui_scale.get()
        scale = 0 if s == "Automatic" else int(s.split()[0])
        cursor = {"speed": round(self.c_speed.get(), 2), "show_osd": self.c_osd.get()}
        osd = {"volume": self.o_volume.get(), "actions": self.o_actions.get()}
        if (timing == {k: self.cfg["timing"].get(k) for k in timing} and cursor == self.cfg["cursor"]
                and osd == self.cfg["osd"] and scale == (self.cfg["ui"].get("scale") or 0)):
            return
        def fn(c):
            c["timing"].update(timing); c["cursor"].update(cursor); c["osd"].update(osd)
            c["ui"]["scale"] = scale
        self.mutate(fn)
        if restart:
            self.reopen()

    # ------------------------------------------------------------- log tab
    def build_log_tab(self):
        tab = ttk.Frame(self.nb, padding=(12, 10))
        self.nb.add(tab, text="  Log  ")
        self.log_tab = tab
        top = ttk.Frame(tab)
        top.pack(fill="x", pady=(0, 8))
        ttk.Label(top, text="What the app did: buttons pressed, actions run, web requests and errors. "
                            "Updates live.", foreground="gray").pack(side="left")
        ttk.Button(top, text="Clear", command=self.clear_log).pack(side="right")
        ttk.Button(top, text="Open file", command=lambda: os.startfile(paths.LOG)
                   if os.path.exists(paths.LOG) else None).pack(side="right", padx=6)
        ttk.Button(top, text="Copy all", command=self.copy_log).pack(side="right")
        c = theme.current
        box = ttk.Frame(tab)
        box.pack(fill="both", expand=True)
        self.log_text = tk.Text(box, wrap="none", font=F(9, family="Consolas"), borderwidth=0,
                                highlightthickness=1, highlightbackground=c["border"], highlightcolor=c["border"],
                                background=c["surface"], foreground=c["fg"], padx=8, pady=6)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.log_text.pack(fill="both", expand=True)
        self.log_text.tag_configure("err", foreground="#c42b1c")
        self.log_text.tag_configure("ok", foreground="#0f7b0f")
        self.log_text.configure(state="disabled")
        self.log_seen = None

    def read_log_tail(self, n=500):
        try:
            with open(paths.LOG, "rb") as f:
                f.seek(0, 2)
                size = f.tell()
                f.seek(max(0, size - 120_000))
                data = f.read().decode("utf-8", "replace")
            return data.splitlines()[-n:]
        except OSError:
            return []

    def update_log(self, force=False):
        if not hasattr(self, "log_text") or (self.nb.select() != str(self.log_tab) and not force):
            return
        try:
            st = os.stat(paths.LOG)
            key = (st.st_mtime, st.st_size)
        except OSError:
            key = None
        if key == self.log_seen and not force:
            return
        self.log_seen = key
        at_end = self.log_text.yview()[1] > 0.98
        t = self.log_text
        t.configure(state="normal")
        t.delete("1.0", "end")
        for line in self.read_log_tail():
            low = line.lower()
            tag = "err" if any(w in low for w in ("failed", "error", "cannot", "ignored", "traceback")) else \
                  ("ok" if ": ok " in low else "")
            t.insert("end", line + "\n", tag)
        t.configure(state="disabled")
        if at_end or force:
            t.see("end")

    def copy_log(self):
        self.root.clipboard_clear()
        self.root.clipboard_append("\n".join(self.read_log_tail(2000)))

    def clear_log(self):
        try:
            open(paths.LOG, "w").close()
        except OSError:
            pass
        self.update_log(force=True)

    # ------------------------------------------------------------- help tab
    def build_help_tab(self):
        tab = ttk.Frame(self.nb, padding=4)
        self.nb.add(tab, text="  Help  ")
        txt = tk.Text(tab, wrap="word", borderwidth=0, highlightthickness=0, padx=18, pady=12,
                      font=F(10), cursor="arrow")
        sb = ttk.Scrollbar(tab, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        txt.pack(fill="both", expand=True)
        try:
            bg = ttk.Style().lookup("TFrame", "background")
            fg = ttk.Style().lookup("TLabel", "foreground")
            txt.config(bg=bg, fg=fg)
        except tk.TclError:
            pass
        txt.tag_configure("h1", font=F(16, True), spacing1=14, spacing3=6, foreground=MAGENTA)
        txt.tag_configure("h2", font=F(12, True), spacing1=10, spacing3=4)
        txt.tag_configure("code", font=F(10, family="Consolas"))
        txt.tag_configure("p", spacing3=6, lmargin1=0, lmargin2=0)
        txt.tag_configure("li", lmargin1=14, lmargin2=30, spacing3=3)
        for line in HELP.strip().splitlines():
            if line.startswith("# "):
                txt.insert("end", line[2:] + "\n", "h1")
            elif line.startswith("## "):
                txt.insert("end", line[3:] + "\n", "h2")
            elif line.startswith("- "):
                self._rich(txt, "•  " + line[2:] + "\n", "li")
            elif not line.strip():
                txt.insert("end", "\n", "p")
            else:
                self._rich(txt, line + "\n", "p")
        txt.config(state="disabled")

    @staticmethod
    def _rich(txt, line, tag):
        parts = line.split("`")
        for i, p in enumerate(parts):
            txt.insert("end", p, (tag, "code") if i % 2 else tag)

    # ------------------------------------------------------------- polling
    def poll(self):
        try:
            self._poll()
        except tk.TclError:
            return
        self.root.after(400, self.poll)

    def _poll(self):
        self.check_dpi()          # Windows updates the window DPI after the move ends
        self.update_log()
        s = read_json(paths.STATUS, {})
        running = agent.agent_running()
        if not running:
            color, text = "gray", "Not running"
        elif s.get("paused"):
            color, text = "#c19c00", "Paused"
        elif s.get("connected"):
            color, text = "#0f7b0f", f"Connected to {s.get('device_name') or 'remote'}"
            if s.get("cursor"):
                text += "  ·  cursor mode"
        elif not s.get("device"):
            color, text = "#c19c00", "No remote selected – choose one on the “Remote” tab"
        else:
            color, text = "#c19c00", "Waiting for the remote (press a button to wake it)"
        self.dot.config(fg=color)
        self.status.config(text=text)
        self.b_stop.config(text="Stop" if running else "Start")
        self.b_pause.config(text="Resume" if s.get("paused") else "Pause",
                            state="normal" if running else "disabled")
        self.b_cursor.config(state="normal" if running else "disabled")
        vs = s.get("voice")
        self.v_state.config(text={None: "Microphone: not active", "ready": "Microphone: ready ✓",
                                  "connecting": "Microphone: connecting…",
                                  "unsupported": "Microphone: this remote has no supported microphone",
                                  "error": "Microphone: not reachable (press a button on the remote)"}
                            .get(vs, f"Microphone: {vs}") if running else "")

        # config changed by the agent (new button seen) -> refresh
        m = mtime()
        if m != self.cfg_mtime:
            self.cfg_mtime = m
            self.cfg = load()
            webreq.HA.update(self.cfg.get("homeassistant") or {})
            self.refresh_buttons()

        # pressed button -> select it
        last = read_json(paths.LAST, {})
        if last.get("t", 0) > self.last_seen:
            self.last_seen = last["t"]
            bid = last.get("id")
            has_focus = self.root.focus_displayof() is not None and self.root.focus_get() is not None
            top = self.root.focus_get().winfo_toplevel() if has_focus else None
            if bid and top is self.root:
                self.nb.select(self.buttons_tab)
                if find(self.cfg["buttons"], bid) is None:
                    self.cfg = load()
                    self.refresh_buttons()
                bid = find(self.cfg["buttons"], bid) or bid
                if self.tree.exists(bid):
                    self.tree.selection_set(bid)
                    self.tree.see(bid)
        if self.root.focus_get() is not None:
            write_json(paths.GUI_FOCUS, {"pid": os.getpid()})

    def reopen(self):
        """Close this window and build a new one in the same process (after import / size change)."""
        self.reopen_requested = True
        self.root.after(50, self.close)

    def close(self):
        try:
            os.remove(paths.GUI_FOCUS)
        except OSError:
            pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def run_gui(reopen=False):
    ok = paths.single_instance(APP_ID + ".Settings")
    for _ in range(30 if reopen else 0):      # wait for the old window to close
        if ok:
            break
        time.sleep(0.1)
        ok = paths.single_instance(APP_ID + ".Settings")
    if not ok:
        # bring the existing window to front
        u = ctypes.windll.user32
        h = u.FindWindowW(None, TITLE)
        if h:
            u.ShowWindow(h, 9)
            u.SetForegroundWindow(h)
        return
    while True:
        app = App()
        app.reopen_requested = False
        app.run()
        if not app.reopen_requested:
            break
