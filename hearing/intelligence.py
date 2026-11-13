"""Explainable, local PCM diagnostics. Heuristics, not a trained recognition model.

Severity concerns signal investigation, never calibrated SPL or hearing safety.
The bounded half-second PCM buffer is transient and is never recorded or sent.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import numpy as np

from .dsp import analyze, dbfs

PROFILES = {
    'unknown': dict(low_ratio=.85, harsh_ratio=.7, noise_severity='warning'),
    'vocals': dict(low_ratio=.7, harsh_ratio=.6, noise_severity='warning'),
    'drums': dict(low_ratio=.98, harsh_ratio=.95, noise_severity='info'),
    'bass': dict(low_ratio=None, harsh_ratio=.85, noise_severity='warning'),
    'guitar': dict(low_ratio=.9, harsh_ratio=.75, noise_severity='warning'),
    'keyboard': dict(low_ratio=.95, harsh_ratio=.85, noise_severity='info'),
    'speech': dict(low_ratio=.65, harsh_ratio=.6, noise_severity='warning'),
}


def validate_profiles(obj):
    if not isinstance(obj, dict) or obj.get('schema') != 'soundpilot.hearing.profiles.v1':
        raise ValueError('Expected soundpilot.hearing.profiles.v1')
    if set(obj) - {'schema', 'channels', 'context'}: raise ValueError('Unknown profile configuration fields')
    channels = obj.get('channels', {})
    if not isinstance(channels, dict): raise ValueError('channels must map channel numbers to explicit source types')
    for key, value in channels.items():
        if key not in {str(i) for i in range(1,33)} or not isinstance(value, str) or value not in PROFILES:
            raise ValueError('Use channels 1–32 and a documented source profile')
    context = obj.get('context', {})
    if not isinstance(context, dict) or set(context) - {'genre', 'musician_preferences'}:
        raise ValueError('Context supports genre and musician_preferences only')
    if 'genre' in context and (not isinstance(context['genre'], str) or len(context['genre']) > 100):
        raise ValueError('Genre must be short operator-supplied text')
    if 'musician_preferences' in context and not isinstance(context['musician_preferences'], dict):
        raise ValueError('Musician preferences must be an object')
    if len(json.dumps(context, allow_nan=False)) > 8192: raise ValueError('Diagnostic context is too large')
    return json.loads(json.dumps(obj, allow_nan=False))


def load_profiles(path):
    if Path(path).stat().st_size > 20000: raise ValueError('Source profile file exceeds 20 KB')
    return validate_profiles(json.loads(Path(path).read_text(encoding='utf-8')))


class DiagnosticEngine:
    def __init__(self, config=None):
        self.config = validate_profiles({'schema':'soundpilot.hearing.profiles.v1','channels':{}} if config is None else config)
        self.reset()

    def reset(self):
        self.rate = self.nchan = None
        self.buffer = None
        self.position = self.filled = self.hop = 0
        self.elapsed = 0.
        self.last_at = None
        self.tones = {}
        self.cached = {}

    def process(self, frames, sample_rate, labels=None, *, now=None, meters=None):
        data = np.asarray(frames, dtype=np.float64)
        if (data.ndim != 2 or not len(data) or not 1 <= data.shape[1] <= 32 or
            type(sample_rate) is not int or not 8000 <= sample_rate <= 192000 or
            not np.isfinite(data).all() or (now is not None and not math.isfinite(now))):
            raise ValueError('Invalid PCM frame for diagnostics')
        duration = len(data)/sample_rate
        if (self.rate != sample_rate or self.nchan != data.shape[1] or
            (now is not None and self.last_at is not None and (now < self.last_at or now-self.last_at > max(.75,duration*3)))):
            self.reset(); self.rate = sample_rate; self.nchan = data.shape[1]
            self.buffer = np.zeros((round(sample_rate*.5), self.nchan), dtype=np.float32)
        self.last_at = now
        self.elapsed += duration
        size = len(self.buffer)
        # Ring buffer: at most half a second per channel, regardless of uptime.
        if len(data) >= size:
            self.buffer[:] = data[-size:]; self.position = 0; self.filled = size
        else:
            first = min(len(data), size-self.position)
            self.buffer[self.position:self.position+first] = data[:first]
            self.buffer[:len(data)-first] = data[first:]
            self.position = (self.position+len(data)) % size
            self.filled = min(size, self.filled+len(data))
        self.hop += len(data)
        if self.filled == size and (not self.cached or self.hop >= round(sample_rate*.25)):
            window = np.concatenate((self.buffer[self.position:], self.buffer[:self.position]))
            self.cached = {i:self._spectral(window[:,i], sample_rate) for i in range(self.nchan)}
            self.hop = 0
        meter_rows = meters if meters is not None else [m.as_dict() for m in analyze(data, sample_rate, labels)]
        result, features = [], []
        for i, meter in enumerate(meter_rows):
            source = self.config.get('channels', {}).get(str(i+1),'unknown')
            preset = PROFILES[source]
            common = dict(channel=i+1, label=meter['label'], source_profile=source,
                          source_assignment='operator' if source != 'unknown' else 'not_assigned')
            nyquist = sample_rate/2

            def alert(code, severity, observation, cause, evidence, frequency, steps, kind='measured_condition'):
                result.append(dict(id=f'{i+1}:{code}',code=code,**common,severity=severity,
                    finding_type=kind, observation=observation, message=observation+' '+' '.join(steps),
                    possible_cause=cause, confidence=dict(observation='high',cause='unconfirmed',probability=None,
                        rationale='Computed PCM evidence; causal and perceptual accuracy is not validated on real venues.'),
                    frequency_range_hz=frequency,
                    frequency_scope='full_capture_band_not_localized' if code in ('CLIPPING_PATTERN','NEAR_FULL_SCALE','NO_SIGNAL','VERY_QUIET','LOW_SIGNAL') else 'analysis_bands',
                    evidence=evidence,
                    troubleshooting=steps, automatic_action='none'))

            def evidence(metric, value, unit, threshold=None):
                row=dict(metric=metric,value=round(float(value),5),unit=unit)
                if threshold is not None: row['threshold']=threshold
                return row

            if meter['near_full_scale_samples']:
                rail = np.abs(data[:,i]) >= .999
                flat_pairs = int(np.count_nonzero(rail[1:] & rail[:-1] & (np.abs(np.diff(data[:,i])) < 1e-6)))
                flat_triples = int(np.count_nonzero(rail[:-2] & rail[1:-1] & rail[2:] &
                    (np.abs(data[1:-1,i]-data[:-2,i])<1e-6) & (np.abs(data[2:,i]-data[1:-1,i])<1e-6)))
                pattern = meter['near_full_scale_samples']/len(data) >= .005 and flat_triples >= 1
                alert('CLIPPING_PATTERN' if pattern else 'NEAR_FULL_SCALE', 'critical' if pattern else 'warning',
                    'Repeated near-full-scale plateaus in PCM.' if pattern else 'Samples are near digital full scale.',
                    'Possible digital clipping or a rail-limited source. Analog clipping and audible distortion are not confirmed.',
                    [evidence('near_full_scale_samples',meter['near_full_scale_samples'],'samples', 'abs(sample) >= 0.999'),
                     evidence('peak_dbfs',meter['peak_dbfs'],'dBFS'),evidence('flat_rail_pairs',flat_pairs,'pairs'),
                     evidence('flat_rail_triples',flat_triples,'triples'),evidence('near_full_scale_fraction',meter['near_full_scale_samples']/len(data),'ratio')], [0,nyquist],
                    ['Check the source and interface input meters with a person on site.','Review gain staging at a controlled test level; do not change house output automatically.'])
            elif meter['rms_dbfs'] < -55:
                silence = meter['rms_dbfs'] <= -110
                code = 'NO_SIGNAL' if silence else 'VERY_QUIET' if meter['rms_dbfs'] < -70 else 'LOW_SIGNAL'
                alert(code,'info','Near digital silence.' if silence else 'Low incoming digital level.',
                    'The source may be silent, distant, mispatched, muted, or captured through the wrong device; not diagnosed from level alone.',
                    [evidence('rms_dbfs',meter['rms_dbfs'],'dBFS', '< -55'),evidence('peak_dbfs',meter['peak_dbfs'],'dBFS')],[0,nyquist],
                    ['Confirm source activity, selected input, OS microphone permissions/level, and the capture patch.','Do not raise PA gain automatically. Ask the operator to compare source and interface meters.'])
            if abs(meter['dc_offset']) > .05:
                alert('DC_OFFSET','warning','Significant mean DC offset in this block.',
                    'Possible interface offset or a unipolar source; the source of the offset is unconfirmed.',
                    [evidence('dc_offset',meter['dc_offset'],'normalized amplitude','absolute value > 0.05')], [0,0],
                    ['Compare the source and interface with a known reference.','Ask the operator to inspect the input path; no filter or gain change is applied.'])
            f = self.cached.get(i)
            features.append(dict(**common, spectral_window_seconds=0 if f is None else .5,
                spectral_age_seconds=0 if f is None else self.hop/sample_rate,
                metrics={} if f is None else f))
            if f is None or meter['rms_dbfs'] < -55 or f['total_dbfs'] < -70:
                self.tones.pop(i,None); continue
            base = [evidence('window_seconds',.5,'seconds'),evidence('resolution_hz',f['resolution_hz'],'Hz'),
                    evidence('spectral_age_seconds',self.hop/sample_rate,'seconds')]
            if f['hum_ratio'] > .3 and f['hum_fundamental_ratio'] > .05 and f['hum_prominence_db'] > 12:
                alert('HUM_PATTERN','info' if source in ('bass','drums') else 'warning',
                    f"Energy concentrated near {f['hum_hz']:.0f} Hz and its harmonic bands.",
                    'Possible mains-related hum, or a musical tone. A frequency match does not prove an electrical fault.',
                    base+[evidence('fundamental_hz',f['hum_hz'],'Hz'),evidence('fundamental_energy_ratio',f['hum_fundamental_ratio'],'ratio','> 0.05'),evidence('harmonic_energy_ratio',f['hum_ratio'],'ratio','> 0.3'),evidence('prominence_db',f['hum_prominence_db'],'dB','> 12')],
                    [f['hum_hz']-3,4*f['hum_hz']+3],
                    ['Compare this channel while the intended source is quiet.','Have an operator inspect balanced connections and power arrangement. Never defeat protective earth.'], 'pattern')
            if f['flatness'] > .35 and meter['rms_dbfs'] > -55 and meter['crest_db'] < 16:
                alert('NOISE_LIKE',preset['noise_severity'],'Broadband, noise-like spectral energy.',
                    'Possible hiss, ambient noise, percussion, or intentional broadband content. No quiet reference has established a noise floor.',
                    base+[evidence('spectral_flatness',f['flatness'],'ratio','> 0.35'),evidence('rms_dbfs',meter['rms_dbfs'],'dBFS')],
                    [80,min(16000,nyquist)],['Compare a known quiet passage and an active passage.','Check the selected source and ambient sound before calling this a faulty device.'],'pattern')
            if preset['low_ratio'] is not None and f['low_ratio'] > preset['low_ratio']:
                alert('LOW_FREQUENCY_DOMINANCE','info' if source=='drums' else 'warning','Low-frequency energy dominates the analysis window.',
                    'Possible excessive bass, rumble, proximity effect, or expected source content. Excess is not established without listening and context.',
                    base+[evidence('low_energy_ratio',f['low_ratio'],'ratio',f"> {preset['low_ratio']}"),evidence('low_band_dbfs',f['low_dbfs'],'dBFS')],
                    [20,250],['Confirm the operator-selected source profile. Bass-heavy instruments can legitimately dominate this band.','Compare placement and a trusted reference before considering any filtering.'],'pattern')
            if f['harsh_ratio'] > preset['harsh_ratio'] and f['tone_ratio'] < .35:
                alert('POSSIBLE_HARSHNESS','info' if source=='drums' else 'warning','High-mid spectral concentration; possible harshness.',
                    'Could be intentional instrument brightness or abrasive content. Subjective harshness is not measured directly.',
                    base+[evidence('high_mid_energy_ratio',f['harsh_ratio'],'ratio',f"> {preset['harsh_ratio']}"),evidence('high_mid_dbfs',f['harsh_dbfs'],'dBFS'),evidence('tonal_energy_ratio',f['tone_ratio'],'ratio','< 0.35')],
                    [2000,min(8000,nyquist)],['Listen at a controlled level and compare a reference with the team.','Check source tone and microphone placement before making an EQ decision.'],'possible_cause')
            if f['tone_ratio'] > .55 and f['tone_prominence_db'] > 15:
                old = self.tones.get(i)
                if old is None or abs(old['hz']-f['tone_hz']) > max(6,2*f['resolution_hz']):
                    old=dict(hz=f['tone_hz'],start=max(0,self.elapsed-.5),start_dbfs=f['tone_dbfs'])
                    self.tones[i]=old
                held = self.elapsed-old['start']; rise = f['tone_dbfs']-old['start_dbfs']
                if held >= 1.5:
                    ev=base+[evidence('dominant_frequency_hz',f['tone_hz'],'Hz'),evidence('tonal_energy_ratio',f['tone_ratio'],'ratio','> 0.55'),evidence('held_seconds',held,'seconds','>= 1.5'),evidence('band_level_dbfs',f['tone_dbfs'],'dBFS'),evidence('rise_db',rise,'dB')]
                    alert('SUSTAINED_TONE','info','Sustained narrowband tonal energy.',
                        'May be a held note, oscillator, resonance, or feedback. No instrument recognition is performed.',
                        ev,[max(0,f['tone_hz']-6),min(nyquist,f['tone_hz']+6)],['Ask whether a sustained note or test tone is expected.','Listen and compare the physical source; do not automatically notch musical notes.'],'pattern')
                    if held >= 2 and rise >= 6 and f['tone_dbfs'] > -35:
                        alert('POSSIBLE_FEEDBACK','warning','A sustained narrow tone has risen by at least 6 dB.',
                            'Possible feedback, but a swelling musical note or oscillator can produce the same evidence. This is not a feedback safety detector.',
                            ev,[max(0,f['tone_hz']-6),min(nyquist,f['tone_hz']+6)],['Ask the operator to verify the sound and source at a controlled level.','Follow the venue feedback procedure if confirmed; no gain, mute, or EQ command is sent.'],'possible_cause')
            else:
                self.tones.pop(i,None)
        return dict(schema='soundpilot.diagnostics.v1',engine_version='0.7.0',
                    alerts=result,channels=features,context=self.config.get('context',{}),
                    warmup_seconds=max(0,round(.5-self.filled/sample_rate,3)),
                    instrument_recognition=False,hardware_actions_enabled=False)

    @staticmethod
    def _spectral(x, rate):
        n=len(x); window=np.hanning(n); centered=x-np.mean(x)
        power=np.abs(np.fft.rfft(centered*window))**2/(n*np.sum(window**2))
        if n % 2 == 0: power[1:-1]*=2
        else: power[1:]*=2
        freq=np.fft.rfftfreq(n,1/rate)
        def band(lo,hi):return float(power[(freq>=lo)&(freq<=hi)].sum())
        total=max(band(20,min(20000,rate/2)),1e-24)
        selected=power[(freq>=80)&(freq<=min(16000,rate/2))]
        mean_power=float(selected.mean())
        flatness=0. if mean_power<=1e-24 else min(1.,float(np.exp(np.mean(np.log(np.maximum(selected,1e-24))))/mean_power))
        def prominence(hz):
            near=band(hz-3,hz+3)
            background=power[(np.abs(freq-hz)>=15)&(np.abs(freq-hz)<=35)]
            floor=max(float(np.median(background)) if len(background) else 0,1e-24)
            return 10*math.log10(max(near,1e-24)/floor)
        hums=[(sum(band(hz*k-3,hz*k+3) for k in range(1,5))/total,hz) for hz in (50,60)]
        hum_ratio,hum_hz=max(hums)
        candidates=np.where((freq>=80)&(freq<=min(8000,rate/2)))[0]
        idx=int(candidates[np.argmax(power[candidates])]);tone_hz=float(freq[idx])
        tone_power=band(tone_hz-6,tone_hz+6)
        low=band(20,250);harsh=band(2000,min(8000,rate/2))
        return dict(resolution_hz=rate/n,total_dbfs=dbfs(math.sqrt(total)),flatness=flatness,hum_hz=hum_hz,
                    hum_fundamental_ratio=band(hum_hz-3,hum_hz+3)/total,
                    hum_ratio=min(1,hum_ratio),hum_prominence_db=prominence(hum_hz),
                    low_ratio=min(1,low/total),low_dbfs=dbfs(math.sqrt(low)),
                    harsh_ratio=min(1,harsh/total),harsh_dbfs=dbfs(math.sqrt(harsh)),
                    tone_hz=tone_hz,tone_ratio=min(1,tone_power/total),
                    tone_dbfs=dbfs(math.sqrt(tone_power)),tone_prominence_db=prominence(tone_hz))
