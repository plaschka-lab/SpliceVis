const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=fs.existsSync(path.join(__dirname,'../web/rna-tab-link.js'))?'../':'../../';
const {host,client,validToken}=require(path.join(__dirname,root,'web/rna-tab-link.js'));
class Channel{
 static rooms=new Map();
 constructor(name){this.name=name;this.closed=false;const room=Channel.rooms.get(name)||new Set();room.add(this);Channel.rooms.set(name,room);}
 postMessage(data){for(const peer of Channel.rooms.get(this.name)||[])if(peer!==this&&!peer.closed)queueMicrotask(()=>{if(!peer.closed)peer.onmessage?.({data});});}
 close(){this.closed=true;Channel.rooms.get(this.name).delete(this);}
}
const flush=()=>new Promise(resolve=>setImmediate(resolve));
function fixture(token,pdb='8i0u'){
 let time=10000,tick,page={pdb,active:true},calls=[],states=[],results=[];
 const h=host({token,Channel,current:()=>page,focus:async p=>{calls.push(p);return true;}});
 const c=client({token,pdb,clientId:token+'-client',Channel,onState:s=>states.push(s),onResult:s=>results.push(s),now:()=>time,every:f=>{tick=f;return 1;},cancel:()=>{}});
 return{h,c,calls,states,results,page,tick:()=>tick(),advance:n=>time+=n};
}
const selection={pdb_id:'8i0u',chain:'B',auth_residues:[38,39,40,41,42],label:'loop I'};
test('linked RNA tab focuses only its originating page, with a returned confirmation',async()=>{
 const a=fixture('aaaaaaaaaaaaaaaaaaaa'),b=fixture('bbbbbbbbbbbbbbbbbbbb');await flush();
 assert.equal(a.states.at(-1),true);assert.equal(a.c.select(selection),true);await flush();
 assert.equal(a.calls.length,1);assert.equal(b.calls.length,0);assert.match(a.results.at(-1),/Focused loop I.*5 modelled/);a.h.close();a.c.close();b.h.close();b.c.close();
});
test('structure/workspace changes block selection and reconnect on return',async()=>{
 const f=fixture('cccccccccccccccccccc');await flush();f.page.pdb='9gcl';
 // A click before the next heartbeat must still be rejected by the host.
 f.c.select(selection);await flush();assert.equal(f.calls.length,0);assert.match(f.results.at(-1),/another structure/);
 f.tick();await flush();assert.equal(f.states.at(-1),false);
 f.page.pdb='8i0u';f.page.active=false;f.tick();await flush();assert.equal(f.states.at(-1),false);
 f.page.active=true;f.tick();await flush();assert.equal(f.states.at(-1),true);f.h.close();f.c.close();
});
test('closed originating page becomes disconnected and does not claim successful focus',async()=>{
 const f=fixture('dddddddddddddddddddd');await flush();f.h.close();f.advance(8000);f.tick();await flush();
 assert.equal(f.states.at(-1),false);assert.equal(f.c.select(selection),false);assert.match(f.results.at(-1),/Not connected/);assert.equal(f.calls.length,0);f.c.close();
});
test('cross-PDB and invalid residue payloads cannot focus the host',async()=>{
 const f=fixture('eeeeeeeeeeeeeeeeeeee');await flush();
 f.c.select({...selection,pdb_id:'9gcl'});f.c.select({...selection,auth_residues:[NaN]});await flush();assert.equal(f.calls.length,0);f.h.close();f.c.close();
});
test('connection is optional on unsupported browsers and malformed tokens are rejected',()=>{
 assert.equal(validToken('short'),false);assert.equal(validToken('../evil'),false);
 assert.equal(client({token:'aaaaaaaaaaaaaaaaaaaa',Channel:null}),null);
 assert.equal(host({token:'short',Channel}),null);
});
