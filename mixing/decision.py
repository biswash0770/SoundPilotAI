"""Deterministic candidate generator. It never writes a mixer."""
from hearing.features import describe

BLOCKERS={'CLIPPING_PATTERN','NEAR_FULL_SCALE','DC_OFFSET','POSSIBLE_FEEDBACK','HUM_PATTERN'}

def decide(packet, output, virtual_state):
    proposals=[];refusals=[];diagnoses=packet['measurement']['diagnostics']
    features=describe(output,packet['rate'])['channels']
    for row in features:
        ch=row['channel'];source=packet['profiles'].get(str(ch),'unknown')
        alerts=[a for a in diagnoses if a['channel']==ch];codes={a['code'] for a in alerts}
        if codes&BLOCKERS:
            refusals.append(dict(channel=ch,reason='Input clipping, DC, hum or possible feedback requires source/operator investigation; downstream virtual processing cannot establish or repair the cause.',codes=sorted(codes)));continue
        if source=='unknown':
            refusals.append(dict(channel=ch,reason='Assign the source manually before a tonal/dynamics experiment.',codes=sorted(codes)));continue
        if row['rms_dbfs'] < -70:
            refusals.append(dict(channel=ch,reason='Insufficient active signal; no automatic gain increase.',codes=sorted(codes)));continue
        state=next(c for c in virtual_state['channels'] if c['channel']==ch)
        bands=row['bands'];low=sum(b['energy_ratio'] for b in bands if b['high_hz']<=250);high=sum(b['energy_ratio'] for b in bands if b['low_hz']==2000)
        parameter=objective=None
        if row['peak_dbfs']> -1:
            parameter='fader_db';objective='peak_dbfs'
        elif 'LOW_FREQUENCY_DOMINANCE' in codes and source not in ('bass','drums') and low>.65:
            parameter='eq_low_db';objective='low_ratio'
        elif 'POSSIBLE_HARSHNESS' in codes and source not in ('drums','keyboard') and high>.55:
            parameter='eq_high_db';objective='high_ratio'
        elif row['crest_db']>18 and row['peak_dbfs']>-30 and state['comp_threshold_db']> -36:
            parameter='comp_threshold_db';objective='crest_db'
        if parameter:
            step=2. if parameter.startswith('eq_') else 3.
            proposals.append(dict(channel=ch,parameter=parameter,from_value=state[parameter],to_value=state[parameter]-step,
                expected_revision=virtual_state['revision'],objective=objective,rule_confidence=.9,
                confidence_kind='deterministic_rule_applicability_not_cause_probability',
                source_profile=source,evidence=row,diagnostic_codes=sorted(codes),
                explanation='Bounded virtual experiment to reduce '+objective+'. Source cause and subjective preference remain unconfirmed.'))
        elif codes:refusals.append(dict(channel=ch,reason='No supported corrective action is justified by this pattern; investigate the source and listening context.',codes=sorted(codes)))
    return dict(proposals=proposals,refusals=refusals,measured_features=features)
