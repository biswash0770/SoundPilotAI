/* Virtual-only autonomous experiments. All decisions are enforced again in Python. */
(() => {
  'use strict';
  const $=id=>document.getElementById(id);if(!$('mixAnalyze'))return;
  const node=(tag,text)=>{const n=document.createElement(tag);n.textContent=text;return n;};
  const request=(p,o)=>globalThis.SoundPilotConnection?globalThis.SoundPilotConnection.request(p,o):fetch(p,o);
  let state=null,epoch=0,run=0,timer=null,cycleActive=false;
  function publish(){if(typeof CustomEvent!=='undefined')window.dispatchEvent(new CustomEvent('soundpilot:mixing',{detail:{state,active:cycleActive}}));}
  const say=t=>{$('mixNotice').textContent=t;};
  function halt(){run++;clearTimeout(timer);timer=null;cycleActive=false;publish();}
  async function api(body){
    const e=epoch;let options={cache:'no-store',signal:AbortSignal.timeout(5000)};
    if(body){
      const response=await request('/api/simulation',options);if(!response.ok)throw Error('Local backend unavailable');
      const token=(await response.json()).csrf_token;if(e!==epoch)throw Error('Backend changed; refresh');
      options={...options,method:'POST',headers:{'Content-Type':'application/json','X-SoundPilot-Token':token},body:JSON.stringify(body)};
    }
    const r=await request('/api/mixing',options);let v;try{v=await r.json();}catch{throw Error('Mixing service unavailable; start the v0.8 backend');}
    if(e!==epoch)throw Error('Backend changed; refresh');if(!r.ok)throw Error(v.error||'Virtual controller refused');
    if(v.schema!=='soundpilot.mixing.v1'||v.simulation_only!==true||v.hardware_writes_enabled!==false)throw Error('Unsupported virtual-only service');
    state=v;render();return v;
  }
  async function safe(work){try{return await work();}catch(e){halt();say(e.message);$('mixStatus').textContent='REVIEW REQUIRED · '+e.message;return null;}}
  function lines(id,rows){$(id).replaceChildren(...rows.map(t=>node('p',t)));}
  function render(){
    if(!state)return;const p=state.preview;
    $('mixStatus').textContent=state.status.toUpperCase()+' · VIRTUAL ONLY'+(p?.evidence_stale?' · PREVIEW HISTORICAL':'');
    $('mixBudget').textContent=`${state.budget.used}/${state.budget.limit} session attempts used. ≤3 dB fader/dynamics; ≤2 dB EQ per action. Two-second channel cooldown. No repeated evidence. Restarting/re-arming is not a way to validate sound quality.`;
    lines('mixMapping',p?p.input_mapping.map(r=>`Input ${r.input_channel} · ${r.input_label} → virtual ${r.virtual_channel}; assigned ${r.source_profile}`):['Analyze a source to review the virtual map.']);
    lines('mixDiagnoses',p?p.diagnoses.map(a=>`Input ${a.channel} · ${a.code} · ${a.severity}: ${a.observation} ${a.frequency_range_hz.join('–')} Hz. Evidence: ${a.evidence.map(e=>e.metric+'='+e.value+' '+e.unit).join('; ')}. Cause: ${a.possible_cause} Confidence: ${a.confidence.cause}; no calibrated causal probability.`):[]);
    lines('mixFeatures',p?p.measured_features.map(r=>`Modeled channel ${r.channel}: crest ${r.crest_db.toFixed(2)} dB; short-window envelope spread ${r.envelope_p95_minus_p10_db.toFixed(2)} dB; rising envelope steps ${r.rising_10ms_steps_over_6db}; RMS relative to loudest input ${r.relative_to_loudest_input_db.toFixed(2)} dB. Bands: ${r.bands.map(b=>b.low_hz+'–'+b.high_hz+' Hz '+(100*b.energy_ratio).toFixed(1)+'%').join('; ')}.`):[]);
    if(p){const info=node('p',p.noise_floor_reference?'Conditional quiet-reference background estimate: '+JSON.stringify(p.noise_floor_reference):'No qualified quiet reference: noise floor is not inferred from active programme audio.');$('mixFeatures').appendChild(info);}
    lines('mixProposals',p?p.proposals.map(r=>`Input ${r.channel} · ${r.parameter}: ${r.from_value} → ${r.to_value} dB. ${r.explanation} Rule applicability ${r.rule_confidence}; this is not a validated probability or proof of a fault.`):[]);
    lines('mixRefusals',p?p.refusals.map(r=>`Input ${r.channel}: ${r.reason}`):[]);
    $('mixVirtualState').replaceChildren(...state.mixer.channels.filter(c=>c.verified).map(c=>{const n=node('div',`Virtual ${c.channel} · ${c.label}: fader ${c.fader_db} dB; low EQ ${c.eq_low_db} dB; high-mid EQ ${c.eq_high_db} dB; compressor threshold ${c.comp_threshold_db} dB`);n.className='channel';return n;}));
    const r=state.last_result;
    $('mixComparison').textContent=!r?'No validated virtual trial yet.':r.status==='accepted_virtual'?`Modeled result accepted · Input ${r.channel} · ${r.parameter||'parameter'} ${r.virtual_change?.from_value??'—'} → ${r.virtual_change?.to_value??'—'} dB · ${r.objective}: ${r.before[r.objective].toFixed(3)} → ${r.after[r.objective].toFixed(3)}. Peak ${r.before.peak_dbfs.toFixed(2)} → ${r.after.peak_dbfs.toFixed(2)} dBFS; RMS ${r.before.rms_dbfs.toFixed(2)} → ${r.after.rms_dbfs.toFixed(2)} dBFS. ${r.interpretation}`:`Trial rejected: ${r.reason}. Rollback ${r.rollback}. Automation stopped.`;
    const current=$('mixSnapshots').value;$('mixSnapshots').replaceChildren(...state.snapshots.map(id=>{const n=node('option',id);n.value=id;return n;}));if(state.snapshots.includes(current))$('mixSnapshots').value=current;
    lines('mixAudit',state.audit.slice().reverse().map(a=>`${a.event}: ${JSON.stringify(a.details)}`));publish();
  }
  $('mixRefresh').onclick=()=>safe(()=>api());
  $('mixAnalyze').onclick=()=>safe(async()=>{halt();$('mixMapConsent').checked=false;await api({action:'preview',source:$('mixSource').value});say('Review the evidence and input-to-virtual mapping. Synthetic labels describe fixture assignments, not recognized instruments.');});
  $('mixSource').onchange=()=>safe(async()=>{halt();$('mixMapConsent').checked=false;$('mixAutoConsent').checked=false;if(state)await api({action:'stop'});say('Source changed. Analyze again and verify the new mapping before arming.');});
  $('mixVerify').onclick=()=>safe(async()=>{if(!$('mixMapConsent').checked||!state?.preview)throw Error('Analyze and confirm the current input-to-virtual map first');await api({action:'verify_mapping',preview_id:state.preview.id,authorized:true});say('Virtual mapping reviewed. Physical routing is still unverified.');});
  $('mixArm').onclick=()=>safe(async()=>{if(!$('mixAutoConsent').checked)throw Error('Explicit virtual automation authorization required');await api({action:'arm',authorized:true});say('Virtual automation armed. Each cycle chooses at most one bounded, independently checked experiment.');});
  async function cycle(){if(!state||state.status!=='armed_virtual'||state.source!==$('mixSource').value)throw Error('Analyze the selected source and arm virtual automation first');cycleActive=true;publish();let r;try{r=await api({action:'cycle'});}finally{cycleActive=false;publish();}say(r.last_result?.status==='accepted_virtual'?'Virtual experiment completed; read the modeled comparison.':'Virtual trial stopped; review safety and rollback details.');return r;}
  $('mixCycle').onclick=()=>safe(async()=>{halt();await cycle();});
  $('mixRun').onclick=()=>safe(async()=>{halt();const id=run;let remaining=3;const step=async()=>{if(id!==run)return;try{const r=await cycle();if(r.last_result?.status!=='accepted_virtual'){halt();return;}if(--remaining>0)timer=setTimeout(step,2500);else say('Bounded run finished. Review results before another run.');}catch(e){halt();say(e.message);$('mixStatus').textContent='REVIEW REQUIRED';}};await step();});
  $('mixStop').onclick=()=>safe(async()=>{halt();await api({action:'stop'});$('mixAutoConsent').checked=false;say('Virtual automation stopped. Python capture and physical equipment are separate.');});
  $('mixOverride').onclick=()=>safe(async()=>{halt();await api({action:'override'});say('Manual override latched. Continue with manual virtual controls; restart Python to permit AI automation again.');});
  $('mixSnapshot').onclick=()=>safe(()=>api({action:'snapshot'}));
  $('mixRestore').onclick=()=>safe(async()=>{halt();if(!state||!$('mixSnapshots').value||!confirm('Restore the selected virtual snapshot? No physical settings are affected.'))return;await api({action:'restore',snapshot_id:$('mixSnapshots').value,expected_revision:state.mixer.revision,authorized:true});say('Virtual snapshot restored. AI automation is disarmed.');});
  $('mixExport').onclick=()=>safe(()=>{if(!state)throw Error('Refresh state first');const u=URL.createObjectURL(new Blob([JSON.stringify(state,null,2)],{type:'application/json'}));const a=node('a','');a.href=u;a.download='soundpilot-v08-virtual-audit.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);});
  window.addEventListener('soundpilot:pane',e=>{if(e.detail==='mixing')safe(()=>api());else halt();});
  window.addEventListener('soundpilot:backendchange',()=>{epoch++;halt();state=null;$('mixMapConsent').checked=false;$('mixAutoConsent').checked=false;$('mixStatus').textContent='DISCONNECTED · REFRESH REQUIRED';say('Backend changed; previous evidence and authorization are historical.');for(const id of ['mixMapping','mixDiagnoses','mixFeatures','mixProposals','mixRefusals','mixVirtualState','mixComparison','mixAudit'])$(id).replaceChildren();});
  window.addEventListener('pagehide',()=>{epoch++;halt();});
  window.addEventListener('soundpilot:measurement',e=>{if(!$('liveDescriptors'))return;const rows=e.detail.audio_features?.channels;$('liveDescriptors').textContent=rows?rows.map(r=>`Input ${r.channel}: ${r.window_seconds.toFixed(3)} s block; crest ${r.crest_db.toFixed(2)} dB; envelope spread ${r.envelope_p95_minus_p10_db.toFixed(2)} dB; rising 10 ms envelope steps ${r.rising_10ms_steps_over_6db}; relative RMS ${r.relative_to_loudest_input_db.toFixed(2)} dB; bands ${r.bands.map(b=>b.low_hz+'–'+b.high_hz+' Hz '+(100*b.energy_ratio).toFixed(1)+'%').join('; ')}`).join(' · '):'No v0.8 audio descriptors in this measurement.';});
  window.addEventListener('soundpilot:status',e=>{if(e.detail.stale&&$('liveDescriptors'))$('liveDescriptors').textContent='Audio descriptors are historical or paused. Connect fresh measurements to continue.';});
  window.addEventListener('soundpilot:offline',()=>{if($('liveDescriptors'))$('liveDescriptors').textContent='Saved-file mode. Live descriptors are paused; use the recorded diagnostic report.';});
  // Global simulator Stop also stops AI automation at the backend; cancel scheduled UI cycles immediately.
  $('stopSimulation').addEventListener('click',halt);
  const roles=[['Lead vocals','vocals','Check one singer at a time using their normal performance level. Compare intelligibility and proximity; do not infer microphone gain from a quiet phrase.'],['Background vocals','vocals','Check each harmony microphone separately, then listen together. Record the singer’s monitor preference.'],['Acoustic guitar','guitar','Verify the DI/microphone path with an operator, then check strumming and quieter passages.'],['Electric guitar','guitar','Check the actual tone/pedal setup. Brightness and distortion may be intentional.'],['Bass guitar','bass','Confirm DI/amp source and normal playing. Low-frequency energy is expected; do not automatically remove it.'],['Keyboard','keyboard','Check patch changes and stereo assignment with the player; broadband/sustained content may be intentional.'],['Acoustic drums','drums','Check individual microphones then the kit together. Transients and broadband cymbals are expected.'],['Electronic drums','drums','Verify stereo or individual outputs and instrument level with the drummer.'],['Speech microphones','speech','Use normal speech and confirm intelligibility in several seats with a person.'],['Monitors and in-ears','unknown','Ask each musician to start at a comfortable controlled level. Record more/less requests in Sound DNA. This app cannot change sends, IEM limits or routing.']];
  if($('churchRole')){
    $('churchRole').replaceChildren(...roles.map((r,i)=>{const n=node('option',r[0]);n.value=String(i);return n;}));
    const guide=()=>{$('churchGuide').textContent=roles[Number($('churchRole').value)||0][2];};$('churchRole').onchange=guide;guide();
    $('churchAssign').onclick=async()=>{try{
      const role=roles[Number($('churchRole').value)];const ch=Number($('churchChannel').value);
      if(!role||!Number.isInteger(ch)||ch<1||ch>32)throw Error('Choose a role and input 1–32');
      const e=epoch;const conf=await request('/api/hearing/config',{cache:'no-store'});if(!conf.ok)throw Error('Source profile service unavailable');const c=await conf.json();
      const auth=await request('/api/simulation',{cache:'no-store'});if(!auth.ok)throw Error('Local backend unavailable');const token=(await auth.json()).csrf_token;
      if(e!==epoch)throw Error('Backend changed; retry');c.config.channels[String(ch)]=role[1];
      const response=await request('/api/hearing/config',{method:'POST',headers:{'Content-Type':'application/json','X-SoundPilot-Token':token},body:JSON.stringify({expected_revision:c.revision,expected_instance:c.instance_id,config:c.config}),signal:AbortSignal.timeout(5000)});
      if(!response.ok)throw Error((await response.json()).error||'Assignment refused');if(e!==epoch)throw Error('Backend changed; refresh');
      $('churchNotice').textContent=`Input ${ch} assigned ${role[1]} by the operator. No physical routing or mixer parameter changed.`;
    }catch(e){$('churchNotice').textContent=e.message;}};
  }
})();
