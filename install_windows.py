"""Per-user, versioned Windows installation. No elevation, source/data overwrite or auto-update."""
import hashlib
import json
import os
from pathlib import Path,PurePosixPath
import shutil
import subprocess
import sys
import tempfile
from launcher import VERSION

ROOT=Path(__file__).resolve().parent


def source_files(source):
    source=Path(source).resolve()
    manifest=json.loads((source/'install-manifest.json').read_text(encoding='utf-8'))
    if not isinstance(manifest,list) or not manifest or len(manifest)>500:raise ValueError('Invalid installation file manifest')
    files={}
    for entry in manifest:
        if not isinstance(entry,str):raise ValueError('Invalid installation path')
        p=PurePosixPath(entry)
        if p.is_absolute() or '..' in p.parts or '\\' in entry or ':' in entry or any(x in p.parts for x in ('.git','.venv','__pycache__','node_modules')) or p.suffix.lower() in ('.sqlite3','.sqlite','.db','.log','.lock'):
            raise ValueError('Unsafe installation path: '+entry)
        path=source.joinpath(*p.parts)
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(source):raise ValueError('Missing or unsafe installation source: '+entry)
        files[entry]=path
    if len(files)!=len(manifest):raise ValueError('Duplicate installation paths')
    for required in ('launcher.py','desktop.py','selfcheck.py','install_windows.py','distribution.json','install-manifest.json','requirements-hearing.txt'):
        if required not in files:raise ValueError('Incomplete installation manifest: '+required)
    return files


def prepare_installation(source,target):
    """Copy an allowlisted distribution atomically; never overwrite an existing build."""
    source=Path(source).resolve();target=Path(target).absolute();files=source_files(source)
    if target.is_symlink():raise ValueError('Installation destination must not be a symbolic link')
    if target.exists():
        for relative,path in files.items():
            old=target/relative
            if old.is_symlink() or not old.is_file() or not old.resolve().is_relative_to(target.resolve()) or hashlib.sha256(path.read_bytes()).digest()!=hashlib.sha256(old.read_bytes()).digest():
                raise ValueError('A different or edited installation already exists at '+str(target)+'. Nothing was overwritten. Keep it and choose a separate installation folder with --target.')
        return target
    if target.resolve().is_relative_to(source):raise ValueError('Install into a separate permanent folder, not inside the downloaded source')
    target.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix='.soundpilot-install-',dir=target.parent))
    try:
        for relative,path in files.items():
            dest=stage/relative;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,dest)
        # Existing target wins a race; never replace it.
        if target.exists():raise RuntimeError('Another installation created this destination. Nothing was overwritten; try again after it finishes.')
        stage.rename(target)
    finally:
        if stage.exists():shutil.rmtree(stage)
    return target


def require_windows():
    if os.name!='nt':raise RuntimeError('This installer is for Windows. Existing Python/VS Code development commands remain available.')


def install(target=None):
    require_windows()
    if sys.version_info<(3,10) or sys.implementation.name!='cpython':raise RuntimeError('Install CPython 3.12 with Tcl/Tk and the Python launcher, then try again.')
    base=os.environ.get('LOCALAPPDATA')
    if not base:raise RuntimeError('Windows Local AppData could not be located. No installation was changed.')
    from install_guard import check_installation
    check_installation(ROOT)
    destination=Path(target).expanduser().absolute() if target else Path(base)/'Programs'/'SoundPilotAI'/VERSION
    check_installation(destination)
    destination=prepare_installation(ROOT,destination)
    logdir=Path(base)/'SoundPilot'/'logs';logdir.mkdir(parents=True,exist_ok=True)
    logpath=logdir/('install-'+VERSION+'.log')
    print('Installing SoundPilot '+VERSION+' to '+str(destination),flush=True)
    print('Detailed installation log: '+str(logpath),flush=True)
    with logpath.open('a',encoding='utf-8') as log:
        def run(command):
            print('Running: '+' '.join(str(x) for x in command),flush=True)
            result=subprocess.run([str(x) for x in command],cwd=destination,stdout=log,stderr=subprocess.STDOUT,close_fds=True)
            if result.returncode:
                log.flush()
                raise RuntimeError('Installation check failed. Read '+str(logpath)+' for the original error. The installed files and existing saved data were retained.')
        python=destination/'.venv'/'Scripts'/'python.exe'
        if not python.exists():
            # venv creation uses the base interpreter; no source-folder venv is copied.
            executable=getattr(sys,'_base_executable',None) or sys.executable
            run([executable,'-m','venv',destination/'.venv'])
        run([python,'-m','pip','install','-r','requirements-hearing.txt'])
        run([python,'-c','import tkinter, numpy, sounddevice'])
        run([python,'selfcheck.py'])
        # A shortcut failure is separate from successful engine validation.
        result=subprocess.run([str(python),'install_desktop_shortcuts.py'],cwd=destination,stdout=log,stderr=subprocess.STDOUT,close_fds=True)
        shortcut_ok=result.returncode==0
    print('Engine self-check passed. '+('Desktop shortcuts created (or existing links retained).' if shortcut_ok else 'Shortcut creation was blocked; open Start-SoundPilot-Test.cmd in the installed folder.'),flush=True)
    print('Open SoundPilot AI '+VERSION+' - Safe Demo. No VS Code required.\nInstalled folder: '+str(destination),flush=True)
    return destination

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--target',type=Path);a=parser.parse_args()
    try:install(a.target)
    except Exception as exc:raise SystemExit('SoundPilot installation stopped: '+str(exc))
