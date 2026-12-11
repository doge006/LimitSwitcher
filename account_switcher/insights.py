"""What the usage numbers mean over time: the pace of each limit, a short history, and when to warn.

- pace(): at the rate a limit has been used since its window began, does it run out before it resets?
  A window's start is its reset time minus its length (5 hours, 7 days, 30 days), so no history is needed.
- UsageHistory: a sample of each account's limits every 10 minutes, kept for 8 days in history.json in
  the data folder, and from it how much of the weekly limit each of the last 7 days used.
- UsageAlerts: once per window, a heads-up when the account in use passes 75% and 90% of a limit, and
  a note when a 5-hour limit that had passed 75% resets.
Standard library only, no UI: the full view, the panel, `/limits` and the tray all read from here.
"""
import json
import math
import threading
import time
from pathlib import Path

LENGTHS = {"five_hour": 5 * 3600, "weekly": 7 * 86400, "monthly": 30 * 86400}
MODEL_LENGTH = 7 * 86400   # per-model caps are weekly
MIN_ELAPSED = 15 * 60      # a pace needs this much of a window (and 5% of it) to mean anything

SAMPLE_EVERY = 600         # seconds between history samples of one account
KEEP = 8 * 86400           # history older than this is dropped
DAYS = 7
HISTORY_FILE = "history.json"

THRESHOLDS = (75, 90)
RESET_NOTE_AFTER = 75      # a 5-hour reset is worth a note only when the window had passed this


def window_length(key):
    if key in LENGTHS:
        return LENGTHS[key]
    if str(key).startswith("model-"):
        return MODEL_LENGTH
    return None


def pace(window, now=None):
    """{"runsOutAt": ts} when the limit runs out before it resets at the rate used so far, else
    {"leftAtReset": percent}. None when it can't be told yet (just started, unused, used up, no reset)."""
    now = time.time() if now is None else now
    length = window_length(window.get("key"))
    used, reset = window.get("used") or 0.0, window.get("resetsAt")
    if not length or not reset or reset <= now or used <= 0 or used >= 100:
        return None
    elapsed = now - (reset - length)
    if elapsed < max(MIN_ELAPSED, 0.05 * length) or elapsed > length:
        return None
    rate = used / elapsed  # percent per second
    runs_out = now + (100 - used) / rate
    # Rounded, so a view drawn from it (and cached by what it shows) changes only when the answer does
    if runs_out < reset:
        return {"runsOutAt": math.ceil(runs_out / 300) * 300, "warn": True}
    return {"leftAtReset": float(round(max(0.0, 100 - rate * length))), "warn": False}


def with_pace(windows, now=None):
    """The windows, each with its pace (or None) under "pace"."""
    now = time.time() if now is None else now
    return [dict(w, pace=pace(w, now)) for w in windows]


def day_start(ts):
    t = time.localtime(ts)
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))


class UsageHistory:
    """{account id: {window key: [[ts, used], ...]}}, saved in history.json."""

    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.lock = threading.Lock()
        self.data = None
        self.cache = {}  # (account, key) -> (day, days): what daily() worked out, until a sample or a new day

    def _load(self):
        if self.data is not None:
            return
        self.data = {}
        if self.path is None:
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(raw, dict):
            for account, windows in raw.items():
                if isinstance(windows, dict):
                    self.data[account] = {k: [s for s in v if isinstance(s, list) and len(s) == 2]
                                          for k, v in windows.items() if isinstance(v, list)}

    def _save(self):
        if self.path is None:
            return
        from .vault import atomic_write
        try:
            atomic_write(self.path, json.dumps(self.data, separators=(",", ":")).encode("utf-8"))
        except OSError:
            pass

    def record(self, account_id, windows, now=None):
        """Add a sample of each limit when the last is SAMPLE_EVERY old, or a limit reset since.
        True when something was added (and saved)."""
        now = time.time() if now is None else now
        added = False
        with self.lock:
            self._load()
            mine = self.data.setdefault(account_id, {})
            for window in windows:
                key = window.get("key")
                if not key or window.get("used") is None or window_length(key) is None:
                    continue
                used = round(float(window["used"]), 1)
                samples = mine.setdefault(key, [])
                if samples:
                    last_at, last_used = samples[-1]
                    if now - last_at < SAMPLE_EVERY and used >= last_used - 0.5:
                        continue
                samples.append([round(now), used])
                while samples and samples[0][0] < now - KEEP:
                    samples.pop(0)
                self.cache.pop((account_id, key), None)
                added = True
            if added:
                self._save()
        return added

    def forget(self, account_id):
        with self.lock:
            self._load()
            if self.data.pop(account_id, None) is not None:
                self._save()
            for key in [k for k in self.cache if k[0] == account_id]:
                self.cache.pop(key)

    def daily(self, account_id, key="weekly", now=None):
        """[(day start, percent of the limit used that day)] for the last DAYS days, oldest first.
        A drop between two samples is a reset: what's there after it was used since. None with no
        history at all."""
        now = time.time() if now is None else now
        today = day_start(now)
        with self.lock:
            cached = self.cache.get((account_id, key))
            if cached and cached[0] == today:
                return cached[1]
            self._load()
            samples = (self.data.get(account_id) or {}).get(key) or []
            if not samples:
                return None
            starts = [day_start(today - 86400 * i + 3600) for i in range(DAYS - 1, -1, -1)]  # DST-safe
            totals = {s: 0.0 for s in starts}
            for (_, before), (at, after) in zip(samples, samples[1:]):
                used = after - before if after >= before - 0.5 else after
                day = day_start(at)
                if day in totals and used > 0:
                    totals[day] += used
            days = [(s, round(min(100.0, totals[s]), 1)) for s in starts]
            self.cache[(account_id, key)] = (today, days)
            return days


class UsageAlerts:
    """Per account in use and limit: the highest threshold already announced in its current window."""

    def __init__(self):
        self.marks = {}  # (account, key) -> {"period", "level", "peak"}

    @staticmethod
    def period(window):
        reset = window.get("resetsAt")
        return round(reset / 600) if reset else None  # a reported reset time can move by a few seconds

    def check(self, account_id, windows):
        """[(kind, window, level)] to announce now: kind "near" (level 75 or 90) or "reset"."""
        out = []
        for window in windows:
            key = window.get("key")
            if window.get("scope") not in ("account", "model") or window.get("used") is None:
                continue
            used, period = float(window["used"]), self.period(window)
            reached = max([t for t in THRESHOLDS if used >= t], default=0)
            mark = self.marks.get((account_id, key))
            if mark is None:  # first sight (the app just started): nothing to announce yet
                self.marks[(account_id, key)] = {"period": period, "level": reached, "peak": used}
                continue
            if period != mark["period"] and used < mark["peak"] - 25:  # a new window: it reset
                if key == "five_hour" and mark["peak"] >= RESET_NOTE_AFTER:
                    out.append(("reset", window, 0))
                mark.update(period=period, level=0, peak=used)
            elif period != mark["period"]:
                mark["period"] = period  # the same window, its reset time reported a little differently
            mark["peak"] = max(mark["peak"], used)
            if reached > mark["level"]:
                mark["level"] = reached
                out.append(("near", window, reached))
        return out

    def forget(self, account_id):
        for key in [k for k in self.marks if k[0] == account_id]:
            self.marks.pop(key)


# ---------- words ----------
def clock_text(ts, clock24=None):
    """3:10 PM, or 15:10 (None follows the system's clock)."""
    if clock24 is None:
        from .clock import clock_12h
        clock24 = not clock_12h()
    moment = time.localtime(ts)
    return time.strftime("%H:%M", moment) if clock24 else time.strftime("%I:%M %p", moment).lstrip("0")


def when_text(ts, now=None, clock24=None):
    """A time today ("3:10 PM"), else with its weekday ("Thu 3:10 PM")."""
    now = time.time() if now is None else now
    same_day = time.localtime(ts)[:3] == time.localtime(now)[:3]
    return clock_text(ts, clock24) if same_day else time.strftime("%a ", time.localtime(ts)) + clock_text(ts, clock24)


def pace_words(window, now=None, clock24=None):
    """The pace as the views say it, longest first (each view picks what fits): [] when there's none."""
    p = window.get("pace") if "pace" in window else pace(window, now)
    if not p:
        return []
    if p.get("runsOutAt"):
        when = when_text(p["runsOutAt"], now, clock24)
        return [f"At this pace, out by {when}", f"Out by {when}", f"Out {when}"]
    left = round(p["leftAtReset"])
    return [f"At this pace, ~{left}% left at reset", f"~{left}% left at reset", f"~{left}% at reset"]


def alert_text(kind, provider, name, window, level=0, now=None, clock24=None):
    """(title, body) of a usage alert."""
    label = window.get("label") or window.get("key")
    title = provider.title() + " · " + label + " limit"
    if kind == "reset":
        return title + " reset", f"{name} has its full {label.lower()} limit again."
    left = max(0, round(100 - float(window.get("used") or 0)))
    body = f"{name} has {left}% left"
    if window.get("resetsAt"):
        body += ", until it resets " + when_text(window["resetsAt"], now, clock24)
    words = pace_words(window, now, clock24)
    if words and (window.get("pace") or {}).get("runsOutAt"):
        body += ". " + words[0]
    return f"{title} {level}% used", body + "."
