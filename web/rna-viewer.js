/* Interactive RNA SVG presentation; original download assets remain unchanged. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else api.start();})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  function assetUrl(value,base){
    const url=new URL(value||'',base),folder=new URL('../rna_2d/',base);
    if(url.origin!==folder.origin||!url.pathname.startsWith(folder.pathname)||!url.pathname.endsWith('.svg')||url.search||url.hash)throw new Error('Choose a SpliceVis RNA SVG from the structure page.');
    return url.href;
  }
  function fitBox(box,ratio){
    let w=box.w*1.06,h=box.h*1.06;
    if(w/h<ratio)w=h*ratio;else h=w/ratio;
    return {x:box.x+(box.w-w)/2,y:box.y+(box.h-h)/2,w,h};
  }
  function zoomBox(view,factor,px=.5,py=.5){
    return{x:view.x+view.w*px*(1-factor),y:view.y+view.h*py*(1-factor),w:view.w*factor,h:view.h*factor};
  }
  function nucleotideSize(points){
    const distances=points.map((a,i)=>{
      let closest=Infinity;
      for(let j=0;j<points.length;j++){if(i===j)continue;const d=Math.hypot(a.x-points[j].x,a.y-points[j].y);if(d>.1&&d<closest)closest=d;}
      return closest;
    }).filter(Number.isFinite).sort((a,b)=>a-b);
    const spacing=distances.length?distances[Math.floor(distances.length*.1)]:14;
    return{font:Math.min(12,spacing*1.1),radius:Math.min(9.2,spacing*.5)};
  }
  function baseTarget(title){
    const m=String(title||'').match(/^\/([^\s]+) seq (\d+) auth (-?\d+)$/);
    return m?{chain:m[1],seq:Number(m[2]),auth:Number(m[3])}:null;
  }
  function featureResidues(bases,chain,ranges){
    return [...new Set(bases.filter(b=>b&&b.chain===chain&&ranges.some(([a,z])=>b.seq>=a&&b.seq<=z)).map(b=>b.auth))].sort((a,b)=>a-b);
  }
  function contactInfo(title){
    const match=String(title).match(/^([^: ]+):(\d+)-(\d+) to ([^: ]+):(\d+)-(\d+); (\d+) FR3D interactions; (.*)$/);
    if(!match)return null;
    const end=(chain,first,last)=>({chain,range:first===last?first:first+'–'+last});
    return {ends:[end(match[1],match[2],match[3]),end(match[4],match[5],match[6])],count:Number(match[7]),types:match[8]};
  }
  function arrangeCards(cards,ratio){
    let best;
    for(let cols=1;cols<=cards.length;cols++){
      const rows=Math.ceil(cards.length/cols);
      const widths=Array(cols).fill(0),heights=Array(rows).fill(0);
      cards.forEach((card,i)=>{
        const col=i%cols,row=Math.floor(i/cols);
        widths[col]=Math.max(widths[col],card.w);heights[row]=Math.max(heights[row],card.h);
      });
      const offsets=(sizes,start)=>sizes.reduce((positions,size)=>[...positions,positions.at(-1)+size+40],[start]);
      const xs=offsets(widths,40),ys=offsets(heights,100);
      const w=xs.at(-1),h=ys.at(-1)+160,score=Math.max(w/ratio,h);
      if(!best||score<best.score)best={w,h,score,positions:cards.map((_,i)=>({x:xs[i%cols],y:ys[Math.floor(i/cols)]}))};
    }
    return best;
  }
  function nearestPoint(points,position){
    let best=null,minimum=Infinity;
    for(const point of points){
      const distance=(point.x-position.x)**2+(point.y-position.y)**2;
      if(distance<minimum){best=point;minimum=distance;}
    }
    return best;
  }
  async function start(){
    if(self!==top)document.body.classList.add('embedded');
    const scene=document.getElementById('scene'),chooser=document.getElementById('rna'),status=document.getElementById('status'),tip=document.getElementById('tip');
    try{
      const url=assetUrl(new URLSearchParams(location.search).get('svg'),location.href);
      const response=await fetch(url);if(!response.ok)throw new Error('RNA layout could not be loaded. Use the PNG or SVG download on the structure page.');
      const xml=new DOMParser().parseFromString(await response.text(),'image/svg+xml'),svg=xml.documentElement;
      if(svg.localName!=='svg'||xml.querySelector('parsererror'))throw new Error('The RNA layout is not a valid SVG.');
      // Do not allow executable markup or external references in an SVG asset.
      svg.querySelectorAll('script,foreignObject,iframe,object,embed,image,use,a,animate,animateTransform,set').forEach(el=>el.remove());
      for(const el of [svg,...svg.querySelectorAll('*')])for(const attr of [...el.attributes])if(/^on/i.test(attr.name)||/href$/i.test(attr.name)||(/url\s*\(/i.test(attr.value)&&!/^url\(#[\w-]+\)$/.test(attr.value)))el.removeAttribute(attr.name);
      svg.querySelectorAll('style').forEach(el=>{if(/@import|url\s*\(/i.test(el.textContent))el.remove();});
      const values=(svg.getAttribute('viewBox')||`0 0 ${svg.getAttribute('width')} ${svg.getAttribute('height')}`).trim().split(/[ ,]+/).map(Number);
      if(values.length!==4||values.some(v=>!Number.isFinite(v))||values[2]<=0||values[3]<=0)throw new Error('The RNA layout has invalid dimensions.');
      let overview={x:values[0],y:values[1],w:values[2],h:values[3]},panels=[{label:'All RNAs',...overview}];
      for(const rect of svg.querySelectorAll('rect[fill="#f8fafc"]')){
        const label=rect.nextElementSibling;if(label?.localName!=='text')continue;
        const box={x:Number(rect.getAttribute('x')),y:Number(rect.getAttribute('y')),w:Number(rect.getAttribute('width')),h:Number(rect.getAttribute('height'))};
        if(Object.values(box).every(Number.isFinite)&&box.w>0&&box.h>0)panels.push({label:label.textContent.replace(' -> ',' → '),...box});
      }
      // Fixed-size labels in a compressed source panel can overlap even after zoom.
      // Fit glyphs/feature dots to each panel's nearest nucleotide spacing.
      for(const panel of panels.slice(1)){
        const inside=(x,y)=>x>=panel.x&&x<=panel.x+panel.w&&y>=panel.y&&y<=panel.y+panel.h;
        const bases=[...svg.querySelectorAll('text.base')].filter(el=>inside(Number(el.getAttribute('x')),Number(el.getAttribute('y'))));
        const points=bases.map(el=>({x:Number(el.getAttribute('x')),y:Number(el.getAttribute('y'))}));
        const size=nucleotideSize(points);panel.font=size.font;
        bases.forEach(el=>el.style.fontSize=panel.font+'px');
        for(const el of svg.querySelectorAll('circle'))if(inside(Number(el.getAttribute('cx')),Number(el.getAttribute('cy'))))el.setAttribute('r',String(Math.min(Number(el.getAttribute('r')),size.radius)));
      }
      // Reflow RNA cards at a shared letter size. Longer layouts get more space,
      // rather than having their letters squeezed into the same card dimensions.
      if(svg.querySelector('.backbone')&&panels.length>1){
        const ns='http://www.w3.org/2000/svg',cards=[...svg.querySelectorAll('rect[fill="#f8fafc"]')];
        const transforms=[];
        for(let i=0;i<cards.length;i++){
          const rect=cards[i],panel=panels[i+1],old={...panel},scale=12/panel.font;
          const nodes=[];let node=rect;
          while(node&&node!==cards[i+1]&&!node.classList.contains('inter')&&!(node.classList.contains('label')&&node.textContent==='Feature overlays')){nodes.push(node);node=node.nextElementSibling;}
          const group=document.createElementNS(ns,'g');svg.insertBefore(group,rect);
          group.dataset.panel=String(i+1);
          panel.chain=panel.label.match(/\/([^\s]+)\s+→/)?.[1];
          panel.name=panel.label.split(' /')[0];
          panel.scale=scale;panel.originalX=old.x;panel.originalY=old.y;
          nodes.forEach(el=>group.append(el));
          group.querySelectorAll('text').forEach(el=>{const font=el.classList.contains('base')?12:el.classList.contains('label')?16:12;el.style.fontSize=font/scale+'px';});
          group.querySelectorAll('circle').forEach(el=>el.setAttribute('r',String(6/scale)));
          group.querySelectorAll('path,line,polyline,rect').forEach(el=>el.setAttribute('vector-effect','non-scaling-stroke'));
          panel.w=old.w*scale;panel.h=old.h*scale;panel.font=12;
          transforms.push({old,panel,scale,group});
        }
        const layout=arrangeCards(panels.slice(1),scene.clientWidth && scene.clientHeight ? scene.clientWidth/scene.clientHeight : 1);
        transforms.forEach(({old,panel,scale,group},i)=>{
          Object.assign(panel,layout.positions[i]);
          group.setAttribute('transform',`translate(${panel.x} ${panel.y}) scale(${scale}) translate(${-old.x} ${-old.y})`);
        });
        function move(x,y){const t=transforms.find(t=>x>=t.old.x&&x<=t.old.x+t.old.w&&y>=t.old.y&&y<=t.old.y+t.old.h);return t?[t.panel.x+(x-t.old.x)*t.scale,t.panel.y+(y-t.old.y)*t.scale]:[x,y];}
        for(const line of svg.querySelectorAll('.inter')){
          const n=(line.getAttribute('d')||'').match(/-?\d+(?:\.\d+)?/g)?.map(Number);
          if(n?.length===6){const [x,y]=move(n[0],n[1]),[a,b]=move(n[4],n[5]);line.setAttribute('d',`M${x},${y} Q${Math.min(x,a)-45},${(y+b)/2} ${a},${b}`);}
        }
        const legend=[...svg.children].find(el=>el.classList.contains('label')&&el.textContent==='Feature overlays');
        if(legend){const group=document.createElementNS(ns,'g');const y=Number(legend.getAttribute('y'));group.setAttribute('transform',`translate(0 ${layout.h-160-y})`);let node=legend;while(node){const next=node.nextElementSibling;group.append(node);node=next;}svg.append(group);}
        overview={x:0,y:0,w:layout.w,h:layout.h};Object.assign(panels[0],overview,{font:12});
      }
      scene.replaceChildren(document.importNode(svg,true));const drawing=scene.firstElementChild;
      const r2dt=!!drawing.querySelector('.backbone');
      document.getElementById('legendText').textContent=r2dt?'Grey backbone: deposited sequence. Dashed backbone: unresolved interval. Thin black lines: base pairs. Dashed curves between RNAs: clustered FR3D interactions. Thicker curves mean more reported interactions (width is capped), not stronger binding or greater confidence. Coloured overlays mark annotated features.':'Coloured tracks: deposited RNA chains. Thin arcs: reported intrachain base pairs. Dashed links: annotation-derived feature relationships. Line width does not measure interaction strength.';
      chooser.replaceChildren(...panels.map((p,i)=>{const o=document.createElement('option');o.value=i;o.textContent=p.label;return o;}));
      const pdb=new URLSearchParams(location.search).get('pdb')||new URL(url).pathname.split('/').pop().slice(0,4);
      const bases=[...drawing.querySelectorAll('text.base')].map(el=>({el,target:baseTarget(el.querySelector('title')?.textContent)}));
      for(const base of bases){
        const panel=panels[base.el.closest('[data-panel]')?.dataset.panel];
        if(!panel)continue;
        base.x=panel.x+(Number(base.el.getAttribute('x'))-panel.originalX)*panel.scale;
        base.y=panel.y+(Number(base.el.getAttribute('y'))-panel.originalY)*panel.scale;
        (panel.bases??=[]).push(base);
      }
      const contacts=[];
      for(const line of drawing.querySelectorAll('.inter')){
        const info=contactInfo(line.querySelector('title')?.textContent);
        if(!info)continue;
        const ends=info.ends.map((end,i)=>{
          const panel=panels.find(p=>p.chain===end.chain);
          const point=line.getPointAtLength(i?line.getTotalLength():0);
          return {...end,panel,x:point.x,y:point.y};
        });
        if(ends.some(end=>!end.panel))continue;
        contacts.push({...info,ends,line});
      }
      function selectable(el,chain,residues,label){
        if(!residues.length)return;
        el._selection={source:'splicevis-rna-secondary',pdb_id:pdb,chain,auth_residues:residues,label};
        el.style.cursor='pointer';el.setAttribute('tabindex','0');el.setAttribute('role','button');el.setAttribute('aria-label',`Show ${label} in 3D`);
      }
      for(const {el,target} of bases)if(target)selectable(el,target.chain,[target.auth],`residue ${target.auth}`);
      try{
        const response=await fetch('rna-feature-targets.json');if(!response.ok)throw new Error('Feature map unavailable');
        const features=(await response.json())[pdb.toLowerCase()]||[];
        for(const el of drawing.querySelectorAll('.feature-label')){
          const group=el.parentElement;
          const chain=group.querySelector('text.label')?.textContent.match(/\/([^\s]+)\s+->/)?.[1];
          const feature=features.find(f=>f.chain===chain&&f.label===el.textContent);
          if(feature){const residues=featureResidues(bases.map(b=>b.target),chain,feature.ranges);selectable(el,chain,residues,feature.label);
            for(const dot of group.querySelectorAll('circle'))if(dot.querySelector('title')?.textContent===feature.title)selectable(dot,chain,residues,feature.label);
          }else{const title=document.createElementNS('http://www.w3.org/2000/svg','title');title.textContent='No verified residue mapping for this saved annotation. Individual modelled nucleotides remain selectable.';el.append(title);}
        }
      }catch(error){status.textContent='Nucleotide clicks available; feature mapping could not be loaded.';}
      const connection=document.getElementById('connection');
      const token=new URLSearchParams(location.search).get('link');
      const tabLink=self===top&&token?SpliceVisRnaTabLink.client({token,pdb,clientId:crypto.randomUUID(),
        onState:connected=>{connection.textContent=connected?`Connected to ${pdb.toUpperCase()} in the original Mol* tab`:'Not connected — keep the original page open on this structure.';},
        onResult:message=>{status.textContent=message;}}):null;
      if(self===top){connection.hidden=false;if(!tabLink)connection.textContent='Local selection only — open this viewer from a structure page to connect to Mol*.';}
      function select(el){
        const payload=el?._selection;if(!payload)return;
        drawing.querySelectorAll('[data-selected]').forEach(node=>{node.removeAttribute('data-selected');node.style.removeProperty('paint-order');node.style.removeProperty('stroke');node.style.removeProperty('stroke-width');});
        for(const b of bases)if(b.target?.chain===payload.chain&&payload.auth_residues.includes(b.target.auth)){b.el.dataset.selected='true';b.el.style.paintOrder='stroke';b.el.style.stroke='#00a6c8';b.el.style.strokeWidth='2px';}
        if(self!==top){parent.postMessage(payload,location.origin);status.textContent=`Focusing ${payload.label} in 3D…`;}
        else if(tabLink){status.textContent=`Focusing ${payload.label} in the original Mol* tab…`;tabLink.select(payload);}
        else status.textContent=`${payload.label}: ${payload.auth_residues.length} modelled residues selected locally.`;
      }
      window.addEventListener('message',event=>{if(event.origin===location.origin&&event.source===parent&&event.data?.source==='splicevis-rna-secondary-result'&&event.data.pdb_id===pdb)status.textContent=event.data.message;});
      let view,baseline,drag=null,suppressClick=false;
      function paint(){drawing.setAttribute('viewBox',`${view.x} ${view.y} ${view.w} ${view.h}`);document.getElementById('zoom').textContent=`${Math.round(baseline/view.w*100)}%`;tip.hidden=true;}
      const contactChooser=document.getElementById('contact'),partner=document.getElementById('partner');
      let activeContact=null,markers=[];
      const currentPanel=()=>panels[Number(chooser.value)];
      function clearContact(){
        activeContact?.line.classList.remove('active-contact');
        markers.forEach(marker=>marker.remove());markers=[];activeContact=null;
        partner.hidden=true;contactChooser.value='';
      }
      function updateContacts(){
        clearContact();
        const panel=currentPanel(),relevant=contacts.filter(c=>c.ends.some(e=>e.panel===panel));
        document.getElementById('contacts').hidden=!panel.chain;
        contactChooser.replaceChildren(new Option(relevant.length?`Choose a contact (${relevant.length})`:'None reported',''));
        contactChooser.disabled=!relevant.length;
        for(const contact of contacts){
          const visible=panel===panels[0]||relevant.includes(contact);
          contact.line.style.display=visible?'':'none';
          if(!relevant.includes(contact))continue;
          const local=contact.ends.find(e=>e.panel===panel),other=contact.ends.find(e=>e!==local);
          const label=`${local.range} ↔ ${other.panel.name} /${other.chain}: ${other.range} · ${contact.count} (${contact.types})`;
          contactChooser.add(new Option(label,String(contacts.indexOf(contact))));
        }
      }
      function fit(){
        if(!scene.clientWidth||!scene.clientHeight){view=null;return;}
        view=fitBox(currentPanel(),scene.clientWidth/scene.clientHeight);baseline=view.w;paint();
      }
      function zoom(factor,px=.5,py=.5){const next=zoomBox(view,factor,px,py);if(next.w<overview.w/200||next.w>overview.w*4)return;view=next;paint();}
      function readAt(panel,point){
        const w=scene.clientWidth*panel.font/20,h=scene.clientHeight*panel.font/20;
        view={x:point.x-w/2,y:point.y-h/2,w,h};paint();
      }
      function setPanel(panel){
        chooser.value=String(panels.indexOf(panel));updateContacts();fit();
        document.getElementById('read').disabled=!panel.font;
      }
      function readBases(){
        const panel=currentPanel()===panels[0]?panels.slice(1).find(p=>p.bases?.length):currentPanel();
        if(!panel?.bases?.length)return;
        if(panel!==currentPanel())setPanel(panel);
        readAt(panel,nearestPoint(panel.bases,{x:view.x+view.w/2,y:view.y+view.h/2}));
        status.textContent=`${panel.label}. Click a base or feature for 3D. Drag to pan.`;
      }
      function inspectContact(contact,end){
        setPanel(end.panel);activeContact=contact;contact.line.classList.add('active-contact');
        contactChooser.value=String(contacts.indexOf(contact));
        for(const endpoint of contact.ends){
          const marker=document.createElementNS('http://www.w3.org/2000/svg','circle');
          marker.setAttribute('class','contact-end');marker.setAttribute('r','9');
          marker.setAttribute('cx',endpoint.x);marker.setAttribute('cy',endpoint.y);
          drawing.append(marker);markers.push(marker);
        }
        readAt(end.panel,end);
        const other=contact.ends.find(e=>e!==end);
        partner.textContent=`Go to ${other.panel.name} /${other.chain}: ${other.range}`;partner.hidden=false;
        status.textContent=`${end.panel.name} /${end.chain}: ${end.range} ↔ ${other.panel.name} /${other.chain}: ${other.range} (sequence positions). ${contact.count} FR3D interaction${contact.count===1?'':'s'} · ${contact.types}.`;
      }
      contactChooser.addEventListener('change',()=>{
        if(contactChooser.value===''){clearContact();status.textContent=currentPanel().label;return;}
        const contact=contacts[Number(contactChooser.value)];
        inspectContact(contact,contact.ends.find(e=>e.panel===currentPanel()));
      });
      partner.addEventListener('click',()=>{if(activeContact)inspectContact(activeContact,activeContact.ends.find(e=>e.panel!==currentPanel()));});
      chooser.addEventListener('change',()=>{
        setPanel(currentPanel());
        if(currentPanel().bases?.length)readBases();
        else status.textContent=currentPanel()===panels[0]?'Click an RNA to magnify nearby bases.':currentPanel().label;
      });
      document.getElementById('fit').addEventListener('click',()=>{fit();status.textContent='Click an RNA to magnify nearby bases, or drag to pan.';});
      document.getElementById('read').addEventListener('click',readBases);
      document.getElementById('zoomIn').addEventListener('click',()=>zoom(.8));document.getElementById('zoomOut').addEventListener('click',()=>zoom(1.25));
      scene.addEventListener('wheel',event=>{if(!event.altKey)return;event.preventDefault();const r=scene.getBoundingClientRect();zoom(event.deltaY>0?1.15:1/1.15,(event.clientX-r.left)/r.width,(event.clientY-r.top)/r.height);},{passive:false});
      scene.addEventListener('pointerdown',event=>{if(event.button!==0)return;suppressClick=false;drag={id:event.pointerId,x:event.clientX,y:event.clientY,view:{...view},target:event.target};scene.classList.add('dragging');tip.hidden=true;});
      scene.addEventListener('pointermove',event=>{
        if(drag&&event.pointerId===drag.id){if(Math.hypot(event.clientX-drag.x,event.clientY-drag.y)<5&&!suppressClick)return;suppressClick=true;scene.setPointerCapture(event.pointerId);view={...drag.view,x:drag.view.x-(event.clientX-drag.x)*drag.view.w/scene.clientWidth,y:drag.view.y-(event.clientY-drag.y)*drag.view.h/scene.clientHeight};paint();return;}
        const title=event.target.querySelector?.(':scope > title');if(!title){tip.hidden=true;return;}tip.textContent=title.textContent;tip.hidden=false;tip.style.left=Math.max(8,Math.min(event.clientX+12,innerWidth-tip.offsetWidth-8))+'px';tip.style.top=Math.max(8,Math.min(event.clientY+12,innerHeight-tip.offsetHeight-8))+'px';
      });
      scene.addEventListener('click',event=>{
        if(suppressClick)return;
        const point=new DOMPoint(event.clientX,event.clientY).matrixTransform(drawing.getScreenCTM().inverse());
        const panel=panels.slice(1).find(p=>p.bases?.length&&point.x>=p.x&&point.x<=p.x+p.w&&point.y>=p.y&&point.y<=p.y+p.h);
        if(panel&&panel.font*scene.clientWidth/view.w<14){
          const base=nearestPoint(panel.bases,point);
          setPanel(panel);readAt(panel,base);
          status.textContent=`${panel.label}. Click a base or feature for 3D.`;return;
        }
        if(event.target._selection){select(event.target);return;}
        if(!panel||event.target.closest('.feature-label, text.base'))return;
        const nearest=nearestPoint(panel.bases,point);
        if(Math.hypot(nearest.x-point.x,nearest.y-point.y)*scene.clientWidth/view.w<=12)select(nearest.el);
      });
      const stop=event=>{drag=null;scene.classList.remove('dragging');};scene.addEventListener('pointerup',stop);scene.addEventListener('pointercancel',stop);scene.addEventListener('lostpointercapture',stop);scene.addEventListener('pointerleave',()=>{tip.hidden=true;});
      scene.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){if(event.target._selection){event.preventDefault();select(event.target);return;}}if(['+','=','-','0','ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key))event.preventDefault();if(['+','='].includes(event.key))zoom(.8);else if(event.key==='-')zoom(1.25);else if(event.key==='0')fit();else if(event.key.startsWith('Arrow')){view.x+=event.key==='ArrowRight'?view.w*.1:event.key==='ArrowLeft'?-view.w*.1:0;view.y+=event.key==='ArrowDown'?view.h*.1:event.key==='ArrowUp'?-view.h*.1:0;paint();}});
      new ResizeObserver(()=>{if(!scene.clientWidth||!scene.clientHeight)return;if(!view){fit();return;}const w=view.h*scene.clientWidth/scene.clientHeight;view.x+=(view.w-w)/2;view.w=w;paint();}).observe(scene);
      document.querySelectorAll('button,select').forEach(el=>el.disabled=false);document.getElementById('read').disabled=!panels[0].font;const download=document.getElementById('download');download.href=url;download.hidden=false;
      setPanel(panels[0]);status.textContent=bases.length?'Click an RNA to magnify nearby bases. At reading size, click a nucleotide or feature for 3D.':'This layout has no individually mapped nucleotides.';
    }catch(error){status.textContent=error.message;}
  }
  return{assetUrl,fitBox,zoomBox,nucleotideSize,baseTarget,featureResidues,contactInfo,nearestPoint,arrangeCards,start};
});
