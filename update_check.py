"""Read-only GitHub/main update check. Never fetches, merges, installs or restarts code."""
import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def check_updates(root=ROOT):
    def git(*args):return subprocess.run(['git','-C',str(root),*args],capture_output=True,text=True,timeout=8,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        branch=git('branch','--show-current');head=git('rev-parse','HEAD')
        if branch.returncode or head.returncode:return dict(status='unavailable',message='This folder is not a Git checkout. Nothing was installed; use the approved release instructions.')
        remote=git('ls-remote','--exit-code','origin','refs/heads/main')
        if remote.returncode:return dict(status='offline_or_auth',message='Could not check GitHub. Offline startup still works. No files were changed; check Internet/Git access later.')
        parts=remote.stdout.split()
        if len(parts)!=2 or len(parts[0])!=40 or any(c not in '0123456789abcdef' for c in parts[0]):return dict(status='invalid',message='Update reference was not valid. Nothing changed.')
        if branch.stdout.strip()!='main':return dict(status='development',message='Development build: updates require review and a manual pull. Main was checked; no unmerged branch or code was installed.')
        same=head.stdout.strip()==parts[0]
        return dict(status='current' if same else 'review_update',message='Main is already current. Nothing changed.' if same else 'Main has a different revision. Finish soundcheck, stop SoundPilot, then review the update through the existing safe updater. Nothing was installed.')
    except (OSError,subprocess.TimeoutExpired):return dict(status='unavailable',message='Update check unavailable or timed out. Local SoundPilot still works; nothing changed.')
if __name__=='__main__':print(check_updates()['message'])
