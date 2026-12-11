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
