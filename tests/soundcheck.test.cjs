const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const D=require('../app-state.js');
class Element{
  constructor(){this.children=[];this._text='';this._value='';this.checked=false;this.disabled=false;}
  set textContent(v){this._text=String(v);this.children=[];}
  get textContent(){return this._text+this.children.map(n=>n.textContent).join('');}
  set value(v){this._value=String(v);}
  get value(){return this._value||this.children[0]?.value||'';}
  replaceChildren(...nodes){this.children=nodes;this._text='';this._value='';}
  appendChild(n){this.children.push(n);}
  click(){}
}
class CustomEvent extends Event{constructor(type,options){super(type);this.detail=options.detail;}}
const flush=()=>new Promise(resolve=>setImmediate(resolve));
function setup(saved={}){
  const elements=new Map(),requests=[],storage=new Map(Object.entries(saved)),window=new EventTarget();
  const el=id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id);};
  el('workflowSourceChannel').value='1';el('referenceSeconds').value='1';el('soundcheckName').value='Sunday';
  const config={revision:0,instance_id:'instance-a',config:{schema:'soundpilot.hearing.profiles.v1',channels:{}},presets:['unknown','vocals','bass'],hardware_actions_enabled:false};
  const id='a'.repeat(32);
  let state={active:null,reference:null,reference_job:null,last_saved_id:null,persistent:true,history:{items:[{id,name:'Sunday',started_utc:'2026-11-13'}],total:1,offset:0}};
  const report={schema:'soundpilot.soundcheck.v1',id,name:'Sunday',status:'completed',capture_mode:'demo_replay',duration_seconds:1,sample_count:48000,sample_rate_hz:48000,channels:{1:{channel:1,label:'Vocal',peak_dbfs:-12,rms_dbfs:-18,near_full_scale_samples:0,alert_exposure_seconds:{}}},feedback:[],operator_notes:''};
  const fetch=async(url,options={})=>{
    if(url==='/api/simulation')return {ok:true,json:async()=>({csrf_token:'local-token'})};
    if(options.method==='POST'){
      const body=JSON.parse(options.body);requests.push({url,body,headers:options.headers});
      if(url==='/api/hearing/config'){config.config=body.config;config.revision++;}
      if(body.action==='reference')state.reference_job={status:'collecting',progress:0,message:'Operator declared quiet'};
      if(body.action==='start')state.active={id,name:body.name,status:'recording',duration_seconds:0};
      if(body.action==='finish'){state.active=null;state.last_saved_id=id;report.feedback=body.feedback;report.operator_notes=body.notes;}
      if(body.action==='cancel')state.active=null;
    }
    let result=url==='/api/hearing/config'?config:url.includes('?id=')?report:url.includes('?before=')?{comparable:false,reasons:['profile_config differs']}:state;
    return {ok:true,json:async()=>JSON.parse(JSON.stringify(result))};
  };
  const localStorage={getItem:k=>storage.has(k)?storage.get(k):null,setItem:(k,v)=>storage.set(k,v)};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../soundcheck.js'),'utf8'),{document:{getElementById:el,createElement:()=>new Element()},window,SoundPilotData:D,localStorage,fetch,AbortSignal,Blob,URL,confirm:()=>true,setTimeout:()=>1,clearTimeout:()=>{}});
  return {el,requests,storage,send:(type,detail)=>window.dispatchEvent(new CustomEvent(type,{detail}))};
}
test('operator assignment sends revision, instance and local session token',async()=>{
  const a=setup();await a.el('refreshProfiles').onclick();a.el('workflowSourceType').value='vocals';await a.el('saveSourceProfile').onclick();
  const r=a.requests[0];assert.equal(r.url,'/api/hearing/config');assert.equal(r.body.expected_revision,0);assert.equal(r.body.expected_instance,'instance-a');assert.equal(r.body.config.channels['1'],'vocals');assert.equal(r.headers['X-SoundPilot-Token'],'local-token');
});
test('reference and session collection require explicit operator consent',async()=>{
  const a=setup();await a.el('captureQuietReference').onclick();await a.el('startSoundcheck').onclick();assert.equal(a.requests.length,0);
  a.el('quietConsent').checked=true;await a.el('captureQuietReference').onclick();assert.equal(a.requests[0].body.confirmed_quiet,true);
});
test('finished reports include draft feedback, not mixer commands',async()=>{
  const a=setup();a.el('soundcheckConsent').checked=true;await a.el('startSoundcheck').onclick();
  a.el('feedbackName').value='Singer';a.el('feedbackMix').value='Monitor 1';a.el('feedbackComment').value='Clearer vocals please';await a.el('addSoundcheckFeedback').onclick();
  a.el('soundcheckNotes').value='Controlled test';await a.el('finishSoundcheck').onclick();
  const finish=a.requests.find(r=>r.body.action==='finish');assert.equal(finish.body.feedback[0].name,'Singer');assert.equal(finish.body.notes,'Controlled test');assert.match(a.el('soundcheckReport').textContent,/Clearer vocals/);
  assert.equal(a.el('exportSoundcheck').disabled,false);assert.ok(!a.requests.some(r=>r.url.includes('hardware')));
});
test('backend change disables old report export and clears active session cache',async()=>{
  const a=setup();a.el('soundcheckConsent').checked=true;await a.el('startSoundcheck').onclick();a.send('soundpilot:backendchange');
  assert.equal(a.el('exportSoundcheck').disabled,true);const count=a.requests.length;await a.el('finishSoundcheck').onclick();assert.equal(a.requests.length,count);
});
test('comparison does not pretend changed profile recordings prove improvement',async()=>{
  const a=setup();a.el('compareBefore').value='a'.repeat(32);a.el('compareAfter').value='b'.repeat(32);await a.el('compareSessions').onclick();assert.match(a.el('sessionComparison').textContent,/Not comparable: profile_config differs/);
});
test('musician preferences preserve original fields, use safe text and remain local until included',async()=>{
  const original=[{name:'Drummer',bus:'Monitor 1',more:'Bass',less:'Keys',extra:'keep'}];
  const a=setup({'soundpilot.musicians':JSON.stringify(original)});
  a.el('musicianName').value='<img src=x>';a.el('musicianBus').value='Monitor 2';a.el('musicianMore').value='Vocal';a.el('musicianLess').value='Drums';await a.el('saveMusicianPreference').onclick();
  const saved=JSON.parse(a.storage.get('soundpilot.musicians'));assert.equal(saved.length,2);assert.equal(saved[0].extra,'keep');assert.match(a.el('musicianPreferences').textContent,/<img src=x>/);assert.equal(a.requests.length,0);
  assert.deepEqual(JSON.parse(a.storage.get('soundpilot.musicians.before-v06')),original);
});
test('corrupt musician preferences are never silently overwritten',async()=>{
  const a=setup({'soundpilot.musicians':'broken'});a.el('musicianName').value='Singer';await a.el('saveMusicianPreference').onclick();assert.equal(a.storage.get('soundpilot.musicians'),'broken');
});
test('missing or stale reference comparison has no invented numeric margin',()=>{
  const a=setup();a.send('soundpilot:measurement',{});assert.equal(a.el('referenceMargin').textContent,'No quiet reference is active.');
  a.send('soundpilot:measurement',{reference_comparison:[{channel:1,level_above_reference_db:null}]});assert.match(a.el('referenceMargin').textContent,/no margin estimated/);
  a.send('soundpilot:status',{stale:true});assert.match(a.el('referenceMargin').textContent,/No current reference/);
});
