"""Local measurement service. No playback, mixer transport or hardware writes.

Capture is started only by CLI flags. Measurements remain read-only; isolated virtual mixer actions never reach hardware.
The latest block replaces the previous one, so slow clients cannot build a backlog.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import secrets
from pathlib import Path
import threading
import time
from urllib.parse import urlsplit

from .capture import capture_live, list_inputs
from .dsp import analyze
from .intelligence import DiagnosticEngine, load_profiles
from .sq5 import load_profile, labels_for
from .__main__ import wav_blocks
from control.session import SimulationSession

ROOT = Path(__file__).resolve().parent.parent


def ui_origin(value):
    """Allow an explicit browser origin on loopback only; never wildcard CORS."""
    try:
        url = urlsplit(value)
        if (url.scheme != 'http' or url.hostname not in ('127.0.0.1', 'localhost') or
            url.username or url.password or url.path or url.query or url.fragment or
            url.port is None or not 1 <= url.port <= 65535):
            raise ValueError()
        canonical = f'http://{url.hostname}:{url.port}'
        if canonical != value: raise ValueError()
        return canonical
    except (ValueError, AttributeError):
        raise ValueError('UI origin must be an exact loopback origin, e.g. http://127.0.0.1:5500') from None


def signal_diagnostics(channels):
    """Observations, not automatic gain advice or acoustic/safety assessments."""
    notes = []
    for c in channels:
        if c['rms_dbfs'] <= -110:
            code, message = 'NO_SIGNAL', 'Near digital silence: confirm the selected input and physical source; it may also be intentionally silent.'
        elif c['rms_dbfs'] < -70:
            code, message = 'VERY_QUIET', 'Very quiet input: check the selected device, OS mic permissions/level, source activity, and patch. Do not raise PA gain automatically.'
        elif c['near_full_scale_samples']:
            code, message = 'NEAR_FULL_SCALE', 'Samples near digital full scale; verify input gain staging. This does not prove analog clipping.'
        elif abs(c['dc_offset']) > .05:
            code, message = 'DC_OFFSET', 'Significant DC offset in this block; verify the source and interface.'
        else:
            continue
        notes.append(dict(channel=c['channel'], code=code, message=message))
    return notes


class MeasurementState:
    def __init__(self, mode, *, clock=time.monotonic, source_profiles=None):
        self.mode, self.clock = mode, clock
        self.lock = threading.Lock()
        self.latest = None
        self.received_at = None
        self.sequence = 0
        self.status = 'starting'
        self.event = 'Waiting for the first analyzed block.'
        self.dropped_blocks = 0
        self.capture_warnings = 0
        self.intelligence = DiagnosticEngine(source_profiles)
        self.analysis_lock = threading.Lock()

    def publish(self, frames, rate, *, labels=None, patch_verification='not_provided'):
        if frames.ndim != 2 or not 1 <= frames.shape[1] <= 32:
            raise ValueError('Service supports 1–32 input channels')
        channels = [m.as_dict() for m in analyze(frames, rate, labels)]
        with self.analysis_lock:
            intelligence = self.intelligence.process(frames, rate, labels, now=self.clock(), meters=channels)
        payload = dict(version='0.7.0', capture_mode=self.mode,
                       timestamp_utc=datetime.now(timezone.utc).isoformat(),
                       sample_rate_hz=rate, frame_count=len(frames),
                       patch_verification=patch_verification, mixer_control='disabled',
                       channels=channels, diagnostics=intelligence['alerts'], intelligence=intelligence)
        # Enforce JSON safety at the producer boundary, not at a browser client.
        json.dumps(payload, allow_nan=False)
        with self.lock:
            self.sequence += 1
            payload['block_index'] = self.sequence
            self.latest = payload
            self.received_at = self.clock()
            self.status = 'running'

    def on_event(self, message):
        with self.lock:
            self.event = str(message)[:500]
            if message.startswith('Capture overload:'):
                try:
                    self.dropped_blocks = max(self.dropped_blocks, int(message.split(':')[1].split()[0]))
                except (ValueError, IndexError):
                    pass
            if message.startswith('PortAudio status:'):
                self.capture_warnings += 1
        if message.startswith(('Capture overload:', 'PortAudio status:')):
            with self.analysis_lock:
                self.intelligence.reset()

    def finish(self, status, message):
        with self.lock:
            self.status, self.event = status, str(message)[:500]

    def snapshot(self):
        with self.lock:
            age = None if self.received_at is None else max(0, self.clock()-self.received_at)
            stale = age is None or age > 2 or self.status != 'running'
            return dict(version='0.7.0', source=self.mode, status=self.status,
                        sequence=self.sequence, stale=stale,
                        age_ms=None if age is None else round(age*1000),
                        event=self.event, dropped_blocks=self.dropped_blocks,
                        capture_warnings=self.capture_warnings,
                        mixer_control='disabled', measurement=self.latest)


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 8


def make_server(state, *, port=8765, root=ROOT, ui_origins=()):
    """Fixed loopback bind, exact Host/Origin checks, explicit static file allowlist."""
    root = Path(root)
    approved_ui_origins = {ui_origin(value) for value in ui_origins}
    simulation = SimulationSession()
    token = secrets.token_urlsafe(32)
    static = {'/': ('app.html', 'text/html; charset=utf-8'),
              '/app.html': ('app.html', 'text/html; charset=utf-8'),
              '/app.css': ('app.css', 'text/css; charset=utf-8'),
              '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
              '/app-state.js': ('app-state.js', 'text/javascript; charset=utf-8'),
              '/connection.js': ('connection.js', 'text/javascript; charset=utf-8'),
              '/original-tools.html': ('original-tools.html', 'text/html; charset=utf-8'),
              '/diagnostic-view.js': ('diagnostic-view.js', 'text/javascript; charset=utf-8'),
              '/hearing-view.js': ('hearing-view.js', 'text/javascript; charset=utf-8'),
              '/hearing-dashboard.html': ('hearing-dashboard.html', 'text/html; charset=utf-8'),
              '/hearing-live.js': ('hearing-live.js', 'text/javascript; charset=utf-8'),
              '/index.html': ('index.html', 'text/html; charset=utf-8'),
              '/equipment/catalog.json': ('equipment/catalog.json', 'application/json')}

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(3)

        def log_message(self, *_):
            pass

        def reply(self, status, body, content_type='text/plain; charset=utf-8'):
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
            self.send_header('Content-Security-Policy', "frame-ancestors 'none'")
            origin = self.headers.get('Origin')
            if origin in self.origins():
                self.send_header('Access-Control-Allow-Origin', origin)
                self.send_header('Vary', 'Origin')
                if self.command == 'OPTIONS' and status == 204:
                    self.send_header('Access-Control-Allow-Methods', 'POST')
                    self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-SoundPilot-Token')
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def origins(self):
            return approved_ui_origins | {f'http://127.0.0.1:{self.server.server_port}', f'http://localhost:{self.server.server_port}'}

        def local_request(self, *, require_origin=False):
            hosts = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
            origins = self.origins()
            if (self.headers.get('Host') not in hosts or
                (self.headers.get('Origin') is not None and self.headers['Origin'] not in origins) or
                (self.headers.get('Sec-Fetch-Site') == 'cross-site' and self.headers.get('Origin') not in origins)):
                self.reply(403, b'Local access only; approve the exact Live Server origin with --ui-origin'); return False
            if require_origin and self.headers.get('Origin') not in origins:
                self.reply(403, b'Explicit local Origin required'); return False
            return True

        def do_GET(self):
            if not self.local_request(): return
            path = urlsplit(self.path).path
            if path == '/api/state':
                data = json.dumps(state.snapshot(), allow_nan=False).encode()
                self.reply(200, data, 'application/json'); return
            if path == '/api/simulation':
                data = json.dumps(dict(**simulation.state(), csrf_token=token), allow_nan=False).encode()
                self.reply(200, data, 'application/json'); return
            if path not in static:
                self.reply(404, b'Not found'); return
            name, content_type = static[path]
            try:
                self.reply(200, (root/name).read_bytes(), content_type)
            except OSError:
                self.reply(404, b'Static resource unavailable')

        def do_POST(self):
            if urlsplit(self.path).path != '/api/simulation':
                self.reply(405, b'No capture or hardware control endpoint'); return
            if not self.local_request(require_origin=True): return
            if not secrets.compare_digest(self.headers.get('X-SoundPilot-Token', '').encode('utf-8'), token.encode('utf-8')):
                self.reply(403, b'Invalid local session token'); return
            if self.headers.get('Content-Type', '').split(';')[0].strip() != 'application/json':
                self.reply(415, b'JSON required'); return
            if self.headers.get('Transfer-Encoding'):
                self.reply(400, b'Transfer encoding unsupported'); return
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 4096:
                    self.reply(413, b'Command body must be 1-4096 bytes'); return
                data = self.rfile.read(size)
                if len(data) != size: raise ValueError('Incomplete command')
                body = json.loads(data)
                result = simulation.command(body)
                self.reply(200, json.dumps(result, allow_nan=False).encode(), 'application/json')
            except (ValueError, TypeError, UnicodeError, TimeoutError) as exc:
                self.reply(400, json.dumps({'error': str(exc)}).encode(), 'application/json')

        def reject_write(self):
            self.reply(405, b'Unsupported method')

        def do_OPTIONS(self):
            if urlsplit(self.path).path != '/api/simulation':
                self.reply(405, b'Unsupported preflight'); return
            if not self.local_request(require_origin=True): return
            headers = {h.strip().lower() for h in self.headers.get('Access-Control-Request-Headers', '').split(',') if h.strip()}
            if (self.headers.get('Access-Control-Request-Method') != 'POST' or
                not headers <= {'content-type', 'x-soundpilot-token'}):
                self.reply(403, b'Unsupported preflight'); return
            self.reply(204, b'')

        do_PUT = do_DELETE = do_PATCH = reject_write

    return LocalServer(('127.0.0.1', port), Handler)


def run_demo(state, stop, *, path=ROOT/'demo-four-channel.wav', blocksize=4096):
    """Paced synthetic WAV replay, never an audio output or live-mic claim."""
    state.on_event('Synthetic WAV replay only. No microphone or mixer is connected.')
    while not stop.is_set():
        for frames, rate in wav_blocks(path, blocksize):
            if stop.is_set(): return
            state.publish(frames, rate, labels=['Demo vocal tone', 'Demo bass tone', 'Demo keys tone', 'Demo room tone'])
            if stop.wait(len(frames)/rate): return


def run_capture(state, stop, *, device, channels, rate, blocksize, profile=None,
                capture_fn=capture_live):
    if profile and rate != profile['sample_rate_hz']:
        raise ValueError('Capture rate must match SQ-5 patch profile')
    labels = labels_for(profile, channels) if profile else None
    capture_fn(device=device, channels=channels, rate=rate, blocksize=blocksize,
               on_block=lambda frame: state.publish(frame, rate, labels=labels,
                   patch_verification=profile['verification'] if profile else 'not_provided'),
               on_event=state.on_event, stop_event=stop)


def run_worker(state, stop, producer):
    try:
        producer()
        state.finish('stopped', 'Capture stopped; last measurements are historical.')
    except Exception as exc:
        state.finish('error', f'Capture failed: {exc}')


def main(argv=None):
    parser = argparse.ArgumentParser(description='SoundPilot v0.7 local Hearing Intelligence; no mixer writes')
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--demo', action='store_true', help='Loop synthetic demo WAV; no audio hardware')
    source.add_argument('--live', action='store_true', help='Capture the explicitly selected audio input')
    parser.add_argument('--device', type=int)
    parser.add_argument('--channels', type=int, default=1)
    parser.add_argument('--rate', type=int, choices=(44100,48000,96000), default=48000)
    parser.add_argument('--blocksize', type=int, default=4096)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--ui-origin', action='append', default=[], help='Explicit Live Server origin, e.g. http://127.0.0.1:5500 (repeat to allow another)')
    parser.add_argument('--sq5-profile', type=Path)
    parser.add_argument('--source-profiles', type=Path, help='Operator-assigned source profiles and future musical context JSON')
    args = parser.parse_args(argv)
    try:
        diagnostic_profiles = load_profiles(args.source_profiles) if args.source_profiles else None
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    try:
        approved_ui = [ui_origin(value) for value in args.ui_origin]
    except ValueError as exc:
        parser.error(str(exc))
    if not 1 <= args.channels <= 32: parser.error('--channels must be 1–32')
    if not 128 <= args.blocksize <= 32768: parser.error('--blocksize must be 128–32768')
    if not 1024 <= args.port <= 65535: parser.error('--port must be 1024–65535')
    if args.demo and (args.sq5_profile or args.device is not None): parser.error('Demo does not use hardware devices or SQ-5 profiles')
    if args.live and args.device is None: parser.error('--live requires --device from python -m hearing --list-devices')
    profile = None
    if args.live:
        try:
            profile = load_profile(args.sq5_profile) if args.sq5_profile else None
            if profile and args.rate != profile['sample_rate_hz']: raise ValueError('Rate differs from SQ-5 profile')
            devices = list_inputs()
            selected = next((d for d in devices if d['index'] == args.device), None)
            if selected is None: raise ValueError('Selected input device is unavailable; list devices again')
            if args.channels > selected['input_channels']: raise ValueError('Selected backend exposes fewer input channels than requested')
        except (RuntimeError, ValueError, OSError) as exc:
            parser.error(str(exc))
    state = MeasurementState('demo_replay' if args.demo else 'live', source_profiles=diagnostic_profiles)
    stop = threading.Event()
    server = make_server(state, port=args.port, ui_origins=approved_ui)
    producer = (lambda: run_demo(state, stop, blocksize=args.blocksize)) if args.demo else (
        lambda: run_capture(state, stop, device=args.device, channels=args.channels,
                           rate=args.rate, blocksize=args.blocksize, profile=profile))
    worker = threading.Thread(target=run_worker, args=(state, stop, producer), daemon=True)
    worker.start()
    print(f'SoundPilot v0.7: http://127.0.0.1:{args.port} · {state.mode} · physical mixer control disabled', flush=True)
    try:
        server.serve_forever(poll_interval=.2)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()
        worker.join(timeout=3)


if __name__ == '__main__':
    main()
