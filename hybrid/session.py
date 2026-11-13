"""Resumable setup and seven-stage soundcheck, with transactional hash-chained audit."""
import hashlib
import json
import threading
import uuid
from hearing.workspace import clone,utc
from .equipment import validate_device,patch_advice,pa_compatibility,gain_assessment,text,SOURCES

STAGES=('System readiness','Input gain staging','Individual instrument soundcheck','Digital mixing','PA and monitor verification','Final band soundcheck','Save and hand over')

def canonical(obj):return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(obj):return hashlib.sha256(canonical(obj).encode()).hexdigest()
def defaults():return dict(schema='soundpilot.setup.v1',revision=0,session_id=uuid.uuid4().hex,devices=[],patches=[],patch_history=[],pa_review=None,stage=0,reviews={},gain={},unresolved=[],handoff_id=None)

class SetupStore:
    def __init__(self,store):
        self.store=store;self.default=defaults()
        with store.lock,store.conn:
            store.conn.execute('CREATE TABLE IF NOT EXISTS hybrid_events (seq INTEGER PRIMARY KEY, previous TEXT NOT NULL, payload TEXT NOT NULL, hash TEXT NOT NULL)')
            store.conn.execute('CREATE TABLE IF NOT EXISTS hybrid_handoffs (id TEXT PRIMARY KEY, report TEXT NOT NULL)')
        self.verify()
    def load(self):
        with self.store.lock:row=self.store.conn.execute("SELECT value FROM settings WHERE key='hybrid_setup'").fetchone()
        result=clone(self.default) if not row else json.loads(row[0])
        if (not isinstance(result,dict) or set(result)!=set(self.default) or result.get('schema')!='soundpilot.setup.v1' or
            type(result.get('revision'))is not int or not 0<=result['revision']<=5000 or type(result.get('stage'))is not int or not 0<=result['stage']<=6 or
            not isinstance(result.get('devices'),list) or len(result['devices'])>100 or not isinstance(result.get('patches'),list) or len(result['patches'])>32 or
            any(not isinstance(result.get(k),dict) for k in ('reviews','gain')) or any(not isinstance(result.get(k),list) for k in ('patch_history','unresolved'))):raise ValueError('Invalid setup workspace; data preserved')
        for d in result['devices']:validate_device(d)
        ids=[d['id'] for d in result['devices']]
        if len(set(ids))!=len(ids):raise ValueError('Duplicate saved equipment IDs; data preserved')
        for p in result['patches']:
            if not isinstance(p,dict) or p.get('device_id')not in ids or p.get('mixer_id')not in ids or type(p.get('capture_channel'))is not int or not 1<=p['capture_channel']<=32:raise ValueError('Invalid saved patch; data preserved')
        return result
    def verify(self):
        with self.store.lock:
            rows=self.store.conn.execute('SELECT seq,previous,payload,hash FROM hybrid_events ORDER BY seq').fetchall()
            previous='0'*64
            for i,(seq,prior,payload,key) in enumerate(rows,1):
                if seq!=i or prior!=previous or hashlib.sha256((prior+payload).encode()).hexdigest()!=key:raise ValueError('Setup audit integrity failed; existing data preserved')
                previous=key
            state=self.load()
            reports={key:json.loads(value) for key,value in self.store.conn.execute('SELECT id,report FROM hybrid_handoffs')}
            audited_reports={}
            for row in rows:
                event=json.loads(row[2])
                if event.get('report_id'):audited_reports[event['report_id']]=event['report_hash']
            if set(reports)!=set(audited_reports) or any(digest(value)!=audited_reports[key] for key,value in reports.items()):raise ValueError('Handoff report integrity failed; data preserved')
            if state['revision']!=len(rows) or (rows and json.loads(rows[-1][2])['state_hash']!=digest(state)):raise ValueError('Setup state/audit mismatch; data preserved')
        return previous
    def save(self,state,expected,action,report=None):
        with self.store.lock,self.store.conn:
            previous=self.verify();current=self.load()
            if type(expected)is not int or current['revision']!=expected:raise ValueError('Setup changed; refresh before saving')
            if expected>=5000:raise ValueError('Setup audit limit reached; export and arrange a reviewed archive before continuing')
            state=clone(state);state['revision']=expected+1
            encoded=canonical(state)
            if len(encoded)>250000:raise ValueError('Setup workspace exceeds 250 KB; preserve/export it before continuing')
            payload=canonical(dict(action=action,at_utc=utc(),state_hash=digest(state),session_id=state['session_id'],report_id=report['id'] if report else None,report_hash=digest(report) if report else None))
            key=hashlib.sha256((previous+payload).encode()).hexdigest()
            if report:
                self.store.conn.execute('INSERT INTO hybrid_handoffs(id,report) VALUES(?,?)',(report['id'],canonical(report)))
            self.store.conn.execute("INSERT INTO settings(key,value) VALUES('hybrid_setup',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(encoded,))
            self.store.conn.execute('INSERT INTO hybrid_events(seq,previous,payload,hash) VALUES(?,?,?,?)',(state['revision'],previous,payload,key))
        return state
    def reports(self):
        with self.store.lock:rows=self.store.conn.execute('SELECT id,report FROM hybrid_handoffs ORDER BY rowid DESC LIMIT 20').fetchall()
        return [json.loads(row[1]) for row in rows]
    def audit(self):
        with self.store.lock:rows=self.store.conn.execute('SELECT seq,previous,payload,hash FROM hybrid_events ORDER BY seq DESC LIMIT 200').fetchall()
        return [dict(seq=r[0],previous=r[1],payload=json.loads(r[2]),hash=r[3]) for r in reversed(rows)]

class SetupSession:
    def __init__(self,state,mixing):
        self.state=state;self.mixing=mixing;self.db=SetupStore(state.store);self.lock=threading.RLock();self.qualified_revision=None
    def read(self):
        with self.lock:
            self.db.verify();s=self.db.load()
            return dict(**s,instance_id=self.state.instance_id,stages=list(STAGES),hardware_writes_enabled=False,
                needs_reverification=self.qualified_revision!=self.topology(s),reports=self.db.reports(),audit=self.db.audit(),
                capture=self.state.snapshot(),gain_capture=self.state.gain_capture.snapshot(),virtual_status=self.mixing.read()['status'])
    @staticmethod
    def topology(s):return digest(dict(session_id=s['session_id'],devices=s['devices'],patches=s['patches'],patch_history=s['patch_history'],pa_review=s['pa_review']))
    def fresh(self):
        snapshot=self.state.snapshot()
        if snapshot['stale'] or not snapshot['measurement']:raise ValueError('Fresh backend measurements required; select demo or actual input and wait for capture')
        return snapshot
    def command(self,b):
        fields={'device':{'device'},'patch':{'patch'},'replace_patch':{'patch','previous_capture_channel','confirmed'},'pa':{'speaker_id','amplifier_id','parallel_count'},
            'qualify':{'operator_confirmed'},'gain':{'capture_channel','performance_confirmed'},'start_gain_capture':{'capture_channel','performance_confirmed'},'save_gain_capture':{'capture_id'},
            'review':{'outcome','note'},'advance':set(),'handoff':{'operator','note'},'new_soundcheck':{'confirmed'}}
        common={'action','expected_revision','expected_instance'}
        if not isinstance(b,dict) or not isinstance(b.get('action'),str) or b['action']not in fields or set(b)!=fields[b['action']]|common:raise ValueError('Invalid setup command fields')
        with self.lock:
            s=self.db.load();expected=b['expected_revision'];action=b['action']
            if type(expected)is not int or expected!=s['revision']:raise ValueError('Setup changed; refresh before saving')
            if b['expected_instance']!=self.state.instance_id:raise ValueError('Backend restarted; refresh setup and requalify')
            if s['handoff_id'] and action!='new_soundcheck':raise ValueError('Soundcheck handed over; start a new soundcheck to edit retained setup')
            devices={d['id']:d for d in s['devices']};report=None;qualification=None
            if action=='device':
                d=clone(validate_device(b['device']))
                if d['id'] in devices:raise ValueError('Equipment ID already saved; use a new ID to preserve the existing profile')
                if len(devices)>=100:raise ValueError('Equipment profile limit reached (100)')
                s['devices'].append(d)
            elif action in ('patch','replace_patch'):
                p=b['patch'];required={'scope','device_id','mixer_id','mixer_input','capture_channel','capture_label','input_kind','connector','di_present','source_profile','tap','operator_confirmed','cable_confirmed','power_reviewed'}
                if not isinstance(p,dict) or set(p)!=required or p.get('device_id')not in devices or p.get('mixer_id')not in devices:raise ValueError('Select saved source and mixer profiles')
                if p['scope']not in ('simulation','physical_operator'):raise ValueError('Choose simulated or operator-reviewed physical patch scope')
                if self.state.mode=='demo_replay' and p['scope']!='simulation':raise ValueError('Demo capture cannot verify a physical signal path; select simulation scope')
                if devices[p['mixer_id']]['category']!='digital_mixer':raise ValueError('Target device is not a mixer')
                for key in ('mixer_input','capture_channel'):
                    if type(p[key])is not int or not 1<=p[key]<=32:raise ValueError('This wizard supports input/capture channels 1–32')
                if p['source_profile']not in SOURCES or any(p[k]is not True for k in ('operator_confirmed','cable_confirmed','power_reviewed')):raise ValueError('Confirm cable, power/phantom review and physical patch; choose a source explicitly')
                text(p['tap'],'capture tap');text(p['capture_label'],'capture label')
                advice=patch_advice(devices[p['device_id']],p['connector'],p['input_kind'],p['di_present'])
                if advice['blocked']:raise ValueError('; '.join(advice['blocked']))
                previous=None
                if action=='replace_patch':
                    if b['confirmed']is not True or type(b['previous_capture_channel'])is not int:raise ValueError('Explicit patch replacement confirmation required')
                    previous=next((x for x in s['patches'] if x['capture_channel']==b['previous_capture_channel']),None)
                    if not previous:raise ValueError('Previous assignment not found; existing patches preserved')
                others=[x for x in s['patches'] if x is not previous]
                if any(x['capture_channel']==p['capture_channel'] or (x['mixer_id']==p['mixer_id'] and x['mixer_input']==p['mixer_input']) for x in others):raise ValueError('Capture channel or mixer input already assigned; existing patch preserved')
                if len(others)>=32:raise ValueError('Patch limit reached')
                if previous:
                    if len(s['patch_history'])>=100:raise ValueError('Patch history limit reached; export before arranging a reviewed archive')
                    s['patch_history'].append(dict(at_utc=utc(),assignment=clone(previous)))
                    s['patches']=others
                s['patches'].append(dict(**clone(p),confirmation_kind='simulated_assignment' if p['scope']=='simulation' else 'operator_only_not_machine_verified',instructions=advice['steps']))
            elif action=='pa':
                speaker=devices.get(b['speaker_id']);amp=devices.get(b['amplifier_id']) if b['amplifier_id'] else None
                if not speaker or (b['amplifier_id'] and not amp):raise ValueError('Select saved PA equipment')
                s['pa_review']=dict(speaker_id=b['speaker_id'],amplifier_id=b['amplifier_id'],parallel_count=b['parallel_count'],result=pa_compatibility(speaker,amp,b['parallel_count']))
            elif action=='qualify':
                if b['operator_confirmed']is not True:raise ValueError('Review current equipment, patch, backend source and safe physical state with the operator')
                self.fresh();qualification=self.topology(s)
            elif action in ('gain','start_gain_capture'):
                if self.qualified_revision!=self.topology(s):raise ValueError('Requalify setup after restart or topology changes')
                snap=self.fresh();ch=b['capture_channel']
                if type(ch)is not int:raise ValueError('Invalid capture channel')
                patch=next((p for p in s['patches'] if p['capture_channel']==ch),None)
                if not patch:raise ValueError('Confirm the channel patch first')
                row=next((r for r in snap['measurement']['channels'] if r['channel']==ch),None)
                if row is None or row['label']!=patch['capture_label']:raise ValueError('Captured channel label differs from the confirmed patch; review source selection')
                if action=='start_gain_capture':
                    self.state.gain_capture.start(ch,row['label'],snap['measurement']['sample_rate_hz'],self.topology(s),snap['source'],b['performance_confirmed'])
                else:s['gain'][str(ch)]=dict(assessment=gain_assessment(snap['measurement'],ch,b['performance_confirmed']),
                    at_utc=utc(),instance_id=self.state.instance_id,capture_source=snap['source'],sequence=snap['sequence'],topology=self.topology(s))
            elif action=='save_gain_capture':
                j=self.state.gain_capture.snapshot()
                if self.qualified_revision!=self.topology(s) or not j or j['id']!=b['capture_id'] or j['status']!='complete' or j['context']!=self.topology(s):raise ValueError('Complete a matching gain capture and requalify its unchanged setup before saving')
                s['gain'][str(j['channel'])]=dict(assessment=j['assessment'],at_utc=utc(),instance_id=self.state.instance_id,capture_source=j['capture_source'],topology=j['context'],capture_id=j['id'])
            elif action=='review':
                if b['outcome']not in ('operator_reviewed','deferred'):raise ValueError('Select operator review or explicit deferral')
                note=text(b['note'],'review note',2000)
                s['reviews'][str(s['stage'])]=dict(outcome=b['outcome'],note=note,at_utc=utc(),instance_id=self.state.instance_id,topology=self.topology(s))
            elif action=='advance':
                if self.qualified_revision!=self.topology(s):raise ValueError('Requalify this setup before resuming progression')
                stage=s['stage'];review=s['reviews'].get(str(stage))
                if not review or review['instance_id']!=self.state.instance_id or review['topology']!=self.topology(s):raise ValueError('Record a current review or explicit deferral for this stage')
                deferred=review['outcome']=='deferred'
                if not deferred:
                    if stage==0 and (not s['devices'] or not s['patches']):raise ValueError('Readiness requires saved equipment and confirmed patch assignments, or record why deferred')
                    if stage in (1,2) and (not s['patches'] or any(str(p['capture_channel'])not in s['gain'] or s['gain'][str(p['capture_channel'])]['instance_id']!=self.state.instance_id or s['gain'][str(p['capture_channel'])]['topology']!=self.topology(s) for p in s['patches'])):raise ValueError('Assess each assigned input at the expected performance level in this backend run, or defer explicitly')
                    if stage==3 and not self.mixing.last_result:raise ValueError('Run/review a virtual experiment, or defer unverified mixing work explicitly')
                    if stage==4 and (not s['pa_review'] or s['pa_review']['result']['problems']):raise ValueError('PA review missing or blocked; resolve or explicitly defer with reason')
                if deferred:s['unresolved'].append(dict(stage=STAGES[stage],reason=review['note']))
                if stage>=6:raise ValueError('Use handoff to stop automation and save the report')
                s['stage']+=1
            elif action=='handoff':
                if s['stage']!=6 or self.qualified_revision!=self.topology(s):raise ValueError('Finish the six preceding stages and requalify before handoff')
                operator=text(b['operator'],'handoff operator');note=text(b['note'],'handoff note',2000)
                virtual_state=self.mixing.adapter.read()
                self.state.gain_capture.interrupt('Soundcheck handed to sound team')
                self.mixing.stop('Soundcheck handed to sound team')
                open_issues=clone(s['unresolved'])
                if s['pa_review']:
                    open_issues += [dict(stage='PA verification',reason=reason) for reason in s['pa_review']['result']['problems']+s['pa_review']['result']['unverified']]
                else:open_issues.append(dict(stage='PA verification',reason='No documented PA compatibility review saved'))
                if any(r.get('instance_id')!=self.state.instance_id or r.get('topology')!=self.topology(s) for r in s['reviews'].values()):open_issues.append(dict(stage='Historical evidence',reason='Earlier stage reviews were recorded under a previous backend or topology; operator must recheck before actual service'))
                report=dict(schema='soundpilot.handoff.v1',id=uuid.uuid4().hex,at_utc=utc(),operator=operator,note=note,
                    setup=clone(s),open_issues=open_issues,virtual_snapshot=dict(simulation_only=True,revision=virtual_state['revision'],channels=virtual_state['channels'],restore_on_restart_supported=False),virtual_result=clone(self.mixing.last_result),automation_stopped=True,hardware_writes_enabled=False,
                    certified_ready=False,interpretation='Operator handoff record, not acoustic or electrical safety certification. Deferred and manufacturer-critical checks remain unresolved.')
                s['handoff_id']=report['id']
            else:
                if b['confirmed']is not True or not s['handoff_id']:raise ValueError('New soundcheck requires explicit confirmation after handoff')
                s=dict(defaults(),revision=s['revision'],devices=s['devices'],patches=s['patches'],patch_history=s['patch_history'],pa_review=s['pa_review']);self.qualified_revision=None
            try:saved=self.db.save(s,expected,action,report)
            except Exception:
                if action=='start_gain_capture':self.state.gain_capture.interrupt('Gain capture start could not be persisted; retry after storage recovery')
                raise
            if qualification is not None:self.qualified_revision=qualification
            return self.read()
