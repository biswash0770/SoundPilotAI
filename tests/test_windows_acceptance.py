"""Native Windows acceptance tests. Skipped on other platforms; never counted as Windows proof there."""
import multiprocessing
import os
from pathlib import Path
import subprocess
import time
import pytest

pytestmark=pytest.mark.skipif(os.name!='nt',reason='Requires actual Windows; Linux tests do not establish native Windows verification')


def hold_lock(directory,ready):
    from launcher import launch_lock
    with launch_lock(directory):ready.set();time.sleep(30)


def test_windows_demo_backend_selfcheck():
    from selfcheck import run_selfcheck
    report=run_selfcheck();assert report['passed'] and report['backend_lifecycle_platform_tested']=='Windows'
    assert not report['native_gui_tested'] and not report['physical_writes_enabled']


def test_windows_msvcrt_lock_releases_after_owned_process_crash(tmp_path):
    from launcher import launch_lock
    context=multiprocessing.get_context('spawn');ready=context.Event();process=context.Process(target=hold_lock,args=(str(tmp_path),ready));process.start()
    try:
        assert ready.wait(10)
        with pytest.raises(RuntimeError):
            with launch_lock(tmp_path,timeout=.2):pass
    finally:process.terminate();process.join(timeout=5)
    with launch_lock(tmp_path,timeout=2):pass


def test_windows_shortcut_creation_handles_spaces_without_touching_real_desktop(tmp_path):
    from install_desktop_shortcuts import SCRIPT
    root=tmp_path/'App folder with spaces';python=root/'.venv'/'Scripts'/'pythonw.exe';python.parent.mkdir(parents=True);python.write_bytes(b'placeholder shortcut target, never executed')
    desktop=tmp_path/'Test Desktop';desktop.mkdir()
    result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',SCRIPT],env=dict(os.environ,SOUNDPILOT_SHORTCUT_ROOT=str(root),SOUNDPILOT_SHORTCUT_TEST_DESKTOP=str(desktop)),capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stderr
    assert (desktop/'SoundPilot AI 0.9.2 - Safe Demo.lnk').exists()
    read=r"$s=New-Object -ComObject WScript.Shell; $l=$s.CreateShortcut((Join-Path $env:SOUNDPILOT_SHORTCUT_TEST_DESKTOP 'SoundPilot AI 0.9.2 - Safe Demo.lnk')); @{target=$l.TargetPath; args=$l.Arguments; cwd=$l.WorkingDirectory}|ConvertTo-Json"
    r=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',read],env=dict(os.environ,SOUNDPILOT_SHORTCUT_TEST_DESKTOP=str(desktop)),capture_output=True,text=True,timeout=15)
    import json
    obj=json.loads(r.stdout);assert Path(obj['target'])==python and '--port 8769' in obj['args'] and 'desktop.py"' in obj['args']


def test_windows_real_venv_redirector_backend_pid_and_log_cleanup(tmp_path):
    """Use a real fresh Windows venv redirector, not a mocked OS name."""
    import json
    import sys
    import sysconfig
    import venv
    root=Path(__file__).resolve().parents[1]
    environment=tmp_path/'Windows venv with spaces'
    venv.EnvBuilder(with_pip=False,system_site_packages=True).create(environment)
    # Reuse this test runner's already installed dependencies without network/persistent edits.
    site=environment/'Lib'/'site-packages';site.mkdir(parents=True,exist_ok=True)
    (site/'soundpilot-test-dependencies.pth').write_text(sysconfig.get_path('purelib'),encoding='utf-8')
    # Reproduce the old exact-PID assumption against a real CPython venv redirector.
    legacy=subprocess.Popen([str(environment/'Scripts'/'python.exe'),'-c','import os; print(os.getpid())'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    stdout,stderr=legacy.communicate(timeout=15)
    assert legacy.returncode==0,stderr
    assert int(stdout.strip())!=legacy.pid, 'Expected the fresh Windows CPython venv redirector to have a separate interpreter PID'
    r=subprocess.run([str(environment/'Scripts'/'python.exe'),str(root/'selfcheck.py')],cwd=root,capture_output=True,text=True,timeout=70)
    assert r.returncode==0,r.stdout+'\n'+r.stderr
    report=json.loads(r.stdout)
    assert report['pid_verified'] and report['prefix_verified'] and report['log_released'] and report['temporary_cleanup_verified']
    # The desktop runs under pythonw: verify that exact executable-resolution path too.
    report_path=tmp_path/'pythonw-selfcheck.json';wrapper=tmp_path/'desktop-like selfcheck.py'
    wrapper.write_text("import sys,json\nfrom pathlib import Path\nsys.path.insert(0,"+repr(str(root))+")\nfrom selfcheck import run_selfcheck\ntry:\n r=run_selfcheck()\nexcept Exception as exc:\n Path("+repr(str(report_path))+").write_text(json.dumps({'error':str(exc)}))\n raise\nelse:\n Path("+repr(str(report_path))+").write_text(json.dumps(r))\n",encoding='utf-8')
    windowed=subprocess.run([str(environment/'Scripts'/'pythonw.exe'),str(wrapper)],cwd=root,capture_output=True,text=True,timeout=70)
    details=json.loads(report_path.read_text()) if report_path.exists() else {'error':'pythonw produced no result file'}
    assert windowed.returncode==0 and details.get('pid_verified') and details.get('temporary_cleanup_verified'),details


def test_windows_log_handle_really_blocks_deletion_until_process_exits(tmp_path):
    """Exercise the WinError-32 class of failure rather than relying on POSIX unlink."""
    import sys
    log=tmp_path/'backend.log';ready=tmp_path/'ready'
    code='import os,time,pathlib; f=open('+repr(str(log))+',"ab"); pathlib.Path('+repr(str(ready))+').write_text(str(os.getpid())); time.sleep(30)'
    from launcher import backend_interpreter
    executable,env=backend_interpreter()
    child=subprocess.Popen([executable,'-c',code],env=env,stdin=subprocess.DEVNULL)
    try:
        deadline=time.monotonic()+10
        while not ready.exists() and time.monotonic()<deadline:time.sleep(.05)
        assert ready.exists() and int(ready.read_text())==child.pid
        with pytest.raises(PermissionError):log.unlink()
    finally:child.terminate();child.wait(timeout=5)
    log.unlink();assert not log.exists()


def test_windows_permanent_install_selfcheck_and_shortcuts_in_isolated_user_folders(tmp_path):
    """Exercise actual installer subprocesses; never use the real Desktop or church DB."""
    import sys
    root=Path(__file__).resolve().parents[1]
    local=tmp_path/'Isolated Local AppData';desktop=tmp_path/'Isolated Desktop';desktop.mkdir()
    saved=local/'SoundPilot-v09-test'/'workspace.sqlite3';saved.parent.mkdir(parents=True);saved.write_bytes(b'untouched pre-existing test-data sentinel')
    target=local/'Programs'/'SoundPilotAI'/'0.9.2'
    env=dict(os.environ,LOCALAPPDATA=str(local),SOUNDPILOT_SHORTCUT_TEST_DESKTOP=str(desktop))
    for _ in range(2):
        r=subprocess.run([sys.executable,str(root/'install_windows.py'),'--target',str(target)],cwd=root,env=env,capture_output=True,text=True,timeout=180)
        log=local/'SoundPilot'/'logs'/'install-0.9.2.log'
        assert r.returncode==0,r.stdout+'\n'+r.stderr+'\n'+(log.read_text(errors='replace')[-4000:] if log.exists() else 'No installation log')
        assert 'Engine self-check passed' in r.stdout
        assert (target/'.venv'/'Scripts'/'pythonw.exe').exists()
        assert (desktop/'SoundPilot AI 0.9.2 - Safe Demo.lnk').exists()
        assert '"temporary_cleanup_verified": true' in log.read_text(errors='replace')
        assert saved.read_bytes()==b'untouched pre-existing test-data sentinel'
