/* Small adapter for the bundled PDBe Molstar interaction APIs. */
(function(root, factory){
  const api = factory();
  if(typeof module === 'object' && module.exports) module.exports = api;
  else root.SpliceVisInteractions = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function(){
  'use strict';
  const states=new WeakMap();
  const state=instance=>{if(!states.has(instance))states.set(instance,{queries:[],opacityOperations:[]});return states.get(instance);};
  const clone=value=>JSON.parse(JSON.stringify(value));

  function zoomHint(panelOnly,platform=globalThis.navigator?.platform){
    const modifier=/^Mac/.test(platform)?'⌥ Option':'Alt';
    return 'Drag to rotate · '+(panelOnly?'Scroll or pinch':modifier+' + scroll or pinch')+' to zoom';
  }

  // Mol* binds zoom to unmodified wheel only. Passing Option/Alt through to
  // its wheel handler consumes the event without changing the camera.
  function bindZoom(element,instance,{guardScroll=false,signal,onZoom}={}){
    const options={capture:true,passive:false,signal};
    let previousScale;
    function consume(event){
      event.preventDefault();
      event.stopImmediatePropagation();
    }
    function move(factor){
      const camera=instance.plugin?.canvas3d?.camera;
      if(!camera||!Number.isFinite(factor)||factor<=0||factor===1)return;
      const {target,position}=camera.getSnapshot();
      const scale=Math.max(.65,Math.min(1.55,factor));
      onZoom?.();
      camera.setState({position:position.map((x,i)=>target[i]+(x-target[i])*scale)},0);
    }
    function wheel(event){
      if(event.target.nodeName!=='CANVAS')return;
      // Chromium and Firefox send trackpad pinch as Ctrl+wheel.
      if(!event.altKey&&!event.ctrlKey){
        if(guardScroll)event.stopImmediatePropagation();
        return;
      }
      consume(event);
      const pixels=event.deltaY*(event.deltaMode===1?32:event.deltaMode===2?120:1);
      move(Math.exp(pixels*(event.ctrlKey ? .01 : .0018)));
    }
    function gesture(event){
      // Safari sends a scale relative to the beginning of the pinch.
      if(event.target.nodeName!=='CANVAS')return;
      consume(event);
      if(event.type==='gestureend'){previousScale=undefined;return;}
      if(!(event.scale>0))return;
      if(event.type==='gesturechange')move((previousScale||1)/event.scale);
      previousScale=event.scale;
    }
    const handlers={wheel,gesturestart:gesture,gesturechange:gesture,gestureend:gesture};
    for(const [type,fn] of Object.entries(handlers))element.addEventListener(type,fn,options);
    return ()=>{for(const [type,fn] of Object.entries(handlers))element.removeEventListener(type,fn,true);};
  }

  function ready(instance){
    if(!instance?.plugin?.canvas3d || typeof instance.getLociForParams !== 'function'){
      throw new Error('The 3D viewer is not ready. Wait for the model to finish loading.');
    }
    return instance.plugin;
  }

  function resolve(instance, queries){
    ready(instance);
    if(!Array.isArray(queries) || !queries.length || queries.some(q=>!q || typeof q !== 'object' || !q.auth_asym_id)){
      throw new Error('Choose a component or an annotated residue range first.');
    }
    const loci = instance.getLociForParams(queries);
    if(loci?.kind !== 'element-loci' || !loci.elements?.length){
      throw new Error('No modelled atoms match this selection.');
    }
    return loci;
  }

  function style(plugin){
    plugin.canvas3d.setProps({
      // Mark the edges, not the surfaces: the canonical colour stays visible.
      renderer:{selectStrength:0},
      marking:{enabled:true,selectEdgeColor:0x172554,highlightEdgeColor:0xB45309,
        selectEdgeStrength:1,highlightEdgeStrength:1,ghostEdgeStrength:.3,edgeScale:1},
      cameraClipping:{radius:100,far:false,minNear:1}
    });
  }

  function select(instance, queries, options = {}){
    const loci = resolve(instance, queries), plugin = ready(instance);
    if(!plugin.managers?.interactivity?.lociSelects?.selectOnly || !plugin.managers?.camera?.focusLoci){
      throw new Error('Selection controls are unavailable in this viewer.');
    }
    style(plugin);
    // false prevents granularity settings from expanding a residue to its chain.
    plugin.managers.interactivity.lociSelects.selectOnly({loci}, false);
    if(options.focus !== false) plugin.managers.camera.focusLoci(loci,{minRadius:15,extraRadius:8,durationMs:250});
    state(instance).queries=clone(queries);
    return loci;
  }

  function focus(instance,queries){const loci=resolve(instance,queries);ready(instance).managers.camera.focusLoci(loci,{minRadius:15,extraRadius:8,durationMs:250});}

  async function clear(instance, options = {}){
    const plugin = ready(instance);
    plugin.managers?.interactivity?.lociSelects?.deselectAll();
    state(instance).queries=[];
    if(instance.visual?.clearHighlight) await instance.visual.clearHighlight();
    if(options.resetCamera !== false && instance.visual?.reset) await instance.visual.reset({camera:true});
  }

  async function visibility(instance, queries, only){
    resolve(instance, queries);
    if(typeof instance.visual?.select !== 'function') throw new Error('Visibility controls are unavailable in this viewer.');
    const options = {
      // color:null is essential: otherwise PDBe applies its default orange colour.
      data:queries.map(q=>({...q,color:null,opacity:only ? 1 : 0,focus:false})),
      keepColors:true,keepRepresentations:true,keepOpacity:!only
    };
    if(only) options.nonSelectedOpacity=0;
    await instance.visual.select(options);
    const operation={action:only?'only':'hide',queries:clone(queries)};
    if(only)state(instance).opacityOperations=[operation];else state(instance).opacityOperations.push(operation);
  }

  async function highlight(instance,queries){
    resolve(instance,queries);
    await instance.visual.select({data:queries.map(q=>({...q,color:null,opacity:1,focus:false})),nonSelectedOpacity:.15,keepColors:true,keepRepresentations:true,keepOpacity:false});
    state(instance).opacityOperations=[{action:'highlight',queries:clone(queries)}];
  }
  function snapshot(instance){ready(instance);return clone(state(instance));}
  function hide(instance, queries){ return visibility(instance, queries, false); }
  function showOnly(instance, queries){ return visibility(instance, queries, true); }
  async function showAll(instance){
    ready(instance);
    if(typeof instance.visual?.clearSelection !== 'function') throw new Error('Visibility controls are unavailable in this viewer.');
    await instance.visual.clearSelection(undefined,{keepColors:true,keepRepresentations:true});
    state(instance).opacityOperations=[];
  }
  function setDepthCue(instance, enabled){
    const plugin=ready(instance);
    plugin.canvas3d.setProps({cameraFog:enabled ? {name:'on',params:{intensity:60}} : {name:'off',params:{}}});
  }

  return Object.freeze({bindZoom,zoomHint,select,focus,clear,hide,showOnly,showAll,highlight,snapshot,setDepthCue});
});
