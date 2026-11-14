"""Read-only update information. ZIP builds never install or declare a release approved."""
import json
import subprocess
from pathlib import Path
from launcher import VERSION
ROOT=Path(__file__).resolve().parent
GUIDE='https://github.com/biswash0770/SoundPilotAI/blob/soundpilot-v0.9.2-windows-stability/docs/V092_WINDOWS_INSTALL.md'
RELEASES='https://github.com/biswash0770/SoundPilotAI/releases'
SOURCE='https://github.com/biswash0770/SoundPilotAI/tree/soundpilot-v0.9.2-windows-stability'


def zip_guidance(root,reason):
    try:
        meta=json.loads((Path(root)/'distribution.json').read_text(encoding='utf-8'))
        valid=meta.get('schema')=='soundpilot.distribution.v1' and meta.get('repository')=='biswash0770/SoundPilotAI' and meta.get('version')==VERSION and meta.get('channel')=='development' and meta.get('approved_release') is False
    except (OSError,ValueError,AttributeError):valid=False
    return dict(status='development_zip' if valid else 'manual_review',version=VERSION,approved_release=False,installed=False,guide_url=GUIDE,releases_url=RELEASES,source_url=SOURCE,
        message=f'SoundPilot {VERSION} — '+('development ZIP installation.' if valid else 'unverified source installation.')+'\n'+reason+'\nThis check cannot determine whether a private GitHub ZIP is current or an approved release. Sign in to GitHub, open GitHub versions or Update instructions, and review the version and release notes. A branch ZIP is development code, not an approved release.\nTo update: finish soundcheck, safely stop SoundPilot, download the reviewed version and run its installer into a separate versioned folder. Keep the same external data directory; never delete or replace your SQLite database. Nothing was downloaded or installed. Offline startup still works.')


def check_updates(root=ROOT):
    def git(*args):return subprocess.run(['git','-C',str(root),*args],capture_output=True,text=True,timeout=8,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        branch=git('branch','--show-current');head=git('rev-parse','HEAD')
        if branch.returncode or head.returncode:return zip_guidance(root,'This folder was installed without Git history.')
        remote=git('ls-remote','--exit-code','origin','refs/heads/main')
        if remote.returncode:return dict(status='offline_or_auth',message='Could not check GitHub. Offline startup still works. No files were changed; check Internet/Git access later.',guide_url=GUIDE)
        parts=remote.stdout.split()
        if len(parts)!=2 or len(parts[0])!=40 or any(c not in '0123456789abcdef' for c in parts[0]):return dict(status='invalid',message='Update reference was not valid. Nothing changed.')
        if branch.stdout.strip()!='main':return dict(status='development',message='Development build: updates require review and a manual pull. Main was checked; no unmerged branch or code was installed.',guide_url=GUIDE)
        same=head.stdout.strip()==parts[0]
        return dict(status='current' if same else 'review_update',message='Main is already current. Nothing changed.' if same else 'Main has a different revision. Finish soundcheck, stop SoundPilot, then review the update through the existing safe updater. Nothing was installed.',guide_url=GUIDE)
    except OSError:return zip_guidance(root,'Git is not available here. You do not need Git or VS Code to run this installation.')
    except subprocess.TimeoutExpired:return dict(status='unavailable',message='Update check timed out. Local SoundPilot still works; nothing changed.',guide_url=GUIDE)
if __name__=='__main__':print(check_updates()['message'])
