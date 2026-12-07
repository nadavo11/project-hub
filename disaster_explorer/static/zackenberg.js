// Registered map rasters and native camera frames have deliberately separate controls.
const layerNames={ortho:"Orthomosaic",dem:"Surface elevation",hs:"Native hillshade",X:"X precision",Y:"Y precision",Z:"Z precision",gis:"Mapped features",morph:"Geomorphology groups",history:"River extent vs. 2014",band4:"Source ortho band 4",points:"Sparse tie points"};
const units={dem:"m",hs:"DN",X:"mm",Y:"mm",Z:"mm"};
const opt=(value,label)=>{const o=document.createElement("option");o.value=value;o.textContent=label;return o;};
const fmt=(v,n=2)=>Number(v).toLocaleString("en",{maximumFractionDigits:n});

export function mount(host,scene){
  if(!document.querySelector('link[data-zackenberg]')){
    const l=document.createElement("link");l.rel="stylesheet";l.href="/zackenberg.css";l.dataset.zackenberg="";document.head.append(l);
  }
  const root=document.createElement("section");root.className="zack";host.replaceChildren(root);
  root.innerHTML=`<header><div><small>ZACKENBERG RIVER · NORTHEAST GREENLAND</small><h3>One river site, revisited before, during and after the flood</h3></div>
    <label>Evidence <select data-z="mode"><option value="map">Registered maps</option><option value="change">Elevation change</option><option value="raw">Original flight photos</option></select></label></header>
    <p><strong data-z="inventory"></strong><br>The <a href="https://essd.copernicus.org/articles/13/5293/2021/" target="_blank" rel="noopener">published survey</a> covers 2.1 km from the research station’s bridge to the delta. The registered maps here show a <span data-z="crop"></span> bridge crop. This is an Arctic river corridor, not an urban survey.</p>
    <div class="z-controls"><label data-for="epoch">Survey <select data-z="epoch"></select></label>
    <label data-for="layer">Map layer <select data-z="layer"></select></label>
    <label data-for="pair">Compare to <select data-z="pair"></select></label>
    <label data-for="swipe">Divider <input type="range" min="0" max="100" value="50" data-z="swipe"></label>
    <label data-for="change">Interval <select data-z="change"></select></label>
    <label data-for="frame">Photo <input type="range" min="0" step="1" value="0" data-z="frame"></label>
    <button type="button" data-z="play" hidden>Play photos</button></div>
    <div class="z-stage" data-z="stage"><img data-z="base" alt=""><img data-z="overlay" alt="">
    <canvas data-z="points" width="768" height="384" hidden tabindex="0" aria-label="Sampled tie points. Click a point or use left and right arrows to inspect its coordinates and covariance."></canvas>
    <div class="z-divider" data-z="divider" hidden></div></div>
    <div class="z-caption"><strong data-z="caption"></strong><div data-z="legend"></div></div>
    <p data-z="summary"></p><div data-z="values"></div><output data-z="probe"></output>
    <figure data-z="flightMap" hidden><svg viewBox="0 0 220 110" role="img" aria-label="Projected GNSS positions of sampled photographs and registered map crop"></svg><figcaption></figcaption></figure>
    <details><summary>Survey accuracy, sources & downloads</summary><div data-z="details"></div></details>
    <details data-z="pilot" hidden><summary>Model pilot · one flood photograph against two maps</summary><div></div></details>`;
  const q=k=>root.querySelector(`[data-z="${k}"]`);
  const el=(tag,text)=>{const n=document.createElement(tag);n.textContent=text;return n;};
  const appendLink=(parent,text,href)=>{const link=el("a",text);link.href=href;link.target="_blank";link.rel="noopener";parent.append(link);};
  if(scene.modelPilot){
    const pilot=q("pilot"),panel=pilot.querySelector("div");pilot.hidden=false;
    panel.append(el("p","An original 6 August photo near the bridge is compared with the 5 and 8 August maps. RoMaV2 endpoints and DINOv2 patch retrieval are model outputs; point 06 was fixed before inference. No independent correspondence truth, accuracy score or verified camera footprint."));
    const figure=document.createElement("img");figure.alt="Original drone image and two orthomosaics with forced model correspondences and response maps for grid point 06";figure.loading="lazy";
    pilot.addEventListener("toggle",()=>{if(pilot.open&&!figure.src)figure.src=scene.modelPilot["diagnostic-grid-06.jpg"];});
    panel.append(figure);
    for(const [file,label] of [["diagnostic-grid-06.jpg","Open diagnostic at full size"],["contact.jpg","Unmarked inputs"],["cohort.json","Frozen cohort"],["matching.json","Matcher outputs"],["features.json","Feature outputs"]])
      appendLink(panel,label,scene.modelPilot[file]);
  }
  const show=(name,on)=>{root.querySelector(`[data-for="${name}"]`).hidden=!on;};
  const epochs=scene.epochs, grid=scene.temporalGrid, frames=scene.rawFrames;
  const released=epochs.reduce((n,e)=>n+e.releasePhotos,0);
  q("inventory").textContent=`1 site · ${new Set(epochs.map(e=>e.date)).size} survey dates · ${frames.length} installed stills of ${fmt(released,0)} released JPEGs`;
  const [west,south,east,north]=grid.bounds;
  q("crop").textContent=`${fmt(east-west)} × ${fmt(north-south)} m`;
  epochs.forEach((e,k)=>{q("epoch").append(opt(k,`${e.date} · ${e.phase}`));});
  Object.entries(layerNames).forEach(([k,v])=>q("layer").append(opt(k,v)));
  scene.changes.forEach((c,k)=>q("change").append(opt(k,`${c.before.slice(5)} → ${c.after.slice(5)}`)));
  q("change").value=String(scene.changes.length-1);
  let timer=0,revision=0,clickId=0,pointRows=null,pointIdx=0,epIdx=-1,chosenPair="2",disposed=false;
  const cache=new Map(),abort=new AbortController();
  const currentPhotos=()=>frames.filter(f=>f.date===epochs[+q("epoch").value].date);
  const stop=()=>{clearInterval(timer);timer=0;q("play").textContent="Play photos";};
  function image(node,url,alt){
    node.hidden=!url;
    if(url){if(node.getAttribute("src")!==url)node.src=url;node.alt=alt;}
    else node.removeAttribute("src");
  }
  for(const k of ["base","overlay"]){q(k).onerror=()=>{if(q(k).getAttribute("src"))q("summary").textContent="Could not load this image. Choose another layer or reload the scene.";};}
  function compareChoices(idx){
    if(epIdx===idx)return;
    q("pair").replaceChildren(opt("none","Single survey"));
    epochs.forEach((e,k)=>{if(k!==idx)q("pair").append(opt(k,e.date));});
    if(chosenPair===String(idx))chosenPair=idx===0?"2":"0";
    q("pair").value=chosenPair;epIdx=idx;
  }
  function divider(){
    const pos=Number(q("swipe").value);q("overlay").style.clipPath=`inset(0 ${100-pos}% 0 0)`;
    q("base").style.clipPath=`inset(0 0 0 ${pos}%)`;q("divider").style.left=`${pos}%`;
  }
  function plotFlight(f){
    const fig=q("flightMap"),svg=fig.querySelector("svg"),b=grid.bounds,centres=frames.map(r=>r.utm),ns="http://www.w3.org/2000/svg";
    const xmin=Math.min(b[0],...centres.map(p=>p[0])),ymin=Math.min(b[1],...centres.map(p=>p[1]));
    const xmax=Math.max(b[2],...centres.map(p=>p[0])),ymax=Math.max(b[3],...centres.map(p=>p[1])),s=Math.min(196/(xmax-xmin),94/(ymax-ymin));
    const X=x=>110+(x-(xmax+xmin)/2)*s,Y=y=>55-(y-(ymax+ymin)/2)*s;
    const shape=(tag,attrs)=>{const n=document.createElementNS(ns,tag);Object.entries(attrs).forEach(([k,v])=>n.setAttribute(k,v));svg.append(n);};
    svg.replaceChildren();shape("rect",{x:X(b[0]),y:Y(b[3]),width:(b[2]-b[0])*s,height:(b[3]-b[1])*s,fill:"none",stroke:"#83dab3"});
    frames.forEach(c=>shape("circle",{cx:X(c.utm[0]),cy:Y(c.utm[1]),r:2,fill:"#b8cadd"}));
    shape("circle",{cx:X(f.utm[0]),cy:Y(f.utm[1]),r:4,fill:"#facc60",stroke:"#17232f"});
    const [x,y]=f.utm,inside=x>=b[0]&&x<=b[2]&&y>=b[1]&&y<=b[3];
    fig.querySelector("figcaption").textContent=`North up · selected GNSS center (gold) ${inside?"inside":"outside"} the registered bridge crop (outline). Other dots are camera centers, not image footprints.`;
  }
  async function inspectPixel(x,y){
    const mode=q("mode").value,layer=q("layer").value,ep=epochs[+q("epoch").value],change=scene.changes[+q("change").value];
    if(mode==="raw"||(mode==="map"&&!Object.hasOwn(units,layer)))return;
    const token=revision,id=++clickId,isChange=mode==="change",col=Math.floor(x*grid.size[0]),row=Math.floor(y*grid.size[1]);
    if(col<0||row<0||col>=grid.size[0]||row>=grid.size[1])return;
    const which=q("pair").value!=="none"&&x*100<+q("swipe").value?epochs[+q("pair").value]:ep;
    const band=isChange?0:["dem","hs","X","Y","Z"].indexOf(layer);
    const start=((row*grid.size[0]+col)*(isChange?1:5)+band)*4;
    q("probe").textContent="Reading selected native-grid value…";
    try{
      const r=await fetch(isChange?change.probe:which.probe,{headers:{Range:`bytes=${start}-${start+3}`},signal:abort.signal});
      if(!r.ok)throw Error(`HTTP ${r.status}`);
      const v=new DataView(await r.arrayBuffer()).getFloat32(r.status===206?0:start,true);
      if(disposed||token!==revision||id!==clickId)return;
      q("probe").textContent=`Cell ${col}, ${row} · E ${fmt(grid.bounds[0]+(col+.5)*grid.gsd_m,3)}, N ${fmt(grid.bounds[3]-(row+.5)*grid.gsd_m,3)} m · ${isChange?"Δ elevation":which.date+" "+layerNames[layer]}: ${Number.isFinite(v)?fmt(v,4)+" "+(isChange?"m":units[layer]):"No data"}`;
    }catch(err){if(!disposed&&token===revision&&id===clickId)q("probe").textContent=`Pixel read unavailable: ${err.message}`;}
  }
  q("stage").onclick=ev=>{const b=q("stage").getBoundingClientRect();inspectPixel((ev.clientX-b.left)/b.width,(ev.clientY-b.top)/b.height);};
  q("stage").onkeydown=ev=>{if(ev.target===q("stage")&&["Enter"," "].includes(ev.key)){ev.preventDefault();inspectPixel(.5,.5);}};
  function swatch(label,color){const s=el("span",label);const i=document.createElement("i");i.style.background=color;s.prepend(i);q("legend").append(s);}
  function ramp(title,colors){const i=document.createElement("i");i.className="z-ramp";i.style.background=`linear-gradient(to right,${colors})`;q("legend").append(i,el("span",title));}
  function pointXY(row){return [(row[0]-grid.bounds[0])/grid.gsd_m,(grid.bounds[3]-row[1])/grid.gsd_m];}
  function drawPoints(){
    const canvas=q("points"),ctx=canvas.getContext("2d");ctx.clearRect(0,0,canvas.width,canvas.height);
    if(!pointRows?.length)return;
    for(const row of pointRows){const [x,y]=pointXY(row);ctx.fillStyle=row[5]<10?"#40e3f2":row[5]<20?"#ffe175":"#fa8385";ctx.fillRect(x-1.1,y-1.1,2.2,2.2);}
    const row=pointRows[pointIdx], [x,y]=pointXY(row);ctx.beginPath();ctx.arc(x,y,6,0,Math.PI*2);ctx.strokeStyle="white";ctx.lineWidth=2;ctx.stroke();
    q("values").textContent=`Tie point ${pointIdx+1}/${pointRows.length} · E ${fmt(row[0])} m, N ${fmt(row[1])} m, Z ${fmt(row[2])} m · σ XYZ ${row.slice(3,6).map(v=>fmt(v)).join(" / ")} mm · covariance XX, XY, XZ, YY, YZ, ZZ (m²): ${row.slice(6).map(v=>v.toExponential(3)).join(", ")}`;
  }
  q("points").onclick=ev=>{
    if(!pointRows)return;
    const r=q("points").getBoundingClientRect(),x=(ev.clientX-r.left)*grid.size[0]/r.width,y=(ev.clientY-r.top)*grid.size[1]/r.height;
    let nearest=Infinity;pointRows.forEach((row,k)=>{const [a,b]=pointXY(row),d=(a-x)**2+(b-y)**2;if(d<nearest){nearest=d;pointIdx=k;}});drawPoints();
  };
  q("points").onkeydown=ev=>{if(!pointRows||!["ArrowLeft","ArrowRight"].includes(ev.key))return;ev.preventDefault();pointIdx=(pointIdx+(ev.key==="ArrowLeft"?-1:1)+pointRows.length)%pointRows.length;drawPoints();};
  async function loadPoints(e,token){
    try{
      if(!cache.has(e.date)){
        const r=await fetch(e.points.url,{signal:abort.signal});if(!r.ok)throw Error("HTTP "+r.status);
        cache.set(e.date,(await r.json()).rows);
      }
      if(token!==revision||disposed)return;pointRows=cache.get(e.date);pointIdx=0;drawPoints();
    }catch(err){if(token===revision&&!disposed)q("values").textContent=`Could not load point sample: ${err.message}`;}
  }
  function redraw(){
    const token=++revision,mode=q("mode").value,idx=+q("epoch").value,e=epochs[idx];
    for(const o of q("layer").options)o.disabled=o.value!=="points"&&!e.images[o.value];
    if(q("layer").selectedOptions[0]?.disabled)q("layer").value="ortho";
    const layer=q("layer").value,raw=mode==="raw",map=mode==="map",change=mode==="change",points=map&&layer==="points";
    const vector={gis:e.mapping,morph:e.morphology,history:e.history}[layer],canPair=map&&!points&&!vector&&layer!=="band4";
    compareChoices(idx);const pair=canPair&&q("pair").value!=="none",other=pair?epochs[+q("pair").value]:null;
    show("epoch",!change);show("layer",map);show("pair",canPair);show("swipe",pair);show("change",change);show("frame",raw);
    q("play").hidden=!raw;q("stage").classList.toggle("z-raw",raw);q("divider").hidden=!pair;q("points").hidden=!points;pointRows=null;
    q("flightMap").hidden=!raw;q("base").style.clipPath=q("overlay").style.clipPath="none";
    q("values").replaceChildren();q("probe").replaceChildren();q("legend").replaceChildren();q("details").replaceChildren();
    const probing=change||(map&&Object.hasOwn(units,layer));
    q("stage").tabIndex=probing?0:-1;
    if(probing){q("probe").textContent="Click the map to read a numeric value, or focus it and press Enter for the center cell.";q("stage").setAttribute("aria-label",q("probe").textContent);}
    else q("stage").removeAttribute("aria-label");
    const details=q("details"),report=e.report;
    if(raw){
      const photos=currentPhotos();q("frame").max=photos.length-1;
      const k=Math.min(+q("frame").value,photos.length-1),f=photos[k],d=f.dji;
      image(q("base"),f.thumbnail,`Native flight photograph ${f.member}`);image(q("overlay"),null);
      q("caption").textContent=`${f.dateTime} · still ${k+1} of ${photos.length} installed for this date (${fmt(e.releasePhotos,0)} archived)`;
      q("summary").textContent=`${f.model} · ${f.width} × ${f.height} · ${f.focal_mm} mm · GNSS ${f.lat.toFixed(6)}°, ${f.lon.toFixed(6)}° · GPS altitude ${fmt(f.gpsAltitudeM)} m. Camera-center position, not image footprint.`;
      q("values").textContent=`Gimbal yaw / pitch / roll ${d.GimbalYawDegree} / ${d.GimbalPitchDegree} / ${d.GimbalRollDegree}° · aircraft ${d.FlightYawDegree} / ${d.FlightPitchDegree} / ${d.FlightRollDegree}° · relative altitude ${d.RelativeAltitude} m. Native DJI telemetry, not optimized poses.`;
      plotFlight(f);swatch("Playback steps through sampled stills, not continuous video or a flight path.","#719ba0");
      details.append(el("p","The local sample takes four consecutive archive entries near the middle of each date’s archive. On 6 August it also includes four earlier photos near the bridge; more than 52 minutes separate the two groups on the camera clock."));
      details.append(el("p",`${e.releasePhotos.toLocaleString()} JPEGs in this day's archive; ${report.sfmPhotos.toLocaleString()} images reported for SfM. EXIF camera clock; timezone not asserted. ${f.member}`));
      appendLink(details,"Original JPEG",f.url);appendLink(details,"Original archive",f.source_url);
    }else if(change){
      const c=scene.changes[+q("change").value];
      image(q("base"),c.url,"Later minus earlier surface elevation, on shared mapped land");image(q("overlay"),null);
      q("caption").textContent=`Δ surface elevation · ${c.after} minus ${c.before}`;
      ramp("−2 m · 0 · +2 m (display clipped)","#843623,#eee9d8,#1b679c");
      q("summary").textContent=`${fmt(c.statistics.valid,0)} shared land cells · median ${fmt(c.statistics.median,3)} m · full range ${fmt(c.statistics.min)} to ${fmt(c.statistics.max)} m. Water, missing data and nonshared land excluded.`;
      q("values").textContent="A difference is not significance or damage. Survey registration error, moving water and bank undercuts can affect interpretation.";
      appendLink(details,"Download signed difference GeoTIFF (m)",c.raster);
    }else{
      image(q("base"),e.images[(vector||points)?"ortho":layer],`${e.date} ${layerNames[layer]}`);
      image(q("overlay"),pair?other.images[layer]:vector?.url,pair?`${other.date} ${layerNames[layer]}`:"Digitized map features");
      if(pair)divider();
      q("caption").textContent=pair?`${layerNames[layer]} · left ${other.date} / right ${e.date}`:`${layerNames[layer]} · ${e.date}`;
      if(layer==="dem")ramp("24 → 35 m · surface elevation","#283669,#2e8e7e,#edcb7d");
      if("XYZ".includes(layer))ramp("0 → 30 mm · coordinate precision","#17324b,#2490a2,#f9d55f");
      if(layer==="hs")ramp("0 → 254 DN · native shaded relief","#000,#fff");
      if(vector)Object.entries(vector.legend).forEach(([name,color])=>swatch(name,color));
      if(layer==="band4")ramp("0 → 255 DN · role not specified","#000,#fff");
      if(points){swatch("σZ < 10 mm","#40e3f2");swatch("10–<20 mm","#ffe175");swatch("≥20 mm","#fa8385");loadPoints(e,token);}
      const s=e.statistics[layer];
      q("summary").textContent=points?`${fmt(e.points.shown,0)} native tie points sampled from ${fmt(e.points.inside,0)} in the crop (${fmt(e.points.sourceRows,0)} in the released file). Click a point for position and covariance.`:
        layer==="history"?"2014 river outline digitized from an older survey vs. the selected 2017 date. These are mapped extents, not a locally installed 2014 orthophoto.":
        layer==="morph"?"Published geomorphological polygons grouped by the source Group attribute. Mapped before and after the flood only.":
        layer==="gis"?"Published river extent, landforms and infrastructure, rasterized on this grid. These are cartographic features, not building damage labels.":
        layer==="band4"?`Fourth native band in the 5 August ortho only. Every valid cell in this crop is ${e.sources.ortho.fourthBand.min} DN; hatched cells have no data. The publisher did not identify a spectral or mask role.`:
        `North up · 192 × 96 m · 0.25 m display pixels · ${grid.crs}. Transparent areas have no data.${s?` ${e.date} range: ${fmt(s.min)}–${fmt(s.max)} ${units[layer]}.`:""}`;
      if(["X","Y","Z"].includes(layer))q("values").textContent="Native 2.5 m cells, shown without smoothing. Precision is an internal SfM estimate, not external accuracy or a DEM change threshold.";
      appendLink(details,"Download elevation, hillshade & XYZ precision GeoTIFF",e.metrics);
      appendLink(details,"Download registered RGB GeoTIFF",e.orthoTif);
      if(layer==="band4")appendLink(details,"Download native fourth-band crop",e.sources.ortho.fourthBand.raster);
      appendLink(details,"Sampled tie points with covariance",e.points.url);
      details.append(el("p",`${e.date}: native ortho ${fmt(e.sources.ortho.nativeGSD*100,2)} cm/px; DEM ${fmt(e.sources.dem.nativeGSD*100,2)} cm/px. ${report.controlCount} controls, ${report.checkpointCount} checkpoints; 3D RMSE ${report.controlRMSEcm} / ${report.checkpointRMSEcm} cm. Tie-point reprojection RMSE: ${report.tieReprojectionRMSEpx} px (paper, Table 1). Control was transferred from a 2014 survey, not independent per-camera truth.`));
    }
    details.append(el("p","One outburst flood; all dates belong to one local-development site. No official train/test split or independent localization benchmark. Working-grid registration is not a guarantee of subpixel physical alignment."));
    details.append(el("p",scene.attribution));
    appendLink(details,"ESSD methods & accuracy","https://essd.copernicus.org/articles/13/5293/2021/");
    appendLink(details,"Photogrammetric / GIS release","https://zenodo.org/records/4498296");
    appendLink(details,"Raw image release","https://zenodo.org/records/4495282");
  }
  for(const k of ["mode","epoch","layer","pair","change"]){q(k).onchange=()=>{stop();if(k==="epoch")q("frame").value=0;if(k==="pair")chosenPair=q("pair").value;redraw();};}
  q("swipe").oninput=divider;q("frame").oninput=()=>{stop();redraw();};
  q("play").onclick=()=>{if(timer){stop();return;}if(+q("frame").value>=currentPhotos().length-1)q("frame").value=0;redraw();q("play").textContent="Pause";
    timer=setInterval(()=>{if(+q("frame").value>=currentPhotos().length-1){stop();return;}q("frame").value=+q("frame").value+1;redraw();},750);};
  if(host.dataset.intent==="change")q("mode").value="change";
  if(host.dataset.intent==="geometry")q("layer").value="points";
  redraw();return ()=>{disposed=true;stop();abort.abort();};
}
