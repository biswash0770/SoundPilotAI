const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
class Element{
  constructor(tag='div'){this.tag=tag;this.children=[];this._text='';}
  set textContent(v){this._text=String(v);this.children=[];}
  get textContent(){return this._text+this.children.map(c=>c.textContent).join('');}
  replaceChildren(...children){this.children=children;this._text='';}
  appendChild(child){this.children.push(child);}
}
class CustomEvent extends Event{constructor(type,options){super(type);this.detail=options.detail;}}
function setup(){
  const elements=new Map(),window=new EventTarget();
  const el=id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id);};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../diagnostic-view.js'),'utf8'),{document:{getElementById:el,createElement:t=>new Element(t)},window});
  return {el,send:(type,detail)=>window.dispatchEvent(new CustomEvent(type,{detail}))};
}
const report=()=>({schema:'soundpilot.diagnostics.v1',warmup_seconds:0,channels:[{channel:1,source_profile:'vocals',source_assignment:'operator'}],alerts:[{channel:1,label:'<img src=x>',code:'POSSIBLE_FEEDBACK',severity:'warning',observation:'Rising narrow tone',source_profile:'vocals',finding_type:'possible_cause',frequency_range_hz:[994,1006],confidence:{observation:'high',cause:'unconfirmed'},possible_cause:'Feedback or a musical note',evidence:[{metric:'rise_db',value:8,unit:'dB',threshold:'>= 6'}],troubleshooting:['Ask the operator to verify the source.']}]});
test('alert rendering separates evidence, cause, severity and troubleshooting as text',()=>{
  const app=setup();app.send('soundpilot:status',{stale:false});app.send('soundpilot:diagnostic-report',{report:report(),source:'live'});
  const text=app.el('diagnosticAlerts').textContent;
  assert.match(text,/WARNING.*Input 1/);assert.match(text,/994–1006 Hz/);assert.match(text,/rise_db: 8.00 dB/);
  assert.match(text,/Cause: unconfirmed/);assert.match(text,/Ask the operator/);assert.match(text,/<img src=x>/);
  function tags(n){return [n.tag,...n.children.flatMap(tags)];}assert.ok(!tags(app.el('diagnosticAlerts')).includes('img'));
});
test('stale or disconnected diagnostics remain visibly historical',()=>{
  const app=setup();app.send('soundpilot:status',{stale:false});app.send('soundpilot:diagnostic-report',{report:report(),source:'live'});
  assert.match(app.el('diagnosticFreshness').textContent,/CURRENT/);
  app.send('soundpilot:status',{stale:true});assert.match(app.el('diagnosticFreshness').textContent,/HISTORICAL/);
  assert.match(app.el('diagnosticSummary').textContent,/not live decisions/);
});
test('offline reports are recorded evidence even after a fresh live status',()=>{
  const app=setup();app.send('soundpilot:status',{stale:false});app.send('soundpilot:diagnostic-report',{report:report(),source:'offline'});
  assert.equal(app.el('diagnosticFreshness').textContent,'RECORDED EVIDENCE');
});
test('legacy files have no invented diagnostic report',()=>{
  const app=setup();app.send('soundpilot:diagnostic-report',{source:'offline'});
  assert.equal(app.el('diagnosticAlerts').children.length,0);assert.match(app.el('diagnosticSummary').textContent,/No v0.7 diagnostic report/);
});
test('malformed optional evidence cannot break the diagnostic renderer',()=>{
  const app=setup(),r=report();r.channels={bad:true};r.alerts[0].evidence=[null,{metric:'test',value:'text',unit:'unknown'}];
  assert.doesNotThrow(()=>app.send('soundpilot:diagnostic-report',{source:'offline',report:r}));
});
test('no-findings message does not claim sound quality or safety',()=>{
  const app=setup(),r=report();r.alerts=[];app.send('soundpilot:diagnostic-report',{source:'live',report:r});
  assert.match(app.el('diagnosticSummary').textContent,/does not establish a clean mix, feedback safety/);
});
