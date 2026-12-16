/* Combined model-1 RNA map. Coordinates, residue IDs and FR3D edges are per entry. */
(async function(){
  'use strict';
  const byId=id=>document.getElementById(id);
  const svg=byId('map'),picker=byId('pick'),status=byId('status'),tip=byId('tip');
  const args=new URLSearchParams(location.search),pdb=(args.get('pdb')||'').toLowerCase();
  function element(tag,attrs={},parent=svg,text=''){
    const el=document.createElementNS(svg.namespaceURI,tag);
    for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v);
    if(text)el.textContent=text;
    parent.append(el);return el;
  }
  try{
    if(!/^[a-z0-9]{4}$/.test(pdb))throw Error('Choose a structure from the atlas.');
    const response=await fetch('rna-networks/'+pdb+'.json');
    if(!response.ok)throw Error('This structure has no prepared RNA network.');
    const data=await response.json();if(data.pdb!==pdb)throw Error('RNA network does not match the structure.');
    const token=args.get('link'), standalone=self===top;
    const link=standalone&&token?SpliceVisRnaTabLink.client({token,pdb,clientId:crypto.randomUUID(),
      onState:ok=>{if(!ok)status.textContent='Keep the original structure page open to focus Mol*.';},
      onResult:message=>{status.textContent=message;}}):null;
    window.addEventListener('pagehide',()=>link?.close(),{once:true});
    window.addEventListener('message',e=>{
      if(e.source===parent&&e.origin===location.origin&&e.data?.source==='splicevis-rna-secondary-result'&&e.data.pdb_id===pdb)status.textContent=e.data.message;
    });
    const layers={};
    for(const name of ['backbones','pairs','bases','gaps','features'])layers[name]=element('g');
    const nodes=new Map(),chains=new Map(),colors=new Map(),featureNodes=new Map();
    const id=(c,n)=>JSON.stringify([c,n]);
    const used=new Set();
    function key(name,color){
      if(used.has(name))return;
      used.add(name);const el=document.createElement('span'),dot=document.createElement('i');
      dot.style.backgroundColor=color;el.append(dot,name);byId('key').append(el);
    }
    for(const f of data.features)if(f.color)for(const seq of f.seq)colors.set(id(f.chain,seq),f.color);
    for(const ch of data.chains){
      if(ch.nodes.some(([seq])=>!colors.has(id(ch.id,seq))))key(ch.name,ch.color);
      const members=[];
      for(const [seq,auth,ins,base,x,y] of ch.nodes){
        const code=id(ch.id,seq),color=colors.get(code)||ch.color;
        const el=element('g',{class:'nt',transform:'translate('+x+' '+y+')',role:'button',tabindex:'-1','data-chain':ch.id,'data-seq':seq},layers.bases);
        const title=ch.name+' /'+ch.id+' · '+base+auth+ins;
        el.setAttribute('aria-label',title);
        element('circle',{r:7.5,fill:color},el);
        const rgb=parseInt(color.replace('#',''),16),light=(rgb>>16)*.299+((rgb>>8)&255)*.587+(rgb&255)*.114;
        element('text',{fill:light<110?'white':'#152b36'},el,base.length>1?'N':base);
        const n={el,ch:ch.id,seq,auth,ins,x,y,title,features:[],color,partners:[]};
        const prev=members.at(-1);
        if(prev){
          const gap=seq-prev.seq-1;
          const arc=ch.backbone_arcs?.[seq];
          const controls=ch.backbone_cubics?.[seq];
          const segment=controls?'C'+controls.join(' ')+' '+x+' '+y:arc?'A'+arc[0]+' '+arc[0]+' 0 '+arc[1]+' '+arc[2]+' '+x+' '+y:'L'+x+' '+y;
          const path=element('path',{class:'backbone',d:'M'+prev.x+' '+prev.y+segment,stroke:prev.color===color?color:ch.color},layers.backbones);
          if(gap>0){
            path.setAttribute('stroke-dasharray','4 4');
            element('text',{class:'gap',x:arc?arc[3]:(prev.x+x)/2,y:(arc?arc[4]:(prev.y+y)/2)-5},layers.gaps,gap+' nt');
          }
        }
        members.push(n);nodes.set(code,n);el.nt=n;
      }
      chains.set(ch.id,members);
    }
    for(const f of data.features)if(f.color)key(f.name,f.color);
    for(const [left,right,kind] of data.pairs){
      const a=nodes.get(id(...left)),b=nodes.get(id(...right));
      const line=element('path',{class:'pair'+(a.ch===b.ch?'':' inter'),d:'M'+a.x+' '+a.y+'L'+b.x+' '+b.y},layers.pairs);
      if(kind!=='cWW')line.setAttribute('stroke-dasharray','3 3');
      a.partners.push(b.title+' ('+kind+')');b.partners.push(a.title+' ('+kind.slice(0,-2)+kind.slice(-2).split('').reverse().join('')+')');
    }
    const crowd=[...nodes.values()].map(n=>[n.x-9,n.y-9,n.x+9,n.y+9]);
    const landmarks=new Set(['U4_Brr2_loading_region','U6_ACAGAGA_box','branch_point_adenosine','five_prime_splice_site','U5_loop_I']);
    function bounds(items,pad=30){
      const xs=items.map(n=>n.x),ys=items.map(n=>n.y),x=Math.min(...xs)-pad,y=Math.min(...ys)-pad;
      return [x,y,Math.max(...xs)+pad-x,Math.max(...ys)+pad-y];
    }
    const extents=[...nodes.values()];
    for(const f of data.features){
      const ns=f.seq.map(seq=>nodes.get(id(f.chain,seq)));featureNodes.set(f,ns);ns.forEach(n=>n.features.push(f));
      const mean=ns.reduce((p,n)=>[p[0]+n.x/ns.length,p[1]+n.y/ns.length],[0,0]);
      const anchor=ns.reduce((a,b)=>Math.hypot(a.x-mean[0],a.y-mean[1])<Math.hypot(b.x-mean[0],b.y-mean[1])?a:b);
      const w=f.name.length*3.9+5;
      let best;
      for(const dy of [-25,25,-55,55,-90,90,-140,140])for(const dx of [0,w+16,-w-16,2*w,-2*w]){
        const x=anchor.x+dx,y=anchor.y+dy,rect=[x-w,y-14,x+w,y+4];
        const hits=crowd.filter(r=>rect[0]<r[2]&&rect[2]>r[0]&&rect[1]<r[3]&&rect[3]>r[1]).length;
        const score=hits*500+Math.hypot(dx,dy);
        if(!best||score<best.score)best={x,y,rect,score};
      }
      crowd.push(best.rect);extents.push({x:best.x-w,y:best.y-14},{x:best.x+w,y:best.y+4});
      const g=element('g',{},layers.features);g.feature=f;
      element('line',{class:'leader',x1:anchor.x,y1:anchor.y,x2:best.x,y2:best.y},g);
      element('text',{class:'region',x:best.x,y:best.y,role:'button',tabindex:0},g,f.name);
      f.tag=g;
    }
    function option(parent,value,text){
      const opt=document.createElement('option');opt.value=value;opt.textContent=text;parent.append(opt);
    }
    picker.replaceChildren();option(picker,'all','All RNAs');
    for(const ch of data.chains){
      const group=document.createElement('optgroup');group.label=ch.name+' /'+ch.id;picker.append(group);
      option(group,'c:'+ch.id,'Entire '+group.label);
      for(const [i,f] of data.features.entries())if(f.chain===ch.id)option(group,'f:'+i,f.name);
    }
    picker.disabled=false;
    const full=bounds(extents),active=new Set();let view=full.slice(),drag=null,moved=false,activeFeature=null;
    function paint(){svg.setAttribute('viewBox',view.join(' '));}
    function labels(){for(const f of data.features)f.tag.style.display=byId('labels').checked||f===activeFeature||landmarks.has(f.key)?'':'none';}
    function mark(ns){for(const n of active)n.el.classList.remove('selected');active.clear();for(const n of ns){n.el.classList.add('selected');active.add(n);}}
    function focus(ns,label){
      mark(ns);const payload={source:'splicevis-rna-secondary',pdb_id:pdb,chain:ns[0].ch,
        auth_residues:ns.map(n=>n.auth),label_seq_ids:ns.map(n=>n.seq),label};
      if(!standalone){parent.postMessage(payload,location.origin);status.textContent='Focusing '+label+' in 3D…';}
      else if(link)link.select(payload);else status.textContent=label+' · Open this map from the atlas to link Mol*.';
    }
    function feature(f){
      const ns=featureNodes.get(f);activeFeature=f;labels();view=bounds(ns,40);paint();picker.value='f:'+data.features.indexOf(f);
      focus(ns,f.name);info(f.tag);
    }
    function reset(){tip.hidden=true;view=full.slice();activeFeature=null;labels();picker.value='all';paint();}
    picker.onchange=()=>{
      if(picker.value.startsWith('f:'))feature(data.features[Number(picker.value.slice(2))]);
      else if(picker.value==='all')reset();
      else{view=bounds(chains.get(picker.value.slice(2)));activeFeature=null;labels();paint();}
    };
    function zoom(f){if(view[2]*f<35||view[2]*f>full[2]*3)return;view=[view[0]+view[2]*(1-f)/2,view[1]+view[3]*(1-f)/2,view[2]*f,view[3]*f];paint();}
    byId('plus').onclick=()=>zoom(.7);byId('minus').onclick=()=>zoom(1/.7);byId('fit').onclick=reset;
    byId('labels').onchange=labels;byId('gaps').onchange=e=>svg.classList.toggle('show-gaps',e.target.checked);
    const targetFeature=el=>el?.closest('.region')?.parentNode?.feature;
    const getNt=el=>el?.closest('.nt')?.nt;
    function info(el,event){
      const n=getNt(el),f=el?.feature||targetFeature(el);
      const descriptions=f?[f]:n?.features||[];
      const lines=[...(n?[n.title]:[]),...descriptions.map(f=>f.name+(f.tip?' — '+f.tip:''))];
      if(n?.partners.length)lines.push('Paired with '+n.partners.join(', '));
      if(!lines.length){tip.hidden=true;return;}
      tip.textContent=lines.join('\n');tip.hidden=false;
      const rect=el.getBoundingClientRect();
      tip.style.left=Math.max(4,Math.min((event?.clientX??rect.x)+12,innerWidth-tip.offsetWidth-5))+'px';
      tip.style.top=Math.max(4,Math.min((event?.clientY??rect.y)+12,innerHeight-tip.offsetHeight-5))+'px';
    }
    function range(start,end){
      return chains.get(start.ch).filter(n=>n.seq>=Math.min(start.seq,end.seq)&&n.seq<=Math.max(start.seq,end.seq));
    }
    function hit(e){return getNt(document.elementFromPoint(e.clientX,e.clientY));}
    svg.onpointerdown=e=>{
      if(e.button!==0||drag)return;
      const start=getNt(e.target);drag={id:e.pointerId,x:e.clientX,y:e.clientY,view:view.slice(),start,end:start};moved=false;
    };
    svg.onpointermove=e=>{
      if(!drag){info(e.target,e);return;}if(drag.id!==e.pointerId)return;
      const dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(!moved&&Math.hypot(dx,dy)<4)return;
      moved=true;tip.hidden=true;svg.setPointerCapture(e.pointerId);
      if(drag.start){const n=hit(e);if(n?.ch===drag.start.ch){drag.end=n;mark(range(drag.start,n));}}
      else {const scale=svg.getScreenCTM().a;view=[drag.view[0]-dx/scale,drag.view[1]-dy/scale,...drag.view.slice(2)];paint();}
    };
    svg.onpointerup=e=>{
      if(drag?.id!==e.pointerId)return;
      if(moved&&drag.start){const n=hit(e);if(n?.ch===drag.start.ch)drag.end=n;
        focus(range(drag.start,drag.end),'chain /'+drag.start.ch+' residues '+drag.start.auth+drag.start.ins+'–'+drag.end.auth+drag.end.ins);}
      drag=null;
    };
    svg.onpointercancel=svg.onlostpointercapture=()=>{drag=null;};svg.onpointerleave=()=>{tip.hidden=true;if(!moved)drag=null;};
    svg.onclick=e=>{if(moved)return;const n=getNt(e.target),f=targetFeature(e.target);if(n)focus([n],n.title);else if(f)feature(f);};
    svg.onkeydown=e=>{
      const n=getNt(e.target),f=targetFeature(e.target);
      if(['Enter',' '].includes(e.key)&&(n||f)){e.preventDefault();if(n)focus([n],n.title);else feature(f);}
      else if(n&&['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();const ns=chains.get(n.ch),next=ns[ns.indexOf(n)+(e.key==='ArrowRight'?1:-1)];next?.el.focus();}
    };
    svg.addEventListener('wheel',e=>{
      if(!e.altKey)return;e.preventDefault();zoom(e.deltaY>0?1.17:1/1.17);
    },{passive:false});
    svg.addEventListener('keydown',e=>{
      if(['+','=','-','0'].includes(e.key)){e.preventDefault();if(e.key==='0')reset();else zoom(e.key==='-'?1.25:.8);}
    });
    svg.onfocusin=e=>info(e.target);svg.onfocusout=()=>{tip.hidden=true;};
    for(const ns of chains.values())ns[0].el.setAttribute('tabindex','0');
    labels();paint();
    status.textContent=nodes.size+' modelled nucleotides · '+data.pairs.length+' reported base pairs · Click a base or drag a range to focus in 3D.';
    const sourced=data.features.find(f=>f.source);if(sourced){const a=document.createElement('a');a.href=sourced.source;a.target='_blank';a.rel='noopener';a.textContent='Structural evidence for Brr2 loading';byId('reference').append(a);}
  }catch(error){status.textContent=error.message;}
})();
