"""Capability boundary and offline DSP model; not SQ firmware emulation."""
from typing import Protocol
import numpy as np

LIMITS={'fader_db':(-60.,0.,3.),'eq_low_db':(-6.,0.,2.),'eq_high_db':(-6.,0.,2.),'comp_threshold_db':(-36.,0.,3.)}

class MixerAdapter(Protocol):
    def capabilities(self): ...
    def read(self): ...
    def write(self, channel, parameter, value, revision): ...

class VirtualAdapter:
    def __init__(self, session):self.session=session;self.connected=True
    def capabilities(self):
        return dict(device_kind='virtual',device_id='soundpilot-virtual-sq5',firmware='soundpilot-dsp-0.8',
            physical_firmware_compatibility='unverified',hardware_writes_enabled=False,
            parameters={k:dict(minimum=v[0],maximum=v[1],max_step=v[2]) for k,v in LIMITS.items()},
            forbidden=['preamp','phantom','routing','monitor_send','iem_send'],readback=True,
            dsp_model='Offline FFT low/high bands plus memoryless 2:1 compressor then fader; not SQ-5 processing')
    def read(self):
        if not self.connected:raise ConnectionError('Virtual adapter disconnected')
        return self.session.state()
    def write(self, channel, parameter, value, revision):
        if not self.connected:raise ConnectionError('Virtual adapter disconnected')
        m=self.session.mixer
        if m.stopped or m.revision!=revision:raise ValueError('Stopped or conflicting virtual state')
        if parameter not in LIMITS:raise ValueError('Unsupported virtual parameter')
        lo,hi,step=LIMITS[parameter];s=m.channels[channel]
        if not s.patch_verified or not np.isfinite(value) or not lo<=value<=hi or abs(value-getattr(s,parameter))>step+1e-8:raise ValueError('Virtual adapter bounds')
        setattr(s,parameter,float(value));m.revision+=1;self.session.pending=None
        m._log('v08_virtual_write',dict(channel=channel,parameter=parameter,value=value))
    def process(self, frames, rate, state=None):
        if not self.connected:raise ConnectionError('Virtual adapter disconnected')
        x=np.asarray(frames,dtype=np.float64)
        if x.ndim!=2 or not len(x) or not np.isfinite(x).all():raise ValueError('Invalid virtual PCM')
        state=self.read() if state is None else state
        rows={r['channel']:r for r in state['channels']};y=x.copy()
        freq=np.fft.rfftfreq(len(x),1/rate)
        for i in range(x.shape[1]):
            r=rows[i+1];gain=np.ones(len(freq))
            gain[(freq>=20)&(freq<250)]=10**(r['eq_low_db']/20)
            gain[(freq>=2000)&(freq<min(8000,rate/2))]=10**(r['eq_high_db']/20)
            a=np.fft.irfft(np.fft.rfft(x[:,i])*gain,n=len(x))
            threshold=10**(r['comp_threshold_db']/20);mag=np.abs(a)
            a=np.sign(a)*np.where(mag>threshold,threshold*np.sqrt(mag/threshold),mag)
            y[:,i]=a*10**(r['fader_db']/20)
        return y
