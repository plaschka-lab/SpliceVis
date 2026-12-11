/* Match comparison selections by curated identities, never colours or chain IDs. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.SpliceVisComparisonSelection=api;})(typeof globalThis!=='undefined'?globalThis:this,function(){
  function keys(record,kind,item){
    if(kind==='rna')return item.feature?[`rna:${item.kind||''}:${item.feature}`]:[];
    return (record.comparison_components||[]).filter(c=>c.type==='protein'&&c.matched&&c.chains.some(chain=>(item.chains||[]).includes(chain))).map(c=>c.key);
  }
  function match(source,kind,selected,target,items){
    const wanted=new Set(selected.flatMap(item=>keys(source,kind,item))),found=new Set(),indices=[],queries=[];
    items.forEach((item,index)=>{
      const shared=keys(target,kind,item).filter(key=>wanted.has(key));if(!shared.length)return;
      shared.forEach(key=>found.add(key));indices.push(index);
      if(kind==='rna')queries.push(...(item.queries||[]));
      else{
        const chains=new Set((target.comparison_components||[]).filter(c=>shared.includes(c.key)).flatMap(c=>c.chains));
        queries.push(...(item.queries||[]).filter(q=>chains.has(q.auth_asym_id)));
      }
    });
    return {indices,queries:[...new Map(queries.map(q=>[JSON.stringify(q),q])).values()],partial:found.size<wanted.size||selected.some(item=>!keys(source,kind,item).length)};
  }
  return {keys,match};
});
