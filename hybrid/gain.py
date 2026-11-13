"""Bounded performance capture summaries; no PCM storage, gain writes or playback."""
import math
import threading
import uuid
import numpy as np
from hearing.dsp import dbfs
from hearing.workspace import clone,utc

class GainCapture:
    def __init__(self,clock):self.clock=clock;self.lock=threading.RLock();self.job=None;self.last_at=None
    def start(self,channel,label,rate,context,mode,performance_confirmed):
        if performance_confirmed is not True:raise ValueError('Confirm expected performance level before collecting gain evidence')
        with self.lock:
            if self.job and self.job['status']=='collecting':raise ValueError('A gain capture is already collecting')
            self.job=dict(id=uuid.uuid4().hex,status='collecting',channel=channel,label=label,rate=rate,context=context,capture_source=mode,
                target_samples=rate*3,collected_samples=0,peak=0.,energy=0.,near_full_scale_samples=0,started_utc=utc(),assessment=None)
            self.last_at=self.clock()
    def interrupt(self,reason):
        with self.lock:
            if self.job and self.job['status']=='collecting':self.job.update(status='interrupted',reason=reason)
    def feed(self,frames,payload,now):
        with self.lock:
            j=self.job
            if not j or j['status']!='collecting':return
            row=next((r for r in payload['channels'] if r['channel']==j['channel']),None)
            duration=len(frames)/payload['sample_rate_hz']
            if not row or row['label']!=j['label'] or payload['sample_rate_hz']!=j['rate'] or now<self.last_at or now-self.last_at>max(.75,3*duration):
                self.interrupt('Gain capture source/layout/timing changed');return
            self.last_at=now;used=min(len(frames),j['target_samples']-j['collected_samples']);x=np.asarray(frames[:used,j['channel']-1],dtype=np.float64)
            j['collected_samples']+=used;j['energy']+=float(np.sum(x*x));j['peak']=max(j['peak'],float(np.max(abs(x))));j['near_full_scale_samples']+=int(np.count_nonzero(abs(x)>=.999))
            if j['collected_samples']==j['target_samples']:
                peak=dbfs(j['peak']);rms=dbfs(math.sqrt(j['energy']/j['collected_samples']))
                delta=-3. if not j['near_full_scale_samples'] and peak> -6 else None
                j.update(status='complete',completed_utc=utc(),assessment=dict(channel=j['channel'],peak_dbfs=peak,rms_dbfs=rms,crest_db=peak-rms,digital_headroom_db=-peak,
                    near_full_scale_samples=j['near_full_scale_samples'],duration_seconds=3.,sample_count=j['collected_samples'],
                    suggested_action='Investigate source/preamp clipping; downstream attenuation cannot repair it' if j['near_full_scale_samples'] else 'Review performance headroom and tap location. No automatic physical gain or gain boost.',
                    analog_preamp_change=None,digital_trim_change=None,fader_change=None,
                    virtual_trim_prediction=None if delta is None else dict(parameter='digital_input_trim_db',delta_db=delta,predicted_peak_dbfs=peak+delta,predicted_rms_dbfs=rms+delta,
                        domain='algebraic virtual level prediction, not measured acoustic improvement',applied=False,adapter_support=False),
                    limitation='Three seconds of operator-confirmed performance, not the maximum possible performance, analog calibration or a universal gain target. Preamp, trim and fader are distinct.'))
    def snapshot(self):
        with self.lock:
            if self.job and self.job['status']=='collecting' and self.clock()-self.last_at>2:self.interrupt('No fresh audio for gain capture')
            if not self.job:return None
            out={k:v for k,v in self.job.items() if k not in ('peak','energy','target_samples')};out['progress']=self.job['collected_samples']/self.job['target_samples'];return clone(out)
