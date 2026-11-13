import hashlib
import json
from pathlib import Path
import signal
import os
import socket
import subprocess
import sys
import time
from urllib.request import urlopen,Request
import wave
import numpy as np
from mixing.session import synthetic

ROOT=Path(__file__).resolve().parents[1]


def test_existing_vscode_updater_and_original_tools_are_byte_preserved():
    hashes={'.vscode/tasks.json':'6ed2adff4a31a219e0fdbc74da6fc8bc9c769641','scripts/update-local.ps1':'95d5629abc7c56d72200f7c8189d8257df4d58c4','docs/VS_CODE_AUTO_UPDATE.md':'64c783d620341243f96dee7706ec6fa49eaa6edf','original-tools.html':'d368d6591b6fe07f14cdbbb7e1c6e8f2748ee556'}
    for path,expected in hashes.items():
        b=(ROOT/path).read_bytes();assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==expected


def test_offline_wav_cli_runs_virtual_trial_and_refuses_overwrite(tmp_path):
    frames,rate=synthetic('bass_heavy');wav=tmp_path/'source.wav';output=tmp_path/'trial.json'
    with wave.open(str(wav),'wb') as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(rate);f.writeframes((frames[:,0]*32767).astype('<i2').tobytes())
    cmd=[sys.executable,'-m','mixing','--wav',str(wav),'--source-profile','vocals','--authorize-virtual','--output',str(output)]
    r=subprocess.run(cmd,cwd=ROOT,capture_output=True,timeout=15);assert r.returncode==0,r.stderr
    result=json.loads(output.read_text());assert result['last_result']['status']=='accepted_virtual'
    before=output.read_bytes();r=subprocess.run(cmd,cwd=ROOT,capture_output=True,timeout=15)
    assert r.returncode!=0 and output.read_bytes()==before


def test_actual_demo_service_starts_with_original_command_and_serves_v08(tmp_path):
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    origin='http://127.0.0.1:5500';base=f'http://127.0.0.1:{port}'
    process=subprocess.Popen([sys.executable,'-m','hearing.service','--demo','--port',str(port),'--state-dir',str(tmp_path),'--ui-origin',origin],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    def get(path):
        with urlopen(base+path,timeout=2) as r:return json.load(r)
    try:
        state=None
        for _ in range(100):
            try:
                state=get('/api/state')
                if not state['stale']:break
            except OSError:pass
            time.sleep(.05)
        assert state and state['version']=='0.8.0' and not state['stale']
        assert state['measurement']['audio_features']['schema']=='soundpilot.features.v1'
        for resource in ['/app.html','/mixing-view.js','/connection.js']:
            with urlopen(base+resource) as r:assert r.status==200 and len(r.read())>100
        token=get('/api/simulation')['csrf_token'];headers={'Origin':origin,'Content-Type':'application/json','X-SoundPilot-Token':token}
        def post(b):
            with urlopen(Request(base+'/api/mixing',data=json.dumps(b).encode(),headers=headers)) as r:return json.load(r)
        r=post(dict(action='preview',source='synthetic:harsh'));post(dict(action='verify_mapping',preview_id=r['preview']['id'],authorized=True));post(dict(action='arm',authorized=True))
        assert post(dict(action='cycle'))['last_result']['status']=='accepted_virtual'
        assert post(dict(action='stop'))['status']=='stopped'
    finally:
        if os.name=='nt':process.terminate()
        else:process.send_signal(signal.SIGINT)
        process.communicate(timeout=5)
    if os.name!='nt':assert process.returncode==0
