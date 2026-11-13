"""Operator-supplied equipment and connection rules, never manufacturer certification."""
import math
from urllib.parse import urlsplit

CATEGORIES=('digital_mixer','audio_interface','stage_box','microphone','di_box','acoustic_guitar','electric_guitar','guitar_processor','guitar_amplifier','bass_guitar','keyboard','acoustic_drums','electronic_drums','main_speaker','subwoofer','power_amplifier','speaker_processor','stage_monitor','iem_system','wireless_microphone')
SOURCES=('unknown','vocals','speech','drums','bass','guitar','keyboard')
CONNECTORS=('xlr_mic','balanced_line','unbalanced_line','instrument_hiz','speaker_power','digital_link','usb_audio','acoustic')

def text(value,label,limit=160,empty=False):
    if not isinstance(value,str) or len(value)>limit or (not empty and not value.strip()):raise ValueError('Invalid '+label)
    return value.strip()

def number(value,label,low=0,high=100000):
    if type(value)not in (int,float) or not math.isfinite(value) or not low<value<=high:raise ValueError('Invalid '+label)
    return float(value)

def validate_device(d):
    if not isinstance(d,dict) or set(d)!={'id','category','manufacturer','model','label','connections','specs','manual_url','specs_reviewed'}:raise ValueError('Invalid equipment fields')
    for k in ('id','manufacturer','model','label'):text(d[k],k)
    if d['category'] not in CATEGORIES or not isinstance(d['connections'],list) or not 1<=len(d['connections'])<=8 or any(c not in CONNECTORS for c in d['connections']):raise ValueError('Choose equipment category and documented connections')
    if not isinstance(d['specs'],dict) or len(d['specs'])>30 or type(d['specs_reviewed'])is not bool:raise ValueError('Invalid equipment specifications')
    if any(not isinstance(k,str) or len(k)>80 or type(v)not in (str,int,float,bool) or (type(v)in (int,float) and not math.isfinite(v)) or (isinstance(v,str) and len(v)>500) for k,v in d['specs'].items()):raise ValueError('Specifications require short finite values')
    text(d['manual_url'],'manual URL',1000,empty=True)
    if d['manual_url']:
        u=urlsplit(d['manual_url'])
        if u.scheme!='https' or not u.netloc or u.username or u.password:raise ValueError('Use an HTTPS manufacturer manual URL without credentials')
    if d['specs_reviewed'] and not d['manual_url']:raise ValueError('Record manufacturer documentation before marking specs reviewed')
    return d


def patch_advice(device,connector,input_kind,di_present):
    if connector not in device['connections'] or input_kind not in ('mic','line','digital') or type(di_present)is not bool:raise ValueError('Connection does not match recorded device or input type')
    blocked=[];steps=[]
    if connector=='speaker_power':blocked.append('Never connect a power-amplifier/speaker output directly to mixer mic or line inputs. Use only a manufacturer-approved isolated interface/load solution.')
    elif connector=='instrument_hiz':
        if not di_present:blocked.append('High-impedance instrument connection needs a confirmed suitable DI or high-impedance input; this wizard supports the DI-to-mic route.')
        if input_kind!='mic':blocked.append('DI route requires the confirmed mixer microphone input; do not guess line/instrument compatibility.')
        steps=['Instrument → suitable DI instrument input → balanced XLR → mixer mic input.','Confirm DI power/pad/ground-lift instructions in its manual. Never disconnect protective earth.']
    elif connector=='xlr_mic':
        if input_kind!='mic':blocked.append('Confirm a compatible microphone preamp path; XLR shape alone does not establish level compatibility.')
        steps=['Microphone / wireless receiver with verified mic-level output → appropriate cable → confirmed mic input.','Identify condenser/active DI requirements from documentation; phantom power is never changed here.']
    elif connector in ('balanced_line','unbalanced_line'):
        if input_kind=='mic' and not di_present:blocked.append('Line output into microphone input requires a verified appropriate DI/pad path.')
        if input_kind=='digital':blocked.append('Analog line is not a digital link.')
        steps=['Source line output → verified line input, or suitable DI → mic input.','For long unbalanced runs, verify balanced conversion/DI with the source and DI manuals.']
    elif connector in ('digital_link','usb_audio'):
        if input_kind!='digital':blocked.append('Digital source requires a verified compatible digital input and clock/rate configuration.')
        steps=['Verify protocol, supported devices, clock and patch on both endpoints. Connector shape does not prove compatibility.']
    else:blocked.append('Acoustic instruments need an identified microphone or pickup path before patching.')
    return dict(blocked=blocked,steps=steps,control_scope='physical guidance only',hardware_writes_enabled=False)


def pa_compatibility(speaker,amp=None,count=1):
    validate_device(speaker)
    if speaker['category'] not in ('main_speaker','subwoofer','stage_monitor'):raise ValueError('Choose a speaker/subwoofer/monitor profile')
    problems=[];unknown=[];facts={};spec=speaker['specs']
    if type(count)is not int or not 1<=count<=4:raise ValueError('One to four identical parallel cabinets only')
    if not speaker['specs_reviewed']:unknown.append('Speaker specifications and manufacturer manual not reviewed')
    if type(spec.get('powered'))is not bool:unknown.append('Powered/passive status unknown')
    elif spec['powered']:
        if amp:problems.append('Powered speaker takes its documented signal-level input, not an external power-amplifier output')
        if count!=1:unknown.append('Parallel loading calculation does not apply to powered-speaker signal links')
    elif not amp:unknown.append('Passive speaker requires a documented amplifier channel and protection plan')
    else:
        validate_device(amp)
        if amp['category']!='power_amplifier':raise ValueError('Choose a power amplifier')
        if not amp['specs_reviewed']:unknown.append('Amplifier specifications not reviewed')
        a=amp['specs']
        try:
            nominal=number(spec.get('nominal_ohms'),'speaker nominal impedance',high=64);load=nominal/count
            minimum=number(a.get('minimum_load_ohms'),'amplifier minimum load',high=64)
            facts.update(nominal_parallel_load_ohms=load,minimum_amp_load_ohms=minimum)
            if load<minimum:problems.append('Nominal parallel load is below the amplifier minimum load')
            rated_load=number(a.get('rated_load_ohms'),'amplifier rated load',high=64)
            power=number(a.get('continuous_watts_per_channel'),'amplifier continuous power');speaker_power=number(spec.get('continuous_watts'),'speaker continuous power')
            if abs(rated_load-load)>.01:unknown.append('No amplifier power rating at the calculated load; do not interpolate an approval')
            else:
                facts.update(amp_continuous_watts_per_cabinet=power/count,speaker_continuous_watts=speaker_power)
                if power/count>speaker_power:unknown.append('Amplifier can exceed the speaker continuous rating; manufacturer-approved limiter/protection engineering is required')
            if a.get('mode')!='stereo':unknown.append('Only independent stereo-channel ratings are assessed; bridged/series configurations require specialist review')
        except ValueError as exc:unknown.append(str(exc))
    unknown.append('Confirm actual impedance behavior, manufacturer preset, crossover, protection/limiter, cabling, polarity, alignment and calibrated measurement with a competent operator')
    return dict(status='blocked' if problems else 'review_required',problems=problems,unverified=unknown,facts=facts,
        approved_for_operation=False,automatic_adjustments=False,knob_percentage=None,
        controls=dict(amplifier_gain='human_only',crossover='safety_critical_manual',limiter='safety_critical_manual',delay='measurement_required',monitor_iem='human_only'))


def gain_assessment(measurement,channel,confirmed_performance):
    if confirmed_performance is not True:raise ValueError('Ask the musician to perform at the expected level and confirm before assessing gain')
    if type(channel)is not int:raise ValueError('Invalid capture channel')
    row=next((r for r in measurement['channels'] if r['channel']==channel),None)
    if row is None:raise ValueError('Capture channel unavailable')
    headroom=-row['peak_dbfs'];codes=[a['code'] for a in measurement['diagnostics'] if a['channel']==channel]
    return dict(channel=channel,peak_dbfs=row['peak_dbfs'],rms_dbfs=row['rms_dbfs'],crest_db=row['crest_db'],digital_headroom_db=headroom,diagnostic_codes=codes,
        suggested_action='Investigate input clipping/source path; a fader or downstream trim cannot repair clipped input' if row['near_full_scale_samples'] else 'Verify source activity and patch; do not automatically raise gain' if row['rms_dbfs']< -55 else 'Review measured headroom over representative performance; no universal gain target is inferred',
        analog_preamp_change=None,digital_trim_change=None,fader_change=None,
        limitation='Snapshot of a digital capture tap; tap location, source level and analog headroom require operator verification. Not a complete performance maximum.')
