const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const base=fs.existsSync(path.join(__dirname,'../web/comparison-viewer.js'))?'../web/':'../../web/';
const api=require(path.join(__dirname,base,'comparison-viewer.js'));
const I=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
const probes=[1,2,3].map(n=>({chain:"A",auth_seq_id:n,ins_code:"",atom:"CA",model_num:1,alt_id:'',x:n,y:0,z:0}));
const model=()=>({modelNum:1,atomicConformation:{x:[1,2,3],y:[0,0,0],z:[0,0,0]},atomicHierarchy:{residueAtomSegments:{index:[0,1,2]},chainAtomSegments:{index:[0,0,0]},atoms:{label_atom_id:{value:()=>"CA"},label_alt_id:{value:()=>""}},chains:{auth_asym_id:{value:()=>"A"}},residues:{auth_seq_id:{value:i=>i+1},pdbx_PDB_ins_code:{value:()=>""}}}});
const record=id=>({pdb_id:id,molstar_color_selections:[{auth_asym_id:'A',color:'#123456'}]});
function fixture({fail=false,delay=0}={}){
 const calls=[],instances=[],frames=new Map();let next=0;
 const element=()=>({style:{visibility:""},events:new Map(),replaceChildren(){this.cleared=true;},addEventListener(n,fn){this.events.set(n,fn);},removeEventListener(n){this.events.delete(n);}});
 class Plugin{
  constructor(){instances.push(this);this.visual={select:async x=>calls.push(['select',instances.indexOf(this),x]),clearSelection:async(...x)=>calls.push(['clear',...x]),reset:async()=>{}};}
  async render(element,options){
   calls.push(["render",options]);
   const self=this;let pose={mode:'perspective',position:[0,0,100],target:[0,0,0],up:[0,1,0],radius:50,fov:.7};
   this.plugin={dispose(){calls.push(['dispose']);},canvas3d:{setProps:x=>calls.push(['props',x]),camera:{getSnapshot:()=>structuredClone(pose),setState:x=>{pose={...pose,...structuredClone(x)};calls.push(['camera',instances.indexOf(self),x]);}}},managers:{structure:{component:{state:{options:{quality:"auto"}},async setOptions(value){calls.push(["style",value]);}},hierarchy:{current:{structures:[]}}},interactivity:{lociSelects:{select:(x,g)=>calls.push(['mark',x,g]),deselect:x=>calls.push(['unmark',x]),deselectAll:()=>calls.push(['deselect'])}},camera:{focusLoci:(l,o)=>calls.push(['focus',l,o])}}};
  }
  getLociForParams(queries,number){return {kind:'element-loci',elements:queries.length?[{number}]:[]};}
 }
 Plugin.extensions={MVS:{MVSData:{createBuilder(){const entries=[];return {download({url}){const e={url};entries.push(e);return {parse({format}){e.format=format;return {modelStructure(){return {transform({matrix}){e.matrix=matrix;},component(){return {representation(){}};}};}};}};},getState(){return entries;}};}},async loadMVS(plugin,entries){calls.push(['load',entries]);if(delay)await new Promise(r=>setTimeout(r,delay));if(fail)throw new Error('Bad coordinates');plugin.managers.structure.hierarchy.current.structures=entries.map(()=>({cell:{obj:{data:{elementCount:1000,models:[model()]}}}}));}}};
 const runtime={Plugin,requestAnimationFrame(fn){const id=++next;frames.set(id,fn);return id;},cancelAnimationFrame(id){frames.delete(id);}};
 const options={leftElement:element(),rightElement:element(),reference:record('6id0'),mobile:record('6id1'),referenceProbes:probes,mobileProbes:probes,matrix:[...I.slice(0,12),1,2,3,1]};
 const tick=()=>{const pending=[...frames.values()];frames.clear();pending.forEach(fn=>fn());};
 return {calls,instances,frames,runtime,options,tick};
}
test('rigid transforms accept translation/rotation and inverse restores coordinates',()=>{
 const m=[0,1,0,0,-1,0,0,0,0,0,1,0,10,20,30,1];
 const transform=(a,p)=>[0,1,2].map(r=>a[12+r]+p.reduce((s,v,k)=>s+a[k*4+r]*v,0));
 assert.deepEqual(transform(api.invertMatrix(m),transform(m,[2,3,4])),[2,3,4]);
 assert.notEqual(api.validateMatrix(m),m);
 for(const invalid of [null,[],I.map((v,i)=>i===0?2:v),I.map((v,i)=>i===0?-1:v),I.map((v,i)=>i===3?1:v),I.map((v,i)=>i===0?NaN:v)]) assert.throws(()=>api.validateMatrix(invalid));
});
test('sources validate IDs and distinguish offline CIF from online BCIF',()=>{
 assert.equal(api.coordinateSource(record('6ID0'),false).url,'https://www.ebi.ac.uk/pdbe/entry-files/download/6id0.bcif');
 assert.deepEqual(api.coordinateSource(record('6id0'),true),{url:'pdb/6id0.cif',format:'mmcif'});
 assert.throws(()=>api.coordinateSource(record('../x'),false));
});
test('canonical component colours precede specific feature overlays without mutating data',()=>{
 const r=record('6id0');r.molstar_feature_selections=[{feature:'branch_point_adenosine',color:'#333333',queries:[{auth_asym_id:'R',beg_auth_seq_id:1}]},{feature:'intron',color:'#222222',queries:[{auth_asym_id:'R'}]}];
 const copy=structuredClone(r),p=api.palette(r);assert.deepEqual(r,copy);assert.deepEqual(p.map(v=>v.color),['#123456','#222222','#333333']);
});
test('side-by-side applies fit before display and links cameras in either direction',async()=>{
 const f=fixture(),c=await api.create(f.options,f.runtime);
 assert.equal(f.instances.length,2);
 const loads=f.calls.filter(x=>x[0]==='load');assert.deepEqual(loads[0][1][0].matrix,I);assert.deepEqual(loads[1][1][0].matrix,f.options.matrix);
 assert.ok(f.calls.filter(x=>x[0]==='select').every(x=>x[2].data[0].color==='#123456'));
 f.options.rightElement.events.get('pointerdown')();f.instances[1].plugin.canvas3d.camera.setState({position:[10,20,30]});f.tick();
 assert.deepEqual(f.instances[0].plugin.canvas3d.camera.getSnapshot().position,[10,20,30]);
 c.setSync(false);f.instances[1].plugin.canvas3d.camera.setState({position:[40,50,60]});f.tick();
 assert.deepEqual(f.instances[0].plugin.canvas3d.camera.getSnapshot().position,[10,20,30]);
 c.dispose();assert.equal(f.frames.size,0);assert.equal(f.options.rightElement.events.size,0);assert.equal(f.calls.filter(x=>x[0]==='dispose').length,2);
});
test('overlay uses one canvas and selection keeps both structure markers and colours',async()=>{
 const f=fixture(),c=await api.create({...f.options,overlay:true},f.runtime);
 assert.equal(f.instances.length,1);assert.equal(f.calls.find(x=>x[0]==='load')[1].length,2);
 await c.selectComponent([{auth_asym_id:'A'}],[{auth_asym_id:'B'}],{only:true});
 const marks=f.calls.filter(x=>x[0]==='mark');assert.equal(marks.length,2);assert.deepEqual(marks.map(x=>x[1].loci.elements[0].number),[1,2]);assert.ok(marks.every(x=>x[2]===false));
 const opacity=f.calls.filter(x=>x[0]==='select'&&x[2].nonSelectedOpacity===0);assert.equal(opacity.length,2);assert.ok(opacity.every(x=>x[2].keepColors&&x[2].data[0].color===null));
 c.dispose();
});
test('bad coordinates, invalid fit, timeout and cancellation never leave partial models',async()=>{
 const bad=fixture({fail:true});await assert.rejects(api.create(bad.options,bad.runtime),/Bad coordinates/);assert.ok(bad.options.leftElement.cleared);assert.equal(bad.frames.size,0);
 const invalid=fixture();await assert.rejects(api.create({...invalid.options,matrix:[]},invalid.runtime),/validated/);assert.equal(invalid.instances.length,0);
 const slow=fixture({delay:30});await assert.rejects(api.create({...slow.options,timeoutMs:1},slow.runtime),/timed out/);assert.ok(slow.options.leftElement.cleared);
 const cancelled=fixture({delay:30}),abort=new AbortController(),promise=api.create({...cancelled.options,signal:abort.signal},cancelled.runtime);abort.abort();await assert.rejects(promise,{name:'AbortError'});assert.ok(cancelled.options.leftElement.cleared);
});

test('coordinate probes use original atom positions and reject revised, missing or insertion-mismatched residues',()=>{
 assert.equal(api.validateProbes({models:[model()]},probes),true);
 const revised=model();revised.atomicConformation.x[1]+=0.1;
 assert.throws(()=>api.validateProbes({models:[revised]},probes),/coordinates differ/);
 assert.throws(()=>api.validateProbes({models:[model()]},probes.map(p=>({...p,ins_code:'A'}))),/coordinates differ/);
 assert.throws(()=>api.validateProbes({models:[model()]},[]),/unavailable/);
 assert.throws(()=>api.validateProbes({models:[model()]},probes.map(p=>({...p,model_num:2}))),/coordinates differ/);
 assert.throws(()=>api.validateProbes({models:[model()]},probes.map(p=>({...p,alt_id:'B'}))),/coordinates differ/);
});
test('coordinate version mismatch clears both hidden canvases before exposing the result',async()=>{
 const f=fixture();
 await assert.rejects(api.create({...f.options,mobileProbes:probes.map(p=>({...p,x:p.x+1}))},f.runtime),/6ID1: The downloaded coordinates differ/);
 assert.ok(f.options.leftElement.cleared);assert.ok(f.options.rightElement.cleared);
 assert.equal(f.options.leftElement.style.visibility,'');assert.equal(f.options.rightElement.style.visibility,'');
});

test('comparison uses illustrative styling and hides snapshot playback without removing camera controls',async()=>{
 const f=fixture(),c=await api.create(f.options,f.runtime);
 assert.ok(f.calls.filter(x=>x[0]==='render').every(x=>x[1].hideCanvasControls.includes('snapshotControls')&&x[1].hideCanvasControls.includes('snapshotDescription')&&!x[1].hideCanvasControls.includes('all')&&!x[1].hideCanvasControls.includes('reset')));
 assert.ok(f.calls.filter(x=>x[0]==='style').every(x=>x[1].ignoreLight&&x[1].quality==='auto'));
 const outline=f.calls.find(x=>x[0]==='props'&&x[1].postprocessing)?.[1].postprocessing.outline;
 assert.equal(outline.params.scale,.65);assert.equal(outline.params.color,0);assert.equal(outline.params.includeTransparent,true);
 c.dispose();
});
test('left camera motion synchronizes once and idle frames cannot create a feedback loop',async()=>{
 const f=fixture(),c=await api.create(f.options,f.runtime);
 f.options.leftElement.events.get('pointerdown')();f.instances[0].plugin.canvas3d.camera.setState({position:[12,34,56]});f.tick();
 assert.deepEqual(f.instances[1].plugin.canvas3d.camera.getSnapshot().position,[12,34,56]);
 const writes=f.calls.filter(x=>x[0]==='camera').length;
 for(let i=0;i<10;i++)f.tick();
 assert.equal(f.calls.filter(x=>x[0]==='camera').length,writes);assert.equal(f.frames.size,1);
 c.dispose();f.tick();assert.equal(f.frames.size,0);assert.equal(f.calls.filter(x=>x[0]==='camera').length,writes);
});

test('five views use distinct transforms, synchronize from any view and isolate a protein in every view',async()=>{
 const f=fixture();
 const extras=Array.from({length:3},(_,i)=>({element:{...f.options.rightElement,style:{visibility:''},events:new Map()},record:record(['6icz','6ah0','6exn'][i]),transform:[...I.slice(0,12),i+5,0,0,1],probes}));
 const c=await api.create({...f.options,additional:extras},f.runtime);
 assert.equal(f.instances.length,5);
 assert.deepEqual(f.calls.filter(x=>x[0]==='load').slice(2).map(x=>x[1][0].matrix),extras.map(x=>x.transform));
 extras[2].element.events.get('pointerdown')();f.instances[4].plugin.canvas3d.camera.setState({position:[9,8,7]});f.tick();
 assert.ok(f.instances.every(v=>v.plugin.canvas3d.camera.getSnapshot().position.join()==='9,8,7'));
 const writes=f.calls.filter(x=>x[0]==='camera').length;f.tick();assert.equal(f.calls.filter(x=>x[0]==='camera').length,writes);
 await c.selectComponent([{auth_asym_id:'A'}],[{auth_asym_id:'B'}],{only:true,additionalQueries:extras.map(()=>[{auth_asym_id:'C'}])});
 assert.equal(f.calls.filter(x=>x[0]==='mark').length,5);
 assert.equal(f.calls.filter(x=>x[0]==='select'&&x[2].nonSelectedOpacity===0).length,5);
 await c.reset();c.dispose();assert.equal(f.calls.filter(x=>x[0]==='dispose').length,5);assert.equal(f.frames.size,0);
});
test('bad evidence in an extra view disposes all previously loaded canvases',async()=>{
 const f=fixture(),element={...f.options.rightElement,style:{visibility:''},events:new Map()};
 await assert.rejects(api.create({...f.options,additional:[{element,record:record('6icz'),transform:I,probes:probes.map(p=>({...p,x:99}))}]},f.runtime),/coordinates differ/);
 assert.equal(f.calls.filter(x=>x[0]==='dispose').length,3);assert.ok(element.cleared);assert.equal(f.frames.size,0);
});

test('per-model selections preserve colours and synchronize focus from the chosen view',async()=>{
 const f=fixture(),c=await api.create(f.options,f.runtime);
 await c.selectInView(1,[{auth_asym_id:'B'}],{only:true});
 const last=f.calls.filter(x=>x[0]==='select').at(-1);
 assert.equal(last[1],1);assert.equal(last[2].nonSelectedOpacity,0);assert.equal(last[2].keepColors,true);
 assert.equal(last[2].data[0].color,null);
 assert.ok(f.calls.some(x=>x[0]==='unmark'));
 await c.selectInView(1,[],{focus:false});
 await assert.rejects(c.selectInView(3,[{auth_asym_id:'A'}]),/valid component/);
 c.dispose();
});
test('per-model overlay selection addresses the second model and restores transparency',async()=>{
 const f=fixture(),c=await api.create({...f.options,overlay:true},f.runtime);
 await c.selectInView(1,[{auth_asym_id:'R',beg_auth_seq_id:3,end_auth_seq_id:5}],{only:true});
 const last=f.calls.filter(x=>x[0]==='select').at(-1)[2];
 assert.equal(last.structureNumber,2);assert.equal(last.data[0].opacity,.55);assert.equal(last.data[0].beg_auth_seq_id,3);
 await c.selectInView(1,[],{focus:false});
 assert.equal(f.calls.filter(x=>x[0]==='select').at(-1)[2].data[0].opacity,.55);
 c.dispose();
});

test('highlight retains target colours and opacity while fading surrounding structure, including overlay',async()=>{
 for(const overlay of [false,true]){
  const f=fixture(),c=await api.create({...f.options,overlay},f.runtime);
  await c.selectInView(1,[{auth_asym_id:'R',beg_auth_seq_id:3,end_auth_seq_id:5}],{highlight:true,focus:false});
  const last=f.calls.filter(x=>x[0]==='select').at(-1)[2];
  assert.equal(last.nonSelectedOpacity,.15);assert.equal(last.data[0].opacity,1);assert.equal(last.data[0].color,null);assert.equal(last.keepColors,true);
  assert.equal(last.structureNumber,overlay?2:1);
  await c.selectInView(1,[],{focus:false});c.dispose();
 }
});

test('zooming into a subfeature never changes existing highlights or transparency',async()=>{
 for(const overlay of [false,true]){
  const f=fixture(),c=await api.create({...f.options,overlay},f.runtime);
  await c.selectInView(1,[{auth_asym_id:'R'},{auth_asym_id:'S'}],{highlight:true,focus:false});
  const before=f.calls.length;
  c.focusInView(1,[{auth_asym_id:'R',beg_auth_seq_id:3,end_auth_seq_id:5}]);
  const calls=f.calls.slice(before);
  assert.equal(calls.filter(x=>x[0]==='focus').length,1);
  assert.equal(calls.find(x=>x[0]==='focus')[1].elements[0].number,overlay?2:1);
  assert.ok(calls.every(x=>['focus','camera'].includes(x[0])),JSON.stringify(calls));
  assert.throws(()=>c.focusInView(9,[{auth_asym_id:'R'}]),/valid component/);
  const instance=f.instances[overlay?0:1];
  instance.getLociForParams=()=>({kind:'element-loci',elements:[]});
  const beforeEmpty=f.calls.length;
  assert.throws(()=>c.focusInView(1,[{auth_asym_id:'R'}]),/No modelled atoms/);
  assert.equal(f.calls.length,beforeEmpty);
  c.dispose();
 }
});

function fittingFixture(overlay=false){
 const f=fixture(),key='protein:BUD31';
 for(const r of [f.options.reference,f.options.mobile])r.comparison_components=[{type:'protein',key,label:'BUD31',matched:true,chains:['A']}];
 const result={matrix:[...I.slice(0,12),11,22,33,1],rmsd:.8,allRmsd:2,fitResidues:35,matchedResidues:40,sequenceIdentity:1};
 f.runtime.alignment={chainData:()=>({}),fitChains:()=>result};
 const prepare=()=>{
  for(const instance of f.instances){
   instance.plugin.managers.structure.hierarchy.current.structures.forEach((s,i)=>s.transform={cell:{transform:{ref:'transform-'+i},params:{values:{}}}});
   instance.plugin.state={data:{build(){return {to(ref){return {update(params){return {async commit(){f.calls.push(['transform',f.instances.indexOf(instance),ref,params.transform.params.data]);}};}};}};}}};
  }
 };
 return {...f,key,result,prepare,options:{...f.options,overlay}};
}
test('selected-protein alignment replaces transforms, preserves highlights and restores defaults in side/overlay',async()=>{
 for(const overlay of [false,true]){
  const f=fittingFixture(overlay),c=await api.create(f.options,f.runtime);f.prepare();
  await c.selectInView(1,[{auth_asym_id:'A'}],{highlight:true,focus:false});
  const result=await c.alignOnProtein(f.key);
  assert.deepEqual(c.exportScene().entries[1].transform,f.result.matrix);
  assert.equal(result.protein,'BUD31');assert.equal(result.fits.length,1);
  assert.deepEqual(f.calls.filter(x=>x[0]==='transform').at(-1)[3],f.result.matrix);
  assert.equal(f.calls.filter(x=>x[0]==='select').at(-1)[2].nonSelectedOpacity,.15);
  await c.alignOnProtein(f.key);
  assert.deepEqual(f.calls.filter(x=>x[0]==='transform').at(-1)[3],f.result.matrix);
  await c.restoreAlignment();assert.deepEqual(f.calls.filter(x=>x[0]==='transform').at(-1)[3],f.options.matrix);
  c.dispose();
 }
});
test('ambiguous and failed selected-protein fits leave original transforms untouched',async()=>{
 const f=fittingFixture(),c=await api.create(f.options,f.runtime);f.prepare();
 f.options.mobile.comparison_components[0].chains.push('B');
 await assert.rejects(c.alignOnProtein(f.key),/uniquely assigned/);
 f.options.mobile.comparison_components[0].chains.pop();f.runtime.alignment.fitChains=()=>{throw new Error('Insufficient modelled residues');};
 await assert.rejects(c.alignOnProtein(f.key),/6ID1.*Insufficient/);
 assert.equal(f.calls.filter(x=>x[0]==='transform').length,0);c.dispose();
});
test('all additional viewers receive their own selected-protein transform',async()=>{
 const f=fittingFixture(),extra={element:{...f.options.rightElement,style:{visibility:''},events:new Map()},record:{...record('6icz'),comparison_components:f.options.reference.comparison_components},transform:I,probes};
 const c=await api.create({...f.options,additional:[extra]},f.runtime);f.prepare();
 const result=await c.alignOnProtein(f.key);assert.equal(result.fits.length,2);
 assert.equal(f.calls.filter(x=>x[0]==='transform').length,2);c.dispose();
});

test('a transform update failure restores the previous alignment and selection',async()=>{
 const f=fittingFixture(),c=await api.create(f.options,f.runtime);f.prepare();
 await c.selectInView(1,[{auth_asym_id:'A'}],{highlight:true,focus:false});
 const normal=f.instances[1].plugin.state.data.build;let fail=true;
 f.instances[1].plugin.state.data.build=()=>{if(!fail)return normal();fail=false;return {to(){return {update(){return {async commit(){throw new Error('test transform failure');}};}};}};};
 await assert.rejects(c.alignOnProtein(f.key),/test transform failure/);
 assert.deepEqual(f.calls.filter(x=>x[0]==='transform').at(-1)[3],f.options.matrix);
 assert.equal(f.calls.filter(x=>x[0]==='select').at(-1)[2].nonSelectedOpacity,.15);c.dispose();
});

test('scene export preserves applied styles, independent cameras and matrices without exposing mutable state',async()=>{
 const f=fixture(),c=await api.create(f.options,f.runtime);
 await c.selectInView(0,[{auth_asym_id:'A',beg_auth_seq_id:1,end_auth_seq_id:2}],{highlight:true,focus:false});
 c.setSync(false);f.instances[1].plugin.canvas3d.camera.setState({position:[40,50,60]});
 const scene=c.exportScene();
 assert.equal(scene.reference,'6id0');assert.equal(scene.mode,'side');
 assert.deepEqual(scene.entries[1].transform,f.options.matrix);
 assert.equal(scene.entries[0].selection.options.highlight,true);
 assert.deepEqual(scene.entries[1].camera.position,[40,50,60]);
 assert.equal(scene.entries[0].baseOpacity,1);assert.equal(scene.entries[0].palette[0].color,'#123456');
 scene.entries[0].selection.queries[0].auth_asym_id='BAD';scene.entries[1].transform[12]=999;
 assert.equal(c.exportScene().entries[0].selection.queries[0].auth_asym_id,'A');assert.equal(c.exportScene().entries[1].transform[12],1);
 await c.reset();assert.deepEqual(c.exportScene().entries[0].selection.queries,[]);
 c.dispose();assert.throws(()=>c.exportScene(),/cancelled/);
});
test('overlay export retains its base transparency and blocks a snapshot during updates',async()=>{
 const f=fixture(),c=await api.create({...f.options,overlay:true},f.runtime);
 assert.equal(c.exportScene().entries[1].baseOpacity,.55);
 const update=c.selectComponent([{auth_asym_id:'A'}],[{auth_asym_id:'B'}],{only:true});
 assert.throws(()=>c.exportScene(),/Wait for/);await update;
 assert.equal(c.exportScene().entries[1].selection.options.only,true);c.dispose();
});
