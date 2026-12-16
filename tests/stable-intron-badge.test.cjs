const {readFileSync}=require('node:fs');
const {join}=require('node:path');
const assert=require('node:assert/strict');
const test=require('node:test');
const vm=require('node:vm');
const root=join(__dirname,'..');
const js=readFileSync(join(root,'web/dashboard.js'),'utf8');
const read=name=>js.match(new RegExp(`function ${name}\\(r\\)\\{[\\s\\S]*?\\n    \\}`))[0];
const cx=vm.createContext({annotationBadge:(label,cls)=>({label,cls})});
vm.runInContext(read('isStableIntronComplex')+'\n'+read('stableIntronBadge'),cx);
const records=JSON.parse(readFileSync(join(root,'data/structures.json'))).records;
test('only the two yeast stable-intron deposits get the new badge',()=>{
 const tagged=records.filter(r=>cx.stableIntronBadge(r));
 assert.deepEqual(tagged.map(r=>r.pdb_id).sort(),['9zj9','9zja']);
 assert.equal(cx.stableIntronBadge({title:'Canonical Bact',paper_title:tagged[0].title}),'');
 for(const r of tagged){
  assert.equal(cx.stableIntronBadge(r).label,'stable intron');
  assert.equal(r.state,'Off-cycle');
  assert.equal(r.rna_count,5);
  assert.deepEqual(r.substrate_types.map(x=>[x.family,x.chains]),[['Excised linear intron','I']]);
  assert.ok(r.has_prpf8);
  assert.match(r.primary_map.emdb_id,/^EMD-7431[23]$/);
 }
});
