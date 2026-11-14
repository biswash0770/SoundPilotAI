# SoundPilot AI v0.9.2 — Windows installation and stability

This is development work on `soundpilot-v0.9.2-windows-stability`, based on PR #6 at `c30ef06bf7f4774ecc0e4d6072b4379a1e2f8c0a`. It is not an approved/signed release or a standalone executable. Python is still required. Physical SQ-5 writes remain disabled. Smart Setup, PA configuration, seven-stage soundcheck, AI Hearing, virtual mixing, Sound DNA, equipment, existing databases/settings and the full autonomous digital engineering roadmap are preserved.

## Install once without VS Code

1. Finish your current soundcheck. Stop the old backend with **Ctrl+C** in its terminal, or use its **Safe shutdown**, then close every SoundPilot controller. Do not force-kill an unknown port owner.
2. Sign in to your private [GitHub branch](https://github.com/biswash0770/SoundPilotAI/tree/soundpilot-v0.9.2-windows-stability). Select **Code → Download ZIP**. Extract it completely; do not run files inside the ZIP. This branch is a development build requiring your review, not an automatically approved update.
3. Install CPython **3.12**, including **Tcl/Tk** and the Python launcher, if you do not already have it. Double-click **Install-SoundPilot.cmd** in the extracted folder. No administrator rights or VS Code are needed. First-time dependency installation requires internet.
4. The installer copies the allowlisted application files into the permanent, versioned folder:

   ```text
   %LOCALAPPDATA%\Programs\SoundPilotAI\0.9.2
   ```

   It creates a fresh environment there, installs dependencies, runs a real temporary demo backend/reuse/shutdown/database/log-cleanup check, and then creates versioned desktop shortcuts. It never copies an old `.venv`, log, or SQLite database. A different/edited installation at that destination is refused rather than overwritten.
5. Open **SoundPilot AI 0.9.2 - Safe Demo** on the desktop. The controller opens, starts the matching backend, and opens Chrome when installed, falling back to your default browser. Expect **v0.9.2**, **Synthetic demo**, **Physical mixer writes OFF**, and the dashboard at:

   ```text
   http://127.0.0.1:8769/app.html
   ```

6. Saved test data remains at **%LOCALAPPDATA%\SoundPilot-v09-test**. The same browser origin and SQLite data directory retain your existing plans/settings. The normal shortcut uses port 8765 and the normal SoundPilot workspace instead; do not confuse it with your safe demo.
7. If shortcuts are blocked, press **Win+R**, enter the following, and press Enter:

   ```text
   %LOCALAPPDATA%\Programs\SoundPilotAI\0.9.2\Start-SoundPilot-Test.cmd
   ```

After installation succeeds, running the app does not require internet, Git, VS Code, or the original Downloads folder. Keep older versions until this one works; their shortcuts are not deleted. Do not run both versions against the same database at once. Do not delete a SQLite or lock file to make a startup error disappear.

If a same-version installation contains your edits, the installer preserves it and explains the conflict. An advanced operator can deliberately choose a separate application folder with `py -3 install_windows.py --target "C:\Users\YOURNAME\SoundPilot-0.9.2-review"` from the extracted source. This changes the application location, not the saved database path. Do not move the installed folder after shortcuts are created.

## Everyday use and test checklist

- Double-click **SoundPilot AI 0.9.2 - Safe Demo**. No PowerShell command is needed.
- Leave the backend running when closing the controller only if you deliberately choose **No — leave running**. Reopen the shortcut; it must report that the matching existing backend was reused. Opening another controller must not start another database owner.
- Use **Safe shutdown**. Wait for **Stopped**, then start again. Check that saved church plans/reports remain.
- Close the browser alone: the engine stays running. Use **Open dashboard** to return.
- After a successful installation, temporarily disconnect internet and repeat startup/shutdown. Audio demo and stored setup must remain available; external update pages require internet.
- Open **Check for updates**. A ZIP installation now shows its installed version, development status, manual review/update steps and the fact that no latest-version/approval check has been established. The result appears in a dialog so the running-status heartbeat cannot erase it.
- Use **Update instructions** and **GitHub versions** to review this guide and the repository release page. Sign in if GitHub asks. The app does not collect credentials. A GitHub branch ZIP is development code; a tag/release page alone is not proof of independent safety validation.

For a PowerShell fallback, this command opens the controller from its permanent installation:

```powershell
& "$env:LOCALAPPDATA\Programs\SoundPilotAI\0.9.2\.venv\Scripts\python.exe" "$env:LOCALAPPDATA\Programs\SoundPilotAI\0.9.2\desktop.py" --demo --port 8769 --state-dir "$env:LOCALAPPDATA\SoundPilot-v09-test"
```

Use the same Python executable with `selfcheck.py` to repeat the isolated installation check. It never uses the saved church database or physical audio hardware. A successful result includes `pid_verified`, `prefix_verified`, `reuse_verified`, `log_released`, `sqlite_reopened`, and `temporary_cleanup_verified`.

## What changed and why

### Windows child process identity

v0.9.1 started `sys.executable`/the virtual environment's `Scripts\python.exe` and required the HTTP health PID to equal its `Popen` PID. Windows CPython virtual environments use executable redirectors: a redirector can create the actual interpreter as a separate process. The mismatch fits the reported error, despite the backend itself working. Killing the launcher's owned redirector during failure cleanup can also end its actual child and explains why the port is vacant afterward. This is source-backed diagnosis, not a trace captured from your laptop.

v0.9.2 follows the Windows virtual-environment strategy used by CPython multiprocessing: launch the verified base interpreter directly and set `__PYVENV_LAUNCHER__` to the intended virtual-environment executable. This preserves the venv dependencies while making the real backend the immediate child. Startup still requires an exact integer PID match, an expected Python environment prefix, current service version/build/workspace/audio identity and disabled hardware writes. It never searches PATH for a substitute interpreter, silently accepts a different PID, or kills a process discovered through health/port inspection.

Sources: [Python venv documentation](https://docs.python.org/3.12/library/venv.html), [CPython 3.12 Windows multiprocessing implementation](https://github.com/python/cpython/blob/3.12/Lib/multiprocessing/popen_spawn_win32.py), [CPython 3.12 redirector implementation](https://github.com/python/cpython/blob/3.12/PC/venvlauncher.c). The strategy depends on CPython internals. Native tests explicitly reproduce the separate redirector/interpreter PIDs before checking the corrected startup. Python 3.12 is the validation target; other versions still need acceptance.

### WinError 32 and installation self-check

The parent closes its log descriptor immediately after `Popen`; the backend inherits stdout/stderr. v0.9.1's mismatch/failure path could stop only the redirector before its actual child had released inherited log handles. `TemporaryDirectory` cleanup then raised WinError 32 and obscured the original failure.

The real interpreter now owns the direct child handle. Stop waits for that child and the listening service to finish. The self-check explicitly waits/reaps, verifies log renaming after exit, reopens SQLite, and only then removes its own temporary directory. Bounded retries handle transient temporary-file sharing errors; persistent cleanup failures still fail installation and retain diagnostic evidence. Failed backend checks preserve the original error and log tail, rather than letting directory cleanup mask it. No persistent user data is deleted, checks are not skipped, and an unverified service is never killed. Only a child created by the failed startup/self-check is eligible for failure cleanup.

### ZIP updates and permanent installation

The installed files live under a versioned AppData application folder and the database remains external. The manifest controls what is copied; runtime data and environments are excluded. Reinstalling identical source is repeatable; changed source or local edits are not overwritten. The installation guard refuses updates while a SoundPilot engine/controller is running and fails closed if Windows process inspection is unavailable.

ZIP update guidance works without Git or network and clearly reports development/unverified status. It does **not** claim to compare private repository changes or authenticate a release. Manual review and explicit installation remain required; no auto-download, merge, deployment, database migration, hardware control or automatic restart is introduced. Existing main-only VS Code automatic updates are preserved for Git checkouts.

## Logs and recovery

- Installation log: **%LOCALAPPDATA%\SoundPilot\logs\install-0.9.2.log**. A failed meaningful check stops installation; shortcuts are created only after engine validation passes. If Windows blocks shortcuts, the command launcher remains available and the log explains that separate issue.
- Safe-demo runtime logs and **launcher-diagnostics.json**: **%LOCALAPPDATA%\SoundPilot-v09-test**. Diagnostics include spawned/observed PID and interpreter/prefix paths, version/build/workspace matches; they do not contain session tokens.
- Failed self-checks retain a **soundpilot-selfcheck-…** folder in Windows Temp and print its path in the install log. This folder contains temporary test data only, not your church database. Do not delete it while an engine is still closing. Share the original error and relevant log tail for troubleshooting.
- If an older/different backend owns the port, stop that known backend through its own terminal/controller. The new app will not reuse a different version, database, source build or input configuration.

## Automated validation and remaining acceptance

The session's final test counts and native Windows CI status are recorded in the pull request. Portable tests cover real backend starts, repeated reuse/shutdown, exact PID refusal, interpreter/prefix strategy, log release and temporary cleanup, cleanup failure/error preservation, SQLite ownership, installation file selection/conflict handling and ZIP update guidance, alongside existing Python/JavaScript suites.

`tests/test_windows_acceptance.py` adds six native-only tests: fresh Windows venv redirector, actual Windows log-file sharing, backend lifecycle, msvcrt crash recovery, COM shortcut quoting, and an actual repeated permanent installer run using isolated Local AppData/Desktop folders and an untouched saved-data sentinel. `.github/workflows/windows-launcher.yml` supplies a Windows Python 3.12 CI job for these tests. The initial native Windows Python 3.12.10 run at commit `bef8cc5` completed **42 tests successfully**: [Windows run](https://github.com/biswash0770/SoundPilotAI/actions/runs/43572952089). The expanded full-suite/real-installer run is tracked in the PR; do not treat an older green run as verification of a newer commit. A broader Windows run then exposed Git newline conversion in two byte-protected legacy assets and the same redirector/handle race in the file-lock test fixture. `.gitattributes` preserves those assets verbatim; the fixture now owns/waits for the real interpreter. Native CI does not establish double-click/Tk/browser behavior on your laptop.

To run locally from the installed application folder:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_windows_acceptance.py tests/test_windows_stability.py tests/test_launcher_repair.py -q
.\.venv\Scripts\python.exe -m pytest -q
```

JavaScript tests require Node.js (the app itself does not): `node --test tests/*.test.cjs`.

Actual laptop acceptance still includes double-click CMD/Tk startup, Chrome/default-browser opening, shortcut behavior, installer permissions/proxy/antivirus behavior and offline operation. No Linux/mock test proves those. The PR distinguishes actual native CI results from laptop GUI acceptance. Smart Setup/PA guidance still requires verified equipment information and suitable measurements; this milestone adds no physical mixer writes or inferred gain/volume settings. The full autonomous sound-engineering roadmap remains the goal, with independent safety and hardware validation gates.
