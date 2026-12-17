/* A single on-demand Mol* scene for inspecting indexed residue contacts. */
(function(root,factory){
  if(typeof module==='object' && module.exports)module.exports=factory();
  else root.SpliceVisProximityViewer=factory();
})(globalThis,function(){
  function residueQuery(chain,label,auth){
    if(!chain)throw new Error('The index has no chain for this contact.');
    if(/^\d+$/.test(String(label)) && Number(label)>0)return {auth_asym_id:chain,label_seq_id:Number(label)};
    if(/^-?\d+$/.test(String(auth)))return {auth_asym_id:chain,auth_seq_id:Number(auth)};
    throw new Error('The index has no unambiguous residue number for this contact.');
  }
  function contactQueries(hit){
    return [residueQuery(hit.source_chain,hit.source_label_seq,hit.source_auth_seq),
            residueQuery(hit.target_chain,hit.target_label_seq,hit.target_auth_seq)];
  }
  function create(host,status){
    let scene=null,intent=0,focused=null;
    function frame(range){
      if(!focused)return;
      SpliceVisInteractions.focus(scene.instance,range?focused.region:focused.contact);
    }
    function close(){
      ++intent;focused=null;
      if(scene){
        scene.abort.abort();
        scene.instance.plugin?.dispose();
        scene=null;
      }
      host.replaceChildren();
    }
    function load(hit,offline){
      const abort=new AbortController(),instance=new PDBeMolstarPlugin();
      const element=document.createElement('div');
      element.className='proximity-instance';host.replaceChildren(element);
      const source=SpliceVisComparisonViewer.coordinateSource(hit.record,offline);
      const options={customData:{url:source.url,format:'cif',binary:!offline},hideControls:true,hideStructure:['water'],bgColor:{r:255,g:255,b:255},subscribeEvents:false,lighting:'flat'};
      SpliceVisInteractions.bindZoom(element,instance,{signal:abort.signal});
      const ready=SpliceVisViewer.load(instance,element,options,abort.signal);
      return {id:hit.pdb_id,instance,abort,ready,queue:Promise.resolve()};
    }
    async function show(hit,offline){
      if(scene && scene.id!==hit.pdb_id)close();
      const generation=++intent;
      focused=null;host.style.visibility='hidden';
      status.textContent='Loading contact…';
      try{
        if(!scene)scene=load(hit,offline);
        const current=scene;
        // A failed download is retryable. Every queued hit checks its ownership
        // before and after the asynchronous change of representations.
        await current.ready.catch(error=>{if(scene===current){close();status.textContent=error.message;}throw error;});
        if(intent!==generation)return;
        current.queue=current.queue.catch(()=>{}).then(async()=>{
          if(intent!==generation)return;
          const queries=contactQueries(hit),instance=current.instance;
          for(const q of queries){
            if(!instance.getLociForParams([q])?.elements?.length)throw new Error('An indexed contact residue is missing from this coordinate model.');
          }
          const palette=hit.record.molstar_color_selections||[];
          const chains=palette.map(({auth_asym_id,color})=>({auth_asym_id,color}));
          const detail=queries.map(q=>({...q,representation:'ball-and-stick',color:null,
            representationColor:chains.find(c=>c.auth_asym_id===q.auth_asym_id)?.color||'#646e79'}));
          await instance.visual.select({data:[...chains,...detail],nonSelectedColor:'#d8dde4'});
          if(intent!==generation)return;
          const region=hit.query_scope==='residue range'?[{auth_asym_id:hit.source_chain,beg_auth_seq_id:hit.query_start,end_auth_seq_id:hit.query_end},queries[1]]:queries;
          SpliceVisInteractions.select(instance,region);
          focused={region,contact:queries};
          host.style.visibility='';
          status.textContent='Closest contacting residues shown as sticks.';
          return true;
        });
        return await current.queue;
      }catch(error){if(intent===generation)status.textContent=error.message;}
    }
    return {show,close,frame};
  }
  return {create,contactQueries};
});
