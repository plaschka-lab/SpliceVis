/* Portable ChimeraX script generation. No commands are interpolated from labels. */
(function(root,factory){
  const api=factory(typeof module==='object'&&module.exports?require('./comparison-viewer.js'):root.SpliceVisComparisonViewer,typeof module==='object'&&module.exports?()=>require('./comparison-selection.js'):()=>root.SpliceVisComparisonSelection);
  if(typeof module==='object'&&module.exports)module.exports=api;else root.SpliceVisComparisonExport=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(viewer,getSelection){
  'use strict';
  function components(record,lookup=[]){
    const selection=getSelection();
    if(!selection?.rnaItems||!selection?.keys)throw new Error('RNA component controls have not loaded. Reload SpliceVis and retry the export.');
    if(!record)throw new Error('A compared structure is no longer available. Reload the comparison before exporting.');
    const proteins=(record.comparison_components||[]).filter(c=>c.type==='protein'&&c.chains?.length).map(c=>({
      label:c.label,color:c.color_hex,chains:c.chains,keys:c.matched?[c.key]:[],queries:c.chains.map(auth_asym_id=>({auth_asym_id})),detail:'chain '+c.chains.join(', ')
    })).sort((a,b)=>a.label.localeCompare(b.label,undefined,{numeric:true,sensitivity:'base'}));
    for(const group of selection.proteinGroups(record,proteins,lookup))for(const child of group.children)child.item.proteinGroup=group.label;
    const rnas=selection.rnaItems(record).map(item=>({...item,keys:selection.keys(record,'rna',item)}));
    return [['protein',proteins],['rna',rnas]].flatMap(([kind,items])=>items.map((item,index)=>({
      id:`${kind}:${index}`,kind,label:item.label||'Component',color:item.color||'#D8DDE4',keys:item.keys,
      proteinGroup:item.proteinGroup||'',parentKey:item.parentKey||'',wholeRna:Boolean(item.wholeRna),detail:item.detail||'',
      queries:(item.queries||[]).map(q=>Object.fromEntries(Object.entries(q).filter(([k])=>['auth_asym_id','beg_auth_seq_id','end_auth_seq_id'].includes(k))))
    })));
  }
  function script(scene,template){
    const marker='__SPLICEVIS_SCENE_JSON__';
    if(typeof template!=='string'||template.split(marker).length!==2)throw new Error('The ChimeraX export template is unavailable. Reload SpliceVis.');
    if(scene?.version!==1||!Array.isArray(scene.entries)||scene.entries.length<1||scene.entries.length>5)throw new Error('Load a structure before exporting.');
    if(scene.columns!==undefined&&(!Number.isInteger(scene.columns)||scene.columns<1||scene.columns>5))throw new Error('Invalid comparison column count.');
    const ids=scene.entries.map(e=>e.pdb_id);
    if(new Set(ids).size!==ids.length||!ids.includes(scene.reference))throw new Error('Invalid comparison structures.');
    const vector=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
    for(const entry of scene.entries){
      if(!/^[a-z0-9]{4}$/.test(entry.pdb_id))throw new Error('Invalid PDB identifier.');
      viewer.validateMatrix(entry.transform);
      const camera=entry.camera;
      if(!camera||!['perspective','orthographic'].includes(camera.mode)||!['position','target','up'].every(k=>vector(camera[k]))||!(camera.fieldWidth>0&&Number.isFinite(camera.fieldWidth))||!(camera.horizontalFov>0&&camera.horizontalFov<180))throw new Error('Camera framing is unavailable.');
      const back=camera.position.map((v,i)=>v-camera.target[i]),u=camera.up;
      if(Math.hypot(u[1]*back[2]-u[2]*back[1],u[2]*back[0]-u[0]*back[2],u[0]*back[1]-u[1]*back[0])<1e-8)throw new Error('Camera orientation is unavailable.');
      if(!Array.isArray(entry.probes)||entry.probes.length<3||entry.probes.some(p=>!p.chain||!Number.isFinite(p.auth_seq_id)||![p.x,p.y,p.z].every(Number.isFinite)))throw new Error('Coordinate-version checks are unavailable.');
      if(!Array.isArray(entry.palette)||!Array.isArray(entry.selection?.queries)||!entry.selection.options||![.55,1].includes(entry.baseOpacity))throw new Error('Scene styling is unavailable.');
      if(entry.components!==undefined&&(!Array.isArray(entry.components)||new Set(entry.components.map(c=>c.id)).size!==entry.components.length||entry.components.some(c=>typeof c.id!=='string'||typeof c.label!=='string'||!['protein','rna'].includes(c.kind)||!/^#[0-9a-f]{6}$/i.test(c.color)||!Array.isArray(c.keys)||c.keys.some(k=>typeof k!=='string')||!Array.isArray(c.queries))))throw new Error('Invalid component controls.');
      if(entry.opacityOperations!==undefined&&(!Array.isArray(entry.opacityOperations)||entry.opacityOperations.some(op=>!['hide','only','highlight'].includes(op.action)||!Array.isArray(op.queries))))throw new Error('Invalid scene visibility.');
      for(const q of [...(entry.opacityOperations||[]).flatMap(op=>op.queries),...entry.palette,...entry.selection.queries,...(entry.components||[]).flatMap(c=>c.queries)]){
        if(typeof q.auth_asym_id!=='string'||!q.auth_asym_id||Object.keys(q).some(k=>!['auth_asym_id','beg_auth_seq_id','end_auth_seq_id','color','focus'].includes(k))||['beg_auth_seq_id','end_auth_seq_id'].some(k=>q[k]!==undefined&&!Number.isInteger(q[k]))||(q.beg_auth_seq_id!==undefined&&q.end_auth_seq_id!==undefined&&q.beg_auth_seq_id>q.end_auth_seq_id))throw new Error('This residue selection cannot yet be exported faithfully.');
      }
      if(entry.palette.some(q=>!/^#[0-9a-f]{6}$/i.test(q.color)))throw new Error('Invalid component colour.');
    }
    // JSON inside a JSON-escaped Python string keeps quotes/newlines as data.
    return template.replace(marker,()=>JSON.stringify(JSON.stringify(scene)));
  }
  return Object.freeze({script,components});
});
