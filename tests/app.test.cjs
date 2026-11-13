// Executes the actual workspace controller with a small DOM harness and API responses.
// These interaction checks do not replace Chromium layout or hardware testing.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const D=require('../app-state.js');
const root=path.join(__dirname,'..');
class Element {
  constructor(tag='div'){this.tag=tag;this.children=[];this.style={};this.dataset={};this.disabled=false;this.checked=false;this.hidden=false;this._text='';this._value='';}
  set textContent(v){this._text=String(v);this.children=[];}
  get textContent(){return this._text+this.children.map(n=>n.textContent).join('');}
  set value(v){this._value=String(v);}
  get value(){return this._value||((this.tag==='select'&&this.children[0])?this.children[0].value:'');}
  get options(){return this.children;}
  setAttribute(k,v){this[k]=v;}
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(...nodes){this.children=nodes;this._text='';if(this.tag==='select')this._value='';}
  click(){}
}
const flush=()=>new Promise(resolve=>setImmediate(resolve));
class CustomEvent extends Event{constructor(type,options){super(type);this.detail=options.detail;}}
function setup(initial={}){
  const elements=new Map(), requests=[], store=new Map(Object.entries(initial));
  const html=fs.readFileSync(path.join(root,'app.html'),'utf8');
  for(const match of html.matchAll(/<(\w+)[^>]*\bid="([^"]+)"[^>]*>/g)){
    const el=new Element(match[1]);el.hidden=/\shidden(?:\s|>)/.test(match[0]);el.value=match[0].match(/\bvalue="([^"]*)"/)?.[1]||'';elements.set(match[2],el);
  }
  const el=id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id);};
  const nav=[...html.matchAll(/data-pane="([^"]+)"/g)].map(m=>{const button=new Element('button');button.dataset.pane=m[1];return button;});
  let state={simulation_only:true,hardware_writes_enabled:false,csrf_token:'local-token',stopped:true,revision:0,pending:null,snapshots:[],audit:[],channels:[{channel:1,label:'Vocal (virtual)',verified:true,fader_db:-20}]};
  const localStorage={getItem:k=>store.has(k)?store.get(k):null,setItem:(k,v)=>store.set(k,v),get length(){return store.size;},key:i=>[...store.keys()][i]};
  const fetch=async(url,options={})=>{
    if(url==='equipment/catalog.json')return {ok:true,json:async()=>({models:[{id:'allen-heath-sq5',brand:'Allen & Heath',model:'SQ-5',integration_status:'read_only_development'}]})};
    if(options.method==='POST'){
      const b=JSON.parse(options.body);requests.push({body:b,headers:options.headers});
      if(b.action==='arm')state.stopped=false;
      if(b.action==='plan')state.pending={id:'plan-1',plan:{label:'Vocal (virtual)',from_db:-20,to_db:-21,delta_db:-1,expected_revision:0}};
      if(b.action==='apply'){state.channels[0].fader_db=-21;state.revision++;state.pending=null;}
      if(b.action==='stop'){state.stopped=true;state.pending=null;}
    }
    return {ok:true,json:async()=>JSON.parse(JSON.stringify(state))};
  };
  const window=new EventTarget();window.location={origin:'http://127.0.0.1:5500'};
  const context=vm.createContext({document:{getElementById:el,querySelectorAll:()=>nav,createElement:tag=>new Element(tag)},window,CustomEvent,SoundPilotData:D,localStorage,fetch,AbortSignal,Blob,URL,confirm:()=>true,setTimeout:()=>0});
  vm.runInContext(fs.readFileSync(path.join(root,'app.js'),'utf8'),context);
  return {el,nav,store,requests,window};
}
test('workspace tabs use the existing views and allow original tools',async()=>{
  const app=setup();await flush();assert.equal(app.el('pane-dashboard').hidden,false);assert.equal(app.el('pane-hearing').hidden,true);app.nav.find(b=>b.dataset.pane==='mixer').onclick();
  assert.equal(app.el('pane-mixer').hidden,false);assert.equal(app.el('pane-hearing').hidden,true);
  assert.match(app.el('simStatus').textContent,/DISARMED/);
});
test('switching backend clears the previous simulator approval and token state',async()=>{
  const app=setup();await flush();app.el('simConsent').checked=true;await app.el('armSimulation').onclick();await app.el('planSimulation').onclick();
  app.el('simConfirm').checked=true;app.el('simConfirm').onchange();assert.equal(app.el('applySimulation').disabled,false);
  app.window.dispatchEvent(new Event('soundpilot:backendchange'));
  assert.equal(app.el('applySimulation').disabled,true);assert.equal(app.el('simConfirm').checked,false);
  assert.match(app.el('simStatus').textContent,/DISCONNECTED/);
  const before=app.requests.length;await app.el('applySimulation').onclick();assert.equal(app.requests.length,before);
});
test('Dashboard opens Live Hearing and displays the exact Live Server startup origin',async()=>{
  const app=setup();await flush();app.el('openLiveHearing').onclick();
  assert.equal(app.el('pane-hearing').hidden,false);assert.equal(app.el('pane-dashboard').hidden,true);
  assert.match(app.el('backendInstructions').textContent,/--ui-origin http:\/\/127.0.0.1:5500/);
});
test('workspace controller requires review then sends only the server-issued proposal ID',async()=>{
  const app=setup();await flush();
  app.el('simConsent').checked=true;await app.el('armSimulation').onclick();
  await app.el('planSimulation').onclick();
  assert.equal(app.el('applySimulation').disabled,true);
  app.el('simConfirm').checked=true;app.el('simConfirm').onchange();assert.equal(app.el('applySimulation').disabled,false);
  await app.el('applySimulation').onclick();
  const last=app.requests.at(-1);assert.deepEqual(last.body,{action:'apply',plan_id:'plan-1',confirm:true});
  assert.equal(last.headers['X-SoundPilot-Token'],'local-token');assert.match(app.el('virtualChannels').textContent,/-21.0 dB/);
});
test('editing a proposal cancels local approval; Stop cancels it at the service',async()=>{
  const app=setup();await flush();await app.el('planSimulation').onclick();
  app.el('simConfirm').checked=true;app.el('simConfirm').onchange();
  app.el('simDelta').value='2';app.el('simDelta').oninput();
  assert.equal(app.el('applySimulation').disabled,true);
  const count=app.requests.length;await app.el('applySimulation').onclick();assert.equal(app.requests.length,count);
  await app.el('stopSimulation').onclick();assert.deepEqual(app.requests.at(-1).body,{action:'stop'});
  assert.match(app.el('simStatus').textContent,/DISARMED/);assert.equal(app.el('simConsent').checked,false);
});
test('workspace saves original profile metadata and inventory without replacing unknown devices',async()=>{
  const profile={...D.defaults,venue:'Our team',future:{keep:1}};
  const app=setup({[D.keys.profile]:JSON.stringify(profile),[D.keys.equipment]:JSON.stringify([{id:'unknown-device',label:'My device',custom:true}])});await flush();
  app.el('dnaVocals').value='90';await app.el('saveDna').onclick();
  assert.deepEqual(JSON.parse(app.store.get(D.keys.profile)).future,{keep:1});
  app.el('equipmentLabel').value='<img src=x>';await app.el('addEquipment').onclick();
  const saved=JSON.parse(app.store.get(D.keys.equipment));assert.equal(saved.length,2);assert.equal(saved[0].custom,true);
  assert.match(app.el('equipmentList').textContent,/<img src=x>/);
});
test('unreadable settings stay intact and are not silently replaced by workspace controls',async()=>{
  const app=setup({[D.keys.profile]:'broken',[D.keys.equipment]:'broken'});await flush();
  await app.el('saveDna').onclick();await app.el('addEquipment').onclick();
  assert.equal(app.store.get(D.keys.profile),'broken');assert.equal(app.store.get(D.keys.equipment),'broken');
});
test('invalid saved checklist cannot break workspace startup or be overwritten',async()=>{
  const app=setup({[D.keys.checklist]:'null'});await flush();
  assert.match(app.el('simStatus').textContent,/DISARMED/);
  await app.el('saveSoundcheck').onclick();
  assert.equal(app.store.get(D.keys.checklist),'null');
});
