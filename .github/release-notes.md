The app offers it in Settings → **Update to 1.5.2** (or download below).

## Fixed: the Claude Code mod's status line coming back after Uninstall

Claude Code sessions open since before the uninstall keep the mod until `/reload-plugins`. Their next report made the app think the mod was in use again, so it put its status line back within seconds, and the next app update could install the mod again.

- The app now remembers the uninstall, also across restarts, and ignores reports from those sessions. Installing the mod again turns it back on.
- **If you uninstalled the mod in 1.5.1 or earlier:** this update may install it once more, because the older version didn't remember. Click **Uninstall** again in Settings.
- If you use more than one Claude config folder (`CLAUDE_CONFIG_DIR`), the app only manages one of them. Remove a copied `statusLine` from the others' `settings.json` yourself.

## Validation

- **Tests:** regression tests in `tests/test_mod.py` cover the uninstall with a session still open, an app restart, and installing again.
- **Windows:** the release workflow's build and test run (install, update over a running copy, uninstall) passes.

## Download

| | |
|---|---|
| **Windows** | `LimitSwitcher-Setup.exe` |
