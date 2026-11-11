import json
import sys
import threading
from types import SimpleNamespace
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import numpy as np
import pytest

from hearing.service import MeasurementState, make_server, run_capture, run_demo, run_worker
from hearing.sq5 import template
from hearing.capture import capture_live


def test_32_channels_remain_independent_and_latest_only():
    state = MeasurementState('live')
    t = np.arange(4096)/48000
    levels = np.geomspace(.5, .005, 32)
    frames = np.sin(2*np.pi*1000*t)[:, None] * levels
    for _ in range(3): state.publish(frames, 48000)
    s = state.snapshot()
    assert s['sequence'] == 3 and not s['stale']
    assert len(s['measurement']['channels']) == 32
    assert s['measurement']['channels'][0]['peak_dbfs'] == pytest.approx(-6.02, abs=.1)
    assert s['measurement']['channels'][-1]['peak_dbfs'] == pytest.approx(-46.02, abs=.1)
    assert s['mixer_control'] == 'disabled'


def test_stale_and_error_are_not_presented_as_current_audio():
    clock = [0]
    state = MeasurementState('live', clock=lambda: clock[0])
    assert state.snapshot()['stale']
    state.publish(np.zeros((256, 1)), 48000)
    clock[0] = 2.1
    assert state.snapshot()['stale']
    state.publish(np.zeros((256, 1)), 48000)
    state.finish('error', 'Disconnected input')
    s = state.snapshot()
    assert s['stale'] and s['status'] == 'error' and s['measurement'] is not None


def test_quiet_signal_diagnostics_never_increase_gain():
    state = MeasurementState('live')
    state.publish(np.zeros((1024, 1)), 48000)
    assert state.snapshot()['measurement']['diagnostics'][0]['code'] == 'NO_SIGNAL'
    state.publish(np.full((1024, 1), 1e-4), 48000)
    d = state.snapshot()['measurement']['diagnostics'][0]
    assert d['code'] == 'VERY_QUIET' and 'Do not raise PA gain' in d['message']


def test_invalid_pcm_and_channel_count_do_not_publish():
    state = MeasurementState('live')
    for frames in [np.zeros((128, 33)), np.array([[np.nan]]), np.zeros((128, 0))]:
        with pytest.raises(ValueError): state.publish(frames, 48000)
    assert state.snapshot()['sequence'] == 0


def test_capture_events_preserve_drop_totals_and_warnings():
    state = MeasurementState('live')
    state.on_event('Capture overload: 5 block(s) dropped; measurements may be incomplete')
    state.on_event('Capture overload: 2 block(s) dropped; measurements may be incomplete')
    state.on_event('PortAudio status: input overflow')
    state.publish(np.zeros((256, 1)), 48000)
    s = state.snapshot()
    assert s['dropped_blocks'] == 5 and s['capture_warnings'] == 1


def test_capture_injected_backend_uses_only_input_and_stops():
    state, stop = MeasurementState('live'), threading.Event()
    def fake(**kwargs):
        assert kwargs['channels'] == 32 and kwargs['device'] == 9
        assert kwargs['stop_event'] is stop
        kwargs['on_block'](np.zeros((256, 32)))
        stop.set()
    run_capture(state, stop, device=9, channels=32, rate=48000, blocksize=256, capture_fn=fake)
    assert len(state.snapshot()['measurement']['channels']) == 32
    with pytest.raises(ValueError, match='rate'):
        run_capture(state, stop, device=9, channels=32, rate=48000, blocksize=256, profile=template(), capture_fn=fake)


def test_capture_failure_reported_not_silence():
    state = MeasurementState('live')
    def fail(): raise RuntimeError('Input unplugged')
    run_worker(state, threading.Event(), fail)
    s = state.snapshot()
    assert s['status'] == 'error' and s['stale'] and s['measurement'] is None


def test_input_stream_closes_on_stop_and_reports_queue_overload(monkeypatch):
    stop = threading.Event()
    events, closed = [], []
    class InputStream:
        def __init__(self, **kwargs): self.callback = kwargs['callback']
        def __enter__(self):
            for _ in range(32): self.callback(np.zeros((128, 1)), 128, None, None)
            return self
        def __exit__(self, *args): closed.append(True)
    # No output stream API is available to the implementation in this test.
    monkeypatch.setitem(sys.modules, 'sounddevice', SimpleNamespace(InputStream=InputStream))
    capture_live(device=0, channels=1, rate=48000, blocksize=128,
                 on_block=lambda frame: stop.set(), on_event=events.append, stop_event=stop)
    assert closed == [True]
    assert any('20 block(s) dropped' in e for e in events)


def test_demo_produces_explicit_replay_and_stops():
    state, stop = MeasurementState('demo_replay'), threading.Event()
    original = state.publish
    def publish(*args, **kwargs):
        original(*args, **kwargs)
        stop.set()
    state.publish = publish
    run_worker(state, stop, lambda: run_demo(state, stop))
    s = state.snapshot()
    assert s['source'] == 'demo_replay' and s['sequence'] == 1
    assert s['measurement']['capture_mode'] == 'demo_replay'
    assert s['status'] == 'stopped' and s['stale']


@pytest.fixture
def local_service():
    state = MeasurementState('demo_replay')
    state.publish(np.zeros((256, 4)), 48000)
    server = make_server(state, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f'http://127.0.0.1:{server.server_port}'
    server.shutdown(); server.server_close(); thread.join(timeout=2)


def test_http_serves_measurements_and_dashboard(local_service):
    with urlopen(local_service+'/api/state') as response:
        s = json.load(response)
        assert len(s['measurement']['channels']) == 4
        assert response.headers['Cache-Control'] == 'no-store'
        assert not response.headers.get('Access-Control-Allow-Origin')
    for path in ['/', '/hearing-live.js', '/index.html', '/equipment/catalog.json']:
        with urlopen(local_service+path) as response: assert response.status == 200


@pytest.mark.parametrize('path,headers,method,status', [
    ('/api/state', {'Host':'attacker.example'}, 'GET', 403),
    ('/api/state', {'Origin':'https://attacker.example'}, 'GET', 403),
    ('/api/state', {'Origin':'null'}, 'GET', 403),
    ('/api/state', {'Sec-Fetch-Site':'cross-site'}, 'GET', 403),
    ('/api/state', {}, 'POST', 405),
    ('/api/state', {}, 'DELETE', 405),
    ('/voice-test.jsonl', {}, 'GET', 404),
    ('/hearing/service.py', {}, 'GET', 404),
    ('/../README.md', {}, 'GET', 404),
])
def test_http_denies_cross_site_writes_and_private_files(local_service, path, headers, method, status):
    with pytest.raises(HTTPError) as exc:
        urlopen(Request(local_service+path, headers=headers, method=method))
    assert exc.value.code == status
