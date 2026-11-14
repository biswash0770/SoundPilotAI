# SoundPilot AI v0.9.3 console development

[Console redesign and installation instructions](docs/CONSOLE_REDESIGN.md). Development preview; hardware writes disabled.

# SoundPilot AI v0.9.2 — Permanent Windows installation and stability

v0.9.2 fixes the Windows virtual-environment redirector/PID mismatch while retaining exact backend PID, build, database, audio-mode and Python-environment checks. Self-check shutdown now waits for the real child, verifies log release and SQLite reopening, and cleans only its own temporary directory. Failed checks retain the original error and diagnostics.

**Install without VS Code:** stop older SoundPilot controllers/backends, extract this branch ZIP and double-click `Install-SoundPilot.cmd`. It installs into `%LOCALAPPDATA%\Programs\SoundPilotAI\0.9.2`, creates a fresh environment and runs the engine check before creating desktop shortcuts. Open **SoundPilot AI 0.9.2 - Safe Demo**. Installed startup is offline; initial dependencies need internet. Chrome is preferred when installed, with default-browser fallback. Python 3.12 is recommended.

Your safe demo retains **port 8769** and **%LOCALAPPDATA%\SoundPilot-v09-test**. No persistent database or older installation is replaced. ZIP update checks explain development status and manual review/install; no unreviewed automatic update is enabled. Git/VS Code development and the main-only updater remain available.

Read [the complete Windows installation, test and recovery guide](docs/V092_WINDOWS_INSTALL.md). The initial native Windows Python 3.12 CI run passed 42 tests; an expanded full-suite/real-installer run is tracked in this milestone's PR. Linux tests do not establish Windows GUI, double-click, shortcut or Chrome acceptance. All existing features and the autonomous digital engineer roadmap remain; physical mixer writes stay disabled.

---

# SoundPilot AI v0.9.1 — Windows launcher and Smart Setup

v0.9.1 adds a native desktop controller, verified backend reuse, clearer startup diagnostics, authenticated safe shutdown, a temporary demo self-check, and optional versioned Windows desktop shortcuts. Smart Setup adds volunteer progress/channel guidance, typed PA details and immutable named church plans with backup-before-load. The original autonomous digital engineering roadmap and all physical-write prohibitions remain intact.

**Run without VS Code:** obtain this branch in a separate folder, stop the older backend once, then double-click `Install-SoundPilot.cmd`. Open **SoundPilot AI 0.9.1 - Safe Demo** or `Start-SoundPilot-Test.cmd`. The safe demo keeps port 8769 and the existing `SoundPilot-v09-test` state directory. Installation needs Python; installed startup works offline. Use the default browser. No signed standalone executable is claimed.

Read [installation, root-cause evidence, data safety, testing and limitations](docs/V091_LAUNCHER_FIX.md). **Validation: 245 Python tests passed, 3 native Windows tests skipped; 57 JavaScript tests passed.** Backend lifecycle was exercised on Linux; Windows launcher/GUI/shortcut behavior still requires native acceptance testing. Nothing was merged or deployed. Existing Python, Live Server and main-only VS Code updates remain available.

---

# SoundPilot AI v0.9 — Hybrid smart setup

v0.9 adds a local setup engine and dashboard workflows for scoped equipment/patch assignments, PA compatibility review, three-second gain evidence, saved seven-stage soundcheck progress, and team handoff. The full autonomous digital sound engineer vision is preserved; physical mixer writes remain disabled. Existing hearing, virtual mixing, Sound DNA and stored data are retained.

For an isolated Windows test, follow [the v0.9 installation and workflow guide](docs/V09_HYBRID_SETUP.md). `Start-SoundPilot.cmd` starts the backend and opens its dashboard; it can reuse only a matching running build/workspace/audio configuration. Installation is a separate first-time step. The original Live Server command still works:

```powershell
python -m hearing.service --demo --ui-origin http://127.0.0.1:5500
```

This milestone also adds relative dual-channel WAV measurement, a local read-only MCP mock, a mock/passive SQ-5 adapter boundary, and an offline pinned-manifest verifier that installs nothing. It does not implement physical gain automation, calibrated room tuning, or a complete autonomous hardware soundcheck. New detailed profiles are operator-supplied, not manufacturer-certified.

**Validation: 221 Python tests and 51 JavaScript checks passed**, including the preserved suites, actual launcher/backend reuse and offline measurement/MCP smoke checks. Native Windows shell/console and hardware validation remain pending; Chromium rendering is blocked by this environment’s process-socket restriction.

Read [competitor evidence and engineering implications](docs/COMPETITOR_FEATURE_ANALYSIS.md), [SQ-5/conversation boundaries](docs/SQ5_AND_CONVERSATION_BOUNDARIES.md), and [the preserved master plan](docs/MASTER_DEVELOPMENT_PLAN.md). Automatic VS Code updates now run only on `main` and skip any running backend/launcher, including custom ports; unmerged development branches need a reviewed manual pull.

---

# SoundPilot AI v0.8 — AI Mixing Intelligence

v0.8 connects Hearing Intelligence to a deterministic decision engine, independent safety controller, and the existing virtual SQ-5. It processes the same PCM through an offline fader/EQ/dynamics model to measure a trial, verifies readback, and restores unsuccessful changes. Physical writes, routing, monitors/IEMs, preamp and phantom control remain disabled. This is a virtual engineering lab, not a validated autonomous hardware engineer.

The **AI Mixing Intelligence** tab includes evidence, proposals, refusals, mapping review, bounded virtual automation, modeled comparisons, snapshots, audit export, Stop and manual override. The soundcheck adds church source guides. Existing v0.7 reports, preferences, equipment, browser keys, Live Server workflow, and the VS Code update task are preserved.

```powershell
python -m hearing.service --demo --ui-origin http://127.0.0.1:5500
```

Open `index.html` through Live Server. Analyze a synthetic case, review/verify the virtual map, authorize and arm automation, then run one virtual cycle. No mixer or microphone is needed. Use the exact browser origin if its host/port differs.

**Validation: 176 Python tests and 44 JavaScript checks passed.** The nine-case synthetic evaluation retains two missed sustained-tone labels; no real-world reliability is claimed. Browser visual testing remains blocked by the environment’s Chromium socket restriction.

Read [the complete v0.8 setup, safety policy, tests, offline WAV evaluation and limitations](docs/V08_MIXING_INTELLIGENCE.md). The development branch is `soundpilot-v0.8-mixing-intelligence`; automatic updates follow your checked-out branch and do not install an unmerged feature on `main`.

---

# SoundPilot AI v0.7 — Hearing Intelligence

v0.7 adds live, evidence-based diagnostics to the working v0.6 interface. Alerts cover near-full-scale/clipping patterns, low signal, noise-like content, 50/60 Hz hum patterns, sustained tones, possible rising feedback, low-frequency dominance, and possible harshness. Every alert separates measured values from an unconfirmed cause and suggests human troubleshooting. This is a local rule-based DSP engine, not validated instrument recognition or a trained sound-quality model.

Your existing Live Server workflow is unchanged:

```powershell
python -m hearing.service --demo --ui-origin http://127.0.0.1:5500
```

Open `index.html` with Live Server, select Live Hearing, and click Connect measurements. The Hearing Intelligence panel shows frequency ranges, evidence, severity, confidence, and steps. Recorded/disconnected data is marked historical. Original tools, equipment, Sound DNA, virtual SQ-5, settings, and data files remain preserved.

For real audio, list devices and use `--live` with the actual device, channel count, and sample rate. Assign source types manually in Live Hearing, or use optional `--source-profiles hearing/source-profiles.example.json` after editing that example; unknown is the default and labels do not infer an instrument. Genre and musician-preference context is retained for future work, not used for automatic mixing.

To test without equipment:

```powershell
python -m hearing.fixtures --output diagnostic-fixtures
python -m hearing --wav diagnostic-fixtures/hum60.wav --intelligence --output hum-report.jsonl
```

Import the JSONL in Live Hearing. Synthetic fixtures are never played and do not establish real-world diagnostic accuracy. Physical mixer control and automatic hardware adjustments remain disabled. No merge or deployment is performed by this milestone.

**Validation: 138 Python tests and 38 JavaScript checks passed.** The guided soundcheck now supports UI source assignments, optional quiet references, persistent local summaries, musician feedback, JSON export, and cautious before/after comparison. See [the soundcheck workflow and storage guide](docs/SOUNDCHECK_WORKFLOW.md). Physical SQ-5 diagnosis, real-world accuracy, and full browser visual QA remain unvalidated.

See [v0.7 rules, evidence contract, source profiles, tests, and limitations](docs/V07_HEARING_INTELLIGENCE.md). The v0.6 instructions below remain for the preserved workflow.

---

# SoundPilot AI v0.6 — unified local application

## Open with VS Code Live Server

After this pull request is merged, update your local `main`. From the project folder:

```powershell
python -m pip install -r requirements-hearing.txt
python -m hearing.service --demo --ui-origin http://127.0.0.1:5500
```

Keep that terminal running. Right-click **index.html** in VS Code and choose **Open with Live Server**. It opens v0.6 with **Dashboard, Live Hearing, Mixer Control, Equipment, AI Soundcheck, Sound DNA**, and Safety & history.

If Live Server uses `localhost` or a different port, use that exact origin in `--ui-origin`. Dashboard prints a command using the actual browser origin. For example, `http://localhost:5501/app.html` needs `--ui-origin http://localhost:5501` (no path or trailing slash). Repeat the flag to explicitly allow a second local address. Remote and unknown origins remain blocked.

In **Live Hearing**, click **Connect measurements**. The default Python backend is `http://127.0.0.1:8765`; change it in Dashboard if Python uses another port. This selection is saved for the current browser origin. Without Python, saved profiles, equipment, and offline files remain available; live measurements and the virtual mixer require Python.

For a real input, run `python -m hearing --list-devices`, then replace `--demo` with `--live --device YOUR_INPUT_INDEX --channels 1 --rate 48000`, using a supported input/rate and keeping `--ui-origin`. Stop the prior service with Ctrl+C before changing sources.

The original waveform, camera preview, practice mixer, and inventory interface are preserved byte-for-byte at **original-tools.html**, linked from Dashboard. The new index redirects within the same origin, preserving existing browser storage keys. No recording, configuration, or data files are deleted.

Current validation: **77 Python tests and 23 JavaScript checks passed**, including a two-origin static-page/backend HTTP test. Full Chromium rendering is blocked by this development environment; physical SQ-5 testing remains pending. No merge, production deployment, or physical mixer control is included.

See [the v0.6 guide](docs/V06_DEVELOPMENT.md) for branch testing and migration details. Earlier prototype notes below remain for reference.

---

# SoundPilot AI — MVP 0.1

A local-first, browser-based *prototype* of an AI sound-engineering copilot for churches and small venues. This is a first UI and measurement foundation, **not yet an AI model**.

## Run

1. Install Python 3 or use another static file server.
2. Open a terminal in this folder.
3. Run `python -m http.server 8000` (or `python3 -m http.server 8000`).
4. Open http://localhost:8000 in Chrome or Edge, then click **Start listening** and grant permission.
5. Optional: start the camera. Build and save a Sound DNA profile.

On another device, serve it over HTTPS (localhost on the same machine is supported; plain HTTP on a remote address generally is not).

## What works today

- Mic permission and device selection using `getUserMedia`.
- Browser Web Audio real-time input waveform, FFT spectrum, peak and RMS in *dBFS* (not dB SPL), and very limited threshold-based advisories.
- Camera preview with explicit user permission (no image analysis).
- Venue/team genre and preference profile stored in browser localStorage, exportable as JSON.
- Practice-only mixer channel sliders (not connected to external audio equipment).
- Beginner setup checklist.

## What does not yet work

- No AI inference, sound source separation, automatic EQ, feedback identification, genre recognition, calibrated SPL measurement, room acoustic inference, remote mixer integration, speech recognition, or real automated mixing.
- The dashboard's diagnostic rules are intentionally limited. A webcam and phone/laptop mic cannot reliably infer venue dimensions, audience coverage, or tonal satisfaction without additional measurement and human feedback.
- No audio/video is recorded or uploaded by this prototype.

## Proposed next milestones

1. Identify a target mixer model and its verified official protocol/documentation, build read-only adapter and simulator tests.
2. Add measurement microphone / audio interface support; design calibration process and test data fixtures for diagnostic algorithms.
3. Add an optional AI assistance API with clear measured vs. inferred results and consent/retention controls.
4. Build channel and monitor profile mapping, scene snapshots, local approval workflow, robust rollback, and hardware-independent tests.
5. Run controlled tests in an actual church with musician and audience feedback, including sound levels and coverage.

## Safety

Never adjust venue output, amplifier, phantom power, routing, or gain on live equipment from this demo. It does not monitor hearing safety. Real hardware control should be constrained, supervised, auditable and explicitly approved, with immediate manual override.

---

# SoundPilot Hearing Engine 0.2 — Read-only multichannel prototype

The new `hearing/` Python package extends this v0.1 browser prototype. It runs locally and analyzes **separate PCM channels** from either an audio input or a multichannel WAV. Nothing in this package changes mixer settings or plays audio through the PA.

## Install and test

Python 3.10+ is recommended.

```bash
python -m pip install -r requirements-hearing.txt
python -m pytest -q
python -m hearing --help
```

`requirements-hearing.txt` includes `sounddevice` for real input capture. `sounddevice` depends on a working PortAudio driver/backend and a properly installed audio interface. On Windows, full multichannel access to an Allen & Heath mixer may require its manufacturer ASIO driver and a host/backend that exposes ASIO; **standard Python sounddevice wheels cannot be assumed to provide ASIO access**. If your installed backend only exposes stereo input, do not assume the remaining channels are silent: they may simply be unavailable. In that case use a compatible ASIO-capable recorder to capture a multichannel WAV for offline analysis while we implement a verified native capture adapter.

## Offline analysis — available without mixer

```bash
python -m hearing --wav demo-four-channel.wav --labels "Lead Vocal,Bass,Keyboard,Room Reference" --output measurements.jsonl
```

Each JSONL line contains separate measurements for every channel and the actual input sample rate. The provided demo file uses **synthetic signal data**, not a performance recording.

## Live audio input (requires a compatible audio device)

```bash
python -m hearing --list-devices
python -m hearing --live --device 0 --channels 8 --rate 48000 --seconds 10 --labels "Lead Vocal,Backing Vocal,Guitar,Bass,Keys,Drums,Monitor,Main LR" --output measurements.jsonl
```

Choose the device index and number of channels from the device listing; the sample `0` and `8` are illustrative. Be sure the USB output patching on the mixer actually corresponds to the labels specified. The engine **does not discover or validate patches yet**. Do not choose audio *output* / playback routing. To stop indefinite capture press Ctrl+C. Diagnostic JSON stays on your local machine unless you intentionally share it.

Measurements: PCM sample peak (dBFS), RMS (dBFS), crest factor, DC offset, near-full-scale sample count, and three coarse spectral ratios. There is no calibrated SPL, psychoacoustic sound-quality score, pitch identification, feedback confirmation, audible distortion classification, or sound-safety guarantee. Capture status and dropped-block warnings are printed to stderr, separate from JSON output. Sounddevice audio capture currently depends on installed platform drivers; live capture is **not hardware-validated**.

## First recommended Allen & Heath topology

For **SQ-5/6/7/SQ-Rack**: use the built-in 32x32 USB-B interface to a computer; verify USB output sockets are deliberately patched to required direct input channels, Main LR, and/or monitor buses. The SQ supports 48 kHz or 96 kHz via USB-B; the actual choice must match the mixer. Use a separate USB/network MIDI interface for control *later*; this release never sends control messages. Network control and audio streaming are separate paths.

For **new-generation Qu**: confirm whether its USB-C port is in 32x32 multitrack mode rather than stereo mode, install the appropriate Windows driver, and confirm sample rate. Older **Qu-16/24/32** and **CQ**, **Avantis**, and **dLive** have different routing and interface capabilities. Do not assume this SQ wiring applies to every Allen & Heath console.

For **what people actually hear in the room**, add one or more calibrated microphones on independent interface inputs and record their position and calibration. A single uncalibrated laptop microphone cannot provide absolute SPL or assess coverage. Accurate timing/phase comparison needs a common capture clock and careful system synchronization. Do not use unsupported direct USB return routing or change an operating mix to feed SoundPilot.

## Development roadmap

1. Validate real simultaneous input channels and USB patch order for your exact Allen & Heath model.
2. Add tested multichannel ASIO/Core Audio recording adapter, dropout tracking, and a live monitoring UI.
3. Introduce reference mic calibration, analysis windows, soundcheck test signals, and source-specific diagnoses.
4. Build a read-only MIDI mixer state adapter for the *exact console and firmware*.
5. Implement controlled, bounded, auditable mixer writes with user consent, channel mapping, rollback, and emergency stop — never directly from unrestricted AI text.

## SQ-5 integration milestone v0.3 — read only

**This is not yet an autonomous mixer controller.** No commands are sent to the SQ-5.
The existing live audio backend may not expose 32 ASIO channels on Windows; validate with `--list-devices`. A dedicated ASIO capture backend is a future task if 32 channels are not available.

### Verified hardware characteristics

- SQ-5 has a **32-in / 32-out** USB-B audio interface, configurable at **48 or 96 kHz**. These directions are relative to the computer: 32 SQ-to-computer capture channels and 32 computer-to-SQ playback channels.
- On Windows, use the **official Allen & Heath SQ ASIO/WDM driver** from the manufacturer's resources page. WDM normally exposes only USB 1/2; full 32-channel use needs ASIO-compatible software. On macOS, Core Audio support is available.
- The SQ-5 USB audio patch **is fully configurable**: the default/live assignment must not be guessed. On the SQ, check **I/O > USB output patch**; USB output = signal traveling *to* SoundPilot. Tie Lines are post-preamp but before channel DSP. Direct outs can be tapped after various processing stages and may follow mute/fader depending on routing settings.
- SQ MIDI control can run over USB or Ethernet. The manufacturer's protocol documents Ethernet MIDI on **TCP port 51325** and also documents **get** messages, which transmit to request a value. This milestone intentionally **does not send get messages**; passive observation is an incomplete snapshot.
- Avoid routing SoundPilot's playback to house speakers for monitoring during tests. USB output on the computer and USB input on SQ are the *reverse* of capture; wrong routing can inject sound into the live mix.

### Build your actual SQ-5 patch profile (start with a blank map)

```powershell
python -m hearing.sq5_cli --make-profile sq5-patch.json
```

Review the mixer's I/O patch screen. For each USB channel, enter the `source` (e.g. `Local Input 1` or `Input Channel 1 Direct Out`), `tap` (`post_preamp_tie_line`, `direct_out_post_peq`, etc.), and a descriptive `label`. Only set `verified: true` after matching that channel on the physical console. **Do not infer patching from channel number.** You can leave unused channels unverified. Keep `verification` set to `partial` until ALL 32 are verified.

```powershell
python -m hearing.sq5_cli --check-profile sq5-patch.json
python -m hearing --list-devices
python -m hearing --live --device 1 --channels 2 --rate 96000 --seconds 10 --sq5-profile sq5-patch.json --output measurements.jsonl
```

Replace `--device 1`, `--channels 2`, and `--rate 96000` with the detected device, available number of input channels and exact SQ USB sample rate. Set `sample_rate_hz` in your profile to match the SQ's USB configuration. In 32-channel tests, request `--channels 32` only after verifying that your audio backend exposes 32 input channels. The emitted JSON includes `patch_verification` and `mixer_control: disabled` for clarity. Audio measurements remain **dBFS, not acoustic SPL**.

### Optional passive Ethernet observation

Connect the computer and SQ to the same trusted local network, then (using its actual address on the console):

```powershell
python -m hearing.sq5_cli --observe 192.168.1.50 --seconds 5
```

This connects to port 51325 and receives bytes without sending any application data. It does not authenticate the console, does not request state, and cannot certify channel levels, mutes or routing. If no bytes arrive, that is **not a connection or state verification failure**. Do not use the output for live mixer decisions. The network may be isolated by a firewall.

### Manufacturer references

- [SQ-5 specifications and audio connectivity](https://www.allen-heath.com/hardware/sq/sq-5/)
- [SQ USB-B and SQ-Drive configuration](https://support.allen-heath.com/hc/en-gb/articles/45947079593105-SQ-SQ-Drive-and-USB-B)
- [SQ USB recording and patching](https://support.allen-heath.com/hc/en-gb/articles/4402940155793-SQ-Understanding-SQ-USB-recording-and-playback)
- [SQ MIDI protocol](https://support.allen-heath.com/hc/en-gb/articles/47793519540497-SQ-MIDI-Protocol-Firmware-V1-6)

Next: complete tested ASIO capture with 32 channels on the user's Windows PC; parse **documented** MIDI state and explicitly **query** selected parameters via a separate, opt-in read-only parameter request feature; verify console firmware and event framing. Only then introduce a safety-gated mixer write adapter.


## v0.4 — Multi-brand equipment registry (research / development)

- Open `original-tools.html` through localhost, then use **Venue Equipment & Compatibility** to add the exact models at the venue. The inventory is local to the browser and can be exported as JSON. No device discovery or control is implied.
- Models, categories, and conservative integration status are stored in `equipment/catalog.json`.
- Each venue gets an independent inventory in the `soundpilot.venue.v1` schema; see `equipment/example-venue.json`. Verify physical I/O, USB patch/tap, instrument output, monitor destinations, speaker/amp limits before any automation.
- Python command: `python -m equipment --catalog` or `python -m equipment --venue equipment/example-venue.json`.
- Test: `python -m unittest discover -s tests -v`.
- A guitar instrument's knobs generally cannot be digitally changed. A separately connected effects processor might respond to documented MIDI commands. E-drum module parameters and USB-MIDI availability depend on exact model and firmware; audio playback is not equivalent to device control.
- NO network device discovery, model authentication, automatic instrument editing, live mixer writes, or compatibility certification is implemented in this release.
- Catalog is illustrative and not exhaustive; adding a model must require documented protocol and hardware verification before enabling writes.

---

# SoundPilot v0.6 — live local hearing dashboard

The missing v0.5 `hearing/`, `equipment/`, `control/`, and `tests/` source files have been restored from the supplied archive. v0.6 adds a local measurement service so Python audio analysis can update the dashboard without uploading JSONL files. Saved-file loading and the original app remain available.

```powershell
python -m pip install -r requirements-hearing.txt
python -m hearing.service --demo
```

Open **http://127.0.0.1:8765** and click **Connect measurements**. This mode replays the synthetic four-channel WAV and is clearly marked DEMO REPLAY. For a microphone, list devices with `python -m hearing --list-devices`, then run `python -m hearing.service --live --device YOUR_INPUT_INDEX --channels 1 --rate 48000`, replacing the input index and using a supported sample rate. Stop a previous service with Ctrl+C before changing sources.

The service binds to loopback only and exposes a read-only measurement API. Audio remains local, no output audio is played, and real mixer writes remain disabled. Stale data, capture failures, queue drops, and extremely quiet input are explicitly labeled. The service accepts up to 32 channels; physical SQ-5 capture is still unverified.

See [v0.6 setup, architecture, validation, and remaining work](docs/V06_DEVELOPMENT.md) for Windows instructions, branch access, SQ-5 prerequisites, and test limitations.


## Unified v0.6 workspace

The service address and Live Server entrypoint open **Dashboard, Live Hearing, Mixer Control, Equipment, AI Soundcheck, Sound DNA, and Safety & history**. The existing live measurements, offline imports, original tools, and saved-data formats are reused. No new runtime dependencies or launch commands are needed.

Virtual changes require explicit arming, preview, and confirmation. Use snapshots for virtual rollback and **Stop simulation** to cancel pending changes. This changes only in-memory simulator faders; captured audio and physical equipment are unaffected. The local measurement API remains read-only; a separate, guarded simulator endpoint accepts only virtual actions. All physical mixer writes remain disabled.

Equipment and Sound DNA use the original browser storage keys. To move settings from VS Code Live Server to the Python service, export them from the old address and import them in the new workspace. Existing data is preserved, including unknown device records and first-version backups. See [the updated v0.6 guide](docs/V06_DEVELOPMENT.md) for migration details and simulator limits.

Run `python -m pytest -q` and, optionally, `node --test tests/*.test.cjs`. Current automated results: **66 Python tests and 16 JavaScript integration tests passed**. Full browser rendering and physical SQ-5 validation are still pending.
