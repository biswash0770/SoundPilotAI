# SoundPilot v0.6 — unified local workspace

## Live Server workflow extension

This increment reuses completed streaming, persistence, and simulator code. Dashboard adds backend setup and audio source/channel/freshness status. Navigation now matches the requested Dashboard, Live Hearing, Mixer Control, Equipment, AI Soundcheck, and Sound DNA names, alongside safety/history. AI Soundcheck remains guided preparation and measured input flags, not a trained model.

Open index.html with Live Server after merging and pulling main, or use the development branch before merging. The index redirect keeps the same browser origin and storage. Original-tools.html preserves the entire prior prototype byte-for-byte. Existing recordings, configuration, and browser data remain in place. Keep local work saved before changing branches; no merge or overwrite is performed by this milestone.

The local backend remains a separately running Python process. Its repeatable --ui-origin option approves exact HTTP loopback UI origins including port. CORS responses name only the approved origin and never allow credentials. Virtual POST preflight permits only Content-Type and X-SoundPilot-Token; the actual request still requires its session token, Origin, and validated command. Measurements are read-only. There are no physical-control endpoints.

Connection.js detects Python-served pages at custom ports. From Live Server it defaults to 127.0.0.1:8765, accepts only loopback backend addresses, and persists explicit selection per browser origin. Changing backend pauses measurement display and clears simulator approval/token state. Late responses cannot restore an old approval. Existing capture on a previous service continues until stopped in its terminal.

Validation: 77 Python tests and 23 JavaScript checks passed, including two separately running static/backend HTTP servers, CORS preflight and origin rejection, loopback URL selection/persistence, late-discovery races, navigation, approval cancellation, and original HTML byte preservation. The static server represents Live Server's HTTP role; the VS Code extension UI and full Chromium rendering were not validated here. Follow the README's current launch steps; the older 40/5 and 66/16 results below describe earlier v0.6 increments.

## Unified workspace extension

The v0.6 branch already provided live measurement streaming. The next increment reuses that implementation and adds the missing unified application at the service root. It does not rebuild capture, restore sources a second time, or introduce a new runtime framework.

- **Hearing**: the existing live/offline dashboard and renderer, with demo and stale-data labels. Its renderer is now shared as `hearing-view.js`.
- **Virtual SQ-5**: the existing Python simulator behind a narrow local API, with disarmed startup, explicit authorization, preview/confirmation, revisions, snapshots/restore, and Stop. Four source mappings are synthetic; remaining channels are unverified. No physical patch is inferred or changed.
- **Equipment**: add/remove, export, and merge-import using the original storage key and export schema. Unknown existing models and extra record fields are retained. Catalog entries never enable controls.
- **Sound DNA**: original venue/team preferences, stored under the original key, with import/export and preservation of extra fields. Preferences do not currently generate automatic mix commands.
- **Soundcheck**: saved operator preparation notes. Checking boxes never verifies hardware or arms any controller.
- **Safety & history**: Stop, simulator history export, browser-data export, and a clear boundary between capture, display, simulation, and hardware.

Run the same `python -m hearing.service --demo` command and open its printed address. The root now opens the unified workspace. Connect measurements in Hearing; use the Virtual SQ-5 tab to explicitly arm and preview a simulated change. Review the exact proposal, check its confirmation, then apply. Save a snapshot before changes if you want to restore that state. Stop cancels the pending proposal and disarms; it does not stop Python capture. The virtual mixer does not process or alter measured audio.

`index.html` now opens the unified workspace. The original page is preserved as `original-tools.html`; standalone `hearing-dashboard.html` remains available. Local browser data is scoped to the exact origin: localhost, 127.0.0.1, port 5500, and port 8765 have separate stores. Export inventory and Sound DNA from the old origin, then import at the new one. No automatic cross-origin migration is possible. Inventory imports merge; Sound DNA imports require confirmation. The first prior saved value before a v0.6 edit is retained under its original key plus `.before-v06`. Malformed existing data blocks editing rather than being overwritten. Export browser data & backups includes those raw values. Keep exported files; this is local browser storage, not a cloud backup.

The measurement endpoint `/api/state` remains read-only. The new `/api/simulation` accepts only a small allowlist of **virtual** actions. Mutations require the local Origin, JSON, and a service-generated session token. Proposals are generated and retained by the server; apply accepts their ID and confirmation, not arbitrary mixer commands. Stop clears pending plans; revisions prevent stale applies/restores. Audit is capped at 200 entries and snapshots at 20 per service session. State and token reset when the service restarts. Multiple browser tabs share this session; stale proposals are rejected. Only a proposal previewed in the current tab can be confirmed by that tab.

There are no HTTP endpoints for starting capture, changing drivers, connecting hardware, sending mixer protocol commands, enabling outputs, or enabling physical writes. Continue using explicit terminal flags to select audio input.

Current extension validation: **66 Python tests and 16 JavaScript integration tests passed**. The 40/5 results below are the earlier streaming milestone baseline, not a second implementation. New tests exercise actual workspace scripts in a minimal DOM harness, plus the virtual API approval flow, stale/invalid proposals, Stop, snapshot limits, cross-site/token rejection, legacy settings, corrupted storage, and failed backup writes. Full browser rendering and physical SQ-5 validation remain separate requirements.

## Initial streaming milestone goal and scope

Connect the existing Python Hearing Engine to the browser without JSONL uploads. Keep the app runnable from VS Code on Windows. Physical setup guidance and autonomous digital mixing remain the long-term product goal; this milestone supplies the local measurement transport they need.

The 17 missing v0.5 source files were recovered from the supplied `soundpilot-v0.5(1).zip`. All 21 recovered baseline tests passed before changes. Existing GitHub-only recordings, logs, and configuration are preserved. The README updated on GitHub before this work is preserved and extended.

## Architecture

1. `hearing.capture` copies input blocks into a bounded queue (12 blocks). FFT work and HTTP calls never run in its input callback. A stop event now permits clean shutdown by the local service.
2. `hearing.service` analyzes each input channel independently, retaining only the newest measurement block under a lock. No growing history or PCM recordings are stored by this service.
3. A Python standard-library HTTP server serves the dashboard and a read-only `/api/state` endpoint. It binds exclusively to `127.0.0.1`, validates Host and Origin, rejects writes, and serves only explicitly allowed static resources.
4. `hearing-live.js` requests current measurements approximately four times per second after the user clicks Connect measurements. Audio stays in Python; the browser receives measurements only. A slow client skips older measurements rather than accumulating a queue.
5. The existing saved-file dashboard and patch-profile loader remain available. Selecting a saved measurement file pauses live updates, and late responses cannot overwrite it.

Polling is intentionally simple for this prototype. It is not an audio transport, sample-accurate control loop, or production safety-critical automation path. A separate bounded local controller remains necessary before real hardware changes.

## Run on Windows

From the project root in the VS Code terminal:

```powershell
python -m pip install -r requirements-hearing.txt
python -m hearing.service --demo
```

Open **http://127.0.0.1:8765** and click **Connect measurements**. The dashboard must say **DEMO REPLAY**, not LIVE INPUT. Four independent synthetic channels should update. No microphone, mixer, audio output, or internet connection is used for the demo.

For a real local microphone:

```powershell
python -m hearing --list-devices
python -m hearing.service --live --device 9 --channels 1 --rate 48000
```

Replace `9` with the actual input index from the current device listing. Device indices can change; the number is only an example. Set the sample rate to a rate supported by that input (44100, 48000, or 96000). The service requires explicit input selection and rejects channel counts exceeding what the selected backend exposes. A device-open failure is reported in the dashboard; it is not turned into silent audio.

If the port is busy, use `--port 8766` and open the printed address. Start only one capture service for a device at a time. Stop a previous service with Ctrl+C before switching from demo to live. **Pause display** stops browser requests but does not stop capture. Ctrl+C in the service terminal closes the server and signals capture to stop.

Live Server is now supported for the unified `index.html` entrypoint. Start Python with `--ui-origin` matching the exact browser origin, e.g. `python -m hearing.service --demo --ui-origin http://127.0.0.1:5500`. The default without this flag still rejects Live Server origins. No wildcard or remote origin is accepted. The read-only measurement API and guarded virtual API remain distinct.

## SQ-5 preparation (hardware testing still pending)

Do not assume the Windows backend exposes all 32 USB-B channels. Verify the exact driver/backend and input listing. The software measurement service accepts 1–32 channels; 32 synthetic independent channels were tested, not 32 physical SQ inputs.

After a patch profile has been checked against the console, a future controlled capture may use:

```powershell
python -m hearing.service --live --device 9 --channels 32 --rate 96000 --sq5-profile sq5-patch.json
```

All numbers must match actual hardware and its verified USB output patch. The profile's sample rate must match the requested capture rate. Unverified channel labels remain unverified. Import the same profile in the dashboard to display its operator-declared source/tap; it is never automatically discovered. This service never invokes the passive network observer or sends mixer commands.

## Diagnostics and data freshness

- Measurements older than two seconds, or those from a stopped/failed worker, are marked stale and faded.
- Network failures preserve the last values as historical, with a disconnected label.
- Extremely quiet audio includes checks for input selection, source activity, operating-system mic permissions/level, and patch mapping. The service does not normalize audio or automatically raise any gain.
- Reported capture queue drops and PortAudio status events remain visible. They are not proof of every possible missing input sample; driver-level and physical signal failures still need investigation.
- Peak, RMS, DC offset, crest, and band ratios are digital input measurements. They are not SPL, feedback confirmation, source identification, or audience satisfaction scores.

## Validation and limits

```powershell
python -m pytest -q
node --test tests/*.test.cjs
```

Node is optional for running the app; it is used only for the browser-independent dashboard integration tests. Backend dependencies remain NumPy, sounddevice (for physical capture), and pytest (for tests). No new runtime web framework is needed.

Python tests include the recovered baseline, known independent 32-channel levels, freshness and worker errors, quiet-input diagnostics, drop/warning accounting, input-only backend injection and shutdown, paced demo replay, HTTP responses, Host/Origin restrictions, write rejection, and private-file exclusion. JavaScript tests execute the actual dashboard scripts against a minimal DOM harness to exercise rendering, demo labels, stale/disconnected values, late-response cancellation, offline file import, and invalid payload rejection.

Full Chromium testing was attempted but blocked by the environment's process-singleton socket restriction. The DOM tests do not establish visual layout, actual browser networking, microphone permissions, or real equipment accuracy. No SQ-5, Windows driver, physical microphone, hardware control, cloud model, or autonomous mix was validated in this milestone.

Recorded results for this milestone: **40 Python tests passed, 5 JavaScript integration tests passed**, and a separate end-to-end demo CLI check confirmed four-channel updates through HTTP with clean Ctrl+C shutdown. Python compilation and JavaScript syntax checks passed. A deprecation warning from the environment's externally installed pytest plugin does not originate in this project.

## How to obtain this branch

For an existing Git clone, save or commit your local work first, then:

```powershell
git fetch origin
git switch --track origin/soundpilot-v0.6-live-hearing
```

If that local branch already exists, use `git switch soundpilot-v0.6-live-hearing` instead. Alternatively select this branch on GitHub and download its ZIP, extract it to a separate folder, and open that folder in VS Code. Keep any local recordings and venue settings until you deliberately migrate them. No main-branch merge or deployment is part of this milestone.

## Next milestones

1. Validate this demo and laptop microphone workflow on the user's Windows computer, including the previously observed approximately -80 dBFS voice signal.
2. Validate real SQ-5 USB capture channel count, sample rate, source/tap mapping, dropout behavior, and performance outside services, preserving the church scene.
3. Add authenticated read-only SQ state using its exact documented protocol and firmware, with transport tests and explicit opt-in queries.
4. Validate the unified workspace on Windows, then extend measured musical reasoning and musician monitor profiles. The workspace and virtual approval/rollback workflow are now implemented; actual mixer integration remains pending. Keep all real hardware writes disabled until explicitly authorized testing.
