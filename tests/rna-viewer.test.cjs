const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=fs.existsSync(path.join(__dirname,'../web/rna-viewer.js'))?'../':'../../';
const {assetUrl,fitBox,zoomBox,nucleotideSize}=require(path.join(__dirname,root,'web/rna-viewer.js'));
test('RNA viewer accepts only local RNA SVG assets',()=>{
 const base='https://example.org/SpliceVis/web/rna-viewer.html';
 assert.equal(assetUrl('../rna_2d/8i0u.svg',base),'https://example.org/SpliceVis/rna_2d/8i0u.svg');
 for(const bad of ['https://evil.org/rna.svg','../web/script.js','../rna_2d/../other.svg','../rna_2d/a.svg?x=1','javascript:alert(1)'])assert.throws(()=>assetUrl(bad,base));
});
test('fit contains the entire selected RNA without stretching and zoom retains the pointer anchor',()=>{
 const box={x:100,y:200,w:820,h:520},fit=fitBox(box,2);
 assert.equal(fit.w/fit.h,2);assert.ok(fit.x<=box.x&&fit.y<=box.y);assert.ok(fit.x+fit.w>=box.x+box.w&&fit.y+fit.h>=box.y+box.h);
 const zoom=zoomBox(fit,.8,.2,.7);
 assert.ok(Math.abs(zoom.x+zoom.w*.2-(fit.x+fit.w*.2))<1e-9);
 assert.ok(Math.abs(zoom.y+zoom.h*.7-(fit.y+fit.h*.7))<1e-9);
});
test('dense RNA tracks use smaller glyphs and feature dots while sparse layouts retain original sizes',()=>{
 const dense=nucleotideSize(Array.from({length:100},(_,i)=>({x:i*3,y:0})));
 assert.ok(dense.font<4);assert.equal(dense.radius,1.5);
 assert.deepEqual(nucleotideSize([{x:0,y:0},{x:40,y:0}]),{font:12,radius:9.2});
 assert.deepEqual(nucleotideSize([]),{font:12,radius:7});
});
const {baseTarget,featureResidues}=require(path.join(__dirname,root,'web/rna-viewer.js'));
test('RNA clicks use deposited numbering, rejecting missing or ambiguous author IDs',()=>{
 assert.deepEqual(baseTarget('/G seq 59 auth 1'),{chain:'G',seq:59,auth:1});
 assert.deepEqual(baseTarget('/G seq 1 auth -12'),{chain:'G',seq:1,auth:-12});
 for(const text of ['/G seq 59','/G seq 59 auth 1A','/G seq 59 auth ?'])assert.equal(baseTarget(text),null);
});
test('feature clicks map exact sequence ranges through modelled bases, never through label numbers',()=>{
 const bases=[baseTarget('/G seq 59 auth 1'),baseTarget('/G seq 60 auth 2'),baseTarget('/H seq 60 auth 60'),baseTarget('/G seq 61'),baseTarget('/G seq 62 auth 5')];
 assert.deepEqual(featureResidues(bases,'G',[[59,62]]),[1,2,5]);
 assert.deepEqual(featureResidues(bases,'G',[[60,60]]),[2]);
 assert.deepEqual(featureResidues(bases,'G',[[1,6]]),[]);
});
const {contactInfo,nearestPoint}=require(path.join(__dirname,root,'web/rna-viewer.js'));
test('contacts retain chain IDs, sequence ranges, counts and FR3D classes from the saved SVG',()=>{
 assert.deepEqual(contactInfo('2A:3-13 to 6A:85-85; 9 FR3D interactions; cWW,tHS'),{
  ends:[{chain:'2A',range:'3–13'},{chain:'6A',range:'85'}],count:9,types:'cWW,tHS'
 });
 assert.equal(contactInfo('Feature overlays'),null);
});
test('reading focus picks the nearest drawn base in diagram coordinates',()=>{
 const points=[{x:200,y:40},{x:212,y:42},{x:220,y:107}];
 assert.equal(nearestPoint(points,{x:213,y:44}),points[1]);
 assert.equal(nearestPoint([],{x:0,y:0}),null);
});
test('the overview fits a wide viewport using multiple non-overlapping columns',()=>{
 const {arrangeCards}=require(path.join(__dirname,root,'web/rna-viewer.js'));
 const cards=Array(5).fill({w:800,h:600}),layout=arrangeCards(cards,2);
 assert.ok(new Set(layout.positions.map(p=>p.x)).size>1);
 for(const [i,p] of layout.positions.entries()){
  assert.ok(p.x+800<=layout.w && p.y+600<=layout.h);
  for(const q of layout.positions.slice(i+1))assert.ok(Math.abs(q.x-p.x)>=800 || Math.abs(q.y-p.y)>=600);
 }
});
