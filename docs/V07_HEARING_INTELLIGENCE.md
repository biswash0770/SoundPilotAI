# SoundPilot AI v0.7 — Hearing Intelligence

## What changed

v0.7 adds an explainable diagnostic layer to the merged v0.6 service. The existing app, virtual SQ-5, storage keys, equipment tools, Live Server origin allowlist, and simulator controls remain. No physical mixer adapter, automatic adjustment, audio playback, cloud audio upload, or new runtime dependency is introduced.

The engine computes signal evidence and labels **possible** causes. It is a deterministic DSP/rule system, not a trained listening, instrument-recognition, feedback-protection, or sound-quality model. The objective is useful, inspectable hypotheses for a person to verify.

## Run through VS Code Live Server

```powershell
python -m hearing.service --demo --ui-origin http://127.0.0.1:5500
```

Open `index.html` with Live Server, enter Live Hearing, and click Connect measurements. Its new **Hearing Intelligence** panel shows alerts, evidence, source assignment, and troubleshooting. Use the exact browser origin if the hostname or port differs. Demo audio is synthetic; its held tones may correctly produce informational tonal observations, which do not mean the demo is faulty.

For physical input, list devices first and use your actual input/rate:

```powershell
python -m hearing --list-devices
python -m hearing.service --live --device 9 --channels 1 --rate 48000 --ui-origin http://127.0.0.1:5500
```

The device number is an example, not a saved guarantee. Stop the previous service with Ctrl+C before switching modes. All prior driver, ASIO-channel, SQ-5 routing, and hardware-validation limitations still apply.

## Operator-selected source profiles

Add `--source-profiles hearing/source-profiles.example.json` to the service command only after editing that file to match your actual channel assignments. Supported values are `unknown`, `vocals`, `drums`, `bass`, `guitar`, `keyboard`, and `speech`. Without an assignment, the engine uses unknown, regardless of labels such as "Bass guitar". These assignments do not verify physical routing and are not recognized instruments.

The example contains:

```json
{
  "schema": "soundpilot.hearing.profiles.v1",
  "channels": {"1": "vocals", "2": "bass", "3": "keyboard"},
  "context": {"genre": "Contemporary worship", "musician_preferences": {}}
}
```

`context` is preserved for future genre-aware reasoning and musician preferences; it does not currently generate a mix, change source identity, or control any equipment. Profiles can now be assigned and saved in Live Hearing using the local revision-checked `/api/hearing/config` endpoint. A CLI file remains an optional run override. These profile updates cannot adjust a mixer. See [the guided soundcheck workflow](SOUNDCHECK_WORKFLOW.md) for local storage, references, saved reports, musician feedback, and comparison.

## Evidence and confidence contract

Each alert contains a stable channel/code ID, channel number and label, source profile/assignment, severity, finding type, observation, possible cause, frequency range, numeric evidence with units/thresholds, confidence explanation, and troubleshooting steps. `automatic_action` is always `none`.

Measured PCM evidence and a possible cause are separate fields. Observation confidence `high` means the displayed numeric pattern was computed from the incoming PCM under these rules; it does not establish correct physical routing, calibration, room audibility, subjective quality, or the cause. Cause confidence is `unconfirmed` and probability is null. These are not calibrated classification scores. All causal explanations need operator verification.

Severity prioritizes investigation: informational observations, warning patterns to examine, and critical digital rail-pattern events. It is **not** a room SPL or hearing-safety rating. A time-domain level/clipping alert lists the entire captured band (0 to Nyquist); that does not localize clipping to a frequency.

## Rules in this prototype

| Alert | Evidence/rule | Important alternative explanation |
| --- | --- | --- |
| Near full scale | Any sample with absolute value at least 0.999 | A digital peak alone does not prove analog clipping or audible distortion. |
| Clipping pattern | At least 0.5% near-full-scale samples and at least one three-sample flat rail segment | A rail-limited signal or DC-like source can show plateaus; analog cause is not confirmed. |
| No/very low/low signal | RMS at or below −110, below −70, or below −55 dBFS respectively | Silence or a distant/intentionally quiet source can be legitimate. No automatic gain increase. |
| DC offset (preserved v0.6 advisory) | Absolute mean normalized amplitude above 0.05 | Interface offset or unipolar content needs investigation; no automatic filtering. |
| Hum pattern | 50/60 Hz candidate ±3 Hz and harmonic bands through the fourth, combined ratio >0.3, fundamental ratio >0.05, prominence >12 dB | Bass notes and oscillators can match mains frequencies. Missing-fundamental hum may be missed. |
| Noise-like energy | Spectral flatness >0.35 over 80 Hz–16 kHz, active input above −55 dBFS, crest <16 dB | Percussion, synthesis, and room ambience can be broadband; no quiet reference establishes a noise floor. |
| Sustained tone | >55% narrowband energy and >15 dB prominence, stable within max(6 Hz, two FFT bins), observed for at least 1.5 seconds | Held musical notes and test oscillators are expected tonal content. This alert is informational. |
| Possible feedback | Sustained tone for at least 2 seconds, rise of at least 6 dB since onset, band level above −35 dBFS | Swelling notes/oscillators can produce the same evidence. Stable, low, fast-onset, drifting, and more complex feedback may be missed. |
| Low-frequency dominance | 20–250 Hz energy share above the source-profile threshold | Source content/proximity/rumble are hypotheses; relative energy is not proof of excessive bass. |
| Possible harshness | 2–8 kHz energy share above the profile threshold with narrow-tone ratio below 0.35 | Bright instruments, cymbals, and intentional effects can be legitimate. Perceptual harshness requires listening. |

Ratios use energy within 20 Hz to min(20 kHz, Nyquist). Noise analysis and all upper bounds are clipped to captured bandwidth. Hum prominence compares fundamental-band energy to a nearby median bin floor. This heuristic is intentionally conservative and is not a calibrated detection statistic.

| Assigned profile | Low-frequency ratio threshold | High-mid ratio threshold | Noise-like severity |
| --- | --- | --- | --- |
| Unknown | 0.85 | 0.70 | Warning |
| Vocals | 0.70 | 0.60 | Warning |
| Speech | 0.65 | 0.60 | Warning |
| Guitar | 0.90 | 0.75 | Warning |
| Keyboard | 0.95 | 0.85 | Information |
| Bass | Disabled; bass content expected | 0.85 | Warning |
| Drums | 0.98 | 0.95 | Information |

These are experimental heuristic thresholds, not a manufacturer recommendation or universal mix target. Drums/bass hum and drum tonal-balance flags are informational because that content can be expected. Real recordings and listening feedback are needed before changing confidence or performance claims.

## Timing and data handling

The capture callback still only copies input blocks to a bounded queue. DSP, diagnostics, JSON, and HTTP work remain outside the real-time callback. The engine retains a ring buffer of at most half a second per channel, uses DC-removed Hann-windowed one-sided FFT power, and updates spectral features roughly every quarter second of incoming samples. Level observations use the current block. Spectral evidence includes window duration, bin spacing, and feature age. This is a transient analysis buffer, not recording or source separation.

Rate/channel-count changes, reported capture drops/status warnings, a wall-time gap over max(0.75 seconds, three block durations), backwards timestamps, or a new engine reset continuity. Silence clears tonal history. An unreported driver gap may still be missed. The endpoint remains bounded to the newest report, not an accumulating alert log.

Disconnected/stale display data is explicitly marked historical. Imported reports are recorded evidence even if their measurements look healthy. Old v0.6/legacy files still display levels but cannot gain invented diagnostic evidence. New clients accept v0.6 and v0.7 service versions; an old v0.6-only client should be updated to see v0.7 diagnostics.

## Reproducible synthetic recordings and offline reports

Create nine mono 48 kHz integer PCM WAV fixtures without playing them:

```powershell
python -m hearing.fixtures --output diagnostic-fixtures
python -m hearing --wav diagnostic-fixtures/hum60.wav --intelligence --output hum-report.jsonl
```

Import `hum-report.jsonl` in Live Hearing. Files include clean multi-tone, silence, clipped sine, 50/60 Hz hum with harmonics, broadband noise, a rising feedback-like oscillator, bass-heavy content, and a harsh-band noise signal. The feedback-like fixture is **not a recording of actual feedback**. The generator refuses to overwrite an existing fixture set.

Add `--source-profiles` to offline analysis when using `--intelligence`. Legacy offline measurement commands remain available and preserve their earlier output schema unless intelligence is explicitly enabled. All diagnostics are derived from actual WAV PCM, not fixture filenames or labels.

## Validation and remaining work

Current results: **138 Python tests and 38 JavaScript checks passed**, including the preserved v0.6 suite. A service CLI smoke check verified v0.7 JSON, all frontend script resources, unique UI IDs, Live Server CORS, diagnostic report contents, and clean shutdown. Chromium launch was attempted but blocked by the environment's process-singleton socket restriction; DOM tests do not establish browser rendering or physical capture behavior.

Analog clipping below digital full scale, quiet noise below the activity gate, and short or steady feedback may be missed. False-positive and false-negative rates have not been evaluated on a labeled real-world dataset.

Run `python -m pytest -q` and `node --test tests/*.test.cjs`. Tests cover known synthetic patterns, clean controls, sustained-note/feedback distinctions, temporal reset, source assignments, 32-channel independence and buffer bounds, numeric evidence, FFT band level, future context, WAV serialization, live API output, and safe/historical diagnostic rendering. Existing v0.6 functionality tests remain in the suite.

A local non-guaranteed spot benchmark of 32 synthetic channels at 48 kHz/4096-frame blocks measured roughly 4 ms median and 55 ms worst analysis call over 30 iterations, with a 3.1 MB ring buffer. This includes engine measurements in this environment only, not device latency, callback deadlines, Windows performance, or end-to-end real-time certification.

No live SQ-5, measured venue dataset, physical feedback loop, real-instrument identification, calibrated SPL, or listening satisfaction has been validated. Full Chromium rendering is still subject to this environment's launch restrictions. Quiet-reference collection and report comparisons are now implemented as described in the soundcheck guide. The next validation stage is labeled real recordings, controlled non-service capture tests, false-positive evaluation per source/genre, and human listening comparisons. Hardware control stays disabled throughout this milestone.

## Implementation references

- [NumPy real-input FFT and Nyquist conventions](https://numpy.org/doc/stable/reference/generated/numpy.fft.rfft.html)
- [SciPy periodogram scaling and one-sided power notes](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.periodogram.html)

SciPy is not a runtime dependency. The implementation uses NumPy and its own window-normalized bin-energy calculation, verified against known-amplitude synthetic signals.
