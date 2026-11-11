"""SQ-5 passive setup tools: python -m hearing.sq5_cli --help"""
import argparse
import json
from pathlib import Path
from .sq5 import template, validate_profile, load_profile, observed_tcp


def main():
    ap=argparse.ArgumentParser(description='SQ-5 patch setup and passive network observer (NO mixer writes)')
    group=ap.add_mutually_exclusive_group(required=True)
    group.add_argument('--make-profile',type=Path,help='Write empty UNVERIFIED USB patch JSON')
    group.add_argument('--check-profile',type=Path,help='Validate patch JSON')
    group.add_argument('--observe',metavar='PRIVATE_IP',help='Receive-only TCP MIDI connection to SQ network port')
    ap.add_argument('--seconds',type=float,default=5,help='Observation duration, max 120 seconds')
    args=ap.parse_args()
    if args.make_profile:
        if args.make_profile.exists(): ap.error('Refusing to overwrite existing profile')
        args.make_profile.write_text(json.dumps(template(),indent=2)+'\n',encoding='utf-8')
        print(f'Created {args.make_profile} (ALL 32 CHANNELS UNVERIFIED)')
    elif args.check_profile:
        p=load_profile(args.check_profile)
        verified=sum(x['verified'] for x in p['patch'])
        print(json.dumps({'valid':True,'verified_channels':verified,'total_channels':32,'sample_rate_hz':p['sample_rate_hz'],'overall_verification':p['verification']},indent=2))
    else:
        print(json.dumps(observed_tcp(args.observe,duration=args.seconds),indent=2))

if __name__=='__main__': main()
