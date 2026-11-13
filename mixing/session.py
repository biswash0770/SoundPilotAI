"""Thread-safe virtual experiments: snapshot, safety check, write, readback, measure, restore."""
import hashlib
import json
import secrets
import time
import numpy as np
from hearing.intelligence import DiagnosticEngine
from hearing.features import describe
from .adapter import VirtualAdapter
from .decision import decide
from .safety import SafetyController,SafetyError


def synthetic(name):
    rate=48000;t=np.arange(rate//2)/rate;rng=np.random.default_rng(8)
    mid=.045*np.sin(2*np.pi*900*t)
    if name=='bass_heavy':x=.3*np.sin(2*np.pi*100*t)+mid
    elif name=='harsh':
        spectrum=np.fft.rfft(rng.normal(size=len(t)));f=np.fft.rfftfreq(len(t),1/rate)
        spectrum[(f<2500)|(f>6500)]=0;x=np.fft.irfft(spectrum,n=len(t));x=x/max(abs(x))*.3+mid
    elif name=='clipped':x=np.clip(2*np.sin(2*np.pi*700*t),-1,1)
    elif name=='quiet':x=np.zeros(len(t))
    elif name=='transients':
        x=.02*np.sin(2*np.pi*900*t);x[::2400]=.95
    elif name=='held_note':x=.2*np.sin(2*np.pi*1000*t)
    elif name=='hum':x=.2*np.sin(2*np.pi*60*t)+.1*np.sin(2*np.pi*120*t)
    else:raise ValueError('Unknown synthetic case')
    return x[:,None],rate


def metrics(y,rate,ch):
    row=describe(y,rate)['channels'][ch-1]
    return dict(peak_dbfs=row['peak_dbfs'],rms_dbfs=row['rms_dbfs'],crest_db=row['crest_db'],
        low_ratio=sum(b['energy_ratio'] for b in row['bands'] if b['high_hz']<=250),
        high_ratio=sum(b['energy_ratio'] for b in row['bands'] if b['low_hz']==2000))

class MixingSession:
    def __init__(self,simulation,provider,clock=time.monotonic):
        self.simulation=simulation;self.adapter=VirtualAdapter(simulation);self.provider=provider;self.clock=clock
        self.safety=SafetyController(clock);self.mapping={};self.source='synthetic:bass_heavy';self.preview=None
        self.audit=[];self.last_result=None;self.snapshots={};self.override=False;self.packet=None
    def log(self,event,**details):
        self.audit.append(dict(at_monotonic=self.clock(),event=event,details=details));self.audit=self.audit[-200:]
        self.simulation.mixer.audit[:]=self.simulation.mixer.audit[-200:]
    def stop(self,reason='Human Stop'):
        with self.simulation.lock:
            self.safety.stop();self.simulation.mixer.stop();self.simulation.pending=None;self.preview=None
            self.log('stopped',reason=reason)
    def invalidate(self,reason):
        with self.simulation.lock:
            self.safety.stop();self.mapping={};self.preview=None;self.log('invalidated',reason=reason)
    def read(self):
        with self.simulation.lock:
            return dict(schema='soundpilot.mixing.v1',simulation_only=True,hardware_writes_enabled=False,
                status='manual_override' if self.override else 'armed_virtual' if self.safety.armed and not self.simulation.mixer.stopped else 'stopped',
                source=self.source,capabilities=self.adapter.capabilities(),mapping_verified=sorted(self.mapping),
                preview=None if self.preview is None else dict(self.preview,evidence_age_seconds=max(0,self.clock()-self.packet['received_at']),evidence_stale=self.clock()-self.packet['received_at']>2),last_result=self.last_result,audit=self.audit[-100:],snapshots=list(self.snapshots),
                budget=dict(used=self.safety.count,limit=6),mixer=self.adapter.read())
    def capture(self,source):
        if not isinstance(source,str):raise ValueError('Choose a virtual analysis source')
        if source.startswith('synthetic:'):
            frames,rate=synthetic(source.split(':',1)[1]);profiles={'1':'vocals'}
            config={'schema':'soundpilot.hearing.profiles.v1','channels':profiles}
            labels=['Synthetic vocal-profile experiment'];engine=DiagnosticEngine(config)
            measurement=engine.process(frames,rate,labels,now=0)
            packet=dict(frames=frames,rate=rate,profiles=profiles,received_at=self.clock(),quality_ok=True,
                measurement=dict(diagnostics=measurement['alerts'],intelligence=measurement),
                identity=dict(source=source,rate=rate,labels=labels,profiles=config))
        elif source=='backend':packet=self.provider()
        else:raise ValueError('Unsupported analysis source')
        if not packet or not packet.get('quality_ok'):raise SafetyError('Fresh half-second PCM and valid capture continuity are required')
        if not 0<=self.clock()-packet['received_at']<=2:raise SafetyError('Measurements are stale')
        frames=packet['frames']
        if frames.ndim!=2 or len(frames)>192000 or not 1<=frames.shape[1]<=32 or not np.isfinite(frames).all():raise SafetyError('Invalid/bounded PCM required')
        packet['mapping_identity']=json.dumps(packet['identity'],sort_keys=True,allow_nan=False)
        packet['evidence_id']=hashlib.sha256(frames.tobytes()+packet['mapping_identity'].encode()).hexdigest()
        return packet
    def analyze(self,packet):
        state=self.adapter.read();y=self.adapter.process(packet['frames'],packet['rate'],state)
        # Give candidate generation copies; it cannot rewrite the evidence used by safety.
        candidate_input=json.loads(json.dumps({k:packet[k] for k in ('measurement','profiles','rate')},allow_nan=False))
        decision=decide(candidate_input,y.copy(),json.loads(json.dumps(state)))
        if not isinstance(decision,dict) or set(decision)!={'proposals','refusals','measured_features'} or any(not isinstance(decision[k],list) for k in decision):raise SafetyError('Unexpected decision-engine result')
        self.packet=packet
        self.preview=dict(id=secrets.token_hex(12),source=self.source,evidence_id=packet['evidence_id'],
            input_mapping=[dict(input_channel=i+1,input_label=packet['identity']['labels'][i],virtual_channel=i+1,source_profile=packet['profiles'].get(str(i+1),'unknown')) for i in range(packet['frames'].shape[1])],
            diagnoses=packet['measurement']['diagnostics'],**decision,
            measurement_quality='Synthetic controlled PCM' if self.source.startswith('synthetic:') else 'Captured PCM, physical routing not verified',
            noise_floor_reference=packet['measurement'].get('audio_features',{}).get('noise_floor_estimate'),
            physical_audio_improvement=False)
        self.log('analyzed',proposals=len(decision['proposals']),evidence_id=packet['evidence_id'])
    def apply(self,p,packet):
        if not isinstance(p,dict):raise SafetyError('Unexpected model recommendation')
        state=self.adapter.read();before=self.adapter.process(packet['frames'],packet['rate'],state)
        measured=describe(before,packet['rate'])['channels'][p['channel']-1] if type(p.get('channel'))is int and 1<=p['channel']<=before.shape[1] else None
        key=self.safety.validate(p,packet,state,self.adapter.capabilities(),self.mapping,measured)
        if self.override:raise SafetyError('Manual override active')
        # Count every authorized attempt, including failures, to prevent retry loops.
        self.safety.record(key,p)
        snapshot=self.simulation.mixer.snapshot()
        try:
            self.adapter.write(p['channel'],p['parameter'],p['to_value'],p['expected_revision'])
            readback=self.adapter.read()
            actual=next(r for r in readback['channels'] if r['channel']==p['channel'])
            if readback['revision']!=state['revision']+1 or actual[p['parameter']]!=p['to_value']:raise SafetyError('Virtual readback mismatch')
            for prior in state['channels']:
                current=next(r for r in readback['channels'] if r['channel']==prior['channel'])
                for parameter in ('fader_db','eq_low_db','eq_high_db','comp_threshold_db'):
                    expected=p['to_value'] if prior['channel']==p['channel'] and parameter==p['parameter'] else prior[parameter]
                    if current[parameter]!=expected:raise SafetyError('Unexpected collateral virtual state change')
            after=self.adapter.process(packet['frames'],packet['rate'],readback)
            b=metrics(before,packet['rate'],p['channel']);a=metrics(after,packet['rate'],p['channel']);objective=p['objective']
            threshold=.001 if objective.endswith('ratio') else .1
            improved=(np.isfinite(after).all() and b[objective]-a[objective]>threshold and a['peak_dbfs']<=b['peak_dbfs']+.1 and a['rms_dbfs']>=b['rms_dbfs']-4)
            if not improved:raise SafetyError('Modeled objective did not improve without excessive level loss')
            self.last_result=dict(status='accepted_virtual',channel=p['channel'],parameter=p['parameter'],before=b,after=a,
                virtual_change=dict(from_value=p['from_value'],to_value=p['to_value']),explanation=p['explanation'],evidence=p['evidence'],
                objective=objective,same_pcm=True,modeled_audio_only=True,physical_audio_improvement=False,
                interpretation='Measured change in this offline DSP model only; not proof of subjective mix improvement or real SQ-5 response.')
            self.log('accepted',**self.last_result)
        except Exception as exc:
            try:
                # In-memory transaction under the shared lock: rollback cannot overwrite a concurrent manual edit.
                self.simulation.mixer.restore(snapshot,confirm=True)
                restored=self.adapter.read()
                if any(any(r[k]!=next(c for c in state['channels'] if c['channel']==r['channel'])[k] for k in ('fader_db','eq_low_db','eq_high_db','comp_threshold_db')) for r in restored['channels']):raise SafetyError('Rollback readback mismatch')
                rollback='restored'
            except Exception as restore_exc:rollback='unverified: '+str(restore_exc)
            self.safety.stop();self.simulation.mixer.stop()
            self.last_result=dict(status='rejected_virtual',reason=str(exc),rollback=rollback,physical_audio_improvement=False)
            self.log('rollback',**self.last_result)
        finally:
            # Automatic transaction snapshots are temporary; operator snapshots remain bounded separately.
            self.simulation.mixer._snapshots.pop(snapshot,None)
        self.preview=None
    def command(self,body):
        fields={'preview':{'source'},'verify_mapping':{'preview_id','authorized'},'arm':{'authorized'},'cycle':set(),
            'apply':{'preview_id'},'stop':set(),'override':set(),'snapshot':set(),'restore':{'snapshot_id','expected_revision','authorized'}}
        if not isinstance(body,dict) or body.get('action') not in fields or set(body)!=fields[body['action']]|{'action'}:raise ValueError('Unexpected mixing command fields')
        action=body['action']
        # Obtain backend PCM before taking mixer lock, avoiding capture/HTTP lock inversion.
        try:packet=self.capture(body['source'] if action=='preview' else self.source) if action in ('preview','cycle') else None
        except (ValueError,ConnectionError) as exc:
            self.stop('Measurement failure: '+str(exc));raise
        with self.simulation.lock:
            try:
                if action=='preview':
                    if self.source!=body['source']:self.invalidate('Analysis source changed')
                    self.source=body['source'];self.analyze(packet)
                elif action=='verify_mapping':
                    if not self.preview or body['preview_id']!=self.preview['id'] or body['authorized']is not True:raise SafetyError('Review current input-to-virtual map and authorize explicitly')
                    self.mapping={i+1:self.packet['mapping_identity'] for i in range(self.packet['frames'].shape[1]) if i+1 in self.simulation.mixer.channels and self.simulation.mixer.channels[i+1].patch_verified}
                    self.log('mapping_verified',channels=sorted(self.mapping),scope='input i to virtual channel i only, never physical routing')
                elif action=='arm':
                    if not self.mapping or self.override:raise SafetyError('Verify virtual mapping and clear manual override by restarting service')
                    self.safety.arm(body['authorized']);self.simulation.mixer.arm(authorized=body['authorized']);self.log('armed_virtual')
                elif action in ('cycle','apply'):
                    if action=='cycle':self.analyze(packet)
                    elif not self.preview or body['preview_id']!=self.preview['id']:raise SafetyError('Proposal expired; analyze again')
                    packet=self.packet
                    if not self.preview['proposals']:raise SafetyError('No supported proposal; review refusal explanations')
                    self.apply(self.preview['proposals'][0],packet)
                elif action=='stop':self.stop()
                elif action=='override':self.override=True;self.stop('Human manual override')
                elif action=='snapshot':
                    if len(self.snapshots)>=20:raise SafetyError('Operator snapshot limit reached')
                    key=self.simulation.mixer.snapshot();self.snapshots[key]=self.simulation.mixer.revision;self.log('operator_snapshot',snapshot_id=key)
                else:
                    if body['snapshot_id'] not in self.snapshots or body['authorized']is not True or type(body['expected_revision'])is not int or body['expected_revision']!=self.simulation.mixer.revision:raise SafetyError('Unknown snapshot, missing confirmation or conflicting manual state')
                    if self.simulation.mixer.stopped:raise SafetyError('Arm the virtual mixer before restoring')
                    self.simulation.mixer.restore(body['snapshot_id'],confirm=True);self.safety.stop();self.preview=None;self.log('operator_restore',snapshot_id=body['snapshot_id'])
                return self.read()
            except (ValueError,ConnectionError) as exc:
                if action in ('apply','cycle'):self.safety.stop()
                self.log('safety_refused',reason=str(exc));raise
