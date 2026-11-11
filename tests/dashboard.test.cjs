// Browser-independent integration checks for the actual dashboard scripts.
// A minimal DOM harness exercises data flow; it does not validate visual layout.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const root = path.join(__dirname, '..');
class Element {
  constructor() { this.children=[]; this.style={}; this.handlers={}; this.disabled=false; this._text=''; }
  set textContent(v) { this._text=String(v); this.children=[]; }
  get textContent() { return this._text+this.children.map(c=>c.textContent).join(''); }
  addEventListener(type, handler) { this.handlers[type]=handler; }
  appendChild(child) { this.children.push(child); }
  replaceChildren(...children) { this._text=''; this.children=children; }
}
class CustomEvent extends Event { constructor(type, options) { super(type); this.detail=options.detail; } }
const flush = () => new Promise(resolve=>setImmediate(resolve));
function setup() {
  const elements=new Map(), timers=new Map();let calls=0,next=0;
  const el=id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id);};
  const window=new EventTarget();
  let respond=()=>Promise.resolve({ok:true,json:async()=>state()});
  const context=vm.createContext({document:{getElementById:el,createElement:()=>new Element(),hidden:false},window,Event,CustomEvent,AbortController,
    fetch:(...args)=>{calls++;return respond(...args);},
    setTimeout:(fn,ms)=>{timers.set(++next,{fn,ms});return next;},clearTimeout:id=>timers.delete(id)});
  const html=fs.readFileSync(path.join(root,'hearing-dashboard.html'),'utf8');
  vm.runInContext(fs.readFileSync(path.join(root,'hearing-view.js'),'utf8'),context);
  vm.runInContext(fs.readFileSync(path.join(root,'hearing-live.js'),'utf8'),context);
  return {el,window,calls:()=>calls,respond:fn=>{respond=fn;},poll:()=>{const entry=[...timers].find(([,t])=>t.ms===250);assert.ok(entry,'poll is scheduled');timers.delete(entry[0]);entry[1].fn();}};
}
function state(overrides={}) {
  return {version:'0.6.0',mixer_control:'disabled',source:'demo_replay',status:'running',sequence:1,stale:false,age_ms:20,dropped_blocks:0,capture_warnings:0,event:'demo',
    measurement:{sample_rate_hz:48000,capture_mode:'demo_replay',channels:[{channel:1,label:'<img src=x>',peak_dbfs:-12,rms_dbfs:-18,status:'NORMAL'}],diagnostics:[]},...overrides};
}
test('connection is opt-in; actual scripts render demo data as text',async()=>{
  const app=setup();assert.equal(app.calls(),0);
  app.el('connectLive').onclick();await flush();
  assert.match(app.el('liveBadge').textContent,/DEMO REPLAY/);
  assert.equal(app.el('rows').children.length,1);
  assert.match(app.el('rows').textContent,/<img src=x>/);
  assert.equal(app.el('connectLive').disabled,true);
});
test('stale audio and network failures mark displayed values historical',async()=>{
  const app=setup();app.el('connectLive').onclick();await flush();
  app.respond(async()=>({ok:true,json:async()=>state({stale:true,status:'error'})}));app.poll();await flush();
  assert.match(app.el('liveBadge').textContent,/STALE/);assert.equal(app.el('rows').style.opacity,'.45');
  app.respond(async()=>{throw new Error('connection lost');});app.poll();await flush();
  assert.match(app.el('liveBadge').textContent,/DISCONNECTED/);assert.match(app.el('liveDiagnostics').textContent,/historical/);
});
test('pause ignores a late in-flight response and cannot overwrite offline data',async()=>{
  const app=setup();let finish;
  app.respond(()=>new Promise(resolve=>{finish=resolve;}));
  app.el('connectLive').onclick();app.window.dispatchEvent(new Event('soundpilot:offline'));
  finish({ok:true,json:async()=>state()});await flush();
  assert.equal(app.el('rows').children.length,0);assert.equal(app.el('liveBadge').textContent,'OFFLINE FILE');
  assert.equal(app.el('connectLive').disabled,false);
});
test('offline file import remains available and pauses live polling',async()=>{
  const app=setup();app.el('connectLive').onclick();await flush();
  const sample=state().measurement;
  await app.el('measure').handlers.change({target:{files:[{size:100,text:async()=>JSON.stringify(sample)}]}});
  assert.equal(app.el('liveBadge').textContent,'OFFLINE FILE');assert.equal(app.el('disconnectLive').disabled,true);
  assert.match(app.el('notice').textContent,/Loaded 1 blocks locally/);
});
test('malformed live measurements are rejected without replacing table',async()=>{
  const app=setup();app.respond(async()=>({ok:true,json:async()=>state({measurement:{channels:[{peak_dbfs:'bad'}]}})}));
  app.el('connectLive').onclick();await flush();
  assert.equal(app.el('rows').children.length,0);assert.match(app.el('liveStatus').textContent,/Invalid channel/);
});
