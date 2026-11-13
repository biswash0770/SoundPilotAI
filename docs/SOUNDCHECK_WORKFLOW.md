# Guided local soundcheck

This extends v0.7 Hearing Intelligence without changing the v0.6 navigation or enabling physical mixer commands. The virtual SQ-5 remains a simulator. Use the Python backend and VS Code Live Server as before.

## Run

```powershell
python -m pip install -r requirements-hearing.txt
python -m hearing.service --demo --ui-origin http://127.0.0.1:5500
```

Open `index.html` with Live Server. Use the exact origin from the browser if its host or port differs. Connect measurements in Live Hearing. Demo samples are synthetic and never played. For a real microphone/interface, list devices and replace `--demo` with `--live --device INPUT_INDEX --channels 1 --rate 48000`, choosing a supported configuration. Stop the old backend before starting another.

## Operator workflow

1. In Live Hearing, refresh source assignments, select an input number and its known source type, then save. Unknown remains the default. This is an operator assignment, not instrument recognition or verified SQ-5 routing. Saving resets old diagnostic continuity and reference evidence. Finish an active soundcheck before changing profiles.
2. In Sound DNA, optionally save musician/monitor preferences. They remain in this browser, and can be exported. In Live Hearing, explicitly select **Include current Sound DNA and musician preferences** when saving a source profile to copy that context to the backend. Preferences do not generate mixer commands.
3. In AI Soundcheck, refresh the workspace. Optionally make the room/source quiet, confirm the quiet condition yourself, and collect a 1–10 second reference. It measures captured RMS; the software cannot independently establish that the source was quiet. Clipping invalidates a reference. A digitally silent reference produces no numeric margin. Values above a reference are level differences, not SNR, calibrated SPL, or a quality score.
4. Name the soundcheck, confirm local summary collection, and start. The service aggregates sample-weighted RMS, peak, near-full-scale counts, per-alert exposure time, and a bounded diagnostic event timeline. It stores no raw audio. Add notes and musician feedback, then finish and save. Feedback is an operator draft until finish succeeds. Cancel explicitly discards only the active unsaved summary.
5. View/export saved reports. History pages contain 20 entries; older reports are retained. Compare two reports on a history page. Completed reports must match capture mode, device identity metadata, channel labels, sample rate, and source/context configuration. Deltas do not prove an improvement in perceived sound; routing and hardware identity still need human verification.

## Local storage and recovery

The service uses Python's standard-library SQLite support. On Windows the default is `%LOCALAPPDATA%\SoundPilot\workspace.sqlite3`; otherwise it is `~/SoundPilotData/workspace.sqlite3`. Override with `--state-dir PATH`. Browser equipment, Sound DNA, and existing storage keys are preserved separately. Source assignments and finished reports survive normal backend restarts. A CLI `--source-profiles FILE` overrides the saved selection for that run; an explicit UI save persists the current selection.

Only one backend may open a workspace at a time. Stop it before backing up/copying the database and before restarting another service with the same directory. Foreign, corrupt, or newer-format databases are refused, not replaced with empty data. Storage failure leaves an unsaved active report available for retry while the service remains running. A crash or process termination loses an unfinished session/reference and unsaved feedback; finish/export before stopping. Saved report IDs are immutable and repeated finish requests do not duplicate reports. There is no automatic history deletion.

Profile changes use a persisted revision and backend instance ID to reject stale edits. Mutations require an explicitly allowed local origin, JSON content type, and the current service session token. Endpoints are `/api/hearing/config` and `/api/soundcheck`; they cannot issue hardware commands. This loopback service is for one trusted computer, not multi-user or remote hosting.

## Continuity and limits

Input gaps, capture warnings/drops, rate/channel/label changes, or a stopped input interrupt the session and clear reference evidence. Interrupted reports can be saved as interrupted, but cannot establish before/after comparisons. Sessions stop collecting after approximately 15 minutes and wait for finish; the final block can exceed the boundary by one block. The diagnostic timeline holds at most 200 event transitions and marks truncation. Alert exposure is time a heuristic condition was reported; it is not a count of independently validated faults.

Reference data is transient and must be recollected after a restart or configuration change. A source is not automatically recognized. Hum, noise, tonal/feedback, bass, and harshness hypotheses retain the v0.7 limitations. No real-world accuracy, microphone calibration, actual console integration, hearing safety, or subjective mixing quality is certified.

## Verification

Run `python -m pytest -q` and `node --test tests/*.test.cjs` from the project folder. Current results: **138 Python tests and 38 JavaScript checks passed**. Added checks cover persistent profiles/reports, revision conflicts, exact reference samples, silence, interruptions, immutable history/pagination, storage failures/retries, corrupt database preservation, origin/token requirements, feedback, browser backend switches, and legacy preference preservation.

A subprocess smoke check exercised the actual CLI demo service, profile saving, reference capture, two saved reports, comparison, restart persistence, and clean shutdown. Automated DOM tests do not substitute for browser rendering. Chromium shell launch was blocked by socket restrictions; managed Chromium opened, but browser input failed because its accessibility provider was unavailable. Complete visual QA on the user's Windows browser and actual microphone/SQ-5 validation remain outstanding.

## Remaining path to a finished product

The current milestone is a testable measurement and guided diagnostic application, not a finished autonomous engineer. Remaining gates are:

- Validate multichannel Windows capture, routing, timestamps, and device recovery using the actual SQ-5/interface configuration.
- Evaluate diagnostic false positives/negatives on labeled real recordings across sources and genres, with controlled listening and human feedback.
- Build genre/preference-aware recommendations and validate them in the virtual mixer before considering any physical-control proposal.
- Verify official mixer protocol, read-only telemetry, safe bounds, manual override, audit/rollback behavior, and supervised hardware acceptance separately. Physical writes stay disabled under the current authorization.
- Complete Windows browser usability/accessibility checks, backup/recovery and packaging validation before release.

Nothing in this work merges the pull request or deploys production changes.
