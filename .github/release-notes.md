The app offers it in Settings → **Update to 1.4.28** (or download below).

## Added: uninstall the Claude Code Status mod

Settings showed only **Reinstall** once the mod was installed. An **Uninstall** button now sits beside it. It removes both plugins (`limitswitcher` and `jev-compact`) with Claude Code's own `claude plugin uninstall` and puts your own status line back. Open sessions drop the mod after `/reload-plugins`.

## Changed: you set renewal dates yourself

The automatic renewal detection guessed (Claude's was an estimate from the subscription start date) and asked the providers' account endpoints once a day. It is gone. Click **Set renewal date** on a card, pick the day and choose Renews or Ends. A renewal date that passes moves on to the same day next month. **Clear** removes it. Dates you already set by hand are kept; detected ones no longer show.

## Validation

- **Tests:** new tests cover uninstalling (both plugins removed, a missing plugin is fine, a real failure is reported), the Settings button, manual-only dates (no profile or account-check requests) and the monthly roll-forward. The full suite passes except for the one mod process test error, which also occurs without these changes.

## Download

| | |
|---|---|
| **Windows** | `LimitSwitcher-Setup.exe` |
