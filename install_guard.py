"""Windows current-folder installation guard. Does not stop processes or modify policies."""
import os
from pathlib import Path
import subprocess
ROOT=Path(__file__).resolve().parent
SCRIPT=r'''
$ErrorActionPreference='Stop'
$root=$env:SOUNDPILOT_INSTALL_ROOT.TrimEnd('\') + '\'
$active=@(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object {
    $_.Name -match '^(python|pythonw|py)(\.exe)?$' -and
    $_.CommandLine -and $_.CommandLine.IndexOf($root,[StringComparison]::OrdinalIgnoreCase) -ge 0 -and
    $_.CommandLine -match '(-m\s+hearing\.service|launcher\.py|desktop\.py)'
})
if ($active.Count -gt 0) { Write-Output 'Close SoundPilot for this folder before installing/updating its Python environment.'; exit 1 }
'''
def main():
    if os.name!='nt':raise SystemExit('This installation guard is for Windows. Use the existing development environment on other platforms.')
    result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',SCRIPT],env=dict(os.environ,SOUNDPILOT_INSTALL_ROOT=str(ROOT)),shell=False,timeout=15)
    if result.returncode:raise SystemExit('Installation paused. No environment changes were made. Stop this SoundPilot copy, or resolve Windows process-inspection access before retrying.')
if __name__=='__main__':main()
