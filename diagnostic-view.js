/* Explainable diagnostics only. No simulator, gain, mute, EQ or hardware calls. */
(() => {
  'use strict';
  const $=id=>document.getElementById(id), box=$('diagnosticAlerts');
  if(!box)return;
  let report=null,source='live',stale=true,capturedAt='';
  const node=(tag,text)=>{const n=document.createElement(tag);n.textContent=text;return n;};
  function render(){
    box.replaceChildren();
    const historical=source!=='live'||stale;
    $('diagnosticFreshness').textContent=source==='offline'?'RECORDED EVIDENCE':stale?'HISTORICAL / NO CURRENT EVIDENCE':'CURRENT INPUT EVIDENCE';
    $('diagnosticFreshness').className='tag '+(historical?'warn':'fine');
    if(!report||report.schema!=='soundpilot.diagnostics.v1'||!Array.isArray(report.alerts)||report.alerts.length>512){
      $('diagnosticSummary').textContent='No v0.7 diagnostic report. Connect the v0.7 backend or import JSONL generated with --intelligence. Levels from older files still work.';
      $('diagnosticProfiles').textContent='Source type: unknown unless explicitly assigned by the operator.';return;
    }
    const alerts=report.alerts.filter(a=>a&&['info','warning','critical'].includes(a.severity));
    const prefix=historical?'Historical observations; not live decisions. ':'';
    const summary=prefix+(report.warmup_seconds>0?`Spectral window warming up (${report.warmup_seconds} seconds remaining). `:'')+
      `${alerts.length} finding(s). No alerts does not establish a clean mix, feedback safety, or audience satisfaction.`;
    if($('diagnosticSummary').textContent!==summary)$('diagnosticSummary').textContent=summary;
    $('diagnosticFreshness').title=capturedAt?'Captured frame: '+capturedAt:'';
    $('diagnosticProfiles').textContent=(Array.isArray(report.channels)?report.channels:[]).filter(c=>c&&typeof c==='object').slice(0,32).map(c=>`Input ${c.channel}: ${c.source_profile} (${c.source_assignment})`).join(' · ')+' · Source profiles are assignments, not recognized instruments.';
    const rank={critical:0,warning:1,info:2};
    for(const a of alerts.slice().sort((a,b)=>rank[a.severity]-rank[b.severity]||a.channel-b.channel)){
      const card=node('article','');card.className='diagnostic-card diag-'+a.severity;
      card.appendChild(node('h3',`${a.severity.toUpperCase()} · Input ${a.channel} · ${a.label||''} · ${String(a.code||'').replaceAll('_',' ')}`));
      card.appendChild(node('p',a.observation||a.message||'Observation unavailable'));
      const range=Array.isArray(a.frequency_range_hz)?a.frequency_range_hz.join('–')+' Hz':'frequency range unavailable';
      const metrics=(Array.isArray(a.evidence)?a.evidence:[]).filter(e=>e&&typeof e==='object').map(e=>`${e.metric}: ${typeof e.value==='number'?e.value.toFixed(e.unit==='ratio'?3:2):e.value} ${e.unit}${e.threshold!==undefined?' (rule '+e.threshold+')':''}`).join(' · ');
      card.appendChild(node('p',`Measured evidence · ${range}${a.frequency_scope==='full_capture_band_not_localized'?' (time-domain observation; not frequency-localized)':''} · ${metrics}`));
      card.appendChild(node('p',`Observation confidence: ${a.confidence?.observation||'unknown'} · Cause: ${a.confidence?.cause||'unconfirmed'} · ${a.finding_type||'pattern'} · source profile ${a.source_profile||'unknown'}. No calibrated probability.`));
      card.appendChild(node('p','Possible cause: '+(a.possible_cause||'Unconfirmed.')));
      const steps=node('ol','');for(const step of Array.isArray(a.troubleshooting)?a.troubleshooting:[])steps.appendChild(node('li',step));card.appendChild(steps);
      box.appendChild(card);
    }
  }
  window.addEventListener('soundpilot:diagnostic-report',event=>{report=event.detail.report;source=event.detail.source;capturedAt=event.detail.capturedAt||'';render();});
  window.addEventListener('soundpilot:status',event=>{stale=event.detail.stale!==false;render();});
  window.addEventListener('soundpilot:offline',()=>{source='offline';stale=true;report=null;render();});
  render();
})();
