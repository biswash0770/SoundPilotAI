"""SQ-5 passive observer boundary. Never transmits application MIDI messages."""
import argparse
import json
from hearing.sq5 import observed_tcp

class SQ5ReadOnlyAdapter:
    def __init__(self,mode='mock',firmware='unknown'):
        if mode not in ('mock','passive'):raise ValueError('Only mock/passive modes are implemented')
        self.mode=mode;self.firmware=firmware
    def capabilities(self):
        return dict(device='Allen & Heath SQ-5',mode=self.mode,firmware_reported=self.firmware,hardware_identity_verified=False,
            physical_writes_enabled=False,parameter_writes=[],full_state_readback=False,
            passive_observation=self.mode=='passive',documented_protocol_family='SQ MIDI V1.6, not SQ+ V2',
            limitation='No MIDI queries sent. Unsolicited bytes/connectivity cannot establish console identity, patch or complete state.')
    def observe(self,host=None,duration=2):
        if self.mode=='mock':return dict(capabilities=self.capabilities(),observation=dict(simulated=True,commands_sent=0,bytes_received=0,full_mixer_state_available=False))
        return dict(capabilities=self.capabilities(),observation=observed_tcp(host,duration=duration))
    def write(self,*args,**kwargs):raise PermissionError('Physical SQ-5 writes are disabled; no send/encode control path exists')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--passive-host');p.add_argument('--seconds',type=float,default=2);a=p.parse_args()
    try:print(json.dumps(SQ5ReadOnlyAdapter('passive' if a.passive_host else 'mock').observe(a.passive_host,a.seconds),indent=2))
    except (ValueError,OSError) as e:p.error(str(e))
if __name__=='__main__':main()
