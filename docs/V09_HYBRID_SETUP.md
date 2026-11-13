# SoundPilot v0.9 — Hybrid setup and soundcheck foundation

v0.9 starts from v0.8 commit `d7c337f93a2184d763463661ce02cdf450c17a75` and uses branch `soundpilot-v0.9-hybrid-setup`. It preserves the original autonomous digital sound engineer vision. The immediate implementation prioritizes saved equipment/patch preparation, measured gain evidence and operator handoff. This is not the final product or a completed physical auto-soundcheck system.

## Run without disturbing the existing installation

Use a separate worktree, Python environment, test database and port. From your existing Git repository root:

```powershell
git fetch origin
git worktree add -b soundpilot-v0.9-hybrid-setup ..\soundpilot-v09 origin/soundpilot-v0.9-hybrid-setup
git -C ..\soundpilot-v09 branch --set-upstream-to=origin/soundpilot-v0.9-hybrid-setup
cd ..\soundpilot-v09
.\Install-SoundPilot.cmd
.\Start-SoundPilot-Test.cmd
```

If that local branch already exists, use `git worktree add ..\soundpilot-v09 soundpilot-v0.9-hybrid-setup` instead of `-b`; a branch already checked out in another worktree cannot be checked out twice. Do not force, reset or discard local edits.

Installation uses Python 3 and creates this worktree's `.venv`, then installs `requirements-hearing.txt`. Python tests here run on 3.12. Network access may be needed for first installation; the installed local demo/analysis workflows need no cloud or ChatGPT. Stop and read any installation error before proceeding.

After first installation you can double-click **Start-SoundPilot-Test.cmd** for this isolated demo; VS Code and repeated Python commands are not required. Keep the launcher terminal open while using it.

The launcher opens **http://127.0.0.1:8769/app.html** from the new worktree's backend. Your original port 5500 Live Server and original code/data remain untouched. The test workspace intentionally starts separately from your existing SoundPilot SQLite data. Browser preferences are origin-scoped: your old Sound DNA/equipment remain at their old origin, not deleted because a new port has empty browser storage. Use existing export/import features for an intentional transfer; there is no automatic migration of legacy browser equipment into the new detailed engine inventory.

For normal use after review, `Start-SoundPilot.cmd` uses port 8765 and the existing default workspace `%LOCALAPPDATA%\SoundPilot` on Windows (otherwise `~/SoundPilotData`). Only one process can own a SQLite workspace; stop an older backend normally before using that default. Launchers refuse to kill another process, reuse an old build or silently substitute a different live input. The original VS Code command remains supported:

```powershell
python -m hearing.service --demo --ui-origin http://127.0.0.1:5500
```

Open the correct worktree in VS Code and `index.html` with Live Server; Ctrl+Shift+R refreshes cached scripts. Use the actual origin if hostname/port differs. For a chosen microphone/interface, list devices and start explicitly:

```powershell
python -m hearing --list-devices
python launcher.py --live --device INPUT_INDEX --channels 1 --rate 48000
```

Use the worktree `.venv` Python when calling directly if your shell has not activated it. `Start-SoundPilot.cmd` defaults explicitly to synthetic demo. Demo never opens a microphone or plays test audio.

## What is working

| Feature | Implementation and evidence boundary |
| --- | --- |
| Detailed equipment | All 20 requested categories: mixer, interface, stage box, microphones/DI/wireless, acoustic/electric guitar, processors/amps, bass, keyboard, acoustic/electronic drums, mains/subs/amps/processor, monitors and IEMs. Stores manufacturer/model, documented connections, arbitrary bounded specifications, manual URL and operator review. No invented manufacturer specs or automatic physical controls. |
| Patching wizard | Connection guidance before saving, cable/DI/power confirmations, explicit mixer/capture/tap/source labels, conflict rejection, saved assignments and intentional replacement with prior mapping history. Operator confirmation is not machine-verified wiring. Apply saved source types to Hearing explicitly; other profile/context values remain intact. |
| PA module | Powered/passive distinction, nominal parallel-impedance calculation for identical passive cabinets, minimum-load and matching rated-load checks, continuous-power warnings and manufacturer protection/measurement prerequisites. Always returns review-required or blocked, never automatic approval or knob percentages. |
| Gain evidence | Quick input snapshot plus a three-second performance capture. Captures exact target samples, peak, weighted RMS, crest, rail counts and digital headroom; interruptions fail the capture. Near-full-scale inputs are not “repaired” by attenuation. A bounded negative digital-trim level prediction can be displayed for limited headroom, clearly algebraic, unapplied and unsupported by the physical adapter. No automatic analog gain/trim/fader boost. |
| Resumable soundcheck | Seven stages from readiness to final band review/handoff. Saves notes, explicit deferrals and completed gain summaries transactionally. Restart preserves progress but requires new qualification; old evidence remains historical and cannot authorize an adjustment. Software-required evidence gates can be deferred only with an explicit unresolved reason. |
| Handoff | Stops virtual automation, records receiving operator, unresolved/unverified checks, notes, model result and virtual channel-state snapshot. Saved report IDs are immutable, hash-checked and retained. A report is not acoustic/electrical safety certification. The stored snapshot does not automatically restore into another backend or real console. |
| Hearing extension | Coarse spectral overlap indicators bounded to 20 active-channel pairs; overlap is not confirmed masking or intelligibility. Existing v0.7/v0.8 diagnostics, virtual trials, comparisons, profiles and preferences remain. |
| PA measurement foundation | Offline synchronous electrical-reference/measurement WAV transfer estimate with delay, relative magnitude/phase and coherence. Rejects clipping/silence, qualifies sufficient excitation/consistency. No SPL calibration, live AutoEQ, speaker tuning, polarity correction or audio generation. |
| Local launcher | Runtime-source fingerprint, workspace identity and capture mode/configuration checks; existing matching backend reused; old/unknown/busy service refused; SQLite exclusive locking prevents duplicate ownership even across ports. No process killing of an unrelated backend. |
| Update safety | Existing VS Code task remains. Script now skips development branches and refuses running SoundPilot processes on any port, tracked edits, divergence or failed process inspection. `main` remains fast-forward only. No unmerged branch is automatically installed. |
| Future integrations | Explicit mock/passive SQ-5 adapter with no physical write path; local stdio read-only MCP fixture tools. Neither is a validated hardware integration or live ChatGPT connection. |

## Guided demo workflow

1. In **Smart Setup**, add a source profile (e.g. a microphone with manufacturer/model explicitly marked unverified) and a digital mixer profile. Device IDs are unique; a corrected profile can be added under a new ID rather than overwriting the old one.
2. In the patching wizard choose **Simulation / demo plan** when no real source is connected, then choose the source, its documented connector, target input/capture channel and tap. Ask for connection guidance. For the demo, capture channel 1 is labeled `Demo vocal tone`; the label field offers actual current capture labels. Never label demo routing as a verified physical SQ-5 patch.
3. Confirm the simulated plan or actual cable endpoints/power review according to the explicit scope. Demo mode refuses a physical signal-path confirmation. Save the assignment. An explicit replacement preserves the previous patch record. Apply source types to Hearing if desired; this resets diagnostic/reference continuity without patching hardware.
4. Confirm the backend source/setup and qualify this run. Review readiness and advance. Ask the performer for expected performance level, confirm, and capture three seconds. In a demo this remains synthetic evidence. Save the completed capture; without saving, capture progress is transient.
5. Review each stage. Use the existing **AI Mixing Intelligence** for actual bounded virtual correction experiments. Missing physical PA, acoustic or protection checks should be explicitly deferred with reasons; checking a stage does not verify those facts.
6. At stage 7, enter the sound-team operator and notes, then **Stop automation & save handoff**. The report includes unverified PA/historical evidence instead of silently declaring service readiness. Start a new soundcheck only after handoff; saved equipment/patches and previous reports remain.

Example connection topology (human-traced, never camera-inferred):

```mermaid
flowchart TD
  A[Instrument or microphone] --> B{Documented output}
  B -->|High impedance| C[Suitable DI]
  B -->|Mic or compatible line| D[Confirmed mixer input]
  C --> D
  D --> E[Confirmed capture tap]
  E --> F[Local measurement input]
```

## Persistence, security and recovery

The original `settings`/`sessions` tables are preserved. Additive `hybrid_events` and `hybrid_handoffs` tables and a dedicated `hybrid_setup` settings key store setup state. The SQLite application ID/version remain compatible with the earlier store; no table or existing data file is dropped or rewritten as blank. New operations use the same local Origin/session-token/JSON checks plus setup revision and backend instance guards. Responses are rendered as text; no raw PCM is persisted by setup/gain capture.

Each setup event hashes its previous event and a canonical payload containing the state hash; handoff hashes are linked in events. Startup/read verifies the chain, state and report hashes and refuses mismatches without replacing data. This detects partial tampering/inconsistency, not a malicious administrator rewriting the entire database/chain; there is no independently signed external anchor. Setup history is bounded to 5,000 events and 250 KB current state; it refuses further writes instead of deleting history. The UI/export returns the latest 200 events and 20 reports; older reports remain stored, but full history pagination/archive tooling is not yet implemented. Patch history holds at most 100 replacements.

Finish/save before stopping. Completed setup edits and handoffs persist; unsaved three-second captures, v0.8 virtual snapshots/authorization/budgets and active raw measurement buffers do not. Input gaps/drops/layout changes interrupt gain capture. A failed capture-start save stops that job. A storage failure preserves existing records and produces an error; retry only after resolving storage. Stop the backend before copying the database. Keep the original workspace backup when testing another build. Handoff stops virtual automation even if a later database write fails, so a failed save does not leave autonomy running.

**Default workspace remains the same** when choosing normal launch. The isolated test instructions deliberately use another directory so the existing installation need not be touched. Do not use two ports with the same database to bypass its lock.

## Measurement and read-only integration commands

Use a synchronized two-channel, 1–10 second integer-PCM WAV, electrical reference first and measurement second:

```powershell
python -m hybrid.measure --wav synchronized-pair.wav --reference-confirmed --output relative-response.json
python -m integrations.sq5_readonly
python -m integrations.mcp_readonly
```

Measurement checks known digital conditions but cannot independently prove reference routing, mic calibration, physical synchronization, firmware or room coverage. Delay is integer-sample, searched within ±100 ms; a boundary result is unqualified. Magnitude/phase follow delay compensation. Excited-bin coverage and median magnitude-squared coherence are heuristic gates, not universal professional measurement criteria. No automatic correction follows the result. Output files are created exclusively and not overwritten.

See [SQ-5 and conversational boundaries](SQ5_AND_CONVERSATION_BOUNDARIES.md) and [competitor evidence](COMPETITOR_FEATURE_ANALYSIS.md). Critical analysis and Stop remain local and independent of ChatGPT/cloud.

## Approved-release preparation

`verify_release.py` verifies an offline `soundpilot.release.v1` approved-release manifest and contained file hashes against a separately trusted manifest SHA-256. It refuses an active backend at the selected port, path traversal/symlink escape, development channel or file mismatch. It **does not install/download/restart anything** and is not a signature service. No approved v0.9 release manifest is fabricated for this unmerged branch. A future approved distribution must provide digest trust/signing, complete-file coverage, dependencies, backup/rollback and installation acceptance tests.

## Tests and limitations

Run from this worktree with its Python environment:

```powershell
python -m pytest -q
node --test tests/*.test.cjs
```

**Current results: 221 Python tests and 51 JavaScript checks passed.** The single Python warning is a dependency pytest deprecation warning. Tests cover existing v0.8 behavior plus all equipment categories, patch confirmation/conflicts/replacement, PA load constraints, gain captures, restart/qualification, handoff/Stop, report integrity, disk failure, SQLite locking, transfer estimation, launcher startup/reuse, read-only boundaries and pinned release verification. JavaScript tests execute the actual controller modules in DOM harnesses. The portable launcher starts/reuses a real subprocess in Linux tests; Windows CMD/PowerShell/console behavior still requires native Windows smoke testing. The Windows console lifecycle test is explicitly skipped on Windows rather than pretending to validate it there.

Chromium rendering was attempted; the environment refused its process-singleton socket (`Operation not permitted`). No screenshot or successful visual browser test is claimed. Native Windows/browser layout, tablet accessibility and actual microphones/SQ-5 remain unverified.

Not completed in v0.9: automatic physical gain, native SQ-5 parameter readback/control, real-time acoustic measurement/AutoEQ, protection limiter design, automatic gating, source-masking correction, subjective intelligibility/quality validation, trained instrument recognition, genre-aware optimization, live ChatGPT integration, signed update installation, or commercial deployment. Equipment specifications are operator-supplied, not a prevalidated model-specific PA database. The soundcheck is an evidence-gated **operator-guided foundation**, not a fully autonomous physical system. [The full roadmap](MASTER_DEVELOPMENT_PLAN.md) retains that destination.
