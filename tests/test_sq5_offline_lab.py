"""Offline SQ-5 lab regression tests: no connected mixer or audio input needed."""
import json
import subprocess
import sys

import pytest

from integrations.sq5_offline_lab import FIXTURE, RATE, rehearsal_report, synthetic_pcm, validate_patch


def test_rehearsal_is_multichannel_and_explicitly_synthetic():
    report = rehearsal_report()
    assert report["schema"] == "soundpilot.sq5.offline-rehearsal.v1"
    assert report["sample_rate"] == RATE
    assert report["channel_count"] == 4
    assert [m["channel"] for m in report["meters"]] == [1, 2, 3, 4]
    assert report["meters"][3]["status"] == "QUIET"
    assert report["input_kind"] == "simulated"
    assert not report["connected_to_mixer"]
    assert not report["physical_writes_enabled"]
    assert not report["mixer_capabilities"]["physical_writes_enabled"]
    assert not report["diagnostics"]["hardware_actions_enabled"]
    json.dumps(report, allow_nan=False)


def test_deterministic_rehearsal_pcm_and_input_isolation():
    left = synthetic_pcm(4096)
    right = synthetic_pcm(4096)
    assert left.shape == (4096, 4)
    assert (left == right).all()
    assert (left[:, 3] == 0).all()
    assert (left[:, 0] != left[:, 1]).any()


@pytest.mark.parametrize("rows", [
    [],
    [{"usb_input": 1, "source": "A", "profile": "unknown"}] * 2,
    [{"usb_input": 0, "source": "A", "profile": "unknown"}],
    [{"usb_input": True, "source": "A", "profile": "unknown"}],
    [{"usb_input": 33, "source": "A", "profile": "unknown"}],
    [{"usb_input": 1, "source": "", "profile": "unknown"}],
    [{"usb_input": 1, "source": "A", "profile": "invented"}],
    [{"usb_input": 1, "source": "A", "profile": "unknown", "verified": True}],
])
def test_rejects_unsafe_or_ambiguous_patch(rows):
    with pytest.raises(ValueError):
        validate_patch(rows)


def test_operator_labels_do_not_become_verified_mapping():
    rows = [dict(usb_input=r["usb_input"], source="Operator label", profile="unknown") for r in FIXTURE]
    report = rehearsal_report(rows, samples=4096)
    assert report["mapping_status"] == "operator_labels_only_not_verified"
    assert all(m["label"] == "Operator label" for m in report["meters"])
    assert not report["connected_to_mixer"]


def test_mismatched_fixture_patch_is_rejected():
    rows = [dict(usb_input=r["usb_input"], source=r["source"], profile=r["profile"]) for r in FIXTURE]
    rows[1]["usb_input"] = 5
    with pytest.raises(ValueError, match="four-input fixture"):
        rehearsal_report(rows)


def test_cli_emits_strict_json():
    result = subprocess.run([sys.executable, "-m", "integrations.sq5_offline_lab"],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    obj = json.loads(result.stdout, parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
    assert obj["input_kind"] == "simulated"
    assert obj["frames"] == 24000
