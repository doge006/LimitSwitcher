import json
import tempfile
import time
import unittest
from pathlib import Path

from account_switcher import insights
from account_switcher.core import Account, Router
from account_switcher.providers import Claude
from account_switcher.web import Controller

NOW = 1_800_000_000.0
HOUR = 3600


def window(key, used, reset_in, scope="account"):
    return {"key": key, "label": {"five_hour": "5-hour", "weekly": "Weekly"}.get(key, key), "used": used,
            "resetsAt": NOW + reset_in if reset_in is not None else None, "scope": scope}


class PaceTests(unittest.TestCase):
    def test_on_track_to_run_out_before_the_reset(self):
        # 2 of 5 hours gone, 60% used: 30% an hour, so the rest lasts 80 minutes (reset in 3 hours)
        p = insights.pace(window("five_hour", 60, 3 * HOUR), NOW)
        self.assertTrue(p["warn"])
        self.assertAlmostEqual(p["runsOutAt"], NOW + 80 * 60, delta=300)
        self.assertEqual(p["runsOutAt"] % 300, 0)  # rounded, so cached views don't redraw every second

    def test_under_pace_says_what_is_left_at_the_reset(self):
        # 4 of 7 days gone, 20% used: 5% a day, so 65% is left when it resets
        p = insights.pace(window("weekly", 20, 3 * 86400), NOW)
        self.assertEqual(p, {"leftAtReset": 65.0, "warn": False})

    def test_nothing_to_say_too_early_or_without_a_reset(self):
        self.assertIsNone(insights.pace(window("five_hour", 10, 5 * HOUR - 60), NOW))  # a minute in
        self.assertIsNone(insights.pace(window("five_hour", 10, None), NOW))
        self.assertIsNone(insights.pace(window("five_hour", 0, 2 * HOUR), NOW))      # unused
        self.assertIsNone(insights.pace(window("five_hour", 100, 2 * HOUR), NOW))    # used up
        self.assertIsNone(insights.pace(window("something-else", 50, 2 * HOUR), NOW))  # unknown length

    def test_model_caps_are_weekly(self):
        p = insights.pace(window("model-fable-5", 60, 3 * 86400, "model"), NOW)
        self.assertTrue(p["warn"])  # 60% in 4 days: out in under 7

    def test_words(self):
        w = window("weekly", 20, 3 * 86400)
        self.assertEqual(insights.pace_words(w, NOW, True)[1], "~65% left at reset")
        w = dict(window("five_hour", 60, 3 * HOUR))
        w["pace"] = insights.pace(w, NOW)
        self.assertTrue(insights.pace_words(w, NOW, True)[1].startswith("Out by "))
        self.assertEqual(insights.pace_words(dict(w, pace=None), NOW, True), [])


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "history.json"

    def tearDown(self):
        self.folder.cleanup()

    def test_samples_every_ten_minutes_and_survives_a_restart(self):
        history = insights.UsageHistory(self.path)
        self.assertTrue(history.record("a", [window("weekly", 10, 86400)], NOW))
        self.assertFalse(history.record("a", [window("weekly", 11, 86400)], NOW + 60))  # too soon
        self.assertTrue(history.record("a", [window("weekly", 12, 86400)], NOW + 601))
        self.assertTrue(history.record("a", [window("weekly", 1, 86400)], NOW + 700))  # a reset: kept at once
        again = insights.UsageHistory(self.path)
        again._load()
        self.assertEqual([s[1] for s in again.data["a"]["weekly"]], [10, 12, 1])

    def test_old_samples_are_dropped(self):
        history = insights.UsageHistory(self.path)
        history.record("a", [window("weekly", 10, 86400)], NOW - 9 * 86400)
        history.record("a", [window("weekly", 20, 86400)], NOW)
        self.assertEqual(len(history.data["a"]["weekly"]), 1)

    def test_daily_counts_what_each_day_used_and_a_reset(self):
        history = insights.UsageHistory(self.path)
        today = insights.day_start(NOW)
        noon = today + 12 * HOUR
        steps = [(noon - 86400 - 2 * HOUR, 30), (noon - 86400, 38),  # yesterday: +8
                 (noon - 3600, 40), (noon, 46),                       # today: +2, +6
                 (noon + 1800, 3)]                                    # reset, then 3% used since
        for at, used in steps:
            history.record("a", [window("weekly", used, 86400)], at)
        days = history.daily("a", now=noon + 1800)
        self.assertEqual(len(days), 7)
        self.assertEqual(days[-1], (today, 11.0))
        self.assertEqual(days[-2][1], 8.0)
        self.assertEqual(sum(v for _, v in days[:-2]), 0)
        self.assertIsNone(history.daily("nobody", now=NOW))

    def test_forget(self):
        history = insights.UsageHistory(self.path)
        history.record("a", [window("weekly", 10, 86400)], NOW)
        history.forget("a")
        self.assertNotIn("a", json.loads(self.path.read_text()))


class AlertTests(unittest.TestCase):
    def test_each_threshold_once_per_window_and_a_note_when_five_hours_reset(self):
        alerts = insights.UsageAlerts()
        self.assertEqual(alerts.check("a", [window("five_hour", 50, 3 * HOUR)]), [])  # first sight
        self.assertEqual([(k, lv) for k, _, lv in alerts.check("a", [window("five_hour", 76, 3 * HOUR)])], [("near", 75)])
        self.assertEqual(alerts.check("a", [window("five_hour", 80, 3 * HOUR + 20)]), [])  # same window, reset time wobbles
        self.assertEqual([(k, lv) for k, _, lv in alerts.check("a", [window("five_hour", 93, 3 * HOUR)])], [("near", 90)])
        self.assertEqual(alerts.check("a", [window("five_hour", 95, 3 * HOUR)]), [])
        # the window resets (nothing used yet: no reset time)
        self.assertEqual([k for k, _, _ in alerts.check("a", [window("five_hour", 0, None)])], ["reset"])
        self.assertEqual(alerts.check("a", [window("five_hour", 5, 5 * HOUR)]), [])
        self.assertEqual([lv for _, _, lv in alerts.check("a", [window("five_hour", 91, 4 * HOUR)])], [90])

    def test_a_quiet_window_resets_without_a_note(self):
        alerts = insights.UsageAlerts()
        alerts.check("a", [window("five_hour", 40, 3 * HOUR)])
        self.assertEqual(alerts.check("a", [window("five_hour", 0, None)]), [])

    def test_text(self):
        title, body = insights.alert_text("near", "claude", "Me", window("five_hour", 91, 3 * HOUR), 90, NOW, True)
        self.assertEqual(title, "Claude · 5-hour limit 90% used")
        self.assertTrue(body.startswith("Me has 9% left, until it resets "), body)
        title, body = insights.alert_text("reset", "claude", "Me", window("five_hour", 0, None), 0, NOW, True)
        self.assertEqual((title, body), ("Claude · 5-hour limit reset", "Me has its full 5-hour limit again."))


def account(aid, provider, five, week, **kw):
    now = time.time()
    return Account(aid, provider, aid, five, week, now + 2 * HOUR, now + 3 * 86400, email=aid + "@example.com", **kw)


class FakeGateway:
    live = False

    def __init__(self, accounts):
        self.router = Router(accounts)

    def close(self):
        pass


class ControllerTests(unittest.TestCase):
    def controller(self, accounts):
        controller = Controller(gateway=lambda notify: FakeGateway(accounts))
        self.addCleanup(controller.close)
        return controller

    def test_alerts_go_to_the_tray_and_claude_code(self):
        a = account("a", "claude", 50, 10)
        controller = self.controller([a])
        shown = []
        controller.on_alert = lambda title, body: shown.append(title)
        controller.notify("accounts", None)  # first sight
        a.five_hour = 80
        controller.notify("accounts", None)
        self.assertEqual(shown, ["Claude · 5-hour limit 75% used"])
        self.assertTrue(any("5-hour limit 75% used" in item["text"] for item in controller.alerts_for({"source": "mod"})))
        controller.action("usageAlerts", {"on": False})
        a.five_hour = 95
        controller.notify("accounts", None)
        self.assertEqual(len(shown), 1)  # off: nothing shown
        self.assertFalse(controller.snapshot()["usageAlerts"])

    def test_only_accounts_in_use_are_watched(self):
        a, b = account("a", "claude", 10, 10), account("b", "claude", 10, 10)
        controller = self.controller([a, b])
        shown = []
        controller.on_alert = lambda title, body: shown.append(title)
        controller.notify("accounts", None)
        b.five_hour = 95
        controller.notify("accounts", None)
        self.assertEqual(shown, [])

    def test_one_account_mode(self):
        self.assertTrue(self.controller([account("a", "claude", 1, 1), account("c", "codex", 1, 1)]).snapshot()["oneAccount"])
        self.assertFalse(self.controller([account("a", "claude", 1, 1), account("b", "claude", 1, 1)]).snapshot()["oneAccount"])
        # a Free account can't be switched to, so it doesn't count
        self.assertTrue(self.controller([account("a", "claude", 1, 1), account("b", "claude", 1, 1, unsubscribed=True)]).snapshot()["oneAccount"])

    def test_windows_carry_their_pace(self):
        snapshot = self.controller([account("a", "claude", 50, 10)]).snapshot()
        self.assertIn("pace", snapshot["accounts"][0]["windows"][0])


class FableTests(unittest.TestCase):
    def test_no_model_cap_is_made_up(self):
        body = {"five_hour": {"utilization": 10, "resets_at": None},
                "seven_day": {"utilization": 20, "resets_at": None},
                "seven_day_overage_included": {"utilization": 55, "resets_at": None}}
        self.assertEqual([w["key"] for w in Claude.windows(body)], ["five_hour", "weekly"])


if __name__ == "__main__":
    unittest.main()
