"""Verify an offline approved-release manifest against a separately trusted SHA-256. Never installs."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from launcher import probe

def verify(root,manifest,expected_hash,port=8765):
    if type(port)is not int or not 1024<=port<=65535:raise ValueError('Invalid backend port')
    if probe(port)is not None:raise ValueError('Stop every SoundPilot backend before release verification/update preparation')
    with Path(manifest).open('rb') as file:raw=file.read(100001)
    if len(raw)>100000 or not re.fullmatch('[0-9a-f]{64}',expected_hash) or hashlib.sha256(raw).hexdigest()!=expected_hash:raise ValueError('Manifest does not match the independently trusted digest')
    obj=json.loads(raw)
    if not isinstance(obj,dict) or set(obj)!={'schema','channel','version','commit','files'} or obj['schema']!='soundpilot.release.v1' or obj['channel']!='approved_release':raise ValueError('Only an explicitly approved-release manifest is eligible')
    if not isinstance(obj['version'],str) or not re.fullmatch(r'v\d+\.\d+\.\d+',obj['version']) or not isinstance(obj['commit'],str) or not re.fullmatch('[0-9a-f]{40}',obj['commit']):raise ValueError('Invalid release identity')
    root=Path(root).resolve();files=obj['files']
    if not isinstance(files,dict) or not 1<=len(files)<=1000:raise ValueError('Invalid file manifest')
    for name,key in files.items():
        if not isinstance(name,str) or '\\' in name or Path(name).is_absolute() or '..' in Path(name).parts or '.git' in Path(name).parts or not isinstance(key,str) or not re.fullmatch('[0-9a-f]{64}',key):raise ValueError('Invalid release path/digest')
        file=(root/name).resolve()
        if not file.is_relative_to(root) or not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest()!=key:raise ValueError('Release file mismatch: '+name)
    return dict(verified=True,version=obj['version'],commit=obj['commit'],files_checked=len(files),installed=False,
        limitation='Digest trust must come from a separate approved channel. No signature service, network download, automatic install or rollback updater is implemented.')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True,type=Path);p.add_argument('--manifest',required=True,type=Path);p.add_argument('--expected-sha256',required=True);p.add_argument('--port',type=int,default=8765);a=p.parse_args()
    try:print(json.dumps(verify(a.root,a.manifest,a.expected_sha256,a.port),indent=2))
    except (ValueError,OSError) as e:p.error(str(e))
if __name__=='__main__':main()
