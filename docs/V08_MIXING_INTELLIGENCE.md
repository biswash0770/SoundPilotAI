# SoundPilot v0.8 — AI Mixing Intelligence

## Baseline and branch

Development starts at `e2e58b93cac1916f4defb8cfda9d216a9a939285` on `soundpilot-v0.7-hearing-intelligence`, including the safe VS Code updater. That baseline passes 138 Python tests and 38 JavaScript checks. At inspection, `main` was still v0.6; v0.7 PR #2 was open. v0.8 uses the separate branch `soundpilot-v0.8-mixing-intelligence` and a stacked pull request targeting v0.7. Nothing is merged or deployed automatically.

The existing updater script and VS Code task are preserved byte-for-byte. They follow the currently selected branch's upstream, never switch branches, skip tracked edits/running backend/divergence, and only fast-forward. v0.8 will not appear on `main` merely because the development PR exists.

## Run in your existing Windows/VS Code folder

Stop the Python backend with Ctrl+C. In the terminal opened at the repository root (`soundpilot-mvp`, where `app.html` lives):

```powershell
git status --short
git fetch origin
git switch soundpilot-v0.8-mixing-intelligence
git pull --ff-only
python -m pip install -r requirements-hearing.txt
python -m hearing.service --demo --ui-origin http://127.0.0.1:5500
```

Preserve/commit any local edits before switching; do not discard them. If Git reports local edits, stop and resolve them instead of forcing the checkout. The first switch automatically tracks `origin/soundpilot-v0.8-mixing-intelligence` when that branch exists only on origin.

Keep Python running, open `index.html` using VS Code Live Server, and hard-refresh the browser with Ctrl+Shift+R. Your existing `http://127.0.0.1:5500/soundpilot-mvp/app.html` address remains valid when Live Server serves the parent folder. The path may differ when opening `soundpilot-mvp` itself; use Live Server's generated address. The `--ui-origin` flag uses only the exact scheme/hostname/port, never the folder path. Dashboard prints the right command for the actual browser origin.

## Try a virtual autonomous experiment without equipment

1. Open **AI Mixing Intelligence**. Select the synthetic bass-heavy case and click **Analyze source**.
2. Review diagnoses, frequency evidence, uncertainty, proposed correction, and input 1 → virtual channel 1. Synthetic cases explicitly assign a vocal source profile; this is fixture metadata, not instrument recognition.
3. Check the map confirmation and click **Verify this virtual map**. Authorize virtual experiments and click **Arm virtual automation**.
4. Click **Run one autonomous cycle**. The engine chooses a candidate, the independent safety policy checks it, the adapter changes virtual state, and the same PCM is processed/measured before and after. The bass-heavy case normally accepts a 2 dB low-band cut in the model.
5. Try high-mid concentration or transient peaks after analyzing/verifying the new source. Clipped, silent, hum and held-note cases demonstrate refusal or no correction. A source change stops automation. No audio is played.
6. Save a snapshot before experimenting. Restore requires current revision and explicit confirmation. **Manual override** latches AI automation off until Python restarts; manual virtual controls remain available. **Emergency Stop** and the existing global **Stop simulation** stop AI automation and cancel pending virtual proposals.

**Run up to three cycles** is a bounded browser-driven sequence at 2.5-second intervals, not an unattended server mixer. Every cycle needs fresh evidence, authorization, mapping and a remaining budget. Reusing identical evidence or reaching a limit stops the run; the second cycle on a fixed synthetic signal is intentionally refused. Re-arming does not reset budgets. Switching tabs/backend or closing the page cancels scheduled browser cycles. No background hardware adjustment exists.

## Implemented components

| Component | Actual behavior |
| --- | --- |
| Decision rules | Interpret v0.7 diagnostics and operator source profiles. Propose attenuation-only virtual fader/headroom, low-band EQ, high-mid EQ or compressor-threshold experiments when their numeric prerequisites hold. |
| Refusal policy | No automatic action for input clipping, near-full-scale input, DC offset, hum or possible feedback. No gain boost for silence/noise. Unknown sources cannot receive tonal/dynamics experiments. Bass/drum content is not automatically treated as excess bass. |
| Safety controller | Separate module with its own hard bounds and evidence eligibility checks; it does not import the decision engine. Rejects unsupported fields, nonfinite values, incorrect profile/map, physical capabilities, stale/low-quality data, state revision conflicts, unqualified objectives and fabricated evidence. |
| Virtual adapter | Shares the existing SQ-5 simulator and lock. Memory-only, explicit virtual device/firmware identity, advertised capabilities, strict bounds and revision-checked writes. No physical transport factory or hardware implementation. |
| Experiment transaction | Snapshot, safety-authorized write, readback of changed and unchanged parameters, process identical PCM, test measured objective and guardrails, accept or restore and stop. |
| Audio features | Frequency-band proportions, crest factor, 10 ms envelope rise counts, short-window envelope percentile spread, and input RMS relative to the loudest captured channel. These are descriptors, not instrument recognition, EBU loudness, programme dynamic range or perceptual mix ratings. |
| Quiet reference | Existing v0.7 operator-declared quiet capture is exposed as a conditional captured-background estimate. It is invalidated on discontinuity/profile changes. The quiet condition remains unverified; digital silence has no invented SNR margin. |
| Church soundcheck | Preparation guides for lead/background vocals, acoustic/electric guitar, bass, keyboard, acoustic/electronic drums, speech, monitors and IEMs; revision-checked source assignment. Existing reports, notes, musician preferences, inventory and Sound DNA remain available. |
| Evaluation | Recorded integer-PCM WAV analysis, offline virtual trials, and labeled recording-level TP/FP/FN/TN, precision and recall, separated by declared synthetic/real origin. |

### Bounds and interpretation

Virtual fader: −60 to 0 dB, at most 3 dB attenuation per action. Low/high-mid EQ: −6 to 0 dB, at most 2 dB attenuation. Compressor threshold: −36 to 0 dB, at most 3 dB reduction. At least two seconds between channel attempts, at most six attempts per service session and six dB accumulated change per channel/parameter, including unsuccessful authorized attempts. No identical evidence/channel/parameter retry. No physical preamp, phantom, routing, monitor or IEM commands are supported.

Rule applicability `0.9` is a deterministic policy marker, **not** a calibrated confidence probability. Causal explanations remain unconfirmed. The independent controller recomputes the model features instead of trusting the recommendation's evidence. User intent here authorizes bounded virtual tests; these thresholds do not establish that an audible fault exists or that any cut is desirable in church.

The DSP model uses block FFT gain in 20–250 Hz and 2–8 kHz, a memoryless 2:1 compressor before the fader, and per-channel attenuation. It does not implement SQ-5 PEQ, compressor attack/release, routing, buses, acoustic summation, latency, feedback propagation, noise generators or amplifier behavior. FFT block boundaries can produce artifacts. Nothing is played or routed to an output. This model is for falsifiable offline experiments, not real-time audio playback or firmware emulation.

Acceptance needs the selected model objective to decrease by more than 0.001 for a band ratio or 0.1 dB otherwise, no peak increase over 0.1 dB, and no more than 4 dB RMS loss. These are engineering trial checks, not subjective quality scores. A pure bass tone may retain a 100% low-band ratio after attenuation; that trial is rejected and restored rather than called an improvement. Compression can likewise fail to improve crest factor and be restored.

## Current Python input and recorded audio

Select **Current Python input** to copy the existing diagnostic engine's half-second transient PCM buffer and run it through the virtual model. Capture requires warmup, fresh data, continuous measurements and explicit input i → virtual channel i review. Only the simulator's first four channels currently have verified synthetic mappings. No physical routing verification is implied. Device identity, channel labels, source context, backend instance and rate are bound to the mapping. Changes invalidate or fail its checks.

For offline recordings (16/24/32-bit integer PCM WAV, 0.5–900 seconds, 8–192 kHz, 1–32 channels):

```powershell
python -m mixing --wav "C:\Audio\vocal-test.wav" --source-profile vocals --output vocal-preview.json
python -m mixing --wav "C:\Audio\vocal-test.wav" --source-profile vocals --authorize-virtual --output vocal-trial.json
```

No playback/upload occurs. The analysis streams the recording and retains only a half-second tail. Diagnostics in the trial are the latest temporal report; an arbitrary final passage may not represent the whole performance. The CLI assigns the supplied profile to all recorded channels; use the existing backend's per-channel profile UI for mixed-source multichannel input. Output files are created exclusively; existing reports are never overwritten.

To evaluate labeled recordings, use a JSON manifest with this schema and one or more cases:

```json
{
  "schema": "soundpilot.diagnostic-evaluation.v1",
  "cases": [
    {"id": "quiet-vocal-1", "path": "vocal-quiet.wav", "profile": "vocals", "origin": "real_recording", "expected_codes": ["LOW_SIGNAL"]}
  ]
}
```

Paths are relative to the manifest. `expected_codes` must be human-reviewed complete recording-level labels, including expected informational patterns. `origin` is an operator declaration, not independently verified provenance. Run:

```powershell
python -m mixing --manifest recordings.json --output recording-evaluation.json
```

This counts whether a code appeared in any analyzed block. It does not measure event localization, severity accuracy, perceptual causes, accuracy on unseen venues, or safe acoustic levels. Label errors change the reported false positives/negatives. Zero denominators yield null precision/recall.

## Reproducible benchmark and validation

```powershell
python -m mixing.fixtures --output diagnostic-fixtures-v08
python -m mixing --manifest diagnostic-fixtures-v08/manifest.json --output synthetic-evaluation-v08.json
python -m pytest -q
node --test tests/*.test.cjs
```

The generator refuses an existing directory. The committed `V08_SYNTHETIC_EVALUATION.json` contains nine deterministic WAV-derived synthetic cases, **zero real recordings**, no unexpected codes against the declared labels, and two missed sustained-tone labels on the harmonic hum cases. Hum itself was detected in both. This small self-authored dataset does not establish general reliability; the misses are retained rather than changing labels to match the engine.

**Validation: 176 Python tests and 44 JavaScript checks passed**, including the complete preserved suites and actual service/offline CLI tests. The only Python warning is a dependency pytest deprecation warning. Tests cover EQ/dynamics/fader model effects, clipping/noise/silence/feedback refusal, low confidence, unknown profiles, unsupported/malicious recommendations, fabricated evidence, physical-device refusal, wrong mappings, manual conflicts, stale/missing input, limits/cooldowns/repeated evidence, Stop/override, snapshots, failed/no-effect trials, collateral state corruption, connection failure and restore. Existing Python and JavaScript suites remain included.

Browser-rendering validation was attempted with installed Chromium through Playwright. Launch failed at `process_singleton_posix.cc` with `socket() failed: Operation not permitted`. Automated DOM and API checks passed but do not replace actual Windows browser rendering/accessibility tests. No SQ-5 or real microphone is needed to exercise synthetic and offline virtual tests.

## Persistence and remaining limitations

v0.7 local SQLite reports/profiles and all browser storage keys are preserved. v0.8 virtual state, safety budgets, authorization, snapshots and audit logs are memory-only (latest 200 internal events; latest 100 returned/exported); export the virtual audit before restarting. Restarting loses that virtual session, not the saved v0.7 soundchecks or preferences. No schema migration or automatic data deletion is introduced. Stop is a virtual control; Ctrl+C stops Python capture.

Representative, rights-cleared, human-labeled real recordings are not present in the repository. Real-recording evaluation is supported but no real-world diagnostic reliability, subjective improvement or physical capture behavior is claimed. Genre/team context is preserved for future rules; no genre recognizer or preference optimizer is implemented. Room acoustic inference, calibrated SPL, source separation and autonomous physical mixing remain unverified future work.

Future adapters must supply verified capability ranges, channel mapping, firmware compatibility, readback and transport/permission boundaries. Allen & Heath physical SQ-5, Yamaha, Behringer and Midas have **no enabled adapter** in this release. A capability interface is not a working hardware integration. Physical writes remain disabled and require a separately validated future milestone.

Implementation references: [NumPy real inverse FFT](https://numpy.org/doc/stable/reference/generated/numpy.fft.irfft.html) for the model transform pair, and [official Allen & Heath SQ processing documentation](https://support.allen-heath.com/hc/en-gb/articles/45946563062929-SQ-Processing) to distinguish real console processing from this deliberately simpler model. Neither reference establishes protocol/firmware compatibility for SoundPilot.
