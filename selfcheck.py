"""Safe demo-engine health/reuse/shutdown check. Temporary database, no browser or hardware."""
import json
import platform
import socket
import tempfile
from launcher import LocalApplication,VERSION
from hearing.workspace import WorkspaceStore


def run_selfcheck():
    with tempfile.TemporaryDirectory(prefix='soundpilot-selfcheck-') as directory:
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        app=LocalApplication(port,directory);other=LocalApplication(port,directory)
        try:
            first=app.start(open_browser=False,timeout=25);second=other.start(open_browser=False,timeout=25)
            if first['instance_id']!=second['instance_id'] or other.process is not None:raise RuntimeError('A matching existing engine was not reused')
            other.stop(confirmed=True);app.process.wait(timeout=5)
            store=WorkspaceStore(directory);store.close()
            return dict(version=VERSION,passed=True,backend_lifecycle_platform_tested=platform.system(),reuse_verified=True,sqlite_reopened=True,physical_writes_enabled=False,native_gui_tested=False,browser_tested=False)
        except Exception as exc:
            tail=app.log_path.read_text(errors='replace')[-1500:] if app.log_path and app.log_path.exists() else 'No backend log was created.'
            raise RuntimeError(str(exc)+'\nSelf-check engine log: '+tail) from exc
        finally:
            if app.process and app.process.poll()is None:
                try:app.stop(confirmed=True)
                except Exception:
                    # Only the child created by this self-check is eligible for failed-test cleanup.
                    app.process.terminate();app.process.wait(timeout=5)

if __name__=='__main__':
    try:print(json.dumps(run_selfcheck(),indent=2))
    except Exception as exc:raise SystemExit('SoundPilot local self-check failed: '+str(exc)+'\nNo existing SoundPilot database or physical device was used.')
