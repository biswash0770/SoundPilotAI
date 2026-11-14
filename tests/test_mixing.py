import copy
import json
import threading
import wave
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import numpy as np
import pytest
from control.session import SimulationSession
from hearing.service import MeasurementState,make_server
from hearing.features import describe
from mixing.session import MixingSession,synthetic
from mixing.safety import SafetyError
from mixing.evaluation import evaluate,recording


def setup(source='bass_heavy'):
    clock=[10.];s=MixingSession(SimulationSession(),lambda:None,clock=lambda:clock[0])
    r=s.command(dict(action='preview',source='synthetic:'+source))
    s.command(dict(action='verify_mapping',preview_id=r['preview']['id'],authorized=True))
    s.command(dict(action='arm',authorized=True))
    return s,clock

@pytest.mark.parametrize('case,parameter',[('bass_heavy','eq_low_db'),('harsh','eq_high_db'),('transients','comp_threshold_db')])
def test_virtual_rules_apply_readback_and_measure_same_pcm(case,parameter):
    s,_=setup(case);r=s.command(dict(action='cycle'));result=r['last_result']
    assert result['status']=='accepted_virtual' and result['parameter']==parameter
    assert result['same_pcm'] and result['modeled_audio_only'] and not result['physical_audio_improvement']
    assert result['after'][result['objective']]<result['before'][result['objective']]
    assert r['mixer']['revision']==1 and not s.simulation.mixer._snapshots
    assert not r['hardware_writes_enabled']

@pytest.mark.parametrize('case', ['clipped','quiet','hum','held_note'])
def test_ambiguous_or_input_problems_never_generate_virtual_corrections(case):
    s,_=setup(case)
    assert not s.preview['proposals']
    with pytest.raises(SafetyError):s.command(dict(action='cycle'))
    assert s.simulation.mixer.revision==0 and not s.safety.armed

@pytest.mark.parametrize('mutation', ['gain','nan','confidence','unknown','routing','field','evidence','physical','feedback','unmapped','revision'])
def test_independent_safety_rejects_untrusted_model_recommendations(mutation):
    s,_=setup();p=copy.deepcopy(s.preview['proposals'][0]);packet=s.packet
    if mutation=='gain':p['to_value']=2
    elif mutation=='nan':p['to_value']=float('nan')
    elif mutation=='confidence':p['rule_confidence']=.2
    elif mutation=='unknown':p['source_profile']='unknown'
    elif mutation=='routing':p['parameter']='routing'
    elif mutation=='field':p['hardware_override']=True
    elif mutation=='evidence':p['evidence']['peak_dbfs']=10
    elif mutation=='physical':s.adapter.capabilities=lambda:dict(device_kind='physical',hardware_writes_enabled=True)
    elif mutation=='feedback':packet['measurement']['diagnostics'].append(dict(channel=1,code='POSSIBLE_FEEDBACK'))
    elif mutation=='unmapped':s.mapping={}
    elif mutation=='revision':s.simulation.mixer.revision+=1
    before=s.simulation.mixer.read_channel(1)
    with pytest.raises(SafetyError):s.apply(p,packet)
    assert s.simulation.mixer.read_channel(1)==before


def test_stop_override_and_conflicting_manual_edit_block_changes():
    s,_=setup();s.command(dict(action='stop'))
    with pytest.raises(SafetyError):s.command(dict(action='cycle'))
    s,_=setup();s.command(dict(action='override'))
    with pytest.raises(SafetyError):s.command(dict(action='arm',authorized=True))
    s,_=setup();old=s.preview['id'];m=s.simulation.mixer
    plan=m.plan_fader_delta(1,-1,expected_revision=0);m.apply(plan,confirm=True)
    with pytest.raises(SafetyError,match='revision'):s.command(dict(action='apply',preview_id=old))
    assert m.channels[1].fader_db==-21


def test_repeated_evidence_cooldown_and_budget_cannot_be_reset_by_rearming():
    s,clock=setup();s.command(dict(action='cycle'));clock[0]+=3
    s.command(dict(action='arm',authorized=True))
    with pytest.raises(SafetyError,match='Repeated'):s.command(dict(action='cycle'))
    s,clock=setup();s.command(dict(action='cycle'));s.source='synthetic:harsh'
    r=s.command(dict(action='preview',source=s.source));s.command(dict(action='verify_mapping',preview_id=r['preview']['id'],authorized=True))
    with pytest.raises(SafetyError,match='cooldown'):s.command(dict(action='cycle'))
    s,clock=setup();s.safety.count=6
    with pytest.raises(SafetyError,match='budget'):s.command(dict(action='cycle'))

@pytest.mark.parametrize('fault',['no_effect','bad_readback','disconnect','collateral'])
def test_trial_failure_restores_snapshot_and_disarms(fault,monkeypatch):
    s,_=setup();original_write=s.adapter.write;original_process=s.adapter.process
    if fault=='no_effect':monkeypatch.setattr(s.adapter,'process',lambda frames,rate,state=None:frames*.1)
    else:
        def write(*args):
            original_write(*args)
            if fault=='bad_readback':s.simulation.mixer.channels[1].eq_low_db=0
            elif fault=='collateral':s.simulation.mixer.channels[2].fader_db=-25
            else:s.adapter.connected=False
        monkeypatch.setattr(s.adapter,'write',write)
    # A deliberately unresponsive model must still have original eligible evidence.
    if fault=='no_effect':
        s.analyze(s.packet)
    r=s.command(dict(action='cycle')) if fault!='disconnect' else None
    if fault=='disconnect':
        with pytest.raises(ConnectionError):s.command(dict(action='cycle'))
        s.adapter.connected=True;r=s.read()
    assert r['last_result']['status']=='rejected_virtual'
    assert s.simulation.mixer.channels[1].eq_low_db==0
    assert s.simulation.mixer.channels[2].fader_db==-20
    assert not s.safety.armed and s.simulation.mixer.stopped


def test_operator_snapshot_restores_all_processing_and_unique_ids():
    s,_=setup();r=s.command(dict(action='snapshot'));key=r['snapshots'][0]
    s.command(dict(action='cycle'));assert s.simulation.mixer.channels[1].eq_low_db==-2
    r=s.command(dict(action='restore',snapshot_id=key,expected_revision=1,authorized=True))
    assert r['mixer']['channels'][0]['eq_low_db']==0 and not s.safety.armed
    r=s.command(dict(action='snapshot'));assert len(set(r['snapshots']))==2


def test_backend_capture_missing_stale_config_and_mapping_changes_fail_closed():
    clock=[0.];state=MeasurementState('live',clock=lambda:clock[0])
    s=MixingSession(SimulationSession(),state.mixing_input,clock=lambda:clock[0])
    with pytest.raises(ValueError):s.command(dict(action='preview',source='backend'))
    x,rate=synthetic('bass_heavy');state.configure_profiles(dict(expected_revision=0,expected_instance=state.instance_id,config=dict(schema='soundpilot.hearing.profiles.v1',channels={'1':'vocals'})))
    clock[0]+=.5;state.publish(x,rate)
    r=s.command(dict(action='preview',source='backend'));s.command(dict(action='verify_mapping',preview_id=r['preview']['id'],authorized=True));s.command(dict(action='arm',authorized=True))
    clock[0]+=3
    with pytest.raises(SafetyError,match='Fresh|stale'):s.command(dict(action='cycle'))
    assert not s.safety.armed
    clock[0]+=.5;state.publish(x,rate,labels=['Changed physical input'])
    s.command(dict(action='arm',authorized=True))
    with pytest.raises(SafetyError,match='mapping'):s.command(dict(action='cycle'))
    assert s.simulation.mixer.revision==0


def test_band_transient_crest_and_channel_comparison_have_numeric_evidence():
    t=np.arange(24000)/48000;x=np.sin(2*np.pi*100*t)*.1;x[100]=.9
    r=describe(np.column_stack((x,x*.1)),48000)['channels']
    assert r[0]['crest_db']>20 and r[0]['bands'][1]['energy_ratio']>.9
    assert r[1]['relative_to_loudest_input_db']==pytest.approx(-20)
    assert r[0]['window_seconds']==.5 and r[0]['envelope_p95_minus_p10_db']>=0


def write_wav(path,x,rate=48000):
    with wave.open(str(path),'wb') as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(rate);f.writeframes((x[:,0]*32767).astype('<i2').tobytes())


def test_labeled_recordings_evaluation_reports_false_positives_and_false_negatives(tmp_path):
    x,rate=synthetic('held_note');write_wav(tmp_path/'tone.wav',np.tile(x,(5,1)))
    manifest={'schema':'soundpilot.diagnostic-evaluation.v1','cases':[dict(id='held',path='tone.wav',profile='vocals',origin='synthetic',expected_codes=[]),dict(id='deliberate_bad_label',path='tone.wav',profile='vocals',origin='synthetic',expected_codes=['POSSIBLE_FEEDBACK'])]}
    (tmp_path/'cases.json').write_text(json.dumps(manifest));r=evaluate(tmp_path/'cases.json')
    assert r['metrics']['SUSTAINED_TONE']['fp']==2
    assert r['metrics']['POSSIBLE_FEEDBACK']['fn']==1 and r['real_recordings']==0
    packet,observed=recording(tmp_path/'tone.wav','vocals');assert packet['frames'].shape==(24000,1) and 'POSSIBLE_FEEDBACK' not in observed


def test_http_mixing_guard_global_stop_and_manual_conflict():
    state=MeasurementState('demo_replay');server=make_server(state,port=0,ui_origins=['http://127.0.0.1:5500'])
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
    def get(path):
        with urlopen(base+path) as r:return json.load(r)
    token=get('/api/simulation')['csrf_token'];headers={'Content-Type':'application/json','Origin':'http://127.0.0.1:5500','X-SoundPilot-Token':token}
    def post(path,b,custom=None):
        with urlopen(Request(base+path,data=json.dumps(b).encode(),headers=headers if custom is None else custom)) as r:return json.load(r)
    try:
        with pytest.raises(HTTPError) as exc:post('/api/mixing',dict(action='stop'),{})
        assert exc.value.code==403
        r=post('/api/mixing',dict(action='preview',source='synthetic:bass_heavy'))
        post('/api/mixing',dict(action='verify_mapping',preview_id=r['preview']['id'],authorized=True));post('/api/mixing',dict(action='arm',authorized=True))
        assert post('/api/mixing',dict(action='cycle'))['last_result']['status']=='accepted_virtual'
        post('/api/simulation',dict(action='stop'));assert get('/api/mixing')['status']=='stopped'
        with pytest.raises(HTTPError):post('/api/mixing',dict(action='cycle'))
        assert get('/api/state')['version']=='0.9.3'
        with urlopen(Request(base+'/api/mixing',method='OPTIONS',headers={'Origin':headers['Origin'],'Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'content-type,x-soundpilot-token'})) as r:assert r.status==204
    finally:server.shutdown();server.server_close();thread.join(timeout=2)


def test_virtual_fader_attenuates_modeled_peak_without_claiming_input_repair():
    clock=[0.];x,rate=synthetic('held_note');x=x/.2*.95
    config=dict(schema='soundpilot.hearing.profiles.v1',channels={'1':'vocals'})
    from hearing.intelligence import DiagnosticEngine
    diagnostic=DiagnosticEngine(config).process(x,rate)
    packet=dict(frames=x,rate=rate,profiles=config['channels'],received_at=0.,quality_ok=True,
        measurement=dict(diagnostics=diagnostic['alerts']),identity=dict(source='test',labels=['Vocal'],profiles=config))
    s=MixingSession(SimulationSession(),lambda:packet,clock=lambda:clock[0]);s.simulation.mixer.channels[1].fader_db=0
    r=s.command(dict(action='preview',source='backend'));assert r['preview']['proposals'][0]['parameter']=='fader_db'
    s.command(dict(action='verify_mapping',preview_id=r['preview']['id'],authorized=True));s.command(dict(action='arm',authorized=True))
    r=s.command(dict(action='cycle'));assert r['last_result']['status']=='accepted_virtual'
    assert r['last_result']['after']['peak_dbfs']==pytest.approx(r['last_result']['before']['peak_dbfs']-3)


def test_short_unverified_or_malicious_recommendation_never_writes():
    s,_=setup()
    for recommendation in (None,[],{},dict(channel=999),dict(channel=True)):
        with pytest.raises(SafetyError):s.apply(recommendation,s.packet)
    assert s.simulation.mixer.revision==0


def test_reference_estimate_requires_operator_condition_and_is_never_snr():
    clock=[0.];state=MeasurementState('live',clock=lambda:clock[0]);x,rate=synthetic('held_note')
    state.publish(x,rate);assert state.snapshot()['measurement']['audio_features']['noise_floor_estimate'] is None
    state.soundcheck_command(dict(action='reference',seconds=1,confirmed_quiet=True))
    for _ in range(2):clock[0]+=.5;state.publish(x*.01,rate)
    estimate=state.snapshot()['measurement']['audio_features']['noise_floor_estimate']
    assert not estimate['independently_verified_quiet'] and estimate['method']=='operator_declared_quiet_reference'
    state.on_event('PortAudio status: input overflow');clock[0]+=.5;state.publish(x,rate)
    assert state.snapshot()['measurement']['audio_features']['noise_floor_estimate'] is None


@pytest.mark.parametrize('profile,case',[('bass','bass_heavy'),('drums','bass_heavy'),('keyboard','harsh')])
def test_expected_source_content_is_not_automatically_equalized(profile,case):
    from hearing.intelligence import DiagnosticEngine
    frames,rate=synthetic(case);config=dict(schema='soundpilot.hearing.profiles.v1',channels={'1':profile})
    d=DiagnosticEngine(config).process(frames,rate)
    packet=dict(frames=frames,rate=rate,profiles=config['channels'],quality_ok=True,received_at=0.,
        measurement=dict(diagnostics=d['alerts']),identity=dict(source='test',labels=[profile],config=config))
    session=MixingSession(SimulationSession(),lambda:packet,clock=lambda:0.)
    r=session.command(dict(action='preview',source='backend'))
    assert not r['preview']['proposals']
