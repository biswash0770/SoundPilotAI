# SoundPilot AI v0.9.1 — Windows launcher and volunteer setup

Development branch: `soundpilot-v0.9.1-launcher`, based on v0.9 hybrid setup commit `6928e61338680dbd181d0eaae31b65054e9592f6`. This is a reviewable development build, not a signed Windows installer or a production release. Nothing here enables physical mixer writes or reduces the autonomous engineering roadmap.

## Install and run without VS Code

1. Stop an older SoundPilot backend using Ctrl+C in the terminal that started it. Do this once before installing this version. The new launcher deliberately refuses to reuse a different version/build/database; it never kills an unknown listener.
2. Obtain this development branch in a separate folder. With Git available, from an existing clean repository:

   ```powershell
   git fetch origin
   git worktree add -b soundpilot-v0.9.1-launcher ..\soundpilot-v091 origin/soundpilot-v0.9.1-launcher
   cd ..\soundpilot-v091
   ```

   If a local branch with that name already exists, use a separate fresh clone instead of overwriting it. Alternatively download the branch ZIP from private GitHub while signed in and extract it to a permanent folder. Do not copy a virtual environment from another folder.
3. Install a compatible Python 3 with Tk support (tested here with Python 3.12). Double-click `Install-SoundPilot.cmd`. First installation can require internet for Python dependencies. No administrator rights or execution-policy changes are requested. Do not move the folder after creating shortcuts.
4. Double-click **SoundPilot AI 0.9.1 - Safe Demo** on the desktop, or `Start-SoundPilot-Test.cmd` in the folder. The native controller starts the demo backend and opens the dashboard in the default browser (Chrome if configured as default).
5. Check the dashboard version and demo indicator. This test shortcut uses port **8769** and the existing `%LOCALAPPDATA%\SoundPilot-v09-test` database directory, preserving saved test progress. The regular shortcut uses the normal default workspace/port. These are intentionally distinct.
6. Stop using **Safe shutdown** in the controller or dashboard. Closing the controller offers stop, leave running, or cancel. Closing only the browser leaves the backend running. Start again to reuse an exactly matching service.

After installation the app starts offline. Shortcut creation may be blocked by local Windows policy; the `.cmd` entry points remain available. The installer runs `selfcheck.py` against an isolated temporary demo database and port before creating shortcuts; this never opens audio hardware or changes the saved church database. It reports the platform actually tested. A successful backend check does not prove native GUI/browser behavior.

## What caused the misleading message

Confirmed in source and reproduced in tests: v0.9 collapsed timeouts, HTTP errors, JSON errors and identity failures into a single unknown-service result when a TCP port was occupied. Its startup loop immediately treated that result as an incompatible service, including the interval after binding the port but before health was ready. The short proxy-aware urllib request could also depend on environment/Windows proxy configuration. That is a possible contributor, not a confirmed diagnosis of this user's Windows machine.

v0.9.1 uses direct loopback HTTP without proxies or redirects, bounded JSON responses, separate vacant/starting/unresponsive/incompatible/ready states, and a bounded 30-second startup/reuse wait. A legacy server without `/api/health` is inspected read-only at `/api/state` and refused with its observed version. Errors distinguish actual identity mismatch, denied health, malformed responses, early child exit, database contention, and a listener that never became ready. Failed browser opening leaves a healthy backend running and shows the URL.

Startup holds an OS-backed launch lock; existing SQLite ownership locks remain enforced. Reuse verifies version, startup code hash, database/workspace fingerprint, audio mode/input configuration and disabled physical writes. Windows workspace paths use case-normalized fingerprints. The launcher never infers ownership from a port or PID alone, never kills a peer process, and only cleans up a child it created if startup fails. Shutdown checks identity again and uses a small authenticated lifecycle endpoint with the exact instance ID. It stops virtual automation and closes the normal backend/SQLite lifecycle. Audit growth cannot block shutdown through an oversized simulation response.

Loopback binding, Host checks, exact approved Origin, session token, instance/revision guards, audit records and the physical-write prohibition remain in force. Unresponsive servers are not bypassed. Diagnostics contain identity-match results rather than session tokens.

## Troubleshooting and updates

The controller shows actual running/stopped/error status and version, opens logs/data, and checks updates. Startup details are in `launcher-diagnostics.json` and `logs/backend-*.log` under the selected state directory. If the port belongs to another version, stop it through its own terminal/controller or choose another port and deliberate workspace. Never delete a SQLite file or lock to resolve an ownership error.

`Check updates` only queries Git when available; it does not install, fetch, switch branches or restart anything. Offline/no-Git results are explained. The existing VS Code updater remains main-only and now detects the desktop controller too. Review and stop SoundPilot before a manual update. Unmerged branches are never installed automatically.

Developer options remain:

```powershell
.\.venv\Scripts\python.exe launcher.py --demo --port 8769 --state-dir "$env:LOCALAPPDATA\SoundPilot-v09-test"
.\.venv\Scripts\python.exe -m hearing.service --demo --ui-origin http://127.0.0.1:5500
.\.venv\Scripts\python.exe selfcheck.py
```

The second command retains Live Server access; open `app.html` through Live Server and approve its exact origin. Running the backend directly does not auto-open the browser.

## Volunteer setup and PA review

Smart Setup now shows the next action, seven-stage progress, per-channel signal/label/diagnostic status and short microphone/DI/instrument guidance. Signal presence cannot prove wiring, source identity or correct physical routing. Reconfirm the actual connection and representative performance before gain capture.

Typed equipment fields capture operator-entered power/load details while retaining advanced metadata. PA review includes main speakers, amplifiers, optional subwoofers/processors, documented manufacturer preset and alignment notes. These entries are unverified operator data; a preset name or note is not an approved configuration. Existing compatibility/qualification checks remain in force. There are no invented amp gains, sub volumes, crossover, delay or limiter settings. Obtain exact manuals, confirm active/passive type, amplifier mode and loading, and complete suitable calibrated room/reference measurements before making physical changes.

Named church plans are immutable SQLite snapshots with content hashes linked to the audit chain. Saving does not replace older plans; loading requires confirmation, saves the current setup first, refuses an active measurement session, and resets gain evidence/review/virtual authorization so historical measurements cannot approve a new session. Plans can be exported. Loading restores setup records, not a physical mixer scene. Existing reports, preferences, browser keys and databases remain retained. Snapshot storage is limited to 100 plans and reports a clear error rather than deleting older ones.

The seven stages still cover equipment/patching, gain staging, instruments, digital mix, PA, monitors/IEMs and handoff. Existing saved progress, gain captures, unresolved issues and report/handoff exports remain available. Monitor/IEM checks and all physical controls remain human-only. Autonomous digital setup and continuous mixing remain the eventual goal, gated by independently verified capabilities, safety and measured outcomes.

## Validation and remaining limitations

- Full Python suite: **245 passed, 3 skipped**. Full JavaScript suite: **57 passed**.
- Regression coverage includes delayed health, bad proxy environments, duplicate/concurrent launch, build/database mismatch, SQLite lock contention, failed startup cleanup, changed instances, authenticated shutdown, browser-open failure, large audit history, plan backup/restore/tamper detection and safety guards.
- Three native Windows tests are supplied for real Windows: temporary demo backend lifecycle, msvcrt cross-process crash recovery, and COM shortcut paths/quoting in a temporary desktop directory. **They were skipped on Linux.** Run `python -m pytest tests/test_windows_acceptance.py -q` on Windows with test dependencies installed.
- This session tested real backend HTTP start/reuse/shutdown and SQLite reopening on Linux. It did **not** verify double-click behavior, native Tk windows, Windows process inspection, COM shortcuts or actual browser startup on Windows. Chromium rendering in the session was blocked by `socket() failed: Operation not permitted`. Tk import alone is not a GUI acceptance test.
- Windows acceptance, representative volunteer usability, manufacturer-validated PA profiles, calibrated acoustics, physical SQ-5 integration and signed installer/update distribution remain pending. No production deployment or physical hardware writes occurred.
