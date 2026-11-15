/* Loopback-only backend selection for Python-served pages and VS Code Live Server. */
(function(root, factory) {
  const api=factory();
  if(typeof module==='object'&&module.exports)module.exports=api;
  else {
    let storage;try{storage=root.localStorage;}catch{}
    const connection=api.create({fetch:root.fetch.bind(root),origin:root.location.origin,storage,
      notify:()=>root.dispatchEvent(new Event('soundpilot:backendchange'))});
    root.SoundPilotConnection=connection;
  }
})(globalThis,function(){
  'use strict';
  function validate(value){
    const u=new URL(value);
    if(u.protocol!=='http:'||!['127.0.0.1','localhost'].includes(u.hostname)||u.username||u.password||u.search||u.hash||u.pathname!=='/'||!u.port)throw Error('Use a loopback backend address such as http://127.0.0.1:8765');
    return u.origin;
  }
  function create({fetch,origin,storage,notify=()=>{}}){
    let base='http://127.0.0.1:8765',revision=0;
    try{const saved=storage?.getItem('soundpilot.backend.v06');if(saved)base=validate(JSON.parse(saved));}catch{}
    // Detect the Python-served page without assuming its port. A static Live Server
    // returns 404 here; no capture or mixer operation is triggered by this request.
    const ready=(async()=>{
      try{
        validate(origin);
        const response=await fetch(origin+'/api/state',{signal:AbortSignal.timeout(1500),cache:'no-store'});
        if(!response.ok)return;
        const s=await response.json();
        if(revision===0&&['0.6.0','0.7.0','0.8.0','0.9.0','0.9.1','0.9.2','0.9.3'].includes(s.version)&&s.mixer_control==='disabled')base=origin;
      }catch{}
    })();
    return {ready,get base(){return base;},get revision(){return revision;},
      setBase(value){base=validate(value);revision++;try{storage?.setItem('soundpilot.backend.v06',JSON.stringify(base));}catch{}notify();return base;},
      async request(path,options={}){
        if(typeof path!=='string'||path.length>600||!/^\/api\/(?:state|health|lifecycle|offline-lab|setup(?:\/(?:patch-guide|church-config))?|simulation|mixing|hearing\/config|soundcheck)(?:\?[^#]*)?$/.test(path))throw Error('Unsupported local API path');
        await ready;
        return fetch(base+path,options);
      }};
  }
  return {validate,create};
});
