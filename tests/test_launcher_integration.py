import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import pytest
from launcher import probe,workspace_id
ROOT=Path(__file__).resolve().parents[1]

@pytest.mark.skipif(os.name=='nt',reason='Native Windows console lifecycle requires Windows smoke validation; portable launcher policies are covered separately')
def test_launcher_starts_once_reuses_backend_and_leaves_data_on_clean_stop(tmp_path):
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    cmd=[sys.executable,'launcher.py','--demo','--no-browser','--state-dir',str(tmp_path),'--port',str(port)]
    process=subprocess.Popen(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        health=None
        for _ in range(100):
            health=probe(port)
            if health and health.get('service')=='soundpilot-local':break
            assert process.poll()is None
            time.sleep(.05)
        assert health and health['version']=='0.9.1' and health['workspace_id']==workspace_id(tmp_path)
        pid=health['pid'];second=subprocess.run(cmd,cwd=ROOT,capture_output=True,timeout=8)
        assert second.returncode==0,second.stderr
        assert b'existing SoundPilot backend' in second.stdout
        assert probe(port)['pid']==pid
    finally:
        process.send_signal(signal.SIGINT);process.communicate(timeout=8)
    assert process.returncode==0 and (tmp_path/'workspace.sqlite3').exists()
    from hearing.workspace import WorkspaceStore
    store=WorkspaceStore(tmp_path);store.close()


def test_offline_transfer_and_mcp_cli_smoke_without_network_or_playback(tmp_path):
    import wave
    import numpy as np
    rng=np.random.default_rng(111);reference=rng.normal(0,.03,48000);measurement=np.concatenate((np.zeros(96),reference[:-96]))*.5
    audio=tmp_path/'synchronous.wav';output=tmp_path/'relative.json'
    with wave.open(str(audio),'wb') as f:f.setnchannels(2);f.setsampwidth(2);f.setframerate(48000);f.writeframes((np.column_stack((reference,measurement))*32767).astype('<i2').tobytes())
    command=[sys.executable,'-m','hybrid.measure','--wav',str(audio),'--reference-confirmed','--output',str(output)]
    result=subprocess.run(command,cwd=ROOT,capture_output=True,timeout=10);assert result.returncode==0,result.stderr
    report=json.loads(output.read_text());assert report['delay_samples']==96 and report['qualified_for_relative_analysis']
    before=output.read_bytes();assert subprocess.run(command,cwd=ROOT,capture_output=True,timeout=10).returncode!=0 and output.read_bytes()==before
    lines=[dict(jsonrpc='2.0',id=1,method='initialize',params={}),dict(jsonrpc='2.0',id=2,method='tools/list'),dict(jsonrpc='2.0',id=3,method='tools/call',params={'name':'set_fader','arguments':{}})]
    result=subprocess.run([sys.executable,'-m','integrations.mcp_readonly'],cwd=ROOT,input='\n'.join(json.dumps(x) for x in lines)+'\n',text=True,capture_output=True,timeout=10)
    assert result.returncode==0,result.stderr
    messages=[json.loads(x) for x in result.stdout.splitlines()]
    assert messages[0]['result']['serverInfo']['version']=='0.9.0'
    assert all(t['annotations']['readOnlyHint'] for t in messages[1]['result']['tools']) and messages[2]['error']
