const {test}=require('node:test');
const assert=require('node:assert/strict');
const D=require('../app-state.js');
function storage(initial={}){const data=new Map(Object.entries(initial));return {getItem:k=>data.has(k)?data.get(k):null,setItem:(k,v)=>data.set(k,v)};}
test('existing Sound DNA and unknown metadata survive edits with first-version backup',()=>{
  const original={...D.defaults,venue:'Our church',futureSettings:{keep:true}};
  const s=storage({[D.keys.profile]:JSON.stringify(original)});
  const p=D.profile({...D.read(s,D.keys.profile,{}),vocals:90});
  D.save(s,D.keys.profile,p);D.save(s,D.keys.profile,{...p,bass:40});
  assert.deepEqual(JSON.parse(s.getItem(D.keys.profile)).futureSettings,{keep:true});
  assert.deepEqual(JSON.parse(s.getItem(D.keys.profile+'.before-v06')),original);
});
test('malformed existing data is never silently overwritten',()=>{
  const s=storage({[D.keys.equipment]:'broken'});
  assert.throws(()=>D.read(s,D.keys.equipment,[]));assert.throws(()=>D.save(s,D.keys.equipment,[]));
  assert.equal(s.getItem(D.keys.equipment),'broken');
});
test('legacy inventory imports merge, preserve unknown models and retain extra data',()=>{
  const original=[{id:'allen-heath-sq5',label:'Main',extra:42},{id:'custom-model',label:'Unknown',notes:'keep'}];
  const merged=D.importInventory(original,{schema:'soundpilot.inventory.export.v1',devices:[{id:'allen-heath-sq5',label:'Main'},{id:'shure-sm58',label:'Vocal'}],hardware_writes_enabled:false});
  assert.equal(merged.length,3);assert.equal(merged[0].extra,42);assert.equal(merged[1].notes,'keep');assert.equal(original.length,2);
});
test('invalid settings and hardware-enabled imports are rejected',()=>{
  for(const value of [null,[],{...D.defaults,vocals:101},{...D.defaults,bass:true},{...D.defaults,bass:null},{...D.defaults,bass:[]}])assert.throws(()=>D.profile(value));
  assert.throws(()=>D.importInventory([],{schema:'soundpilot.inventory.export.v1',devices:[],hardware_writes_enabled:true}));
  assert.throws(()=>D.inventory(Array.from({length:201},()=>({id:'test'}))));
});
test('failed backup write leaves original user data untouched',()=>{
  const data=JSON.stringify(D.defaults);const s=storage({[D.keys.profile]:data});
  s.setItem=()=>{throw new Error('quota exceeded');};
  assert.throws(()=>D.save(s,D.keys.profile,{...D.defaults,vocals:1}));
  assert.equal(s.getItem(D.keys.profile),data);
});
