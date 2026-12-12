The app offers it in Settings → **Update to 1.5.1** (or download below).

## Fixed: silent Windows updates aborting on stuck helper processes

An orphaned or suspended Claude Code helper (`statusline.py` or Auto resume hook) holding `runtime\python.exe` had no `ExecutablePath` / `MainModule`, so the installer's cleanup skipped it and RestartManager aborted the silent update.

- The installer now queries `Win32_Process` and matches `CommandLine` as well as `ExecutablePath` when stopping this copy's `python.exe` / `pythonw.exe` helpers.
- The installer uses `CloseApplications=force` and the in-app updater passes `/FORCECLOSEAPPLICATIONS`, so console or suspended helpers holding files in the install folder are force-closed instead of aborting the update.

## Validation

- **Tests:** regression tests in `tests/test_updates.py` verify `/FORCECLOSEAPPLICATIONS` and the Inno Setup script changes.
- **Windows:** the release workflow's build and test run (install, update over a running copy, uninstall) passes.

## Download

| | |
|---|---|
| **Windows** | `LimitSwitcher-Setup.exe` |
