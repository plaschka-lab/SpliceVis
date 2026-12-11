/* Match comparison selections by curated identities, never colours or chain IDs. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.SpliceVisComparisonSelection=api;})(typeof globalThis!=='undefined'?globalThis:this,function(){
  function keys(record,kind,item){
    if(kind==='rna'&&item.wholeRna)return item.matched?[item.componentKey]:[];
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
    const missing=selected.filter(item=>{const ids=keys(source,kind,item);return !ids.length||ids.some(id=>!found.has(id));}).map(item=>item.label||item.feature||'Selected component');
    return {indices,queries:[...new Map(queries.map(q=>[JSON.stringify(q),q])).values()],partial:missing.length>0,missing};
  }
  // Whole-chain queries deliberately include modelled residues outside annotations.
  function rnaItems(record){
    const parents=(record.comparison_components||[]).filter(c=>c.type==='rna'&&c.chains?.length).map(c=>({
      wholeRna:true,componentKey:c.key,matched:c.matched,parentKey:c.key,label:c.label==='mRNA'?'(pre-)mRNA':c.label,
      color:c.color_hex,chain:c.chains.join(', '),chains:c.chains,
      detail:'whole RNA · chain '+c.chains.join(', '),queries:c.chains.map(auth_asym_id=>({auth_asym_id}))
    }));
    // Older/local records may not yet have comparison identities. Keep them
    // selectable locally, without guessing cross-structure equivalence.
    for(const rna of record.rnas||[]){
      const chains=String(rna.chains||'').split(/[;,\s]+/).filter(Boolean).filter(c=>!parents.some(p=>p.chains.includes(c)));
      if(chains.length)parents.push({wholeRna:true,matched:false,parentKey:'local:'+chains.join(','),label:rna.display_name||rna.name||'RNA',color:rna.color_hex,chains,chain:chains.join(', '),detail:'whole RNA · chain '+chains.join(', '),queries:chains.map(auth_asym_id=>({auth_asym_id}))});
    }
    parents.sort((a,b)=>a.label.localeCompare(b.label,undefined,{numeric:true}));
    const children=(record.molstar_feature_selections||[]).map(x=>{
      const chains=[...new Set((x.queries||[]).map(q=>q.auth_asym_id))];
      const parent=parents.find(p=>chains.length&&chains.every(c=>p.chains.includes(c)));
      return {...x,parentKey:parent?.parentKey||'unassigned',parentLabel:parent?.label||'',label:(x.label||x.feature)+(x.confidence&&x.confidence!=='high'?' ?':''),detail:[x.chain,x.residue_ranges].filter(Boolean).join(': ')+(x.confidence&&x.confidence!=='high'?' · provisional annotation':'')};
    });
    return [...parents,...children];
  }
  function rnaGroups(items,accept){
    const groups=new Map();
    items.forEach((item,index)=>{
      const key=item.parentKey||'unassigned';
      if(!groups.has(key))groups.set(key,{key,parent:null,children:[]});
      const entry={item,index};if(item.wholeRna)groups.get(key).parent=entry;else if(accept(item))groups.get(key).children.push(entry);
    });
    return [...groups.values()].filter(g=>g.children.length||(g.parent&&accept(g.parent.item)));
  }
  function proteinGroups(record,items,lookup=[]){
    const identities=new Map();
    const rename={'U2/SF3B':'U2 snRNP','17S U2 snRNP':'U2 snRNP','17S U2 snRNP associated':'U2-associated factors','NTC/PRP19':'NTC / PRP19 complex','PRP19 complex':'NTC / PRP19 complex','NTC/NTR related':'NTC/NTR-associated factors','PRP19 related':'NTC/NTR-associated factors','U6 LSm':'U6 / LSm ring','EJC/mRNP':'EJC / mRNP','Sm ring':'Unassigned Sm ring'};
    for(const protein of lookup)for(const id of protein.canonical_chain_ids||[]){
      let label=id.subcomplex;
      if(label==='other'||!label)label=protein.class_family;
      const sm=/^(U1|U2|U4|U5) Sm ring$/.exec(label||'');
      if(sm)label=sm[1]==='U4'?'U4/U6 snRNP':sm[1]+' snRNP';
      label=rename[label]||label;
      if(!label||['other','unclassified'].includes(label)||/misc\.|occasionally|linked to splicing|other rna/i.test(label))label='Other / unclassified';
      identities.set('protein:'+id.identity,label);
    }
    const groups=new Map();
    items.forEach((item,index)=>{
      const related=(record.comparison_components||[]).filter(c=>c.type==='protein'&&c.matched&&c.chains.some(chain=>(item.chains||[]).includes(chain)));
      const labels=[...new Set(related.map(c=>identities.get(c.key)).filter(Boolean))];
      const label=labels.length===1?labels[0]:'Other / unclassified';
      if(!groups.has(label))groups.set(label,{label,children:[]});
      groups.get(label).children.push({item,index});
    });
    return [...groups.values()].sort((a,b)=>(a.label==='Other / unclassified')-(b.label==='Other / unclassified')||a.label.localeCompare(b.label,undefined,{numeric:true}));
  }
  return {keys,match,rnaItems,rnaGroups,proteinGroups};
});
