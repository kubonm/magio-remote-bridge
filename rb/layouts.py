"""Button layouts offered when a remote is chosen.

  ready-made  layouts for known remotes (exact button ids of that remote)
  common      the standard buttons most remotes send, ready to use
  empty       nothing mapped: the user maps every button himself
"""
from .usages import ASSISTANT_ID


def _b(name, tap="", hold="", repeat=False, ctap="", chold="", double=""):
    return {"name": name, "tap": tap, "hold": hold, "repeat": repeat, "double": double,
            "cursor_tap": ctap, "cursor_hold": chold}


_MAGENTA_L = {
    "02:30": _b("Power", "Sleep"),
    "02:42": _b("Up", "Up", repeat=True, ctap="PointerUp"),
    "02:43": _b("Down", "Down", repeat=True, ctap="PointerDown"),
    "02:44": _b("Left", "Left", repeat=True, ctap="PointerLeft"),
    "02:45": _b("Right", "Right", repeat=True, ctap="PointerRight"),
    "02:41": _b("OK", "Enter", "MediaPlayPause", ctap="LeftClick", chold="RightClick"),
    "02:224": _b("Back"),
    "02:223": _b("Home"),
    "02:CD": _b("Play / Pause"),
    "02:E9": _b("Volume +"),
    "02:EA": _b("Volume -"),
    "02:E2": _b("Mute"),
    "02:9C": _b("Channel +", "Shift+Tab", repeat=True, ctap="ScrollUp"),
    "02:9D": _b("Channel -", "Tab", repeat=True, ctap="ScrollDown"),
    "02:183": _b("OPT", "C"),
    "02:40": _b("Menu", "Shift+N"),
    "02:8D": _b("Guide (EPG)", "https://www.youtube.com"),
    "02:1BD": _b("Info", "F"),
    "02:B2": _b("Record", "Esc", "CursorMode"),
    ASSISTANT_ID: _b("Assistant / Voice", "Voice"),
    **{f"01:{n:X}": _b(f"Number {n % 10}", str(n % 10)) for n in range(1, 11)},
}

READY = [
    {"id": "magenta-l", "name": "Magenta L remote",
     "about": "Telekom Magio / Magenta TV remote (Tech4Home T4HiS2012): arrows and OK navigate, "
              "Channel ± jump between links, OPT = subtitles, Menu = next video, Info = full screen, "
              "Guide opens YouTube, hold Record for cursor mode, Assistant = voice typing.",
     "match": ("magenta", "t4his2012", "magio"),
     "buttons": _MAGENTA_L},
]


def for_remote(name="", model=""):
    """Ready-made layouts that fit this remote (by its Windows name or model)."""
    hay = f"{name} {model}".lower()
    return [l for l in READY if any(m in hay for m in l["match"])]


def by_id(lid):
    return next((l for l in READY if l["id"] == lid), None)


def buttons_for(lid):
    """Button dict for a layout id ('common', 'empty' or a ready-made id)."""
    import copy
    from .config import default_buttons
    if lid == "empty":
        return {}
    if lid == "common":
        return default_buttons()
    lay = by_id(lid)
    return copy.deepcopy(lay["buttons"]) if lay else {}


def title(lid):
    if lid == "empty":
        return "Empty – your own mapping"
    if lid == "common":
        return "Common buttons"
    lay = by_id(lid)
    return f"{lay['name']} (ready-made)" if lay else "Custom"
