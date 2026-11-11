import pytest
from hearing.sq5 import template
from control import VirtualSQ5, CommandError

def verified():
    p=template();p['patch'][0].update(source='Local In 1',tap='post_preamp_tie_line',label='Lead Vocal',verified=True)
    p['verification']='partial'
    return p

def test_unverified_blocked():
    s=VirtualSQ5(template());s.arm(authorized=True)
    with pytest.raises(CommandError,match='unverified'):s.plan_fader_delta(1,-1,expected_revision=0)

def test_disarmed_and_authorization():
    s=VirtualSQ5(verified())
    with pytest.raises(CommandError):s.arm(authorized=False)
    with pytest.raises(CommandError):s.plan_fader_delta(1,-1,expected_revision=0)

def test_verified_change_snapshot_rollback():
    s=VirtualSQ5(verified());s.arm(authorized=True); snap=s.snapshot()
    p=s.plan_fader_delta(1,-2,expected_revision=0)
    assert s.apply(p,confirm=True)['fader_db']==-22
    with pytest.raises(CommandError,match='Stale'):s.apply(p,confirm=True)
    s.restore(snap,confirm=True)
    assert s.read_channel(1)['fader_db']==-20
    assert s.revision==2

def test_limits_and_invalid_values():
    s=VirtualSQ5(verified());s.arm(authorized=True)
    for value in (4,-4,float('nan'),float('inf'),True):
        with pytest.raises(CommandError):s.plan_fader_delta(1,value,expected_revision=0)
    with pytest.raises(CommandError):s.plan_fader_delta(2,1,expected_revision=0)
    with pytest.raises(CommandError):s.plan_fader_delta(1,1,expected_revision=500)

def test_plan_tamper_and_confirmation():
    s=VirtualSQ5(verified());s.arm(authorized=True)
    plan=s.plan_fader_delta(1,1,expected_revision=0)
    with pytest.raises(CommandError):s.apply(plan,confirm=False)
    plan['to_db']=0
    with pytest.raises(CommandError,match='mismatch'):s.apply(plan,confirm=True)
    assert s.read_channel(1)['fader_db']==-20

def test_stop_blocks_restore():
    s=VirtualSQ5(verified());s.arm(authorized=True);snap=s.snapshot();s.stop()
    with pytest.raises(CommandError):s.restore(snap,confirm=True)
