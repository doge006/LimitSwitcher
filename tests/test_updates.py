import unittest
from unittest import mock

from account_switcher import updates, version
from account_switcher.web import Controller


class VersionTests(unittest.TestCase):
    def test_newer(self):
        self.assertTrue(version.newer("v1.0.1", "1.0.0"))
        self.assertTrue(version.newer("1.10.0", "1.9.9"))
        self.assertFalse(version.newer("1.0.0", "1.0.0"))
        self.assertFalse(version.newer("v0.9", "1.0.0"))
        self.assertFalse(version.newer("", "1.0.0"))


class UpdateCheckTests(unittest.TestCase):
    def release(self, tag):
        return {"version": tag, "url": "https://example.invalid/r", "setup": "https://example.invalid/LimitSwitcher-Setup.exe", "notes": ""}

    def test_newer_release_is_available(self):
        with mock.patch.object(updates, "latest_release", return_value=self.release("99.0.0")):
            state = updates.check()
        self.assertTrue(state["available"])
        self.assertEqual(state["latest"], "99.0.0")

    def test_same_version_is_up_to_date(self):
        with mock.patch.object(updates, "latest_release", return_value=self.release(version.VERSION)):
            self.assertFalse(updates.check()["available"])

    def test_offline_is_an_error_not_a_crash(self):
        with mock.patch.object(updates, "latest_release", side_effect=OSError("offline")):
            state = updates.check()
        self.assertFalse(state["available"])
        self.assertEqual(state["error"], "Couldn't reach GitHub")

    def test_controller_announces_a_new_version_once(self):
        controller = Controller()
        seen = []
        controller.on_update_available = seen.append
        try:
            with mock.patch.object(updates, "latest_release", return_value=self.release("99.0.0")):
                controller.check_updates()
                controller.check_updates()
            self.assertEqual(seen, ["99.0.0"])
            self.assertTrue(controller.snapshot()["update"]["available"])
        finally:
            controller.close()

    def test_a_failed_check_keeps_an_update_already_found(self):
        controller = Controller()
        try:
            with mock.patch.object(updates, "latest_release", return_value=self.release("99.0.0")):
                controller.check_updates()
            with mock.patch.object(updates, "latest_release", side_effect=OSError("offline")):
                self.assertFalse(controller.check_updates())
            self.assertTrue(controller.snapshot()["update"]["available"])  # still offered while offline
            self.assertTrue(controller.snapshot()["update"]["error"])
        finally:
            controller.close()

    def test_updates_are_checked_every_two_hours_and_a_failure_retries_sooner(self):
        from account_switcher import web
        self.assertEqual(web.update_wait(True, 0), 2 * 3600)
        self.assertEqual(web.update_wait(False, 1), 300)          # no network yet after boot: soon again
        self.assertEqual(web.update_wait(False, web.UPDATE_RETRIES), 300)
        self.assertEqual(web.update_wait(False, web.UPDATE_RETRIES + 1), 2 * 3600)  # then the normal rhythm

    def test_the_watcher_checks_at_once_and_stops_when_the_app_closes(self):
        import threading
        controller = Controller()
        called = threading.Event()
        controller.check_updates = lambda announce=True: called.set() or True
        try:
            controller.watch_updates()
            self.assertTrue(called.wait(5))  # the launch check
        finally:
            controller.close()


class UpdateInstallTests(unittest.TestCase):
    def test_windows_silent_install_force_closes_blocking_apps(self):
        import io
        from pathlib import Path
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            fake_response = mock.MagicMock()
            fake_response.__enter__.return_value = io.BytesIO(b"MZ")
            with mock.patch.object(updates, "install_kind", return_value="installer"), \
                 mock.patch.object(updates.sys, "platform", "win32"), \
                 mock.patch.object(updates, "urlopen", return_value=fake_response), \
                 mock.patch.object(updates.tempfile, "gettempdir", return_value=tmp), \
                 mock.patch("account_switcher.vault.data_dir", return_value=Path(tmp)), \
                 mock.patch.object(updates.subprocess, "Popen") as popen:
                error = updates.install({"latest": "1.5.0", "setup": "https://example.invalid/LimitSwitcher-Setup.exe"})
        self.assertIsNone(error)
        cmd = popen.call_args.args[0]
        self.assertIn("/VERYSILENT", cmd)
        self.assertIn("/SUPPRESSMSGBOXES", cmd)
        self.assertIn("/FORCECLOSEAPPLICATIONS", cmd)

    def test_inno_setup_script_handles_suspended_python_processes(self):
        from pathlib import Path
        iss = (Path(__file__).resolve().parent.parent / "scripts" / "LimitSwitcher.iss").read_text(encoding="utf-8")
        self.assertIn("CloseApplications=force", iss)
        self.assertIn("Win32_Process", iss)
        self.assertIn("CommandLine", iss)


if __name__ == "__main__":
    unittest.main()
