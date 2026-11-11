import json
import socket
import threading
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import pytest

from control.session import SimulationSession
from control.simulator import CommandError
from hearing.service import MeasurementState, make_server


def test_virtual_mapping_is_synthetic_and_starts_disarmed():
    session = SimulationSession()
    state = session.state()
    assert state['stopped'] and state['simulation_only'] and not state['hardware_writes_enabled']
    assert len(state['channels']) == 32
    assert all(c['source'].startswith('virtual:') for c in state['channels'][:4])
    assert all(not c['verified'] for c in state['channels'][4:])
    with pytest.raises(CommandError):
        session.command(dict(action='plan', channel=1, delta_db=-1, expected_revision=0))


def test_virtual_review_snapshot_restore_and_stop_without_hardware(monkeypatch):
    monkeypatch.setattr(socket, 'create_connection', lambda *a, **k: pytest.fail('No hardware transport allowed'))
    s = SimulationSession()
    s.command(dict(action='arm', authorized=True))
    state = s.command(dict(action='snapshot'))
    snap = state['snapshots'][0]
    proposal = s.command(dict(action='plan', channel=1, delta_db=-2, expected_revision=0))['pending']
    assert s.state()['channels'][0]['fader_db'] == -20
    result = s.command(dict(action='apply', plan_id=proposal['id'], confirm=True))
    assert result['channels'][0]['fader_db'] == -22 and result['revision'] == 1
    with pytest.raises(CommandError): s.command(dict(action='apply', plan_id=proposal['id'], confirm=True))
    with pytest.raises(CommandError): s.command(dict(action='restore', snapshot_id=snap, expected_revision=0, confirm=True))
    s.command(dict(action='restore', snapshot_id=snap, expected_revision=1, confirm=True))
    assert s.state()['channels'][0]['fader_db'] == -20
    s.command(dict(action='stop'))
    with pytest.raises(CommandError): s.command(dict(action='restore', snapshot_id=snap, expected_revision=2, confirm=True))


def test_stop_and_replacement_cancel_old_proposals():
    s = SimulationSession(); s.command(dict(action='arm', authorized=True))
    a = s.command(dict(action='plan', channel=1, delta_db=-1, expected_revision=0))['pending']
    b = s.command(dict(action='plan', channel=2, delta_db=-1, expected_revision=0))['pending']
    assert a['id'] != b['id']
    with pytest.raises(CommandError): s.command(dict(action='apply', plan_id=a['id'], confirm=True))
    s.command(dict(action='stop')); assert s.state()['pending'] is None
    s.command(dict(action='arm', authorized=True))
    with pytest.raises(CommandError): s.command(dict(action='apply', plan_id=b['id'], confirm=True))


@pytest.mark.parametrize('body', [
    {'action':'arm','authorized':False},
    {'action':'hardware_write','command':'fader'},
    {'action':'plan','channel':5,'delta_db':-1,'expected_revision':0},
    {'action':'plan','channel':1,'delta_db':4,'expected_revision':0},
    {'action':'plan','channel':1,'delta_db':float('nan'),'expected_revision':0},
    {'action':'plan','channel':True,'delta_db':-1,'expected_revision':0},
    {'action':'plan','channel':1,'delta_db':-1,'expected_revision':99},
    {'action':'plan','channel':1,'delta_db':-1,'expected_revision':0,'hardware':True},
    {'action':'stop','extra':'ignored?'},
    {'action':[]}, [],
])
def test_session_rejects_unsafe_or_unexpected_commands(body):
    s = SimulationSession(); s.command(dict(action='arm', authorized=True))
    with pytest.raises(CommandError): s.command(body)
    assert s.state()['channels'][0]['fader_db'] == -20


def test_simulation_confirmation_and_memory_limits():
    s = SimulationSession(); s.command(dict(action='arm', authorized=True))
    proposal = s.command(dict(action='plan', channel=1, delta_db=-1, expected_revision=0))['pending']
    with pytest.raises(CommandError): s.command(dict(action='apply', plan_id=proposal['id'], confirm=False))
    for _ in range(20): s.command(dict(action='snapshot'))
    with pytest.raises(CommandError): s.command(dict(action='snapshot'))
    for _ in range(210): s.command(dict(action='stop'))
    assert len(s.state()['audit']) == 200


@pytest.fixture(scope='module')
def workspace():
    server = make_server(MeasurementState('demo_replay'), port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    base = f'http://127.0.0.1:{server.server_port}'
    with urlopen(base+'/api/simulation') as response: token = json.load(response)['csrf_token']
    yield base, token
    server.shutdown(); server.server_close(); thread.join(timeout=2)


def post(workspace, body, **options):
    base, token = workspace
    headers = {'Origin':base, 'X-SoundPilot-Token':token, 'Content-Type':'application/json'}
    headers.update(options.get('headers', {}))
    for name in options.get('remove_headers', []): headers.pop(name)
    return urlopen(Request(base+'/api/simulation', data=json.dumps(body).encode(), headers=headers, method='POST'))


def test_unified_routes_preserve_original_pages(workspace):
    base, _ = workspace
    for path in ['/', '/app.html', '/app.js', '/app.css', '/app-state.js', '/hearing-view.js', '/hearing-dashboard.html', '/index.html']:
        with urlopen(base+path) as response:
            assert response.status == 200
            if path == '/': assert b'Virtual SQ-5' in response.read()


def test_simulation_http_approval_flow_and_hardware_refusal(workspace):
    with post(workspace, dict(action='arm', authorized=True)) as r: assert not json.load(r)['stopped']
    with post(workspace, dict(action='plan', channel=1, delta_db=-1, expected_revision=0)) as r: p = json.load(r)['pending']
    with post(workspace, dict(action='apply', plan_id=p['id'], confirm=True)) as r:
        state = json.load(r); assert state['channels'][0]['fader_db'] == -21
        assert state['simulation_only'] and not state['hardware_writes_enabled']
    with post(workspace, dict(action='stop')) as r: assert json.load(r)['stopped']


@pytest.mark.parametrize('options,status', [
    ({'remove_headers':['Origin']},403),
    ({'remove_headers':['X-SoundPilot-Token']},403),
    ({'headers':{'Origin':'https://attacker.example'}},403),
    ({'headers':{'Origin':'http://127.0.0.1:5500'}},403),
    ({'headers':{'Host':'attacker.example'}},403),
    ({'headers':{'X-SoundPilot-Token':'wrong'}},403),
    ({'headers':{'X-SoundPilot-Token':'£'}},403),
    ({'headers':{'Content-Type':'text/plain'}},415),
])
def test_simulation_rejects_cross_site_and_forged_requests(workspace, options, status):
    with pytest.raises(HTTPError) as exc: post(workspace, {'action':'stop'}, **options)
    assert exc.value.code == status


def test_simulation_rejects_arbitrary_commands_and_large_payloads(workspace):
    for body, code in [({'action':'mixer_write'},400),({'action':'stop','blob':'x'*5000},413)]:
        with pytest.raises(HTTPError) as exc: post(workspace, body)
        assert exc.value.code == code
