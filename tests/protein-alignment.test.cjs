const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=fs.existsSync(path.join(__dirname,'../web/protein-alignment.js'))?'../':'../../';
const api=require(path.join(__dirname,root,'web/protein-alignment.js'));
const points=n=>Array.from({length:n},(_,i)=>[Math.cos(i*.51)*12,Math.sin(i*.51)*12,i*.4]);
const move=p=>[-p[1]+35,p[0]-12,p[2]+7];
const transform=(m,p)=>[0,1,2].map(r=>m[12+r]+m[r]*p[0]+m[4+r]*p[1]+m[8+r]*p[2]);
test('Mol* fitting produces a proper mobile-to-reference transform for small proteins',()=>{
 const a=points(40),b=a.map(move),fit=api.fitCoordinates(a,b);
 assert.equal(fit.fitResidues,40);assert.ok(fit.rmsd<1e-5);
 a.forEach((p,i)=>assert.ok(Math.hypot(...transform(fit.matrix,b[i]).map((v,j)=>v-p[j]))<1e-5));
 assert.ok(fit.matrix.every(Number.isFinite));
});
test('sequence mapping handles insertions and ignores author residue numbers',()=>{
 const a='ACDEFGHIKLMNPQRSTVWY',b='ACDEFGHIKAAALMNPQRSTVWY';
 const {pairs,identity}=api.correspondences(a,b);
 assert.equal(identity,1);assert.deepEqual(pairs.at(-1),[19,22]);
 const r={sequence:a,atoms:new Map(points(a.length).map((xyz,i)=>[i,{xyz}]))};
 const m={sequence:b,atoms:new Map(pairs.map(([i,j])=>[j,{xyz:move(r.atoms.get(i).xyz)}]))};
 const fit=api.fitChains(r,m);assert.equal(fit.matchedResidues,20);assert.ok(fit.rmsd<1e-5);
});
test('too-short, unrelated, collinear and nonfinite fits are rejected',()=>{
 assert.throws(()=>api.fitCoordinates(points(9),points(9)),/10 matched/);
 assert.throws(()=>api.correspondences('A'.repeat(30),'W'.repeat(30)),/identity/);
 assert.throws(()=>api.fitCoordinates(Array.from({length:40},(_,i)=>[i,0,0]),Array.from({length:40},(_,i)=>[i,0,0])),/No stable core/);
 const a=points(40);a[1][0]=NaN;assert.throws(()=>api.fitCoordinates(a,points(40)),/10 matched/);
});
test('extracts deposited sequence positions and raw CA coordinates, with deterministic alternate locations',()=>{
 const column=a=>({value:i=>a[i],toArray:()=>a});
 const h={chains:{_rowCount:1,auth_asym_id:column(['X'])},index:{getEntityFromChain:()=>0},chainAtomSegments:{index:[0,0,0,0]},residueAtomSegments:{index:[0,0,1,2]},atoms:{label_atom_id:column(['CA','CA','CA','N']),label_alt_id:column(['B','A','',''])},residues:{label_seq_id:column([10,12,13])}};
 const model={modelNum:1,atomicHierarchy:h,atomicConformation:{x:[99,1,2,3],y:[0,0,0,0],z:[0,0,0,0]},sequence:{byEntityKey:{0:{sequence:{code:column(['A','C','D','E']),seqId:column([10,11,12,13])}}}}};
 const r=api.chainData({models:[model]},'X');assert.deepEqual(r.atoms.get(0).xyz,[1,0,0]);assert.deepEqual(r.atoms.get(2).xyz,[2,0,0]);assert.equal(r.atoms.has(1),false);
 assert.throws(()=>api.chainData({models:[model]},'Z'),/missing or ambiguous/);
 // The author label is reused by a solvent/ion chain with no polymer seq ID.
 h.chains._rowCount=2;h.chains.auth_asym_id=column(['X','X']);
 h.chainAtomSegments.index.push(1);h.residueAtomSegments.index.push(3);
 h.atoms.label_atom_id=column(['CA','CA','CA','N','CA']);h.residues.label_seq_id=column([10,12,13,0]);
 model.atomicConformation.x.push(999);model.atomicConformation.y.push(0);model.atomicConformation.z.push(0);
 assert.equal(api.chainData({models:[model]},'X').atoms.size,2);
});
test('real PRPF8 moving-domain case remains fit-able in-browser with a visible core warning',()=>{
 const fixture=path.join(__dirname,'fixtures/7abg-9s2f-prpf8-ca.json');
 const {reference,mobile}=JSON.parse(fs.readFileSync(fixture));
 const fit=api.fitCoordinates(reference,mobile),reverse=api.fitCoordinates(mobile,reference);
 assert.equal(fit.matchedResidues,1877);assert.ok(fit.fitResidues>=800);assert.ok(fit.rmsd<2);assert.ok(fit.warning);
 assert.equal(fit.fitResidues,reverse.fitResidues);
 reference.slice(0,20).forEach(p=>assert.ok(Math.hypot(...transform(fit.matrix,transform(reverse.matrix,p)).map((v,i)=>v-p[i]))<1e-4));
});

test('PRPF8 borderline-residue cycles converge for 8C6J / 8I0W',()=>{
 const fixture=JSON.parse(fs.readFileSync(path.join(__dirname,'fixtures/8c6j-8i0w-ca.json'),'utf8'));
 for(const [a,b] of [[fixture.reference,fixture.mobile],[fixture.mobile,fixture.reference]]){
  const fit=api.fitCoordinates(a,b);
  assert.ok(fit.fitResidues>=1400);assert.ok(fit.rmsd<1.4);assert.ok(fit.warning.includes('displacement'));
  assert.ok(fit.allRmsd>30);assert.ok(fit.matrix.every(Number.isFinite));
 }
});
