"""Descriptive PCM features, not perceptual ratings or source recognition."""
import numpy as np
from .dsp import dbfs

BANDS=((20,80),(80,250),(250,2000),(2000,8000),(8000,20000))

def describe(frames, rate):
    x=np.asarray(frames,dtype=np.float64)
    if x.ndim!=2 or not len(x) or not np.isfinite(x).all():raise ValueError('Invalid feature PCM')
    rows=[]
    for i in range(x.shape[1]):
        a=x[:,i];rms=float(np.sqrt(np.mean(a*a)));peak=float(np.max(np.abs(a)))
        n=len(a);p=np.abs(np.fft.rfft((a-a.mean())*np.hanning(n)))**2
        freq=np.fft.rfftfreq(n,1/rate);total=max(float(p[(freq>=20)&(freq<min(20000,rate/2))].sum()),1e-24)
        bands=[dict(low_hz=lo,high_hz=min(hi,rate/2),energy_ratio=round(float(p[(freq>=lo)&(freq<min(hi,rate/2))].sum())/total,6)) for lo,hi in BANDS if lo<rate/2]
        size=max(1,round(.01*rate));env=np.array([np.sqrt(np.mean(a[j:j+size]**2)) for j in range(0,n,size)])
        levels=20*np.log10(np.maximum(env,1e-6));jumps=np.diff(levels)
        rows.append(dict(channel=i+1,peak_dbfs=dbfs(peak),rms_dbfs=dbfs(rms),crest_db=max(0,dbfs(peak)-dbfs(rms)),
            envelope_p95_minus_p10_db=float(np.percentile(levels,95)-np.percentile(levels,10)),
            rising_10ms_steps_over_6db=int(np.count_nonzero(jumps>6)),bands=bands,
            transient_interpretation='Envelope rises, not instrument/onset recognition',window_seconds=n/rate))
    loudest=max(r['rms_dbfs'] for r in rows)
    for r in rows:r['relative_to_loudest_input_db']=r['rms_dbfs']-loudest
    overlap=[]
    for i,left in enumerate(rows):
        for right in rows[i+1:]:
            if min(left['rms_dbfs'],right['rms_dbfs'])< -55:continue
            common=sum(min(a['energy_ratio'],b['energy_ratio']) for a,b in zip(left['bands'],right['bands']))
            if common>.8:overlap.append(dict(channels=[left['channel'],right['channel']],shared_band_fraction=round(common,4),interpretation='Coarse spectral overlap only; masking and intelligibility are unconfirmed'))
    return dict(schema='soundpilot.features.v1',channels=rows,masking_indicators=overlap[:20],noise_floor_estimate=None,
        limitation='Short-window descriptors, not programme loudness, subjective quality, or comparable source loudness. Noise floor requires operator-declared quiet reference.')
