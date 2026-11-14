"""Temporary demo lifecycle check. Preserve failures; never mask them with cleanup errors."""
import json
from pathlib import Path
import platform
import shutil
import socket
import tempfile
import time
from launcher import LocalApplication,VERSION,inspect_backend
from hearing.workspace import WorkspaceStore


def cleanup_temporary(directory,timeout=5):
    """Only the explicit self-check directory; retry transient Windows handle release."""
    directory=Path(directory)
    if not directory.name.startswith('soundpilot-selfcheck-') or directory.parent.resolve()!=Path(tempfile.gettempdir()).resolve():
        raise ValueError('Refusing to clean a directory outside this self-check temporary namespace')
    deadline=time.monotonic()+timeout
    while True:
        try:shutil.rmtree(directory);return
        except FileNotFoundError:return
        except OSError:
            if time.monotonic()>=deadline:raise
            time.sleep(.1)


def release_log(path,timeout=5):
    """Verify rename after child exit, allowing transient AV/indexer sharing delays."""
    renamed=path.with_suffix('.released.log');deadline=time.monotonic()+timeout
    while True:
        try:path.rename(renamed);return renamed
        except PermissionError:
            if time.monotonic()>=deadline:raise
            time.sleep(.1)


def run_selfcheck():
    directory=Path(tempfile.mkdtemp(prefix='soundpilot-selfcheck-'))
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    app=LocalApplication(port,directory);other=LocalApplication(port,directory)
    error=None;result=None;exited=True
    try:
        first=app.start(open_browser=False,timeout=25);second=other.start(open_browser=False,timeout=25)
        if first['instance_id']!=second['instance_id'] or other.process is not None:raise RuntimeError('A matching existing engine was not reused')
        if first['pid']!=app.process.pid:raise RuntimeError('The direct child/backend PID did not match')
        other.stop(confirmed=True);app.process.wait(timeout=5)
        if app.process.returncode!=0:raise RuntimeError('The demo backend did not exit cleanly')
        store=WorkspaceStore(directory);store.close()
        # Opening/renaming also exercises Windows inherited log handle release.
        if app.log_path:
            app.log_path=release_log(app.log_path)
        result=dict(version=VERSION,passed=True,backend_lifecycle_platform_tested=platform.system(),reuse_verified=True,pid_verified=True,sqlite_reopened=True,log_released=True,prefix_verified=True,physical_writes_enabled=False,native_gui_tested=False,browser_tested=False)
    except Exception as exc:error=exc
    finally:
        # Only an exact Popen child created here can be terminated on failed self-test.
        # Windows launch uses the actual interpreter, never the venv redirector.
        if app.process:
            try:
                if app.process.poll()is None:
                    try:app.stop(confirmed=True)
                    except Exception:
                        app.process.terminate()
                app.process.wait(timeout=5)
                exited=app.process.poll()is not None and inspect_backend(port).status=='vacant'
            except Exception as exc:
                exited=False
                if error is None:error=exc
        if error is not None:
            try:tail=app.log_path.read_text(errors='replace')[-2000:] if app.log_path and app.log_path.exists() else 'No backend log was created.'
            except OSError as exc:tail='Log not readable yet: '+str(exc)
            # Retain failed-test evidence outside user data, without cleanup masking root error.
            raise RuntimeError(str(error)+'\nSelf-check engine log: '+tail+'\nTemporary diagnostics retained at: '+str(directory)+'\nNo persistent database was used.') from error
        if not exited:raise RuntimeError('Self-check child has not finished. Temporary diagnostics retained at: '+str(directory))
        try:cleanup_temporary(directory)
        except OSError as exc:raise RuntimeError('Engine checks passed, but Windows has not released temporary files: '+str(exc)+'\nTemporary diagnostics retained at: '+str(directory)) from exc
    result['temporary_cleanup_verified']=not directory.exists()
    return result

if __name__=='__main__':
    try:print(json.dumps(run_selfcheck(),indent=2))
    except Exception as exc:raise SystemExit('SoundPilot local self-check failed: '+str(exc)+'\nNo existing SoundPilot database or physical device was used.')
