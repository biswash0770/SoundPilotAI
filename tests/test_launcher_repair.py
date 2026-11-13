import json
import os
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import socket
import sqlite3
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request,urlopen
import pytest
import launcher
from launcher import LocalApplication,Probe,local_json,inspect_backend,workspace_id,VERSION
from hearing.workspace import WorkspaceStore
from hearing.service import MeasurementState,make_server
import update_check


def free_port():
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]

def health(app,**changes):return dict(service='soundpilot-local',version=VERSION,code_id=app.build,workspace_id=workspace_id(app.directory),instance_id='a'*32,pid=123,mode='demo_replay',capture_status='running',hardware_writes_enabled=False,**changes)

class FakeServer:
    def __init__(self,reply):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                code,body,ctype=reply(self.path);self.send_response(code);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)));self.end_headers()
                try:self.wfile.write(body)
                except OSError:pass
            def log_message(self,*_):pass
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
    def __enter__(self):self.thread.start();return self.server.server_port
    def __exit__(self,*_):self.server.shutdown();self.server.server_close();self.thread.join(timeout=2)


def test_direct_loopback_health_ignores_bad_proxy_environment(tmp_path,monkeypatch):
    app=LocalApplication(directory=tmp_path);h=health(app)
    monkeypatch.setenv('HTTP_PROXY','http://127.0.0.1:1');monkeypatch.setenv('http_proxy','http://127.0.0.1:1');monkeypatch.setenv('NO_PROXY','');monkeypatch.setenv('no_proxy','')
    import urllib.request
    monkeypatch.setattr(urllib.request,'urlopen',lambda *a,**k:(_ for _ in ()).throw(AssertionError('Proxy-aware transport must not be used')))
    with FakeServer(lambda _: (200,json.dumps(h).encode(),'application/json')) as port:
        assert inspect_backend(port).status=='ready' and local_json(port,'/api/health')['instance_id']==h['instance_id']


def test_occupied_starting_port_retries_and_reuses_without_spawning(tmp_path,monkeypatch):
    app=LocalApplication(directory=tmp_path);calls=[];h=health(app)
    def respond(path):
        calls.append(path)
        return (503,b'booting','text/plain') if len(calls)<3 else (200,json.dumps(h).encode(),'application/json')
    monkeypatch.setattr(launcher.subprocess,'Popen',lambda *a,**k:(_ for _ in ()).throw(AssertionError('Must reuse, not spawn')))
    with FakeServer(respond) as port:
        app.port=port;assert app.start(open_browser=False,timeout=3)['instance_id']==h['instance_id']
        assert len(calls)>=3 and app.process is None and app.status=='running'

@pytest.mark.parametrize('code,body,ctype',[(403,b'Local access only','text/plain'),(200,b'not-json','application/json'),(302,b'redirect','text/html'),(200,b'[]','application/json')])
def test_bad_health_response_is_not_misreported_as_a_verified_old_version(code,body,ctype):
    with FakeServer(lambda _: (code,body,ctype)) as port:
        result=inspect_backend(port)
        assert result.status=='unresponsive' and result.detail
        assert not result.health


def test_oversized_health_and_wrong_target_paths_fail_closed():
    with FakeServer(lambda _: (200,b'x'*10001,'application/json')) as port:
        assert '10 KB' in inspect_backend(port).detail
        with pytest.raises(ValueError):local_json(port,'http://attacker.example/api/health')


def test_verified_old_version_and_different_database_produce_specific_errors(tmp_path):
    app=LocalApplication(directory=tmp_path);h=health(app);h['version']='0.9.0'
    with pytest.raises(RuntimeError,match='Found SoundPilot 0.9.0'):launcher.existing_action(h,tmp_path,'demo_replay',app.build)
    h=health(app);h['workspace_id']='b'*64
    with pytest.raises(RuntimeError,match='different SoundPilot database'):launcher.existing_action(h,tmp_path,'demo_replay',app.build)


def test_failed_probe_keeps_occupied_process_and_writes_diagnostics(tmp_path,monkeypatch):
    app=LocalApplication(directory=tmp_path)
    monkeypatch.setattr(launcher,'inspect_backend',lambda *_:Probe('unresponsive',detail='HTTP 403: rejected'))
    monkeypatch.setattr(launcher.subprocess,'Popen',lambda *a,**k:(_ for _ in ()).throw(AssertionError('Never spawn on occupied/unverified port')))
    with pytest.raises(RuntimeError,match='HTTP 403'):app.start(False,timeout=0)
    info=json.loads((tmp_path/'launcher-diagnostics.json').read_text());assert info['detail']=='HTTP 403: rejected' and app.process is None


def test_changed_instance_prevents_shutdown_without_any_request(tmp_path,monkeypatch):
    app=LocalApplication(directory=tmp_path);app.health=health(app);new={**app.health,'instance_id':'b'*32}
    monkeypatch.setattr(launcher,'inspect_backend',lambda *_:Probe('ready',new))
    monkeypatch.setattr(launcher,'local_json',lambda *a,**k:(_ for _ in ()).throw(AssertionError('No shutdown or token request on changed identity')))
    with pytest.raises(RuntimeError,match='identity changed'):app.stop(confirmed=True)


def test_shutdown_of_failed_capture_is_allowed_only_after_identity_and_confirmation(tmp_path,monkeypatch):
    app=LocalApplication(directory=tmp_path);h=health(app);h['capture_status']='error';app.health=h;calls=[];responses=[Probe('ready',h),Probe('vacant')]
    monkeypatch.setattr(launcher,'inspect_backend',lambda *_:responses.pop(0))
    def request(port,path,body=None,token=None,**kwargs):
        calls.append((path,body,token));return {'csrf_token':'authorized-token','instance_id':h['instance_id']} if body is None else {'stopping':True}
    monkeypatch.setattr(launcher,'local_json',request)
    with pytest.raises(RuntimeError,match='Confirm'):app.stop(False)
    app.stop(True);assert app.status=='stopped' and calls[-1][1]['expected_instance']==h['instance_id'] and calls[-1][2]=='authorized-token'


def test_actual_concurrent_launches_share_one_engine_and_graceful_shutdown_preserves_db(tmp_path):
    seed=WorkspaceStore(tmp_path);seed.close()
    # Close the real owner before launching; do not leave a connection from the setup helper.
    first=LocalApplication(free_port(),tmp_path);second=LocalApplication(first.port,tmp_path)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda app:app.start(False,timeout=10),(first,second)))
        assert results[0]['instance_id']==results[1]['instance_id']
        assert sum(app.process is not None for app in (first,second))==1
        reused=first if first.process is None else second;owned=second if first.process is None else first
        reused.stop(True);owned.process.wait(timeout=5)
        assert owned.process.returncode==0
        store=WorkspaceStore(tmp_path);store.close()
    finally:
        for app in (first,second):
            if app.process and app.process.poll()is None:
                try:app.stop(True)
                except Exception:app.process.terminate();app.process.wait(timeout=5)


def test_actual_database_lock_failure_is_reported_and_existing_owner_survives(tmp_path):
    store=WorkspaceStore(tmp_path);app=LocalApplication(free_port(),tmp_path)
    try:
        with pytest.raises(RuntimeError,match='could not start'):app.start(False,timeout=8)
        assert app.log_path.exists() and 'locked' in app.log_path.read_text().lower()
        assert store.conn.execute('PRAGMA application_id').fetchone()[0]==store.APP_ID
    finally:store.close()


def test_shutdown_http_requires_origin_token_current_instance_and_explicit_confirmation():
    state=MeasurementState('demo_replay');server=make_server(state,port=0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
    def post(body,headers):
        with urlopen(Request(base+'/api/lifecycle',data=json.dumps(body).encode(),headers=headers)) as r:return json.load(r)
    try:
        with urlopen(base+'/api/simulation') as r:token=json.load(r)['csrf_token']
        body=dict(action='shutdown',expected_instance=state.instance_id,confirm=True)
        with pytest.raises(HTTPError) as e:post(body,{'Content-Type':'application/json'})
        assert e.value.code==403
        headers={'Content-Type':'application/json','Origin':base,'X-SoundPilot-Token':token}
        for changed in ({'expected_instance':'previous'},{'confirm':False}):
            with pytest.raises(HTTPError) as e:post({**body,**changed},headers)
            assert e.value.code==400
        assert post(body,headers)['stopping']
        thread.join(timeout=3);assert not thread.is_alive()
    finally:server.shutdown();server.server_close();thread.join(timeout=2)


def test_update_check_never_fetches_or_installs_and_handles_offline(monkeypatch):
    from types import SimpleNamespace
    calls=[]
    def command(args,**kwargs):
        calls.append(args)
        value='feature/test' if 'branch'in args else 'a'*40 if 'rev-parse'in args else 'b'*40+'\trefs/heads/main'
        return SimpleNamespace(returncode=0,stdout=value,stderr='')
    monkeypatch.setattr(update_check.subprocess,'run',command)
    assert update_check.check_updates()['status']=='development'
    assert not any(any(word in c for word in ('fetch','pull','merge','checkout')) for c in calls)


def test_portable_selfcheck_explicitly_reports_platform_and_does_not_claim_windows_or_gui():
    import platform
    from selfcheck import run_selfcheck
    result=run_selfcheck();assert result['passed'] and result['backend_lifecycle_platform_tested']==platform.system()
    assert not result['native_gui_tested'] and not result['browser_tested'] and not result['physical_writes_enabled']


def test_missing_health_route_identifies_legacy_status_but_never_reuses_it(tmp_path):
    app=LocalApplication(directory=tmp_path)
    def response(path):return (404,b'Not found','text/plain') if path=='/api/health' else (200,json.dumps({'version':'0.9.0','mixer_control':'disabled'}).encode(),'application/json')
    with FakeServer(response) as port:
        app.port=port;r=inspect_backend(port)
        assert r.status=='incompatible' and r.health['version']=='0.9.0'
        with pytest.raises(RuntimeError,match='Found SoundPilot 0.9.0'):app.start(False)
        assert app.process is None


def test_browser_open_failure_keeps_successfully_started_engine_running(tmp_path,monkeypatch):
    app=LocalApplication(free_port(),tmp_path);monkeypatch.setattr(launcher.webbrowser,'open',lambda *_:False)
    try:app.start(True);assert app.status=='running' and app.process.poll()is None
    finally:
        if app.health:app.stop(True)


def test_large_simulator_audit_cannot_block_lightweight_safe_shutdown(tmp_path):
    app=LocalApplication(free_port(),tmp_path)
    try:
        app.start(False);auth=local_json(app.port,'/api/lifecycle')
        # Audit growth is realistic session state, not a reason to raise the health/body limit.
        from http.client import HTTPConnection
        for _ in range(80):
            c=HTTPConnection('127.0.0.1',app.port,timeout=3)
            try:
                c.request('POST','/api/simulation',body=json.dumps({'action':'arm','authorized':True}),headers={'Content-Type':'application/json','Origin':f'http://127.0.0.1:{app.port}','X-SoundPilot-Token':auth['csrf_token']})
                r=c.getresponse();r.read();assert r.status==200
            finally:c.close()
        with pytest.raises(ValueError,match='10 KB'):local_json(app.port,'/api/simulation')
        app.stop(True);assert app.status=='stopped'
    finally:
        if app.process and app.process.poll()is None:app.stop(True)
