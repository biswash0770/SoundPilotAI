"""Independent fail-closed policy. No decision-engine imports or physical writes."""
import math
# Safety policy is defined independently of candidate generation and adapter claims.
LIMITS={'fader_db':(-60.,0.,3.),'eq_low_db':(-6.,0.,2.),'eq_high_db':(-6.,0.,2.),'comp_threshold_db':(-36.,0.,3.)}

class SafetyError(ValueError):pass

class SafetyController:
    def __init__(self,clock):
        self.clock=clock;self.armed=False;self.used=set();self.last={};self.count=0;self.total={}
    def arm(self,authorized):
        if authorized is not True:raise SafetyError('Explicit virtual automation authorization required')
        self.armed=True
    def stop(self):self.armed=False
    def validate(self,p,packet,state,capabilities,mapping,measured):
        required={'channel','parameter','from_value','to_value','expected_revision','objective','rule_confidence','confidence_kind','source_profile','evidence','diagnostic_codes','explanation'}
        if not isinstance(p,dict) or set(p)!=required:raise SafetyError('Unexpected recommendation fields')
        if not self.armed or state['stopped']:raise SafetyError('Automation stopped; operator must arm explicitly')
        if state.get('simulation_only')is not True or state.get('hardware_writes_enabled')is not False:raise SafetyError('Physical or ambiguous mixer state refused')
        if capabilities.get('device_kind')!='virtual' or capabilities.get('hardware_writes_enabled') is not False:raise SafetyError('Only the virtual adapter is permitted')
        age=self.clock()-packet['received_at']
        if not math.isfinite(age) or not 0<=age<=2 or not packet.get('quality_ok'):raise SafetyError('Missing, stale or incomplete measurements')
        ch=p['channel'];parameter=p['parameter']
        if type(ch)is not int or not isinstance(parameter,str) or parameter not in LIMITS or parameter not in capabilities.get('parameters',{}):raise SafetyError('Unsupported channel or parameter')
        if ch not in mapping or mapping[ch]!=packet['mapping_identity']:raise SafetyError('Input-to-virtual mapping is not verified for this source/configuration')
        rows={r['channel']:r for r in state['channels']}
        if ch not in rows or not rows[ch]['verified']:raise SafetyError('Virtual patch unverified')
        if type(p['expected_revision'])is not int or p['expected_revision']!=state['revision']:raise SafetyError('Manual change or conflicting revision')
        for k in ('from_value','to_value','rule_confidence'):
            if type(p[k])not in (int,float) or not math.isfinite(p[k]):raise SafetyError('Invalid recommendation numbers')
        if p['rule_confidence']<.85 or p['confidence_kind']!='deterministic_rule_applicability_not_cause_probability':raise SafetyError('Insufficient rule applicability; this is not a causal probability')
        if p['source_profile']!=packet['profiles'].get(str(ch),'unknown') or p['source_profile']=='unknown':raise SafetyError('Unassigned or changed source profile')
        if any(a['channel']==ch and a['code'] in {'CLIPPING_PATTERN','NEAR_FULL_SCALE','DC_OFFSET','POSSIBLE_FEEDBACK','HUM_PATTERN'} for a in packet['measurement']['diagnostics']):raise SafetyError('Input problem or ambiguous feedback blocks automatic correction')
        if not measured or p['evidence']!=measured:raise SafetyError('Evidence does not match independently measured model output')
        codes={a['code'] for a in packet['measurement']['diagnostics'] if a['channel']==ch}
        low=sum(b['energy_ratio'] for b in measured['bands'] if b['high_hz']<=250)
        high=sum(b['energy_ratio'] for b in measured['bands'] if b['low_hz']==2000)
        eligible={'fader_db':measured['peak_dbfs']>-1,
            'eq_low_db':'LOW_FREQUENCY_DOMINANCE' in codes and low>.65 and p['source_profile'] not in ('bass','drums'),
            'eq_high_db':'POSSIBLE_HARSHNESS' in codes and high>.55 and p['source_profile'] not in ('drums','keyboard'),
            'comp_threshold_db':measured['crest_db']>18 and measured['peak_dbfs']>-30}
        if not eligible[parameter]:raise SafetyError('Independent evidence policy does not support the proposed correction')
        allowed={'fader_db':'peak_dbfs','eq_low_db':'low_ratio','eq_high_db':'high_ratio','comp_threshold_db':'crest_db'}
        if p['objective']!=allowed[parameter]:raise SafetyError('Unsupported objective')
        lo,hi,step=LIMITS[parameter];old=rows[ch][parameter];new=p['to_value']
        if p['from_value']!=old or not lo<=new<=hi or not 0<old-new<=step:raise SafetyError('Hard range/step or attenuation-only policy rejected proposal')
        key=(packet['evidence_id'],ch,parameter)
        if key in self.used or self.count>=6 or self.total.get((ch,parameter),0)+old-new>6:raise SafetyError('Repeated evidence or session adjustment budget exhausted; restart with review, not re-arm')
        if self.clock()-self.last.get(ch,-1e30)<2:raise SafetyError('Per-channel cooldown: wait at least two seconds')
        return key
    def record(self,key,p):
        self.used.add(key);self.count+=1;self.last[p['channel']]=self.clock()
        k=(p['channel'],p['parameter']);self.total[k]=self.total.get(k,0)+p['from_value']-p['to_value']
