# SoundPilot v0.6 — live measurement milestone

## Goal and scope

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

The original VS Code Live Server workflow for `index.html` and offline measurements still works. Live measurements must be viewed from the Python service address, because the API intentionally does not allow cross-origin access from port 5500.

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
node --test tests/dashboard.test.cjs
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
4. Combine Hearing, Equipment, Sound DNA, Soundcheck, and Mixer views, then add governed parameter proposals and verified rollback. Keep all real hardware writes disabled until explicitly authorized testing.
