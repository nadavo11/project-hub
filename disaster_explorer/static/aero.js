// Disjoint LOD chunks: XYZ:f32le, RGB:u8, class:u8, native unit normal:i8×3, valid:u8.
const names = ["Background","Building-Damage","Building-No-Damage","Road","Tree"];
const colors = ["#000000","#e6194b","#46f0f0","#ffff19","#008000"];
const dot = (a,b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const minus = (a,b) => a.map((n,i)=>n-b[i]);
const cross = (a,b) => [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const add = (a,b,k=1) => a.map((n,i)=>n+b[i]*k);
const clamp = (v,a,b) => Math.max(a,Math.min(b,v));
const num = n=>n.toLocaleString();
const fmt = n=>n.toLocaleString(undefined,{maximumFractionDigits:2});
const defaults = ()=>({az:0,el:.91,zoom:1,pan:[0,0,0],first:false});
function axes(camera,basis){
  const [x,y,z]=basis, a=camera.az,e=camera.el;
  const right=x.map((v,k)=>v*Math.cos(a)+y[k]*Math.sin(a));
  const front=x.map((v,k)=>-v*Math.sin(a)+y[k]*Math.cos(a));
  const up=front.map((v,k)=>v*Math.sin(e)+z[k]*Math.cos(e));
  return [right,up,cross(right,up)];
}
function program(gl){
  const shaders=[
    [gl.VERTEX_SHADER,`attribute vec3 xyz,rgb,normal; attribute float cls,valid;
      uniform vec3 rowX,rowY,rowZ,pan,clipLo,clipHi; uniform float pointSize,mode,shown[5]; varying vec3 col;
      uniform vec3 planeUp;uniform vec2 heightRange;uniform vec3 perspective;
      void main(){vec3 p=xyz-pan;gl_Position=vec4(dot(rowX,p),dot(rowY,p),-dot(rowZ,p),1.);
        if(perspective.x>0.){float d=perspective.x-dot(rowZ,p);gl_Position=vec4(dot(rowX,p),dot(rowY,p),perspective.y*d+perspective.z,d);}
        if(any(lessThan(xyz,clipLo))||any(greaterThan(xyz,clipHi)))gl_Position=vec4(4.,4.,4.,1.);
        bool visible=false;for(int i=0;i<5;i++){if(abs(cls-float(i))<0.1&&shown[i]>0.5)visible=true;}
        if(!visible)gl_Position=vec4(4.,4.,4.,1.);gl_PointSize=pointSize;col=rgb;
        if(mode>.5){col=cls<.5?vec3(0.):cls<1.5?vec3(230.,25.,75.)/255.:cls<2.5?vec3(70.,240.,240.)/255.:cls<3.5?vec3(1.,1.,25./255.):vec3(0.,128./255.,0.);}
        if(mode>1.5){float h=clamp((dot(planeUp,xyz)-heightRange.x)/max(heightRange.y-heightRange.x,.0001),0.,1.);
          col=mix(mix(vec3(.13,.22,.58),vec3(.09,.69,.61),smoothstep(0.,.55,h)),vec3(1.,.82,.29),smoothstep(.45,1.,h));}
        if(mode>2.5){col=valid>.5?normal*.5+.5:vec3(.25);}
      }`],
    [gl.FRAGMENT_SHADER,`precision mediump float;varying vec3 col;void main(){if(distance(gl_PointCoord,vec2(.5))>.5)discard;gl_FragColor=vec4(col,1.);}`]];
  const p=gl.createProgram();
  for(const [type,source] of shaders){
    const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);
    if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));
    gl.attachShader(p,s);gl.deleteShader(s);
  }
  gl.linkProgram(p);
  if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));
  return p;
}

export function mount(host, scene){
  if(!document.querySelector('link[data-aero-style]')){
    const css=document.createElement("link");css.rel="stylesheet";css.href="/aero.css";css.dataset.aeroStyle="";document.head.append(css);
  }
  const root=document.createElement("section");root.className="aero-work";host.replaceChildren(root);
  root.innerHTML=`<header class="aero-bar"><label>View <select data-k="mode"><option value="rgb">RGB texture</option><option value="labels">Semantic labels</option><option value="split">RGB + labels</option><option value="height">Relative height</option><option value="normal">Native normals</option></select></label>
    <label>Camera <select data-k="pose"><option value="orbit">Oblique</option><option value="top">Plan</option><option value="side">Side</option><option value="first">First-person</option><option value="custom" disabled>Custom orbit</option></select></label>
    <button data-k="fit" type="button">Fit scene</button><label data-k="syncLabel" hidden><input data-k="sync" type="checkbox" checked> Link cameras</label></header>
    <div class="aero-stage"><canvas data-k="canvas" tabindex="0" aria-label="3D point cloud: drag to orbit, Shift-drag to pan, scroll to zoom; arrow keys rotate, plus and minus zoom"></canvas><canvas class="aero-overlay" data-k="overlay" aria-hidden="true"></canvas><span class="aero-tag" data-k="left"></span><span class="aero-tag aero-right" data-k="right" hidden>Semantic labels</span><span class="aero-scale" data-k="scale"></span></div>
    <div class="aero-info"><span data-k="state" role="status">Loading point sample…</span> <button type="button" data-k="more" hidden>Load fine detail</button></div>
    <div class="aero-tools"><label>Pick <select data-k="pick"><option value="off">Navigate</option><option value="point">Inspect point</option><option value="region">Box region</option><option value="distance">Distance / height</option><option value="angle">Angle (3 points)</option><option value="area">Polygon area</option></select></label><button type="button" data-k="clear">Clear picks</button><output data-k="measure">Approximate metres · not surveyed</output></div>
    <details><summary>Classes, clipping &amp; viewpoints</summary><div class="aero-adjust"><fieldset data-k="classes"><legend>Packaged sample · class counts</legend></fieldset>
    <fieldset data-k="clip"><legend>Clip box · source axes (approx. m)</legend></fieldset>
    <fieldset><legend>Display &amp; saved cameras</legend><label>Point diameter <input type="range" data-k="size" min="1" max="7" value="2.8" step=".2"></label><div><button type="button" data-k="save">Save viewpoint</button> <select data-k="views" aria-label="Saved viewpoints"></select> <button type="button" data-k="restore">Restore</button> <button type="button" data-k="forget">Remove</button></div><small data-k="saved"></small></fieldset></div></details>
    <details><summary>Source footage &amp; reconstruction evidence</summary><div class="aero-notes">
      <p><strong>Input reported by the authors:</strong> CRASAR captured footage during the Hurricane Ian response; the authors extracted 1920 × 1080 frames. <a href="https://www.nature.com/articles/s41597-026-07341-w/figures/3" target="_blank" rel="noopener noreferrer">See the published frame examples</a>. The figure is not an ordered flight or a verified view of this patch.</p>
      <p><strong>Delivered:</strong> the v9 deposit lists 128 PLYs, three configuration files, one Python script and a class list. The author's <a href="https://www.dropbox.com/scl/fo/591kalyu9x3hea0vxqota/AC6iCldjaaDgy0m4gLALqFs?rlkey=we9vlfigv720laws6a04fybfz&amp;dl=0" target="_blank" rel="noopener noreferrer">Dropbox folders</a> list 128 PLY files only. No original video, frames, solved cameras or georeferenced patch transform was found. A rendered perspective in this viewer is a virtual camera, not a recorded one.</p>
      <label>Inspect a released COLMAP setting <select data-k="setting"><option value="extractor">Feature extraction</option><option value="matcher">Feature matching</option><option value="mapper">Mapping</option></select></label>
      <p data-k="settingText"></p><a data-k="settingLink" target="_blank" rel="noopener noreferrer">Open the pinned configuration</a>
      <p><strong>Historical imagery:</strong> no verified WGS84 footprint connects this patch to a particular historical Florida aerial or post-Ian orthophoto. An event-level match cannot establish geographic overlap.</p>
    </div></details>
    <details><summary>Source, sampling &amp; measurement limits</summary><div class="aero-notes" data-k="notes"></div></details>`;
  const q=k=>root.querySelector(`[data-k="${k}"]`);
  const ac=new AbortController(), on=(el,event,fn,opts={})=>el.addEventListener(event,fn,{signal:ac.signal,...opts});
  function showSetting(){
    const key=q("setting").value;
    q("settingText").textContent={
      extractor:"ImageReader.camera_model = RADIAL; SiftExtraction.max_num_features = 40000. These select a lens family and feature cap, not calibrated focal length or distortion coefficients.",
      matcher:"SiftMatching.max_num_matches = 40000. This is a cap, not a file of image pairs, feature coordinates or confirmed matches.",
      mapper:"Mapper.max_focal_length_ratio = 10; max_extra_param = 100000. These are solver constraints, not camera matrices, a trajectory or control points."
    }[key];
    q("settingLink").href=`https://github.com/BinaLab/3DAeroRelief/blob/39c6709daa2e72a03b0a2221bc169131bc5213c7/ColmapConfig/${key}.ini`;
  }
  on(q("setting"),"change",showSetting);showSetting();
  const canvas=q("canvas"), overlay=q("overlay"), ctx=overlay.getContext("2d"), gl=canvas.getContext("webgl",{alpha:false,antialias:false,depth:true});
  let raf=0,dead=false,observer=null,prog=null,buffer=null, chunks=[],loaded=0,busy=false,level=0,loadError=false;
  const cleanup=()=>{dead=true;ac.abort();observer?.disconnect();cancelAnimationFrame(raf);if(gl){if(buffer)gl.deleteBuffer(buffer);if(prog)gl.deleteProgram(prog);gl.getExtension("WEBGL_lose_context")?.loseContext();}chunks=[];root.remove();};
  if(!scene?.levels?.length || !gl){
    q("state").textContent=gl?"No local point chunks for this patch.":"Interactive geometry requires WebGL. The image is the real sampled RGB preview.";
    if(scene?.thumbnail){const img=new Image();img.src=scene.thumbnail;img.alt="RGB preview of the selected point cloud";root.querySelector(".aero-stage").replaceChildren(img);}
    root.querySelectorAll('button,input,select:not([data-k="setting"])').forEach(e=>e.disabled=true);return cleanup;
  }
  try{prog=program(gl);}catch(e){q("state").textContent=`Could not initialize WebGL: ${e.message}`;return cleanup;}
  gl.useProgram(prog);gl.enable(gl.DEPTH_TEST);
  const uniforms=Object.fromEntries(["rowX","rowY","rowZ","pan","clipLo","clipHi","pointSize","shown","mode","planeUp","heightRange","perspective"].map(k=>[k,gl.getUniformLocation(prog,k==="shown"?"shown[0]":k)]));
  buffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
  const capacity=scene.levels.at(-1).total;
  if(!Number.isSafeInteger(capacity)||capacity<=0||capacity>320000){q("state").textContent="Unsupported point budget.";return cleanup;}
  const stride=scene.recordBytes;
  if(stride!==20){q("state").textContent="Incompatible point package; rebuild with the current adapter.";return cleanup;}
  gl.bufferData(gl.ARRAY_BUFFER,capacity*stride,gl.STATIC_DRAW);
  for(const [key,n,type,norm,off] of [["xyz",3,gl.FLOAT,false,0],["rgb",3,gl.UNSIGNED_BYTE,true,12],["cls",1,gl.UNSIGNED_BYTE,false,15],["normal",3,gl.BYTE,true,16],["valid",1,gl.UNSIGNED_BYTE,false,19]]){
    const loc=gl.getAttribLocation(prog,key);gl.enableVertexAttribArray(loc);gl.vertexAttribPointer(loc,n,type,norm,stride,off);
  }
  const basis=scene.displayBasis, origin=scene.origin, bounds=scene.bounds.map(x=>minus(x,origin)),visible=[1,1,1,1,1], clip=bounds.map(v=>[...v]);
  const span=Math.max(...minus(bounds[1],bounds[0])),depth=Math.hypot(...minus(bounds[1],bounds[0]))*4||1;
  const fitBounds=scene.fitBounds, half=fitBounds?minus(fitBounds[1],fitBounds[0]).map(n=>n/2):[span/2,span/2,span/2];
  const fitCenter=fitBounds?basis.reduce((p,b,i)=>add(p,b,(fitBounds[0][i]+fitBounds[1][i])/2),[0,0,0]):[0,0,0];
  const home=()=>({...defaults(),pan:[...fitCenter]});
  let cameras=[home(),home()],active=0,picks=[],drag=null,box=null;
  const split=()=>q("mode").value==="split";
  const linked=()=>q("sync").checked;
  q("mode").value=host.dataset.section==="comparison"?"split":host.dataset.intent==="change"||host.dataset.intent==="stable"?"labels":"rgb";
  q("mode").querySelector('option[value="normal"]').disabled=!scene.validNormalCount;
  for(let i=0;i<names.length;i++){
    const label=document.createElement("label"), check=document.createElement("input"), swatch=document.createElement("i");
    const bar=document.createElement("meter");bar.min=0;bar.max=capacity;bar.value=scene.sampleClassCounts[i];bar.setAttribute("aria-label",names[i]+" share of point sample");
    check.type="checkbox";check.checked=true;swatch.style.backgroundColor=colors[i];label.append(check,swatch,names[i],bar,num(scene.sampleClassCounts[i]));q("classes").append(label);
    on(check,"change",()=>{visible[i]=+check.checked;region();draw();});
  }
  const controls=[];
  ["X","Y","Z"].forEach((axis,k)=>{
    const pair=document.createElement("div");pair.className="aero-cliprow";
    const out=document.createElement("output");
    const update=()=>out.textContent=`${fmt(clip[0][k]+origin[k])} – ${fmt(clip[1][k]+origin[k])}`;
    pair.append(axis);
    for(const side of [0,1]){
      const v=document.createElement("input");v.type="range";v.min=0;v.max=1000;v.value=side*1000;
      v.setAttribute("aria-label",`${axis} clip ${side?"maximum":"minimum"}`);pair.append(v);controls.push([v,side]);
      on(v,"input",()=>{
        const opposite=controls[k*2+1-side][0];v.value=side?Math.max(+opposite.value,+v.value):Math.min(+opposite.value,+v.value);
        clip[side][k]=bounds[0][k]+v.value/1000*(bounds[1][k]-bounds[0][k]);update();if(box)clear();draw();
      });
    }
    update();pair.append(out);q("clip").append(pair);
  });
  const reset=document.createElement("button");reset.type="button";reset.textContent="Reset clipping";q("clip").append(reset);
  on(reset,"click",()=>controls.forEach(([v,side])=>{v.value=side*1000;v.dispatchEvent(new Event("input"));}));
  const note=document.createElement("p");note.textContent=`${scene.title} · ${num(scene.stats.pointCount)} original RGB vertices. ${num(capacity)} uniform samples without replacement (seed ${scene.sampleSeed}); classes are source annotations, not predictions. ${scene.labelJoin}. RGB and label views show the same samples, not different dates.`;
  const limits=document.createElement("p");limits.textContent="The paper estimates scale from a roughly 3 m single-story house. Source XYZ has no verified geodetic frame. Plan/side and Δheight use a fitted local plane, not gravity or sea level. Polygon area is the magnitude of the vector area of your ordered boundary; use a planar, non-self-intersecting boundary. Picks snap to visible sampled vertices.";
  const derived=document.createElement("p");derived.textContent=`Projected density: ${fmt(scene.stats.pointDensity)} source points/m² across the ${fmt(scene.projectedFootprintM2)} m² convex hull of all source vertices projected onto the fitted plane; holes are included. Height is measured along the least-variance sample axis, relative to its 2nd percentile (not terrain or altitude). Colours saturate at the 98th percentile. Native normals from ${scene.normalSource||"no file"}: ${num(scene.validNormalCount)} valid samples, unit-normalized and quantized for display; RGB encodes source XYZ direction. No class is a building-instance count.`;
  const help=document.createElement("p");help.textContent="Drag to orbit/look · Shift-drag or right-drag to pan · wheel or +/− to zoom/walk · arrow keys rotate. First-person: W/S forward/back, A/D strafe, Q/E descend/ascend. In box mode drag to select projected points through depth.";
  q("notes").append(note,limits,derived,help);
  for(const [title,url] of [["Release v9",scene.source],["Paper","https://doi.org/10.1038/s41597-026-07341-w"],...(scene.releaseHeaders?[["Release PLY inventory",scene.releaseHeaders]]:[]),...scene.raw.map(x=>[`${x.file} (${x.vertices.toLocaleString()} vertices)`,x.localUrl||x.url])]){
    const a=document.createElement("a");a.textContent=title;a.href=url;a.target="_blank";a.rel="noopener noreferrer";q("notes").append(a);
  }
  function lens(i){
    const c=cameras[i],axis=axes(c,basis),w=canvas.clientWidth/(split()?2:1),h=canvas.clientHeight;
    const dist=(span||1)*1.25, focal=h/(2*.55);
    const fitWidth=2*half[0], fitHeight=2*(half[1]*Math.sin(.91)+half[2]*Math.cos(.91));
    const pix=c.first?focal/dist:.91*Math.min(w/(fitWidth||1),h/(fitHeight||1))*c.zoom;
    return {c,axis,w,h,pix,left:i*w,dist,focal};
  }
  function project(v,l){
    const p=minus(v,l.c.pan);
    const z=dot(p,l.axis[2]), s=l.c.first?l.focal/(l.dist-z):l.pix;
    return [l.left+l.w/2+dot(p,l.axis[0])*s,l.h/2-dot(p,l.axis[1])*s,z];
  }
  function draw(){if(!raf&&!dead)raf=requestAnimationFrame(render);}
  function render(){
    raf=0;const w=canvas.clientWidth,h=canvas.clientHeight;if(w<2||h<2)return;
    const dpr=Math.min(2,window.devicePixelRatio||1);
    if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){
      canvas.width=overlay.width=Math.round(w*dpr);canvas.height=overlay.height=Math.round(h*dpr);
    }
    ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);
    gl.clearColor(.062,.09,.118,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    gl.uniform3fv(uniforms.clipLo,clip[0]);gl.uniform3fv(uniforms.clipHi,clip[1]);gl.uniform1fv(uniforms.shown,visible);
    gl.uniform1f(uniforms.pointSize,+q("size").value*dpr);q("right").hidden=q("syncLabel").hidden=!split();
    const mode=q("mode").value;
    q("left").textContent=mode==="height"?`Relative height · 0 – ${fmt(scene.heightLimits[1]-scene.heightLimits[0])} m`:mode==="normal"?"Native normals · XYZ → RGB":mode==="labels"?"Semantic labels":"RGB texture";
    q("left").classList.toggle("aero-height",mode==="height");
    gl.uniform3fv(uniforms.planeUp,basis[2]);gl.uniform2fv(uniforms.heightRange,scene.heightLimits);
    for(let i=0;i<(split()?2:1);i++){
      const l=lens(i);gl.viewport(Math.round(l.left*dpr),0,Math.round(l.w*dpr),canvas.height);
      gl.uniform3fv(uniforms.pan,l.c.pan);
      const scale=l.c.first?l.focal:l.pix;
      gl.uniform3fv(uniforms.rowX,l.axis[0].map(v=>v*scale*2/l.w));
      gl.uniform3fv(uniforms.rowY,l.axis[1].map(v=>v*scale*2/l.h));
      gl.uniform3fv(uniforms.rowZ,l.c.first?l.axis[2]:l.axis[2].map(v=>v/depth));
      const far=100*depth,near=.002*span;
      gl.uniform3fv(uniforms.perspective,l.c.first?[l.dist,(far+near)/(far-near),-2*far*near/(far-near)]:[0,0,0]);
      gl.uniform1f(uniforms.mode,mode==="height"?2:mode==="normal"?3:i===1||mode==="labels"?1:0);
      gl.drawArrays(gl.POINTS,0,loaded);
      ctx.save();ctx.beginPath();ctx.rect(l.left,0,l.w,h);ctx.clip();
      const dots=picks.map(p=>project(p.xyz,l)).filter(p=>!l.c.first||p[2]<l.dist-near);
      ctx.strokeStyle="#ffffff";ctx.lineWidth=2;ctx.beginPath();
      dots.forEach(([x,y],j)=>j?ctx.lineTo(x,y):ctx.moveTo(x,y));if(q("pick").value==="area"&&dots.length>=3)ctx.closePath();ctx.stroke();
      dots.forEach(([x,y],j)=>{ctx.beginPath();ctx.arc(x,y,5,0,2*Math.PI);ctx.fillStyle="#e99237";ctx.fill();ctx.stroke();ctx.font="bold 13px system-ui";ctx.fillStyle="#fff";ctx.fillText(String(j+1),x+7,y-6);});ctx.restore();
      if(box&&box.i===i){ctx.save();ctx.fillStyle="#76e6bc25";ctx.strokeStyle="#76e6bc";ctx.setLineDash([4,3]);ctx.fillRect(box.x,box.y,box.x2-box.x,box.y2-box.y);ctx.strokeRect(box.x,box.y,box.x2-box.x,box.y2-box.y);ctx.restore();}
      if(i===0){q("scale").hidden=l.c.first;const raw=Math.min(86,l.w*.3)/l.pix,pow=10**Math.floor(Math.log10(raw)),m=([5,2,1].find(n=>n*pow<=raw)||1)*pow;
        q("scale").textContent=`≈ ${fmt(m)} m`;q("scale").style.width=`${m*l.pix}px`;}
      if(i){ctx.strokeStyle="#b1c4bf";ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(l.left,0);ctx.lineTo(l.left,h);ctx.stroke();}
    }
  }
  function updateCamera(i,fn){
    const c=cameras[i];fn(c);if(linked())cameras[1-i]={...c,pan:[...c.pan]};if(box){box=null;measure();}draw();
  }
  const setPose=()=>updateCamera(active,c=>{const pose=q("pose").value;c.first=pose==="first";c.az=0;c.el=pose==="top"?Math.PI/2:pose==="side"?0:.91;});
  function look(c,dx,dy){
    const old=axes(c,basis)[2];c.az+=dx;c.el=clamp(c.el+dy,-Math.PI/2,Math.PI/2);
    if(c.first)c.pan=add(c.pan,minus(old,axes(c,basis)[2]),span*1.25);else q("pose").value="custom";
  }
  const saveKey=`aero-views-v2:${scene.id}`;
  function readViews(){try{const v=JSON.parse(localStorage.getItem(saveKey));return Array.isArray(v)?v:[];}catch{return [];}}
  function viewList(){
    const v=readViews();q("views").replaceChildren(...(v.length?v.map((s,i)=>new Option(`${i+1} · ${s.title}`,String(i))):[new Option("None saved","")]));
    q("views").value=v.length?String(v.length-1):"";q("views").disabled=q("forget").disabled=q("restore").disabled=!v.length;
  }
  function store(v){try{localStorage.setItem(saveKey,JSON.stringify(v));viewList();return true;}catch{q("saved").textContent="Browser storage unavailable.";return false;}}
  viewList();
  on(q("save"),"click",()=>{const v=readViews();if(v.length>=12){q("saved").textContent="12 saved views for this patch. Remove one to save another.";return;}
    const title=q("pose").selectedOptions[0]?.textContent||"Custom";
    if(store([...v,{cameras,mode:q("mode").value,sync:linked(),pose:q("pose").value,title}]))q("saved").textContent="Saved for this patch in this browser.";});
  on(q("forget"),"click",()=>{const v=readViews();v.splice(+q("views").value,1);if(store(v))q("saved").textContent="View removed.";});
  on(q("restore"),"click",()=>{const s=readViews()[+q("views").value];if(s?.cameras?.length!==2||!s.cameras.every(c=>c.pan?.length===3&&[...c.pan,c.az,c.el,c.zoom].every(Number.isFinite)))return;
    cameras=s.cameras;active=0;q("mode").value=s.mode;q("pose").value=s.pose;q("sync").checked=s.sync;box=null;draw();});
  on(q("pose"),"change",setPose);
  on(q("fit"),"click",()=>{cameras=[home(),home()];q("pose").value="orbit";clear();});
  on(q("mode"),"change",()=>{active=0;if(box)clear();draw();});on(q("sync"),"change",()=>updateCamera(active,()=>{}));
  on(q("size"),"input",draw);
  function measure(){
    const mode=q("pick").value,pts=picks.map(p=>p.xyz),o=q("measure");
    if(!pts.length){o.textContent=mode==="off"?"Approximate metres · not surveyed":mode==="region"?"Drag a box to count loaded points through depth.":`Click ${mode==="point"?"a visible point":mode==="area"?"boundary vertices in order":mode==="distance"?"two endpoints":"three vertices; second is the apex"}.`;return;}
    if(mode==="point"){
      const p=picks[0];o.textContent=`${names[p.cls]} · XYZ ${add(p.xyz,origin).map(fmt).join(", ")} m · RGB ${p.rgb.join(", ")}`;
    }else if(mode==="distance"&&pts.length===2){
      const d=minus(pts[1],pts[0]);o.textContent=`≈ ${fmt(Math.hypot(...d))} m distance · Δheight ${fmt(dot(d,basis[2]))} m (local plane)`;
    }else if(mode==="angle"&&pts.length===3){
      const a=minus(pts[0],pts[1]),b=minus(pts[2],pts[1]),den=Math.hypot(...a)*Math.hypot(...b);
      o.textContent=den?`≈ ${fmt(Math.acos(clamp(dot(a,b)/den,-1,1))*180/Math.PI)}° at point 2`:"Coincident vertices; angle undefined";
    }else if(mode==="area"&&pts.length>=3){
      let v=[0,0,0];pts.forEach((p,i)=>v=add(v,cross(p,pts[(i+1)%pts.length])));o.textContent=`≈ ${fmt(Math.hypot(...v)/2)} m² vector area · ${pts.length} vertices`;
    }else{o.textContent=`${pts.length} picked · click next vertex`;}
  }
  function pick(x,y,i){
    const mode=q("pick").value;
    if(mode==="off")return;
    const l=lens(i),a=l.axis,pan=l.c.pan,mx=(x-l.left-l.w/2)/l.pix+dot(pan,a[0]),my=(l.h/2-y)/l.pix+dot(pan,a[1]);
    const core=(+q("size").value/2)**2;let candidate=null,best=81,front=-Infinity;
    for(const b of chunks){
      for(let k=0;k<b.bytes.length;k+=stride){
        const cls=b.bytes[k+15];if(!visible[cls])continue;
        const j=k/4,px=b.float[j],py=b.float[j+1],pz=b.float[j+2];
        if(px<clip[0][0]||px>clip[1][0]||py<clip[0][1]||py>clip[1][1]||pz<clip[0][2]||pz>clip[1][2])continue;
        let dx=(px*a[0][0]+py*a[0][1]+pz*a[0][2]-mx)*l.pix,dy=(px*a[1][0]+py*a[1][1]+pz*a[1][2]-my)*l.pix;
        if(l.c.first){const pp=project([px,py,pz],l);if(pp[2]>=l.dist-.002*span||l.dist-pp[2]>100*depth)continue;dx=pp[0]-x;dy=pp[1]-y;}
        const ds=dx*dx+dy*dy;if(ds>81)continue;
        const z=px*a[2][0]+py*a[2][1]+pz*a[2][2];
        if(best<=core?(ds>core||z<=front):ds>=best)continue;
        best=ds;front=z;candidate={xyz:[px,py,pz],cls,rgb:Array.from(b.bytes.subarray(k+12,k+15))};
      }
    }
    if(!candidate){q("measure").textContent="No visible vertex nearby. Zoom in or load fine detail.";return;}
    if(picks.length>=({point:1,distance:2,angle:3,area:128}[mode]))picks=[];
    picks.push(candidate);measure();draw();
  }
  function region(){
    if(!box)return;
    const l=lens(box.i), counts=names.map(()=>0), x1=Math.min(box.x,box.x2),x2=Math.max(box.x,box.x2),y1=Math.min(box.y,box.y2),y2=Math.max(box.y,box.y2);
    for(const b of chunks)for(let k=0;k<b.bytes.length;k+=stride){
      const cls=b.bytes[k+15];if(!visible[cls])continue;
      const j=k/4,pt=[b.float[j],b.float[j+1],b.float[j+2]];if(pt.some((v,a)=>v<clip[0][a]||v>clip[1][a]))continue;
      const [x,y,z]=project(pt,l);if(l.c.first&&(l.dist-z<=.002*span||l.dist-z>100*depth))continue;
      if(x>=x1&&x<=x2&&y>=y1&&y<=y2)counts[cls]++;
    }
    q("measure").textContent=`${num(counts.reduce((a,b)=>a+b,0))} loaded points in box (through depth): ${counts.map((n,i)=>`${names[i]} ${num(n)}`).join(" · ")}`;
  }
  function clear(){picks=[];box=null;measure();draw();}
  on(q("pick"),"change",clear);on(q("clear"),"click",clear);
  const relative=e=>{const r=canvas.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top];};
  on(canvas,"pointerdown",e=>{
    if(drag||e.button>2)return;const [x,y]=relative(e);active=split()&&x>=canvas.clientWidth/2?1:0;
    canvas.focus({preventScroll:true});canvas.setPointerCapture(e.pointerId);
    drag={id:e.pointerId,x,y,sx:x,sy:y,move:false,pan:e.shiftKey||e.button!==0};
    if(q("pick").value==="region"&&!drag.pan)box={i:active,x,y,x2:x,y2:y};
  });
  on(canvas,"pointermove",e=>{
    if(!drag||e.pointerId!==drag.id)return;const [x,y]=relative(e),dx=x-drag.x,dy=y-drag.y;
    if(!drag.move&&Math.hypot(x-drag.sx,y-drag.sy)<3)return;
    drag.move=true;const l=lens(active);
    if(box&&q("pick").value==="region"&&!drag.pan){box.x2=clamp(x,l.left,l.left+l.w);box.y2=clamp(y,0,l.h);draw();return;}
    updateCamera(active,c=>{if(drag.pan)c.pan=add(add(c.pan,l.axis[0],-dx/l.pix),l.axis[1],dy/l.pix);
      else look(c,-dx*.008,dy*.008);});
    drag.x=x;drag.y=y;
  });
  on(canvas,"pointerup",e=>{if(drag?.id!==e.pointerId)return;const [x,y]=relative(e);if(q("pick").value==="region")region();else if(!drag.move&&!drag.pan)pick(x,y,active);drag=null;});
  on(canvas,"pointercancel",()=>drag=null);on(canvas,"contextmenu",e=>e.preventDefault());
  function zoom(c,delta){if(c.first)c.pan=add(c.pan,axes(c,basis)[2],-delta*span*.45);else c.zoom=clamp(c.zoom*Math.exp(delta),.15,70);}
  on(canvas,"wheel",e=>{e.preventDefault();active=split()&&relative(e)[0]>=canvas.clientWidth/2?1:0;updateCamera(active,c=>zoom(c,-clamp(e.deltaY,-100,100)*.003));},{passive:false});
  on(canvas,"keydown",e=>{
    const k=e.key.toLowerCase();if(cameras[active].first&&["w","s","a","d","q","e"].includes(k)){
      e.preventDefault();updateCamera(active,c=>{const a=axes(c,basis);c.pan=add(c.pan,["a","d"].includes(k)?a[0]:["q","e"].includes(k)?basis[2]:a[2],(intSign(k))*span*.03);});return;
    }
    if(!["ArrowLeft","ArrowRight","ArrowDown","ArrowUp","+","=","-"].includes(e.key))return;
    e.preventDefault();updateCamera(active,c=>{if(e.key.startsWith("Arrow"))look(c,e.key==="ArrowLeft"?-.1:e.key==="ArrowRight"?.1:0,e.key==="ArrowUp"?.1:e.key==="ArrowDown"?-.1:0);
      else zoom(c,e.key==="-"?-.22:.22);});
  });
  function intSign(k){return ["s","d","e"].includes(k)?1:-1;}
  function status(){
    q("state").textContent=`${num(loaded)} / ${num(scene.stats.pointCount)} source points · ${level===scene.levels.length?"fine":"progressive"} sample · approximate metres`;
    q("more").hidden=level>=scene.levels.length;q("more").disabled=busy;q("more").textContent=loadError?"Retry detail":"Load fine detail";
  }
  async function ingest(end){
    if(busy||dead)return;busy=true;loadError=false;q("more").disabled=true;
    try{
      while(level<Math.min(end,scene.levels.length)){
        const entry=scene.levels[level],r=await fetch(entry.url,{signal:ac.signal});
        if(!r.ok)throw Error(`HTTP ${r.status}`);
        const data=await r.arrayBuffer();if(dead)return;
        if(data.byteLength!==entry.points*stride||loaded+entry.points>capacity)throw Error("unexpected chunk length");
        gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferSubData(gl.ARRAY_BUFFER,loaded*stride,new Uint8Array(data));
        chunks.push({bytes:new Uint8Array(data),float:new Float32Array(data)});loaded+=entry.points;level++;status();region();draw();
      }
    }catch(e){if(!dead){loadError=true;q("state").textContent=`Loaded ${num(loaded)} points; could not read next chunk: ${e.message}`;}}
    finally{busy=false;if(!dead){q("more").hidden=level>=scene.levels.length;q("more").disabled=false;if(loadError)q("more").textContent="Retry detail";}}
  }
  on(q("more"),"click",()=>ingest(level+1));
  on(canvas,"webglcontextlost",e=>{if(!dead){e.preventDefault();q("state").textContent="Graphics context lost. Reopen the scene.";ac.abort();}});
  observer=new ResizeObserver(()=>{if(box)clear();draw();});observer.observe(canvas);draw();ingest(2);return cleanup;
}
