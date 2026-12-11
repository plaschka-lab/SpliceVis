/* One same-origin channel per atlas page; no shared/global structure broadcasts. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.SpliceVisRnaTabLink=api;})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const validToken=value=>typeof value==='string'&&/^[a-zA-Z0-9-]{20,80}$/.test(value);
  function channel(token,Channel){return validToken(token)&&Channel?new Channel('splicevis-rna-'+token):null;}
  function host({token,Channel=globalThis.BroadcastChannel,current,focus}){
    const bus=channel(token,Channel);if(!bus)return null;
    bus.onmessage=async({data})=>{
      if(!data||!['ping','select'].includes(data.type)||typeof data.client!=='string'||typeof data.id!=='string')return;
      const available=()=>{const page=current();return page.active&&page.pdb===data.pdb;};
      const reply=payload=>bus.postMessage({...payload,client:data.client,id:data.id,pdb:data.pdb});
      if(data.type==='ping'){reply({type:'state',connected:available()});return;}
      if(!available()){reply({type:'result',ok:false,message:'The original page is showing another structure or workspace. Return to this structure there to reconnect.'});return;}
      const p=data.selection;
      if(!p||p.pdb_id!==data.pdb||typeof p.chain!=='string'||!Array.isArray(p.auth_residues)||!p.auth_residues.length||p.auth_residues.length>10000||!p.auth_residues.every(Number.isSafeInteger))return;
      try{const ok=await focus(p);reply({type:'result',ok:!!ok&&available(),message:ok&&available()?`Focused ${p.label||'RNA selection'} in 3D (${p.auth_residues.length} modelled residues).`:'Could not focus this selection. Return to the original structure page and try again.'});}
      catch(error){reply({type:'result',ok:false,message:'Mol* could not focus this selection. Check the original structure page and retry.'});}
    };
    return {close:()=>bus.close()};
  }
  function client({token,pdb,clientId,Channel=globalThis.BroadcastChannel,onState,onResult,now=Date.now,every=setInterval,cancel=clearInterval}){
    const bus=channel(token,Channel);if(!bus)return null;
    let lastReply=0,connected=false,serial=0,pending=null,alive=true;
    const send=(type,extra={})=>{const id=String(++serial);bus.postMessage({type,client:clientId,id,pdb,...extra});return id;};
    const state=value=>{connected=value;onState(value);};
    bus.onmessage=({data})=>{
      if(!alive||data?.client!==clientId||data.pdb!==pdb)return;
      if(data.type==='state'){lastReply=now();state(!!data.connected);}
      if(data.type==='result'&&pending?.id===data.id){pending=null;onResult(data.message);}
    };
    const tick=()=>{if(now()-lastReply>7000)state(false);if(pending&&now()-pending.at>60000){pending=null;onResult('No focus confirmation received. Check the original Mol* page and retry.');}send('ping');};
    const timer=every(tick,2000);tick();
    return {select(selection){if(!connected){onResult('Not connected to the original structure page. Reopen this RNA viewer from that page.');return false;}pending={id:String(serial+1),at:now()};send('select',{selection});return true;},close(){alive=false;cancel(timer);bus.close();}};
  }
  return {validToken,host,client};
});
