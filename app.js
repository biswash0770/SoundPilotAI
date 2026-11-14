(() => {
  'use strict';
  const $=id=>document.getElementById(id), D=SoundPilotData;
  let simulation=null, token=null, ownPlanId=null, catalog=[], inventory=[], dna={...D.defaults};
  let inventoryReadable=true, dnaReadable=true, checklistReadable=true;
  let backendEpoch=0;
  const api=(path,options)=>globalThis.SoundPilotConnection?globalThis.SoundPilotConnection.request(path,options):fetch(path,options);
  const say=message=>{$('appNotice').textContent=message;};
  const node=(tag,text)=>{const n=document.createElement(tag);n.textContent=text;return n;};
  const option=(value,text)=>{const n=node('option',text);n.value=String(value);return n;};
  function download(name,value) {
    const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'}));
    const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  async function fileJSON(input) {
    const f=input.files?.[0];if(!f)return null;
    if(f.size>250000)throw Error('Settings file exceeds 250 KB');
    return JSON.parse(await f.text());
  }
  async function safely(work) {try{await work();}catch(error){say(error.message);}}
  for(const button of document.querySelectorAll('[data-pane]')) {
    button.onclick=()=>{
      for(const b of document.querySelectorAll('[data-pane]')) {
        const selected=b===button;b.setAttribute('aria-pressed',String(selected));
        $('pane-'+b.dataset.pane).hidden=!selected;
      }
      if(typeof window!=='undefined')window.dispatchEvent(new CustomEvent('soundpilot:pane',{detail:button.dataset.pane}));
    };
  }
  $('openLiveHearing').onclick=()=>{for(const button of document.querySelectorAll('[data-pane]'))if(button.dataset.pane==='hearing')button.onclick();};
  $('connectBackend').onclick=()=>safely(async()=>{
    if(!globalThis.SoundPilotConnection)throw Error('Backend connection helper unavailable; reload the app');
    const base=globalThis.SoundPilotConnection.setBase($('backendAddress').value);
    $('backendAddress').value=base;
    say('Backend selected. Connect measurements in Live Hearing.');
    await refreshSimulation();
    $('backendHelp').textContent=`Connected to ${base}. Measurements and virtual controls are available.`;
  });
  if(globalThis.SoundPilotConnection){
    globalThis.SoundPilotConnection.ready.then(()=>{$('backendAddress').value=globalThis.SoundPilotConnection.base;});
  }
  if(typeof window!=='undefined'){
    $('backendInstructions').textContent=`python -m hearing.service --demo --ui-origin ${window.location.origin}`;
    window.addEventListener('soundpilot:backendchange',()=>{backendEpoch++;simulation=null;token=null;ownPlanId=null;$('applySimulation').disabled=true;$('simConfirm').checked=false;$('simStatus').textContent='DISCONNECTED · REFRESH REQUIRED';});
    window.addEventListener('soundpilot:status',event=>{
      const s=event.detail;
      $('overviewSource').textContent=s.source==='demo_replay'?'Synthetic demo replay':s.source==='live'?'Python microphone / interface':'Not connected';
      $('overviewChannels').textContent=s.measurement?.channels?.length??'—';
      $('overviewFreshness').textContent=s.stale?`${s.status} · no fresh data`:'Fresh measurements';
    });
  }

  function renderSimulation() {
    if(!simulation)return;
    const oldChannel=$('simChannel').value,oldSnapshot=$('simSnapshot').value;
    $('simStatus').textContent=`${simulation.stopped?'DISARMED':'ARMED'} · VIRTUAL · revision ${simulation.revision}`;
    $('simChannel').replaceChildren(...simulation.channels.map(c=>option(c.channel,`${c.channel} · ${c.label}${c.verified?'':' · unverified'}`)));
    if(simulation.channels.some(c=>String(c.channel)===oldChannel))$('simChannel').value=oldChannel;
    $('virtualChannels').replaceChildren(...simulation.channels.map(c=>{
      const box=node('div','');box.className='channel'+(c.verified?'':' unverified');
      box.append(node('p',`Channel ${c.channel}`),node('strong',c.label),node('p',c.verified?'Synthetic mapping':'Mapping unverified'));
      const controls=node('div','');controls.className='console-strip-locked';controls.textContent='GAIN — LOCKED · PAN / M / S FUTURE';box.append(controls);
      const rail=node('div','');rail.className='console-fader';rail.setAttribute('aria-label',`Virtual fader ${c.fader_db.toFixed(1)} dB; use Preview change to adjust`);
      const thumb=node('span','');thumb.className='console-fader-thumb';thumb.style.top=(10+(-Math.max(-60,Math.min(0,c.fader_db))/60)*170)+'px';rail.append(thumb);box.append(rail,node('b',`${c.fader_db.toFixed(1)} dB`));
      const select=node('button','Select channel');select.disabled=!c.verified;select.onclick=()=>{$('simChannel').value=String(c.channel);$('simChannel').oninput();$('simChannel').focus?.();};box.append(select);return box;
    }));
    $('simSnapshot').replaceChildren(...simulation.snapshots.map(id=>option(id,id)));
    if(simulation.snapshots.includes(oldSnapshot))$('simSnapshot').value=oldSnapshot;
    if(typeof window!=='undefined'&&typeof CustomEvent!=='undefined')window.dispatchEvent(new CustomEvent('soundpilot:simulation',{detail:simulation}));
    const p=simulation.pending?.plan;
    $('simPlan').textContent=p?`${p.label}: ${p.from_db.toFixed(1)} → ${p.to_db.toFixed(1)} dB · change ${p.delta_db} dB · revision ${p.expected_revision}. ${simulation.pending.id===ownPlanId?'Review and confirm below.':'Preview a new proposal in this tab before applying.'}`:'No pending proposal. First four channels have synthetic mappings; the rest remain unverified.';
    $('applySimulation').disabled=simulation.stopped||!p||simulation.pending.id!==ownPlanId||!$('simConfirm').checked;
    $('simulationAudit').replaceChildren(...simulation.audit.slice().reverse().map(a=>node('p',`${a.time_utc} · ${a.event} · revision ${a.revision}`)));
  }
  async function refreshSimulation() {
    const epoch=backendEpoch;
    let response;
    try{response=await api('/api/simulation',{cache:'no-store',signal:AbortSignal.timeout(3000)});}
    catch{throw Error('Python backend not reachable. Start the service, include --ui-origin for your exact Live Server address, then check Dashboard backend settings.');}
    if(!response.ok)throw Error('Virtual mixer unavailable. Start Python with --ui-origin matching Live Server and check Dashboard connection settings.');
    const next=await response.json();
    if(epoch!==backendEpoch)throw Error('Backend changed. Refresh before another action.');
    if(next.simulation_only!==true||next.hardware_writes_enabled!==false)throw Error('Unexpected simulator service; controls blocked');
    if(simulation?.pending?.id!==next.pending?.id){$('simConfirm').checked=false;ownPlanId=null;}
    simulation=next;token=next.csrf_token;renderSimulation();
  }
  async function command(body) {
    const epoch=backendEpoch;
    if(!token)await refreshSimulation();
    if(epoch!==backendEpoch)throw Error('Backend changed. Preview again.');
    const response=await api('/api/simulation',{method:'POST',headers:{'Content-Type':'application/json','X-SoundPilot-Token':token},body:JSON.stringify(body),signal:AbortSignal.timeout(3000)});
    if(!response.ok){ownPlanId=null;$('applySimulation').disabled=true;let message=await response.text();try{message=JSON.parse(message).error||message;}catch{}throw Error(message);}
    const next=await response.json();
    if(epoch!==backendEpoch)throw Error('Backend changed. Refresh before another action.');
    simulation=next;
    if(simulation.simulation_only!==true||simulation.hardware_writes_enabled!==false)throw Error('Invalid simulation state');
    if(body.action==='plan')ownPlanId=simulation.pending.id;
    else if(!simulation.pending)ownPlanId=null;
    $('simConfirm').checked=false;renderSimulation();
  }
  $('refreshSimulation').onclick=()=>safely(refreshSimulation);
  $('armSimulation').onclick=()=>safely(async()=>{await command({action:'arm',authorized:$('simConsent').checked});say('Virtual mixer armed. No hardware is connected.');});
  $('stopSimulation').onclick=()=>safely(async()=>{
    ownPlanId=null;$('applySimulation').disabled=true;
    // Refresh token after a service restart; stop never depends on an old revision.
    await refreshSimulation();await command({action:'stop'});$('simConsent').checked=false;
    say('Simulation stopped and pending proposal cancelled. Python capture continues until Ctrl+C.');
  });
  $('planSimulation').onclick=()=>safely(async()=>{if(!simulation)await refreshSimulation();await command({action:'plan',channel:Number($('simChannel').value),delta_db:Number($('simDelta').value),expected_revision:simulation.revision});});
  $('simConfirm').onchange=renderSimulation;
  for(const id of ['simChannel','simDelta'])$(id).oninput=()=>{ownPlanId=null;$('simConfirm').checked=false;$('applySimulation').disabled=true;say('Selection changed. Preview a new virtual proposal.');};
  $('applySimulation').onclick=()=>safely(async()=>{
    if(!ownPlanId||!$('simConfirm').checked)throw Error('Preview and confirm the exact virtual proposal first');
    await command({action:'apply',plan_id:ownPlanId,confirm:true});say('Applied to the virtual SQ-5 only.');
  });
  $('snapshotSimulation').onclick=()=>safely(async()=>{await command({action:'snapshot'});say('Virtual snapshot saved for this service session.');});
  $('restoreSimulation').onclick=()=>safely(async()=>{
    if(!$('restoreConfirm').checked)throw Error('Confirm virtual snapshot restoration first');
    await command({action:'restore',snapshot_id:$('simSnapshot').value,expected_revision:simulation.revision,confirm:true});$('restoreConfirm').checked=false;say('Virtual snapshot restored.');
  });
  $('exportAudit').onclick=()=>safely(async()=>{await refreshSimulation();download('soundpilot-virtual-audit.json',{simulation_only:true,hardware_writes_enabled:false,audit:simulation.audit});});

  function renderEquipment() {
    const byId=new Map(catalog.map(m=>[m.id,m]));
    $('equipmentList').replaceChildren(...inventory.map((d,i)=>{
      const model=byId.get(d.id),row=node('div','');row.className='record';
      const info=node('div','');info.append(node('strong',d.label||model?.model||d.id),node('p',model?`${model.brand} ${model.model} · ${model.integration_status} · hardware control disabled`:`Unknown catalog model ${d.id} · record preserved; no hardware control`));
      const remove=node('button','Remove');remove.onclick=()=>safely(()=>{
        if(!confirm('Remove this device from the local inventory?'))return;
        const next=inventory.filter((_,index)=>index!==i);D.save(localStorage,D.keys.equipment,next);inventory=next;renderEquipment();say('Device removed from this browser inventory.');
      });row.append(info,remove);return row;
    }));
  }
  function modelInfo(){const m=catalog.find(m=>m.id===$('equipmentModel').value);$('equipmentInfo').textContent=m?`${m.notes||''} Integration status: ${m.integration_status}. Listing is not hardware certification.`:'Catalog unavailable.';}
  $('equipmentModel').onchange=modelInfo;
  $('addEquipment').onclick=()=>safely(()=>{
    if(!inventoryReadable)throw Error('Existing inventory could not be read; export browser backup before making changes');
    if(!catalog.some(m=>m.id===$('equipmentModel').value))throw Error('Select a catalog model');
    const next=D.inventory([...inventory,{id:$('equipmentModel').value,label:$('equipmentLabel').value.trim()}]);
    D.save(localStorage,D.keys.equipment,next);inventory=next;$('equipmentLabel').value='';renderEquipment();say('Equipment saved on this browser.');
  });
  $('exportEquipment').onclick=()=>safely(()=>{
    if(!inventoryReadable)throw Error('Use Export browser data & backups to preserve unreadable inventory');
    download('soundpilot-equipment-inventory.json',{schema:'soundpilot.inventory.export.v1',devices:inventory,hardware_writes_enabled:false});
  });
  $('importEquipment').onchange=()=>safely(async()=>{
    if(!inventoryReadable)throw Error('Cannot merge into unreadable existing inventory');
    const imported=await fileJSON($('importEquipment'));if(!imported)return;
    const next=D.importInventory(inventory,imported);D.save(localStorage,D.keys.equipment,next);inventory=next;renderEquipment();say('Inventory merged. Existing records retained.');$('importEquipment').value='';
  });

  const ranges=[['vocals','Vocals'],['bass','Bass'],['reverb','Reverb'],['energy','Energy']];
  function renderDna() {
    $('dnaVenue').value=dna.venue;
    for(const [key,id] of [['genre','dnaGenre'],['priority','dnaPriority']]) {
      if(![...$(id).options].some(o=>o.value===dna[key]))$(id).append(option(dna[key],dna[key]));
      $(id).value=dna[key];
    }
    for(const [key,name] of ranges){$('dna'+name).value=dna[key];$('dna'+name+'Value').textContent=dna[key]+'%';}
  }
  for(const [,name] of ranges)$('dna'+name).oninput=()=>{$('dna'+name+'Value').textContent=$('dna'+name).value+'%';};
  $('saveDna').onclick=()=>safely(()=>{
    if(!dnaReadable)throw Error('Existing profile is unreadable; export browser backup before changing it');
    const edits={venue:$('dnaVenue').value,genre:$('dnaGenre').value,priority:$('dnaPriority').value};
    for(const [key,name] of ranges)edits[key]=Number($('dna'+name).value);
    const next=D.profile({...dna,...edits});D.save(localStorage,D.keys.profile,next);dna=next;say('Sound DNA saved. No mixer changes were made.');
  });
  $('exportDna').onclick=()=>safely(()=>{if(!dnaReadable)throw Error('Use browser backup to preserve unreadable profile');download('soundpilot-profile.json',{app:'SoundPilot AI',version:'0.6',profile:dna});});
  $('importDna').onchange=()=>safely(async()=>{
    if(!dnaReadable)throw Error('Existing profile is unreadable; no data replaced');
    const imported=await fileJSON($('importDna'));if(!imported)return;
    if(imported.app!=='SoundPilot AI')throw Error('Expected a SoundPilot profile export');
    if(!imported.profile||typeof imported.profile!=='object'||Array.isArray(imported.profile))throw Error('Invalid profile export');
    const next=D.profile({...dna,...imported.profile});
    if(!imported.profile||!confirm('Import this Sound DNA profile? Your prior saved profile will be backed up in this browser.'))return;
    D.save(localStorage,D.keys.profile,next);dna=next;renderDna();say('Sound DNA imported with prior saved data retained in backup.');$('importDna').value='';
  });

  const tasks=[['inventory','Identify microphones, instruments, mixer, speakers and monitor destinations.'],['wiring','Check physical connections and source outputs with a person on site.'],['patch','Compare each capture label to the SQ-5 USB output source and tap.'],['input','Confirm source activity and review quiet, clipping-proximity and dropout flags.'],['monitors','Ask musicians to check their monitor and in-ear mixes at controlled levels.'],['room','Listen across the audience area; uncalibrated dBFS is not room SPL.'],['backup','Keep an independent console scene backup before any future hardware testing.']];
  let checklist={};
  try{checklist=D.read(localStorage,D.keys.checklist,{});if(!checklist||typeof checklist!=='object'||Array.isArray(checklist))throw Error('Invalid soundcheck notes');}catch(e){checklist={};checklistReadable=false;say(e.message);}
  $('soundcheckList').replaceChildren(...tasks.map(([id,text])=>{const label=node('label',''),input=document.createElement('input');input.type='checkbox';input.id='check-'+id;input.checked=checklist[id]===true;label.append(input,node('span',text));return label;}));
  $('saveSoundcheck').onclick=()=>safely(()=>{
    if(!checklistReadable)throw Error('Existing checklist is unreadable; no data replaced');
    const next={...checklist};for(const [id] of tasks)next[id]=$('check-'+id).checked;
    D.save(localStorage,D.keys.checklist,next);checklist=next;say('Soundcheck notes saved. These notes do not verify physical equipment.');
  });
  $('exportBackup').onclick=()=>safely(()=>{
    const values={};for(let i=0;i<localStorage.length;i++){const key=localStorage.key(i);if(key.startsWith('soundpilot.'))values[key]=localStorage.getItem(key);}
    download('soundpilot-browser-backup.json',{schema:'soundpilot.browser.backup.v06',values});
  });
  try{dna=D.profile(D.read(localStorage,D.keys.profile,D.defaults));}catch(e){dnaReadable=false;say(e.message);}
  renderDna();
  try{inventory=D.inventory(D.read(localStorage,D.keys.equipment,[]));}catch(e){inventoryReadable=false;say(e.message);}
  renderEquipment();
  safely(async()=>{const response=await fetch('equipment/catalog.json');if(!response.ok)throw Error('Equipment catalog unavailable');const data=await response.json();catalog=data.models;$('equipmentModel').replaceChildren(...catalog.map(m=>option(m.id,`${m.brand} ${m.model}`)));renderEquipment();modelInfo();});
  safely(refreshSimulation);
})();
