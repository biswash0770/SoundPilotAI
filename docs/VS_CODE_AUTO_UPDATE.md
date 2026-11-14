# VS Code automatic updates (opt-in)

This project includes a **safe update check on folder open** task. It checks the GitHub upstream of `main` only; development branches require an explicit reviewed manual pull. It does not switch branches, merge pull requests, deploy the app, or start the audio backend.

## Enable once
1. Open the **soundpilot-mvp** folder itself in VS Code (**File > Open Folder**), not the containing `soundpilot-v0.5` folder.
2. Trust the workspace only if you trust the repository.
3. When prompted whether to allow automatic tasks, choose **Allow** (or use **Tasks: Manage Automatic Tasks in Folder** from the Command Palette to allow them).
4. Reopen the folder to run the check automatically, or use **Terminal > Run Task > SoundPilot: Check for updates**.

## Safety rules
- No changes if tracked code has local edits (untracked cache folders do not block the check).
- No changes if the local backend is listening on port **8765**, or a Python SoundPilot backend/launcher process is detected on any port. Failed Windows process inspection stops the update without fetching or merging.
- No changes on detached HEAD, unknown upstream, divergent history, or a fetch/merge error.
- Updates only `main` by `git merge --ff-only` from its `origin/...` tracking branch; development branches are skipped.
- A change sitting in a separate feature branch or an unmerged pull request is **not** installed automatically.
- The task does not install dependencies, restart Python, or refresh your browser. Restart the backend after an update and hard-refresh the Live Server page. Inspect the release notes before running new code.

## Test manually
From the repository root:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\update-local.ps1
```

**Do not run this updater while doing a live event.** Never enable unattended hardware control through this feature.


## v0.9.1 desktop workflow

The process guard includes `desktop.py` as well as backend/CLI launchers. Stop the desktop controller and backend before updating. The desktop **Check updates** control is read-only and never invokes this updater, changes branches, installs packages or restarts SoundPilot. Offline/no-Git status is explained. Your main-only automatic task and explicit development-branch review remain in place.


## v0.9.2 installed ZIP copies

The permanent AppData installation is a versioned source copy without Git history. Its update check displays manual review instructions and never pretends to install or authenticate a release. The original Git checkout retains this main-only VS Code task unchanged. Stop all SoundPilot controllers/backends before updating either copy; use the same external state directory deliberately, never copy/replace a live database.
