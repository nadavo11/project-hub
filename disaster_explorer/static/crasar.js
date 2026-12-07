import {createSurface} from './crasar-terrain.js';

const COLORS={'no damage':'#62dbad','minor damage':'#e4d563','major damage':'#ff995e',destroyed:'#ff6688',
  obscured:'#baacff','un-classified':'#c4cbd0'};
const SENSOR={UAS:'Drone',CREWED:'Crewed',SATELLITE:'Satellite'};
function el(tag,parent,text,cls){
  const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;
  if(parent)parent.append(n);return n;
}
function option(s,text,val){const o=el('option',s,text);o.value=val;return o;}
function inside(p,pts){
  let hit=false;
  for(let i=0,j=pts.length-1;i<pts.length;j=i++){
    const [x,y]=pts[i],[xx,yy]=pts[j];
    if((y>p[1])!==(yy>p[1]) && p[0]<(xx-x)*(p[1]-y)/(yy-y)+x)hit=!hit;
  }return hit;
}

export function mount(host,scene){
  if(!document.querySelector('link[data-crasar]')){
    const css=document.createElement('link');css.rel='stylesheet';css.href=new URL('./crasar.css',import.meta.url);
    css.dataset.crasar='';document.head.append(css);
  }
  const root=el('section',host,undefined,'crasar'), notice=el('p',root,'Loading survey…','cr-msg');
  const signal=new AbortController();let dead=false, observer, frame=0, surface=null;
  const images=new Map(), annotations=new Map();
  const request=async url=>{const r=await fetch(url,{signal:signal.signal});if(!r.ok)throw Error(`${r.status}: ${url}`);return r.json();};
  function error(err){if(!dead && err.name!=='AbortError'){notice.textContent=err.message;notice.hidden=false;}}
  async function start(){
    const data=await request(scene.detail);if(dead)return;
    notice.hidden=true;
    const tools=el('div',root,undefined,'cr-tools');
    function field(text,parent=tools){
      const label=el('label',parent,undefined,'cr-field');el('span',label,text);return label;
    }
    function select(text,choices,parent){
      const s=el('select',field(text,parent));s.setAttribute('aria-label',text);choices.forEach(([v,l])=>option(s,l,v));return s;
    }
    function range(text,min,max,val,parent){
      const r=el('input',field(text,parent));r.setAttribute('aria-label',text);r.type='range';r.min=min;r.max=max;r.value=val;return r;
    }
    const layers=data.layers, cmpAvailable=layers.length>1;
    const modes=[['map','Orthomosaic']];
    if(cmpAvailable)modes.push(['compare','Compare captures']);
    if(data.terrain)modes.push(['height','DSM height map'],['terrain','3D surface']);
    const mode=select('View',modes);
    const captureName=(l,i)=>`${SENSOR[l.sensor]} · ${l.date} · ${l.phase} · #${i+1}`;
    const choices=layers.map((l,i)=>[i,captureName(l,i)]);
    const a=select('Capture A',choices), b=select('Capture B',choices), divider=range('Swipe boundary',0,100,50);
    const pre=layers.findIndex(l=>l.phase==='PRE');
    if(cmpAvailable)b.value=pre>0?pre:1;
    const historical=layers.map((l,i)=>({l,i,pair:data.pairs?.[`0:${i}`]}))
      .filter(({l,pair})=>layers[0].sensor==='UAS' && layers[0].phase==='POST' && l.phase==='PRE' && pair?.commonSupportM2>0)
      .sort((x,y)=>{const epoch=l=>{const [m,d,yr]=l.date.split('/').map(Number);return Date.UTC(yr,m-1,d);};
        return epoch(x.l)-epoch(y.l);});
    const dated=historical.length?select('Dated reference',[
      ['', 'Choose pre-event map → post-event drone'],
      ...historical.map(({l,i,pair})=>[i,`${SENSOR[l.sensor]} ${l.date} → drone ${layers[0].date} · ${(pair.commonSupportM2/1e6).toFixed(3)} km²`])
    ]):null;
    const section=host.dataset.section, intent=host.dataset.intent;
    if((intent==='geometry'||section==='geometry')&&data.terrain)mode.value='terrain';
    else if((section==='comparison'||intent==='change'||intent==='stable')&&cmpAvailable)mode.value='compare';
    const gain=range('Relative relief',1,50,13), shade=select('Surface color',[['rgb','Drone imagery'],['height','Elevation']]);
    const mesh=select('Geometry',[['mesh','Surface mesh'],['points','DSM samples']]);
    const map=el('div',root,undefined,'cr-map'), canvas=el('canvas',map), webgl=el('canvas',map);
    for(const [c,text] of [[canvas,'Georeferenced survey map. Drag or arrow keys to pan. Plus and minus to zoom.'],[webgl,'DSM surface. Drag or arrow keys to orbit. Plus and minus to zoom.']]){
      c.tabIndex=0;c.setAttribute('aria-label',text);
    }
    const nav=el('div',map,undefined,'cr-navigation');
    const btn=(t,fn)=>{const n=el('button',nav,t);n.type='button';n.onclick=fn;return n;};
    btn('−',()=>zoom(.7));btn('+',()=>zoom(1.4));btn('Fit',()=>{if(mode.value==='terrain'){surface?.reset();}else fit();});
    const meter=el('div',map,undefined,'cr-meter');
    const footer=el('div',root,undefined,'cr-foot'), context=el('span',footer), coord=el('span',footer);
    const legend=el('div',root,undefined,'cr-legend'), ip=el('div',root,undefined,'cr-ip');
    const details=el('details',root);el('summary',details,'Map layers & building inspection');
    const opts=el('div',details,undefined,'cr-options');
    function check(t,init){const l=el('label',opts,undefined,'cr-check'), c=el('input',l);c.type='checkbox';c.checked=init;
      l.append(document.createTextNode(t));c.onchange=render;return c;}
    const footprints=check('Buildings',true), vectors=check('Building vectors',intent==='alignment');
    const roads=check('Road lines & obstructions',false), roadVectors=check('Road vectors',false);
    const align=select('Footprint placement',[['native','Published pixels'],['aligned','Nearest-vector shift'],['both','Published + shifted']],opts);
    if(intent==='alignment')align.value='both';
    const damage=select('Building label',[['','All classes'],...Object.keys(COLORS).map(k=>[k,k])],opts);
    const probe=select('Map click',[['building','Inspect building'],['vector','Inspect nearest vector'],['road','Inspect road feature'],['distance','Measure two points']],opts);
    const feature=select('Inspect building in A',[['','Choose a building…']],opts);
    const guide=el('details',root);el('summary',guide,'Capture metadata, checks & source files');
    const audit=el('div',guide);
    if(scene.externalReferences?.length){
      const refs=el('details',root);el('summary',refs,'Overlapping Florida aerial imagery');
      el('p',refs,'External crewed-aircraft imagery. Counts are map-grid cells supported by both the native drone raster mask and the Florida crop alpha, not feature matches or an absolute accuracy test.');
      for(const r of scene.externalReferences){
        const provider=r.dataset==='fdot'?'Florida archives (FDOT / FDEP–Lee County)':'NOAA';
        const p=el('p',refs), link=el('a',p,`${provider} · ${r.title}`,'cr-source');
        link.href=`#explorer/${r.dataset}/${r.id}`;
        p.append(document.createTextNode(r.observations.map(f=>`${f.date}: ${f.jointPixels.toLocaleString()}/${f.gridPixels.toLocaleString()} cells at ${f.gsdM} m`).join(' · ')));
      }
    }
    if(scene.temporalGrid){
      const grid=scene.temporalGrid, epochs=el('details',root);
      el('summary',epochs,`Map time series · ${grid.frames.length} observations on one grid`);
      const meta=el('p',epochs,`${grid.size.join(' × ')} pixels at ${grid.gsd_m} m/px in ${grid.crs}. Each pixel is the same map location in every epoch. Dates do not establish within-day order; these are not successive drone frames.`);
      const photo=el('img',epochs);photo.width=grid.size[0];photo.height=grid.size[1];photo.style.cssText='display:block;max-width:100%;height:auto';
      const epoch=range('Map observation',1,grid.frames.length,1,epochs);epoch.step=1;
      const label=el('output',epochs),source=el('a',epochs,'Original GeoTIFF','cr-source');
      source.target='_blank';source.rel='noopener noreferrer';label.style.marginRight='1em';
      const display=()=>{
        if(!epochs.open)return;
        const f=grid.frames[Number(epoch.value)-1];
        photo.alt=`${f.date}: ${SENSOR[f.sensor]} ${f.phase} georeferenced crop`;
        photo.src=f.url;source.href=f.source_url;label.textContent=`${f.date} · ${SENSOR[f.sensor]} · ${f.phase}`;
        epoch.setAttribute('aria-valuetext',label.textContent);
      };
      photo.onerror=()=>{meta.textContent='The selected map crop could not be loaded.';};
      epochs.ontoggle=display;epoch.oninput=display;
    }
    let center=[0,0],scale=1,w=1,h=1,initial=true,current=null,dem=null,demPromise=null,demImage=null,surfacePending=false,measure=[];
    const ctx=canvas.getContext('2d');
    const active=()=>layers[Number(a.value)], second=()=>layers[Number(b.value)];
    const bounds=()=>active().bounds;
    function render(){if(!dead && !frame)frame=requestAnimationFrame(()=>{frame=0;draw();});}
    function image(url){
      if(images.has(url)){const item=images.get(url);images.delete(url);images.set(url,item);return item;}
      const im=new Image();im.onload=render;im.onerror=()=>error(Error('A map tile could not be loaded. Reopen the scene to retry.'));
      images.set(url,im);im.src=url;
      if(images.size>96){const k=images.keys().next().value;const old=images.get(k);old.onload=null;old.onerror=null;images.delete(k);}
      return im;
    }
    const sx=x=>(x-center[0])*scale+w/2, sy=y=>(y-center[1])*scale+h/2;
    const world=(x,y)=>[(x-w/2)/scale+center[0],(y-h/2)/scale+center[1]];
    function constrain(){
      const extent=bounds().slice();
      if(mode.value==='compare'){
        const bb=second().bounds;for(let i=0;i<4;i++)extent[i]=(i<2?Math.min:Math.max)(extent[i],bb[i]);
      }
      center[0]=Math.max(extent[0],Math.min(extent[2],center[0]));
      center[1]=Math.max(extent[1],Math.min(extent[3],center[1]));
    }
    function fit(){
      const box=bounds(); w=canvas.clientWidth||map.clientWidth;h=canvas.clientHeight||350;
      center=[(box[0]+box[2])/2,(box[1]+box[3])/2];
      scale=.95*Math.min(w/(box[2]-box[0]),h/(box[3]-box[1]));initial=false;render();
    }
    function zoom(f,x=w/2,y=h/2){
      if(mode.value==='terrain'){surface?.zoom(f);return;}
      const anchor=world(x,y),box=bounds(),l=active();
      const fitScale=Math.min(w/(box[2]-box[0]),h/(box[3]-box[1]));
      scale=Math.max(fitScale*.45,Math.min(8*l.width/(box[2]-box[0]),scale*f));
      center=[anchor[0]-(x-w/2)/scale,anchor[1]-(y-h/2)/scale];constrain();render();
    }
    function raster(l){
      const [x0,y0,x1,y1]=l.bounds, dx=(x1-x0)/l.width,dy=(y1-y0)/l.height;
      const ratio=Math.min(2,devicePixelRatio||1), z=Math.max(0,Math.min(l.maxZoom,l.maxZoom+Math.round(Math.log2(dx*scale*ratio))));
      const drawTile=(lev,col,row)=>{
        const step=2**(l.maxZoom-lev), tile=l.tileSize*step, x=col*tile,y=row*tile;
        const im=image(`${l.tiles}${lev}/${col}-${row}.webp`);
        if(im.complete && im.naturalWidth)ctx.drawImage(im,sx(x0+dx*x),sy(y0+dy*y),
          scale*dx*Math.min(tile,l.width-x),scale*dy*Math.min(tile,l.height-y));
      };
      drawTile(0,0,0);if(z===0)return;
      const tile=l.tileSize*2**(l.maxZoom-z), [left,top]=world(0,0),[right,bottom]=world(w,h);
      for(let row=Math.max(0,Math.floor((top-y0)/dy/tile));row<=Math.min(Math.ceil(l.height/tile)-1,Math.floor((bottom-y0)/dy/tile));row++)
        for(let col=Math.max(0,Math.floor((left-x0)/dx/tile));col<=Math.min(Math.ceil(l.width/tile)-1,Math.floor((right-x0)/dx/tile));col++)
          drawTile(z,col,row);
    }
    function path(pts,close){
      if(!pts.length)return;ctx.beginPath();ctx.moveTo(sx(pts[0][0]),sy(pts[0][1]));
      for(let i=1;i<pts.length;i++)ctx.lineTo(sx(pts[i][0]),sy(pts[i][1]));if(close)ctx.closePath();
    }
    function arrows(arr,color){ctx.strokeStyle=color;ctx.lineWidth=1.7;ctx.setLineDash([]);
      for(const [p,q] of arr){const x=sx(q[0]),y=sy(q[1]),dx=x-sx(p[0]),dy=y-sy(p[1]),r=Math.hypot(dx,dy);
        if(r<.1 || x< -50||y< -50||x>w+50||y>h+50)continue;
        const ux=dx/r,uy=dy/r,sz=Math.min(6,r*.65);path([p,q],false);ctx.lineTo(x-sz*ux+sz*.55*uy,y-sz*uy-sz*.55*ux);
        ctx.moveTo(x,y);ctx.lineTo(x-sz*ux-sz*.55*uy,y-sz*uy+sz*.55*ux);ctx.stroke();}
    }
    function marks(l){
      const labels=annotations.get(l.labels);if(!labels)return;
      if(roads.checked)for(const r of labels.roads){ctx.lineWidth=r.kind==='polygons'?2:1.5;
        path(r.p,r.kind==='polygons');ctx.strokeStyle=r.kind==='polygons'?'#ffb756':'#79cdeb';
        if(r.kind==='polygons'){ctx.fillStyle='#ffb75644';ctx.fill();}ctx.stroke();}
      if(footprints.checked)for(const item of labels.buildings){
        if(damage.value && item.label!==damage.value)continue;
        const chosen=current && current.id===item.id, col=COLORS[item.label]||'#aaa';
        if(align.value==='both' && item.aligned){ctx.setLineDash([3,3]);ctx.strokeStyle='#fff9';ctx.lineWidth=1;path(item.p,true);ctx.stroke();ctx.setLineDash([]);}
        path(align.value==='native'?item.p:item.aligned||item.p,true);
        ctx.fillStyle=col+(chosen?'70':'12');ctx.strokeStyle=chosen?'white':col;ctx.lineWidth=chosen?3:1.15;ctx.fill();ctx.stroke();
      }
      if(vectors.checked)arrows(labels.vectors,'#fe77ef');if(roadVectors.checked)arrows(labels.roadVectors,'#84dcff');
    }
    function surfaceDraw(){
      if(surface){surface.draw();return;}
      if(!dem||surfacePending)return;
      const l=layers[0], texture=image(`${l.tiles}0/0-0.webp`);if(!texture.complete||!texture.naturalWidth)return;
      surfacePending=true;
      try{surface=createSurface(webgl,dem,l,texture,s=>{context.textContent=s;});
        surface.gain(Number(gain.value)/100);surface.rgb(shade.value==='rgb');surface.points(mesh.value==='points');
      }catch(e){error(e);}
    }
    function draw(){
      if(mode.value==='terrain'){surfaceDraw();return;}
      if(initial)fit();w=canvas.clientWidth;h=canvas.clientHeight;if(!w||!h)return;
      const ratio=Math.min(2,devicePixelRatio||1),ww=Math.round(w*ratio),hh=Math.round(h*ratio);
      if(canvas.width!==ww||canvas.height!==hh){canvas.width=ww;canvas.height=hh;}
      ctx.setTransform(ww/w,0,0,hh/h,0,0);ctx.clearRect(0,0,w,h);
      const cmp=mode.value==='compare',cut=w*Number(divider.value)/100;
      const paint=(l,left,right,height=false)=>{
        ctx.save();ctx.beginPath();ctx.rect(left,0,right-left,h);ctx.clip();
        raster(l);
        if(height && demImage){
          ctx.save();ctx.imageSmoothingEnabled=false;
          ctx.drawImage(demImage,sx(dem.x-dem.dx/2),sy(dem.y-dem.dy/2),dem.w*dem.dx*scale,dem.h*dem.dy*scale);ctx.restore();
        }
        marks(l);ctx.restore();
      };
      paint(active(),0,cmp?cut:w,mode.value==='height');
      if(cmp){paint(second(),cut,w);ctx.fillStyle='white';ctx.fillRect(cut-1,0,2,h);
        for(const [x,s] of [[8,'A'],[w-42,'B']]){ctx.fillStyle='#152029dc';ctx.fillRect(x,Math.max(50,h-40),28,24);
          ctx.fillStyle='white';ctx.font='bold 13px sans-serif';ctx.fillText(s,x+9,Math.max(66,h-24));}}
      if(probe.value==='distance'&&measure.length){
        ctx.strokeStyle='white';ctx.lineWidth=2;path(measure,false);ctx.stroke();
        measure.forEach(([x,y])=>{ctx.beginPath();ctx.arc(sx(x),sy(y),4,0,2*Math.PI);ctx.fillStyle='#17212b';ctx.fill();ctx.stroke();});
      }
      const pow=10**Math.floor(Math.log10(100/scale)),base=Math.floor(100/scale/pow);
      const m=(base>=5?5:base>=2?2:1)*pow;meter.style.width=`${scale*m}px`;meter.textContent=m>=1000?`${m/1000} km`:`${+m.toPrecision(3)} m`;
    }
    function metadata(){
      const l=active(),compare=mode.value==='compare';audit.replaceChildren();
      const ln=(parent,title,href)=>{const n=el('a',parent,title,'cr-source');n.href=href;n.target='_blank';n.rel='noopener noreferrer';};
      for(const [t,k] of compare?[['A',l],['B',second()]]:[['A',l]]){
        el('p',audit,`${t} · ${k.filename} · ${k.provider} · ${k.nativeShape[1]} × ${k.nativeShape[0]} source pixels · ${k.nativeCRS}. `+
          `${k.width} × ${k.height} display pyramid, ${k.tileSize}px tiles. Source GSD ${k.gsd??'unknown'} m/px. Bands: ${k.bands.join(', ')}.`);
        const ck=k.pixelCheck;el('p',audit,`${ck.vertices.toLocaleString()} source annotation vertices checked against WGS84 → source CRS → inverse affine; median ${ck.medianPx??'—'} px, maximum ${ck.maxPx??'—'} px. Not a test of absolute map accuracy.`);
        const p=el('p',audit);ln(p,'Original GeoTIFF',k.source);for(const [key,url] of Object.entries(k.labelSources))ln(p,key.replaceAll('_',' '),url);
      }
      el('p',audit,`Map: ${data.crs}, north up, local origin E ${data.origin[0].toFixed(2)}, N ${data.origin[1].toFixed(2)} m. Captures have independent affine transforms, extents, masks, labels and pixel scales. Overlap is geographic, not a verified match or a simultaneous acquisition.`);
      if(compare){
        const pair=data.pairs?.[[+a.value,+b.value].sort((x,y)=>x-y).join(':')];
        if(pair)el('p',audit,`Estimated common raster support: ${Math.round(pair.commonSupportM2).toLocaleString()} m²; ${pair.sampleStepM.toFixed(2)} m sample spacing over the union, alpha ≥ 50%. Unflagged blank pixels may still be present. ${pair.sharedIDs} unique shared building IDs; ${pair.differingLabels} have different published labels. A disagreement alone is not confirmed physical change.`);
      }
      el('p',audit,'Published footprints use native annotation pixels. The optional shift is a derived nearest-start-vector translation at the mean footprint vertex (Microsoft footprints only); dashed lines in the combined view are published positions. Arrows run from source to destination; no vectors are invented. Roads retain their published geometry.');
      el('p',audit,`Availability: ${scene.modalities.join(' · ')}. ${!data.terrain?'No DSM file exists for this survey. ':''}${!cmpAvailable?'No crewed or satellite image listed for this survey. ':''}Dates and event phases are source-reported, not inferred from names.`);
      if(data.terrainSource)ln(el('p',audit),'Original DSM GeoTIFF',data.terrainSource);
      const p=el('p',audit);ln(p,'CRASAR · CC BY 4.0',`https://huggingface.co/datasets/CRASAR/CRASAR-U-DROIDs/tree/${data.revision}`);ln(p,'Dataset paper','https://arxiv.org/abs/2407.17673');
    }
    function info(){
      const l=active(), cmp=mode.value==='compare', terrain=mode.value==='terrain',height=mode.value==='height';
      if(!terrain)context.textContent=height?'DSM color over drone ortho · gaps show imagery':cmp?'Geographic swipe · A left / B right · labels are capture-specific':
        `${SENSOR[l.sensor]} orthomosaic · ${l.annotationCount.toLocaleString()} building views · ${l.vectors} alignment vectors`;
      if(terrain||height){
        ip.textContent=dem?`DSM range ${dem.range.map(x=>x.toFixed(2)).join(' to ')} ${dem.unit||'(source values; vertical unit not tagged)'}. ${terrain?'Relief normalized for display; not a true-scale terrain model. Drag to orbit.':'Color: low blue → high sand. Click to read the sampled cell.'} Surface includes roofs and vegetation. No vertical datum asserted.`:'Loading measured surface…';
      }else if(current){
        const bl=cmp?annotations.get(second().labels)?.buildings.find(x=>x.id && x.id===current.id):null;
        const al=annotations.get(l.labels)?.buildings.find(x=>x.id && x.id===current.id);
        ip.textContent=`${current.label} · ${current.source||'unknown footprint source'} · building ${current.id??'no ID'} · view ${current.view??'no view ID'}`+
          (cmp?` · exact building ID: A ${al?.label??'not listed'}, B ${bl?.label??'not listed'}.`:'');
      }else if(probe.value==='distance')ip.textContent=measure.length===2?`Projected horizontal distance: ${Math.hypot(measure[1][0]-measure[0][0],measure[1][1]-measure[0][1]).toFixed(2)} m. Click to start a new measurement.`:
        `Click ${measure.length?'the endpoint':'a start point'} to measure horizontal map distance.`;
      else if(probe.value==='vector')ip.textContent='Click near an arrow to inspect its measured map displacement. Building vectors are magenta; road vectors are blue.';
      else if(probe.value==='road')ip.textContent='Click a road line or obstruction polygon to read its source label.';
      else ip.textContent=cmp?'Drag to pan; move the swipe boundary to compare. Select a building to inspect its ID across captures.':'Drag to pan, scroll to zoom, or click a building to inspect its published damage label.';
      legend.replaceChildren();
      if(!terrain&&!height)for(const [label,count] of Object.entries(l.hist)){
        const s=el('span',legend,undefined,'cr-chip');el('i',s).style.borderColor=COLORS[label]||'#aaa';
        s.append(document.createTextNode(`${label} ${count}`));
      }
      if(cmp && !terrain){
        const pair=data.pairs?.[[+a.value,+b.value].sort((x,y)=>x-y).join(':')];
        el('span',legend,`Counts: A.${pair?` ${pair.sharedIDs.toLocaleString()} shared building IDs; ${pair.differingLabels.toLocaleString()} differing labels.`:''}`);
      }else if(!data.terrain||!cmpAvailable)el('span',legend,[!data.terrain?'No DSM':null,!cmpAvailable?'No crewed or satellite capture':null].filter(Boolean).join(' · '));
    }
    function fillFeatures(){
      const buildings=annotations.get(active().labels)?.buildings||[];feature.replaceChildren();option(feature,'Choose a building…','');
      buildings.forEach((v,i)=>{if(!damage.value||v.label===damage.value)option(feature,`${v.label} · ${v.id?.slice(0,10)??i}`,i);});
    }
    const loading=new Set();
    async function loadLabels(l){
      if(annotations.has(l.labels)||loading.has(l.labels))return;
      loading.add(l.labels);
      try{const result=await request(l.labels);if(dead)return;annotations.set(l.labels,result);fillFeatures();info();render();}catch(e){error(e);}
      finally{loading.delete(l.labels);}
    }
    async function loadDem(){
      if(!demPromise)demPromise=request(data.terrain);
      try{dem=await demPromise;if(dead)return;
        if(!demImage){
          demImage=document.createElement('canvas');demImage.width=dem.w;demImage.height=dem.h;
          const c=demImage.getContext('2d'), rgba=c.createImageData(dem.w,dem.h);
          dem.values.forEach((v,i)=>{if(v===null)return;const f=(v-dem.range[0])/Math.max(.001,dem.range[1]-dem.range[0]);
            rgba.data.set([42+f*174,90+f*110,119+f*1,232],i*4);});c.putImageData(rgba,0,0);
        }info();render();
      }catch(e){error(e);}
    }
    function update(){
      const cmp=mode.value==='compare',terrain=mode.value==='terrain',height=mode.value==='height';
      for(const [n,show] of [[b,cmp],[divider,cmp],[gain,terrain],[shade,terrain],[mesh,terrain],[a,!terrain&&!height]])n.parentElement.hidden=!show;
      canvas.hidden=terrain;webgl.hidden=!terrain;meter.hidden=terrain;details.hidden=terrain;coord.textContent='';
      for(const opt of b.options)opt.disabled=opt.value===a.value;
      if(cmp && a.value===b.value)b.value=choices.find(([i])=>i!==Number(a.value))[0];
      if(dated)dated.value=cmp && b.value==='0' && historical.some(x=>String(x.i)===a.value)?a.value:'';
      if(terrain||height){a.value='0';loadDem();}else surfacePending=Boolean(surface);
      loadLabels(active());if(cmp)loadLabels(second());fillFeatures();metadata();info();render();
    }
    mode.onchange=()=>{current=null;update();};
    if(dated)dated.onchange=()=>{
      if(!dated.value)return;
      mode.value='compare';a.value=dated.value;b.value='0';divider.value='50';current=null;measure=[];
      update();
      const bb=active().bounds,anchor=layers[0].bounds;
      const box=[Math.max(anchor[0],bb[0]),Math.max(anchor[1],bb[1]),Math.min(anchor[2],bb[2]),Math.min(anchor[3],bb[3])];
      center=[(box[0]+box[2])/2,(box[1]+box[3])/2];scale=.95*Math.min(w/(box[2]-box[0]),h/(box[3]-box[1]));
      initial=false;render();
    };
    a.onchange=b.onchange=()=>{current=null;update();};divider.oninput=render;align.onchange=render;
    damage.onchange=()=>{current=null;fillFeatures();info();render();};
    gain.oninput=()=>surface?.gain(Number(gain.value)/100);shade.onchange=()=>surface?.rgb(shade.value==='rgb');
    mesh.onchange=()=>surface?.points(mesh.value==='points');
    probe.onchange=()=>{current=null;measure=[];
      if(probe.value==='road')roads.checked=true;if(probe.value==='vector')vectors.checked=true;info();render();};
    feature.onchange=()=>{
      if(feature.value===''){current=null;}else{
        current=annotations.get(active().labels).buildings[Number(feature.value)];
        const xs=current.p.map(p=>p[0]),ys=current.p.map(p=>p[1]);
        center=[(Math.min(...xs)+Math.max(...xs))/2,(Math.min(...ys)+Math.max(...ys))/2];
        const box=active().bounds;scale=Math.min(5*active().width/(box[2]-box[0]),Math.min(w,h)/Math.max(20,Math.max(...xs)-Math.min(...xs),Math.max(...ys)-Math.min(...ys))/4);
      }info();render();
    };
    function readout(p){
      const base=`E ${(data.origin[0]+p[0]).toFixed(1)} · N ${(data.origin[1]-p[1]).toFixed(1)} m · ${data.crs}`;
      if(mode.value==='height' && dem){
        const x=Math.round((p[0]-dem.x)/dem.dx),y=Math.round((p[1]-dem.y)/dem.dy);
        const value=x>=0&&y>=0&&x<dem.w&&y<dem.h?dem.values[y*dem.w+x]:null;
        return `${base} · DSM ${value??'no data'}`;
      }return base;
    }
    function inspect(x,y){
      const p=world(x,y);coord.textContent=readout(p);if(mode.value==='height')return;
      const l=mode.value==='compare'&&x>w*Number(divider.value)/100?second():active();
      const labels=annotations.get(l.labels);current=null;
      if(probe.value==='distance'){if(measure.length===2)measure=[];measure.push(p);}
      else if(probe.value==='road'||probe.value==='vector'){
        let best=null,dist=12/scale;
        function near(pts,closed,text){
          let d=closed&&inside(p,pts)?0:Infinity;
          for(let i=1;i<pts.length;i++){const [x,y]=pts[i-1],dx=pts[i][0]-x,dy=pts[i][1]-y;
            const t=Math.max(0,Math.min(1,((p[0]-x)*dx+(p[1]-y)*dy)/(dx*dx+dy*dy||1)));
            d=Math.min(d,Math.hypot(p[0]-x-t*dx,p[1]-y-t*dy));}
          if(d<dist){dist=d;best=text;}
        }
        if(probe.value==='road'&&roads.checked)for(const r of labels?.roads||[])near(r.p,r.kind==='polygons',`${r.label} · ${r.source||'source not specified'} · ${r.id||'no published feature ID'}`);
        if(probe.value==='vector')for(const [enabled,arr,t] of [[vectors.checked,labels?.vectors,'Building'],[roadVectors.checked,labels?.roadVectors,'Road']])
          if(enabled)(arr||[]).forEach(([p,q],i)=>{const de=q[0]-p[0],dn=p[1]-q[1];near([p,q],false,`${t} vector ${i+1}: ${Math.hypot(de,dn).toFixed(2)} m · ΔE ${de.toFixed(2)}, ΔN ${dn.toFixed(2)} m · map feature shift, not platform motion.`);});
        ip.textContent=best||'No enabled feature within 12 screen pixels. Zoom in or choose a visible feature.';render();return;
      }else current=footprints.checked?labels?.buildings.find(v=>(!damage.value||damage.value===v.label)&&inside(p,align.value==='native'?v.p:v.aligned||v.p)):null;
      info();render();
    }
    for(const [c,orbital] of [[canvas,false],[webgl,true]]){
      let drag=null;
      c.onpointerdown=e=>{if(!e.isPrimary)return;c.focus({preventScroll:true});c.setPointerCapture(e.pointerId);drag={x:e.clientX,y:e.clientY,d:0};};
      c.onpointermove=e=>{
        if(!drag){if(!orbital)coord.textContent=readout(world(e.offsetX,e.offsetY));return;}
        const dx=e.clientX-drag.x,dy=e.clientY-drag.y;drag.x=e.clientX;drag.y=e.clientY;drag.d+=Math.hypot(dx,dy);
        if(orbital)surface?.orbit(dx,dy);else{center[0]-=dx/scale;center[1]-=dy/scale;constrain();render();}
      };
      c.onpointerup=e=>{if(drag&&drag.d<4&&!orbital)inspect(e.offsetX,e.offsetY);drag=null;};
      c.onpointercancel=()=>{drag=null;};c.addEventListener('wheel',e=>{e.preventDefault();zoom(Math.exp(-Math.sign(e.deltaY)*.18),e.offsetX,e.offsetY);},{passive:false});
      c.onkeydown=e=>{
        const d={ArrowLeft:[-30,0],ArrowRight:[30,0],ArrowUp:[0,-30],ArrowDown:[0,30]}[e.key];
        if(d){e.preventDefault();if(orbital)surface?.orbit(...d);else{center[0]+=d[0]/scale;center[1]+=d[1]/scale;constrain();render();}}
        else if(['+','=','-','Home'].includes(e.key)){e.preventDefault();if(e.key==='Home'){if(orbital)surface?.reset();else fit();}else zoom(e.key==='-'?.7:1.4);}
      };
    }
    observer=new ResizeObserver(render);observer.observe(map);update();
  }
  start().catch(error);
  return ()=>{dead=true;signal.abort();cancelAnimationFrame(frame);observer?.disconnect();surface?.destroy();
    for(const im of images.values()){im.onload=null;im.onerror=null;if(!im.complete)im.removeAttribute('src');}
    images.clear();annotations.clear();root.remove();};
}
