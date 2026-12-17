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
    if(!data.pairs.length){
      for(const ch of data.chains){
        const first=chains.get(ch.id)[0], text=ch.name+' /'+ch.id+' · '+first.auth+first.ins;
        const x=first.x-7, y=first.y-14;
        element('text',{x,y,fill:'#425760','font-size':14,'font-family':'system-ui'},layers.features,text);
        const width=text.length*8;
        crowd.push([x,y-14,x+width,y+2]);extents.push({x,y:y-14},{x:x+width,y});
      }
    }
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
    const triadPartners=new Set();
    const u2Ids=new Set(data.chains.filter(c=>c.family==='U2').map(c=>c.id));
    for(const [a,b,t] of data.pairs)if(t==='cWW'){
      if(u2Ids.has(a[0]))triadPartners.add(id(...b));
      if(u2Ids.has(b[0]))triadPartners.add(id(...a));
    }
    const labelSegments=[];
    for(const path of svg.querySelectorAll('.backbone,.pair')){
      const length=path.getTotalLength(), steps=/[AC]/.test(path.getAttribute('d'))?Math.max(1,Math.ceil(length/10)):1;
      let p=path.getPointAtLength(0);
      for(let j=1;j<=steps;j++){const q=path.getPointAtLength(length*j/steps);labelSegments.push([p.x,p.y,q.x,q.y]);p=q;}
    }
// Coordinates used here are CSS pixels, so overview type stays readable as map size changes.
const duplexLabels=new Map();
for(const f of data.features){
  if(!/^U4_U6_stem_I{1,2}_partner$/.test(f.key))continue;
  const u6=new Set(data.chains.filter(c=>c.family==='U6').map(c=>c.id)), positions=new Set(f.seq);
  const pairs=data.pairs.filter(([a,b,t])=>t==='cWW' &&
    ((a[0]===f.chain && positions.has(a[1]) && u6.has(b[0])) ||
     (b[0]===f.chain && positions.has(b[1]) && u6.has(a[0]))))
    .map(([a,b])=>a[0]===f.chain?[a[1],b[1]]:[b[1],a[1]]).sort((a,b)=>a[0]-b[0]);
  if(pairs.filter(([i,j],k)=>k && pairs[k-1][0]===i-1 && pairs[k-1][1]===j+1).length>=2){
    duplexLabels.set(f,{seq:pairs[Math.floor(pairs.length/2)][0],name:f.name.replace(/ partner$/,'')});
  }
}
// Measure in screen pixels once per font and label. Measuring transformed SVG
// text can give different widths during resize and repaint for the same map.
const labelContext=document.createElement('canvas').getContext('2d');
const textMetrics=new Map();
function labelSize(txt,size) {
  const font=getComputedStyle(txt);
  const cssFont=font.fontWeight+' '+size+'px '+font.fontFamily;
  const key=cssFont+'|'+txt.textContent;
  if(!textMetrics.has(key)){
    labelContext.font=cssFont;
    const metrics=labelContext.measureText(txt.textContent);
    textMetrics.set(key,{half:Math.ceil(metrics.width/2)+3,
      ascent:Math.ceil(metrics.fontBoundingBoxAscent)+3,
      descent:Math.ceil(metrics.fontBoundingBoxDescent)+3});
  }
  return textMetrics.get(key);
}
function placeLabels() {
  const scale=svg.getScreenCTM()?.a;
  if (!scale || !svg.clientWidth) return;
  const [vx,vy,vw,vh]=view;
  const width=svg.clientWidth,height=svg.clientHeight;
  const left=vx+(vw-width/scale)/2,top=vy+(vh-height/scale)/2;
  const X=x=>(x-left)*scale,Y=y=>(y-top)*scale;
  const points=[...nodes.values()].map(n=>({x:X(n.x),y:Y(n.y),n}));
  const lines=labelSegments.map(([x,y,u,v])=>[X(x),Y(y),X(u),Y(v)]);
  const taken=[],leaders=[];
  const compact=width<650;
  const size=compact?10:11;
  const priority=['branch_point_adenosine','five_prime_splice_site','three_prime_splice_site','U5_loop_I','U4_Brr2_loading_region','U6_AGC_catalytic_triad','U6_ACAGAGA_box'];
  const rank=f=>f===activeFeature?-1:priority.includes(f.key)?priority.indexOf(f.key):100;
  const features=data.features.slice().sort((a,b)=>rank(a)-rank(b));
  function contact(line,r) {
    // Clip a segment to an axis-aligned rectangle.
    let lo=0,hi=1;
    for(let i=0;i<2;i++){
      const d=line[i+2]-line[i];
      if(!d){if(line[i]<r[i]||line[i]>r[i+2])return false;continue;}
      const a=(r[i]-line[i])/d,b=(r[i+2]-line[i])/d;
      lo=Math.max(lo,Math.min(a,b));hi=Math.min(hi,Math.max(a,b));
      if(lo>hi)return false;
    }
    return true;
  }
  for(const f of features){
    const g=f.tag,txt=g.querySelector('text'),line=g.querySelector('line');
    let show=byId('labels').checked||activeFeature===f||landmarks.has(f.key)||f.key==='three_prime_splice_site';
    // The triad is an overview landmark when deposited U2 partners support the active-site helix.
    if(f.key==='U6_AGC_catalytic_triad' && featureNodes.get(f).every(n=>triadPartners.has(id(n.ch,n.seq))))show=true;
    const duplex=duplexLabels.get(f);
    if(duplex){
      show=true;
      const n=nodes.get(id(f.chain,duplex.seq));
      line.setAttribute('x1',n.x);line.setAttribute('y1',n.y);
    }
    const ax=X(+line.getAttribute('x1')),ay=Y(+line.getAttribute('y1'));
    if(!show||ax<0||ax>width||ay<0||ay>height){g.style.display='none';continue;}
    g.style.display='';txt.style.fontSize=size/scale+'px';
    txt.textContent=duplex?duplex.name:f.key==='U5_loop_I'?'U5 loop I':f.key==='U6_AGC_catalytic_triad'?'U6 AGC triad':f.name;
    txt.style.strokeWidth=3/scale+'px';line.style.strokeWidth=1/scale+'px';
    const {half,ascent,descent}=labelSize(txt,size);
    let best;
    // Search beside the residue first. Use the actual ascent and descent so
    // top, bottom and side placements keep the same clearance at any zoom.
    const shortTarget=chains.get(f.chain).length<=25 || featureNodes.get(f).length<=5;
    const clearance=7.5*scale+1;
    const side=half+clearance+1;
    const lateral=[0,-half/2,half/2,-side,side,-side-14,side+14,-side-40,side+40];
    if(byId('labels').checked)lateral.push(-side-80,side+80,-side-120,side+120,-side-180,side+180);
    const vertical=[(ascent-descent)/2,-clearance-descent,clearance+ascent,-18,18,-32,32,-52,52,-80,80,-120,120,-155,155];
    function consider(x,y,requireClear=false){
      const r=[x-half,y-ascent,x+half,y+descent];
      let overlaps=taken.filter(q=>r[0]<q[2]&&q[0]<r[2]&&r[1]<q[3]&&q[1]<r[3]).length;
      if(requireClear&&overlaps)return;
      const end=[Math.max(r[0],Math.min(ax,r[2])),Math.max(r[1],Math.min(ay,r[3]))];
      const seg=[ax,ay,...end];const distance=Math.hypot(ax-end[0],ay-end[1]);let cost=(shortTarget?4:3)*distance+.18*Math.max(0,distance-18)**2+.12*Math.hypot(x-ax,y-ay);
      cost+=100000*overlaps;
      const rad=7.5*scale+1;
      for(const p of points){
        if(p.x+rad>r[0]&&p.x-rad<r[2]&&p.y+rad>r[1]&&p.y-rad<r[3]){
          if(requireClear)return;
          overlaps++;cost+=25000;
        }
        if(Math.hypot(ax-p.x,ay-p.y)>1 && contact(seg,[p.x-rad,p.y-rad,p.x+rad,p.y+rad]))cost+=15;
      }
      for(const l of lines)if(contact(l,r))cost+=80;
      for(const q of taken)if(contact(seg,q))cost+=200;
      for(const l of leaders)if(contact(l,r))cost+=200;
      if(!best||(requireClear&&best.overlaps)||cost<best.cost)best={x,y,r,end,cost,overlaps};
    }
    for(const dy of vertical)for(const dx of lateral){
      consider(Math.min(width-half-2,Math.max(half+2,ax+dx)),Math.min(height-descent,Math.max(ascent,ay+dy)));
    }
    if(best.overlaps&&byId('labels').checked){
      for(let y=ascent;y<=height-descent;y+=6)for(let x=half+2;x<=width-half-2;x+=10)consider(x,y,true);
    }
    txt.setAttribute('x',left+best.x/scale);txt.setAttribute('y',top+best.y/scale);
    line.setAttribute('x2',left+best.end[0]/scale);line.setAttribute('y2',top+best.end[1]/scale);
    taken.push(best.r);leaders.push([ax,ay,...best.end]);
  }
}

    function paint(){svg.setAttribute('viewBox',view.join(' '));placeLabels();}
    function labels(){placeLabels();}
    new ResizeObserver(paint).observe(svg);
    function mark(ns){for(const n of active)n.el.classList.remove('selected');active.clear();for(const n of ns){n.el.classList.add('selected');active.add(n);}}
    function focus(ns,label){
      mark(ns);const payload={source:'splicevis-rna-secondary',pdb_id:pdb,chain:ns[0].ch,
        auth_residues:ns.map(n=>n.auth),label_seq_ids:ns.map(n=>n.seq),label};
      if(!standalone){parent.postMessage(payload,location.origin);status.textContent='Focusing '+label+' in 3D…';}
      else if(link)link.select(payload);else status.textContent=label+' · Open this map from the atlas to link Mol*.';
    }
    function feature(f){
      const ns=featureNodes.get(f);activeFeature=f;view=bounds(ns,40);paint();picker.value='f:'+data.features.indexOf(f);
      focus(ns,f.name);info(f.tag);
    }
    function reset(){tip.hidden=true;view=full.slice();activeFeature=null;picker.value='all';paint();}
    picker.onchange=()=>{
      if(picker.value.startsWith('f:'))feature(data.features[Number(picker.value.slice(2))]);
      else if(picker.value==='all')reset();
      else{view=bounds(chains.get(picker.value.slice(2)));activeFeature=null;paint();}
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
    function hit(e,chain){
      const n=getNt(document.elementFromPoint(e.clientX,e.clientY));
      if(n&&(chain===undefined||n.ch===chain))return n;
      return SpliceVisRnaPointer.nearest(svg,e,nodes.values(),n=>[n.x,n.y,n.ch],chain,chain===undefined?6:9);
    }
    svg.onpointerdown=e=>{
      if(e.button!==0||drag)return;
      const start=hit(e);e.target.setPointerCapture(e.pointerId);drag={id:e.pointerId,x:e.clientX,y:e.clientY,view:view.slice(),start,end:start};moved=false;
    };
    svg.onpointermove=e=>{
      if(!drag){info(e.target,e);return;}if(drag.id!==e.pointerId)return;
      const dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(!moved&&Math.hypot(dx,dy)<2)return;
      moved=true;tip.hidden=true;
      if(drag.start){const n=hit(e,drag.start.ch);if(n?.ch===drag.start.ch){drag.end=n;mark(range(drag.start,n));}}
      else {const scale=svg.getScreenCTM().a;view=[drag.view[0]-dx/scale,drag.view[1]-dy/scale,...drag.view.slice(2)];paint();}
    };
    svg.onpointerup=e=>{
      if(drag?.id!==e.pointerId)return;
      if(drag.start&&(moved||Math.hypot(e.clientX-drag.x,e.clientY-drag.y)>=2)){moved=true;const n=hit(e,drag.start.ch);if(n?.ch===drag.start.ch)drag.end=n;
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
    paint();
    status.textContent=nodes.size+' modelled nucleotides · '+(data.pairs.length?data.pairs.length+' reported base pairs':'Sequence traces only (no reported base pairs)')+' · Click a base or drag a range to focus in 3D.';
    const sourced=data.features.find(f=>f.source);if(sourced){const a=document.createElement('a');a.href=sourced.source;a.target='_blank';a.rel='noopener';a.textContent='Structural evidence for Brr2 loading';byId('reference').append(a);}
  }catch(error){status.textContent=error.message;}
})();
