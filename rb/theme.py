"""A flat Windows-11-like ttk theme drawn by Tk itself (based on 'clam').

Image-based themes (like Sun Valley) alpha-blend a picture for every widget, which makes resizing
a window slow on Windows; this one only draws rectangles and text, so it stays fast.
apply() can be called again (e.g. after a DPI change) to resize paddings.
"""
import tkinter as tk
from tkinter import ttk

MAGENTA = "#e20074"
MAGENTA_HOVER = "#c50065"

LIGHT = dict(bg="#f3f3f3", surface="#ffffff", alt="#fafafa", border="#d0d0d0", border_hi="#9a9a9a",
             fg="#1b1b1b", muted="#6b6b6b", hover="#e8e8e8", press="#dcdcdc", sel="#f8d9e8",
             disabled="#a0a0a0", trough="#c8c8c8", tab="#e9e9e9")
DARK = dict(bg="#202020", surface="#2b2b2b", alt="#262626", border="#3f3f3f", border_hi="#6a6a6a",
            fg="#f0f0f0", muted="#a0a0a0", hover="#353535", press="#3d3d3d", sel="#5a1f3c",
            disabled="#6a6a6a", trough="#4a4a4a", tab="#2b2b2b")

current = LIGHT
_images = {}


def _box(size, fill, border, check=None, bg=None, gap=0):
    """Opaque PhotoImage of a check box (fill + border + optional check mark) followed by gap
    columns of background, drawn pixel by pixel."""
    img = tk.PhotoImage(width=size + gap, height=size)
    rows = []
    t = max(1, size // 14)                       # border / line thickness
    pts = set()
    if check:
        # check mark through (0.22,0.52) (0.42,0.72) (0.78,0.30)
        def line(x0, y0, x1, y1):
            n = size * 2
            for i in range(n + 1):
                x = x0 + (x1 - x0) * i / n; y = y0 + (y1 - y0) * i / n
                for dx in range(-t, t + 1):
                    for dy in range(-t, t + 1):
                        pts.add((round(x * size + dx * 0.7), round(y * size + dy * 0.7)))
        line(0.22, 0.52, 0.42, 0.72); line(0.42, 0.72, 0.78, 0.30)
    for y in range(size):
        row = []
        for x in range(size):
            edge = x < t or y < t or x >= size - t or y >= size - t
            row.append(check if (x, y) in pts else (border if edge else fill))
        row += [bg] * gap
        rows.append("{" + " ".join(row) + "}")
    img.put(" ".join(rows))
    return img


def _check_element(root, s, c, size):
    key = (str(root), size, c["surface"])
    gap = round(size * 0.55)
    if key not in _images:
        b = dict(bg=c["bg"], gap=gap)
        _images[key] = (_box(size, c["surface"], c["border_hi"], **b), _box(size, MAGENTA, MAGENTA, "#ffffff", **b),
                        _box(size, c["hover"], c["border_hi"], **b), _box(size, c["bg"], c["border"], **b))
    off, on, hover, dis = _images[key]
    name = f"Rb{size}{c['surface'][1:]}.indicator"
    if name not in s.element_names():
        s.element_create(name, "image", off, ("disabled", dis), ("selected", on), ("active", hover))
    s.layout("TCheckbutton", [("Checkbutton.padding", {"sticky": "nswe", "children": [
        (name, {"side": "left", "sticky": ""}),
        ("Checkbutton.label", {"side": "left", "sticky": "nswe"})]})])


def apply(root, dark=False, line=18):
    """Set up the theme; line = text line height in pixels (scales paddings)."""
    global current
    c = current = DARK if dark else LIGHT
    import tkinter.font as tkfont
    for name, size in (("TkDefaultFont", 10), ("TkTextFont", 10), ("TkMenuFont", 10),
                       ("TkHeadingFont", 10), ("TkTooltipFont", 9), ("TkSmallCaptionFont", 9)):
        try:
            tkfont.nametofont(name, root=root).configure(family="Segoe UI", size=size)
        except tk.TclError:
            pass
    s = ttk.Style(root)
    s.theme_use("clam")
    p = max(2, round(line * 0.28))            # small padding unit
    bw = 1

    s.configure(".", background=c["bg"], foreground=c["fg"], fieldbackground=c["surface"],
                bordercolor=c["border"], lightcolor=c["border"], darkcolor=c["border"],
                troughcolor=c["trough"], selectbackground=MAGENTA, selectforeground="#ffffff",
                insertcolor=c["fg"], focuscolor=c["bg"], borderwidth=bw, font="TkDefaultFont")
    s.map(".", foreground=[("disabled", c["disabled"])])
    s.configure("TFrame", background=c["bg"])
    s.configure("TLabel", background=c["bg"], foreground=c["fg"])
    s.configure("TSeparator", background=c["border"])

    # buttons
    s.configure("TButton", background=c["surface"], foreground=c["fg"], bordercolor=c["border"],
                lightcolor=c["surface"], darkcolor=c["surface"], relief="raised",
                padding=(p * 4, p * 1.2), anchor="center", focuscolor=c["surface"])
    s.map("TButton",
          background=[("disabled", c["bg"]), ("pressed", c["press"]), ("active", c["hover"])],
          lightcolor=[("pressed", c["press"]), ("active", c["hover"])],
          darkcolor=[("pressed", c["press"]), ("active", c["hover"])],
          bordercolor=[("focus", c["border_hi"])],
          focuscolor=[("pressed", c["press"]), ("active", c["hover"])])
    s.configure("Accent.TButton", background=MAGENTA, foreground="#ffffff", bordercolor=MAGENTA,
                lightcolor=MAGENTA, darkcolor=MAGENTA, focuscolor=MAGENTA)
    s.map("Accent.TButton",
          background=[("disabled", c["press"]), ("pressed", MAGENTA_HOVER), ("active", MAGENTA_HOVER)],
          lightcolor=[("pressed", MAGENTA_HOVER), ("active", MAGENTA_HOVER)],
          darkcolor=[("pressed", MAGENTA_HOVER), ("active", MAGENTA_HOVER)],
          bordercolor=[("pressed", MAGENTA_HOVER), ("active", MAGENTA_HOVER)],
          focuscolor=[("pressed", MAGENTA_HOVER), ("active", MAGENTA_HOVER)],
          foreground=[("disabled", c["disabled"])])

    # check boxes / radio buttons
    ind = max(12, round(line * 0.95))
    _check_element(root, s, c, ind)
    for w in ("TCheckbutton", "TRadiobutton"):
        s.configure(w, background=c["bg"], foreground=c["fg"], indicatorbackground=c["surface"],
                    indicatorforeground="#ffffff", indicatorsize=ind, indicatormargin=(0, 0, p * 2, 0),
                    upperbordercolor=c["border_hi"], lowerbordercolor=c["border_hi"], padding=(0, p))
        s.map(w, indicatorbackground=[("selected", MAGENTA), ("active", c["hover"])],
              background=[("active", c["bg"])])

    # text fields
    fieldpad = (p * 2, p)
    for w in ("TEntry", "TSpinbox", "TCombobox"):
        s.configure(w, fieldbackground=c["surface"], foreground=c["fg"], bordercolor=c["border"],
                    lightcolor=c["surface"], darkcolor=c["surface"], padding=fieldpad,
                    insertcolor=c["fg"], arrowcolor=c["muted"], background=c["surface"])
        s.map(w, bordercolor=[("focus", MAGENTA), ("hover", c["border_hi"])],
              lightcolor=[("focus", MAGENTA)], darkcolor=[("focus", MAGENTA)],
              fieldbackground=[("readonly", c["surface"]), ("disabled", c["bg"])],
              background=[("active", c["hover"]), ("pressed", c["press"])],
              foreground=[("disabled", c["disabled"])])
    s.configure("TCombobox", arrowsize=max(12, round(line * 0.9)))
    s.configure("TSpinbox", arrowsize=max(10, round(line * 0.7)))
    root.option_add("*TCombobox*Listbox.background", c["surface"])
    root.option_add("*TCombobox*Listbox.foreground", c["fg"])
    root.option_add("*TCombobox*Listbox.selectBackground", MAGENTA)
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    root.option_add("*TCombobox*Listbox.font", "TkDefaultFont")

    # notebook
    s.configure("TNotebook", background=c["bg"], bordercolor=c["border"], lightcolor=c["bg"],
                darkcolor=c["bg"], tabmargins=(0, p, 0, 0))
    s.configure("TNotebook.Tab", background=c["bg"], foreground=c["muted"], bordercolor=c["bg"],
                lightcolor=c["bg"], darkcolor=c["bg"], padding=(p * 4, p * 2), focuscolor=c["bg"])
    s.map("TNotebook.Tab",
          background=[("selected", c["surface"]), ("active", c["hover"])],
          foreground=[("selected", c["fg"]), ("active", c["fg"])],
          bordercolor=[("selected", c["border"])],
          lightcolor=[("selected", MAGENTA)],
          expand=[("selected", (0, 0, 0, 0))])

    # notebook without its own tabs (the window has a side navigation instead)
    s.layout("Hidden.TNotebook.Tab", [])
    s.configure("Hidden.TNotebook", background=c["bg"], borderwidth=0, tabmargins=0,
                bordercolor=c["bg"], lightcolor=c["bg"], darkcolor=c["bg"])

    # lists
    s.configure("Treeview", background=c["surface"], fieldbackground=c["surface"], foreground=c["fg"],
                bordercolor=c["border"], lightcolor=c["surface"], darkcolor=c["surface"],
                rowheight=round(line * 1.9))
    s.map("Treeview", background=[("selected", c["sel"])], foreground=[("selected", c["fg"])])
    s.configure("Treeview.Heading", background=c["bg"], foreground=c["muted"], relief="flat",
                bordercolor=c["border"], lightcolor=c["bg"], darkcolor=c["bg"],
                padding=(p * 2, p * 1.2), font="TkDefaultFont")
    s.map("Treeview.Heading", background=[("active", c["hover"])])

    # scrollbars: thin, no arrows
    for orient in ("Vertical", "Horizontal"):
        name = f"{orient}.TScrollbar"
        s.layout(name, [(f"{orient}.Scrollbar.trough", {"sticky": "nsew", "children": [
            (f"{orient}.Scrollbar.thumb", {"expand": "1", "sticky": "nsew"})]})])
        s.configure(name, troughcolor=c["bg"], background=c["trough"], bordercolor=c["bg"],
                    lightcolor=c["trough"], darkcolor=c["trough"], arrowsize=max(8, round(line * 0.6)),
                    gripcount=0)
        s.map(name, background=[("pressed", c["muted"]), ("active", c["border_hi"])],
              lightcolor=[("pressed", c["muted"]), ("active", c["border_hi"])],
              darkcolor=[("pressed", c["muted"]), ("active", c["border_hi"])])

    # slider, progress bar, panes
    s.configure("Horizontal.TScale", background=MAGENTA, troughcolor=c["trough"], bordercolor=c["bg"],
                lightcolor=MAGENTA, darkcolor=MAGENTA, gripcount=0,
                sliderlength=max(10, round(line * 0.7)), sliderthickness=max(8, round(line * 0.55)))
    s.map("Horizontal.TScale", background=[("active", MAGENTA_HOVER)])
    sl, st = max(10, round(line * 0.7)), max(12, round(line * 0.9))
    skey = ("slider", str(root), sl, st)
    if skey not in _images:
        _images[skey] = (tk.PhotoImage(width=sl, height=st), tk.PhotoImage(width=sl, height=st))
        _images[skey][0].put(MAGENTA, to=(0, 0, sl, st))
        _images[skey][1].put(MAGENTA_HOVER, to=(0, 0, sl, st))
    sname = f"Rb{sl}x{st}.slider"
    if sname not in s.element_names():
        s.element_create(sname, "image", _images[skey][0], ("active", _images[skey][1]),
                         ("pressed", _images[skey][1]))
    s.layout("Horizontal.TScale", [("Horizontal.Scale.trough", {"sticky": "ew", "children": [
        (sname, {"side": "left", "sticky": ""})]})])
    s.configure("Horizontal.TScale", sliderlength=sl, troughcolor=c["trough"], lightcolor=c["trough"],
                darkcolor=c["trough"], bordercolor=c["trough"])
    s.configure("Horizontal.TProgressbar", background=MAGENTA, troughcolor=c["trough"],
                bordercolor=c["trough"], lightcolor=MAGENTA, darkcolor=MAGENTA,
                thickness=max(4, round(line * 0.3)))
    s.configure("TPanedwindow", background=c["bg"])
    s.configure("Sash", sashthickness=max(4, round(line * 0.4)), gripcount=0, background=c["bg"],
                lightcolor=c["bg"], bordercolor=c["bg"])

    root.configure(background=c["bg"])
    return c
