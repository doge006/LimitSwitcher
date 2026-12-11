# Using LimitSwitcher

- [Your accounts](#your-accounts)
- [Separate accounts per window](#separate-accounts-per-window)
- [Auto swap and Auto resume](#auto-swap-and-auto-resume)
- [The tray (Windows)](#the-tray-windows)
- [Settings](#settings)

What the app changes on your machine, and how it talks to the providers, is in [How it works](how-it-works.md). The optional Claude Code mod and Jev compaction are in [Claude Code mod](claude-code-mod.md).

## Your accounts

- **Works with:** Claude Code (the CLI and its VS Code extension) and Codex (the CLI, its editor extensions and the Claude Code Codex plugin). A Codex session or editor that was already open before LimitSwitcher started keeps its account until it's reloaded; LimitSwitcher tells you when that's the case.
- **Adding accounts:** whatever Claude Code / Codex login is active on your PC is picked up automatically. Signing in to another account (`claude auth login`, `codex login`) adds it too. **Add account** (in the full view or the tray menu) runs the official sign-in in a separate window and an isolated folder, so the login you're using isn't touched.
- **Switching:** click an account and every session moves to it, including sessions that are already open. Nothing needs restarting. ([How a switch works](how-it-works.md#switching-accounts).)
- **Usage:** read from each provider's own usage endpoint:
  - Claude: 5-hour, weekly and per-model weekly caps, plus extra usage.
  - Codex: 5-hour, weekly or 30-day windows, plus credits.

  These are read-only status endpoints, the same ones behind Claude Code's `/usage` and ChatGPT's usage page. **Checking usage does not use any of your quota.**
- **Pace:** under each limit, at the right of its reset time, the full view says where the limit is headed at the rate it has been used since its window began: **At this pace, out by 3:10 PM** (amber: it runs out before it resets) or **~40% left at reset**. A window's start is its reset time minus its length (5 hours, 7 days, 30 days), so this needs no history; it shows once a little of the window has passed (15 minutes of a 5-hour limit, about 8 hours of a weekly one). `/limits` in Claude Code adds it to each line too.
- **Last 7 days:** each card has a chart of how much of the weekly limit each of the last 7 days used, today's bar in full colour. The app keeps a sample of each limit every 10 minutes, for 8 days, in `history.json` in its data folder (removing an account removes its history). A reset between two samples counts what was used after it.
- **One account:** with one account per provider (a Max plan, say) there is nothing to switch to, so Auto swap, Wait for a near reset and Separate accounts per window are hidden in the panel, the menus and Settings. Auto resume still works: a session that stops on a limit continues once it resets. Add a second account and they come back.
- **Subscription:** "Renews Oct 14" or "Ends Oct 14" shows when a subscription renews or has been cancelled. You set it yourself: click **Set renewal date** on the card, pick the day from your billing page, and choose Renews or Ends. A renewal date that passes moves on to the same day next month. **Clear** removes it. Nothing is looked up from the providers.
- **Usage limit resets:** banked resets are shown for Codex, which reports them. Claude's usage response doesn't include its free resets (they appear only in Claude's settings), so none are shown for Claude.
- **Token ownership:** each account should be managed from here only. If the same account is also signed in elsewhere and refreshes its token there, this copy expires and shows "Sign in again". The in-use account's token is never refreshed by this app; that stays with Claude Code / Codex.

Check the providers' terms for using several subscriptions this way; that's your call.

## Separate accounts per window

Claude Code. Normally every Claude Code window shares one account, and **Swap to this** moves them all. You can give one window an account of its own instead, so two windows work on two accounts (two sets of limits) at once. Everything else about the window is your usual Claude Code: the same settings, plugins and mods, `/resume`, agents mode (`claude agents`), history and Remote Control. Only the account its messages go to differs.

- **`/swapaccount <name or email>`** (with the [Claude Code Status mod](claude-code-mod.md#swapaccount)) in any open window: that window, and only that one, goes on that account from its next message. Other windows, and new ones, stay on the main account. In name mode you can type the name or the email; otherwise the email (or the part before the @, when only one account has it). `/swapaccount main` puts the window back on the main account. With nothing after it, or a name that doesn't match, it lists the accounts you can pick, with what each has left (names only, in name mode).
- **Settings → Separate accounts per window** (off by default): every Claude Code terminal you open from then on starts on an account no other window is using, when there is one (else on the main account).
- **What you see:** a **Windows** list above the accounts, one row per window that went through LimitSwitcher: its session's title (its `/rename` name, Claude Code's title, or its first prompt), its folder and model, and its account (**Main account** when it's on the main one). That account's card says **In Window 1**; the card marked **In use** is the main account.
- **Moving a window from the app:** click the window in the list (it's outlined on screen, and its taskbar button flashes on Windows), then click **Use in Window 1** on the account you want (the main account's card puts it back on the main account). Click the window again, or press Esc, to cancel. **New window** on a card (shown on hover) opens a new terminal on that account straight away, in your home folder.
- **Limits:** a window on an account of its own is handled like the main account: when it hits a usage limit, Auto swap moves that window alone to the best other account (the one whose weekly limit resets first, as for the main account), Jev compaction runs if it's on, and Auto resume continues it, or waits for a reset when no account has room. A window moves onto the main account only when no other account has room, so it keeps its own limit. Two windows (or a window and the main account) can share an account: when it runs out, each moves on by itself.
- **Good to know:**
  - LimitSwitcher has to be running for a window with its own account: the window's messages go through the app. Restarting or updating the app is fine (the window carries on when it's back).
  - `/swapaccount` needs the mod. Without it, use the Windows list (for windows opened with the setting on or with **New window**).
  - Background sessions started with `claude --bg` run in Claude Code's own background service, so they use the main account.
  - The VS Code extension isn't covered.
- **How it works:** see [How it works](how-it-works.md#separate-accounts-per-window).

## Auto swap and Auto resume

- **Auto swap:** each account is used to 100%; then the app moves to the account whose weekly limit resets first (so that quota is used before it's lost; one with under 5% left only when nothing has more), and the thread carries on with everything it had.
  - *Codex:* the request that hit the limit is sent again on the next account, so the session never sees the error. If ChatGPT's response headers already showed the account used up, a new turn simply starts on the next account.
  - *Claude:* Claude Code shows its limit message. The app's hook switches accounts right away, so your next message uses the new account; with Auto resume on, it also continues by itself.
  - *Claude threads:* nothing in them is tied to an account, so they carry over whole.
  - *Codex threads:* ChatGPT encrypts two things for the account that made them, which another account can't read. The app makes no extra requests for this:
    - *Hidden reasoning:* another account receives the plain-text summary ChatGPT returned with it.
    - *Compaction checkpoints* (the summary Codex keeps instead of old history): the thread stays on the checkpoint's account while that account has quota. Once it's used up, the thread moves on without that older summary; the recent conversation is kept.
- **Auto resume:** while it's on, a Claude Code session that stops on a usage limit continues by itself, with nobody typing.
  - When the hook fires, the app switches to an account with room (Auto swap) and Claude Code is told to continue where it left off.
  - If no account has room, it waits for the earliest reset (up to 6 hours) and then continues.
  - A very large session (400k+ tokens, after Jev compaction) costs about 6% of a 5-hour limit to load on an account that has none of it cached, so Auto resume asks first. The question shows in that Claude Code window (a band above the prompt: type `/resumeok` to go on, with the mod) and in the tray menu and the panel. Turn on **Settings → Continue every session** to have it go on with every session without asking.
  - Codex needs no hook: its requests are retried on the next account automatically.
  - [How the hook works](how-it-works.md#the-auto-resume-hook).

## The tray (Windows)

- **Left-click the icon:** a compact panel opens above it. It lists every account by email with its plan and subscription status ("Renews 18d" / "Ends 3d"), plus 5h / 1w / per-model headroom with the time until each resets. Click an account to switch; you'll see "Switching…" until it lands. Clicking the icon again closes the panel, pinned or not.
- **Hidden icons (^):** if the icon lives in Windows' hidden-icons popup, left-clicking it closes that popup (the app sends it one Esc, only when that popup is the active window) and the panel takes its place. Right-clicking leaves it open, like Steam's menu.
- **Motion:** hovers fade, switches slide, the "in use" marker cross-fades on a switch, and bars glide to new values. Animation frames are drawn only while something moves.
- **The panel:**
  - **Pop out** (next to **Full view ›**) pins the panel: it stays open and you can drag it by its header. Click it again to put it back.
  - **Compact** (the button next to the power button) shrinks it to the accounts in use. The compact panel is always popped out; **Expand** brings the full panel back (still popped out) and **Hide** puts it away, so the tray icon opens the normal panel next time.
  - **Power** quits, after a second click to confirm.
  - **Full view ›** opens the full view: a native window of the app's own (no browser), drawn like the panel.
  - Esc or clicking elsewhere closes an unpinned panel.
- **Right-click:** a menu in the same style: Open panel, Full view, Auto swap, Auto resume and Quit. Toggling Auto swap or Auto resume keeps the menu open.
- **Hover:** the tooltip shows the account in use per provider and what's left.
- **The icon's dot:** green, amber or red for the tightest limit in use.
- **Taskbar view:** the accounts in use sit right on the taskbar, and step aside for full-screen apps.
- **Launching again:** opens the running copy's full view instead of starting a second copy.
- **Quit** stops everything the app started and puts the Codex and Claude Code settings back. The app starts with Windows (Codex routing depends on it); Settings → **Launch with Windows** turns that off.

## Settings

![Settings](media/settings.gif)

In the full view, the gear opens Settings:

- **Auto swap:** move to the account whose weekly limit resets first when a limit hits.
- **Auto resume:** after a usage limit, the session continues by itself, on another account or once the limit resets.
- **Jev compaction** (under the Claude Code Status mod, off by default): shrink the tool outputs a session no longer needs, so it loads less; `/jevcompact` runs it by hand (see [Jev compaction](claude-code-mod.md#jev-compaction)).
  - **Auto Jev compact** (on by default): do it on its own before a swapped or resumed session goes on.
- **Usage alerts** (on by default): a Windows notification, and with the Claude Code Status mod a toast in each open session, when the account in use passes 75% of a limit and again at 90% (with when it resets, and when it runs out at this pace), and when a 5-hour limit that had passed 75% resets. Each once per window, and never for what was already true when the app started.
- **Reset alerts** (on by default; needs the Claude Code Status mod): when every Claude (or every Codex) account has hit its limit, a toast in each open Claude Code session says which one has room again as soon as its limit resets (within about 30 seconds). Nothing shows while another account still has room, since Auto swap already uses it.
- **Name mode:** names instead of emails everywhere (panel, taskbar, status line, notifications), for screen sharing. Click an account's name in the full view to set it.
- **24-hour clock:** reset times like 14:30 instead of 2:30 PM.
- **Launch with Windows:** start in the tray when you sign in.
- **Taskbar view** (Windows): choose each display's left and right blocks from dropdowns. Each block can show a provider's **in use** account, its **next use** account, a fixed saved account, or **Off**. Next use previews the next eligible Auto swap account using the same selection rules as switching; it updates as usage changes and hides the block when no replacement is available. The block is marked **Next use** so it can be distinguished from the current account.
- **Check for updates / Update to …**
