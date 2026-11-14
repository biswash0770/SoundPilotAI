# SoundPilot AI — permanent vision and development gates

Updated 2026-11-13 for v0.9. The product remains an autonomous **digital** sound engineer for churches, restaurants, concerts and live events. Humans handle physical tasks with SoundPilot guidance; the mature system should directly configure and operate supported digital mixing once connected, tested and authorized. It is not being reduced to a recommendation-only assistant. The first physical target remains Biswash's church Allen & Heath SQ-5.

## Hybrid architecture

```mermaid
flowchart TD
  A[Local audio and room evidence] --> B[Local diagnostics and decisions]
  B --> C[Independent safety controller]
  C --> D[Capability-scoped mixer adapter]
  D --> E[Verified state and audio readback]
  E --> B
  F[Dashboard and human override] --> C
  G[Optional conversational requests] --> C
  B --> H[Local setup and handoff storage]
```

The local Windows engine owns measurement, storage, real-time work and safety. The dashboard owns beginner-friendly setup, equipment, hearing, soundcheck, mixing, Sound DNA and handoff. Optional conversation may explain evidence and eventually request authorized typed workflows. It must never replace local Stop, permissions, bounds or readback. Hardware's normal audio path must continue independently of a crashed or disconnected SoundPilot process.

## Current foundation

- v0.6 unified UI and Python measurements; original tools/data retained.
- v0.7 explainable hearing diagnostics, source assignments, quiet references, local soundcheck summaries and musician preferences.
- v0.8 deterministic mixing, independent safety, same-PCM virtual trials, readback/rollback, source-aware refusals and labeled evaluation tooling.
- v0.9 adds durable scoped equipment/patch setup, PA compatibility review, three-second gain evidence, stage progress/deferrals/handoff, relative dual-channel measurement foundation, launcher and read-only integration boundaries.

These milestones are engineering foundations, not validation of autonomous physical mixing. Synthetic tests establish tested cases only. There is no fixed number of versions that makes the product finished; each capability must pass its acceptance gates.

## Immediate product priority: exceptional setup and pre-service soundcheck

| Gate | Target behavior | Remaining evidence and implementation |
| --- | --- | --- |
| Equipment and patching | Identify exact models, verified connection/power needs, physical instructions, confirmed digital source/tap mappings. | Manufacturer-validated model-specific profiles, editable/archived configuration versions, stage-box protocol validation and full inventory migration. Camera guidance can assist visible setup, never infer hidden wiring as fact. |
| Gain staging | Representative performance acquisition, tap-aware analog/digital headroom, bounded setup actions on supported preamps/trim. | Longer/broader performance validation, calibration/noise qualification, verified hardware preamp capability/readback and controlled acceptance tests. v0.9 only measures and predicts virtual levels; no preamp commands. |
| Individual instruments | Source-appropriate levels, noise, frequency/dynamics evidence and musician feedback. | Rights-cleared labeled real recordings, false-positive/negative analysis across instruments/genres, human listening and controlled failure/recovery tests. No unvalidated instrument recognition. |
| Digital mix | Source-aware EQ/dynamics/gating/balance and masking analysis, closed-loop keep/restore decisions. | Realistic temporal/bus/latency models, validated gating/masking interventions, objective guards plus human quality evaluation. Current virtual model is intentionally limited. |
| PA and subs | Documented speaker/amp/DSP configuration, main/sub crossover/polarity/delay/level verification and calibrated measurements. | Approved model-specific presets/protection design, calibrated live dual-reference and multi-position measurements, limiters/loading verification and specialist acceptance. No universal volume percentages or protection guesses. |
| Monitors and IEMs | Per-musician preferences, controlled checks, verified send/routing/level limits and override. | Dedicated safety validation and actual system testing before any automatic monitor/IEM write. Remain human-only now. |
| Handoff and operation | Durable reviewable soundcheck, unresolved issues, supported scenes/snapshots, explicit team takeover and reliable recovery. | Full archive/history management, signed/externally anchored audits, verified persisted snapshot restore and native Windows/tablet acceptance. No automatic restart of autonomy after a crash. |

## Preserve full autonomous live mixing

After setup is reliable, extend pre-authorized digital control to faders, EQ, dynamics, supported gains, routing and monitors only through tested capabilities and permissions. Improve temporal awareness, musical context, channel interactions, feedback uncertainty and human takeover. Monitor live results with freshness/conflict checks and bounded action frequency; independently reject unsafe proposals. Real acoustic changes need measured evidence, not only a parameter readback.

Genre-aware mixing, musician preferences, team preferences and venue Sound DNA remain core goals. Preference requests must be stored separately from measured facts and safety constraints; they cannot override protection. Audience/room feedback needs transparent collection and validation, not a fabricated satisfaction score.

## Physical SQ-5 and multi-brand expansion

1. Verify actual firmware, Windows driver/interface exposure, USB output-to-capture patch and measurement taps.
2. Establish officially documented read-only state access and parameter capabilities. Passive bytes are not a verified snapshot. Do not infer EQ/preamp control from unrelated mixer families or app features.
3. Exercise a supervised test bench with no audience, explicit parameter permissions, hard limits, independent Stop, manual control, state readback and verified recovery.
4. Only after actual validation and explicit authorization, add narrowly scoped physical write support. Present master outputs, phantom, routing, limiters and monitor/IEM controls as separate safety-critical capabilities.
5. Add Yamaha, Behringer, Midas and other brands as independently validated adapters, not shared undocumented command guesses.

## Conversation and commercial product

Build an authenticated, scoped conversational integration only after read-only fixtures and local permission enforcement are proven. No remote tunnel or account link is enabled automatically. Commercial distribution additionally needs Windows installer/driver lifecycle tests, signed/pinned approved releases, safe update/rollback, backups/recovery, privacy/retention, accessibility, support and representative venue pilots. Never update during a soundcheck/live service or automatically install unmerged development branches.

Current PRs are reviewable development work. No milestone authorizes automatic merge, deployment or physical mixer control.


## v0.9.1 reliability and volunteer setup

This milestone adds bounded verified local startup/reuse, serialized launches, authenticated graceful shutdown, a native desktop controller, optional versioned shortcuts and isolated installer self-checks. Named church plans preserve previous setup before a confirmed load and invalidate historical gain/qualification evidence. Volunteer next-action/channel status and typed PA fields make the existing seven-stage flow clearer without inventing physical settings.

These improvements support the complete autonomous digital sound engineer goal above. They do not replace it with a suggestion-only product or authorize physical mixer writes. Native Windows acceptance, calibrated acoustic validation, manufacturer-backed PA profiles and signed installer/update distribution remain gates; see [v0.9.1 evidence and limitations](V091_LAUNCHER_FIX.md).


## v0.9.2 Windows stability and distribution

Windows launch now uses CPython's direct-interpreter/venv-environment strategy to preserve strict PID and Python-prefix identity. Self-check validates child exit, log release, SQLite reopening and temporary cleanup while retaining original failures. A versioned per-user installation separates application files from saved church data; ZIP update guidance requires manual review and never invents release approval. Existing Smart Setup, PA, seven-stage soundcheck, Hearing, virtual mixing, Sound DNA and full autonomous digital engineering goals are unchanged. Native Windows CI/laptop acceptance remain explicit gates; see [v0.9.2 installation and evidence](V092_WINDOWS_INSTALL.md).
