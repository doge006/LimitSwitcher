The app offers it in Settings → **Update to 1.5.0** (or download below).

## Added: pace, usage alerts and a 7-day chart

- **Pace:** each limit in the full view and `/limits` shows where it's heading at the rate it has been used since its window began, like "At this pace, out by 3:10 PM" (in amber) or "~40% left at reset".
- **Usage alerts** (Settings, on by default): a notification, and a toast in Claude Code with the mod, when the account in use passes 75% and 90% of a limit, and when a 5-hour limit that had passed 75% resets. Each comes once per window.
- **7-day chart:** each card in the full view shows how much of the weekly limit each day used. The app keeps a sample every 10 minutes for 8 days (`history.json` in the data folder).

## Changed: one account per provider

With one account per provider there's nothing to switch to, so Auto swap, Wait for a near reset and Separate accounts per window are hidden in the panel, menus, Settings and tooltip. Auto resume reads "Continue the session once the limit resets".

## Changed: smoother, lighter and smaller

- The full view and the panel open faster. The Claude and Codex logos are kept at 128 px, where they were 937 and 640 px and were decoded and shrunk every time a window opened.
- Hovering, scrolling and cards rising in the full view take less time per frame. Each card's solid middle is copied onto the page, and only its rounded edges and shadow are blended.
- Less memory once windows close. Two minutes after the last one closes, the fonts, labels and panel outline kept for drawing them are let go, and a window opened again before then still opens at once.
- The Windows install is about 8 MB smaller. The build leaves out parts of Pillow and Python the app never loads (AVIF and WebP images, colour profiles, SQLite, bzip2, xz).

## Fixed: a wrong "Weekly · Fable" row

A "Weekly · Fable" row could appear with another figure under Fable's name. When Claude listed no Fable limit, the app read `seven_day_overage_included` as one. Only the per-model limits Claude names are shown now.

## Validation

- **Tests:** new tests cover the pace, alerts, history and one-account mode, the card blending (pixel-identical to a full blend), letting go of memory after windows close, and the app's drawing with the left-out modules blocked. The full suite passes.
- **Windows:** the release workflow's build and test run (install, update over a running copy, uninstall) passes.

## Download

| | |
|---|---|
| **Windows** | `LimitSwitcher-Setup.exe` |
