"""Optional sounddevice capture backend. Does not open an audio output device.

The sounddevice/PortAudio backend may not expose all channels through default
Windows WDM drivers. Confirm ASIO driver support and choose the correct device.
"""
from __future__ import annotations
import queue
from typing import Callable
import numpy as np


def list_inputs():
    try:
        import sounddevice as sd
    except ImportError as exc:
        raise RuntimeError("Live capture requires pip install sounddevice") from exc
    devices = sd.query_devices()
    return [dict(index=i, name=d['name'], input_channels=int(d['max_input_channels']),
                 hostapi=sd.query_hostapis(d['hostapi'])['name'],
                 default_samplerate=int(d['default_samplerate']))
            for i, d in enumerate(devices) if d['max_input_channels'] > 0]


def capture_live(*, device: int | None, channels: int, rate: int, blocksize: int,
                 on_block: Callable[[np.ndarray], None], on_event: Callable[[str], None],
                 duration: float | None = None, stop_event=None):
    """Capture PCM in callback + bounded queue; process off the real-time thread.

    Duration None means until Ctrl+C. The callback never does DSP/network I/O.
    Dropped blocks are reported, never silently interpreted as silence.
    """
    try:
        import sounddevice as sd
    except ImportError as exc:
        raise RuntimeError("Live capture requires pip install sounddevice") from exc
    if channels < 1 or channels > 64 or blocksize < 128 or rate < 8000:
        raise ValueError("Invalid capture configuration")
    q: queue.Queue = queue.Queue(maxsize=12)
    dropped = [0]

    def callback(indata, frames, time_info, status):
        if status:
            try: q.put_nowait(('event', f'PortAudio status: {status}'))
            except queue.Full: pass
        try:
            q.put_nowait(('pcm', indata.copy()))
        except queue.Full:
            dropped[0] += 1

    import time
    started = time.monotonic()
    with sd.InputStream(device=device, channels=channels, samplerate=rate,
                        blocksize=blocksize, dtype='float32', callback=callback):
        on_event(f'Live read-only capture started: {channels} channel(s), {rate} Hz')
        previous_drops = 0
        while (duration is None or time.monotonic() - started < duration) and not (stop_event and stop_event.is_set()):
            try: kind, obj = q.get(timeout=0.2)
            except queue.Empty: continue
            if kind == 'pcm': on_block(obj)
            else: on_event(obj)
            if dropped[0] != previous_drops:
                on_event(f'Capture overload: {dropped[0]} block(s) dropped; measurements may be incomplete')
                previous_drops = dropped[0]
