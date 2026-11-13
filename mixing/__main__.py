"""Offline WAV experiments and labeled diagnostic evaluation; no playback or hardware."""
import argparse
import json
import time
import wave
from pathlib import Path
from control.session import SimulationSession
from .session import MixingSession
from .evaluation import recording,evaluate

def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--wav',type=Path);g.add_argument('--manifest',type=Path)
    p.add_argument('--source-profile',default='unknown');p.add_argument('--output',type=Path,required=True)
    p.add_argument('--authorize-virtual',action='store_true',help='Allow one bounded offline experiment, never physical control')
    args=p.parse_args()
    if args.output.exists():p.error('Output exists; choose another path to preserve saved data')
    try:
        if args.manifest:result=evaluate(args.manifest)
        else:
            packet,_=recording(args.wav,args.source_profile);packet['received_at']=time.monotonic()
            session=MixingSession(SimulationSession(),lambda:packet)
            result=session.command(dict(action='preview',source='backend'))
            if args.authorize_virtual:
                session.command(dict(action='verify_mapping',preview_id=result['preview']['id'],authorized=True))
                session.command(dict(action='arm',authorized=True))
                try:result=session.command(dict(action='cycle'))
                except ValueError as exc:result=session.read();result['experiment_refusal']=str(exc)
        with args.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
    except (ValueError,OSError,wave.Error) as exc:p.error(str(exc))
    print('Saved local evaluation:',args.output)
if __name__=='__main__':main()
