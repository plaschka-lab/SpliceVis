/* Atlas integration for the shared human layouts. Only modelled polymer IDs go to Mol*. */
(()=>{
  'use strict';
  const embedded=self!==top, only2d=params.get('only2d')==='1';
  const token=params.get('link'), initial=panels[0].p, tip=$('tip');
  const features=new Map();
  let peers=()=>[], drag=null, ignoreClick=false;
  if(embedded)document.body.classList.add('embedded');
  const link=!embedded&&token?SpliceVisRnaTabLink.client({
    token,pdb:initial,clientId:crypto.randomUUID(),onState:()=>{},
    onResult:message=>{if(panels.some(r=>r.p===initial))$('info').textContent=message;}
  }):null;
  window.addEventListener('pagehide',()=>link?.close(),{once:true});
  window.addEventListener('message',e=>{
    if(embedded&&e.source===parent&&e.origin===location.origin&&e.data?.source==='splicevis-rna-secondary-result'&&e.data.pdb_id===initial)
      $('info').textContent=e.data.message;
  });
  const bases='[data-node],[data-repeat]';
  const indexOf=el=>Number(el.dataset.node??el.dataset.repeat);
  const row=el=>db[el.closest('article').dataset.p];
  const hit=el=>el?.closest(bases);
  const showTip=(text,x,y)=>{
    tip.textContent=text;tip.hidden=false;
    tip.style.left=Math.max(2,Math.min(innerWidth-tip.offsetWidth-5,x+12))+'px';
    tip.style.top=Math.max(2,Math.min(innerHeight-tip.offsetHeight-5,y+14))+'px';
  };
  const clear=()=>document.querySelectorAll('.range,.peer,.on').forEach(el=>el.classList.remove('range','peer','on'));
  function choose(r,ns,label){
    const modelled=ns.filter(n=>n[8]&&Number.isInteger(n[6])&&n[7]!==null);
    if(!modelled.length){$('info').textContent=label+' · No coordinates in this model.';return;}
    const payload={source:'splicevis-rna-secondary',pdb_id:r.p,chain:modelled[0][4],label,
      label_seq_ids:modelled.map(n=>n[6]),auth_residues:modelled.map(n=>Number.parseInt(n[7],10))};
    if(embedded&&!only2d)parent.postMessage(payload,location.origin);
    else if(link&&r.p===initial)link.select(payload);
  }
  function markPeer(f,i){
    clear();
    panels[0].nodes.forEach((v,j)=>{
      if(f===v[3]&&i===v[5])document.querySelector('[data-node="'+j+'"]')?.classList.add('peer');
    });
  }
  function select(el){
    const r=row(el),v=r.nodes[indexOf(el)];
    peers().forEach(p=>p.markPeer(v[3].startsWith('U')&&v[5]>0?v[3]:null,v[5]));
    choose(r,[v],name(v));
  }
  function paintRange(article,ns){
    const set=new Set(ns);
    article.querySelectorAll('[data-node]').forEach(el=>el.classList.toggle('range',set.has(row(el).nodes[indexOf(el)])));
  }
  function region(r,f){
    const ns=r.nodes.filter(n=>n[4]===f.chain&&f.seq.includes(n[6])&&n[8]);
    if(!ns.length)return;
    const article=document.querySelector('article[data-p="'+r.p+'"]'),svg=article.querySelector('svg');
    clear();paintRange(article,ns);
    const x=ns.map(n=>n[0]*21),y=ns.map(n=>n[1]*21),l=Math.min(...x),t=Math.min(...y);
    const w=Math.max(...x)-l,h=Math.max(...y)-t;
    svg.setAttribute('viewBox',[l-60,t-60,w+120,h+120].join(' '));
    $('info').textContent=f.name+' · '+f.tip;
    choose(r,ns,f.name);
  }
  function addFeatures(r){
    if(!panels.includes(r)||panels.length!==1)return;
    const menu=$('focus');
    if(menu.querySelector('optgroup'))return;
    const groups=new Map();
    (features.get(r.p)||[]).forEach((f,i)=>{
      if(!groups.has(f.chain)){
        const group=document.createElement('optgroup');
        group.label=(r.nodes.find(n=>n[4]===f.chain)?.[3]||'RNA')+' /'+f.chain;
        menu.append(group);groups.set(f.chain,group);
      }
      groups.get(f.chain).append(new Option(f.name,'feature-'+i));
    });
  }
  function refresh(){
    tip.hidden=true;
    for(const r of panels){
      const svg=document.querySelector('article[data-p="'+r.p+'"] svg');
      const chains=new Set();
      svg.querySelectorAll('[data-node]').forEach(el=>{
        const n=r.nodes[indexOf(el)];
        if(!chains.has(n[4])){el.tabIndex=0;chains.add(n[4]);}
      });
      if(features.has(r.p))addFeatures(r);
      else fetch('rna-networks/'+r.p+'.json').then(res=>res.json()).then(net=>{
        if(net.pdb!==r.p)return;
        features.set(r.p,net.features);addFeatures(r);
      }).catch(()=>{if(panels.includes(r))$('info').textContent='Feature annotations are unavailable.';});
    }
  }
  function settings(){
    return {focus,checks:Object.fromEntries(checks.map(k=>[k,$(k).checked]))};
  }
  function apply(options){
    const option=[...$('focus').options].find(o=>o.value===options.focus);
    if(option)focus=options.focus;
    for(const [k,v] of Object.entries(options.checks))$(k).checked=v;
    render();
  }
  window.rnaSeries={refresh,settings,apply,markPeer,connect(getPeers){
    peers=getPeers;
    if(peers().length)apply(peers()[0].settings());
  }};
  refresh();
  $('focus').onchange=()=>{
    const value=$('focus').value;
    if(value.startsWith('feature-')){
      const r=panels[0],f=features.get(r.p)[Number(value.slice(8))];
      focus='all';render();$('focus').value=value;region(r,f);
      return;
    }
    focus=value;render();
  };
  for(const key of ['focus',...checks])$(key).addEventListener('change',()=>{
    if(!$('focus').value.startsWith('feature-'))peers().forEach(p=>p.apply(settings()));
  });
  function zoomBy(factor){
    for(const svg of document.querySelectorAll('svg')){
      const b=svg.viewBox.baseVal;
      if(factor<1&&b.width<90)continue;
      svg.setAttribute('viewBox',[b.x+b.width*(1-factor)/2,b.y+b.height*(1-factor)/2,b.width*factor,b.height*factor].join(' '));
    }
  }
  $('plus').onclick=()=>zoomBy(.72);
  $('minus').onclick=()=>zoomBy(1/.72);
  $('fit').onclick=()=>{focus='all';render();peers().forEach(p=>p.apply(settings()));};
  document.addEventListener('pointerout',e=>{if(!e.relatedTarget)tip.hidden=true;});
  function near(svg,e,chain){
    const r=row(svg);
    const n=SpliceVisRnaPointer.nearest(svg,e,r.nodes,v=>[21*v[0],21*v[1],v[4]],chain,chain===undefined?6:9);
    return n&&svg.querySelector('[data-node="'+r.nodes.indexOf(n)+'"]');
  }
  function finish(){
    drag=null;
    $('info').classList.remove('dragging');
    $('info').style.height='';
  }
  function updateRange(e){
    const {svg,start}=drag,r=row(start),a=r.nodes[indexOf(start)];
    const direct=hit(document.elementFromPoint(e.clientX,e.clientY));
    const end=direct&&direct.closest('svg')===svg&&r.nodes[indexOf(direct)][4]===a[4]
      ?direct:near(svg,e,a[4]);
    if(!end)return;
    const b=r.nodes[indexOf(end)];
    if(a[6]==null||b[6]==null){
      $('info').textContent='Start and finish on the deposited RNA sequence.';
      return;
    }
    if(drag.end===b)return;
    drag.end=b;
    const lo=Math.min(a[6],b[6]),hi=Math.max(a[6],b[6]);
    drag.ns=r.nodes.filter(n=>n[4]===a[4]&&n[6]>=lo&&n[6]<=hi&&n[8]).sort((a,b)=>a[6]-b[6]);
    drag.label=name(a)+' – '+name(b);
    clear();paintRange(svg.closest('article'),drag.ns);
    $('info').textContent=drag.label+' · '+drag.ns.length+' modelled bases';
  }
  document.addEventListener('pointerdown',e=>{
    const svg=e.target.closest('svg');
    if(!svg||e.button!==0||drag)return;
    ignoreClick=false;tip.hidden=true;
    const start=hit(e.target)||near(svg,e),b=svg.viewBox.baseVal;
    drag={svg,start,x:e.clientX,y:e.clientY,view:[b.x,b.y,b.width,b.height],unit:svg.getScreenCTM().a,id:e.pointerId};
    // Keep the map stationary when a long selection status wraps.
    $('info').style.height=$('info').getBoundingClientRect().height+'px';
    $('info').classList.add('dragging');
    e.target.setPointerCapture(e.pointerId);
  });
  document.addEventListener('pointermove',e=>{
    if(!drag){
      const el=hit(e.target);
      if(!el){tip.hidden=true;return;}
      const r=row(el),n=r.nodes[indexOf(el)];
      const list=(features.get(r.p)||[]).filter(f=>f.chain===n[4]&&f.seq.includes(n[6]));
      showTip([name(n),n[7]===null?'No coordinates':'Author '+n[7],...list.map(f=>f.name+' — '+f.tip)].join(' · '),e.clientX,e.clientY);
      return;
    }
    if(drag.id!==e.pointerId)return;
    const {svg,start,x,y,view,unit}=drag;
    if(!ignoreClick&&Math.hypot(e.clientX-x,e.clientY-y)<2)return;
    ignoreClick=true;
    if(start)updateRange(e);
    else svg.setAttribute('viewBox',[view[0]-(e.clientX-x)/unit,view[1]-(e.clientY-y)/unit,...view.slice(2)].join(' '));
  });
  document.addEventListener('pointerup',e=>{
    if(drag?.id!==e.pointerId)return;
    if(drag.start&&(ignoreClick||Math.hypot(e.clientX-drag.x,e.clientY-drag.y)>=2)){
      ignoreClick=true;
      updateRange(e);
      if(drag.ns)choose(row(drag.start),drag.ns,drag.label);
    }
    finish();
  });
  window.addEventListener('blur',()=>{finish();tip.hidden=true;});
  for(const event of ['pointercancel','lostpointercapture'])document.addEventListener(event,e=>{
    if(drag?.id===e.pointerId){finish();ignoreClick=false;}
  });
  document.addEventListener('click',e=>{
    if(ignoreClick&&e.target.closest('svg')){ignoreClick=false;e.stopImmediatePropagation();return;}
    if(e.target.closest(bases+',[data-edge],[data-i]'))clear();
  },true);
  document.addEventListener('click',e=>{const el=hit(e.target);if(el)select(el);});
  document.addEventListener('keydown',e=>{
    const el=hit(e.target);
    if(!el)return;
    if(['Enter',' '].includes(e.key)){e.preventDefault();el.dispatchEvent(new MouseEvent('click',{bubbles:true}));}
    if(!['ArrowLeft','ArrowRight'].includes(e.key))return;
    e.preventDefault();
    const r=row(el),n=r.nodes[indexOf(el)],j=indexOf(el)+(e.key==='ArrowRight'?1:-1);
    if(r.nodes[j]?.[4]!==n[4])return;
    el.tabIndex=-1;
    const next=el.closest('svg').querySelector('[data-node="'+j+'"]');
    next.tabIndex=0;next.focus();
  });
})();
