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

- Open `index.html` through localhost, then use **Venue Equipment & Compatibility** to add the exact models at the venue. The inventory is local to the browser and can be exported as JSON. No device discovery or control is implied.
- Models, categories, and conservative integration status are stored in `equipment/catalog.json`.
- Each venue gets an independent inventory in the `soundpilot.venue.v1` schema; see `equipment/example-venue.json`. Verify physical I/O, USB patch/tap, instrument output, monitor destinations, speaker/amp limits before any automation.
- Python command: `python -m equipment --catalog` or `python -m equipment --venue equipment/example-venue.json`.
- Test: `python -m unittest discover -s tests -v`.
- A guitar instrument's knobs generally cannot be digitally changed. A separately connected effects processor might respond to documented MIDI commands. E-drum module parameters and USB-MIDI availability depend on exact model and firmware; audio playback is not equivalent to device control.
- NO network device discovery, model authentication, automatic instrument editing, live mixer writes, or compatibility certification is implemented in this release.
- Catalog is illustrative and not exhaustive; adding a model must require documented protocol and hardware verification before enabling writes.

---

# SoundPilot v0.5 — Offline SQ-5 simulator and hearing dashboard

This release **does not talk to the physical SQ-5**. It does not claim to read mixer faders, or operate hardware. The SQ-5 passive TCP observer in `hearing.sq5` is still only an optional connectivity probe, not a state reader. The local command simulator has deliberately **no device transport implementation**, and there is no automatic connection to the mixer.

## Interactive offline hearing dashboard

Run `python -m http.server 8000` from this folder and open `http://localhost:8000/hearing-dashboard.html`. Load `example-measurements.jsonl` to view the last block's individual channel levels. Optionally load `sq5-patch.json` (unverified labels will remain clearly marked). For a new WAV file:

```powershell
python -m hearing --wav demo-four-channel.wav --output measurements.jsonl
```

Import `measurements.jsonl` into the dashboard. The browser doesn't send these files to a server. The dashboard does **not** capture live audio; that remains available only via the separate Python CLI and compatible input drivers. Meter values are dBFS, not room SPL.

## Virtual SQ-5 and safe command planning

```powershell
python -m control --demo --audit simulation-audit.json
```

By default, all USB channels are unverified, so the simulated fader command is **blocked by design**. To exercise a permitted test, make a COPY of a patch profile, confirm the USB 1 input and tap against a *non-operating* test patch, and set its `source`, `tap`, `label`, and `verified: true`. Set overall `verification: "partial"` and run:

```powershell
python -m control --patch your-test-patch.json --demo --audit simulation-audit.json
```

The simulator operates only on a virtual fader, never real routing or outputs. Allowed virtual changes are at most ±3 dB per action, with bounds -60 to 0 dB, patch verification, matching state revision, explicit confirmation, and an armed simulation. The demo saves/restores a memory snapshot and generates a JSON audit log. **These virtual limits are not a safe hardware policy**: we must derive hardware-specific safety constraints and confirm mixer behavior before ever adding real writes.

## SQ-5 real test at church (later)

1. Obtain permission to test outside services and make an independent backup of the church's working scene.
2. Install the manufacturer SQ Windows driver. Verify USB-B streaming configuration at the console; 32-channel access may need an ASIO-capable host rather than the included PortAudio wheel.
3. Open the mixer I/O > USB output patch screen and verify *which actual sources* reach each USB output. Do not assume channel numbering maps to socket numbering.
4. Use an offline test signal or a noncritical input to verify capture without changing the working house mix.
5. Review diagnostics and patch labels. **Do not enable automated mixer writes**. No hardware control implementation ships in v0.5.

## Tests

```powershell
python -m pip install -r requirements-hearing.txt
python -m pytest -q
```

The 21 automated tests cover existing hearing and inventory utilities plus simulation authorization, state revision, plan tampering, unverified patches, bounds, and rollback. This does not count as hardware validation.
