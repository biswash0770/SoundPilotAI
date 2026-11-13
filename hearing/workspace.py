"""Local soundcheck summaries and operator-declared references; no raw audio storage."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sqlite3
import threading
import uuid

import numpy as np
from .intelligence import validate_profiles
from .dsp import dbfs


def utc(): return datetime.now(timezone.utc).isoformat()
def clone(value): return json.loads(json.dumps(value, allow_nan=False))


def validate_report(report):
    if not isinstance(report,dict) or report.get('schema')!='soundpilot.soundcheck.v1':raise ValueError('Invalid saved soundcheck format')
    key=report.get('id')
    if not isinstance(key,str) or len(key)!=32 or any(c not in '0123456789abcdef' for c in key):raise ValueError('Invalid saved report identity')
    if report.get('status') not in ('completed','interrupted') or type(report.get('sample_count')) is not int or report['sample_count']<=0:
        raise ValueError('Invalid saved capture summary')
    if type(report.get('sample_rate_hz')) is not int or not 8000<=report['sample_rate_hz']<=192000:raise ValueError('Invalid saved sample rate')
    if not isinstance(report.get('channels'),dict) or not 1<=len(report['channels'])<=32:raise ValueError('Invalid saved channels')
    if report.get('capture_mode') not in ('live','demo_replay') or not isinstance(report.get('labels'),list) or len(report['labels'])!=len(report['channels']):raise ValueError('Invalid saved capture identity')
    if set(report['channels'])!={str(i) for i in range(1,len(report['channels'])+1)}:raise ValueError('Incomplete saved channel set')
    duration=report.get('duration_seconds')
    if isinstance(duration,bool) or not isinstance(duration,(int,float)) or not math.isfinite(duration) or abs(duration-report['sample_count']/report['sample_rate_hz'])>1e-6:raise ValueError('Invalid saved duration')
    for key,row in report['channels'].items():
        if not isinstance(row,dict) or type(row.get('channel')) is not int or str(row['channel'])!=key or not 1<=row['channel']<=32:raise ValueError('Invalid saved channel identity')
        for metric in ('peak_dbfs','rms_dbfs'):
            if isinstance(row.get(metric),bool) or not isinstance(row.get(metric),(int,float)) or not math.isfinite(row[metric]):raise ValueError('Invalid saved digital level')
        if not isinstance(row.get('label'),str) or type(row.get('near_full_scale_samples')) is not int or row['near_full_scale_samples']<0:raise ValueError('Invalid saved channel metadata')
    validate_profiles(report.get('profile_config'))
    if not isinstance(report.get('name'),str) or not isinstance(report.get('started_utc'),str):raise ValueError('Invalid saved report metadata')
    return report


class WorkspaceStore:
    """SQLite transactions, parameterized queries, explicit format ownership.

    Existing incompatible/corrupt data is never replaced with a blank workspace.
    No recordings or raw PCM are written. History is not automatically deleted.
    """
    APP_ID = 0x53504C54

    def __init__(self, directory=None):
        self.lock = threading.RLock()
        self.persistent = directory is not None
        self.directory = directory
        if directory is not None:
            root=Path(directory);root.mkdir(parents=True,exist_ok=True)
            database=str(root/'workspace.sqlite3')
        else: database=':memory:'
        self.conn=sqlite3.connect(database,check_same_thread=False,timeout=3)
        try:
            with self.lock, self.conn:
                app=self.conn.execute('PRAGMA application_id').fetchone()[0]
                version=self.conn.execute('PRAGMA user_version').fetchone()[0]
                tables=self.conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
                if app not in (0,self.APP_ID) or version>1 or (app==0 and tables):
                    raise ValueError('Incompatible workspace database; existing data left untouched')
                if self.persistent:
                    self.conn.execute('PRAGMA locking_mode=EXCLUSIVE')
                    self.conn.execute('BEGIN EXCLUSIVE')
                self.conn.execute('CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
                self.conn.execute('CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, started TEXT NOT NULL, name TEXT NOT NULL, report TEXT NOT NULL)')
                self.conn.execute(f'PRAGMA application_id={self.APP_ID}')
                self.conn.execute('PRAGMA user_version=1')
        except Exception:
            self.conn.close();raise

    def load_profiles(self):
        with self.lock: row=self.conn.execute("SELECT value FROM settings WHERE key='source_profiles'").fetchone()
        if not row:return None
        saved=json.loads(row[0])
        if saved.get('schema')=='soundpilot.hearing.profiles.v1':return validate_profiles(saved)
        if saved.get('schema')!='soundpilot.saved_profiles.v1' or type(saved.get('revision')) is not int or saved['revision']<1:raise ValueError('Invalid saved source profile metadata; data preserved')
        return validate_profiles(saved['config'])

    def profile_revision(self):
        with self.lock:row=self.conn.execute("SELECT value FROM settings WHERE key='source_profiles'").fetchone()
        if not row:return 0
        self.load_profiles()
        return json.loads(row[0]).get('revision',0)

    def save_profiles(self, config, expected_revision=None):
        with self.lock,self.conn:
            revision=self.profile_revision()
            if expected_revision is not None and revision!=expected_revision:raise ValueError('Saved profiles changed; refresh before saving')
            revision+=1
            text=json.dumps(dict(schema='soundpilot.saved_profiles.v1',revision=revision,config=validate_profiles(config)),allow_nan=False)
            self.conn.execute("INSERT INTO settings(key,value) VALUES('source_profiles',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(text,))
        return revision

    def save_session(self, report):
        text=json.dumps(validate_report(report),allow_nan=False)
        if len(text)>1000000:raise ValueError('Soundcheck report is too large')
        with self.lock,self.conn:
            existing=self.conn.execute('SELECT report FROM sessions WHERE id=?',(report['id'],)).fetchone()
            if existing:
                if existing[0]!=text: raise ValueError('Existing report ID cannot be overwritten')
                return
            self.conn.execute('INSERT INTO sessions(id,started,name,report) VALUES(?,?,?,?)',
                              (report['id'],report['started_utc'],report['name'],text))

    def history(self, offset=0):
        if type(offset) is not int or not 0<=offset<=1000000: raise ValueError('Invalid history offset')
        with self.lock:
            total=self.conn.execute('SELECT count(*) FROM sessions').fetchone()[0]
            rows=self.conn.execute('SELECT id,started,name FROM sessions ORDER BY started DESC,id DESC LIMIT 20 OFFSET ?',(offset,)).fetchall()
        return dict(items=[dict(id=r[0],started_utc=r[1],name=r[2]) for r in rows],total=total,offset=offset,limit=20)

    def report(self, key):
        if not isinstance(key,str) or len(key)!=32 or any(c not in '0123456789abcdef' for c in key):
            raise ValueError('Invalid session ID')
        with self.lock: row=self.conn.execute('SELECT report FROM sessions WHERE id=?',(key,)).fetchone()
        if not row: raise ValueError('Saved session not found')
        if len(row[0])>1000000:raise ValueError('Saved report is too large; data preserved')
        result=validate_report(json.loads(row[0]))
        if result['id']!=key:raise ValueError('Saved report identity mismatch; data preserved')
        return result

    def close(self):
        with self.lock:self.conn.close()


class SoundcheckWorkspace:
    def __init__(self, store):
        self.store=store
        self.active=None
        self.last_saved=None
        self.reference=None
        self.reference_job=None
        self.signature=None
        self.last_at=None

    def interrupt(self, reason):
        self.reference=None
        if self.reference_job and self.reference_job['status']=='collecting':
            self.reference_job['status']='failed';self.reference_job['message']=reason
        if self.active and self.active['status']=='recording':
            self.active['status']='interrupted';self.active['interruption']=reason

    def snapshot(self):
        current=None
        if self.active:
            current={k:self.active[k] for k in ('id','name','status','started_utc','sample_count','sample_rate_hz','capture_mode')}
            current['duration_seconds']=self.active['sample_count']/max(1,self.active['sample_rate_hz'])
            current['interruption']=self.active.get('interruption')
        job=None
        if self.reference_job:
            job={k:v for k,v in self.reference_job.items() if k not in ('energy','target_samples','collected_samples')}
            job['progress']=min(1,self.reference_job['collected_samples']/self.reference_job['target_samples'])
        return dict(active=current,reference=self.reference,reference_job=job,last_saved_id=self.last_saved,
                    persistent=self.store.persistent,hardware_actions_enabled=False)

    def start(self, name, latest, profile_config, profile_revision):
        if self.active: raise ValueError('Finish the current soundcheck before starting another')
        if self.reference_job and self.reference_job['status']=='collecting':raise ValueError('Wait for the quiet reference to finish before starting a soundcheck')
        if not isinstance(name,str) or not name.strip() or len(name)>120: raise ValueError('Provide a soundcheck name (1-120 characters)')
        self.active=dict(schema='soundpilot.soundcheck.v1',id=uuid.uuid4().hex,name=name.strip(),status='recording',
            started_utc=utc(),capture_mode=latest['capture_mode'],sample_rate_hz=latest['sample_rate_hz'],
            capture_identity=clone(latest.get('capture_identity',{'kind':'not_supplied','hardware_verified':False})),
            profile_revision=profile_revision,profile_config=clone(profile_config),
            labels=[c['label'] for c in latest['channels']],sample_count=0,channels={},timeline=[],
            timeline_truncated=False,active_alerts=[],reference=clone(self.reference),hardware_actions_enabled=False)
        return self.snapshot()

    def start_reference(self, seconds, confirmed, latest):
        if self.active: raise ValueError('Collect the quiet reference before starting the soundcheck')
        if confirmed is not True: raise ValueError('Declare the intended sources quiet before collecting a reference')
        if isinstance(seconds,bool) or not isinstance(seconds,(int,float)) or not math.isfinite(seconds) or not 1<=seconds<=10:
            raise ValueError('Reference duration must be 1-10 seconds')
        if self.reference_job and self.reference_job['status']=='collecting': raise ValueError('A reference is already being collected')
        n=len(latest['channels']);rate=latest['sample_rate_hz']
        self.reference=None
        self.reference_job=dict(status='collecting',message='Operator declared quiet; this is not independently verified.',
            duration_seconds=seconds,rate=rate,channels=n,capture_mode=latest['capture_mode'],
            target_samples=round(rate*seconds),collected_samples=0,energy=[0.]*n)

    def on_frame(self, frames, payload, now):
        rate=payload['sample_rate_hz'];n=len(payload['channels']);duration=len(frames)/rate
        signature=(rate,n,tuple(c['label'] for c in payload['channels']))
        if (self.signature is not None and signature!=self.signature) or (self.last_at is not None and (now<self.last_at or now-self.last_at>max(.75,duration*3))):
            self.interrupt('Capture continuity or channel layout changed')
        self.signature=signature;self.last_at=now
        job=self.reference_job
        if job and job['status']=='collecting':
            if rate!=job['rate'] or n!=job['channels']:
                self.interrupt('Reference layout changed')
            elif any(c['near_full_scale_samples'] for c in payload['channels']):
                self.reference=None;job['status']='failed';job['message']='Reference contains near-full-scale samples; collect a controlled quiet reference again'
            else:
                used=min(len(frames),job['target_samples']-job['collected_samples'])
                energy=np.sum(np.asarray(frames[:used],dtype=np.float64)**2,axis=0)
                job['energy']=[a+float(b) for a,b in zip(job['energy'],energy)]
                job['collected_samples']+=used
                if job['collected_samples']==job['target_samples']:
                    job['status']='complete'
                    self.reference=dict(kind='operator_declared_quiet',captured_utc=utc(),capture_mode=job['capture_mode'],
                        sample_rate_hz=rate,sample_count=job['collected_samples'],labels=list(signature[2]),
                        rms_dbfs=[dbfs(math.sqrt(e/job['collected_samples'])) for e in job['energy']],
                        independently_verified_quiet=False)
        if self.reference:
            payload['reference_comparison']=[dict(channel=c['channel'],reference_rms_dbfs=round(ref,2),
                current_rms_dbfs=c['rms_dbfs'],level_above_reference_db=None if ref<=-110 else round(c['rms_dbfs']-ref,2),
                reference_is_digital_silence=ref<=-110,
                interpretation='Level difference, not an SNR or sound-quality score')
                for c,ref in zip(payload['channels'],self.reference['rms_dbfs'])]
        session=self.active
        if not session or session['status']!='recording':return
        if session['sample_count']/rate>=900:
            session['status']='ready_to_finish';return
        session['sample_count']+=len(frames)
        block_energy=np.sum(np.asarray(frames,dtype=np.float64)**2,axis=0)
        for c in payload['channels']:
            key=str(c['channel'])
            row=session['channels'].setdefault(key,dict(channel=c['channel'],label=c['label'],
                peak_dbfs=-120.,energy=0.,near_full_scale_samples=0,alert_exposure_seconds={}))
            row['peak_dbfs']=max(row['peak_dbfs'],c['peak_dbfs'])
            row['energy']+=float(block_energy[c['channel']-1])
            row['near_full_scale_samples']+=c['near_full_scale_samples']
        current=[]
        for alert in payload['diagnostics']:
            key=str(alert['channel']);code=alert['code'];current.append(alert['id'])
            counts=session['channels'][key]['alert_exposure_seconds'];counts[code]=counts.get(code,0.)+duration
            if alert['id'] not in session['active_alerts']:
                if len(session['timeline'])<200:
                    session['timeline'].append(dict(at_sample=session['sample_count'],channel=alert['channel'],code=code,severity=alert['severity']))
                else:session['timeline_truncated']=True
        session['active_alerts']=current

    def finish(self, key, notes, feedback):
        if not self.active:
            if key==self.last_saved:return self.store.report(key)
            raise ValueError('No matching active soundcheck')
        if key!=self.active['id']:raise ValueError('Soundcheck changed; refresh before finishing')
        if not isinstance(notes,str) or len(notes)>2000:raise ValueError('Notes must be at most 2000 characters')
        if not isinstance(feedback,list) or len(feedback)>32:raise ValueError('Feedback must be a list of at most 32 participants')
        for f in feedback:
            if (not isinstance(f,dict) or set(f)!={'name','mix','comment'} or
                any(not isinstance(f[k],str) for k in f) or not f['name'].strip() or len(f['name'])>80 or len(f['mix'])>80 or len(f['comment'])>500):
                raise ValueError('Invalid musician/audience feedback')
        if self.active['sample_count']==0:raise ValueError('No audio blocks collected; keep the soundcheck open or cancel it')
        report=clone(self.active);report.pop('active_alerts',None)
        report['finished_utc']=utc();report['operator_notes']=notes;report['feedback']=clone(feedback)
        report['duration_seconds']=report['sample_count']/report['sample_rate_hz']
        report['status']='interrupted' if report['status']=='interrupted' else 'completed'
        for row in report['channels'].values():
            row['rms_dbfs']=round(dbfs(math.sqrt(row.pop('energy')/report['sample_count'])),2)
            row['alert_exposure_seconds']={k:round(v,4) for k,v in row['alert_exposure_seconds'].items()}
        self.store.save_session(report)
        self.last_saved=report['id'];self.active=None
        return report


def compare_reports(before, after):
    reasons=[]
    for key in ('capture_mode','capture_identity','sample_rate_hz','labels','profile_config'):
        if before.get(key)!=after.get(key):reasons.append(f'{key} differs')
    if before.get('status')!='completed' or after.get('status')!='completed':reasons.append('A session was interrupted')
    if reasons:return dict(comparable=False,reasons=reasons,channels=[],quality_score=None)
    rows=[]
    for key,b in before['channels'].items():
        a=after['channels'].get(key)
        if a is None: return dict(comparable=False,reasons=['Channel set differs'],channels=[],quality_score=None)
        rows.append(dict(channel=b['channel'],label=b['label'],peak_delta_db=round(a['peak_dbfs']-b['peak_dbfs'],2),
                         rms_delta_db=round(a['rms_dbfs']-b['rms_dbfs'],2),
                         before_near_full_scale_samples=b['near_full_scale_samples'],after_near_full_scale_samples=a['near_full_scale_samples']))
    return dict(comparable=True,reasons=[],channels=rows,quality_score=None,
                interpretation='Digital level differences only; not proof of a better mix or equal performance content.')
