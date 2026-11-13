import copy
import json
import sqlite3
import threading
from urllib.error import HTTPError
from urllib.request import Request,urlopen

import numpy as np
import pytest

from hearing.service import MeasurementState,make_server
from hearing.workspace import WorkspaceStore,compare_reports


def setup_state(store=None, mode='live'):
    clock=[0.]
    state=MeasurementState(mode,clock=lambda:clock[0],store=store)
    feed(state,clock)
    return state,clock


def feed(state,clock,amplitude=.1,count=1,channels=1,rate=48000):
    t=np.arange(4800)/rate
    frame=np.tile((amplitude*np.sin(2*np.pi*1000*t))[:,None],(1,channels))
    for _ in range(count):
        clock[0]+=len(frame)/rate;state.publish(frame,rate)


def start(state,name='Test'):
    return state.soundcheck_command(dict(action='start',name=name,expected_profile_revision=state.profile_revision,expected_instance=state.instance_id))['active']['id']


def finish(state,key,notes='Checked by operator',feedback=None):
    state.soundcheck_command(dict(action='finish',session_id=key,notes=notes,feedback=feedback or []))
    return state.store.report(key)


def test_profiles_are_persistent_revision_checked_and_do_not_change_hardware(tmp_path):
    store=WorkspaceStore(tmp_path)
    state,clock=setup_state(store)
    config={'schema':'soundpilot.hearing.profiles.v1','channels':{'1':'vocals'},'context':{'genre':'Gospel'}}
    result=state.configure_profiles(dict(expected_revision=0,expected_instance=state.instance_id,config=config))
    assert result['revision']==1 and not result['hardware_actions_enabled']
    assert state.snapshot()['stale'] and state.snapshot()['measurement'] is None
    with pytest.raises(ValueError,match='changed'):state.configure_profiles(dict(expected_revision=0,expected_instance=state.instance_id,config=config))
    store.close()
    reopened=WorkspaceStore(tmp_path)
    assert MeasurementState('live',store=reopened).profile_state()['config']==config
    reopened.close()


def test_failed_profile_storage_does_not_change_active_configuration(monkeypatch):
    state,clock=setup_state();before=state.profile_state()
    def fail(*args):raise sqlite3.OperationalError('disk full')
    monkeypatch.setattr(state.store,'save_profiles',fail)
    with pytest.raises(sqlite3.Error):state.configure_profiles(dict(expected_revision=0,expected_instance=state.instance_id,config={'schema':'soundpilot.hearing.profiles.v1','channels':{'1':'bass'}}))
    assert state.profile_state()==before and not state.snapshot()['stale']


def test_saved_soundcheck_survives_restart_and_retry_cannot_duplicate(tmp_path):
    store=WorkspaceStore(tmp_path);state,clock=setup_state(store)
    key=start(state,'Vocal soundcheck');feed(state,clock,.1,count=10)
    feedback=[{'name':'Singer','mix':'Monitor 1','comment':'More vocal next time'}]
    report=finish(state,key,feedback=feedback)
    assert report['sample_count']==48000 and report['duration_seconds']==1
    assert report['channels']['1']['rms_dbfs']==pytest.approx(-23.01,abs=.1)
    assert report['feedback']==feedback and not report['hardware_actions_enabled']
    finish(state,key,feedback=feedback);assert store.history()['total']==1
    store.close();reopened=WorkspaceStore(tmp_path)
    assert reopened.report(key)==report;reopened.close()


def test_profile_changes_and_new_sessions_are_blocked_during_capture():
    state,clock=setup_state();key=start(state)
    with pytest.raises(ValueError):start(state)
    with pytest.raises(ValueError,match='Finish'):state.configure_profiles(dict(expected_revision=0,expected_instance=state.instance_id,config=state.profile_state()['config']))
    with pytest.raises(ValueError):state.soundcheck_command(dict(action='reference',seconds=1,confirmed_quiet=True))
    assert state.workspace.active['id']==key


def test_quiet_reference_requires_confirmation_and_collects_exact_samples():
    state,clock=setup_state()
    with pytest.raises(ValueError):state.soundcheck_command(dict(action='reference',seconds=1,confirmed_quiet=False))
    state.soundcheck_command(dict(action='reference',seconds=1,confirmed_quiet=True))
    with pytest.raises(ValueError):start(state)
    feed(state,clock,.001,count=10)
    reference=state.soundcheck_state()['reference']
    assert reference['sample_count']==48000 and not reference['independently_verified_quiet']
    assert reference['rms_dbfs'][0]==pytest.approx(-63.01,abs=.1)
    feed(state,clock,.01)
    comparison=state.snapshot()['measurement']['reference_comparison'][0]
    assert comparison['level_above_reference_db']==pytest.approx(20,abs=.1)
    assert 'not an SNR' in comparison['interpretation']


def test_reference_floor_does_not_produce_a_fictitious_noise_margin():
    state,clock=setup_state();state.soundcheck_command(dict(action='reference',seconds=1,confirmed_quiet=True))
    feed(state,clock,0,count=10);feed(state,clock,.1)
    row=state.snapshot()['measurement']['reference_comparison'][0]
    assert row['reference_is_digital_silence'] and row['level_above_reference_db'] is None


@pytest.mark.parametrize('reason',['drop','gap','layout','stopped'])
def test_discontinuities_interrupt_sessions_and_invalidate_references(reason):
    state,clock=setup_state();state.soundcheck_command(dict(action='reference',seconds=1,confirmed_quiet=True))
    feed(state,clock,.001,count=10);key=start(state);feed(state,clock)
    if reason=='drop':state.on_event('PortAudio status: input overflow')
    elif reason=='gap':clock[0]+=3;state.soundcheck_state()
    elif reason=='layout':feed(state,clock,channels=2)
    else:state.finish('error','Input disconnected')
    assert state.soundcheck_state()['active']['status']=='interrupted'
    assert state.workspace.reference is None
    report=finish(state,key);assert report['status']=='interrupted'


def test_clipping_reference_is_rejected_without_fabricating_noise_floor():
    state,clock=setup_state();state.soundcheck_command(dict(action='reference',seconds=1,confirmed_quiet=True))
    clock[0]+=.1;state.publish(np.ones((4800,1)),48000)
    r=state.soundcheck_state();assert r['reference'] is None and r['reference_job']['status']=='failed'


def test_stale_inputs_empty_sessions_and_wrong_ids_cannot_be_saved():
    state,clock=setup_state();clock[0]+=3
    with pytest.raises(ValueError,match='Fresh'):start(state)
    feed(state,clock);key=start(state)
    with pytest.raises(ValueError,match='No audio'):finish(state,key)
    feed(state,clock)
    with pytest.raises(ValueError):finish(state,'0'*32)
    assert state.workspace.active['id']==key
    with pytest.raises(ValueError):state.soundcheck_command(dict(action='cancel',session_id='0'*32))
    state.soundcheck_command(dict(action='cancel',session_id=key));assert state.workspace.active is None
    assert state.store.history()['total']==0


def test_report_comparison_refuses_changed_source_context_and_interrupted_data():
    state,clock=setup_state();key=start(state);feed(state,clock,.1,count=10);a=finish(state,key)
    key=start(state);feed(state,clock,.05,count=10);b=finish(state,key)
    result=compare_reports(a,b)
    assert result['comparable'] and result['quality_score'] is None
    assert result['channels'][0]['rms_delta_db']==pytest.approx(-6.02,abs=.05)
    other=copy.deepcopy(b);other['labels']=['Different source']
    assert not compare_reports(a,other)['comparable']
    other=copy.deepcopy(b);other['status']='interrupted';assert not compare_reports(a,other)['comparable']


def test_failed_report_save_preserves_unsaved_session_for_retry(monkeypatch):
    state,clock=setup_state();key=start(state);feed(state,clock)
    original=state.store.save_session
    monkeypatch.setattr(state.store,'save_session',lambda *_:(_ for _ in ()).throw(sqlite3.OperationalError('disk full')))
    with pytest.raises(sqlite3.Error):finish(state,key)
    assert state.workspace.active['id']==key and state.store.history()['total']==0
    monkeypatch.setattr(state.store,'save_session',original);assert finish(state,key)['id']==key


def test_foreign_corrupt_and_newer_workspace_databases_are_not_overwritten(tmp_path):
    folder=tmp_path/'foreign';folder.mkdir();path=folder/'workspace.sqlite3'
    conn=sqlite3.connect(path);conn.execute('CREATE TABLE valuable(x)');conn.commit();conn.close()
    before=path.read_bytes()
    with pytest.raises(ValueError):WorkspaceStore(folder)
    assert path.read_bytes()==before
    folder=tmp_path/'corrupt';folder.mkdir();path=folder/'workspace.sqlite3';path.write_bytes(b'valuable non-database data')
    with pytest.raises(sqlite3.Error):WorkspaceStore(folder)
    assert path.read_bytes()==b'valuable non-database data'
    folder=tmp_path/'future';store=WorkspaceStore(folder);store.conn.execute('PRAGMA user_version=99');store.close()
    with pytest.raises(ValueError):WorkspaceStore(folder)


def test_history_pagination_keeps_all_reports_and_saved_reports_are_immutable():
    state,clock=setup_state()
    for i in range(22):
        key=start(state,str(i));feed(state,clock);last=finish(state,key)
    assert state.store.history()['total']==22 and len(state.store.history()['items'])==20
    assert len(state.store.history(20)['items'])==2
    changed=copy.deepcopy(last);changed['name']='Overwrite attempt'
    with pytest.raises(ValueError):state.store.save_session(changed)
    assert state.store.report(last['id'])['name']==last['name']


def test_soundcheck_and_profiles_http_require_origin_and_token():
    state,clock=setup_state();server=make_server(state,port=0,ui_origins=['http://127.0.0.1:5500'])
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
    try:
        with urlopen(base+'/api/simulation') as response:token=json.load(response)['csrf_token']
        for path in ['/api/hearing/config','/api/soundcheck']:
            with pytest.raises(HTTPError) as exc:urlopen(Request(base+path,data=b'{}',headers={'Origin':base,'Content-Type':'application/json'}))
            assert exc.value.code==403
        headers={'Origin':'http://127.0.0.1:5500','Content-Type':'application/json','X-SoundPilot-Token':token}
        request=Request(base+'/api/soundcheck',data=json.dumps({'action':'start','name':'HTTP check','expected_profile_revision':0,'expected_instance':state.instance_id}).encode(),headers=headers)
        with urlopen(request) as response:
            r=json.load(response);key=r['active']['id'];assert response.headers['Access-Control-Allow-Origin']=='http://127.0.0.1:5500'
        feed(state,clock)
        request=Request(base+'/api/soundcheck',data=json.dumps({'action':'finish','session_id':key,'notes':'','feedback':[]}).encode(),headers=headers)
        with urlopen(request) as response:assert json.load(response)['last_saved_id']==key
        with urlopen(base+'/api/soundcheck?id='+key) as response:assert json.load(response)['hardware_actions_enabled'] is False
        with pytest.raises(HTTPError):urlopen(base+'/api/soundcheck?id=../../private')
        with urlopen(Request(base+'/api/hearing/config',method='OPTIONS',headers={'Origin':headers['Origin'],'Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'content-type,x-soundpilot-token'})) as response:assert response.status==204
    finally:server.shutdown();server.server_close();thread.join(timeout=2)


def test_profile_revision_survives_restart_and_old_instance_is_rejected(tmp_path):
    store=WorkspaceStore(tmp_path);state,clock=setup_state(store)
    old=state.profile_state()
    result=state.configure_profiles(dict(expected_revision=0,expected_instance=old['instance_id'],config=old['config']))
    store.close();store=WorkspaceStore(tmp_path)
    state,clock=setup_state(store)
    assert state.profile_revision==result['revision']==1
    with pytest.raises(ValueError,match='restarted'):
        state.configure_profiles(dict(expected_revision=1,expected_instance=old['instance_id'],config=old['config']))
    with pytest.raises(ValueError,match='restarted'):
        state.soundcheck_command(dict(action='start',name='Stale tab',expected_profile_revision=1,expected_instance=old['instance_id']))
    assert store.history()['total']==0
    store.close()


def test_session_rms_is_weighted_from_pcm_not_rounded_block_meters():
    state,clock=setup_state();key=start(state)
    a=np.full((1000,1),.0023456789);b=np.full((7000,1),.123456789)
    for frame in (a,b):
        clock[0]+=len(frame)/48000;state.publish(frame,48000)
    report=finish(state,key)
    expected=round(10*np.log10((np.sum(a*a)+np.sum(b*b))/8000),2)
    assert report['channels']['1']['rms_dbfs']==expected
