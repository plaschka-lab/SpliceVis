/* Screen-space hit tolerance for small RNA bases. Keep the gesture on one chain. */
(function(root){
  function nearest(svg,event,candidates,point,chain,limit=6){
    const m=svg.getScreenCTM();
    if(!m)return;
    const cursor=new DOMPoint(event.clientX,event.clientY).matrixTransform(m.inverse());
    const pixels=event.pointerType==='touch'?limit+4:limit;
    let best=(pixels/Math.hypot(m.a,m.b))**2,found;
    for(const item of candidates){
      const [x,y,k]=point(item);
      if(chain!==undefined&&chain!==k)continue;
      const d=(cursor.x-x)**2+(cursor.y-y)**2;
      if(d<best){best=d;found=item;}
    }
    return found;
  }
  root.SpliceVisRnaPointer={nearest};
})(globalThis);
