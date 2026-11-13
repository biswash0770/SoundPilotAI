"""Start/reuse the exact local SoundPilot build; never kill another backend or update code."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
from urllib.error import HTTPError
import webbrowser

ROOT=Path(__file__).resolve().parent
VERSION='0.9.0'

def default_directory():return Path(os.environ['LOCALAPPDATA'])/'SoundPilot' if os.environ.get('LOCALAPPDATA') else Path.home()/'SoundPilotData'
def workspace_id(directory):return hashlib.sha256(str(Path(directory).expanduser().resolve()).encode()).hexdigest()
def code_id(root=ROOT):
    root=Path(root);paths=set()
    for pattern in ('*.py','*.js','*.html','*.css'):
        paths.update(root.glob(pattern))
    for folder in ('hearing','control','mixing','hybrid','integrations','equipment'):
        paths.update((root/folder).glob('*.py'))
    paths.update(root/p for p in ('equipment/catalog.json','equipment/setup-templates.json','requirements-hearing.txt'))
    h=hashlib.sha256()
    for path in sorted(paths):h.update(path.relative_to(root).as_posix().encode());h.update(path.read_bytes())
    return h.hexdigest()

def probe(port):
    try:
        with urlopen(f'http://127.0.0.1:{port}/api/health',timeout=.5) as r:
            if int(r.headers.get('Content-Length','999999'))>10000:return {'unknown_service':True}
            return json.load(r)
    except (OSError,ValueError):
        with socket.socket() as sock:
            sock.settimeout(.3)
            if sock.connect_ex(('127.0.0.1',port))==0:return {'unknown_service':True}
        return None

def existing_action(health,directory,mode,build=None,live_config=None):
    if health is None:return 'start'
    if health.get('service')!='soundpilot-local' or health.get('version')!=VERSION:raise RuntimeError('Port is occupied by an older/unknown service. Stop it in its own terminal; SoundPilot will not kill it.')
    if health.get('code_id')!=(build or code_id()) or health.get('workspace_id')!=workspace_id(directory) or health.get('mode')!=mode:raise RuntimeError('A different build, workspace or audio mode is running. Stop that backend normally before starting this copy. Existing data is preserved.')
    if live_config is not None and health.get('capture_config')!=live_config:raise RuntimeError('A different microphone/interface configuration is already running; stop it normally before changing capture.')
    if health.get('capture_status') in ('error','stopped'):raise RuntimeError('Existing backend capture is stopped/failed. Review its terminal and restart it normally.')
    return 'reuse'

def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group();g.add_argument('--demo',action='store_true');g.add_argument('--live',action='store_true');p.add_argument('--device',type=int);p.add_argument('--channels',type=int,default=1);p.add_argument('--rate',type=int,default=48000);p.add_argument('--port',type=int,default=8765);p.add_argument('--state-dir',type=Path,default=default_directory());p.add_argument('--no-browser',action='store_true');a=p.parse_args()
    if not 1024<=a.port<=65535:p.error('Use a local port 1024–65535')
    if not a.live and a.device is not None:p.error('--device requires --live; demo mode never opens a physical input')
    if a.live and a.device is None:p.error('Live capture requires an explicitly selected --device index; list inputs with python -m hearing --list-devices')
    mode='live' if a.live else 'demo_replay';process=None;live_config=dict(device=a.device,channels=a.channels,rate=a.rate) if a.live else None
    try:
        action=existing_action(probe(a.port),a.state_dir,mode,live_config=live_config)
        url=f'http://127.0.0.1:{a.port}/app.html'
        if action=='reuse':
            print('Opening the matching existing SoundPilot backend. No second database connection is opened.')
            if not a.no_browser:webbrowser.open(url)
            return
        command=[sys.executable,'-m','hearing.service','--live' if a.live else '--demo','--port',str(a.port),'--state-dir',str(a.state_dir)]
        if a.live:command+=['--device',str(a.device),'--channels',str(a.channels),'--rate',str(a.rate)]
        process=subprocess.Popen(command,cwd=ROOT)
        for _ in range(100):
            if process.poll()is not None:raise RuntimeError('Backend could not start. Review the terminal error (dependencies, audio device, occupied port or locked workspace). No data was replaced.')
            health=probe(a.port)
            if health and existing_action(health,a.state_dir,mode,live_config=live_config)=='reuse':break
            time.sleep(.1)
        else:raise RuntimeError('Backend startup timed out. Review this terminal; do not start duplicate copies.')
        print('SoundPilot:',url,'· physical control OFF · Ctrl+C stops this backend')
        if not a.no_browser:webbrowser.open(url)
        process.wait()
    except KeyboardInterrupt:print('\nStopping the backend started by this launcher…')
    except (RuntimeError,OSError) as e:p.exit(1,'SoundPilot: '+str(e)+'\n')
    finally:
        if process and process.poll()is None:
            if os.name=='nt':process.terminate()
            else:process.send_signal(signal.SIGINT)
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.terminate();process.wait(timeout=5)
if __name__=='__main__':main()
