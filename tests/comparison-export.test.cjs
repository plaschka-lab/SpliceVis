const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const root=fs.existsSync(path.join(__dirname,'../web/comparison-export.js'))?path.resolve(__dirname,'..'):path.resolve(__dirname,'../..');
const api=require(path.join(root,'web/comparison-export.js'));
const template=fs.readFileSync(path.join(root,'web/comparison-scene.py'),'utf8');
const I=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
const scene=()=>({version:1,reference:'6id0',mode:'side',entries:['6id0','6id1'].map(pdb_id=>({pdb_id,state:'ILS',title:'Quote " and \' and newline\n',transform:I.slice(),probes:[1,2,3].map(n=>({chain:'A',auth_seq_id:n,x:n,y:0,z:0})),palette:[{auth_asym_id:'A',color:'#123456'}],baseOpacity:1,selection:{queries:[{auth_asym_id:'A',beg_auth_seq_id:-2,end_auth_seq_id:10}],options:{highlight:true}},camera:{mode:'orthographic',position:[0,0,100],target:[0,0,0],up:[0,1,0],fieldWidth:100,horizontalFov:40}}))});
test('generated Python embeds the complete snapshot as inert JSON, including quoted labels',()=>{
 const s=scene(),script=api.script(s,template),literal=script.match(/^SCENE = json.loads\((.*)\)$/m)[1];
 assert.deepEqual(JSON.parse(JSON.parse(literal)),s);assert.ok(!script.includes('__SPLICEVIS_SCENE_JSON__'));
 const {spawnSync}=require('node:child_process');
 const result=spawnSync('python3',['-c','import ast,sys; ast.parse(sys.stdin.read())'],{input:script,encoding:'utf8'});
 assert.equal(result.status,0,result.stderr);
});
test('export refuses unsupported selection semantics or invalid cameras rather than silently changing the scene',()=>{
 for(const change of [s=>s.entries[0].selection.queries[0].residue_number=5,s=>s.entries[0].camera.up=[0,0,1],s=>s.entries[0].transform[0]=2,s=>s.entries[0].palette[0].color='red',s=>s.entries[0].probes=[],s=>s.reference='xxxx']){
  const s=scene();change(s);assert.throws(()=>api.script(s,template));
 }
 assert.throws(()=>api.script(scene(),'bad template'));
});

test('exported component controls retain whole RNAs, subfeatures, colours and curated matching keys',()=>{
 const record={comparison_components:[
  {type:'protein',key:'protein:PRPF8',label:'PRPF8',matched:true,chains:['A'],color_hex:'#112233'},
  {type:'rna',key:'rna:substrate',label:'mRNA',matched:true,chains:['G'],color_hex:'#445566'}
 ],molstar_feature_selections:[{kind:'substrate',feature:'exon_5',label:"5' exon",color:'#778899',queries:[{auth_asym_id:'G',beg_auth_seq_id:1,end_auth_seq_id:12,color:'#778899',focus:true}]}]};
 const items=api.components(record,[{canonical_chain_ids:[{identity:'PRPF8',subcomplex:'U5 snRNP'}]}]),protein=items.find(c=>c.kind==='protein'),rna=items.find(c=>c.wholeRna),feature=items.find(c=>c.label==="5' exon");
 assert.equal(rna.label,'(pre-)mRNA');assert.deepEqual(rna.queries,[{auth_asym_id:'G'}]);
 assert.equal(feature.parentKey,rna.parentKey);assert.deepEqual(feature.keys,['rna:substrate:exon_5']);
 assert.equal(protein.proteinGroup,'U5 snRNP');assert.deepEqual(protein.keys,['protein:PRPF8']);assert.equal(protein.color,'#112233');
 assert.deepEqual(feature.queries,[{auth_asym_id:'G',beg_auth_seq_id:1,end_auth_seq_id:12}]);
 const s=scene();s.entries[0].components=items;assert.doesNotThrow(()=>api.script(s,template));
 s.entries[0].components[0].queries[0].residue_number=12;assert.throws(()=>api.script(s,template),/cannot yet be exported/);
});

test('browser script order initializes export with its RNA dependency',()=>{
 const vm=require('node:vm');
 const html=fs.readFileSync(path.join(root,'web/index.html'),'utf8');
 const context=vm.createContext({});
 const scripts=[...html.matchAll(/<script\s+src="([^"?]+)(?:\?[^\"]*)?"/g)].map(m=>m[1]);
 for(const source of scripts.filter(p=>/web\/comparison-(viewer|export|selection)\.js$/.test(p))){
  vm.runInContext(fs.readFileSync(path.join(root,source),'utf8'),context,{filename:source});
 }
 const components=context.SpliceVisComparisonExport.components({comparison_components:[],molstar_feature_selections:[]});
 assert.equal(components.length,0);
 const s=scene();s.entries.forEach(e=>e.components=components);
 assert.ok(context.SpliceVisComparisonExport.script(s,template).includes('restore_scene'));
});

test('export resolves late-loaded RNA controls and reports missing dependencies clearly',()=>{
 const vm=require('node:vm'),context=vm.createContext({});
 for(const source of ['comparison-viewer','comparison-export'])vm.runInContext(fs.readFileSync(path.join(root,'web',source+'.js'),'utf8'),context);
 assert.throws(()=>context.SpliceVisComparisonExport.components({}),/RNA component controls have not loaded/);
 vm.runInContext(fs.readFileSync(path.join(root,'web/comparison-selection.js'),'utf8'),context);
 assert.equal(context.SpliceVisComparisonExport.components({}).length,0);
 assert.throws(()=>context.SpliceVisComparisonExport.components(undefined),/structure is no longer available/);
});

test('all published structures have exportable component metadata',{skip:!fs.existsSync(path.join(root,'data/structures.json'))},()=>{
 const data=JSON.parse(fs.readFileSync(path.join(root,'data/structures.json'),'utf8')),records=data.records;
 for(const record of records){
  const s=scene();s.entries[0].pdb_id=record.pdb_id;s.reference=record.pdb_id;s.entries[1].pdb_id='0xxx';
  s.entries[0].components=api.components(record,data.protein_lookup);
  assert.doesNotThrow(()=>api.script(s,template),record.pdb_id);
 }
});
