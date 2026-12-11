const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
function fixture(){
 const timers=new Map(),copied=[],status={textContent:''};let id=0,fail=false;
 const button={textContent:'Copy model script',title:'Model only',classList:{add(){},remove(){}}};
 const ctx=vm.createContext({WeakMap,Error,state:{chainMode:'original',helperSource:'github'},DATA:{scriptCache:{}},records:[],
 navigator:{clipboard:{writeText:async text=>{if(fail)throw Error('Clipboard unavailable');copied.push(text);}}},
 document:{getElementById:()=>status},setTimeout:f=>{timers.set(++id,f);return id;},clearTimeout:id=>timers.delete(id)});
 vm.runInContext(fs.readFileSync(require.resolve('../web/script-actions.js'),'utf8'),ctx);
 return{ctx,button,copied,status,timers,fail:value=>fail=value,finish:()=>{for(const f of [...timers.values()])f();timers.clear();}};
}
test('repeated copying restores the original label instead of leaving Copied permanently',async()=>{
 const t=fixture();await t.ctx.copyText('one',t.button);await t.ctx.copyText('two',t.button);
 assert.equal(t.timers.size,1);assert.deepEqual(t.copied,['one','two']);t.finish();assert.equal(t.button.textContent,'Copy model script');
});
test('failed copy has visible feedback and successful retry restores the original label and title',async()=>{
 const t=fixture();t.fail(true);assert.equal(await t.ctx.copyText('one',t.button),false);
 assert.match(t.button.textContent,/failed/);assert.match(t.status.textContent,/Clipboard unavailable/);
 t.fail(false);await t.ctx.copyText('two',t.button);t.finish();assert.equal(t.button.textContent,'Copy model script');assert.equal(t.button.title,'Model only');
});
test('missing structures and missing universal scripts report errors instead of copying empty text',async()=>{
 const t=fixture();await t.ctx.copyStructureScript('missing',t.button);assert.match(t.status.textContent,/no longer available/);
 await t.ctx.copyUniversalSystematicColoring(t.button);assert.match(t.status.textContent,/not available/);assert.equal(t.copied.length,0);
});
