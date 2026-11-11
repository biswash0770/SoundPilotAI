import json
import subprocess
import sys
import wave
from pathlib import Path
import numpy as np
import pytest
from hearing.dsp import analyze


def test_independent_channel_levels():
    sr=48000
    t=np.arange(4096)/sr
    pcm=np.column_stack([0.5*np.sin(2*np.pi*1000*t), 0.1*np.sin(2*np.pi*80*t)])
    ch=analyze(pcm,sr,['Vocal','Bass'])
    assert [c.label for c in ch]==['Vocal','Bass']
    assert ch[0].peak_dbfs == pytest.approx(-6.02,abs=.1)
    assert ch[1].peak_dbfs == pytest.approx(-20,abs=.1)
    assert ch[0].mid_hz_ratio > .9
    assert ch[1].low_hz_ratio > .9


def test_silence_is_not_clipping():
    c=analyze(np.zeros((1024,2)),48000)
    assert all(x.peak_dbfs == -120 and x.near_full_scale_samples == 0 for x in c)


def test_near_full_scale_not_claimed_as_proven_clipping():
    x=np.zeros((512,1));x[:15,0]=1
    c=analyze(x,48000)[0]
    assert c.status=='NEAR_FULL_SCALE' and c.near_full_scale_samples==15


def test_invalid_inputs_rejected():
    with pytest.raises(ValueError): analyze(np.zeros((0,2)),48000)
    with pytest.raises(ValueError): analyze(np.array([[float('nan')]]),48000)


def test_offline_wav_cli(tmp_path):
    sr=48000; n=4096
    t=np.arange(n)/sr
    data=np.column_stack([.25*np.sin(2*np.pi*440*t), .5*np.sin(2*np.pi*80*t)])
    with wave.open(str(tmp_path/'test.wav'),'wb') as f:
        f.setnchannels(2);f.setsampwidth(2);f.setframerate(sr)
        f.writeframes((data*32767).astype('<i2').tobytes())
    p=subprocess.run([sys.executable,'-m','hearing','--wav',str(tmp_path/'test.wav'),'--labels','Vocal,Bass'],capture_output=True,text=True)
    assert p.returncode==0,p.stderr
    data=json.loads(p.stdout.strip().splitlines()[0]);assert len(data['channels'])==2
    assert data['channels'][1]['label']=='Bass'
