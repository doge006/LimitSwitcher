"""Accounts and routing (which account each provider uses), independent of the UI."""
from dataclasses import dataclass, field
import time

MIN_ROOM = 5  # use an account with less room only when no candidate has more

@dataclass
class Account:
    id: str
    provider: str
    alias: str
    five_hour: float
    weekly: float
    reset_at: float
    weekly_reset_at: float
    exhausted: bool = False
    plan: str = ""
    email: str = ""
    # Model-specific caps, e.g. ("Weekly · Fable", used_percent, reset_at).
    # Shown in the UI; routing stays on the account-wide windows.
    model_windows: tuple = field(default_factory=tuple)
    # Live accounts carry provider-reported windows here instead of the demo fields:
    # [{"key", "label", "used", "resetsAt", "scope": "account" | "model"}]. None = demo.
    usage: list = None
    status: str = ""        # "" when fresh, otherwise a short problem description
    updated_at: float = 0.0
    subscription: dict = None   # {"at": ts, "ends": bool|None, "source": "manual"}
    credits: dict = None        # Codex credits / Claude extra usage, as reported
    pinned: bool = False        # held by a window of its own (profiles.py)
    window: int = 0             # that window's number in the list
    signed_out: bool = False    # in use, but the client's login file has no login: a switch to it puts it back
    unsubscribed: bool = False  # a Free account (subscription ended): no usage, nothing to switch to
    daily: list = None          # [(day start, % of the weekly limit used that day)], last 7 days (insights.py)

    def account_windows(self):
        return [w for w in self.windows() if w["scope"] == "account"]

    @property
    def eligible(self):
        # A reset timestamp alone is insufficient evidence of restored quota. Unknown
        # usage is not treated as exhausted, so a manual swap is still possible.
        return not self.exhausted and not self.unsubscribed and all(w["used"] < 100 for w in self.account_windows())

    @property
    def headroom(self):
        """Remaining percent of the tightest account-wide window (-1 when unknown)."""
        windows = self.account_windows()
        return 100 - max(w["used"] for w in windows) if windows else -1

    @property
    def renews_at(self):
        """When usage next renews: when a hit limit clears, else the soonest reset."""
        windows = [w for w in self.account_windows() if w.get("resetsAt")]
        spent = [w["resetsAt"] for w in windows if w["used"] >= 100]
        if spent:
            return max(spent)
        return min((w["resetsAt"] for w in windows), default=None)

    def windows(self):
        """Provider-neutral usage windows (plan section 6: UsageWindow)."""
        if self.usage is not None:
            return self.usage
        rows = [{"key": "five_hour", "label": "5-hour", "used": self.five_hour, "resetsAt": self.reset_at, "scope": "account"},
                {"key": "weekly", "label": "Weekly", "used": self.weekly, "resetsAt": self.weekly_reset_at, "scope": "account"}]
        rows += [{"key": f"model-{i}", "label": label, "used": used, "resetsAt": reset, "scope": "model"}
                 for i, (label, used, reset) in enumerate(self.model_windows)]
        return rows


def pick_account(candidates, min_room=MIN_ROOM):
    """Prefer quota that resets soon; within the same hour, prefer more room."""
    if not candidates:
        return None
    roomy = [a for a in candidates if a.headroom >= min_room]
    if not roomy:
        return max(candidates, key=lambda a: a.headroom)

    def weekly_reset(account):
        resets = [w["resetsAt"] for w in account.account_windows()
                  if w["key"] != "five_hour" and w.get("resetsAt")]
        return min(resets) if resets else float("inf")

    return min(roomy, key=lambda a: (weekly_reset(a) // 3600, -a.headroom))


def next_account(accounts, provider, current, allow_unknown=False):
    """Preview the same eligible replacement used by automatic switching."""
    return pick_account([a for a in accounts if a.provider == provider and a.id != current
                         and a.eligible and not a.status
                         and (a.headroom > 0 or (allow_unknown and a.headroom < 0))])


class Router:
    def __init__(self, accounts):
        self.accounts = accounts
        self.active = {}
        self.auto_swap = True
        for account in accounts:
            self.active.setdefault(account.provider, account.id)

    def current(self, provider):
        return next(a for a in self.accounts if a.id == self.active[provider])

    def swap(self, account_id):
        account = next(a for a in self.accounts if a.id == account_id)
        if not account.eligible:
            raise ValueError("This account has no confirmed available quota.")
        self.active[account.provider] = account.id
        return account


def demo_daily(now, pattern):
    """Sample per-day weekly usage for the demo's chart: [(day start, percent)], oldest first."""
    t = time.localtime(now)
    today = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))
    return [(today - 86400 * (len(pattern) - 1 - i), float(p)) for i, p in enumerate(pattern)]


def demo_accounts():
    now = time.time()
    accounts = [
        Account("claude-a", "claude", "Claude · Personal (synthetic)", 64, 42, now + 7200, now + 3 * 86400,
                plan="Max 5x", email="personal@example.com", model_windows=(("Weekly · Fable", 40, now + 3 * 86400),)),
        Account("claude-b", "claude", "Claude · Second (synthetic)", 18, 27, now + 12600, now + 5 * 86400,
                plan="Max 20x", email="second@example.com", model_windows=(("Weekly · Fable", 22, now + 5 * 86400),)),
        Account("codex-a", "codex", "Codex · Personal (synthetic)", 36, 51, now + 5400, now + 2 * 86400,
                plan="Pro", email="personal@example.com"),
        Account("codex-b", "codex", "Codex · Second (synthetic)", 8, 12, now + 14400, now + 6 * 86400,
                plan="Plus", email="second@example.com"),
    ]
    for account, pattern in zip(accounts, ((6, 11, 4, 0, 9, 14, 7), (2, 5, 8, 3, 0, 6, 3), (12, 9, 15, 6, 3, 0, 6), (1, 0, 3, 2, 4, 0, 2))):
        account.daily = demo_daily(now, pattern)
    return accounts
