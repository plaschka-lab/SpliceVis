/* Portable ChimeraX script generation. No commands are interpolated from labels. */
(function(root,factory){
  const api=factory(typeof module==='object'&&module.exports?require('./comparison-viewer.js'):root.SpliceVisComparisonViewer);
  if(typeof module==='object'&&module.exports)module.exports=api;else root.SpliceVisComparisonExport=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(viewer){
  'use strict';
  function script(scene,template){
    const marker='__SPLICEVIS_SCENE_JSON__';
    if(typeof template!=='string'||template.split(marker).length!==2)throw new Error('The ChimeraX export template is unavailable. Reload SpliceVis.');
    if(scene?.version!==1||!Array.isArray(scene.entries)||scene.entries.length<2||scene.entries.length>5)throw new Error('Load a comparison before exporting.');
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
      for(const q of [...entry.palette,...entry.selection.queries]){
        if(typeof q.auth_asym_id!=='string'||!q.auth_asym_id||Object.keys(q).some(k=>!['auth_asym_id','beg_auth_seq_id','end_auth_seq_id','color','focus'].includes(k))||['beg_auth_seq_id','end_auth_seq_id'].some(k=>q[k]!==undefined&&!Number.isInteger(q[k]))||(q.beg_auth_seq_id!==undefined&&q.end_auth_seq_id!==undefined&&q.beg_auth_seq_id>q.end_auth_seq_id))throw new Error('This residue selection cannot yet be exported faithfully.');
      }
      if(entry.palette.some(q=>!/^#[0-9a-f]{6}$/i.test(q.color)))throw new Error('Invalid component colour.');
    }
    // JSON inside a JSON-escaped Python string keeps quotes/newlines as data.
    return template.replace(marker,()=>JSON.stringify(JSON.stringify(scene)));
  }
  return Object.freeze({script});
});
