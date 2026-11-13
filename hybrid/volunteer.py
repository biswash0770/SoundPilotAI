"""Read-only preparation summary; no diagnosis or readiness is invented from a checkbox."""
def summary(s,snapshot,qualified):
    rows=[];measurement=snapshot.get('measurement') or {};current={r['channel']:r for r in measurement.get('channels',[])}
    for patch in s['patches']:
        ch=patch['capture_channel'];meter=current.get(ch);alerts=[a for a in measurement.get('diagnostics',[]) if a['channel']==ch]
        status='missing_input' if meter is None else 'historical' if snapshot['stale'] else 'label_mismatch' if meter['label']!=patch['capture_label'] else 'signal_present' if meter['rms_dbfs']> -55 else 'quiet_or_inactive'
        rows.append(dict(channel=ch,device_id=patch['device_id'],source_profile=patch['source_profile'],scope=patch['scope'],status=status,
            peak_dbfs=None if meter is None else meter['peak_dbfs'],rms_dbfs=None if meter is None else meter['rms_dbfs'],diagnoses=alerts,
            gain_saved=str(ch)in s['gain'],physical_wiring_verified=False))
    if s['handoff_id']:next_step='Soundcheck handed over. Review unresolved items with the sound team before starting another session.'
    elif not s['devices']:next_step='Start with two equipment profiles: your mixer and one microphone or instrument.'
    elif not s['patches']:next_step='Choose one source and save its cable, mixer input and computer capture assignment. Use Simulation scope for demo audio.'
    elif not qualified:next_step='Review the source mode and current setup, then qualify this backend run. Saved confirmations are not fresh hardware evidence.'
    elif s['stage']in (1,2):next_step='Ask one performer at a time for their expected performance level. Capture three seconds and save each assigned channel, or explain what remains deferred.'
    elif s['stage']==3:next_step='Open AI Mixing Intelligence for a bounded virtual experiment; review measured results and refusals.'
    elif s['stage']==4:next_step='Review main/sub/amp/processor details, manufacturer protection settings and measurement prerequisites in PA System Setup.'
    else:next_step='Record the current stage review or a clear deferral reason, then continue. Physical checks remain the operator’s responsibility.'
    return dict(next_step=next_step,completed_stages=7 if s['handoff_id']else s['stage'],total_stages=7,
        channel_checks=rows,unresolved=s['unresolved'],capture_source=snapshot['source'],measurement_stale=snapshot['stale'],
        limitation='Signal presence and matching labels do not prove physical wiring, source recognition, intelligibility or safe room level.')
