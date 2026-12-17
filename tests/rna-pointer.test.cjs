const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const ctx=vm.createContext({DOMPoint:class{
  constructor(x,y){this.x=x;this.y=y;}
  matrixTransform(fn){return fn(this);}
}});
vm.runInContext(fs.readFileSync(path.join(__dirname,'../web/rna-pointer.js'),'utf8'),ctx);
const nodes=[[0,0,'A'],[21,0,'A'],[21,22,'B']];
function hit(x,y,scale,chain){
  const svg={getScreenCTM:()=>({a:scale,b:0,inverse:()=>p=>({x:(p.x-110)/scale,y:(p.y-90)/scale})})};
  return ctx.SpliceVisRnaPointer.nearest(svg,{clientX:110+x,clientY:90+y},nodes,n=>n,chain);
}
test('Off-centre grabs snap to the nearest base with a fixed screen tolerance',()=>{
  assert.equal(hit(5,-4,.25),nodes[1]);
  assert.equal(hit(42,-4,2),nodes[1]);
  assert.equal(hit(5,-9,.25),undefined);
});
test('Dragging along a strand ignores nearby bases on the other strand',()=>{
  assert.equal(hit(5,4,.25),nodes[2]);
  assert.equal(hit(5,4,.25,'A'),nodes[1]);
  assert.equal(hit(5,30,.25,'A'),undefined);
});
