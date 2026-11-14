import copy
import hashlib
import json
import sqlite3
import threading
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import numpy as np
import pytest
from control.session import SimulationSession
from hearing.service import MeasurementState,make_server
from hearing.workspace import WorkspaceStore
from hybrid.session import SetupSession
from hybrid.equipment import patch_advice,pa_compatibility,validate_device,CATEGORIES
from hybrid.measure import transfer
from launcher import existing_action,workspace_id
from integrations.sq5_readonly import SQ5ReadOnlyAdapter
from integrations.mcp_readonly import dispatch
import verify_release


def device(key='mic',category='microphone',connections=None,specs=None,reviewed=False):
    return dict(id=key,category=category,manufacturer='Operator entered',model='Test profile',label=key,connections=connections or ['xlr_mic'],specs=specs or {},manual_url='https://manufacturer.example/manual' if reviewed else '',specs_reviewed=reviewed)

def setup(store=None):
    clock=[0.];state=MeasurementState('demo_replay',store=store,clock=lambda:clock[0]);m=SimulationSession();from mixing.session import MixingSession
    mix=MixingSession(m,state.mixing_input,clock=lambda:clock[0]);s=SetupSession(state,mix)
    frame=.1*np.sin(2*np.pi*1000*np.arange(24000)/48000)[:,None];state.publish(frame,48000,labels=['Lead test'])
    return s,state,clock

def cmd(s,action,**fields):
    return s.command(dict(action=action,expected_revision=s.db.load()['revision'],expected_instance=s.state.instance_id,**fields))

def patch(**fields):
    return dict(scope='simulation',device_id='mic',mixer_id='mixer',mixer_input=1,capture_channel=1,capture_label='Lead test',input_kind='mic',connector='xlr_mic',di_present=False,source_profile='vocals',tap='operator-reviewed capture tap',operator_confirmed=True,cable_confirmed=True,power_reviewed=True,**fields)

def inventory(s):
    cmd(s,'device',device=device());cmd(s,'device',device=device('mixer','digital_mixer',['usb_audio']))
    cmd(s,'patch',patch=patch())

@pytest.mark.parametrize('category',CATEGORIES)
def test_all_required_equipment_categories_preserve_operator_specs(category):
    d=device(category=category,specs={'custom_parameter':'Retained unknown specification'})
    assert validate_device(d)['specs']['custom_parameter']=='Retained unknown specification'


def test_patch_confirmation_duplicate_power_and_di_constraints():
    s,_,_=setup();inventory(s)
    with pytest.raises(ValueError,match='already assigned'):cmd(s,'patch',patch=patch())
    d=device('guitar','electric_guitar',['instrument_hiz']);cmd(s,'device',device=d)
    assert patch_advice(d,'instrument_hiz','mic',False)['blocked']
    assert not patch_advice(d,'instrument_hiz','mic',True)['blocked']
    assert patch_advice(device(connections=['speaker_power']),'speaker_power','line',False)['blocked']
    p=patch();p['capture_channel']=2;p['mixer_input']=2;p['cable_confirmed']=False
    with pytest.raises(ValueError,match='Confirm'):cmd(s,'patch',patch=p)
    assert len(s.db.load()['patches'])==1


def test_patch_replacement_preserves_old_mapping_and_invalidates_qualification():
    s,_,_=setup();inventory(s);cmd(s,'qualify',operator_confirmed=True)
    p=patch();p['tap']='Rechecked direct-out tap'
    r=cmd(s,'replace_patch',patch=p,previous_capture_channel=1,confirmed=True)
    assert r['needs_reverification'] and r['patch_history'][0]['assignment']['tap']=='operator-reviewed capture tap'
    assert r['patches'][0]['tap']=='Rechecked direct-out tap'


def test_pa_checks_nominal_load_and_powered_signal_path_without_invented_knob():
    speaker=device('cab','main_speaker',specs={'powered':False,'nominal_ohms':8,'continuous_watts':300},reviewed=True)
    amp=device('amp','power_amplifier',specs={'minimum_load_ohms':4,'rated_load_ohms':4,'continuous_watts_per_channel':800,'mode':'stereo'},reviewed=True)
    r=pa_compatibility(speaker,amp,2);assert r['facts']['nominal_parallel_load_ohms']==4 and not r['approved_for_operation'] and r['knob_percentage']is None
    assert pa_compatibility(speaker,amp,4)['status']=='blocked'
    powered=device('powered','subwoofer',specs={'powered':True},reviewed=True)
    assert pa_compatibility(powered,amp)['problems']
    assert pa_compatibility(device('unknown','main_speaker'))['status']=='review_required'


def test_resume_revision_gates_and_handoff_stop_are_persistent(tmp_path):
    store=WorkspaceStore(tmp_path);s,state,clock=setup(store);inventory(s)
    cmd(s,'qualify',operator_confirmed=True);cmd(s,'review',outcome='operator_reviewed',note='Operator checked demo setup');cmd(s,'advance')
    cmd(s,'gain',capture_channel=1,performance_confirmed=True)
    assert s.read()['stage']==1;store.close()
    store=WorkspaceStore(tmp_path);s,_,_=setup(store);assert s.read()['stage']==1 and s.read()['needs_reverification']
    with pytest.raises(ValueError,match='Requalify'):cmd(s,'advance')
    cmd(s,'qualify',operator_confirmed=True)
    for _ in range(5):
        cmd(s,'review',outcome='deferred',note='Explicitly deferred: physical checks require on-site validation');cmd(s,'advance')
    r=cmd(s,'handoff',operator='Church sound team',note='Use the recorded unresolved items; demo only')
    assert r['stage']==6 and r['reports'][0]['automation_stopped'] and not r['reports'][0]['certified_ready']
    assert s.mixing.simulation.mixer.stopped and not s.mixing.safety.armed
    report_id=r['handoff_id'];store.close();store=WorkspaceStore(tmp_path);s,_,_=setup(store)
    assert s.read()['reports'][0]['id']==report_id
    with pytest.raises(ValueError,match='handed over'):cmd(s,'device',device=device('extra'))
    r=cmd(s,'new_soundcheck',confirmed=True);assert r['stage']==0 and len(r['devices'])==2 and len(r['reports'])==1
    store.close()


def test_failed_save_stale_edit_and_restart_do_not_overwrite_setup(monkeypatch):
    s,_,_=setup();before=s.read();b=dict(action='device',expected_revision=0,expected_instance=s.state.instance_id,device=device())
    original=s.db.save
    monkeypatch.setattr(s.db,'save',lambda *args:(_ for _ in ()).throw(sqlite3.OperationalError('disk full')))
    with pytest.raises(sqlite3.Error):s.command(b)
    assert s.db.load()['revision']==0
    monkeypatch.setattr(s.db,'save',original);s.command(b)
    with pytest.raises(ValueError,match='changed'):s.command(b)
    b.update(expected_revision=1,expected_instance='previous-instance')
    with pytest.raises(ValueError,match='restarted'):s.command(b)
    assert len(s.db.load()['devices'])==1


def test_audit_tampering_is_detected_without_replacing_data():
    s,_,_=setup();cmd(s,'device',device=device())
    s.state.store.conn.execute("UPDATE hybrid_events SET payload='tampered' WHERE seq=1");s.state.store.conn.commit()
    with pytest.raises(ValueError,match='integrity'):s.read()
    assert s.state.store.conn.execute('SELECT payload FROM hybrid_events').fetchone()[0]=='tampered'


def test_second_backend_cannot_open_same_sqlite_workspace(tmp_path):
    a=WorkspaceStore(tmp_path)
    with pytest.raises(sqlite3.OperationalError):WorkspaceStore(tmp_path)
    a.close();b=WorkspaceStore(tmp_path);b.close()


def test_gain_stage_requires_actual_performance_confirmation_labels_and_freshness():
    s,state,clock=setup();inventory(s);cmd(s,'qualify',operator_confirmed=True)
    with pytest.raises(ValueError,match='perform'):cmd(s,'gain',capture_channel=1,performance_confirmed=False)
    r=cmd(s,'gain',capture_channel=1,performance_confirmed=True);g=r['gain']['1']['assessment']
    assert g['digital_headroom_db']==pytest.approx(20,abs=.05) and g['analog_preamp_change']is None and g['digital_trim_change']is None
    clock[0]=3
    with pytest.raises(ValueError,match='Fresh'):cmd(s,'gain',capture_channel=1,performance_confirmed=True)
    clock[0]=4;state.publish(np.zeros((24000,1)),48000,labels=['Wrong input'])
    with pytest.raises(ValueError,match='label'):cmd(s,'gain',capture_channel=1,performance_confirmed=True)


def test_transfer_estimate_recovers_known_delay_gain_and_phase():
    rng=np.random.default_rng(99);r=rng.normal(0,.05,48000);m=np.concatenate((np.zeros(240),r[:-240]))*.5
    result=transfer(r,m,48000,reference_confirmed=True)
    assert result['delay_samples']==240 and result['delay_ms']==5 and result['qualified_for_relative_analysis']
    assert np.median(result['magnitude_db'])==pytest.approx(-6.02,abs=.05)
    assert np.median(abs(np.array(result['phase_after_delay_compensation_deg'])))<.1
    assert result['absolute_spl']is None and not result['automatic_adjustments']


def test_measurement_rejects_unqualified_reference_silence_clip_and_uncorrelated_noise():
    rng=np.random.default_rng(2);x=rng.normal(0,.05,48000)
    with pytest.raises(ValueError,match='Confirm'):transfer(x,x,48000)
    with pytest.raises(ValueError,match='Insufficient'):transfer(np.zeros(48000),x,48000,reference_confirmed=True)
    with pytest.raises(ValueError,match='Clipped'):transfer(x,np.ones(48000),48000,reference_confirmed=True)
    r=transfer(x,rng.normal(0,.05,48000),48000,reference_confirmed=True)
    assert not r['qualified_for_relative_analysis']


def test_launcher_reuses_only_matching_service_and_never_kills_old_build(tmp_path):
    assert existing_action(None,tmp_path,'demo_replay',build='build')=='start'
    h=dict(service='soundpilot-local',version='0.9.3',code_id='build',workspace_id=workspace_id(tmp_path),mode='demo_replay',hardware_writes_enabled=False)
    assert existing_action(h,tmp_path,'demo_replay',build='build')=='reuse'
    for changes in ({'version':'0.8.0'},{'code_id':'old'},{'workspace_id':'elsewhere'},{'mode':'live'},{'service':'unknown'}):
        with pytest.raises(RuntimeError):existing_action({**h,**changes},tmp_path,'demo_replay',build='build')


def test_readonly_mcp_and_sq5_boundaries_expose_no_control_tools():
    fixture={'status':{'source':'demo'},'setup_summary':{'stage':1}}
    tools=dispatch(dict(id=1,method='tools/list'),fixture)['result']['tools']
    assert all(t['annotations']==dict(readOnlyHint=True,destructiveHint=False,openWorldHint=False) for t in tools)
    assert dispatch(dict(id=2,method='tools/call',params={'name':'set_fader','arguments':{}}),fixture)['error']
    assert dispatch(dict(id=3,method='tools/call',params={'name':'soundpilot_status','arguments':{}}),fixture)['result']['content']
    adapter=SQ5ReadOnlyAdapter();assert adapter.observe()['observation']['commands_sent']==0
    with pytest.raises(PermissionError):adapter.write('fader',-20)
    assert not adapter.capabilities()['full_state_readback']


def test_release_verification_requires_pinned_digest_approved_channel_and_stopped_backend(tmp_path,monkeypatch):
    monkeypatch.setattr(verify_release,'probe',lambda _:None)
    (tmp_path/'app.txt').write_text('approved bytes');manifest=tmp_path/'release.json'
    data=dict(schema='soundpilot.release.v1',channel='approved_release',version='v0.9.0',commit='a'*40,files={'app.txt':hashlib.sha256(b'approved bytes').hexdigest()})
    manifest.write_text(json.dumps(data));pinned=hashlib.sha256(manifest.read_bytes()).hexdigest()
    assert verify_release.verify(tmp_path,manifest,pinned)['installed']is False
    (tmp_path/'app.txt').write_text('changed')
    with pytest.raises(ValueError,match='mismatch'):verify_release.verify(tmp_path,manifest,pinned)
    monkeypatch.setattr(verify_release,'probe',lambda _:{'service':'soundpilot-local'})
    with pytest.raises(ValueError,match='Stop'):verify_release.verify(tmp_path,manifest,pinned)


def test_setup_http_origin_token_revision_and_readonly_patch_guide():
    s,state,_=setup();server=make_server(state,port=0,ui_origins=['http://127.0.0.1:5500']);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
    try:
        with urlopen(base+'/api/setup') as r:current=json.load(r)
        with urlopen(base+'/api/simulation') as r:token=json.load(r)['csrf_token']
        body=dict(action='device',expected_revision=0,expected_instance=state.instance_id,device=device())
        with pytest.raises(HTTPError) as e:urlopen(Request(base+'/api/setup',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'}))
        assert e.value.code==403
        headers={'Content-Type':'application/json','Origin':'http://127.0.0.1:5500','X-SoundPilot-Token':token}
        with urlopen(Request(base+'/api/setup',data=json.dumps(body).encode(),headers=headers)) as r:assert json.load(r)['revision']==1
        with urlopen(base+'/api/setup/patch-guide?device_id=mic&connector=xlr_mic&input_kind=mic&di=false') as r:assert not json.load(r)['blocked']
        with urlopen(base+'/api/health') as r:assert not json.load(r)['safe_to_update']
    finally:server.shutdown();server.server_close();thread.join(timeout=2)


def test_corrupt_setup_shape_and_tampered_handoff_reports_are_preserved_and_refused():
    s,_,_=setup();cmd(s,'device',device=device())
    raw=s.db.load();raw['devices']='not a list'
    s.state.store.conn.execute("UPDATE settings SET value=? WHERE key='hybrid_setup'",(json.dumps(raw),));s.state.store.conn.commit()
    with pytest.raises(ValueError,match='Invalid'):s.read()
    assert json.loads(s.state.store.conn.execute("SELECT value FROM settings WHERE key='hybrid_setup'").fetchone()[0])['devices']=='not a list'


def test_spectral_overlap_is_a_bounded_indicator_not_a_masking_diagnosis():
    from hearing.features import describe
    t=np.arange(24000)/48000;x=.1*np.sin(2*np.pi*1000*t)
    r=describe(np.tile(x[:,None],(1,32)),48000)
    assert len(r['masking_indicators'])==20
    assert 'unconfirmed' in r['masking_indicators'][0]['interpretation']
    assert not describe(np.zeros((24000,2)),48000)['masking_indicators']


def test_handoff_report_tampering_is_detected():
    s,_,_=setup();cmd(s,'qualify',operator_confirmed=True)
    for _ in range(6):cmd(s,'review',outcome='deferred',note='Unverified test step');cmd(s,'advance')
    cmd(s,'handoff',operator='Test operator',note='No physical certification')
    row=s.state.store.conn.execute('SELECT id,report FROM hybrid_handoffs').fetchone();report=json.loads(row[1]);report['note']='Tampered'
    s.state.store.conn.execute('UPDATE hybrid_handoffs SET report=? WHERE id=?',(json.dumps(report),row[0]));s.state.store.conn.commit()
    with pytest.raises(ValueError,match='integrity'):s.read()
    assert 'Tampered' in s.state.store.conn.execute('SELECT report FROM hybrid_handoffs').fetchone()[0]


def test_gain_capture_collects_exact_performance_samples_and_persists_without_raw_audio():
    s,state,clock=setup();inventory(s);cmd(s,'qualify',operator_confirmed=True)
    r=cmd(s,'start_gain_capture',capture_channel=1,performance_confirmed=True);key=r['gain_capture']['id']
    x=.7*np.sin(2*np.pi*1000*np.arange(4800)/48000)[:,None]
    for _ in range(31):clock[0]+=.1;state.publish(x,48000,labels=['Lead test'])
    r=cmd(s,'save_gain_capture',capture_id=key);g=r['gain']['1']['assessment']
    assert g['sample_count']==144000 and g['duration_seconds']==3
    assert g['peak_dbfs']==pytest.approx(-3.098,abs=.02)
    assert g['virtual_trim_prediction']['delta_db']==-3 and not g['virtual_trim_prediction']['applied']
    assert 'frames'not in json.dumps(r['gain']) and g['analog_preamp_change']is None


def test_gain_capture_interrupts_on_drop_and_cannot_save_partial_or_changed_setup():
    s,state,clock=setup();inventory(s);cmd(s,'qualify',operator_confirmed=True)
    r=cmd(s,'start_gain_capture',capture_channel=1,performance_confirmed=True);key=r['gain_capture']['id']
    with pytest.raises(ValueError,match='Complete'):cmd(s,'save_gain_capture',capture_id=key)
    state.on_event('PortAudio status: input overflow')
    assert s.read()['gain_capture']['status']=='interrupted'
    with pytest.raises(ValueError):cmd(s,'save_gain_capture',capture_id=key)


def test_gain_capture_start_storage_failure_does_not_leave_an_active_job(monkeypatch):
    s,state,_=setup();inventory(s);cmd(s,'qualify',operator_confirmed=True)
    monkeypatch.setattr(s.db,'save',lambda *args:(_ for _ in ()).throw(sqlite3.OperationalError('disk full')))
    with pytest.raises(sqlite3.Error):cmd(s,'start_gain_capture',capture_channel=1,performance_confirmed=True)
    assert state.gain_capture.snapshot()['status']=='interrupted'


def test_demo_capture_cannot_confirm_a_physical_patch_scope():
    s,_,_=setup();cmd(s,'device',device=device());cmd(s,'device',device=device('mixer','digital_mixer',['usb_audio']))
    p=patch();p['scope']='physical_operator'
    with pytest.raises(ValueError,match='Demo'):cmd(s,'patch',patch=p)
    assert not s.db.load()['patches']


def test_running_backend_build_fingerprint_is_pinned_at_startup(monkeypatch):
    import hearing.service as service
    state=MeasurementState('demo_replay');server=make_server(state,port=0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        def health():
            with urlopen(f'http://127.0.0.1:{server.server_port}/api/health') as r:return json.load(r)
        before=health()['code_id'];monkeypatch.setattr(service,'code_id',lambda *_:'changed-on-disk')
        assert health()['code_id']==before
    finally:server.shutdown();server.server_close();thread.join(timeout=2)


def test_previous_soundcheck_gain_capture_cannot_be_reused_in_new_session():
    s,state,clock=setup();inventory(s);cmd(s,'qualify',operator_confirmed=True)
    key=cmd(s,'start_gain_capture',capture_channel=1,performance_confirmed=True)['gain_capture']['id']
    x=.1*np.sin(2*np.pi*1000*np.arange(4800)/48000)[:,None]
    for _ in range(30):clock[0]+=.1;state.publish(x,48000,labels=['Lead test'])
    for _ in range(6):cmd(s,'review',outcome='deferred',note='Test-only deferred stage');cmd(s,'advance')
    cmd(s,'handoff',operator='Test team',note='Simulated handoff');cmd(s,'new_soundcheck',confirmed=True);cmd(s,'qualify',operator_confirmed=True)
    with pytest.raises(ValueError,match='matching'):cmd(s,'save_gain_capture',capture_id=key)
    assert not s.db.load()['gain']
