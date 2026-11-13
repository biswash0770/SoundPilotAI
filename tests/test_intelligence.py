import json
import math
import subprocess
import sys
import threading
from urllib.request import urlopen
import numpy as np
import pytest

from hearing.fixtures import signals, write_fixtures
from hearing.intelligence import DiagnosticEngine, validate_profiles, load_profiles, PROFILES
from hearing.service import MeasurementState, make_server


@pytest.fixture(scope='module')
def recordings(): return signals()


def run_audio(audio, *, profile='unknown', block=4096):
    e=DiagnosticEngine({'schema':'soundpilot.hearing.profiles.v1','channels':{'1':profile}})
    reports=[]
    if audio.ndim==1:audio=audio[:,None]
    for i in range(0,len(audio),block):
        reports.append(e.process(audio[i:i+block],48000,now=i/48000))
    return reports


def findings(reports, code=None):
    return [a for r in reports for a in r['alerts'] if code is None or a['code']==code]


@pytest.mark.parametrize('name,code',[
    ('clipped','CLIPPING_PATTERN'),('hum50','HUM_PATTERN'),('hum60','HUM_PATTERN'),
    ('noise','NOISE_LIKE'),('feedback_like','POSSIBLE_FEEDBACK'),
    ('low_band','LOW_FREQUENCY_DOMINANCE'),('harsh_band','POSSIBLE_HARSHNESS'),('silence','NO_SIGNAL'),
])
def test_known_synthetic_patterns_are_reported(recordings,name,code):
    assert findings(run_audio(recordings[name]),code)


@pytest.mark.parametrize('source',list(PROFILES))
def test_clean_control_has_no_warning_or_critical_diagnosis(recordings,source):
    alerts=findings(run_audio(recordings['clean'],profile=source))
    assert all(a['severity']=='info' for a in alerts)
    assert not any(a['code']=='POSSIBLE_FEEDBACK' for a in alerts)


@pytest.mark.parametrize('frames,rate',[
    (np.zeros((0,1)),48000),(np.zeros(1024),48000),(np.zeros((128,0)),48000),
    (np.zeros((128,33)),48000),(np.array([[float('nan')]]),48000),(np.zeros((128,1)),0),
])
def test_invalid_diagnostic_inputs_rejected(frames,rate):
    with pytest.raises(ValueError):DiagnosticEngine().process(frames,rate)


@pytest.mark.parametrize('name,hz',[('hum50',50),('hum60',60)])
def test_hum_evidence_reports_mains_candidate_without_confirming_cause(recordings,name,hz):
    alert=findings(run_audio(recordings[name]),'HUM_PATTERN')[-1]
    values={e['metric']:e['value'] for e in alert['evidence']}
    assert values['fundamental_hz']==hz and values['harmonic_energy_ratio']>.3
    assert alert['confidence']['cause']=='unconfirmed'
    assert 'does not prove' in alert['possible_cause']


def test_high_harmonic_without_fundamental_is_not_electrical_hum():
    t=np.arange(48000)/48000
    assert not findings(run_audio(.2*np.sin(2*np.pi*200*t)),'HUM_PATTERN')


def test_sustained_note_is_not_confirmed_feedback_or_harshness():
    t=np.arange(48000*3)/48000
    reports=run_audio(.2*np.sin(2*np.pi*3000*t))
    assert findings(reports,'SUSTAINED_TONE')
    assert not findings(reports,'POSSIBLE_FEEDBACK')
    assert not findings(reports,'POSSIBLE_HARSHNESS')


def test_rising_tone_has_explicit_unconfirmed_feedback_evidence(recordings):
    alert=findings(run_audio(recordings['feedback_like']),'POSSIBLE_FEEDBACK')[-1]
    ev={e['metric']:e['value'] for e in alert['evidence']}
    assert ev['held_seconds']>=2 and ev['rise_db']>=6
    assert alert['finding_type']=='possible_cause'
    assert alert['confidence']['probability'] is None
    assert alert['automatic_action']=='none' and 'musical' in alert['possible_cause']


def test_manual_bass_profile_changes_rule_not_instrument_identity(recordings):
    assert findings(run_audio(recordings['low_band'],profile='vocals'),'LOW_FREQUENCY_DOMINANCE')
    reports=run_audio(recordings['low_band'],profile='bass')
    assert not findings(reports,'LOW_FREQUENCY_DOMINANCE')
    assert reports[-1]['channels'][0]['source_assignment']=='operator'
    unknown=DiagnosticEngine().process(recordings['low_band'][:4096,None],48000,['Bass guitar'])
    assert unknown['channels'][0]['source_profile']=='unknown'
    assert not unknown['instrument_recognition']


def test_percussion_profile_marks_noise_like_evidence_informational(recordings):
    a=findings(run_audio(recordings['noise'],profile='drums'),'NOISE_LIKE')[-1]
    assert a['severity']=='info' and 'percussion' in a['possible_cause']


def test_silence_gap_rate_and_channel_changes_reset_tonal_history():
    e=DiagnosticEngine();t=np.arange(4096)/48000;frame=.1*np.sin(2*np.pi*1000*t)[:,None]
    report=None
    for i in range(25):report=e.process(frame,48000,now=i*4096/48000)
    assert any(a['code']=='SUSTAINED_TONE' for a in report['alerts'])
    report=e.process(np.zeros_like(frame),48000,now=25*4096/48000)
    assert not any(a['code']=='SUSTAINED_TONE' for a in report['alerts'])
    report=e.process(frame,48000,now=50)
    assert report['warmup_seconds']>0 and not findings([report],'SUSTAINED_TONE')
    report=e.process(frame,96000,now=50.05)
    assert report['warmup_seconds']>0
    report=e.process(np.zeros((4096,2)),96000,now=50.1)
    assert len(report['channels'])==2 and not e.tones


def test_capture_warning_clears_diagnostic_continuity():
    clock=[0.];state=MeasurementState('live',clock=lambda:clock[0])
    t=np.arange(4096)/48000;frame=.1*np.sin(2*np.pi*1000*t)[:,None]
    for _ in range(25):state.publish(frame,48000);clock[0]+=4096/48000
    assert state.intelligence.tones
    state.on_event('PortAudio status: input overflow')
    assert not state.intelligence.tones
    state.publish(frame,48000)
    assert state.snapshot()['measurement']['intelligence']['warmup_seconds']>0


def test_all_alerts_have_numeric_evidence_range_severity_and_safe_explanations(recordings):
    for name in recordings:
        for alert in findings(run_audio(recordings[name])):
            assert alert['channel']==1 and alert['evidence'] and alert['troubleshooting']
            assert alert['severity'] in ('info','warning','critical')
            assert all(math.isfinite(e['value']) and e['unit'] for e in alert['evidence'])
            assert 0<=alert['frequency_range_hz'][0]<=alert['frequency_range_hz'][1]<=24000
            assert alert['confidence']['cause']=='unconfirmed'
            assert alert['automatic_action']=='none'
            json.dumps(alert,allow_nan=False)


def test_32_channels_are_independent_and_memory_is_bounded():
    e=DiagnosticEngine();t=np.arange(4096)/48000
    frame=np.tile((.1*np.sin(2*np.pi*343*t))[:,None],(1,32))
    frame[:,1]=np.clip(1.5*np.sin(2*np.pi*997*t),-1,1)
    frame[:,2]=0
    for i in range(20):r=e.process(frame,48000,now=i*4096/48000)
    assert {a['channel'] for a in r['alerts'] if a['code']=='CLIPPING_PATTERN'}=={2}
    assert {a['channel'] for a in r['alerts'] if a['code']=='NO_SIGNAL'}=={3}
    assert e.buffer.shape==(24000,32)
    assert len({a['id'] for a in r['alerts']})==len(r['alerts'])


def test_fft_band_dbfs_and_dc_rejection():
    t=np.arange(24000)/48000
    f=DiagnosticEngine._spectral(.2*np.sin(2*np.pi*80*t),48000)
    assert f['low_dbfs']==pytest.approx(20*np.log10(.2/np.sqrt(2)),abs=.1)
    reports=run_audio(np.full(48000,.1))
    assert not findings(reports,'NOISE_LIKE') and not findings(reports,'POSSIBLE_FEEDBACK')
    assert findings(reports,'DC_OFFSET')


def test_single_impulse_is_not_broadband_noise_fault():
    x=np.zeros(48000);x[30000]=.8
    assert not findings(run_audio(x),'NOISE_LIKE')


@pytest.mark.parametrize('obj',[
    {'schema':'bad'}, {'schema':'soundpilot.hearing.profiles.v1','channels':{'1':'recognized_vocals'}},
    {'schema':'soundpilot.hearing.profiles.v1','channels':{'33':'bass'}},
    {'schema':'soundpilot.hearing.profiles.v1','context':{'hardware_writes':True}},
    {'schema':'soundpilot.hearing.profiles.v1','context':{'musician_preferences':[]}},
])
def test_invalid_source_configuration_rejected(obj):
    with pytest.raises(ValueError):validate_profiles(obj)


def test_future_context_is_preserved_without_enabling_actions():
    config={'schema':'soundpilot.hearing.profiles.v1','channels':{'1':'speech'},
            'context':{'genre':'Speech','musician_preferences':{'speaker':'clear voice'}}}
    e=DiagnosticEngine(config);r=e.process(np.zeros((1024,1)),48000)
    assert r['context']==config['context'] and not r['hardware_actions_enabled']
    assert not r['instrument_recognition']


def test_synthetic_recordings_offline_cli_and_profile_file(tmp_path):
    files=write_fixtures(tmp_path/'recordings');assert len(files)==9
    with pytest.raises(FileExistsError):write_fixtures(tmp_path/'recordings')
    path=tmp_path/'profiles.json';path.write_text(json.dumps({'schema':'soundpilot.hearing.profiles.v1','channels':{'1':'keyboard'}}))
    assert load_profiles(path)['channels']['1']=='keyboard'
    output=tmp_path/'report.jsonl'
    p=subprocess.run([sys.executable,'-m','hearing','--wav',str(tmp_path/'recordings/feedback_like.wav'),
                      '--intelligence','--source-profiles',str(path),'--output',str(output)],capture_output=True,text=True)
    assert p.returncode==0,p.stderr
    reports=[json.loads(line) for line in output.read_text().splitlines()]
    assert all(r['sample_rate_hz']==48000 and r['mixer_control']=='disabled' for r in reports)
    assert any(a['code']=='POSSIBLE_FEEDBACK' for r in reports for a in r['diagnostics'])


def test_live_api_exposes_evidence_without_hardware_actions(recordings):
    clock=[0.];state=MeasurementState('live',clock=lambda:clock[0])
    x=recordings['hum60']
    for i in range(0,48000,4096):
        clock[0]=i/48000;state.publish(x[i:i+4096,None],48000)
    server=make_server(state,port=0)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with urlopen(f'http://127.0.0.1:{server.server_port}/api/state') as response:r=json.load(response)
        assert r['version']=='0.9.0' and not r['stale']
        assert r['mixer_control']=='disabled' and r['measurement']['intelligence']['engine_version']=='0.7.0'
        assert any(a['code']=='HUM_PATTERN' and a['evidence'] for a in r['measurement']['diagnostics'])
        with urlopen(f'http://127.0.0.1:{server.server_port}/diagnostic-view.js') as response:assert response.status==200
    finally:server.shutdown();server.server_close();thread.join(timeout=2)
