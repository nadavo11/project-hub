// The camera observes the site obliquely. Only map-space selections are linked.
const NS = 'http://www.w3.org/2000/svg';
const option = (node, value, label) => node.add(new Option(label, value));
const num = n => n.toLocaleString('en');
const svg = (name, attrs) => {
  const el = document.createElementNS(NS, name);
  for (const [k,v] of Object.entries(attrs)) el.setAttribute(k,v);
  return el;
};

export async function mount(host, scene) {
  if (!document.querySelector('link[data-a7]')) {
    const css = document.createElement('link');
    css.rel = 'stylesheet'; css.href = new URL('a7.css',import.meta.url); css.dataset.a7 = '';
    document.head.append(css);
  }
  const root = document.createElement('section');
  root.className = 'a7'; host.replaceChildren(root);
  root.innerHTML = `<header><div><small>GRANADA · A-7 KM 354.3</small><h2>Inspect the cut-slope failure</h2></div>
    <label>Survey stage<select data-k="epoch"></select></label>
    <label>Survey timeline<input type="range" min="0" step="1" data-k="timeline"></label></header>
    <div class="a7-triplet"><figure><figcaption><strong>Drone observation</strong><span data-k="videoDate"></span></figcaption>
      <div class="a7-frame"><video controls playsinline preload="metadata" aria-label="Original A-7 drone footage excerpt"></video><span data-k="noVideo" hidden></span></div>
      <label data-k="sourceLabel">Video source<select data-k="source"></select></label>
      <div class="a7-step"><button type="button" data-k="prev" aria-label="Previous video frame">−1</button>
      <input type="range" data-k="frame" min="0" value="0" step="1" aria-label="Clip frame">
      <button type="button" data-k="next" aria-label="Next video frame">+1</button></div><output data-k="clock"></output></figure>
      <figure><figcaption><strong>Map reference</strong><span data-k="refDate"></span></figcaption>
      <div class="a7-map" tabindex="0" role="group" aria-label="Reference map. Click or use the arrow keys to move the shared map cursor."><img alt=""><svg viewBox="0 0 800 500"></svg><span></span></div>
      <label>Compare against<select data-k="reference"></select></label></figure>
      <figure><figcaption><strong>Survey map</strong><span data-k="mapDate"></span></figcaption>
      <div class="a7-map" tabindex="0" role="group" aria-label="Survey map. Click or use the arrow keys to move the shared map cursor."><img alt=""><svg viewBox="0 0 800 500"></svg><span></span></div>
      <label>Survey layer<select data-k="layer"></select></label></figure></div>
    <p class="note">The March 11 survey shows initial destabilization before the evening collapse; March 12 shows its aftermath. Maps share a north-up, 160 × 100 m grid. Video is linked to the site and date, not to a measured frame footprint.</p>
    <div class="a7-probes"><label>Map scale<select data-k="zoom"><option value="1">1× · full crop</option><option value="2">2× · closer</option><option value="4">4× · detail</option></select></label>
      <label><input type="checkbox" data-k="areas"> Show mapped failure areas</label>
      <span data-k="areaKey" hidden>Collapsed (solid) · deposit (dashes) · destabilized (dots); author polygons.</span>
      <output data-k="probe">Click either map to inspect a shared location and its elevation.</output></div>
    <div data-k="orbit" hidden><h3>3D survey points</h3><div class="a7-orbit"><canvas width="800" height="340" aria-label="Oblique metric point cloud. Use the azimuth and elevation controls to orbit."></canvas>
      <div><label>Azimuth<input data-k="yaw" type="range" min="-180" max="180" value="20"></label><label>View elevation<input data-k="pitch" type="range" min="0" max="90" value="35"></label>
      <output data-k="orbitLabel"></output></div></div></div>
    <details class="shell-details"><summary>Source inventory, camera evidence &amp; downloads</summary>
      <div data-k="detail"></div></details>`;
  const q = k => root.querySelector(`[data-k="${k}"]`);
  const maps = [...root.querySelectorAll('.a7-map')], v = root.querySelector('video'), signal = new AbortController();
  const {epochs,grid} = scene, [west,south,east,north] = grid.bounds, [w,h] = grid.size;
  const refs = [], pointCache = new Map(), demCache = new Map();
  let stage, ref, xyz = [], selected = null, renderId = 0, probeId = 0, videoToken = 0;
  let fps = 1, videoFrame = 0, maxFrame = 0, startTime = 0, pts = null, stepReady = false, originals=[];
  let zoom=1, origin=[0,0];
  const read = async (url,type) => {
    const r = await fetch(url,{signal:signal.signal});
    if (!r.ok) throw Error(`HTTP ${r.status}`);
    return r[type]();
  };
  const getData = (cache,url,type) => {
    if (!cache.has(url)) cache.set(url,read(url,type).catch(e=>{cache.delete(url);throw e;}));
    return cache.get(url);
  };
  let historical = null;
  const [doc,sourceIndex]=await Promise.all([read(scene.referenceContract,'json').catch(()=>null),
    read(scene.originalsIndex,'json').catch(()=>null)]);
  if(Array.isArray(sourceIndex?.videos))originals=sourceIndex.videos;
  try {
    if (doc.crs !== grid.crs || JSON.stringify(doc.bounds)!==JSON.stringify(grid.bounds) ||
        JSON.stringify(doc.size)!==JSON.stringify(grid.size) || !doc.image.startsWith('/data/a7/a7-landslide/historical/')) throw Error('Grid mismatch');
    historical = doc; refs.push({...doc,label:`${doc.date} · PNOA pre-event`});
  } catch { /* No historical reference is preferable to an unregistered map. */ }
  for (const e of epochs) {
    option(q('epoch'),e.date,`${e.date} · ${e.phase}`);
    if (e.ortho) refs.push({...e.ortho,dem:e.dem,date:e.date,label:`${e.date} · ${e.date==='2021-03-11'?'UAV pre-collapse':'UAV ortho'}`});
    if (e.date==='2020' && e.dem) refs.push({...e.dem,dem:e.dem,date:e.date,label:'2020 · pre-event IGN terrain'});
  }
  refs.forEach((r,i)=>option(q('reference'),i,r.label));
  const beforeCollapse=refs.findIndex(r=>r.date==='2021-03-11');
  if(beforeCollapse>=0)q('reference').value=beforeCollapse;
  for(const surface of scene.volumeSurfaces||[]){
    const r={...surface,dem:surface,label:`Volume-analysis surface ${surface.letter} · undated`};
    option(q('reference'),refs.length,r.label);refs.push(r);
  }
  q('timeline').max=epochs.length-1;
  q('epoch').value='2021-03-12';
  const px = (x,y) => [(x-west)*w/(east-west),(north-y)*h/(north-south)];
  const xy = ([x,y]) => [west+x*(east-west)/w,north-y*(north-south)/h];
  const details = q('detail');
  const line = text => {const p=document.createElement('p');p.className='note';p.textContent=text;details.append(p);};
  const link = (text,href) => {const a=document.createElement('a');a.textContent=text;a.href=href;a.target='_blank';a.rel='noopener noreferrer';details.append(a);};
  function describe() {
    details.replaceChildren();
    line('Zenodo 14135593: 6 MP4s, 6 orthophotos, 7 DEMs, 6 LAZ clouds, 3 failure-area shapefiles and 4 volume-analysis surface TIFFs. March 11 is a native pre-collapse map but the slope was already unstable. No pre-instability optical baseline (including the study’s earlier 2017 flight) in the ZIP. April 7 has only video; November 4 has maps, terrain and points, not video.');
    line('Galve et al., methodology and Figs. 6–7: the photogrammetric surveys used a Phantom 4 RTK with measured ground control and camera calibration in Metashape. Those are survey methods, not released intrinsic matrices or RTK tracks for the media clips. Surfaces A and B model the rupture and intermediate geometry, C is post-rupture terrain and D represents pre-failure terrain. They are not four independent survey dates.');
    line(`Maps: native ETRS89 / UTM 30N GeoTIFFs regridded to ${grid.crs} (0.20 m/pixel, north up). White margins are in the original orthophotos. Polygon .prj declares WGS84 / UTM 30N. LAZ headers have no embedded CRS: XYZ are plotted in the companion site’s UTM frame, not independently geodetically validated. No vertical datum conversion.`);
    line('All six released MP4 containers expose video only, with HandBrake encoding timestamps in 2024; survey dates come from member names, not these timestamps. No released SRT, flight log, numerical calibration, per-frame position/orientation or independent camera localization truth. Clip frames are web delivery samples, not raw camera sensor data.');
    line(scene.credit); link('Zenodo release',scene.source);link('Archive member inventory',scene.inventory);link('Study · survey stages and methods',scene.phaseSource);
    if (historical) {line(`${historical.credit}. ${historical.dateBasis||''}`);link('Historical map provenance',scene.referenceContract);if(historical.geotiff)link('Original historical crop GeoTIFF',historical.geotiff);}
    if (stage.video) {
      const a=stage.video;
      line(`${a.member}: ${a.nativeSize.join(' × ')} px · ${num(a.nativeFrames)} released frames · ${a.nativeDuration.toFixed(2)} s. Web excerpt starts at source time ${a.sourceStart.toFixed(2)} s; ${a.clipFrames} clip frames. Playback times are relative to this released file, not UTC.`);
      link('Download local video excerpt',a.url);
      const original=originals.find(o=>o.date===stage.date);
      if(original)link('Download full released MP4',asset(original.url));
    }
    if (stage.ortho?.geotiff)link('Survey orthophoto crop · georeferenced TIFF',stage.ortho.geotiff);
    if (stage.dem) {line(`${stage.dem.member}: native ${stage.dem.pixelSize[0].toFixed(3)} m grid. Display is bilinear regridding; gray relief uses fixed northwest illumination at 45°. The probe reads elevation in metres (NaN = no data).`);link('Elevation grid · float32 LE, row-major',stage.dem.values);if(stage.dem.geotiff)link('Survey DEM crop · georeferenced TIFF',stage.dem.geotiff);}
    if (stage.cloud) {
      const c=stage.cloud,check=c.demCheck;
      line(`${c.member}: ${num(c.points)} displayed from ${num(c.nativePoints)} original points. ${c.sampleMethod}`);
      if(check)line(`Same-date geometry cross-check: ${num(check.compared)} points over valid DEM cells; median |point Z − DEM Z| = ${check.medianAbsoluteM.toFixed(3)} m (90th percentile ${check.p90AbsoluteM.toFixed(3)} m). Shared-survey consistency, not independent accuracy.`);
      link('Sampled projected XYZ · metres',c.url);
    }
    for(const surface of scene.volumeSurfaces||[])link(`Native surface ${surface.letter} · GeoTIFF`,surface.url);
  }
  function mapImage(i,src,label) {
    const map=maps[i], img=map.querySelector('img'), msg=map.querySelector('span');
    img.hidden=!src;msg.hidden=Boolean(src);msg.textContent=src?'':label;
    if (!src) {img.removeAttribute('src');return;}
    img.alt=label;
    img.onerror=()=>{img.hidden=true;msg.hidden=false;msg.textContent='Map image could not load.';};
    if(img.getAttribute('src')!==src)img.src=src;
  }
  function overlay() {
    maps.forEach((map,i)=>{
      const canvas=map.querySelector('svg');
      canvas.replaceChildren();
      if(map.querySelector('img').hidden)return;
      if(i===1 && q('layer').value==='points') {
        for(const [x,y,z] of xyz) {
          const [cx,cy]=px(x,y), lum=Math.max(26,Math.min(85,26+(z-125)*1.05));
          canvas.append(svg('circle',{cx,cy,r:2,fill:`hsl(47 100% ${lum}%)`}));
        }
      }
      if(q('areas').checked) {
        const colors=['#ffb19e','#74d6ff','#ffd362'];
        scene.areas.forEach((a,idx)=>{
          const d=a.rings.map(r=>r.map(([x,y],j)=>`${j?'L':'M'}${px(x,y).join(' ')}`).join('')+'Z').join('');
          const path=svg('path',{d,stroke:colors[idx%3],'stroke-width':3,'stroke-dasharray':[null,'10 5','2 6'][idx]||'',fill:'none'});
          const title=svg('title',{});title.textContent=a.name;path.append(title);canvas.append(path);
        });
      }
      if(selected) {
        const [x,y]=selected;
        const d=`M${x-12} ${y}h24M${x} ${y-12}v24`;
        for(const [color,width] of [['#14202a',6],['#fff',2]])canvas.append(svg('path',{d,stroke:color,'stroke-width':width}));
      }
    });
    q('areaKey').hidden=!q('areas').checked;
    orbit();
  }
  function orbit(){
    const wrap=q('orbit');wrap.hidden=q('layer').value!=='points';if(wrap.hidden)return;
    const canvas=wrap.querySelector('canvas'),ctx=canvas.getContext('2d'),yaw=+q('yaw').value*Math.PI/180,tilt=+q('pitch').value*Math.PI/180;
    const cos=Math.cos,sin=Math.sin, scale=2.3;
    const project=([x,y,z])=>{
      x-=(west+east)/2;y-=(north+south)/2;z-=155;
      const side=x*cos(yaw)-y*sin(yaw),along=x*sin(yaw)+y*cos(yaw);
      return [400+scale*side,170-scale*(along*sin(tilt)+z*cos(tilt)),along*cos(tilt)-z*sin(tilt)];
    };
    ctx.clearRect(0,0,800,340);
    const points=xyz.map(p=>[...project(p),p]).sort((a,b)=>b[2]-a[2]);
    for(const [x,y,,p] of points){ctx.fillStyle=`hsl(47 100% ${Math.max(26,Math.min(85,26+(p[2]-125)*1.05))}%)`;ctx.fillRect(x-1.5,y-1.5,3,3);}
    if(selected&&xyz.length){
      const [x,y]=xy(selected),p=xyz.reduce((a,b)=>Math.hypot(a[0]-x,a[1]-y)<Math.hypot(b[0]-x,b[1]-y)?a:b);
      const [cx,cy]=project(p);ctx.strokeStyle='#fff';ctx.lineWidth=2;ctx.beginPath();ctx.arc(cx,cy,6,0,2*Math.PI);ctx.stroke();
    }
    q('orbitLabel').textContent=`${num(xyz.length)} sampled XYZ · no vertical exaggeration. Drag to rotate. Ring: nearest sampled point to the map cursor, not an interpolated surface.`;
  }
  q('yaw').oninput=orbit;q('pitch').oninput=orbit;
  const orbitCanvas=q('orbit').querySelector('canvas');
  let drag=null;
  orbitCanvas.onpointerdown=e=>{drag=[e.clientX,e.clientY,+q('yaw').value,+q('pitch').value];orbitCanvas.setPointerCapture(e.pointerId);};
  orbitCanvas.onpointermove=e=>{if(!drag)return;q('yaw').value=((drag[2]+(e.clientX-drag[0])*.6+540)%360)-180;q('pitch').value=drag[3]+(e.clientY-drag[1])*.4;orbit();};
  orbitCanvas.onpointerup=orbitCanvas.onpointercancel=()=>{drag=null;};
  async function inspect() {
    if(!selected)return;
    const token=++probeId, coord=xy(selected), col=Math.floor(selected[0]),row=Math.floor(selected[1]);
    const text=`E ${coord[0].toFixed(1)} · N ${coord[1].toFixed(1)} m`;
    q('probe').textContent=text;
    const value=async e=>{
      if(!e?.dem)return null;
      const bytes=await getData(demCache,e.dem.values,'arrayBuffer');
      return new DataView(bytes).getFloat32(4*(row*w+col),true);
    };
    try {
      const [a,b]=await Promise.all([value(ref),value(stage)]);
      if(token!==probeId||signal.signal.aborted)return;
      const z=n=>Number.isFinite(n)?`${n.toFixed(2)} m`:'no data';
      q('probe').textContent=[text,...(ref?.dem?[`reference Z ${z(a)}`]:[]),...(stage.dem?[`survey Z ${z(b)}`]:[]),
        ...(Number.isFinite(a)&&Number.isFinite(b)?[`Δ ${z(b-a)} (survey − reference)`]:[])].join(' · ');
    }catch{if(token===probeId)q('probe').textContent=text+' · elevation grid unavailable';}
  }
  function pick(x,y) {
    selected=[Math.max(0,Math.min(w-1,Math.floor(x)))+.5,Math.max(0,Math.min(h-1,Math.floor(y)))+.5];
    if(selected[0]<origin[0]||selected[0]>=origin[0]+w/zoom||selected[1]<origin[1]||selected[1]>=origin[1]+h/zoom)scaleMaps();
    overlay();inspect();
  }
  function scaleMaps(){
    zoom=+q('zoom').value;
    const [x,y]=selected||[w/2,h/2];
    origin=[Math.max(0,Math.min(w-w/zoom,x-w/(2*zoom))),Math.max(0,Math.min(h-h/zoom,y-h/(2*zoom)))];
    for(const m of maps)for(const node of m.querySelectorAll('img,svg')){
      node.style.transformOrigin='0 0';
      node.style.transform=`translate(${-origin[0]*zoom*100/w}%,${-origin[1]*zoom*100/h}%) scale(${zoom})`;
    }
  }
  q('zoom').onchange=scaleMaps;
  maps.forEach(m=>{
    m.onclick=e=>{if(m.querySelector('img').hidden)return;const r=m.getBoundingClientRect();pick(origin[0]+(e.clientX-r.left)/r.width*w/zoom,origin[1]+(e.clientY-r.top)/r.height*h/zoom);};
    m.onkeydown=e=>{const d={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
      if(!d||m.querySelector('img').hidden)return;e.preventDefault();const [x,y]=selected||[w/2,h/2];pick(x+d[0]*(e.shiftKey?10:1),y+d[1]*(e.shiftKey?10:1));};
  });
  async function drawMaps() {
    const token=++renderId, layer=q('layer').value;
    ref=refs[+q('reference').value];xyz=[];
    q('refDate').textContent=ref?.label||'Unavailable';q('mapDate').textContent=stage.date;
    mapImage(0,ref?.image,ref?.label||'No registered reference');
    const product=layer==='ortho'?stage.ortho:stage.dem;
    mapImage(1,product?.image,product?`${stage.date} · ${layer==='ortho'?'drone orthophoto':'survey elevation, shaded relief'}`:'No mapped product released for this date');
    overlay();inspect();
    if(layer==='points'&&stage.cloud) {
      try{
        const a=await getData(pointCache,stage.cloud.url,'json');
        if(token!==renderId||signal.signal.aborted)return;
        xyz=a;overlay();
      } catch {if(token===renderId)q('probe').textContent='Point sample could not load.';}
    }
  }
  function frameLabel() {
    if(!stage.video)return;
    q('frame').value=videoFrame;
    q('clock').textContent=`Frame ${videoFrame+1} / ${maxFrame+1} · source ${pts?'PTS':'≈'} ${(startTime+(pts?.[videoFrame]??videoFrame/fps)).toFixed(3)} s`;
    q('frame').disabled=!stepReady;q('prev').disabled=!stepReady||!videoFrame;q('next').disabled=!stepReady||videoFrame===maxFrame;
  }
  function seek(frame) {
    if(!stage.video||!stepReady)return;
    v.pause();videoFrame=Math.max(0,Math.min(maxFrame,frame));frameLabel();
    v.currentTime=pts?(pts[videoFrame]+Math.min(.001,((pts[videoFrame+1]??v.duration)-pts[videoFrame])/2)):(videoFrame+.25)/fps;
  }
  v.ontimeupdate=()=>{if(!stage.video||!stepReady||v.seeking)return;
    if(pts){let lo=0,hi=pts.length;while(lo<hi){const mid=(lo+hi)>>1;if(pts[mid]<=v.currentTime+.00001)lo=mid+1;else hi=mid;}videoFrame=Math.max(0,lo-1);}
    else videoFrame=Math.min(maxFrame,Math.floor(v.currentTime*fps+.0001));
    frameLabel();};
  v.onerror=()=>{if(v.getAttribute('src'))q('clock').textContent='This browser could not decode the clip; download it under Sources.';};
  q('prev').onclick=()=>seek(videoFrame-1);q('next').onclick=()=>seek(videoFrame+1);q('frame').oninput=()=>seek(+q('frame').value);
  const asset=path=>new URL(path,new URL(scene.originalsIndex,location.href)).href;
  async function media() {
    const token=++videoToken;v.pause();videoFrame=0;pts=null;stepReady=false;
    const a=stage.video, original=q('source').value==='full'&&originals.find(o=>o.date===stage.date);
    v.hidden=!a;q('noVideo').hidden=!!a;q('sourceLabel').hidden=!a;root.querySelector('.a7-step').hidden=!a;
    if(!a){v.removeAttribute('src');v.removeAttribute('poster');v.load();q('noVideo').textContent='No video released for this stage';q('clock').textContent='';return;}
    const [n,d]=(original?.fps||a.fps).split('/').map(Number);fps=n/d;
    startTime=original?0:a.sourceStart;maxFrame=(original?original.frames:a.clipFrames)-1;
    v.poster=original?'':a.poster;v.src=original?asset(original.url):a.url;
    q('frame').max=maxFrame;stepReady=!original;frameLabel();
    if(original){
      q('clock').textContent='Loading native presentation timestamps…';
      try{
        const times=await read(asset(original.pts),'json');
        if(token!==videoToken||signal.signal.aborted)return;
        if(times.length!==maxFrame+1||!times.every((x,i)=>Number.isFinite(x)&&(!i||x>times[i-1])))throw Error('PTS mismatch');
        pts=times;stepReady=true;frameLabel();
      }catch{if(token===videoToken)q('clock').textContent='Native frame timestamps unavailable; use video playback or the frame-steppable preview.';}
    }
  }
  function survey() {
    stage=epochs.find(e=>e.date===q('epoch').value);
    q('timeline').value=epochs.indexOf(stage);q('timeline').setAttribute('aria-valuetext',stage.date);
    const layer=q('layer');const prior=layer.value;layer.replaceChildren();
    if(stage.ortho)option(layer,'ortho','Ortho · aerial color');
    if(stage.dem)option(layer,'dem','DEM · shaded relief');
    if(stage.cloud)option(layer,'points','LAZ points · brighter = higher');
    if(!layer.length)option(layer,'none','Not released');
    if([...layer.options].some(o=>o.value===prior))layer.value=prior;
    q('videoDate').textContent=stage.date;
    const choice=q('source').value;q('source').replaceChildren();option(q('source'),'preview','6-second web preview');
    if(originals.some(o=>o.date===stage.date)){option(q('source'),'full','Full original · native MP4');if(choice==='full')q('source').value='full';}
    else if(stage.video){const missing=new Option('Full original · not installed','unavailable');missing.disabled=true;q('source').add(missing);}
    media();describe();drawMaps();
  }
  q('source').onchange=media;q('timeline').oninput=()=>{q('epoch').value=epochs[+q('timeline').value].date;survey();};
  q('epoch').onchange=survey;q('layer').onchange=drawMaps;q('reference').onchange=drawMaps;q('areas').onchange=overlay;
  survey();if(host.dataset.intent==='geometry'){q('layer').value='points';drawMaps();}
  return ()=>{signal.abort();++renderId;++probeId;v.pause();v.removeAttribute('src');v.load();};
}
