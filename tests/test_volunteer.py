import json
import pytest
from test_hybrid import setup,cmd,inventory,device
from hybrid.volunteer import summary


def test_named_church_plan_restore_backs_up_progress_resets_qualification_and_stops_ai():
    s,_,_=setup();inventory(s);cmd(s,'qualify',operator_confirmed=True)
    cmd(s,'save_church_config',name='Sunday band');saved=s.read()['church_configs'][0]['id']
    cmd(s,'gain',capture_channel=1,performance_confirmed=True);cmd(s,'device',device=device('extra'))
    old_session=s.db.load()['session_id'];r=cmd(s,'load_church_config',config_id=saved,confirmed=True)
    assert len(r['devices'])==2 and r['session_id']!=old_session and r['needs_reverification'] and not r['gain']
    assert s.mixing.simulation.mixer.stopped
    backup=next(c for c in r['church_configs'] if c['name'].startswith('Before church'))
    assert len(s.db.config(backup['id'])['devices'])==3 and s.db.config(backup['id'])['gain']


def test_named_plan_is_immutable_tamper_evident_and_requires_confirmation():
    s,_,_=setup();inventory(s);r=cmd(s,'save_church_config',name='My church');key=r['church_configs'][0]['id']
    with pytest.raises(ValueError,match='Confirm'):cmd(s,'load_church_config',config_id=key,confirmed=False)
    s.state.store.conn.execute("UPDATE hybrid_church_configs SET payload='{}' WHERE id=?",(key,));s.state.store.conn.commit()
    with pytest.raises(ValueError,match='integrity'):s.read()
    assert s.state.store.conn.execute('SELECT payload FROM hybrid_church_configs').fetchone()[0]=='{}'


def test_loading_plan_does_not_replace_an_active_measurement_soundcheck():
    s,state,_=setup();inventory(s);key=cmd(s,'save_church_config',name='Plan')['church_configs'][0]['id']
    state.soundcheck_command(dict(action='start',name='Active recording summary',expected_profile_revision=0,expected_instance=state.instance_id))
    with pytest.raises(ValueError,match='active measurement'):cmd(s,'load_church_config',config_id=key,confirmed=True)
    assert state.workspace.active


def test_volunteer_channel_evidence_separates_matching_labels_stale_data_and_actual_wiring():
    s,state,clock=setup();inventory(s);r=s.read()['volunteer'];assert r['channel_checks'][0]['status']=='signal_present' and not r['channel_checks'][0]['physical_wiring_verified']
    clock[0]+=3;assert s.read()['volunteer']['channel_checks'][0]['status']=='historical'
    assert 'qualify' in s.read()['volunteer']['next_step']


def test_pa_chain_references_must_match_saved_equipment_categories():
    s,_,_=setup();inventory(s)
    cmd(s,'device',device=device('mains','main_speaker',specs={'powered':True}));cmd(s,'pa',speaker_id='mains',amplifier_id='',parallel_count=1)
    with pytest.raises(ValueError,match='subwoofer'):cmd(s,'pa_system',subwoofer_id='mic',processor_id='',manufacturer_preset='',alignment_notes='Unknown')
    cmd(s,'device',device=device('sub','subwoofer',specs={'powered':True}));cmd(s,'device',device=device('processor','speaker_processor'))
    r=cmd(s,'pa_system',subwoofer_id='sub',processor_id='processor',manufacturer_preset='Operator-entered manufacturer reference',alignment_notes='No qualified room alignment yet')
    assert not r['pa_review']['result']['approved_for_operation'] and r['pa_review']['system']['verification']=='operator_notes_not_system_approval'
