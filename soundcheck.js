/* Human-guided measurement sessions. No hardware-control commands are available. */
(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  if(!$('soundcheckWorkflow'))return;
  const D=SoundPilotData, request=(path,options)=>globalThis.SoundPilotConnection?globalThis.SoundPilotConnection.request(path,options):fetch(path,options);
  let config=null,state=null,lastReport=null,offset=0,epoch=0,timer,watching=false,feedback=[];
  const node=(tag,text)=>{const n=document.createElement(tag);n.textContent=text;return n;};
  const option=(v,text)=>{const n=node('option',text);n.value=String(v);return n;};
  function say(text){$('workflowNotice').textContent=text;if($('appNotice'))$('appNotice').textContent=text;}
  async function safe(work){try{await work();}catch(e){say(e.message);}}
  async function api(path,body){
    const started=epoch;
    let options={cache:'no-store',signal:AbortSignal.timeout(4000)};
    if(body!==undefined){
      const auth=await request('/api/simulation',options);
      if(!auth.ok)throw Error('Backend unavailable. Check Dashboard and the Python --ui-origin setting.');
      const token=(await auth.json()).csrf_token;
      if(started!==epoch)throw Error('Backend changed; refresh before continuing');
      options={...options,method:'POST',headers:{'Content-Type':'application/json','X-SoundPilot-Token':token},body:JSON.stringify(body)};
    }
    const response=await request(path,options);
    if(!response.ok){let text=await response.text();try{text=JSON.parse(text).error||text;}catch{}throw Error(text||'Local backend request failed');}
    const result=await response.json();if(started!==epoch)throw Error('Backend changed; refresh before continuing');return result;
  }
  function download(name,obj){const url=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
  async function refreshConfig(){
    config=await api('/api/hearing/config');
    if(!config.config||config.hardware_actions_enabled!==false)throw Error('Unsupported source profile service');
    $('workflowSourceType').replaceChildren(...config.presets.map(p=>option(p,p)));
    selectSource();
    $('workflowAssignments').textContent=Object.entries(config.config.channels||{}).map(([ch,type])=>`Input ${ch}: ${type}`).join(' · ')||'All input source types are unknown. Labels never recognize instruments.';
  }
  function selectSource(){if(config)$('workflowSourceType').value=config.config.channels[String(Number($('workflowSourceChannel').value))]||'unknown';}
  $('workflowSourceChannel').onchange=selectSource;
  $('refreshProfiles').onclick=()=>safe(refreshConfig);
  $('saveSourceProfile').onclick=()=>safe(async()=>{
    if(!config)await refreshConfig();
    const ch=Number($('workflowSourceChannel').value);if(!Number.isInteger(ch)||ch<1||ch>32)throw Error('Choose input channel 1-32');
    const next=JSON.parse(JSON.stringify(config.config));next.channels[String(ch)]=$('workflowSourceType').value;
    if($('includeTeamContext').checked){
      const team=D.profile(D.read(localStorage,D.keys.profile,D.defaults));
      const musicians=readMusicians();
      next.context={...next.context,genre:team.genre,musician_preferences:{...(next.context?.musician_preferences||{}),team_sound_dna:team,musicians}};
    }
    config=await api('/api/hearing/config',{expected_revision:config.revision,expected_instance:config.instance_id,config:next});
    await refreshConfig();say('Source assignment saved locally. Diagnostic history/reference reset; no mixer change was made.');
  });
  function renderState(){
    if(!state)return;
    const a=state.active,job=state.reference_job;
    $('soundcheckProgress').textContent=a?`${a.name} · ${a.status} · ${a.duration_seconds.toFixed(1)} seconds${a.interruption?' · '+a.interruption:''}`:'No active soundcheck. A session saves measurement summaries, not raw audio.';
    $('referenceProgress').textContent=job?`${job.status} · ${Math.round(job.progress*100)}% · ${job.message}`:'No quiet reference collected. This step is optional and requires operator confirmation.';
    if(state.reference)$('referenceProgress').textContent+=` · ${state.reference.capture_mode} · ${state.reference.sample_count} samples · ${state.reference.rms_dbfs.map((r,i)=>'Input '+(i+1)+': '+r.toFixed(2)+' dBFS').join('; ')} · operator-declared quiet, not independently verified`;
    $('workspacePersistence').textContent=state.persistent?'Profiles and finished reports are stored on this computer in the Python workspace. Browser-only settings remain in this browser.':'This backend uses memory-only storage. Export reports before stopping it.';
    $('startSoundcheck').disabled=!!a;
    $('finishSoundcheck').disabled=!a;
    $('cancelSoundcheck').disabled=!a;
  }
  function renderHistory(history){
    const previousA=$('compareBefore').value,previousB=$('compareAfter').value;
    const opts=()=>[option('','Select a report'),...history.items.map(s=>option(s.id,`${s.name} · ${s.started_utc}`))];
    $('compareBefore').replaceChildren(...opts());$('compareAfter').replaceChildren(...opts());
    if(history.items.some(s=>s.id===previousA))$('compareBefore').value=previousA;
    if(history.items.some(s=>s.id===previousB))$('compareAfter').value=previousB;
    $('soundcheckHistory').replaceChildren(...history.items.map(s=>{
      const row=node('div','');row.className='record';row.appendChild(node('span',`${s.name} · ${s.started_utc}`));
      const button=node('button','View report');button.onclick=()=>safe(async()=>{lastReport=await api('/api/soundcheck?id='+encodeURIComponent(s.id));renderReport(lastReport);});row.appendChild(button);return row;
    }));
    $('historyCount').textContent=`${history.total} stored reports · showing ${history.items.length?history.offset+1:0}-${history.offset+history.items.length}. No reports are automatically deleted.`;
    $('olderReports').disabled=history.offset+history.items.length>=history.total;$('newerReports').disabled=history.offset===0;
  }
  function renderReport(r){
    if(r.schema!=='soundpilot.soundcheck.v1')throw Error('Unrecognized soundcheck report');
    $('soundcheckReport').replaceChildren(node('h3',`${r.name} · ${r.status}`),node('p',`${r.capture_mode} · ${r.duration_seconds.toFixed(2)} seconds · ${r.sample_rate_hz} Hz · ${r.sample_count} samples`));
    for(const c of Object.values(r.channels))$('soundcheckReport').appendChild(node('p',`Input ${c.channel} ${c.label}: peak ${c.peak_dbfs.toFixed(2)} dBFS; RMS ${c.rms_dbfs.toFixed(2)} dBFS; near-full-scale samples ${c.near_full_scale_samples}. Alert exposure: ${JSON.stringify(c.alert_exposure_seconds)} seconds.`));
    $('soundcheckReport').appendChild(node('p',`Operator notes: ${r.operator_notes||'None'}`));
    for(const f of r.feedback||[])$('soundcheckReport').appendChild(node('p',`${f.name} · ${f.mix}: ${f.comment}`));
    $('exportSoundcheck').disabled=false;
  }
  async function refreshState(){state=await api('/api/soundcheck?offset='+offset);renderState();renderHistory(state.history);}
  async function tick(){if(!watching)return;await safe(refreshState);if(watching)timer=setTimeout(tick,1000);}
  $('refreshSoundcheck').onclick=()=>safe(async()=>{await refreshConfig();await refreshState();});
  $('captureQuietReference').onclick=()=>safe(async()=>{if(!$('quietConsent').checked)throw Error('Confirm that intended sources have been asked to be quiet');state=await api('/api/soundcheck',{action:'reference',seconds:Number($('referenceSeconds').value),confirmed_quiet:true});renderState();say('Collecting the operator-declared reference. Keep intended sources quiet; no output sound is generated.');});
  $('startSoundcheck').onclick=()=>safe(async()=>{
    if(!$('soundcheckConsent').checked)throw Error('Confirm local summary collection before starting');
    if(!config)await refreshConfig();
    state=await api('/api/soundcheck',{action:'start',name:$('soundcheckName').value,expected_profile_revision:config.revision,expected_instance:config.instance_id});renderState();say('Soundcheck started. Perform a controlled source check; this app does not generate test sound.');
  });
  $('finishSoundcheck').onclick=()=>safe(async()=>{
    if(!state?.active)throw Error('Refresh the active soundcheck first');
    state=await api('/api/soundcheck',{action:'finish',session_id:state.active.id,notes:$('soundcheckNotes').value,feedback});
    if(state.last_saved_id){lastReport=await api('/api/soundcheck?id='+state.last_saved_id);renderReport(lastReport);}
    feedback=[];renderFeedback();await refreshState();say('Soundcheck report saved locally. No audio recording or hardware change was made.');
  });
  $('cancelSoundcheck').onclick=()=>safe(async()=>{if(!state?.active||!confirm('Discard this unfinished in-memory soundcheck? Saved reports are kept.'))return;state=await api('/api/soundcheck',{action:'cancel',session_id:state.active.id});renderState();});
  $('olderReports').onclick=()=>safe(async()=>{offset+=20;await refreshState();});
  $('newerReports').onclick=()=>safe(async()=>{offset=Math.max(0,offset-20);await refreshState();});
  $('exportSoundcheck').onclick=()=>{if(lastReport)download('soundpilot-soundcheck-'+lastReport.id+'.json',lastReport);};
  $('compareSessions').onclick=()=>safe(async()=>{
    const a=$('compareBefore').value,b=$('compareAfter').value;if(!a||!b||a===b)throw Error('Choose two different reports from this page');
    const result=await api('/api/soundcheck?before='+a+'&after='+b);
    $('sessionComparison').textContent=result.comparable?result.channels.map(c=>`Input ${c.channel}: peak delta ${c.peak_delta_db} dB; RMS delta ${c.rms_delta_db} dB; near-full-scale samples ${c.before_near_full_scale_samples} → ${c.after_near_full_scale_samples}`).join(' · ')+' · '+result.interpretation:'Not comparable: '+result.reasons.join('; ');
  });
  function renderFeedback(){
    $('soundcheckFeedback').replaceChildren(...feedback.map((f,i)=>{const row=node('p',`${f.name} · ${f.mix}: ${f.comment} `),remove=node('button','Remove');remove.onclick=()=>{feedback.splice(i,1);renderFeedback();};row.appendChild(remove);return row;}));
  }
  $('addSoundcheckFeedback').onclick=()=>safe(()=>{
    const f={name:$('feedbackName').value.trim(),mix:$('feedbackMix').value.trim(),comment:$('feedbackComment').value.trim()};
    if(!f.name||feedback.length>=32)throw Error('Provide a participant name; maximum 32 feedback entries');
    feedback.push(f);renderFeedback();$('feedbackComment').value='';say('Feedback added to the draft. Finish the soundcheck to save it.');
  });
  function readMusicians(){
    const rows=D.read(localStorage,'soundpilot.musicians',[]);
    if(!Array.isArray(rows)||rows.length>32||rows.some(p=>!p||['name','bus','more','less'].some(k=>typeof p[k]!=='string'||p[k].length>120)))throw Error('Saved musician preferences are invalid; export the browser backup before changing them');
    return rows;
  }
  function renderMusicians(){
    const rows=readMusicians();$('musicianPreferences').replaceChildren(...rows.map((p,i)=>{
      const row=node('p',`${p.name} · ${p.bus}: more ${p.more}; less ${p.less}. `),remove=node('button','Remove');
      remove.onclick=()=>safe(()=>{if(!confirm('Remove this musician preference?'))return;const current=readMusicians();current.splice(i,1);D.save(localStorage,'soundpilot.musicians',current);renderMusicians();});row.appendChild(remove);return row;
    }));
  }
  $('saveMusicianPreference').onclick=()=>safe(()=>{
    const rows=readMusicians(),p={name:$('musicianName').value.trim(),bus:$('musicianBus').value.trim(),more:$('musicianMore').value.trim(),less:$('musicianLess').value.trim()};
    if(!p.name||!p.bus||!p.more||!p.less||p.more===p.less||rows.length>=32)throw Error('Enter name, monitor/bus label, and different more/less requests (maximum 32)');
    rows.push(p);D.save(localStorage,'soundpilot.musicians',rows);renderMusicians();say('Musician preference saved in this browser. It does not change a monitor mix.');
  });
  $('exportMusicianPreferences').onclick=()=>safe(()=>download('soundpilot-musician-preferences.json',{schema:'soundpilot.musicians.v1',musicians:readMusicians(),hardware_writes_enabled:false}));
  window.addEventListener('soundpilot:pane',e=>{watching=e.detail==='soundcheck';clearTimeout(timer);if(watching){safe(refreshConfig);tick();}});
  window.addEventListener('soundpilot:measurement',e=>{const rows=e.detail.reference_comparison;if($('referenceMargin'))$('referenceMargin').textContent=Array.isArray(rows)&&rows.length?rows.map(c=>`Input ${c.channel}: ${c.level_above_reference_db===null?'reference is at digital silence; no margin estimated':c.level_above_reference_db+' dB above declared reference'}`).join(' · ')+' · Level differences only, not SNR or quality.':'No quiet reference is active.';});
  window.addEventListener('soundpilot:status',e=>{if(e.detail.stale&&$('referenceMargin'))$('referenceMargin').textContent='No current reference comparison; measurements are paused or historical.';});
  window.addEventListener('soundpilot:offline',()=>{if($('referenceMargin'))$('referenceMargin').textContent='Saved-file mode; live reference comparison paused.';});
  window.addEventListener('soundpilot:backendchange',()=>{epoch++;watching=false;clearTimeout(timer);config=null;state=null;lastReport=null;$('exportSoundcheck').disabled=true;say('Backend changed. Refresh soundcheck state before continuing.');});
  window.addEventListener('pagehide',()=>{epoch++;watching=false;clearTimeout(timer);});
  safe(()=>renderMusicians());
})();
