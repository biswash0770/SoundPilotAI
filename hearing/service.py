"""Local measurement service. No playback, mixer transport or hardware writes.

Capture is started only by CLI flags. Measurements remain read-only; isolated virtual mixer actions never reach hardware.
The latest block replaces the previous one, so slow clients cannot build a backlog.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import secrets
import sqlite3
import sys
import uuid
from pathlib import Path
import threading
import time
from urllib.parse import urlsplit, parse_qs

from .capture import capture_live, list_inputs
import numpy as np
from .dsp import analyze
from .features import describe
from mixing.session import MixingSession
from hybrid.session import SetupSession
from hybrid.gain import GainCapture
from hybrid.equipment import patch_advice
from launcher import code_id,workspace_id,default_directory
from .intelligence import DiagnosticEngine, load_profiles
from .intelligence import validate_profiles, PROFILES
from .workspace import WorkspaceStore, SoundcheckWorkspace, compare_reports, clone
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
    def __init__(self, mode, *, clock=time.monotonic, source_profiles=None, store=None, capture_identity=None):
        self.mode, self.clock = mode, clock
        self.lock = threading.Lock()
        self.latest = None
        self.received_at = None
        self.sequence = 0
        self.status = 'starting'
        self.event = 'Waiting for the first analyzed block.'
        self.dropped_blocks = 0
        self.capture_warnings = 0
        self.store = WorkspaceStore() if store is None else store
        saved_profiles = self.store.load_profiles()
        self.intelligence = DiagnosticEngine(source_profiles if source_profiles is not None else saved_profiles)
        self.analysis_lock = threading.Lock()
        self.profile_revision = self.store.profile_revision()
        self.instance_id = uuid.uuid4().hex
        self.capture_identity = clone(capture_identity or {'kind':'not_supplied','hardware_verified':False})
        self.workspace = SoundcheckWorkspace(self.store)
        self.gain_capture = GainCapture(clock)

    def publish(self, frames, rate, *, labels=None, patch_verification='not_provided'):
        if frames.ndim != 2 or not 1 <= frames.shape[1] <= 32:
            raise ValueError('Service supports 1–32 input channels')
        channels = [m.as_dict() for m in analyze(frames, rate, labels)]
        with self.analysis_lock:
            intelligence = self.intelligence.process(frames, rate, labels, now=self.clock(), meters=channels)
            payload = dict(version='0.9.3', capture_mode=self.mode,
                       capture_identity=self.capture_identity,
                       timestamp_utc=datetime.now(timezone.utc).isoformat(),
                       sample_rate_hz=rate, frame_count=len(frames),
                       patch_verification=patch_verification, mixer_control='disabled',
                       channels=channels, diagnostics=intelligence['alerts'], intelligence=intelligence)
            self.workspace.on_frame(frames,payload,self.clock())
            payload['source_profile_revision'] = self.profile_revision
            payload['audio_features']=describe(frames,rate)
            if self.workspace.reference:
                payload['audio_features']['noise_floor_estimate']=dict(method='operator_declared_quiet_reference',
                    rms_dbfs=self.workspace.reference['rms_dbfs'],independently_verified_quiet=False,
                    interpretation='Conditional captured-background estimate only if the operator quiet condition held; may include legitimate source/ambient energy, not hardware self-noise or SNR')
            self.gain_capture.feed(frames,payload,self.clock())
            json.dumps(payload, allow_nan=False)
            with self.lock:
                self.sequence += 1
                payload['block_index'] = self.sequence
                self.latest = payload
                self.received_at = self.clock()
                self.status = 'running'

    def mixing_input(self):
        """Copy the existing transient ring buffer, never write PCM to disk."""
        with self.analysis_lock:
            e=self.intelligence
            if self.latest is None or self.received_at is None or self.status!='running' or e.buffer is None or e.filled<len(e.buffer):
                raise ValueError('Fresh half-second capture is required; connect a source and wait for warmup')
            return dict(frames=np.concatenate((e.buffer[e.position:],e.buffer[:e.position])).astype(np.float64),
                rate=e.rate,profiles=clone(e.config.get('channels',{})),received_at=self.received_at,
                quality_ok=self.clock()-self.received_at<=2 and self.latest['intelligence']['warmup_seconds']==0,
                measurement=clone(self.latest),identity=dict(source='backend',instance_id=self.instance_id,
                    capture_identity=self.capture_identity,mode=self.mode,rate=e.rate,
                    labels=[c['label'] for c in self.latest['channels']],profile_config=e.config))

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
                self.workspace.interrupt('Capture reported missing or invalid samples')
                self.gain_capture.interrupt('Capture reported missing or invalid samples')
                with self.lock:self.received_at=None

    def finish(self, status, message):
        with self.analysis_lock:
            self.workspace.interrupt('Capture stopped or failed')
            self.gain_capture.interrupt('Capture stopped or failed')
            with self.lock:
                self.status, self.event = status, str(message)[:500]

    def profile_state(self):
        with self.analysis_lock:
            return dict(revision=self.profile_revision,config=clone(self.intelligence.config),
                        instance_id=self.instance_id,presets=list(PROFILES),persistent=self.store.persistent,hardware_actions_enabled=False)

    def configure_profiles(self, body):
        if not isinstance(body,dict) or set(body)!={'expected_revision','expected_instance','config'}:raise ValueError('Expected profile revision, backend instance and config')
        config=validate_profiles(body['config'])
        with self.analysis_lock:
            if type(body['expected_revision']) is not int or body['expected_revision']!=self.profile_revision:raise ValueError('Source profiles changed; refresh before saving')
            if body['expected_instance']!=self.instance_id:raise ValueError('Backend restarted; refresh profiles before saving')
            if self.workspace.active:raise ValueError('Finish the current soundcheck before changing source profiles')
            revision=self.store.save_profiles(config,self.profile_revision)
            self.intelligence=DiagnosticEngine(config);self.profile_revision=revision
            self.gain_capture.interrupt('Source profiles changed')
            self.workspace.interrupt('Source profiles changed');self.workspace.signature=None;self.workspace.last_at=None
            with self.lock:
                self.latest=None;self.received_at=None
                if self.status=='running':self.status='starting'
                self.event='Source profiles saved; waiting for new measurements'
            return self.profile_state_unlocked()

    def profile_state_unlocked(self):
        return dict(revision=self.profile_revision,config=clone(self.intelligence.config),presets=list(PROFILES),
                    instance_id=self.instance_id,persistent=self.store.persistent,hardware_actions_enabled=False)

    def soundcheck_state(self):
        with self.analysis_lock:
            if self.latest is not None and self.received_at is not None and self.clock()-self.received_at>2:
                self.workspace.interrupt('No fresh audio blocks; soundcheck continuity cannot be verified')
            return clone(self.workspace.snapshot())

    def soundcheck_command(self, body):
        if not isinstance(body,dict):raise ValueError('Expected soundcheck command')
        fields={'start':{'name','expected_profile_revision','expected_instance'},'reference':{'seconds','confirmed_quiet'},
                'finish':{'session_id','notes','feedback'},'cancel':{'session_id'}}
        action=body.get('action')
        if not isinstance(action,str) or action not in fields or set(body)!=(fields[action]|{'action'}):raise ValueError('Invalid soundcheck command fields')
        with self.analysis_lock:
            if action in ('start','reference'):
                if self.status!='running' or self.latest is None or self.received_at is None or self.clock()-self.received_at>2:
                    raise ValueError('Fresh input measurements are required')
                if action=='start':
                    if type(body['expected_profile_revision']) is not int or body['expected_profile_revision']!=self.profile_revision:raise ValueError('Source profiles changed; refresh before starting')
                    if body['expected_instance']!=self.instance_id:raise ValueError('Backend restarted; refresh before starting a soundcheck')
                    self.workspace.start(body['name'],self.latest,self.intelligence.config,self.profile_revision)
                else:self.workspace.start_reference(body['seconds'],body['confirmed_quiet'],self.latest)
            elif action=='finish':
                self.workspace.finish(body['session_id'],body['notes'],body['feedback'])
            else:
                if not self.workspace.active or body['session_id']!=self.workspace.active['id']:raise ValueError('No matching active session to cancel')
                self.workspace.active=None
            return clone(self.workspace.snapshot())

    def snapshot(self):
        with self.lock:
            age = None if self.received_at is None else max(0, self.clock()-self.received_at)
            stale = age is None or age > 2 or self.status != 'running'
            return dict(version='0.9.3', source=self.mode, status=self.status,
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
    mixing = MixingSession(simulation,state.mixing_input,clock=state.clock)
    setup = SetupSession(state,mixing)
    runtime_code_id = code_id(ROOT)  # Pin loaded build identity; never re-label a running process after on-disk updates.
    token = secrets.token_urlsafe(32)
    static = {'/': ('app.html', 'text/html; charset=utf-8'),
              '/app.html': ('app.html', 'text/html; charset=utf-8'),
              '/app.css': ('app.css', 'text/css; charset=utf-8'),
              '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
              '/app-state.js': ('app-state.js', 'text/javascript; charset=utf-8'),
              '/connection.js': ('connection.js', 'text/javascript; charset=utf-8'),
              '/original-tools.html': ('original-tools.html', 'text/html; charset=utf-8'),
              '/diagnostic-view.js': ('diagnostic-view.js', 'text/javascript; charset=utf-8'),
              '/lifecycle-view.js': ('lifecycle-view.js','text/javascript; charset=utf-8'),
              '/setup-view.js': ('setup-view.js', 'text/javascript; charset=utf-8'),
              '/equipment/setup-templates.json': ('equipment/setup-templates.json', 'application/json'),
              '/mixing-view.js': ('mixing-view.js', 'text/javascript; charset=utf-8'),
              '/soundcheck.js': ('soundcheck.js', 'text/javascript; charset=utf-8'),
              '/hearing-view.js': ('hearing-view.js', 'text/javascript; charset=utf-8'),
              '/hearing-dashboard.html': ('hearing-dashboard.html', 'text/html; charset=utf-8'),
              '/hearing-live.js': ('hearing-live.js', 'text/javascript; charset=utf-8'),
              '/index.html': ('index.html', 'text/html; charset=utf-8'),
              '/equipment/catalog.json': ('equipment/catalog.json', 'application/json')}

    static['/console.css'] = ('console.css', 'text/css; charset=utf-8')
    static['/console-view.js'] = ('console-view.js', 'text/javascript; charset=utf-8')
    static['/assets/design/status-simulation.svg'] = ('assets/design/status-simulation.svg', 'image/svg+xml')
    static['/assets/design/status-readonly.svg'] = ('assets/design/status-readonly.svg', 'image/svg+xml')
    static['/assets/fonts/Inter-400.ttf'] = ('assets/fonts/Inter-400.ttf', 'font/ttf')
    static['/assets/fonts/IBMPlexMono-Regular.ttf'] = ('assets/fonts/IBMPlexMono-Regular.ttf', 'font/ttf')
    static['/assets/fonts/Inter-500.ttf'] = ('assets/fonts/Inter-500.ttf', 'font/ttf')
    static['/assets/fonts/Inter-700.ttf'] = ('assets/fonts/Inter-700.ttf', 'font/ttf')
    static['/assets/fonts/Inter-600.ttf'] = ('assets/fonts/Inter-600.ttf', 'font/ttf')

    static['/offline-lab.js']=('offline-lab.js','text/javascript; charset=utf-8')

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
            if path=='/api/lifecycle':
                self.reply(200,json.dumps(dict(schema='soundpilot.lifecycle.v1',instance_id=state.instance_id,csrf_token=token,stopping=getattr(self.server,'stopping',False),hardware_writes_enabled=False)).encode(),'application/json');return
            if path=='/api/health':
                health=dict(service='soundpilot-local',version='0.9.3',code_id=runtime_code_id,
                    workspace_id=workspace_id(getattr(state.store,'directory',None) or default_directory()),mode=state.mode,
                    instance_id=state.instance_id,pid=os.getpid(),python_prefix=sys.prefix,python_executable=sys.executable,capture_config=getattr(state,'launch_config',{}),capture_status=state.snapshot()['status'],hardware_writes_enabled=False,safe_to_update=False,lifecycle='stopping' if getattr(self.server,'stopping',False) else 'running')
                self.reply(200,json.dumps(health).encode(),'application/json');return
            if path in ('/api/setup','/api/setup/patch-guide','/api/setup/church-config'):
                try:
                    if path=='/api/setup':result=setup.read()
                    elif path=='/api/setup/church-config':
                        q=parse_qs(urlsplit(self.path).query,keep_blank_values=True)
                        if set(q)!={'id'} or len(q['id'])!=1 or len(q['id'][0])!=32:raise ValueError('Invalid saved church configuration ID')
                        result=dict(schema='soundpilot.church-config-export.v1',setup=setup.db.config(q['id'][0]),hardware_writes_enabled=False)
                    else:
                        q=parse_qs(urlsplit(self.path).query,keep_blank_values=True)
                        if set(q)!={'device_id','connector','input_kind','di'} or any(len(v)!=1 for v in q.values()) or q['di'][0]not in ('true','false'):raise ValueError('Invalid patch guide query')
                        device=next((d for d in setup.db.load()['devices'] if d['id']==q['device_id'][0]),None)
                        if not device:raise ValueError('Select a saved source device')
                        result=patch_advice(device,q['connector'][0],q['input_kind'][0],q['di'][0]=='true')
                    self.reply(200,json.dumps(result,allow_nan=False).encode(),'application/json')
                except (ValueError,TypeError,ConnectionError) as exc:self.reply(400,json.dumps({'error':str(exc)}).encode(),'application/json')
                except (sqlite3.Error,OSError):self.reply(503,b'Setup storage unavailable; existing data preserved')
                return
            if path=='/api/mixing':
                try:self.reply(200,json.dumps(mixing.read(),allow_nan=False).encode(),'application/json')
                except (ValueError,ConnectionError) as exc:self.reply(503,json.dumps({'error':str(exc)}).encode(),'application/json')
                return
            if path in ('/api/hearing/config','/api/soundcheck'):
                try:
                    if path=='/api/hearing/config':result=state.profile_state()
                    else:
                        query=parse_qs(urlsplit(self.path).query,keep_blank_values=True)
                        if any(len(v)!=1 for v in query.values()):raise ValueError('Repeated query fields')
                        if set(query)=={'id'}:result=state.store.report(query['id'][0])
                        elif set(query)=={'before','after'}:result=compare_reports(state.store.report(query['before'][0]),state.store.report(query['after'][0]))
                        elif not query or set(query)=={'offset'}:result=dict(**state.soundcheck_state(),history=state.store.history(int(query.get('offset',['0'])[0])))
                        else:raise ValueError('Invalid soundcheck query')
                    self.reply(200,json.dumps(result,allow_nan=False).encode(),'application/json')
                except (ValueError,TypeError) as exc:self.reply(400,json.dumps({'error':str(exc)}).encode(),'application/json')
                except (sqlite3.Error,OSError):self.reply(503,b'Workspace storage unavailable; existing data is preserved')
                return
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
            path=urlsplit(self.path).path
            if path not in ('/api/simulation','/api/hearing/config','/api/soundcheck','/api/mixing','/api/setup','/api/lifecycle','/api/offline-lab'):
                self.reply(405, b'No capture or hardware control endpoint'); return
            if not self.local_request(require_origin=True): return
            if getattr(self.server,'stopping',False) and path!='/api/lifecycle':
                self.reply(409,b'Engine is stopping; no more changes accepted');return
            if not secrets.compare_digest(self.headers.get('X-SoundPilot-Token', '').encode('utf-8'), token.encode('utf-8')):
                self.reply(403, b'Invalid local session token'); return
            if self.headers.get('Content-Type', '').split(';')[0].strip() != 'application/json':
                self.reply(415, b'JSON required'); return
            if self.headers.get('Transfer-Encoding'):
                self.reply(400, b'Transfer encoding unsupported'); return
            try:
                size = int(self.headers.get('Content-Length', '0'))
                maximum=4096 if path=='/api/simulation' else 32768
                if not 0 < size <= maximum:
                    self.reply(413, b'Command body exceeds endpoint size limit'); return
                data = self.rfile.read(size)
                if len(data) != size: raise ValueError('Incomplete command')
                body = json.loads(data)
                if path=='/api/simulation':
                    if isinstance(body,dict) and body.get('action')=='stop':mixing.stop('Global Stop simulation')
                    elif isinstance(body,dict) and body.get('action') in ('apply','restore','arm'):mixing.invalidate('Manual virtual mixer command')
                    result=simulation.command(body)
                elif path=='/api/lifecycle':
                    if not isinstance(body,dict) or set(body)!={'action','expected_instance','confirm'} or body['action']!='shutdown' or body['confirm']is not True or body['expected_instance']!=state.instance_id:raise ValueError('Explicit shutdown confirmation and matching backend instance required')
                    mixing.stop('Operator shutdown');state.gain_capture.interrupt('Operator shutdown');state.finish('stopping','Operator requested local engine shutdown')
                    self.server.stopping=True
                    result=dict(stopping=True,instance_id=state.instance_id,hardware_writes_enabled=False)
                elif path=='/api/offline-lab':
                    from integrations.sq5_offline_lab import rehearsal_report
                    if not isinstance(body,dict) or set(body)-{'scenario','patch'} or 'scenario' not in body:
                        raise ValueError('Offline lab requires scenario and optional patch only')
                    result=rehearsal_report(body.get('patch'),scenario=body['scenario'])
                elif path=='/api/mixing':result=mixing.command(body)
                elif path=='/api/setup':result=setup.command(body)
                elif path=='/api/hearing/config':
                    result=state.configure_profiles(body);mixing.invalidate('Source profiles changed')
                else:result=state.soundcheck_command(body)
                self.reply(200, json.dumps(result, allow_nan=False).encode(), 'application/json')
                if path=='/api/lifecycle':threading.Thread(target=self.server.shutdown,daemon=True).start()
            except (ValueError, TypeError, UnicodeError, TimeoutError, ConnectionError) as exc:
                self.reply(400, json.dumps({'error': str(exc)}).encode(), 'application/json')
            except (sqlite3.Error,OSError):
                self.reply(503,b'Workspace storage unavailable; retry after checking storage')

        def reject_write(self):
            self.reply(405, b'Unsupported method')

        def do_OPTIONS(self):
            if urlsplit(self.path).path not in ('/api/simulation','/api/hearing/config','/api/soundcheck','/api/mixing','/api/setup','/api/lifecycle','/api/offline-lab'):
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
    parser = argparse.ArgumentParser(description='SoundPilot v0.9.3 local Hearing Intelligence; no mixer writes')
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
    default_data=Path(os.environ['LOCALAPPDATA'])/'SoundPilot' if os.environ.get('LOCALAPPDATA') else Path.home()/'SoundPilotData'
    parser.add_argument('--state-dir',type=Path,default=default_data,help='Local settings and soundcheck summaries; never raw audio')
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
    try:
        store=WorkspaceStore(args.state_dir)
        identity={'kind':'synthetic','name':'demo-four-channel.wav','hardware_verified':False} if args.demo else dict(kind='device',index=args.device,name=selected['name'],hostapi=selected['hostapi'],configured_channels=args.channels,hardware_verified=False)
        state = MeasurementState('demo_replay' if args.demo else 'live', source_profiles=diagnostic_profiles,store=store,capture_identity=identity)
    except (ValueError,OSError,sqlite3.Error) as exc:
        parser.error('Cannot open saved workspace; existing data left untouched: '+str(exc))
    state.launch_config=dict(device=args.device,channels=args.channels,rate=args.rate)
    stop = threading.Event()
    server = make_server(state, port=args.port, ui_origins=approved_ui)
    producer = (lambda: run_demo(state, stop, blocksize=args.blocksize)) if args.demo else (
        lambda: run_capture(state, stop, device=args.device, channels=args.channels,
                           rate=args.rate, blocksize=args.blocksize, profile=profile))
    worker = threading.Thread(target=run_worker, args=(state, stop, producer), daemon=True)
    worker.start()
    print(f'SoundPilot v0.9.3: http://127.0.0.1:{args.port} · {state.mode} · physical mixer control disabled', flush=True)
    try:
        server.serve_forever(poll_interval=.2)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()
        worker.join(timeout=3)
        if not worker.is_alive():store.close()


if __name__ == '__main__':
    main()
