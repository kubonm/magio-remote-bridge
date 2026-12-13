"""Configuration (JSON in %APPDATA%) and logging."""
import json, os, time, copy
from . import paths
from .usages import default_name, default_actions, default_cursor, DEFAULT_SET

DEFAULT = {
    "device": {"match": "", "name": ""},      # match = Bluetooth address (12 hex) or "vid:pid"
    "voice": {"enabled": True, "language": "en-US", "press_enter": True, "capture_assistant": True},
    "timing": {"hold_ms": 500, "repeat_delay_ms": 450, "repeat_rate_ms": 70, "double_ms": 350},
    "cursor": {"speed": 1.0, "show_osd": True},
    "osd": {"volume": True, "actions": True},
    "homeassistant": {"url": "", "token": ""},   # for ha: actions
    "ui": {"scale": 0},                        # 0 = automatic
    "layout": "",                              # common / empty / ready-made id / custom ("" = not chosen)
    "buttons": {},                             # id -> {name, tap, hold, double, repeat, cursor_tap, cursor_hold}
}


def log(msg):
    try:
        if os.path.exists(paths.LOG) and os.path.getsize(paths.LOG) > 1_000_000:
            os.replace(paths.LOG, paths.LOG + ".1")
        with open(paths.LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def _merge(base, user):
    for k, v in user.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict) and k != "buttons":
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def load():
    cfg = copy.deepcopy(DEFAULT)
    try:
        with open(paths.CONFIG, encoding="utf-8") as f:
            user = json.load(f)
            _merge(cfg, user)
            if "layout" not in user and cfg["buttons"]:
                cfg["layout"] = "custom"         # settings from before layouts existed
    except FileNotFoundError:
        pass                                     # first start: the layout is chosen with the remote
    except Exception as e:
        log(f"config error: {e}")
    return cfg


def save(cfg):
    tmp = paths.CONFIG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, paths.CONFIG)


def new_button(bid, with_actions=True):
    """A list entry for a button; with_actions=False gives it a name only (empty layout)."""
    tap, hold, rep = default_actions(bid) if with_actions else ("", "", False)
    ctap, chold = default_cursor(bid) if with_actions else ("", "")
    return {"name": default_name(bid), "tap": tap, "hold": hold, "double": "", "repeat": rep,
            "cursor_tap": ctap, "cursor_hold": chold}


def default_buttons():
    return {f"*:{code:X}": new_button(f"*:{code:X}") for code in DEFAULT_SET}


def mtime():
    try:
        return os.path.getmtime(paths.CONFIG)
    except OSError:
        return 0


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, path)
    except OSError:
        pass
