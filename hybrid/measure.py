"""Offline synchronous dual-channel transfer estimate. No signal generation/output."""
import argparse
import json
from pathlib import Path
import wave
import numpy as np
from hearing.__main__ import wav_blocks


def transfer(reference,measurement,rate,*,reference_confirmed=False):
    r=np.asarray(reference,dtype=np.float64);m=np.asarray(measurement,dtype=np.float64)
    if reference_confirmed is not True:raise ValueError('Confirm synchronized reference/measurement routing; two arbitrary microphones are not a transfer-function reference')
    if r.ndim!=1 or m.shape!=r.shape or type(rate)is not int or not 8000<=rate<=192000 or not rate<=len(r)<=rate*10 or not np.isfinite(r).all() or not np.isfinite(m).all():raise ValueError('Use 1–10 seconds of finite synchronized reference/measurement PCM')
    if max(abs(r))>=.999 or max(abs(m))>=.999:raise ValueError('Clipped/near-full-scale channels cannot qualify an alignment measurement')
    if np.sqrt(np.mean(r*r))<1e-5 or np.sqrt(np.mean(m*m))<1e-5:raise ValueError('Insufficient excitation or measurement level')
    r=r-r.mean();m=m-m.mean();size=1<<(2*len(r)-1).bit_length()
    correlation=np.fft.irfft(np.conj(np.fft.rfft(r,size))*np.fft.rfft(m,size),size)
    limit=round(rate*.1);lags=np.arange(-limit,limit+1);values=correlation[lags%size]
    lag=int(lags[np.argmax(abs(values))]);bound=abs(lag)==limit
    if lag>=0:a=r[:len(r)-lag] if lag else r;b=m[lag:]
    else:a=r[-lag:];b=m[:len(m)+lag]
    n=2048;window=np.hanning(n);xx=[];yy=[];yx=[]
    for start in range(0,len(a)-n+1,n//2):
        x=np.fft.rfft(a[start:start+n]*window);y=np.fft.rfft(b[start:start+n]*window)
        xx.append(abs(x)**2);yy.append(abs(y)**2);yx.append(y*np.conj(x))
    x=np.mean(xx,axis=0);y=np.mean(yy,axis=0);cross=np.mean(yx,axis=0)
    h=cross/np.maximum(x,1e-24);coherence=np.clip(abs(cross)**2/np.maximum(x*y,1e-24),0,1)
    freq=np.fft.rfftfreq(n,1/rate);valid=(freq>=40)&(freq<=min(16000,rate/2))&(x>max(x)*1e-5)
    good=int(np.count_nonzero(valid));median=float(np.median(coherence[valid])) if good else 0
    qualified=good>=20 and median>=.8 and not bound
    indices=np.flatnonzero(valid)[::max(1,good//128)]
    return dict(schema='soundpilot.transfer.v1',sample_rate_hz=rate,delay_samples=lag,delay_ms=1000*lag/rate,
        delay_search_limit_ms=100,delay_at_search_boundary=bound,median_magnitude_squared_coherence=median,
        excited_bins=good,windows_averaged=len(xx),qualified_for_relative_analysis=qualified,
        frequency_hz=freq[indices].tolist(),magnitude_db=(20*np.log10(np.maximum(abs(h[indices]),1e-12))).tolist(),
        phase_after_delay_compensation_deg=np.angle(h[indices],deg=True).tolist(),coherence=coherence[indices].tolist(),
        absolute_spl=None,automatic_adjustments=False,
        limitation='Relative synchronous reference estimate, not Smaart equivalence, calibrated SPL, room-wide response, or an automatic polarity/crossover/delay prescription. Mic/interface response and placement remain unverified.')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--wav',required=True,type=Path);p.add_argument('--output',required=True,type=Path);p.add_argument('--reference-confirmed',action='store_true');a=p.parse_args()
    try:
        with wave.open(str(a.wav),'rb') as f:
            if f.getnchannels()!=2 or not f.getframerate()<=f.getnframes()<=f.getframerate()*10:raise ValueError('Use a two-channel, 1–10 second integer PCM WAV: reference first, measurement second')
        blocks=list(wav_blocks(a.wav,4096));frames=np.concatenate([x for x,_ in blocks]);rate=blocks[0][1]
        result=transfer(frames[:,0],frames[:,1],rate,reference_confirmed=a.reference_confirmed)
        with a.output.open('x') as f:json.dump(result,f,indent=2,allow_nan=False)
    except (ValueError,OSError,wave.Error) as e:p.error(str(e))
if __name__=='__main__':main()
