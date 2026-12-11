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
 const items=api.components(record),protein=items.find(c=>c.kind==='protein'),rna=items.find(c=>c.wholeRna),feature=items.find(c=>c.label==="5' exon");
 assert.equal(rna.label,'(pre-)mRNA');assert.deepEqual(rna.queries,[{auth_asym_id:'G'}]);
 assert.equal(feature.parentKey,rna.parentKey);assert.deepEqual(feature.keys,['rna:substrate:exon_5']);
 assert.deepEqual(protein.keys,['protein:PRPF8']);assert.equal(protein.color,'#112233');
 assert.deepEqual(feature.queries,[{auth_asym_id:'G',beg_auth_seq_id:1,end_auth_seq_id:12}]);
 const s=scene();s.entries[0].components=items;assert.doesNotThrow(()=>api.script(s,template));
 s.entries[0].components[0].queries[0].residue_number=12;assert.throws(()=>api.script(s,template),/cannot yet be exported/);
});
