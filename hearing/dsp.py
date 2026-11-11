"""Read-only PCM audio measurements. These are digital-signal measurements, not SPL.

Frames are (sample_count, channel_count) float PCM normalized to nominal [-1, 1].
No input signal processing or gain changes occur in this module.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np

EPS = 1e-12


def dbfs(amplitude: float) -> float:
    """Amplitude dBFS (not power or sound pressure), -120 dB for digital silence."""
    if amplitude <= EPS:
        return -120.0
    return float(20 * math.log10(amplitude))


@dataclass(frozen=True)
class Meter:
    channel: int
    label: str
    peak_dbfs: float
    rms_dbfs: float
    crest_db: float
    dc_offset: float
    near_full_scale_samples: int
    low_hz_ratio: float
    mid_hz_ratio: float
    high_hz_ratio: float
    status: str

    def as_dict(self):
        return self.__dict__.copy()


def analyze(frames: np.ndarray, sample_rate: int, labels: list[str] | None = None) -> list[Meter]:
    """Measure every channel independently; reports spectral energy ratios (not EQ).

    near_full_scale_samples uses abs(x)>=0.999, which suggests but does not prove clipping.
    This cannot detect analog-stage clipping or intersample peaks.
    """
    data = np.asarray(frames, dtype=np.float64)
    if data.ndim == 1:
        data = data[:, None]
    if data.ndim != 2 or not data.shape[0] or not data.shape[1]:
        raise ValueError("Expected nonempty PCM matrix (frames, channels)")
    if sample_rate <= 0 or not np.isfinite(data).all():
        raise ValueError("Invalid sample rate or nonfinite PCM data")
    nframes, nchan = data.shape
    labels = labels or []
    # Spectral ratios apply a Hann window to reduce leakage. They are not calibrated
    # spectral response and do not separate instruments or isolate room influence.
    window = np.hanning(nframes) if nframes > 1 else np.ones(nframes)
    freqs = np.fft.rfftfreq(nframes, d=1 / sample_rate)
    out = []
    for idx in range(nchan):
        x = data[:, idx]
        peak = float(np.max(np.abs(x)))
        rms = float(np.sqrt(np.mean(x * x)))
        spectral = np.abs(np.fft.rfft(x * window)) ** 2
        bands = [float(np.sum(spectral[(freqs >= lo) & (freqs < hi)]))
                 for lo, hi in [(20, 250), (250, 4000), (4000, min(sample_rate / 2 + 1, 20000))]]
        denom = sum(bands)
        ratios = [round(v / denom, 4) if denom > EPS else 0.0 for v in bands]
        near_clip = int(np.count_nonzero(np.abs(x) >= 0.999))
        p = dbfs(peak)
        status = ("NEAR_FULL_SCALE" if near_clip else
                  "LOW_HEADROOM" if p >= -3 else
                  "QUIET" if dbfs(rms) < -55 else "NORMAL")
        out.append(Meter(
            channel=idx + 1, label=labels[idx] if idx < len(labels) else f"Input {idx+1}",
            peak_dbfs=round(p, 2), rms_dbfs=round(dbfs(rms), 2),
            crest_db=round(p - dbfs(rms), 2), dc_offset=round(float(np.mean(x)), 6),
            near_full_scale_samples=near_clip,
            low_hz_ratio=ratios[0], mid_hz_ratio=ratios[1], high_hz_ratio=ratios[2],
            status=status))
    return out
