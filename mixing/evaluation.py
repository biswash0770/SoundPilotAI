"""Offline recording evaluation. Labels are supplied by humans, never filenames."""
import json
from pathlib import Path
import wave
import numpy as np
from hearing.__main__ import wav_blocks
from hearing.intelligence import DiagnosticEngine,PROFILES

CODES={'CLIPPING_PATTERN','NEAR_FULL_SCALE','LOW_SIGNAL','VERY_QUIET','NO_SIGNAL','DC_OFFSET','HUM_PATTERN','NOISE_LIKE','LOW_FREQUENCY_DOMINANCE','POSSIBLE_HARSHNESS','SUSTAINED_TONE','POSSIBLE_FEEDBACK'}

def recording(path,profile):
    if profile not in PROFILES:raise ValueError('Choose a documented source profile')
    path=Path(path)
    with wave.open(str(path),'rb') as f:
        rate,n,channels=f.getframerate(),f.getnframes(),f.getnchannels()
        if not 8000<=rate<=192000 or not 1<=channels<=32 or not rate//2<=n<=rate*900:raise ValueError('Use 0.5–900 seconds of 1–32 channel PCM at 8–192 kHz')
    config=dict(schema='soundpilot.hearing.profiles.v1',channels={str(i+1):profile for i in range(channels)})
    engine=DiagnosticEngine(config);observed=set();now=0;tail=np.empty((0,channels));latest=None
    for frames,rate in wav_blocks(path,4096):
        now+=len(frames)/rate;latest=engine.process(frames,rate,now=now);observed.update(a['code'] for a in latest['alerts'])
        tail=np.concatenate((tail,frames))[-round(rate*.5):]
    return dict(frames=tail,rate=rate,profiles=config['channels'],quality_ok=True,
        measurement=dict(diagnostics=latest['alerts'],intelligence=latest),
        identity=dict(source='operator_selected_recording',file_name=path.name,rate=rate,labels=[f'Recorded input {i+1}' for i in range(channels)],profiles=config)),observed

def evaluate(manifest):
    path=Path(manifest)
    if path.stat().st_size>100000:raise ValueError('Manifest exceeds 100 KB')
    obj=json.loads(path.read_text())
    if not isinstance(obj,dict) or set(obj)!={'schema','cases'}:raise ValueError('Invalid evaluation manifest fields')
    cases=obj.get('cases')
    if obj.get('schema')!='soundpilot.diagnostic-evaluation.v1' or not isinstance(cases,list) or not 1<=len(cases)<=100:raise ValueError('Invalid labeled evaluation manifest')
    rows=[];seen=set()
    for case in cases:
        if not isinstance(case,dict) or set(case)!={'id','path','profile','origin','expected_codes'}:raise ValueError('Invalid evaluation case fields')
        if not isinstance(case['id'],str) or not 1<=len(case['id'])<=120 or case['id'] in seen or case['origin'] not in ('synthetic','real_recording'):raise ValueError('Unique case ID and explicit recording origin required')
        seen.add(case['id']);labels=case['expected_codes']
        if not isinstance(case['path'],str) or not 1<=len(case['path'])<=4096 or not isinstance(case['profile'],str):raise ValueError('Invalid recording path/profile')
        if not isinstance(labels,list) or len(labels)>len(CODES) or any(not isinstance(c,str) or c not in CODES for c in labels):raise ValueError('Unknown expected diagnostic code')
        _,observed=recording(path.parent/case['path'],case['profile']);expected=set(labels)
        rows.append(dict(id=case['id'],origin=case['origin'],expected=sorted(expected),observed=sorted(observed),
            false_positives=sorted(observed-expected),false_negatives=sorted(expected-observed)))
    counts={}
    for code in sorted(CODES):
        tp=sum(code in r['expected'] and code in r['observed'] for r in rows);fp=sum(code not in r['expected'] and code in r['observed'] for r in rows);fn=sum(code in r['expected'] and code not in r['observed'] for r in rows)
        tn=len(rows)-tp-fp-fn
        counts[code]=dict(tp=tp,fp=fp,fn=fn,tn=tn,precision=None if tp+fp==0 else tp/(tp+fp),recall=None if tp+fn==0 else tp/(tp+fn))
    return dict(schema='soundpilot.diagnostic-evaluation-result.v1',unit='recording-level presence at any analyzed block',cases=rows,metrics=counts,
        real_recordings=sum(r['origin']=='real_recording' for r in rows),synthetic_cases=sum(r['origin']=='synthetic' for r in rows),
        limitation='Human labels and dataset representativeness are unverified. These counts do not establish instrument recognition, causality, perceptual quality or general real-world reliability.')
