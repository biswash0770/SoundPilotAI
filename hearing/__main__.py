"""CLI: python -m hearing --help (run from SoundPilot folder)."""
import argparse
import json
import sys
import time
import wave
from pathlib import Path
import numpy as np
from .dsp import analyze
from .capture import capture_live, list_inputs
from .sq5 import load_profile, labels_for
from .intelligence import DiagnosticEngine, load_profiles


def wav_blocks(path, blocksize):
    """Read 16/24/32-bit integer PCM WAV, never apply sound to an output."""
    with wave.open(str(path), 'rb') as f:
        rate, nchan, width = f.getframerate(), f.getnchannels(), f.getsampwidth()
        if f.getcomptype() != 'NONE' or width not in (2, 3, 4):
            raise ValueError('Only uncompressed 16/24/32-bit integer PCM WAV supported')
        while True:
            raw = f.readframes(blocksize)
            if not raw: break
            if width == 2:
                a = np.frombuffer(raw, dtype='<i2').astype(np.float64) / 32768.
            elif width == 4:
                a = np.frombuffer(raw, dtype='<i4').astype(np.float64) / 2147483648.
            else:
                b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
                a = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) |
                     (b[:, 2].astype(np.int32) << 16))
                a = np.where(a & 0x800000, a - 0x1000000, a).astype(np.float64) / 8388608.
            yield a.reshape(-1, nchan), rate


def main():
    parser = argparse.ArgumentParser(description='SoundPilot v0.7 read-only multichannel hearing engine')
    parser.add_argument('--list-devices', action='store_true')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--wav', type=Path, help='Analyze a multichannel integer PCM WAV file offline')
    source.add_argument('--live', action='store_true', help='Use selected physical audio input')
    parser.add_argument('--device', type=int, default=None, help='Input device index from --list-devices')
    parser.add_argument('--channels', type=int, default=2, help='Input channels to open (live only)')
    parser.add_argument('--rate', type=int, default=48000, help='Sample rate (live only)')
    parser.add_argument('--blocksize', type=int, default=4096, help='Capture/analysis frames per block')
    parser.add_argument('--seconds', type=float, default=None, help='Live capture duration')
    parser.add_argument('--labels', default='', help='Comma-separated channel labels in physical input order')
    parser.add_argument('--sq5-profile', type=Path, help='Operator-maintained SQ-5 USB input mapping JSON')
    parser.add_argument('--output', type=Path, help='Save JSONL measurements to file instead of stdout')
    parser.add_argument('--intelligence', action='store_true', help='Include v0.7 evidence-based diagnostic alerts')
    parser.add_argument('--source-profiles', type=Path, help='Operator-assigned profiles (requires --intelligence)')
    args = parser.parse_args()
    if args.source_profiles and not args.intelligence:
        parser.error('--source-profiles requires --intelligence')
    try:
        engine = DiagnosticEngine(load_profiles(args.source_profiles) if args.source_profiles else None) if args.intelligence else None
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if args.list_devices:
        print(json.dumps(list_inputs(), indent=2)); return
    if args.blocksize < 128:
        parser.error('--blocksize must be at least 128')
    if not args.live and not args.wav:
        parser.error('Specify --live, --wav, or --list-devices')
    labels = [s.strip() for s in args.labels.split(',') if s.strip()]
    sq_profile = load_profile(args.sq5_profile) if args.sq5_profile else None
    if sq_profile and args.labels:
        parser.error('--labels and --sq5-profile are mutually exclusive')
    if sq_profile and args.live:
        if args.rate != sq_profile['sample_rate_hz']:
            parser.error('Live sample rate must match --sq5-profile sample_rate_hz')
        if args.channels > 32: parser.error('SQ-5 USB input channel limit is 32')
    if sq_profile and args.wav and args.wav.exists():
        with wave.open(str(args.wav), 'rb') as wav:
            if wav.getframerate() != sq_profile['sample_rate_hz']:
                parser.error('WAV rate differs from configured SQ-5 sample rate')
            if wav.getnchannels() > 32: parser.error('SQ-5 max 32 incoming USB channels')
    if sq_profile:
        if args.live:
            mapped_channels = args.channels
        else:
            with wave.open(str(args.wav), 'rb') as wav:
                mapped_channels = wav.getnchannels()
        labels = labels_for(sq_profile, mapped_channels)
    output = args.output.open('w', encoding='utf-8') if args.output else sys.stdout
    count = [0]
    def emit(frame, rate):
        count[0] += 1
        payload = dict(version='0.7.0' if engine else '0.3.0', capture_mode='offline' if args.wav else 'live',
                       timestamp_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                       sample_rate_hz=rate, block_index=count[0], frame_count=len(frame),
                       patch_verification=sq_profile['verification'] if sq_profile else 'not_provided',
                       mixer_control='disabled',
                       channels=[m.as_dict() for m in analyze(frame, rate, labels)])
        if engine:
            payload['intelligence'] = engine.process(frame, rate, labels, meters=payload['channels'])
            payload['diagnostics'] = payload['intelligence']['alerts']
        output.write(json.dumps(payload, separators=(',', ':'), allow_nan=False) + '\n')
        output.flush()
    try:
        if args.wav:
            for frame, rate in wav_blocks(args.wav, args.blocksize): emit(frame, rate)
        else:
            def capture_event(message):
                if engine and message.startswith(('Capture overload:', 'PortAudio status:')): engine.reset()
                print(message, file=sys.stderr)
            capture_live(device=args.device, channels=args.channels, rate=args.rate,
                         blocksize=args.blocksize, on_block=lambda f: emit(f, args.rate),
                         on_event=capture_event, duration=args.seconds)
    except KeyboardInterrupt:
        print('Stopped by user.', file=sys.stderr)
    finally:
        if args.output: output.close()

if __name__ == '__main__': main()
