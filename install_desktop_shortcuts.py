"""Create current-user Windows shortcuts via first-party WScript.Shell COM. No elevation/policy changes."""
import os
from pathlib import Path
import subprocess
ROOT=Path(__file__).resolve().parent
SCRIPT=r'''
$ErrorActionPreference = 'Stop'
$root = $env:SOUNDPILOT_SHORTCUT_ROOT
$desktop = if ($env:SOUNDPILOT_SHORTCUT_TEST_DESKTOP) { $env:SOUNDPILOT_SHORTCUT_TEST_DESKTOP } else { [Environment]::GetFolderPath('Desktop') }
$shell = New-Object -ComObject WScript.Shell
$python = Join-Path $root '.venv\Scripts\pythonw.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Install the local Python environment first.' }
foreach ($test in @($false, $true)) {
    $name = if ($test) { 'SoundPilot AI 0.9.2 - Safe Demo.lnk' } else { 'SoundPilot AI 0.9.2.lnk' }
    $path = Join-Path $desktop $name
    if (Test-Path -LiteralPath $path) { Write-Output ('Kept existing shortcut: ' + $name); continue }
    $link = $shell.CreateShortcut($path)
    $link.TargetPath = $python
    $link.WorkingDirectory = $root
    $link.IconLocation = $python + ',0'
    $link.Arguments = '"' + (Join-Path $root 'desktop.py') + '" --demo'
    if ($test) {
        $data = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'SoundPilot-v09-test'
        $link.Arguments += ' --port 8769 --state-dir "' + $data + '"'
    }
    $link.Description = 'SoundPilot local engine and dashboard - physical writes disabled'
    $link.Save()
    Write-Output ('Created shortcut: ' + $name)
}
'''

def main():
    if os.name!='nt':raise SystemExit('Desktop shortcuts are available on Windows only. Use python desktop.py or launcher.py on this platform.')
    env=dict(os.environ,SOUNDPILOT_SHORTCUT_ROOT=str(ROOT))
    result=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',SCRIPT],env=env,shell=False,timeout=30)
    if result.returncode:raise SystemExit('Shortcuts were not created. The installed app can still be opened with Start-SoundPilot.cmd.')
if __name__=='__main__':main()
