# v1.0 Phase A — Offline SQ-5 rehearsal (no hardware)

This is the first narrow v1.0 development slice. It starts from the `soundpilot-console-redesign` branch, preserving its dashboard and the v0.9.x Windows work. **It does not connect to a real SQ-5, use a driver, detect a physical microphone, or change the console.**

## Run on Windows after installing this development branch

From the repository root, with the project's existing venv:

```powershell
.\.venv\Scripts\python.exe -m integrations.sq5_offline_lab
.\.venv\Scripts\python.exe -m pytest tests/test_sq5_offline_lab.py -q
```

Both commands use a synthetic 48 kHz four-input PCM matrix: labeled vocal, guitar, bass and silent spare. The lab calls SoundPilot's existing `hearing.dsp.analyze` and `hearing.intelligence.DiagnosticEngine` rather than inventing a replacement AI. The JSON result includes per-channel dBFS peaks/RMS, diagnostic alerts and an SQ-5 mock capability report. No audio is saved, captured, sent, or played.

**Important:** The displayed USB inputs are *hypothetical computer input labels*, not validated SQ-5 physical inputs or console channel patch. Operator labels never imply a verified mapping. The algorithm identifies digital signal conditions, not source identity, physical SPL or safe acoustic levels.

The optional `--patch path.json` accepts exactly four ordered rows with `usb_input`, `source` and `profile`, for USB inputs 1–4, e.g.:

```json
[
  {"usb_input":1,"source":"Lead vocal","profile":"vocals"},
  {"usb_input":2,"source":"Guitar","profile":"guitar"},
  {"usb_input":3,"source":"Bass DI","profile":"bass"},
  {"usb_input":4,"source":"Spare","profile":"unknown"}
]
```

It only changes offline labels/profiles. It cannot write a mixer patch.

## Remaining before v1.0 hardware acceptance

1. Windows input-discovery UI: report actual host APIs, supported channel counts, rate validation and driver details; never equate a device name with verified SQ-5 identity.
2. Real multichannel capture: qualify Windows WDM/ASIO exposure and channel order; retain each channel independently and timestamp signal staleness/drops.
3. Patch wizard: explicitly map measured computer inputs to console sends/taps and stage sources with human confirmation.
4. SQ-5 documented read-only protocol queries: test actual firmware and request/response compatibility, never extrapolate undocumented NRPNs.
5. Wire diagnostic findings into Smart Setup/AI Soundcheck and evaluate on rights-cleared or user-provided recordings with human listening.
6. Church acceptance only with operator permission, quiet test window, USB-B connection and backups of the original SQ-5 scene; no mixer commands.
7. Retain physical mixer writes disabled until a separate supervised safety and authorization milestone.

The real sound system must remain independently operable even if SoundPilot stops. Do not merge or deploy this branch without review.

## Integrated offline phase

Open **Offline SQ-5 lab** in the existing dashboard. Choose baseline, clipping, 60 Hz hum, very quiet input or all-silent conditions. Assign four hypothetical input labels and source profiles, run the rehearsal, review per-channel dBFS and diagnostic evidence, and export JSON. This uses the existing local token/origin protections. It does not change live capture, virtual mixer state, browser preferences or SQLite records. Changed inputs invalidate exported evidence. No audio outputs or device discovery are opened.

CLI supports `--scenario clipping` (or baseline/hum/low_signal/silence). The foundation remains deterministic rules, not validated instrument recognition or subjective mix evaluation. Reports are synthetic and never authorize physical control. Existing virtual mixing remains available through its separate independent safety workflow; this lab does not bypass it.

Windows CI executes all Python/JavaScript regressions and real Chrome acceptance against an isolated backend, including scenario selection, evidence rendering, report download and invalidation. No laptop intervention is needed for intermediate tests. Native installer acceptance is automated, but actual SQ-5 driver/channel ordering, firmware, wiring and acoustic listening still require later supervised hardware access.

This is v1.0 development, not a v1.0 release. The inherited runtime version remains 0.9.3: do not overwrite an existing versioned installation to test this branch. Use the extracted development folder and existing Python/Live Server workflow until release packaging/versioning is approved. No production update or merge.
