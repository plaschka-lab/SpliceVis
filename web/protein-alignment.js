/* User-selected protein fits, using Mol* 5.8 sequence alignment and RMSD maths. */
(function(root,factory){
  const api=factory(typeof module==='object'&&module.exports?require('./vendor/molstar-alignment.js'):root.SpliceVisAlignmentMath);
  if(typeof module==='object'&&module.exports)module.exports=api;else root.SpliceVisProteinAlignment=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(math){
  const amino=/^[ACDEFGHIKLMNPQRSTVWY]$/;
  function chainData(structure,chain){
    const models=structure.models||[...new Set((structure.units||[]).map(u=>u.model))];
    const model=models.find(m=>Number(m.modelNum)===1)||models[0];
    const h=model?.atomicHierarchy,c=model?.atomicConformation;
    if(!h||!c)throw new Error('Atomic coordinates are unavailable for this protein.');
    // Author labels can be reused by solvent/ligands in separate label chains.
    const candidates=new Set();
    for(let i=0;i<c.x.length;i++){
      const chainIndex=h.chainAtomSegments.index[i],residue=h.residueAtomSegments.index[i];
      if(h.chains.auth_asym_id.value(chainIndex)===chain&&h.atoms.label_atom_id.value(i)==='CA'&&h.residues.label_seq_id.value(residue)>0)candidates.add(chainIndex);
    }
    const indices=[...candidates];
    if(indices.length!==1)throw new Error(`Chain ${chain} is missing or ambiguous.`);
    const chainIndex=indices[0],entity=h.index.getEntityFromChain(chainIndex);
    const sequence=model.sequence?.byEntityKey?.[entity]?.sequence;
    if(!sequence)throw new Error(`Deposited sequence is unavailable for chain ${chain}.`);
    const codes=Array.from(sequence.code.toArray(),x=>String(x).toUpperCase());
    const positions=new Map(codes.map((_,i)=>[sequence.seqId.value(i),i])),atoms=new Map();
    for(let i=0;i<c.x.length;i++){
      if(h.chainAtomSegments.index[i]!==chainIndex||h.atoms.label_atom_id.value(i)!=='CA')continue;
      const residue=h.residueAtomSegments.index[i],pos=positions.get(h.residues.label_seq_id.value(residue));
      if(pos===undefined||!amino.test(codes[pos]))continue;
      const xyz=[c.x[i],c.y[i],c.z[i]];if(!xyz.every(Number.isFinite))continue;
      const alt=h.atoms.label_alt_id?.value(i)||'',rank=['','.', '?'].includes(alt)?0:alt==='A'?1:2;
      if(!atoms.has(pos)||rank<atoms.get(pos).rank)atoms.set(pos,{xyz,rank});
    }
    return {chain,sequence:codes.join(''),atoms};
  }
  function correspondences(a,b){
    const pairs=[];
    if(a===b){for(let i=0;i<a.length;i++)pairs.push([i,i]);}
    else{
      if(a.length*b.length>16000000)throw new Error('These protein sequences are too large for interactive fitting. Use ChimeraX.');
      const alignment=math.align([...a],[...b],{substMatrix:'blosum62',gapPenalty:-10,gapExtensionPenalty:-.5});
      let i=0,j=0;
      for(let k=0;k<alignment.aliA.length;k++){
        const x=alignment.aliA[k],y=alignment.aliB[k];
        if(x!=='-'&&y!=='-')pairs.push([i,j]);
        if(x!=='-')i++;if(y!=='-')j++;
      }
    }
    const known=pairs.filter(([i,j])=>amino.test(a[i])&&amino.test(b[j]));
    const identity=known.filter(([i,j])=>a[i]===b[j]).length/Math.max(1,known.length);
    if(identity<.35)throw new Error('Insufficient sequence identity for this protein fit (below 35%).');
    return {pairs:known,identity};
  }
  function nondegenerate(points){
    const first=points[0],vectors=points.map(p=>p.map((v,i)=>v-first[i]));
    const norm=v=>v.reduce((s,x)=>s+x*x,0),u=vectors.reduce((a,b)=>norm(a)>norm(b)?a:b);
    return vectors.some(v=>norm([u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]])>1e-8*Math.max(1,norm(u)*norm(v)));
  }
  function rigid(a,b,indices){
    const pa=indices.map(i=>a[i]),pb=indices.map(i=>b[i]);
    if(!nondegenerate(pa)||!nondegenerate(pb))throw new Error('The modelled protein has degenerate fitting geometry.');
    const positions=p=>({x:p.map(v=>v[0]),y:p.map(v=>v[1]),z:p.map(v=>v[2])});
    const result=math.MinimizeRmsd.compute({a:positions(pa),b:positions(pb)});
    return Array.from(result.bTransform);
  }
  function distances(a,b,m){return a.map((p,i)=>Math.hypot(...p.map((v,r)=>m[12+r]+b[i][0]*m[r]+b[i][1]*m[4+r]+b[i][2]*m[8+r]-v)));}
  const median=values=>{const v=values.slice().sort((a,b)=>a-b),mid=Math.floor(v.length/2);return v.length%2?v[mid]:(v[mid-1]+v[mid])/2;};
  function refine(a,b,seed){
    let keep=seed,stableCycle=false;const history=[seed];const minimum=Math.max(10,Math.ceil(a.length*.4));
    for(let n=0;n<60;n++){
      const matrix=rigid(a,b,keep),residuals=distances(a,b,matrix),med=median(keep.map(i=>residuals[i]));
      const cutoff=Math.max(2,Math.min(5,med+3*1.4826*median(keep.map(i=>Math.abs(residuals[i]-med)))));
      let next=stableCycle?keep.filter(i=>residuals[i]<=cutoff):residuals.flatMap((d,i)=>d<=cutoff?[i]:[]);
      if(!stableCycle&&!(next.length===keep.length&&next.every((v,i)=>v===keep[i]))){
        const repeated=history.findIndex(prior=>prior.length===next.length&&prior.every((v,i)=>v===next[i]));
        if(repeated>=0){
          const shared=new Set(history[repeated]);
          for(const prior of history.slice(repeated+1)){const members=new Set(prior);for(const i of shared)if(!members.has(i))shared.delete(i);}
          next=[...shared];stableCycle=true;
        }
        history.push(next);
      }
      if(next.length<10)throw new Error('Too few consistent residues.');
      if(next.length===keep.length&&next.every((v,i)=>v===keep[i])){
        const rmsd=Math.sqrt(keep.reduce((s,i)=>s+residuals[i]**2,0)/keep.length);
        if(keep.length<minimum||rmsd>3)throw new Error('No reliable conserved core.');
        return {matrix,rmsd,fitResidues:keep.length,matchedResidues:a.length,allRmsd:Math.sqrt(residuals.reduce((s,d)=>s+d*d,0)/a.length)};
      }
      keep=next;
    }
    throw new Error('Protein core refinement did not converge.');
  }
  function fitCoordinates(a,b){
    if(a.length!==b.length||a.length<10||[...a,...b].some(p=>p.length!==3||!p.every(Number.isFinite)))throw new Error('At least 10 matched modelled Cα atoms are required.');
    let best;
    try{best=refine(a,b,a.map((_,i)=>i));}catch{}
    if(!best){
      for(const width of [20,50,100,200,400,800]){
        if(width>a.length)continue;
        for(let start=0;start+width<=a.length;start+=Math.floor(width/2)){
          try{const fit=refine(a,b,Array.from({length:width},(_,i)=>start+i));if(!best||fit.fitResidues>best.fitResidues||(fit.fitResidues===best.fitResidues&&fit.rmsd<best.rmsd))best=fit;}catch{}
        }
      }
    }
    if(!best)throw new Error('No stable core: need at least 10 residues, 40% of matched positions and core RMSD ≤3 Å.');
    return {...best,warning:best.fitResidues/best.matchedResidues<.6?'Partial protein core; interpret the remaining domains separately.':best.allRmsd>12?'Large displacement outside the fitted protein core.':''};
  }
  function fitChains(reference,mobile){
    const {pairs,identity}=correspondences(reference.sequence,mobile.sequence);
    const observed=pairs.filter(([i,j])=>reference.atoms.has(i)&&mobile.atoms.has(j));
    if(observed.length/Math.max(reference.atoms.size,mobile.atoms.size)<.25)throw new Error('Too little shared modelled sequence (below 25% coverage).');
    return {...fitCoordinates(observed.map(([i])=>reference.atoms.get(i).xyz),observed.map(([,j])=>mobile.atoms.get(j).xyz)),sequenceIdentity:identity};
  }
  return {chainData,correspondences,fitCoordinates,fitChains};
});
