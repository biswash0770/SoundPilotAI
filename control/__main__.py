"""Run a safe memory-only demonstration. No real device can be contacted."""
import argparse
import json
from pathlib import Path
from hearing.sq5 import load_profile, template
from .simulator import VirtualSQ5, CommandError

def main():
    p=argparse.ArgumentParser(description='SoundPilot OFFLINE SQ-5 simulation. No hardware commands.')
    p.add_argument('--patch',type=Path,help='Operator-verified SQ-5 patch JSON (default unverified)')
    p.add_argument('--demo',action='store_true',help='Show blocked unverified operation or perform safe demo')
    p.add_argument('--audit',type=Path,default=Path('simulation-audit.json'))
    args=p.parse_args()
    sim=VirtualSQ5(load_profile(args.patch) if args.patch else template())
    sim.arm(authorized=True)
    snapshot=sim.snapshot()
    print(json.dumps({'mode':'SIMULATION ONLY','snapshot':snapshot,'channel_1_before':sim.read_channel(1)},indent=2))
    if args.demo:
        try:
            plan=sim.plan_fader_delta(1,-1.5,expected_revision=sim.revision)
            print('PLANNED',json.dumps(plan))
            print('SIMULATED RESULT',json.dumps(sim.apply(plan, confirm=True)))
            sim.restore(snapshot,confirm=True)
            print('RESTORED',json.dumps(sim.read_channel(1)))
        except CommandError as exc:
            print('SAFETY BLOCK:',exc)
    sim.stop()
    sim.export_audit(args.audit)
    print('Wrote offline simulation audit:',args.audit)
if __name__=='__main__':main()
