"""Direct-loopback launcher and lifecycle controller. Never discovers/kills a peer by PID."""
import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
from http.client import HTTPConnection,HTTPException
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import threading
import time
import uuid
import webbrowser

ROOT=Path(__file__).resolve().parent
VERSION='0.9.3'
MAX_RESPONSE=10000


def default_directory():return Path(os.environ['LOCALAPPDATA'])/'SoundPilot' if os.environ.get('LOCALAPPDATA') else Path.home()/'SoundPilotData'
def workspace_id(directory):return hashlib.sha256(os.path.normcase(str(Path(directory).expanduser().resolve())).encode()).hexdigest()
def code_id(root=ROOT):
    root=Path(root);paths=set()
    for pattern in ('*.py','*.js','*.html','*.css'):paths.update(root.glob(pattern))
    for folder in ('hearing','control','mixing','hybrid','integrations','equipment'):paths.update((root/folder).glob('*.py'))
    paths.update(root/p for p in ('equipment/catalog.json','equipment/setup-templates.json','requirements-hearing.txt'))
    paths.update(p for p in (root/'assets').rglob('*') if p.is_file())
    h=hashlib.sha256()
    for path in sorted(paths):h.update(path.relative_to(root).as_posix().encode());h.update(path.read_bytes())
    return h.hexdigest()


def backend_interpreter(*, windows=None, executable=None, base_executable=None, prefix=None, base_prefix=None):
    """Follow CPython multiprocessing's Windows venv strategy; avoid redirector PIDs.

    __PYVENV_LAUNCHER__ preserves the venv's prefix/site-packages while the actual
    interpreter is the direct Popen child. Never use PATH or a global fallback.
    """
    windows=os.name=='nt' if windows is None else windows
    executable=Path(executable or sys.executable)
    env=os.environ.copy()
    # Do not propagate an unrelated launcher hint from an outer shell.
    env.pop('__PYVENV_LAUNCHER__',None)
    if not windows:return str(executable),env
    if executable.name.lower()=='pythonw.exe':executable=executable.with_name('python.exe')
    if not executable.is_file():raise RuntimeError('The installed Python interpreter is missing. Run Install-SoundPilot.cmd again.')
    prefix=sys.prefix if prefix is None else prefix
    base_prefix=sys.base_prefix if base_prefix is None else base_prefix
    if prefix!=base_prefix:
        base=base_executable if base_executable is not None else getattr(sys,'_base_executable',None)
        if sys.implementation.name!='cpython' or not base:raise RuntimeError('This Windows environment needs CPython with a verified base interpreter. Reinstall with Python 3.12.')
        base=Path(base)
        if base.name.lower()=='pythonw.exe':base=base.with_name('python.exe')
        if not base.is_file() or base.resolve()==executable.resolve():raise RuntimeError('Cannot identify the real virtual-environment interpreter. Reinstall with Python 3.12; no global Python fallback was used.')
        env['__PYVENV_LAUNCHER__']=str(executable)
        return str(base),env
    return str(executable),env


def open_dashboard(url,*,windows=None):
    """Prefer installed Chrome on Windows, fall back to the user's default browser."""
    windows=os.name=='nt' if windows is None else windows
    if windows:
        candidates=[]
        try:
            import winreg
            for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
                try:
                    with winreg.OpenKey(hive,r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe') as key:
                        candidates.append(Path(winreg.QueryValueEx(key,None)[0].strip('"')))
                except OSError:pass
        except ImportError:pass
        for variable in ('LOCALAPPDATA','PROGRAMFILES','PROGRAMFILES(X86)'):
            if os.environ.get(variable):candidates.append(Path(os.environ[variable])/'Google/Chrome/Application/chrome.exe')
        for candidate in candidates:
            if candidate.is_file():
                try:
                    subprocess.Popen([str(candidate),url],close_fds=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                    return True
                except OSError:continue
    try:return bool(webbrowser.open(url))
    except (OSError,webbrowser.Error):return False


class LocalHTTPError(RuntimeError):
    def __init__(self,status,detail):self.status=status;super().__init__(f'HTTP {status}: '+detail)

def local_json(port,path,body=None,token=None,timeout=1):
    """Never consult environment/Windows proxies; never redirect or change target host."""
    if type(port)is not int or not 1024<=port<=65535:raise ValueError('Invalid local port')
    if path not in ('/api/health','/api/state','/api/simulation','/api/lifecycle'):raise ValueError('Unsupported launcher request')
    headers={'Accept':'application/json','Connection':'close'};data=None
    if body is not None:
        headers.update({'Content-Type':'application/json','Origin':f'http://127.0.0.1:{port}','X-SoundPilot-Token':token or ''});data=json.dumps(body,allow_nan=False).encode()
    conn=HTTPConnection('127.0.0.1',port,timeout=timeout)
    try:
        conn.request('GET' if data is None else 'POST',path,body=data,headers=headers)
        response=conn.getresponse();raw=response.read(MAX_RESPONSE+1)
        if len(raw)>MAX_RESPONSE:raise ValueError('Local response exceeds 10 KB')
        if response.status!=200:raise LocalHTTPError(response.status,raw.decode('utf-8','replace')[:160])
        if response.getheader('Content-Type','').split(';')[0].strip()!='application/json':raise ValueError('Local response was not JSON')
        value=json.loads(raw)
        if not isinstance(value,dict):raise ValueError('Local response must be an object')
        return value
    finally:conn.close()

@dataclass
class Probe:
    status:str
    health:dict|None=None
    detail:str=''

def inspect_backend(port,timeout=1):
    try:
        h=local_json(port,'/api/health',timeout=timeout)
        if h.get('service')!='soundpilot-local':return Probe('incompatible',h,'The responding service is not identified as SoundPilot.')
        if not isinstance(h.get('instance_id'),str) or not isinstance(h.get('code_id'),str) or not isinstance(h.get('workspace_id'),str):return Probe('invalid',h,'SoundPilot health identity fields are incomplete.')
        return Probe('ready',h,'Direct loopback health response received.')
    except ConnectionRefusedError:return Probe('vacant',detail='No local backend is listening.')
    except (OSError,HTTPException,ValueError,RuntimeError) as exc:
        if isinstance(exc,LocalHTTPError) and exc.status==404:
            try:
                legacy=local_json(port,'/api/state',timeout=timeout)
                if isinstance(legacy.get('version'),str) and legacy.get('mixer_control')=='disabled':return Probe('incompatible',{'service':'soundpilot-local','version':legacy['version']},'Legacy status is available but health identity is missing; reuse is not permitted.')
            except (OSError,HTTPException,ValueError,RuntimeError):pass
        with socket.socket() as sock:
            sock.settimeout(.2)
            listening=sock.connect_ex(('127.0.0.1',port))==0
        return Probe('unresponsive' if listening else 'vacant',detail=str(exc))

def probe(port):
    """Compatibility helper for release checks and existing developer scripts."""
    p=inspect_backend(port)
    return None if p.status=='vacant' else p.health if p.status=='ready' else {'unknown_service':True,'probe_status':p.status,'detail':p.detail}


def existing_action(health,directory,mode,build=None,live_config=None,allow_stopped=False):
    if health is None:return 'start'
    if health.get('service')!='soundpilot-local':raise RuntimeError('This port answered but could not be identified as SoundPilot. No process was stopped. '+health.get('detail',''))
    if health.get('version')!=VERSION:raise RuntimeError(f"Found SoundPilot {health.get('version','unknown version')}; this copy is {VERSION}. Stop the older backend in its own terminal, then start this copy. Saved data is not deleted.")
    if health.get('workspace_id')!=workspace_id(directory):raise RuntimeError('A different SoundPilot database is running on this port. Use its own launcher/terminal to stop it, or choose another port and workspace.')
    if health.get('code_id')!=(build or code_id()):raise RuntimeError('SoundPilot source files differ from the running build. Stop that backend normally and reopen this version.')
    if health.get('mode')!=mode or (live_config is not None and health.get('capture_config')!=live_config):raise RuntimeError('A different audio mode/device configuration is running. Stop it normally before changing inputs.')
    if not allow_stopped and (health.get('capture_status') in ('error','stopped','stopping') or health.get('lifecycle')=='stopping'):raise RuntimeError('The matching backend is stopped, stopping or has an input error. Review its log before restarting.')
    if health.get('hardware_writes_enabled')is not False:raise RuntimeError('Unsupported physical-control state; refusing to attach.')
    return 'reuse'

@contextmanager
def launch_lock(directory,timeout=15):
    """OS-held byte/file lock; survives stale files and releases on process death."""
    root=Path(directory);root.mkdir(parents=True,exist_ok=True)
    handle=(root/'launcher.lock').open('a+b');handle.seek(0,2)
    if handle.tell()==0:handle.write(b'0');handle.flush()
    deadline=time.monotonic()+timeout;locked=False
    try:
        while not locked:
            try:
                handle.seek(0)
                if os.name=='nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
                locked=True
            except OSError:
                if time.monotonic()>=deadline:raise RuntimeError('Another launcher is still starting this workspace. Wait a moment, then reopen SoundPilot.')
                time.sleep(.1)
        yield
    finally:
        if locked:
            handle.seek(0)
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(),fcntl.LOCK_UN)
        handle.close()

class LocalApplication:
    def __init__(self,port=8765,directory=None,mode='demo_replay',device=None,channels=1,rate=48000,notify=lambda *_:None):
        self.port=port;self.directory=Path(directory or default_directory()).expanduser().resolve();self.mode=mode
        self.live_config=dict(device=device,channels=channels,rate=rate) if mode=='live' else None
        self.notify=notify;self.process=None;self.health=None;self.status='stopped';self.lock=threading.RLock();self.build=code_id();self.log_path=None;self.executable=None
    @property
    def url(self):return f'http://127.0.0.1:{self.port}/app.html'
    def emit(self,status,message):self.status=status;self.notify(status,message)
    def diagnostics(self,p):
        self.directory.mkdir(parents=True,exist_ok=True)
        path=self.directory/'launcher-diagnostics.json'
        data=dict(version=VERSION,at_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),port=self.port,status=p.status,detail=p.detail,
            observed_version=(p.health or {}).get('version'),observed_pid=(p.health or {}).get('pid'),instance_id=(p.health or {}).get('instance_id'),workspace_match=(p.health or {}).get('workspace_id')==workspace_id(self.directory),build_match=(p.health or {}).get('code_id')==self.build,
            backend_log=None if self.log_path is None else self.log_path.name,spawned_pid=self.process.pid if self.process else None,interpreter=self.executable,expected_python_prefix=sys.prefix,observed_python_prefix=(p.health or {}).get('python_prefix'))
        temp=path.with_suffix('.tmp');temp.write_text(json.dumps(data,indent=2));temp.replace(path)
    def start(self,open_browser=True,timeout=30):
        with self.lock:
            self.emit('starting','Checking the local engine…');created_process=None
            deadline=time.monotonic()+timeout
            try:
                with launch_lock(self.directory,timeout):
                    p=inspect_backend(self.port)
                    # An occupied port with a failed request is not proof of a foreign process.
                    while p.status not in ('vacant','ready','incompatible') and time.monotonic()<deadline:
                        self.emit('starting','Waiting for the occupied port to answer its health check…');time.sleep(.2);p=inspect_backend(self.port)
                    if p.status=='ready':
                        existing_action(p.health,self.directory,self.mode,build=self.build,live_config=self.live_config);self.health=p.health
                        self.emit('running','Using the matching existing SoundPilot backend. No second database owner was opened.')
                    elif p.status!='vacant':
                        if p.status=='incompatible' and p.health and p.health.get('service')=='soundpilot-local' and p.health.get('version')!=VERSION:
                            existing_action(p.health,self.directory,self.mode,build=self.build,live_config=self.live_config)
                        self.diagnostics(p);raise RuntimeError('The occupied port did not provide a valid SoundPilot health response. '+p.detail+' No existing process was terminated. See launcher-diagnostics.json.')
                    else:
                        self.health=None
                        logs=self.directory/'logs';logs.mkdir(exist_ok=True);self.log_path=logs/('backend-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]+'.log')
                        executable,child_env=backend_interpreter();self.executable=executable
                        command=[str(executable),'-m','hearing.service','--live' if self.mode=='live' else '--demo','--port',str(self.port),'--state-dir',str(self.directory)]
                        if self.live_config:command+=['--device',str(self.live_config['device']),'--channels',str(self.live_config['channels']),'--rate',str(self.live_config['rate'])]
                        flags=getattr(subprocess,'CREATE_NO_WINDOW',0) if os.name=='nt' else 0
                        with self.log_path.open('ab') as log:created_process=subprocess.Popen(command,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,creationflags=flags,env=child_env,close_fds=True)
                        self.process=created_process
                        deadline=time.monotonic()+timeout
                        while time.monotonic()<deadline:
                            p=inspect_backend(self.port)
                            if p.status=='ready':
                                existing_action(p.health,self.directory,self.mode,build=self.build,live_config=self.live_config)
                                if type(p.health.get('pid')) is not int or p.health['pid']!=self.process.pid:raise RuntimeError(f"Startup identity did not match: launched process {self.process.pid}, health process {p.health.get('pid')}. No responding process was terminated. See launcher-diagnostics.json and the backend log.")
                                if os.path.normcase(str(Path(p.health.get('python_prefix','')).resolve()))!=os.path.normcase(str(Path(sys.prefix).resolve())):raise RuntimeError('The backend did not load the expected Python environment. Review the interpreter paths in launcher-diagnostics.json.')
                                if self.process.poll()is not None:raise RuntimeError('The owned backend exited during its health check. Review the backend log.')
                                self.health=p.health;break
                            if self.process.poll()is not None:
                                # A concurrent start may have won SQLite/port ownership; reread, never guess.
                                self.diagnostics(p);raise RuntimeError('The engine could not start. Read the backend log for a database lock, input error, missing package or occupied port: '+str(self.log_path))
                            time.sleep(.1)
                        else:self.diagnostics(p);raise RuntimeError('Engine startup did not finish in time. It was not labeled an older service. Review the log and diagnostics.')
                        self.emit('running','SoundPilot '+VERSION+' is running locally. Physical control is OFF.')
                if open_browser and not open_dashboard(self.url):self.emit('running','Engine is running. Browser did not open automatically; use '+self.url)
                return self.health
            except Exception as exc:
                try:self.diagnostics(p)
                except (OSError,UnboundLocalError):pass
                # Only the exact Popen handle created here is eligible for cleanup.
                if created_process and created_process.poll()is None and self.health is None:
                    created_process.terminate()
                    try:created_process.wait(timeout=5)
                    except subprocess.TimeoutExpired:self.emit('error','Owned startup process did not exit; review its log. No peer process was killed.')
                self.emit('error',str(exc));raise
    def refresh(self):
        p=inspect_backend(self.port)
        if p.status=='ready' and self.health and p.health.get('instance_id')==self.health.get('instance_id'):
            self.health=p.health
            if p.health.get('capture_status')=='error':self.emit('error','The local engine is running but audio capture failed. Review the backend log, then use Safe shutdown.')
            elif p.health.get('lifecycle')=='stopping':self.emit('stopping','Saving and closing the engine…')
            else:self.emit('running','SoundPilot '+str(p.health.get('version'))+' · '+str(p.health.get('capture_status')))
        elif self.process and self.process.poll()is None:self.emit('starting','The owned engine is running but its health response is temporarily unavailable.')
        else:self.emit('stopped','Local engine is stopped or no longer matches this launcher.')
        return p
    def stop(self,confirmed=False,timeout=10):
        if confirmed is not True:raise RuntimeError('Confirm shutdown first; unsaved audio captures may be interrupted.')
        with self.lock:
            p=inspect_backend(self.port)
            if p.status=='vacant':
                if self.process:
                    try:self.process.wait(timeout=timeout)
                    except subprocess.TimeoutExpired:raise RuntimeError('The startup process is still closing. Logs were retained; no force-kill was issued.')
                self.health=None;self.emit('stopped','Local engine is already stopped.');return
            if p.status!='ready' or not self.health or p.health.get('instance_id')!=self.health.get('instance_id'):raise RuntimeError('Backend identity changed/unavailable. No shutdown request or process termination was issued.')
            existing_action(p.health,self.directory,self.mode,build=self.build,live_config=self.live_config,allow_stopped=True)
            auth=local_json(self.port,'/api/lifecycle')
            if auth.get('instance_id')!=self.health['instance_id']:raise RuntimeError('Backend changed during shutdown authorization; no shutdown request was sent.')
            self.emit('stopping','Stopping virtual automation and closing capture safely…')
            local_json(self.port,'/api/lifecycle',dict(action='shutdown',expected_instance=self.health['instance_id'],confirm=True),auth.get('csrf_token'))
            deadline=time.monotonic()+timeout
            while time.monotonic()<deadline:
                if self.process:
                    if self.process.poll()is not None and inspect_backend(self.port).status=='vacant':
                        self.process.wait(timeout=1);break
                elif inspect_backend(self.port).status=='vacant':break
                time.sleep(.1)
            else:raise RuntimeError('Shutdown was requested but has not finished. No force-kill was issued. Review the backend log.')
            self.health=None;self.emit('stopped','Engine stopped. Saved SQLite data remains on this computer.')


def arguments():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group();g.add_argument('--demo',action='store_true');g.add_argument('--live',action='store_true')
    p.add_argument('--device',type=int);p.add_argument('--channels',type=int,default=1);p.add_argument('--rate',type=int,default=48000);p.add_argument('--port',type=int,default=8765);p.add_argument('--state-dir',type=Path,default=default_directory());p.add_argument('--no-browser',action='store_true')
    a=p.parse_args()
    if not 1024<=a.port<=65535:p.error('Use a local port 1024–65535')
    if (a.live and a.device is None) or (not a.live and a.device is not None):p.error('Live mode requires --device; demo never opens a physical input')
    return a

def main():
    a=arguments();app=LocalApplication(a.port,a.state_dir,'live' if a.live else 'demo_replay',a.device,a.channels,a.rate,notify=lambda status,message:print(status.upper()+': '+message,flush=True))
    try:
        app.start(open_browser=not a.no_browser)
        if app.process:
            while app.process.poll()is None:time.sleep(.2)
    except KeyboardInterrupt:
        try:app.stop(confirmed=True)
        except (RuntimeError,OSError) as exc:print('Shutdown:',exc,file=sys.stderr)
    except (RuntimeError,OSError,ValueError) as exc:raise SystemExit('SoundPilot: '+str(exc))
if __name__=='__main__':main()
