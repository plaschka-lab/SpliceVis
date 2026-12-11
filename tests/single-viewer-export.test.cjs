const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=fs.existsSync(path.join(__dirname,'../web/single-viewer-export.js'))?path.resolve(__dirname,'..'):path.resolve(__dirname,'../..');
const api=require(path.join(root,'web/single-viewer-export.js')),exporter=require(path.join(root,'web/comparison-export.js'));
const identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1],column=values=>({value:i=>values[i]});
function fixture(){
 const model={modelNum:1,atomicHierarchy:{residueAtomSegments:{index:[0,1,2]},chainAtomSegments:{index:[0,0,0]},atoms:{label_atom_id:column(['P','P','P']),label_alt_id:column(['','',''])},chains:{auth_asym_id:column(['RNA'])},residues:{auth_seq_id:column([-1,1,2]),pdbx_PDB_ins_code:column(['','A',''])}},atomicConformation:{x:[1,2,3],y:[4,5,6],z:[7,8,9]}};
 const structure={models:[model],units:[{conformation:{operator:{matrix:identity.slice()}}}]};
 const camera={viewport:{width:800,height:400},projection:[.02],getSnapshot:()=>({mode:'orthographic',position:[0,0,100],target:[0,0,0],up:[0,1,0],fov:Math.PI/4})};
 return {structure,instance:{plugin:{canvas3d:{camera},managers:{structure:{hierarchy:{current:{structures:[{cell:{obj:{data:structure}}}]}}}}}}};
}
test('single RNA-only model exports live coordinate evidence, camera and cumulative visibility',()=>{
 const {instance}=fixture(),display={queries:[{auth_asym_id:'RNA',beg_auth_seq_id:1,end_auth_seq_id:2}],opacityOperations:[{action:'highlight',queries:[{auth_asym_id:'RNA'}]},{action:'hide',queries:[{auth_asym_id:'RNA',beg_auth_seq_id:2,end_auth_seq_id:2}]}]};
 const scene=api.scene(instance,{pdb_id:'6id0'},display),entry=scene.entries[0];
 assert.equal(scene.mode,'single');assert.equal(entry.camera.fieldWidth,100);assert.equal(entry.probes[1].ins_code,'A');assert.equal(entry.probes[0].atom,'P');assert.deepEqual(entry.opacityOperations,display.opacityOperations);
 assert.doesNotThrow(()=>exporter.script(scene,fs.readFileSync(path.join(root,'web/comparison-scene.py'),'utf8')));
 entry.opacityOperations[0].action='bad';assert.throws(()=>exporter.script(scene,fs.readFileSync(path.join(root,'web/comparison-scene.py'),'utf8')),/visibility/);
});
test('unready or transformed assemblies fail rather than exporting a misleading scene',()=>{
 assert.throws(()=>api.scene({},{}),/finish loading/);
 const {instance,structure}=fixture();structure.units[0].conformation.operator.matrix[12]=10;
 assert.throws(()=>api.scene(instance,{pdb_id:'6id0'},{queries:[],opacityOperations:[]}),/transformed copies/);
});
