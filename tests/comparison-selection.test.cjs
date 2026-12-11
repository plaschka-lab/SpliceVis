const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=fs.existsSync(path.join(__dirname,'../web/comparison-selection.js'))?'../':'../../';
const {match}=require(path.join(__dirname,root,'web/comparison-selection.js'));
const record=(key,chain,matched=true)=>({comparison_components:[{key,type:'protein',chains:[chain],matched}]});
const protein=(chain,label='Same label')=>({chains:[chain],label,color:'#123456',queries:[{auth_asym_id:chain}]});
test('matches canonical proteins across changed deposited chains, never by label or colour',()=>{
 const result=match(record('protein:PRPF8','A'),'protein',[protein('A')],record('protein:PRPF8','Z'),[protein('Z','Prp8')]);
 assert.deepEqual(result.queries,[{auth_asym_id:'Z'}]);assert.deepEqual(result.indices,[0]);
 assert.equal(match(record('protein:PRPF8','A'),'protein',[protein('A')],record('protein:OTHER','A'),[protein('A')]).queries.length,0);
});
test('unassigned identities and distinct Sm-ring contexts do not propagate',()=>{
 assert.equal(match(record('protein:unassigned:x','A',false),'protein',[protein('A')],record('protein:unassigned:x','B',false),[protein('B')]).queries.length,0);
 assert.equal(match(record('protein:U2:SNRPD1','A'),'protein',[protein('A')],record('protein:U5:SNRPD1','B'),[protein('B')]).queries.length,0);
});
test('RNA features retain target residue ranges rather than copying source numbering',()=>{
 const a={kind:'snRNA',feature:'U5_loop_I',queries:[{auth_asym_id:'B',beg_auth_seq_id:38,end_auth_seq_id:42}]};
 const b={kind:'snRNA',feature:'U5_loop_I',queries:[{auth_asym_id:'7',beg_auth_seq_id:90,end_auth_seq_id:94}]};
 assert.deepEqual(match({},'rna',[a],{},[b]).queries,b.queries);
 assert.equal(match({},'rna',[a],{},[{...b,feature:'U2_loop_I'}]).queries.length,0);
});
test('multiple selected proteins use only available matches and report partial coverage',()=>{
 const source={comparison_components:[...record('protein:A','A').comparison_components,...record('protein:B','B').comparison_components]};
 const result=match(source,'protein',[protein('A'),protein('B')],record('protein:A','X'),[protein('X')]);
 assert.deepEqual(result.queries,[{auth_asym_id:'X'}]);assert.equal(result.partial,true);
});
test('a colour/label group containing several identities selects only matching target chains',()=>{
 const target={comparison_components:[...record('protein:A','X').comparison_components,...record('protein:B','Y').comparison_components]};
 const group={chains:['X','Y'],queries:[{auth_asym_id:'X'},{auth_asym_id:'Y'}]};
 assert.deepEqual(match(record('protein:A','A'),'protein',[protein('A')],target,[group]).queries,[{auth_asym_id:'X'}]);
});

const {rnaItems,rnaGroups}=require(path.join(__dirname,root,'web/comparison-selection.js'));
const rnaRecord=(chain='F')=>({comparison_components:[{key:'rna:U6 snRNA',label:'U6 snRNA',type:'rna',matched:true,chains:[chain],color_hex:'#EF4444'}],molstar_feature_selections:[{kind:'snRNA',feature:'U6_ISL',label:'U6 internal stem-loop',chain,queries:[{auth_asym_id:chain,beg_auth_seq_id:56,end_auth_seq_id:79}]}]});
test('whole RNA selects complete chains and matching target RNA uses its own chains',()=>{
 const source=rnaRecord(),target=rnaRecord('Z'),a=rnaItems(source),b=rnaItems(target);
 assert.deepEqual(a[0].queries,[{auth_asym_id:'F'}]);
 assert.equal(a[1].parentKey,a[0].parentKey);
 assert.deepEqual(match(source,'rna',[a[0]],target,b).queries,[{auth_asym_id:'Z'}]);
 assert.deepEqual(match(source,'rna',[a[1]],target,b).queries,b[1].queries);
});
test('whole RNA with no annotations remains selectable; minor RNAs are distinct',()=>{
 const target=rnaRecord('X');target.molstar_feature_selections=[];
 assert.equal(rnaItems(target).length,1);
 target.comparison_components[0].key='rna:U6atac snRNA';
 assert.deepEqual(match(rnaRecord(),'rna',[rnaItems(rnaRecord())[0]],target,rnaItems(target)).queries,[]);
});
test('child search retains the parent context without suppressing matching regions',()=>{
 const items=rnaItems(rnaRecord()),groups=rnaGroups(items,item=>item.label.includes('stem-loop'));
 assert.equal(groups.length,1);assert.equal(groups[0].parent.item.wholeRna,true);
 assert.equal(groups[0].children.length,1);assert.equal(groups[0].children[0].index,1);
 assert.equal(rnaGroups(items,()=>false).length,0);
});
test('local fallback RNA has no guessed cross-structure identity; orphan features survive',()=>{
 const r={rnas:[{name:'RNA',chains:'X; Y'}],molstar_feature_selections:[{feature:'orphan',queries:[{auth_asym_id:'Z'}]}]};
 const items=rnaItems(r);assert.deepEqual(items[0].queries,[{auth_asym_id:'X'},{auth_asym_id:'Y'}]);
 assert.deepEqual(match(r,'rna',[items[0]],r,items).queries,[]);
 assert.equal(rnaGroups(items,()=>true).length,2);
});

test('missing feature notices name only unmatched selections, including partial matches',()=>{
 const source=rnaRecord(),target=rnaRecord('Z');
 source.molstar_feature_selections.push({kind:'substrate',feature:'exon_5',label:"5' exon",queries:[{auth_asym_id:'G',beg_auth_seq_id:1,end_auth_seq_id:10}]});
 const result=match(source,'rna',rnaItems(source),target,rnaItems(target));
 assert.deepEqual(result.missing,["5' exon"]);assert.equal(result.partial,true);
 assert.deepEqual(match(source,'rna',[],target,rnaItems(target)).missing,[]);
});
test('pre-mRNA display name changes without changing its matching identity',()=>{
 const r={comparison_components:[{key:'rna:mRNA',label:'mRNA',type:'rna',chains:['G'],matched:true}]};
 const [item]=rnaItems(r);assert.equal(item.label,'(pre-)mRNA');
 assert.equal(item.componentKey,'rna:mRNA');assert.deepEqual(match(r,'rna',[item],r,[item]).missing,[]);
});

test('protein complex groups use curated identity and keep Sm-ring context',()=>{
 const {proteinGroups}=require(path.join(__dirname,root,'web/comparison-selection.js'));
 const lookup=[{class_family:'U5 snRNP',canonical_chain_ids:[{identity:'PRPF8',subcomplex:'U5 snRNP'}]},{class_family:'Sm',canonical_chain_ids:[{identity:'U2:SNRPD1',subcomplex:'U2 Sm ring'},{identity:'U5:SNRPD1',subcomplex:'U5 Sm ring'}]},{class_family:'PRP19 complex',canonical_chain_ids:[{identity:'PRPF19',subcomplex:'NTC/PRP19'}]}];
 const ids=['PRPF8','U2:SNRPD1','U5:SNRPD1','PRPF19','unknown'];
 const r={comparison_components:ids.map((id,i)=>({key:'protein:'+id,type:'protein',chains:[String(i)],matched:id!=='unknown'}))};
 const items=ids.map((id,i)=>protein(String(i),id)),groups=proteinGroups(r,items,lookup);
 assert.deepEqual(groups.find(g=>g.label==='U5 snRNP').children.map(c=>c.index),[0,2]);
 assert.deepEqual(groups.find(g=>g.label==='U2 snRNP').children.map(c=>c.index),[1]);
 assert.equal(groups.find(g=>g.label==='NTC / PRP19 complex').children[0].index,3);
 assert.equal(groups.at(-1).label,'Other / unclassified');
 assert.equal(groups.flatMap(g=>g.children).length,items.length);
 assert.equal(proteinGroups(record('protein:PRPF8','A',false),[protein('A')],lookup)[0].label,'Other / unclassified');
});

test('YJU2B is a disassembly factor without changing its established colour or chain id',{skip:!fs.existsSync(path.join(__dirname,root,'data/structures.json'))},()=>{
 const data=JSON.parse(fs.readFileSync(path.join(__dirname,root,'data/structures.json'),'utf8'));
 const protein=data.protein_lookup.find(p=>p.canonical_chain_ids?.some(c=>c.identity==='YJU2B'));
 assert.equal(protein.class_family,'Disassembly factors');assert.equal(protein.color_hex,'#DA70D6');
 const id=protein.canonical_chain_ids.find(c=>c.identity==='YJU2B');assert.equal(id.chain_id,'XB7');assert.equal(id.subcomplex,'Disassembly factors');
});
