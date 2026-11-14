"""Portable regressions for the two reported Windows failures and ZIP installation."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import pytest
import launcher
import selfcheck
import update_check
from launcher import LocalApplication,Probe,VERSION
from install_windows import prepare_installation


def free_port():
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]


def test_windows_redirector_is_bypassed_without_losing_venv(tmp_path,monkeypatch):
    venv=tmp_path/'environment with spaces'/'Scripts'/'python.exe';venv.parent.mkdir(parents=True);venv.touch()
    base=tmp_path/'CPython'/'python.exe';base.parent.mkdir();base.touch()
    monkeypatch.setenv('__PYVENV_LAUNCHER__','unrelated.exe')
    executable,env=launcher.backend_interpreter(windows=True,executable=venv.with_name('pythonw.exe'),base_executable=base,prefix='venv',base_prefix='base')
    assert executable==str(base) and env['__PYVENV_LAUNCHER__']==str(venv)
    # Original environment is never modified, and PATH is never used to pick Python.
    assert launcher.os.environ['__PYVENV_LAUNCHER__']=='unrelated.exe'


def test_missing_real_interpreter_fails_closed(tmp_path):
    venv=tmp_path/'python.exe';venv.touch()
    with pytest.raises(RuntimeError,match='real virtual-environment interpreter'):
        launcher.backend_interpreter(windows=True,executable=venv,base_executable=tmp_path/'missing.exe',prefix='venv',base_prefix='base')


@pytest.mark.parametrize('wrong_identity',['pid','prefix'])
def test_forged_health_identity_is_still_refused_and_only_own_popen_is_terminated(tmp_path,monkeypatch,wrong_identity):
    app=LocalApplication(free_port(),tmp_path)
    fake=SimpleNamespace(pid=4321,returncode=None)
    fake.poll=lambda:fake.returncode
    events=[]
    def terminate():events.append('owned-terminate');fake.returncode=-15
    fake.terminate=terminate;fake.wait=lambda timeout=None:fake.returncode
    h=dict(service='soundpilot-local',version=VERSION,code_id=app.build,workspace_id=launcher.workspace_id(tmp_path),mode='demo_replay',instance_id='current',pid=9999 if wrong_identity=='pid' else 4321,python_prefix=str(tmp_path/'wrong environment'),hardware_writes_enabled=False)
    probes=iter([Probe('vacant'),Probe('ready',h)])
    monkeypatch.setattr(launcher,'inspect_backend',lambda *_:next(probes))
    monkeypatch.setattr(launcher.subprocess,'Popen',lambda *a,**k:fake)
    with pytest.raises(RuntimeError,match='identity did not match|expected Python environment'):app.start(False)
    assert events==['owned-terminate'] and app.health is None
    diagnostic=json.loads((tmp_path/'launcher-diagnostics.json').read_text())
    assert diagnostic['spawned_pid']==4321 and diagnostic['observed_pid']==h['pid']
    assert 'csrf_token' not in diagnostic


def test_actual_repeated_start_reuse_stop_and_log_release(tmp_path):
    port=free_port();directory=tmp_path/'saved workspace'
    for _ in range(3):
        app=LocalApplication(port,directory);reuser=LocalApplication(port,directory)
        try:
            h=app.start(False);again=reuser.start(False)
            assert h['pid']==app.process.pid and h['instance_id']==again['instance_id'] and reuser.process is None
            # Parent never holds the child log file open after Popen returns.
            reuser.stop(True);app.process.wait(timeout=5)
            assert app.process.returncode==0 and launcher.inspect_backend(port).status=='vacant'
            renamed=app.log_path.with_suffix('.closed');app.log_path.rename(renamed);renamed.unlink()
        finally:
            if app.process and app.process.poll()is None:app.stop(True)
    assert (directory/'workspace.sqlite3').exists()


def test_selfcheck_removes_only_its_temporary_data_and_releases_logs(monkeypatch):
    created=[];original=tempfile.mkdtemp
    def create(*a,**kw):
        path=original(*a,**kw);created.append(Path(path));return path
    monkeypatch.setattr(selfcheck.tempfile,'mkdtemp',create)
    report=selfcheck.run_selfcheck()
    assert report['pid_verified'] and report['temporary_cleanup_verified'] and report['log_released']
    assert created and all(not p.exists() for p in created)


def test_cleanup_retries_transient_windows_file_lock_without_swallowing_failure(monkeypatch):
    directory=Path(tempfile.mkdtemp(prefix='soundpilot-selfcheck-'))
    original=selfcheck.shutil.rmtree;calls=[]
    def remove(path):
        calls.append(path)
        if len(calls)<3:raise PermissionError(32,'Simulated Windows file in use')
        return original(path)
    monkeypatch.setattr(selfcheck.shutil,'rmtree',remove)
    selfcheck.cleanup_temporary(directory,timeout=1)
    assert len(calls)==3 and not directory.exists()


def test_failed_check_preserves_original_error_and_retains_only_temporary_diagnostics(monkeypatch):
    created=[];original=tempfile.mkdtemp
    def create(*a,**kw):
        p=original(*a,**kw);created.append(Path(p));return p
    monkeypatch.setattr(selfcheck.tempfile,'mkdtemp',create)
    monkeypatch.setattr(selfcheck.LocalApplication,'start',lambda *a,**kw:(_ for _ in ()).throw(RuntimeError('original health identity mismatch')))
    monkeypatch.setattr(selfcheck,'cleanup_temporary',lambda *_:(_ for _ in ()).throw(AssertionError('Do not mask the original error with cleanup')))
    try:
        with pytest.raises(RuntimeError,match='original health identity mismatch') as e:selfcheck.run_selfcheck()
        assert str(created[0]) in str(e.value) and created[0].exists()
    finally:
        import shutil
        for path in created:shutil.rmtree(path)


def test_cleanup_cannot_target_persistent_database(tmp_path):
    marker=tmp_path/'workspace.sqlite3';marker.write_bytes(b'keep')
    with pytest.raises(ValueError,match='Refusing'):selfcheck.cleanup_temporary(tmp_path)
    assert marker.read_bytes()==b'keep'


def distribution(source):
    source.mkdir()
    names=['launcher.py','desktop.py','selfcheck.py','install_windows.py','distribution.json','install-manifest.json','requirements-hearing.txt']
    for name in names:(source/name).write_text('test fixture')
    (source/'install-manifest.json').write_text(json.dumps(names))
    return names


def test_permanent_install_copy_is_repeatable_and_never_overwrites_edits_or_copies_data(tmp_path):
    source=tmp_path/'download';target=tmp_path/'Programs'/'SoundPilotAI'/VERSION;names=distribution(source)
    (source/'workspace.sqlite3').write_bytes(b'private data');(source/'.venv').mkdir();(source/'.venv'/'ignored').touch()
    prepare_installation(source,target);prepare_installation(source,target)
    assert (target/'desktop.py').exists() and not (target/'workspace.sqlite3').exists() and not (target/'.venv').exists()
    (target/'desktop.py').write_text('local edit')
    with pytest.raises(ValueError,match='Nothing was overwritten'):prepare_installation(source,target)
    assert (target/'desktop.py').read_text()=='local edit' and (source/'workspace.sqlite3').read_bytes()==b'private data'


@pytest.mark.parametrize('entry',['../escape','C:/Windows/file','folder\\escape','.venv/Scripts/python.exe','data.sqlite3'])
def test_install_manifest_rejects_unsafe_or_runtime_paths(tmp_path,entry):
    source=tmp_path/'download';names=distribution(source);(source/'install-manifest.json').write_text(json.dumps(names+[entry]))
    with pytest.raises(ValueError,match='Unsafe'):prepare_installation(source,tmp_path/'app')
    assert not (tmp_path/'app').exists()


def test_zip_update_guidance_handles_no_git_without_any_network_or_install(tmp_path,monkeypatch):
    (tmp_path/'distribution.json').write_text(json.dumps(dict(schema='soundpilot.distribution.v1',version=VERSION,repository='biswash0770/SoundPilotAI',channel='development',approved_release=False)))
    monkeypatch.setattr(update_check.subprocess,'run',lambda *a,**k:(_ for _ in ()).throw(FileNotFoundError('no git')))
    result=update_check.check_updates(tmp_path)
    assert '/soundpilot-console-redesign/' in result['guide_url'] and result['source_url'].endswith('/soundpilot-console-redesign')
    assert result['status']=='development_zip' and result['approved_release']is False and result['installed']is False
    assert 'offline' in result['message'].lower() and 'separate versioned folder' in result['message'] and result['guide_url'].startswith('https://github.com/biswash0770/SoundPilotAI/')


def test_forged_release_metadata_cannot_claim_zip_approval(tmp_path,monkeypatch):
    (tmp_path/'distribution.json').write_text(json.dumps(dict(schema='soundpilot.distribution.v1',version=VERSION,repository='biswash0770/SoundPilotAI',channel='release',approved_release=True)))
    monkeypatch.setattr(update_check.subprocess,'run',lambda *a,**k:SimpleNamespace(returncode=128,stdout='',stderr='not a repo'))
    result=update_check.check_updates(tmp_path)
    assert result['status']=='manual_review' and result['approved_release']is False


def test_actual_copied_distribution_passes_backend_selfcheck(tmp_path):
    root=Path(__file__).resolve().parents[1];target=tmp_path/'Installed app with spaces'
    prepare_installation(root,target)
    result=subprocess.run([sys.executable,str(target/'selfcheck.py')],cwd=target,capture_output=True,text=True,timeout=70)
    assert result.returncode==0,result.stdout+'\n'+result.stderr
    report=json.loads(result.stdout)
    assert report['passed'] and report['temporary_cleanup_verified'] and report['log_released'] and report['pid_verified']


def test_transient_log_sharing_after_exit_is_retried_with_a_bound(tmp_path,monkeypatch):
    log=tmp_path/'backend.log';log.write_text('shutdown complete')
    original=Path.rename;calls=[]
    def rename(path,target):
        calls.append(path)
        if len(calls)<3:raise PermissionError(32,'Transient indexer/AV handle')
        return original(path,target)
    monkeypatch.setattr(Path,'rename',rename)
    released=selfcheck.release_log(log,timeout=1)
    assert len(calls)==3 and released.read_text()=='shutdown complete' and not log.exists()


def test_installer_failure_never_skips_selfcheck_or_creates_success_shortcuts(tmp_path,monkeypatch,capsys):
    import install_windows
    import install_guard
    source=Path(__file__).resolve().parents[1];destination=tmp_path/'permanent app'
    prepare_installation(source,destination)
    python=destination/'.venv'/'Scripts'/'python.exe';python.parent.mkdir(parents=True);python.touch()
    database=destination/'workspace.sqlite3';database.write_bytes(b'untouched runtime data')
    monkeypatch.setattr(install_windows,'require_windows',lambda:None)
    monkeypatch.setattr(install_guard,'check_installation',lambda *_:None)
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path/'Local AppData'))
    calls=[]
    def command(args,**kwargs):
        calls.append(args)
        failed='selfcheck.py' in args
        if failed:kwargs['stdout'].write('Original child self-check failure retained\n');kwargs['stdout'].flush()
        return SimpleNamespace(returncode=1 if failed else 0)
    monkeypatch.setattr(install_windows.subprocess,'run',command)
    with pytest.raises(RuntimeError,match='Installation check failed'):install_windows.install(destination)
    assert any('selfcheck.py' in c for c in calls) and not any('install_desktop_shortcuts.py' in c for c in calls)
    assert database.read_bytes()==b'untouched runtime data'
    assert 'Engine self-check passed' not in capsys.readouterr().out
    log=tmp_path/'Local AppData'/'SoundPilot'/'logs'/('install-'+VERSION+'.log')
    assert 'Original child self-check failure retained' in log.read_text()


def test_chrome_is_started_with_explicit_executable_and_url_without_a_shell(tmp_path,monkeypatch):
    chrome=tmp_path/'Google'/'Chrome'/'Application'/'chrome.exe';chrome.parent.mkdir(parents=True);chrome.touch()
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path));monkeypatch.delenv('PROGRAMFILES',raising=False);monkeypatch.delenv('PROGRAMFILES(X86)',raising=False)
    monkeypatch.setitem(sys.modules,'winreg',None)
    calls=[]
    monkeypatch.setattr(launcher.subprocess,'Popen',lambda args,**kwargs:calls.append((args,kwargs)))
    monkeypatch.setattr(launcher.webbrowser,'open',lambda *_:(_ for _ in ()).throw(AssertionError('Chrome was found; no fallback needed')))
    url='http://127.0.0.1:8769/app.html'
    assert launcher.open_dashboard(url,windows=True)
    assert calls[0][0]==[str(chrome),url] and 'shell' not in calls[0][1]


def test_failed_chrome_open_falls_back_to_default_browser_without_hiding_failure(tmp_path,monkeypatch):
    chrome=tmp_path/'Google'/'Chrome'/'Application'/'chrome.exe';chrome.parent.mkdir(parents=True);chrome.touch()
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path));monkeypatch.delenv('PROGRAMFILES',raising=False);monkeypatch.delenv('PROGRAMFILES(X86)',raising=False)
    monkeypatch.setitem(sys.modules,'winreg',None)
    monkeypatch.setattr(launcher.subprocess,'Popen',lambda *a,**k:(_ for _ in ()).throw(OSError('Chrome blocked')))
    fallback=[];monkeypatch.setattr(launcher.webbrowser,'open',lambda url:fallback.append(url) or False)
    assert not launcher.open_dashboard('http://127.0.0.1:8769/app.html',windows=True)
    assert len(fallback)==1
