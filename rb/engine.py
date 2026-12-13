"""Turns button down/up events into actions: press, hold, double press, auto-repeat and cursor mode."""
import threading, time
from . import actions, mouse, usages
from .config import log

POINTER = set(mouse.DIRS)


class Engine:
    def __init__(self, cfg, on_press=None, suppressed=None):
        self.lock = threading.Lock()
        self.cfg = cfg
        self.on_press = on_press          # callable(bid) for every press (learn mode)
        self.suppressed = suppressed      # callable() -> True while the settings window is in front
        self.cur = None
        self.cur_b = None
        self.t0 = 0.0
        self.hold_fired = False
        self.next_rep = 0.0
        self.paused = False
        self.cursor = False
        # a single press of a button that also has a double-press action waits here until the
        # double-press time has passed: (bid, action, deadline)
        self.pending = None

    # -------------------------------------------------- button config in effect
    def effective(self, bid):
        """(press, hold, repeat, double) for the button in the current mode, or None."""
        key = usages.find(self.cfg["buttons"], bid)
        b = self.cfg["buttons"].get(key) if key else None
        if b is None:
            return None
        if self.cursor and (b.get("cursor_tap") or b.get("cursor_hold")):
            tap, hold = b.get("cursor_tap", ""), b.get("cursor_hold", "")
            low = tap.strip().lower()
            rep = low.startswith("scroll")
            return tap, hold, rep, ""             # no waiting for a double press while pointing
        return b.get("tap", ""), b.get("hold", ""), bool(b.get("repeat")), (b.get("double") or "").strip()

    def name(self, bid):
        key = usages.find(self.cfg["buttons"], bid)
        b = self.cfg["buttons"].get(key) if key else None
        return f"{b.get('name') or bid} [{bid}]" if b else bid

    def log_run(self, bid, how, action):
        if action and action.strip():
            log(f"{self.name(bid)}: {how} -> {action}")

    def double_s(self):
        return self.cfg["timing"].get("double_ms", 350) / 1000

    def _press_locked(self, bid, tap, double):
        """A completed single press: run it now, or wait for a possible second press."""
        if double:
            self.pending = (bid, tap, time.time() + self.double_s())
            return None
        return tap

    # -------------------------------------------------- events
    def down(self, bid, momentary=False):
        if self.on_press:
            try:
                self.on_press(bid)
            except Exception:
                pass
        run_now = None
        with self.lock:
            if self.cur == bid and not momentary:       # repeated report while held
                return
            if self.cur is not None:
                self._up_locked()
            e = self.effective(bid)
            if e is None:
                log(f"unmapped button {bid}")
                return
            if self.paused:
                log(f"{self.name(bid)}: ignored (paused)")
                return
            if self.suppressed and self.suppressed():
                log(f"{self.name(bid)}: ignored (settings window is in front)")
                return
            tap, hold, rep, double = e
            now = time.time()
            p = self.pending
            if p and p[0] != bid:                       # another button: the waiting press runs now
                self.pending = None
                self.log_run(p[0], "press", p[1])
                threading.Thread(target=actions.run, args=(p[1],), daemon=True).start()
                p = None
            if double and p and p[0] == bid and now < p[2]:
                self.pending = None                     # second press in time: double press
                self.cur = None if momentary else bid
                self.cur_b = ("", "", False, "")        # nothing more for this press
                self.t0, self.hold_fired = now, True
                self.log_run(bid, "double press", double)
                run_now = double
            else:
                self.cur = None if momentary else bid
                self.cur_b = e
                self.t0, self.hold_fired = now, False
                self.next_rep = now + self.cfg["timing"]["repeat_delay_ms"] / 1000
                pointer = tap.strip().lower() in POINTER
                if (momentary or not hold) and not pointer:
                    run_now = self._press_locked(bid, tap, double)
                    if run_now:
                        self.log_run(bid, "press", tap)
        if run_now:
            actions.run(run_now)

    def _up_locked(self):
        tap, hold, rep, double = self.cur_b
        if hold and not self.hold_fired and not self.paused:
            act = self._press_locked(self.cur, tap, double)
            if act:
                self.log_run(self.cur, "press", act)
                threading.Thread(target=actions.run, args=(act,), daemon=True).start()
        self.cur = None
        self.cur_b = None

    def up(self):
        with self.lock:
            if self.cur is not None:
                self._up_locked()

    def held_id(self):
        return self.cur

    def tick(self):
        act = None
        with self.lock:
            now = time.time()
            p = self.pending
            if p and now >= p[2]:                       # no second press came: single press
                self.pending = None
                self.log_run(p[0], "press", p[1])
                act = p[1]
            elif self.cur is not None and not self.paused:
                tap, hold, rep, double = self.cur_b
                low = tap.strip().lower()
                if low in POINTER and not hold:
                    dx, dy = mouse.DIRS[low]
                    x, y = mouse.position()
                    v = mouse.speed(now - self.t0, self.cfg["cursor"].get("speed", 1.0) * mouse.monitor_scale(x, y))
                    mouse.move(dx * v, dy * v)
                    return
                if hold:
                    if not self.hold_fired and now - self.t0 >= self.cfg["timing"]["hold_ms"] / 1000:
                        self.hold_fired = True
                        act = hold
                        self.log_run(self.cur, "hold", hold)
                elif rep and not double and now >= self.next_rep:
                    self.next_rep = now + self.cfg["timing"]["repeat_rate_ms"] / 1000
                    act = tap
        if act:
            actions.run(act)
