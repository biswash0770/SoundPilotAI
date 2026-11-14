# SoundPilot AI v0.9.3 — approved console redesign

Design: https://www.figma.com/design/hUztQTz3PMAo3PpGVZW4qr
Branch: `soundpilot-console-redesign`, stacked on v0.9.2 Windows stability. Development preview, not an approved release. No merge, deployment or physical writes.

## Implemented

The existing vanilla application uses the approved graphite/mint console shell, persistent Stop AI and manual override, 14 workspaces, bundled Inter and IBM Plex Mono, responsive navigation, virtual fader readback strips, and an overview driven by Python measurements. Smart Setup, PA Setup, seven-stage soundcheck, equipment, Sound DNA, diagnostics and original browser tools retain existing controls, event handlers and storage keys. Saved reports have a Sessions workspace; connection settings and diagnostics have dedicated workspaces.

The prototype's inherited shared-library hover reaction switched buttons to a black default variant. It was removed from four local button variants without removing navigation. CSS explicitly specifies readable hover, active, focus, pressed and select-option colors, plus reduced-motion and forced-color support.

The overview displays actual dBFS peak/RMS and measured coarse bands. Demo replay is simulated; imported files recorded; stale/paused input historical. These are not full-resolution FFT, acoustic SPL, room response, or quality scores. No waveform stream or validated instrument recognition was added. Future capabilities are labelled.

The presentation controller makes GET requests only. Stop/override forward existing controllers and independent server safety checks. AI Active means a virtual cycle is in flight; authorization alone remains Armed. Physical writes remain disabled. Original tools and standalone Hearing remain available. External Figma React library components are not installed in this vanilla app; native controls use the approved tokens without adding a framework. Fader strips display state; selecting one only selects the existing proposal editor.

## Verification

Run `python -m pytest -q` and `node --test tests/*.test.cjs`. Windows CI runs the real installer plus native Chrome with an isolated demo backend, screenshots, measured meters/bands, navigation, selected/focused colors, Stop/override, stale data and responsive checks. Browser checks cannot establish physical-device safety or subjective quality. Laptop review is still needed for Tk appearance and Windows-native expanded dropdown rendering; computed option styles are checked automatically.

## Windows installation / testing

1. Download the development branch ZIP and extract into a new folder. Keep your current installation.
2. Use the old controller's Safe shutdown. Different builds cannot reuse a running old backend. Never terminate unknown processes.
3. Double-click `Install-SoundPilot.cmd`. It uses a separate v0.9.3 installation and versioned shortcuts. Keep existing saved data directories.
4. Open the v0.9.3 shortcut, then Connect measurements for demo audio. Check Overview, Digital mixer, AI Hearing, setup/soundcheck, hover, keyboard Tab focus and dropdown selection. Physical writes stay OFF.

Development remains compatible with:

```
python -m hearing.service --demo --ui-origin http://127.0.0.1:5500
```

Open `app.html` through Live Server. Select the exact backend address in Settings. Existing test command:

```
.\.venv\Scripts\python.exe desktop.py --demo --port 8769 --state-dir "$env:LOCALAPPDATA\SoundPilot-v09-test"
```

Browser storage is origin-scoped: preserve host/port for Sound DNA/inventory, or use existing export/import when changing origins. SQLite schema, paths, auto-update checks and autonomous engineering roadmap are unchanged. No unreviewed updates install automatically. Bundled fonts work offline after installation.
