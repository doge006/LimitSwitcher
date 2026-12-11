import time
import unittest
import unittest.mock

try:
    from account_switcher import fullview, fullview_render as vr
except ImportError as error:  # Pillow missing
    raise unittest.SkipTest(f"full view dependencies missing: {error}")


def account(i, provider, active=False, eligible=True, **extra):
    now = time.time()
    view = {"id": f"{provider}-{i}", "provider": provider, "alias": f"a{i}", "email": f"user{i}@example.com",
            "name": f"user{i}@example.com", "label": "", "plan": "Pro", "active": active, "eligible": eligible,
            "status": None, "subscription": None, "credits": None,
            "windows": [{"key": "five_hour", "label": "5-hour limit", "used": 40, "resetsAt": now + 3600, "scope": "account"}]}
    view.update(extra)
    return view


def state(**extra):
    base = {"revision": 1, "mode": "live", "busy": False, "afk": False, "autoSwap": True, "nameMode": False,
            "taskbar": True, "taskbarAvailable": False, "log": [], "signingIn": [],
            "accounts": [account(1, "claude", active=True), account(2, "claude"), account(1, "codex", active=True)]}
    base.update(extra)
    return base


class Host:
    def __init__(self):
        self.timers, self.invalidated, self.cursor, self.paste = {}, 0, "arrow", ""

    def invalidate(self):
        self.invalidated += 1

    def set_timer(self, name, ms):
        self.timers[name] = ms

    def kill_timer(self, name):
        self.timers.pop(name, None)

    def has_timer(self, name):
        return name in self.timers

    def set_cursor(self, kind):
        self.cursor = kind

    def clipboard(self):
        return self.paste


class Controller:
    def __init__(self, fail=None):
        self.calls, self.fail = [], fail

    def action(self, name, body):
        if name == self.fail:
            raise RuntimeError("An operation is already running")
        self.calls.append((name, body))


class FullViewTests(unittest.TestCase):
    def setUp(self):
        self.controller, self.host = Controller(), Host()
        self.view = fullview.FullView(self.controller, self.host, state())
        self.view.resize(960, 900, 1.0)
        self.view.frame()

    def click(self, action):
        box = next(h[0] for h in self.view.page_hits + [(b, a, c, None) for box, hits in self.view.overlay_hits
                                                         for b, a, c in hits] if h[1] == action)
        x, y = box[0] + box[2] / 2, box[1] + box[3] / 2
        if not any(h[1] == action for h in self.view.page_hits):
            y += self.view.scroll  # overlay hits are in window coordinates
        y -= self.view.scroll
        self.view.mouse_move(x, y)
        self.view.mouse_down(x, y)
        self.view.mouse_up(x, y)
        self.view.frame()

    def test_asks_for_fresh_usage_when_opened(self):
        self.assertEqual(self.controller.calls[0], ("refresh", {"ifOlderThan": 60}))

    def test_swap_button_switches_and_shows_progress(self):
        self.click("swap:claude-2")
        self.assertIn(("swap", {"id": "claude-2"}), self.controller.calls)
        self.assertEqual(self.view.ui.pending, "claude-2")
        self.assertIn("pending", self.host.timers)
        landed = state(accounts=[account(1, "claude"), account(2, "claude", active=True), account(1, "codex", active=True)])
        self.view.set_state(landed)
        self.assertIsNone(self.view.ui.pending)

    def test_no_swap_button_on_the_account_in_use(self):
        self.assertFalse(any(h[1] == "swap:claude-1" for h in self.view.page_hits))

    def test_settings_menu_toggles_preferences(self):
        self.click("settings")
        self.assertEqual(self.view.ui.menu, "settings")
        self.click("set:afk")
        self.assertIn(("preferences", {"autoSwap": True, "afk": True}), self.controller.calls)
        self.click("set:nameMode")
        self.assertIn(("names", {"on": True}), self.controller.calls)

    def test_jev_key_field_is_masked_and_saved_on_enter(self):
        self.view.set_state(state(jevCompact=True, jevKey=None))
        self.click("settings")
        self.click("name:jevkey")
        self.assertEqual(self.view.ui.editing[0], "jevkey")
        self.host.paste = "sk-or-v1-abc\n"
        self.view.key("v", ctrl=True)
        self.assertEqual(self.view.ui.editing[1], "sk-or-v1-abc")  # the stray newline is gone
        self.view.frame()
        self.view.key("enter")
        self.assertIn(("jevKey", {"key": "sk-or-v1-abc"}), self.controller.calls)
        self.assertIsNone(self.view.ui.editing)

    def test_a_saved_jev_key_shows_key_set_and_is_removed_on_the_second_click(self):
        self.view.set_state(state(jevCompact=True, jevKey="file"))
        self.click("settings")
        hits = [a for _, h in self.view.overlay_hits for _, a, _ in h]
        self.assertNotIn("name:jevkey", hits)  # nothing to type into: the saved key is never shown
        self.click("jevkey-clear:")
        self.assertFalse(any(c[0] == "jevKey" for c in self.controller.calls))  # the first click only asks
        self.assertTrue(self.view.ui.jev_confirm)
        self.click("set:nameMode")  # anything else cancels the question
        self.assertFalse(self.view.ui.jev_confirm)
        self.click("jevkey-clear:")
        self.click("jevkey-clear:")  # Confirm
        self.assertIn(("jevKey", {"key": None}), self.controller.calls)
        self.assertFalse(self.view.ui.jev_confirm)
        self.view.set_state(state(jevCompact=True, jevKey=None))  # removed: the field comes back, empty
        self.view.frame()
        self.assertIn("name:jevkey", [a for _, h in self.view.overlay_hits for _, a, _ in h])

    def test_closing_settings_cancels_the_remove_question(self):
        self.view.set_state(state(jevCompact=True, jevKey="file"))
        self.click("settings")
        self.click("jevkey-clear:")
        self.view.mouse_up(5, 5)  # a click on nothing closes the menu
        self.assertFalse(self.view.ui.jev_confirm)

    def test_jev_key_field_only_shows_with_jev_compaction_on(self):
        self.view.set_state(state(jevCompact=False))
        self.click("settings")
        self.assertFalse(any(a == "name:jevkey" for _, hits in self.view.overlay_hits for _, a, _ in hits))
        self.view.set_state(state(jevCompact=True, jevKey="env"))
        self.view.frame()
        self.assertFalse(any(a == "name:jevkey" for _, hits in self.view.overlay_hits for _, a, _ in hits))  # set elsewhere

    def test_auto_jev_compact_shows_under_jev_compaction_while_it_is_on(self):
        self.view.set_state(state(jevCompact=False))
        self.click("settings")
        self.assertFalse(any(a == "set:jevAuto" for _, hits in self.view.overlay_hits for _, a, _ in hits))
        self.view.set_state(state(jevCompact=True, jevAuto=True, jevKey=None))
        self.view.frame()
        self.click("set:jevAuto")
        self.assertIn(("jevAuto", {"on": False}), self.controller.calls)

    def test_card_hints_are_shortened_not_cut_off(self):
        ago = "1h 20m"
        options = [f"Numbers from {ago} ago · checking", f"{ago} ago · checking", f"{ago} old"]
        wide = vr.text_w(options[0], 12) + 1
        self.assertEqual(vr.best_fit(options, 12, wide), options[0])
        # a card with Swap and Remove beside it has less room: the second, shorter one, whole
        room = vr.text_w(options[1], 12) + 1
        self.assertEqual(vr.best_fit(options, 12, room), options[1])
        self.assertEqual(vr.best_fit(options, 12, vr.text_w(options[2], 12) + 1), options[2])
        self.assertTrue(vr.best_fit(options, 12, 20).endswith("…"))  # only when nothing fits

    def test_mod_row_shows_its_whole_state(self):
        for status in ("installed", "active", "missing", "installing"):
            lines, _, height = vr.mod_row({"mod": {"status": status}})
            self.assertEqual(" ".join(lines), vr.MOD_TEXT[status][0])  # nothing cut off
            self.assertEqual(height, 42 + 16 * len(lines))
        lines, _, _ = vr.mod_row({"mod": {"status": "error", "text": "Claude Code not found"}})
        self.assertEqual(" ".join(lines), "Claude Code not found")
        self.assertEqual(vr.MOD_NAME, "Claude Code Status mod")

    def test_settings_installs_the_claude_code_mod(self):
        self.view.set_state(state(mod={"status": "missing"}))
        self.click("settings")
        self.click("mod:install")
        self.assertIn(("installMod", {}), self.controller.calls)
        self.assertFalse(any(a == "mod:uninstall" for _, hits in self.view.overlay_hits for _, a, _ in hits))  # nothing to uninstall

    def test_settings_uninstalls_an_installed_claude_code_mod(self):
        self.view.set_state(state(mod={"status": "active"}))
        self.click("settings")
        self.click("mod:uninstall")
        self.assertIn(("uninstallMod", {}), self.controller.calls)

    def test_remove_asks_first(self):
        self.view.mouse_move(700, 200)  # over the second Claude card: its Remove button fades in
        self.view.frame()
        self.view.motion.settle()
        self.view.frame()
        self.click("remove:claude-2")
        self.assertFalse(any(c[0] == "remove" for c in self.controller.calls))
        self.click("remove-yes:claude-2")
        self.assertIn(("remove", {"id": "claude-2"}), self.controller.calls)

    def hover_card(self, account_id):
        item = next(i for i in self.view.items if i[1] == "card:" + account_id)
        self.view.mouse_move(item[2] + 30, item[3] + 60 - self.view.scroll)
        self.view.frame()
        self.view.motion.settle()
        self.view.frame()

    def hits(self, prefix):
        return [h[1] for h in self.view.page_hits if h[1].startswith(prefix)]

    def test_new_window_only_with_separate_accounts_per_window_on(self):
        self.hover_card("claude-2")
        self.assertIn("remove:claude-2", self.hits("remove:"))
        self.assertEqual(self.hits("openWindow:"), [])  # the setting is off: no per-window button on any card
        self.view.set_state(state(perWindow=True))
        self.view.frame()
        self.hover_card("claude-2")
        self.assertEqual(self.hits("openWindow:"), ["openWindow:claude-2"])
        self.click("openWindow:claude-2")
        self.assertIn(("openWindow", {"id": "claude-2"}), self.controller.calls)

    def test_no_new_window_on_an_expired_or_spent_account(self):
        # "Login expired · Sign in again" sits where "New window" would fade in: only the sign-in is offered
        expired = account(2, "claude", status="Login expired; sign in again")
        self.view.set_state(state(perWindow=True, accounts=[account(1, "claude", active=True), expired]))
        self.view.frame()
        self.hover_card("claude-2")
        self.assertEqual(self.hits("openWindow:"), [])
        self.assertEqual(self.hits("relogin:"), ["relogin:claude-2"])
        spent = account(2, "claude", eligible=False)  # nor on an account whose limit is reached
        self.view.set_state(state(perWindow=True, accounts=[account(1, "claude", active=True), spent]))
        self.view.frame()
        self.hover_card("claude-2")
        self.assertEqual(self.hits("openWindow:"), [])

    def test_windows_list_says_how_to_start_when_on_and_empty(self):
        self.assertFalse(any(i[0] == "windows" for i in self.view.items))  # off: nothing about windows
        self.view.set_state(state(perWindow=True))
        self.view.frame()
        self.assertTrue(any(i[0] == "windows" for i in self.view.items))
        self.assertIn("run claude", " ".join(vr.no_window_lines(state(perWindow=True), 900)))
        taken = state(perWindow=True, accounts=[account(1, "claude", active=True), account(2, "claude", eligible=False)])
        self.assertIn("main account", " ".join(vr.no_window_lines(taken, 900)))  # nothing free: it starts on the main one

    def test_pick_a_window_then_an_account_for_it(self):
        windows = [{"id": "window-0000000a", "number": 1, "accountId": "claude-3", "cwd": "/x/proj", "model": "Opus"}]
        accounts = [account(1, "claude", active=True), account(2, "claude"), account(3, "claude", pinned=True, window=1),
                    account(1, "codex", active=True)]
        self.view.set_state(state(perWindow=True, windows=windows, accounts=accounts))
        self.view.frame()
        self.assertEqual(self.hits("swapWindow:"), [])
        self.click("window:window-0000000a")
        self.assertEqual(self.view.ui.window_number, 1)
        self.assertIn(("highlightWindow", {"window": "window-0000000a"}), self.controller.calls)
        # any Claude account but its own (the main one puts it back on the main account); never Codex
        self.assertEqual(sorted(self.hits("swapWindow:")), ["swapWindow:claude-1", "swapWindow:claude-2"])
        self.view.key("escape")  # changed my mind
        self.view.frame()
        self.assertIsNone(self.view.ui.window)
        self.assertEqual(self.hits("swapWindow:"), [])
        self.click("window:window-0000000a")
        self.click("swapWindow:claude-2")
        self.assertIn(("swapWindow", {"window": "window-0000000a", "id": "claude-2"}), self.controller.calls)
        self.assertIsNone(self.view.ui.window)

    def test_windows_show_the_session_title_folder_and_model(self):
        self.assertEqual(vr.folder_name("C:\\Users\\me\\code\\proj\\"), "proj")
        self.assertEqual(vr.folder_name(str(vr.Path.home())), "~")  # not the user's name
        self.assertEqual(vr.folder_name(""), "")
        windows = [{"id": "window-0000000a", "number": 1, "accountId": "claude-2", "cwd": "/x/proj", "model": "Opus",
                    "title": "Fix the login bug"},
                   {"id": "window-0000000b", "number": 2, "accountId": None, "cwd": "", "model": None}]
        c, texts = vr.Canvas(vr.Image.new("RGBA", (900, 600)), 1, vr.BG), []
        draw_text = c.text
        c.text = lambda x, y, value, *args, **kwargs: (texts.append(value), draw_text(x, y, value, *args, **kwargs))[1]
        vr.windows_content(c, state(perWindow=True, windows=windows), 900, self.view.ui)
        shown = " | ".join(t for t in texts if t)
        self.assertIn("Fix the login bug", shown)
        self.assertIn("Window 1 · proj · Opus", shown)  # the number the account cards use, then folder and model
        self.assertIn("Window 2", shown)  # no title yet: its number

    def test_rename_in_name_mode(self):
        self.view.set_state(state(nameMode=True))
        self.view.frame()
        self.click("name:claude-2")
        for ch in "Work":
            self.view.char(ch)
        self.view.key("enter")
        self.assertIn(("rename", {"id": "claude-2", "name": "Work"}), self.controller.calls)

    def test_renewal_date_editor_saves_the_picked_day(self):
        self.click("renew:claude-2")
        self.assertIsNotNone(self.view.ui.editor)
        self.click("ed-kind:ends")
        self.click("ed-day:15")
        self.click("ed-save")
        name, body = self.controller.calls[-1]
        self.assertEqual(name, "subscription")
        self.assertTrue(body["ends"])
        self.assertEqual(time.localtime(body["at"]).tm_mday, 15)
        self.assertIsNone(self.view.ui.editor)

    def test_errors_become_toasts(self):
        view = fullview.FullView(Controller(fail="swap"), self.host, state())
        view.resize(960, 900, 1.0)
        view.frame()
        view.activate("swap:claude-2")
        self.assertIsNone(view.ui.pending)
        self.assertEqual(view.toast_list[-1][:2], ("An operation is already running", "error"))

    def test_scrolls_within_the_page(self):
        many = state(accounts=[account(i, "claude") for i in range(12)])
        self.view.set_state(many)
        self.view.wheel(10_000)
        self.view.motion.settle()
        self.view.frame()
        self.assertEqual(self.view.scroll, self.view.max_scroll())
        self.assertGreater(self.view.scroll, 0)
        self.view.wheel(-10_000)
        self.view.motion.settle()
        self.view.frame()
        self.assertEqual(self.view.scroll, 0)

    def test_a_wheel_notch_glides_and_a_trackpad_moves_at_once(self):
        self.view.set_state(state(accounts=[account(i, "claude") for i in range(12)]))
        self.view.motion.settle()
        clock = [time.perf_counter()]
        with unittest.mock.patch.object(fullview.time, "perf_counter", lambda: clock[0]):
            self.view.wheel(vr.SCROLL_STEP)
            self.view.wheel(vr.SCROLL_STEP)  # a second notch before the first got there: goes on from there
            self.assertEqual(self.view.scroll, 0)  # nothing moves before the next frame
            seen = []
            for _ in range(40):  # cards scrolling into view for the first time rise in too
                clock[0] += 1 / 60
                self.view.frame()
                seen.append(self.view.scroll)
                self.assertEqual(round(self.view.scroll * self.view.scale, 6) % 1, 0)  # on a device pixel
        self.assertEqual(seen, sorted(seen))
        self.assertGreater(len(set(seen)), 5)  # many small steps, not one jump
        self.assertEqual(seen[-1], 2 * vr.SCROLL_STEP)
        self.assertNotIn("anim", self.host.timers)  # and then it rests
        self.view.wheel(-30, glide=False)
        self.view.frame()
        self.assertEqual(self.view.scroll, 2 * vr.SCROLL_STEP - 30)

    def test_the_page_getting_shorter_brings_the_scroll_back(self):
        self.view.set_state(state(accounts=[account(i, "claude") for i in range(12)]))
        self.view.wheel(10_000, glide=False)
        self.view.frame()
        self.view.set_state(state())
        self.view.frame()
        self.assertEqual(self.view.scroll, self.view.max_scroll())
        self.assertEqual(self.view.scroll_to, self.view.max_scroll())

    def test_moving_rows_in_place_matches_a_copy(self):
        from PIL import Image
        image = Image.effect_noise((37, 300), 60).convert("RGB")
        for shift in (1, 5, 95, 96, 97, 200, 299, -1, -5, -96, -97, -200, -299):
            moved = image.copy()
            fullview.shift_rows(moved, shift)
            expect = image.copy()
            if shift > 0:
                expect.paste(image.crop((0, shift, 37, 300)), (0, 0))
            else:
                expect.paste(image.crop((0, 0, 37, 300 + shift)), (0, -shift))
            self.assertEqual(moved.tobytes(), expect.tobytes(), shift)

    def test_unchanged_cards_are_not_redrawn(self):
        before = {key: tile for key, (_, tile) in self.view.tiles.items()}
        self.view.mouse_move(700, 200)  # hover one card
        self.view.frame()
        redrawn = [key for key, (_, tile) in self.view.tiles.items() if before.get(key) is not tile]
        self.assertEqual(redrawn, ["card:claude-2"])

    def test_animates_only_while_something_moves(self):
        self.view.frame()
        self.assertIn("anim", self.host.timers)  # cards rising in, bars filling
        self.view.motion.settle()
        self.view.frame()
        self.assertNotIn("anim", self.host.timers)  # at rest: no frames at all
        self.view.mouse_move(700, 200)
        self.view.frame()
        self.assertIn("anim", self.host.timers)  # the hover fades in

    def test_a_running_animation_timer_is_left_running(self):
        """Windows' timer repeats; setting it again each frame restarted its wait, and frames
        came every other timer tick (about 32 a second instead of 64)."""
        sets = []
        self.host.timers.pop("anim", None)
        set_timer = self.host.set_timer
        self.host.set_timer = lambda name, ms: (sets.append((name, ms)), set_timer(name, ms))
        for _ in range(5):
            self.view.frame()
        self.assertEqual([s for s in sets if s[0] == "anim"], [("anim", fullview.ANIM_MS)])
        self.assertLess(fullview.ANIM_MS, 15.625)  # Windows' timer tick
        del self.host.timers["anim"]  # a host whose timers fire once (Linux): set again
        self.view.frame()
        self.assertIn("anim", self.host.timers)

    def test_cards_drawn_along_their_edges_match_a_whole_blend(self):
        """A card's border and its blend over the shadow are drawn only near its edges; the
        result must be the same as blending all of it, in use, spent, hovered and at any scale."""
        from PIL import Image
        accounts = [account(1, "claude", active=True), account(2, "codex", eligible=False),
                    account(3, "claude", status="rate limited")]
        ui = fullview.UI()
        for scale in (1.0, 1.25, 1.5, 2.0):
            for data in accounts:
                for fade in (0.0, 0.5, 1.0):
                    ui.fades = {"card:" + data["id"]: fade}
                    tile = vr.draw_card(data, 400, 300, scale, ui, False, True, False)
                    m = round(vr.SHADOW * scale)
                    body = Image.new("RGB", (round(400 * scale), round(300 * scale)), vr.SURFACE)
                    _, _, border, spent = vr.card_content(vr.Canvas(body, scale, vr.SURFACE), data, 400, 300, ui, False, True, False)
                    card = body.convert("RGBA")
                    card.paste(border[:3], (0, 0), vr.ring_alpha(body.width, body.height, round(vr.RADIUS * scale),
                                                                 max(1, round(scale)), border[3]))
                    card.putalpha(vr.rr_alpha(body.width, body.height, round(vr.RADIUS * scale), 184 if spent else 255))
                    whole = vr.shadow(400, 300, scale).copy()
                    whole.alpha_composite(card, (m, m))
                    self.assertEqual(tile.image.tobytes(), whole.tobytes(), (scale, data["id"], fade))

    def test_cards_put_on_the_page_match_a_whole_blend(self):
        """A card's opaque middle is copied onto the page and only its edges and shadow are
        blended: the page must come out as blending all of it, wherever the card sits in the
        area being drawn (fully in it, cut off on any side, or only its shadow showing)."""
        from PIL import Image
        accounts = [account(1, "claude", active=True), account(2, "codex", eligible=False)]
        ui = fullview.UI()
        for scale in (1.0, 1.5, 2.0):
            for data in accounts:
                tile = vr.draw_card(data, 400, 300, scale, ui, False, True, False)
                self.assertEqual(tile.solid is None, not data["eligible"], data["id"])  # spent: see-through
                if tile.solid:
                    middle = tile.image.crop(tile.solid).getchannel("A").getextrema()
                    self.assertEqual(middle, (255, 255))
                w, h = tile.width, tile.height
                for x, y, rw, rh in ((10, 10, w + 20, h + 20), (-w // 2, -h // 3, w, h), (w // 3, h // 2, w, h),
                                     (-30, 5, 200, h + 10), (-w + 10, -h + 10, 100, 100), (5, -h // 2, w // 2, 40)):
                    fast = Image.new("RGB", (rw, rh), vr.BG)
                    whole = fast.copy()
                    vr.paste_tile(fast, tile, x, y)
                    whole.paste(tile.image, (x, y), tile.image)
                    self.assertEqual(fast.tobytes(), whole.tobytes(), (scale, data["id"], x, y))

    def test_memory_lets_go_of_fonts_a_while_after_the_last_window_closes(self):
        """While a full view is open its fonts and labels stay (no hiccup on its next frame).
        Closing it schedules their release; a window open when it comes keeps them. Released,
        drawing again gives the same pixels."""
        import weakref
        from account_switcher import flyout_render as fr, memory
        others = unittest.mock.patch.object(fullview.FullView, "open_views", weakref.WeakSet())  # other tests' views
        others.start()
        self.addCleanup(others.stop)
        before = fr.render(state(), None, 1.5)[0].tobytes()
        with unittest.mock.patch.object(memory, "_schedule_release") as scheduled:
            view = fullview.FullView(unittest.mock.Mock(), Host(), state())
            view.resize(1000, 700, 1.5)
            view.frame()
            memory.trim()
            scheduled.assert_not_called()
            memory.release()  # a release due now finds the window open
            self.assertGreater(fr.font.cache_info().currsize, 0)
            self.assertTrue(fr._glyphs)
            view.close()
            memory.trim()
            scheduled.assert_called_once()
        self.assertGreater(fr.font.cache_info().currsize, 0)  # kept until the release comes
        memory.release()
        self.assertEqual(fr.font.cache_info().currsize, 0)
        self.assertFalse(fr._glyphs)
        self.assertEqual(fr.frame.cache_info().currsize, 0)
        self.assertEqual(fr.render(state(), None, 1.5)[0].tobytes(), before)

    def test_big_shapes_drawn_in_bands_match_a_whole_mask(self):
        """A menu's background and outline are drawn from their top and bottom rows' mask and
        filled in between; the pixels must be those of pasting through the whole mask."""
        import random
        from PIL import Image
        rng = random.Random(3)
        for _ in range(120):
            scale = rng.choice((1.0, 1.25, 1.5, 1.75, 2.0))
            box = (rng.uniform(-20, 30), rng.uniform(-20, 30), rng.uniform(60, 700), rng.uniform(60, 600))
            r, alpha, width = rng.choice((0, 1, 3, 10, 11, 50)), rng.choice((255, 128, 40)), rng.choice((1, 1.5, 3))
            origin = rng.choice(((0, 0), (13, 7)))
            for kind in ("rect", "outline"):
                drawn = []
                for big in (vr.BIG_MASK, 10 ** 12):
                    image = Image.new("RGB", (900, 800), (30, 60, 90))
                    canvas = vr.Canvas(image, scale, vr.BG, origin=origin)
                    with unittest.mock.patch.object(vr, "BIG_MASK", big):
                        if kind == "rect":
                            canvas.rect(*box, r, (200, 100, 50, alpha))
                        else:
                            canvas.outline(*box, r, (200, 100, 50, alpha), width)
                    drawn.append(image.tobytes())
                self.assertEqual(drawn[0], drawn[1], (kind, scale, box, r, alpha, width, origin))

    def test_bars_fill_from_empty_then_follow_changes(self):
        motion = self.view.motion
        bar = ("bar", ("claude-2", "five_hour"))
        self.assertIn(bar, motion.runs)
        self.assertEqual(motion.runs[bar][:2], (0.0, 60))  # from empty to 60% left
        motion.settle()
        changed = state()
        changed["accounts"][1]["windows"][0]["used"] = 90
        self.view.set_state(changed)
        self.view.frame()
        self.assertEqual(motion.runs[bar][:2], (60, 10))

    def test_closing_frees_the_tiles(self):
        self.view.close()
        self.assertEqual(self.view.tiles, {})

    def test_frame_is_window_sized(self):
        self.view.resize(800, 600, 1.5)
        image = self.view.frame()
        self.assertEqual(image.size, (1200, 900))


class HelperTests(unittest.TestCase):
    def test_redact_hides_the_whole_email(self):
        shown = vr.redact("someone@example.com")
        self.assertNotIn("@", shown)
        self.assertNotIn("example", shown)
        self.assertEqual(vr.redact(""), "")

    def test_columns_follow_the_width(self):
        self.assertEqual(vr.columns_for(960)[0], 2)
        self.assertEqual(vr.columns_for(600)[0], 1)

    def test_credits_line(self):
        self.assertEqual(vr.credits_items({"credits": {"kind": "credits", "balance": 12.5, "resets": 2}}),
                         [("Credits", "12.5"), ("Usage limit resets", "2")])


if __name__ == "__main__":
    unittest.main()


class HostTimerTests(unittest.TestCase):
    def test_windows_host_knows_every_timer_the_view_uses(self):
        """The Win32 host maps timer names to ids; a missing one broke every paint once (a white window)."""
        import ast
        import re
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent / "account_switcher"
        used = set(re.findall(r'(?:set_timer|kill_timer|has_timer)\("(\w+)"', (root / "fullview.py").read_text()))
        tree = ast.parse((root / "fullview_win.py").read_text())
        timers = next(ast.literal_eval(node.value) for node in tree.body
                      if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "TIMERS")
        self.assertTrue(used)
        self.assertEqual(used - set(timers), set())

    @unittest.skipUnless(__import__("sys").platform == "win32", "Windows")
    def test_a_64_bit_monitor_handle_still_places_the_window(self):
        """Windows 10 gave an HMONITOR above 2**32: an untyped GetDpiForMonitor raised and the window never opened."""
        from account_switcher import flyout, fullview_win
        handle = unittest.mock.Mock(return_value=0x1_0001_0001)
        with unittest.mock.patch.object(flyout.user32, "MonitorFromPoint", handle), \
                unittest.mock.patch.object(fullview_win.user32, "MonitorFromPoint", handle):
            fullview_win.FullViewWindow(None).placement()  # no OverflowError


class ClockTests(unittest.TestCase):
    def test_24_hour_setting_overrides_the_system(self):
        stamp = time.mktime((2026, 9, 27, 14, 30, 0, 0, 0, -1))
        try:
            vr.CLOCK_24 = True
            self.assertEqual(vr.clock(stamp), "14:30")
            vr.CLOCK_24 = False
            self.assertEqual(vr.clock(stamp), "2:30 PM")
        finally:
            vr.CLOCK_24 = None

    def test_setting_is_saved_by_the_controller(self):
        from account_switcher.web import Controller as Real
        controller = Real()
        try:
            controller.action("clock", {"on": True})
            self.assertTrue(controller.snapshot()["clock24"])
            controller.action("clock", {"on": False})
            self.assertFalse(controller.snapshot()["clock24"])
        finally:
            controller.close()


class IncrementalDrawingTests(unittest.TestCase):
    """Redrawing only what changed must give exactly the pixels of a whole redraw."""

    def test_every_frame_matches_a_whole_redraw(self):
        from account_switcher.web import Controller
        clock = [1000.0]
        controller = Controller()
        try:
            with unittest.mock.patch.object(fullview.time, "perf_counter", lambda: clock[0]), \
                    unittest.mock.patch.object(fullview.time, "monotonic", lambda: clock[0]):  # toasts fade by it
                views = []
                for incremental in (True, False):
                    view = fullview.FullView(controller, Host(), controller.snapshot())
                    view.resize(900, 600, 1.25)
                    view.incremental = incremental
                    views.append(view)

                def step(n, seconds=0.04):
                    for _ in range(n):
                        clock[0] += seconds
                        state = controller.snapshot()
                        frames = []
                        for view in views:
                            view.set_state(state)
                            frames.append(view.frame().tobytes())
                        self.assertEqual(frames[0], frames[1])

                step(25)  # rising in
                cards = [item for item in views[0].items if item[0] == "card"]
                for _, _, x, y, w, h, _ in cards[:3]:
                    for view in views:
                        view.mouse_move(x + w / 2, y + h / 2 - view.scroll)
                    step(6)
                    for view in views:
                        view.mouse_move(x + w * 0.85, y + h - 40 - view.scroll)
                    step(5)
                account = controller.gateway.router.current("claude")
                account.five_hour = min(100, account.five_hour + 8)  # usage goes up: bars and % animate
                step(15)
                for view in views:
                    view.activate("settings")
                step(8)
                for view in views:
                    view.activate("settings")
                    view.wheel(100)
                step(8)
                self.assertIsNotNone(views[0].last_page)
                page = views[0].last_page[2]
                for notches in (3, -1, 2, -4):  # scrolling: the page is moved, not drawn again
                    for view in views:
                        view.wheel(notches * vr.SCROLL_STEP)
                        view.mouse_move(450, 300)  # hovering whatever passes under the pointer
                    step(7, 0.012)
                self.assertGreater(views[0].max_scroll(), 0)
                self.assertIs(views[0].last_page[2], page)
                for menu in ("settings", "add"):  # menus fade in over the page, rows hover, a toast comes and goes
                    for view in views:
                        view.activate(menu)
                    step(4, 0.03)
                    for view in views:
                        view.toast("Swapped to another account", "ok")
                    step(3, 0.03)
                    rows = [box for box, hits in views[0].overlay_hits for box, action, cursor in hits][:4]
                    for x, y, w, h in rows:
                        for view in views:
                            view.mouse_move(x + w / 2, y + h / 2)
                        step(3, 0.03)
                    for view in views:
                        view.wheel(-vr.SCROLL_STEP)  # the page scrolls under the menu (Settings stays open)
                    step(6, 0.03)
                    for view in views:
                        if view.ui.menu == menu:  # a scroll closes the Add menu (whether the page can scroll depends on its height)
                            view.activate(menu)
                    step(3, 0.03)
                for view in views:
                    view.toast("Something failed", "error")
                step(8, 0.03)
                clock[0] += 7  # the toasts fade out and go
                step(8, 0.03)
                self.assertIsNone(views[0].shown)
        finally:
            controller.close()
