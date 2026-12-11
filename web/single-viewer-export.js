/* Snapshot the loaded deposited model, including its current camera and visibility. */
(function(root,factory){const api=factory(typeof module==='object'&&module.exports?require('./comparison-viewer.js'):root.SpliceVisComparisonViewer);if(typeof module==='object'&&module.exports)module.exports=api;else root.SpliceVisSingleExport=api;})(globalThis,function(viewer){
  function scene(instance,record,display){
    const plugin=instance?.plugin,camera=plugin?.canvas3d?.camera;
    const structure=plugin?.managers?.structure?.hierarchy?.current?.structures?.[0]?.cell?.obj?.data;
    if(!camera||!structure)throw new Error('Wait for the structure to finish loading before exporting.');
    const identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
    if((structure.units||[]).some(u=>u.conformation?.operator?.matrix?.some((v,i)=>Math.abs(v-identity[i])>1e-6)))throw new Error('This biological assembly uses transformed copies. Export the deposited model with its standard ChimeraX script instead.');
    const models=structure.models||[];
    if(models.length!==1)throw new Error('Scene export requires one deposited coordinate model.');
    const model=models[0],h=model.atomicHierarchy,c=model.atomicConformation,atoms=[];
    const norm=v=>v==null||v==='.'||v==='?'?'':String(v);
    for(let i=0;i<c.x.length;i++)if(['CA','P'].includes(h.atoms.label_atom_id.value(i))){
      const r=h.residueAtomSegments.index[i],chain=h.chainAtomSegments.index[i];
      atoms.push({chain:h.chains.auth_asym_id.value(chain),auth_seq_id:h.residues.auth_seq_id.value(r),ins_code:norm(h.residues.pdbx_PDB_ins_code.value(r)),alt_id:norm(h.atoms.label_alt_id?.value(i)),atom:h.atoms.label_atom_id.value(i),model_num:model.modelNum,x:c.x[i],y:c.y[i],z:c.z[i]});
    }
    if(atoms.length<3)throw new Error('Too few backbone atoms to verify this scene against deposited coordinates.');
    const probes=Array.from({length:Math.min(12,atoms.length)},(_,i)=>atoms[Math.round(i*(atoms.length-1)/(Math.min(12,atoms.length)-1))]);
    const pose=camera.getSnapshot(),vp=camera.viewport,aspect=vp.width/Math.max(1,vp.height),distance=Math.hypot(...pose.position.map((v,i)=>v-pose.target[i]));
    return {version:1,mode:'single',reference:record.pdb_id,entries:[{pdb_id:record.pdb_id,title:record.title||'',state:record.state||'',transform:identity,probes,palette:viewer.palette(record),baseOpacity:1,selection:{queries:display.queries,options:{}},opacityOperations:display.opacityOperations,camera:{mode:pose.mode,position:[...pose.position],target:[...pose.target],up:[...pose.up],fieldWidth:pose.mode==='orthographic'&&camera.projection?.[0]>0?2/camera.projection[0]:2*distance*Math.tan(pose.fov/2)*aspect,horizontalFov:2*Math.atan(Math.tan(pose.fov/2)*aspect)*180/Math.PI}}]};
  }
  return {scene};
});
