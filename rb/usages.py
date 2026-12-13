"""Standard HID Consumer-page usages: names, what Windows does with them, sensible defaults."""

NAMES = {
    0x30: "Power", 0x31: "Reset", 0x32: "Sleep",
    0x40: "Menu", 0x41: "OK / Select", 0x42: "Up", 0x43: "Down", 0x44: "Left", 0x45: "Right",
    0x46: "Menu Escape", 0x47: "Menu +", 0x48: "Menu -",
    0x60: "Info / OSD", 0x61: "Subtitles", 0x63: "VCR Plus", 0x64: "Brightness +",
    0x69: "Red", 0x6A: "Green", 0x6B: "Blue", 0x6C: "Yellow", 0x6D: "Aspect",
    0x81: "Assign Selection", 0x82: "Mode Step", 0x83: "Last Channel", 0x84: "Enter Channel",
    0x88: "PC", 0x89: "TV", 0x8A: "WWW", 0x8C: "Phone", 0x8D: "Guide (EPG)",
    0x94: "Quit", 0x9C: "Channel +", 0x9D: "Channel -",
    0xB0: "Play", 0xB1: "Pause", 0xB2: "Record", 0xB3: "Fast Forward", 0xB4: "Rewind",
    0xB5: "Next Track", 0xB6: "Previous Track", 0xB7: "Stop", 0xB8: "Eject",
    0xCD: "Play / Pause", 0xE2: "Mute", 0xE9: "Volume +", 0xEA: "Volume -",
    0x183: "Media Player", 0x18A: "Mail", 0x192: "Calculator", 0x194: "My Computer",
    0x1BD: "Info", 0x221: "Search", 0x223: "Home", 0x224: "Back", 0x225: "Forward",
    0x226: "Stop Loading", 0x227: "Refresh", 0x22A: "Bookmarks",
}

# Usages Windows itself already acts on (it does so even when this app maps them)
WINDOWS_HANDLES = {0xB0, 0xB1, 0xB3, 0xB4, 0xB5, 0xB6, 0xB7, 0xCD, 0xE2, 0xE9, 0xEA,
                   0x183, 0x18A, 0x192, 0x194, 0x221, 0x223, 0x224, 0x225, 0x226, 0x227, 0x22A}

# Defaults offered for a button the first time it is seen: (press, hold, repeat)
DEFAULTS = {
    0x42: ("Up", "", True), 0x43: ("Down", "", True),
    0x44: ("Left", "", True), 0x45: ("Right", "", True),
    0x41: ("Enter", "MediaPlayPause", False),
    0x46: ("Esc", "", False),
    0x9C: ("Shift+Tab", "", True), 0x9D: ("Tab", "", True),
    0x30: ("Sleep", "", False), 0x32: ("Sleep", "", False),
    0x8D: ("url:https://www.youtube.com", "", False),
    0xB2: ("Esc", "CursorMode", False),
}

# Defaults for cursor mode: (press, hold); empty = same as normal mode
CURSOR_DEFAULTS = {
    0x42: ("PointerUp", ""), 0x43: ("PointerDown", ""),
    0x44: ("PointerLeft", ""), 0x45: ("PointerRight", ""),
    0x41: ("LeftClick", "RightClick"),
    0x9C: ("ScrollUp", ""), 0x9D: ("ScrollDown", ""),
}

ASSISTANT_ID = "ATV:SEARCH"      # assistant button reported through the voice service

# Buttons listed right after installation. Their ids are "*:<usage>", which match that usage
# in any HID report, so they work with any remote that sends these standard codes.
DEFAULT_SET = [0x30, 0x42, 0x43, 0x44, 0x45, 0x41, 0x224, 0x223, 0x40, 0xCD, 0xE9, 0xEA, 0xE2,
               0x9C, 0x9D, 0x8D, 0xB2, *range(1, 11)]


def wildcard(bid):
    """'02:42' -> '*:42' (the default entry that matches it)."""
    return "*:" + bid.split(":", 1)[1] if ":" in bid and not bid.startswith(("*", "ATV")) else None


def find(buttons, bid):
    """Key of the entry in buttons that handles bid (exact id first, then the default entry)."""
    if bid in buttons:
        return bid
    w = wildcard(bid)
    return w if w in buttons else None


def parse_id(bid):
    """'02:42' -> (2, 0x42), '*:42' -> (None, 0x42); other ids -> (None, None)."""
    try:
        rid, code = bid.split(":")
        return (None if rid == "*" else int(rid, 16)), int(code, 16)
    except (ValueError, AttributeError):
        return None, None


def default_name(bid):
    if bid == ASSISTANT_ID:
        return "Assistant / Voice"
    rid, code = parse_id(bid)
    if code is None:
        return bid
    if code >= 0x20 and code in NAMES:
        return NAMES[code]
    if 1 <= code <= 10:
        return f"Number {code % 10}"
    return f"Button {bid}"


def default_actions(bid):
    if bid == ASSISTANT_ID:
        return ("Voice", "", False)
    rid, code = parse_id(bid)
    if code is not None and code >= 0x20:
        return DEFAULTS.get(code, ("", "", False))
    if code is not None and 1 <= code <= 10:        # numeric keypad style report
        return (str(code % 10), "", False)
    return ("", "", False)


def default_cursor(bid):
    rid, code = parse_id(bid)
    return CURSOR_DEFAULTS.get(code, ("", "")) if code and code >= 0x20 else ("", "")


def windows_handles(bid):
    rid, code = parse_id(bid)
    return code is not None and code >= 0x20 and code in WINDOWS_HANDLES
