"""Offline SQ-5 rehearsal fixture. No network, drivers, mixer access, capture, or writes.

Operator-supplied patch labels are *not* verified mixer state. All PCM is
deterministically synthesized; findings are rehearsal examples, not measurements.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from hearing.dsp import analyze
from hearing.intelligence import DiagnosticEngine
from integrations.sq5_readonly import SQ5ReadOnlyAdapter

RATE = 48000
FIXTURE = (
    {"usb_input": 1, "source": "Vocal mic", "profile": "vocals", "tone_hz": 220, "level": 0.12},
    {"usb_input": 2, "source": "Electric guitar", "profile": "guitar", "tone_hz": 440, "level": 0.09},
    {"usb_input": 3, "source": "Bass DI", "profile": "bass", "tone_hz": 82, "level": 0.25},
    {"usb_input": 4, "source": "Silent spare", "profile": "unknown", "tone_hz": 0, "level": 0.0},
)


def validate_patch(rows):
    """Require a unique, bounded computer-input mapping with explicit labels."""
    if not isinstance(rows, list) or not 1 <= len(rows) <= 32:
        raise ValueError("Patch must contain 1 to 32 labeled inputs")
    result = []
    seen = set()
    allowed = {"unknown", "vocals", "drums", "bass", "guitar", "keyboard", "speech"}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"usb_input", "source", "profile"}:
            raise ValueError("Patch rows need usb_input, source and profile")
        channel = row["usb_input"]
        if type(channel) is not int or not 1 <= channel <= 32 or channel in seen:
            raise ValueError("USB inputs must be unique integers from 1 to 32")
        label = row["source"]
        if not isinstance(label, str) or not label.strip() or len(label) > 80:
            raise ValueError("Source must be a nonempty label (up to 80 characters)")
        if not isinstance(row["profile"], str) or row["profile"] not in allowed:
            raise ValueError("Unrecognized diagnostic source profile")
        seen.add(channel)
        result.append(dict(usb_input=channel, source=label.strip(), profile=row["profile"]))
    return result


def synthetic_pcm(samples=24000):
    """Four independent hypothetical input streams, sample-major float32 PCM."""
    if type(samples) is not int or not 1024 <= samples <= RATE * 5:
        raise ValueError("Use between 1024 and 240000 samples")
    t = np.arange(samples, dtype=np.float64) / RATE
    channels = [row["level"] * np.sin(2 * np.pi * row["tone_hz"] * t) for row in FIXTURE]
    return np.column_stack(channels).astype(np.float32)


SCENARIOS = ('baseline', 'clipping', 'hum', 'low_signal', 'silence')


def rehearsal_report(patch=None, *, samples=24000, scenario='baseline'):
    if not isinstance(scenario, str) or scenario not in SCENARIOS:
        raise ValueError('Unknown offline scenario')
    expected = [dict(usb_input=x["usb_input"], source=x["source"], profile=x["profile"]) for x in FIXTURE]
    selected = validate_patch(expected if patch is None else patch)
    if len(selected) != len(FIXTURE) or [r["usb_input"] for r in selected] != [1, 2, 3, 4]:
        raise ValueError("This four-input fixture requires USB input indices 1, 2, 3, 4 in order")
    pcm = synthetic_pcm(samples)
    if scenario == 'clipping':
        pcm[:, 0] = np.clip(pcm[:, 0] * 20, -1, 1)
    elif scenario == 'hum':
        t = np.arange(samples) / RATE
        pcm[:, 0] = .2 * np.sin(2 * np.pi * 60 * t)
    elif scenario == 'low_signal':
        pcm[:, 0] *= .0001
    elif scenario == 'silence':
        pcm[:] = 0
    labels = [row["source"] for row in selected]
    meters = [meter.as_dict() for meter in analyze(pcm, RATE, labels)]
    profiles = {"schema": "soundpilot.hearing.profiles.v1",
                "channels": {str(i + 1): row["profile"] for i, row in enumerate(selected)}}
    diagnostics = DiagnosticEngine(profiles).process(pcm, RATE, labels, now=0, meters=meters)
    return {
        "schema": "soundpilot.sq5.offline-rehearsal.v1",
        "input_kind": "simulated",
        "scenario": scenario,
        "connected_to_mixer": False,
        "audio_measured_from_hardware": False,
        "sample_rate": RATE,
        "frames": samples,
        "channel_count": len(selected),
        "mapping_status": "operator_labels_only_not_verified",
        "patch": selected,
        "meters": meters,
        "diagnostics": diagnostics,
        "mixer_capabilities": SQ5ReadOnlyAdapter("mock").capabilities(),
        "physical_writes_enabled": False,
        "warnings": [
            "All PCM is synthetic. Results are not actual venue or SQ-5 measurements.",
            "USB input numbers are hypothetical computer inputs, not confirmed console patching.",
            "No ASIO, SQ-5 firmware, routing, identity, or microphone access has been verified.",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Safe offline SQ-5 four-channel rehearsal")
    parser.add_argument("--patch", type=Path, help="Optional JSON file containing four ordered patch rows")
    parser.add_argument('--scenario', choices=SCENARIOS, default='baseline')
    args = parser.parse_args(argv)
    try:
        patch = None
        if args.patch is not None:
            if args.patch.stat().st_size > 16384:
                raise ValueError("Patch JSON exceeds 16 KB")
            patch = json.loads(args.patch.read_text(encoding="utf-8"))
        report = rehearsal_report(patch, scenario=args.scenario)
    except (OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
