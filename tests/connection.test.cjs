const {test}=require('node:test');
const assert=require('node:assert/strict');
const {validate,create}=require('../connection.js');
test('backend addresses stay on loopback and reject credentials, paths and remote hosts',()=>{
  assert.equal(validate('http://127.0.0.1:8765/'),'http://127.0.0.1:8765');
  for(const value of ['https://example.com:8765','http://192.168.1.20:8765','http://localhost:8765/path','http://user@localhost:8765','http://localhost:8765?x=1','file:///test'])assert.throws(()=>validate(value));
});
test('a Python-served custom port is discovered without starting capture',async()=>{
  const requests=[];const conn=create({origin:'http://localhost:9999',fetch:async(url)=>{requests.push(url);return {ok:true,json:async()=>({version:'0.6.0',mixer_control:'disabled'})};}});
  await conn.request('/api/simulation');assert.equal(conn.base,'http://localhost:9999');
  assert.deepEqual(requests,['http://localhost:9999/api/state','http://localhost:9999/api/simulation']);
});
test('a static Live Server uses the loopback backend and supports explicit port changes',async()=>{
  const requests=[];let changes=0;
  const conn=create({origin:'http://127.0.0.1:5500',notify:()=>changes++,fetch:async(url)=>{requests.push(url);return {ok:false};}});
  await conn.ready;assert.equal(conn.base,'http://127.0.0.1:8765');
  conn.setBase('http://localhost:8766/');await conn.request('/api/state');
  assert.equal(requests.at(-1),'http://localhost:8766/api/state');assert.equal(changes,1);
  await assert.rejects(()=>conn.request('/api/hardware'));
});
test('late discovery cannot override an explicit operator connection',async()=>{
  let finish;const conn=create({origin:'http://localhost:5500',fetch:()=>new Promise(resolve=>{finish=resolve;})});
  conn.setBase('http://127.0.0.1:9999');
  finish({ok:true,json:async()=>({version:'0.6.0',mixer_control:'disabled'})});await conn.ready;
  assert.equal(conn.base,'http://127.0.0.1:9999');
});
test('explicit loopback backend selection survives a static page reload',async()=>{
  const values=new Map();const storage={getItem:k=>values.get(k)||null,setItem:(k,v)=>values.set(k,v)};
  const settings={origin:'http://localhost:5500',storage,fetch:async()=>({ok:false})};
  const a=create(settings);await a.ready;a.setBase('http://localhost:8766');
  const b=create(settings);await b.ready;assert.equal(b.base,'http://localhost:8766');
});
test('v0.7 backend discovery remains compatible with the v0.6 connection workflow',async()=>{
  const conn=create({origin:'http://localhost:9876',fetch:async()=>({ok:true,json:async()=>({version:'0.7.0',mixer_control:'disabled'})})});
  await conn.ready;assert.equal(conn.base,'http://localhost:9876');
});

test('v0.8 discovery and virtual mixing endpoint preserve loopback selection',async()=>{
  const requests=[];const conn=create({origin:'http://localhost:9876',fetch:async(url)=>{requests.push(url);return {ok:true,json:async()=>({version:'0.8.0',mixer_control:'disabled'})};}});
  await conn.ready;assert.equal(conn.base,'http://localhost:9876');await conn.request('/api/mixing');assert.equal(requests.at(-1),'http://localhost:9876/api/mixing');
});
test('v0.9 setup and health remain loopback-scoped',async()=>{const conn=create({origin:'http://localhost:9876',fetch:async()=>({ok:true,json:async()=>({version:'0.9.0',mixer_control:'disabled'})})});await conn.ready;assert.equal(conn.base,'http://localhost:9876');await conn.request('/api/setup/patch-guide?device_id=mic&connector=xlr_mic&input_kind=mic&di=false');await conn.request('/api/health');await assert.rejects(conn.request('/api/setup/../../control'));});
