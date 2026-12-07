// The camera photos have no map-grid transform. They are never in the raster swipe.
export function mount(host, scene) {
  if (!document.querySelector('link[data-florida]')) {
    const css=document.createElement('link');
    css.rel='stylesheet'; css.dataset.florida=''; css.href=new URL('./florida.css',import.meta.url);
    document.head.append(css);
  }
  function add(tag,parent,text,cls) {
    const el=document.createElement(tag);
    if (text!==undefined) el.textContent=text;
    if (cls) el.className=cls;
    parent.append(el); return el;
  }
  const root=add('section',host,undefined,'fl-view'), status=add('p',root,'Loading local imagery…','fl-status');
  status.setAttribute('role','status');
  const abort=new AbortController(), images=new Map();
  let dead=false, observer, raf=0;
  function link(parent,text,href) {
    const a=add('a',parent,text); a.href=href; a.target='_blank'; a.rel='noopener noreferrer'; return a;
  }
  async function start() {
    const response=await fetch(scene.detail,{signal:abort.signal});
    if (!response.ok) throw Error(`Scene unavailable (${response.status})`);
    const {layers,captures,grid,overlap}=await response.json();
    if(dead)return;
    const tools=add('div',root,undefined,'fl-tools');
    function select(label,items) {
      const box=add('label',tools,label), s=add('select',box);
      s.setAttribute('aria-label',label);
      items.forEach(([value,title])=>{add('option',s,title).value=value;}); return s;
    }
    const choices=layers.map((l,i)=>[i,`${l.date} · ${l.sensor}`]);
    const views=[['swipe','Swipe maps'],['map','Single map']];
    if(captures.length)views.push(['photo','Original photos + flight ortho']);
    views.push(['geo','Survey geography']);
    const mode=select('View',views), left=select('Left layer',choices), right=select('Right layer',choices);
    left.value=captures.length?layers.length-2:0; right.value=layers.length-1;
    const rangeBox=add('label',tools,'Swipe boundary'), swipe=add('input',rangeBox);
    swipe.type='range';swipe.min=0;swipe.max=100;swipe.value=50;swipe.setAttribute('aria-label','Swipe boundary');
    captures.sort((a,b)=>a.exif.timestamp.localeCompare(b.exif.timestamp));
    const shot=select('Camera frame',captures.map((c,i)=>[i,`${i+1}/${captures.length} · ${c.exif.timestamp.slice(11)} · ${c.id.split('_')[0]}`]));
    const steps=add('div',tools,undefined,'fl-steps');
    function step(label,delta){
      const b=add('button',steps,label);b.type='button';
      b.onclick=()=>{shot.selectedIndex+=delta;update();};return b;
    }
    const prev=step('Previous frame',-1), next=step('Next frame',1);
    const panels=add('div',root), stage=add('div',panels,undefined,'fl-stage'), canvas=add('canvas',stage);
    const reference=add('figure',panels,undefined,'fl-reference'), refCaption=add('figcaption',reference);
    const refImage=add('img',reference);
    canvas.tabIndex=0;
    canvas.setAttribute('aria-label','Florida evidence canvas. Drag or use arrow keys to pan. Plus/minus zoom; Home fits the view.');
    const nav=add('div',stage,undefined,'fl-nav');
    const foot=add('div',root,undefined,'fl-foot'), measure=add('span',foot), coords=add('span',foot);
    const links=add('div',root,undefined,'fl-links');
    const detail=add('details',root); add('summary',detail,'Acquisition, registration & limitations');
    const info=add('div',detail);
    const ctx=canvas.getContext('2d');
    let mag=1,px=0,py=0,base=1,viewW=0,viewH=0,originX=0,originY=0,drag=null,dividerDrag=false,lastDomain='';
    const swipeEdges=()=>[Math.max(0,originX),Math.min(canvas.clientWidth,originX+viewW*base)];
    const swipeX=()=>{const [lo,hi]=swipeEdges();return lo+(hi-lo)*Number(swipe.value)/100;};
    const currentShot=()=>captures[Number(shot.value)];
    const domain=()=>['map','swipe'].includes(mode.value)?'map':mode.value;
    const queue=()=>{if(!dead&&!raf)raf=requestAnimationFrame(()=>{raf=0;draw();});};
    function image(uri) {
      if(!images.has(uri)) {
        const im=new Image(); images.set(uri,im);
        im.onload=queue;im.onerror=queue;im.src=uri;
      }
      return images.get(uri);
    }
    function note(str,x,y,align='left') {
      ctx.save();ctx.font='600 12px system-ui';ctx.textAlign=align;
      const w=ctx.measureText(str).width, bx=align==='right'?x-w-6:x-6;
      ctx.fillStyle='rgba(16,23,30,.88)';ctx.fillRect(bx,y-15,w+12,21);
      ctx.fillStyle='#e5edef';ctx.fillText(str,x,y);ctx.restore();
    }
    const lon0=scene.longitude, lat0=scene.latitude, cos=Math.cos(lat0*Math.PI/180);
    const local=([lon,lat])=>[(lon-lon0)*111320*cos,-(lat-lat0)*111320];
    const poly=pts=>pts.map(local);
    const crop=poly(grid.groundCorners), uas=poly(overlap.uasCorners);
    const footprints=captures.map(c=>poly(c.groundCorners));
    const cameras=captures.map(c=>local(c.exif.positionLonLat));
    const all=[...crop,...uas,...footprints.flat(),...cameras];
    const extent=[Math.min(...all.map(v=>v[0])),Math.min(...all.map(v=>v[1])),Math.max(...all.map(v=>v[0])),Math.max(...all.map(v=>v[1]))];
    function zoom(f,anchorX=canvas.clientWidth/2,anchorY=canvas.clientHeight/2) {
      const before=mag; mag=Math.max(.65,Math.min(24,mag*f));
      px=(px+canvas.clientWidth/2-anchorX)*(mag/before)-(canvas.clientWidth/2-anchorX);
      py=(py+canvas.clientHeight/2-anchorY)*(mag/before)-(canvas.clientHeight/2-anchorY);
      queue();
    }
    function fit(){mag=1;px=0;py=0;queue();}
    for (const [text,title,fn] of [['−','Zoom out',()=>zoom(.7)],['+','Zoom in',()=>zoom(1.4)],['Fit','Fit evidence',fit]]) {
      const b=add('button',nav,text);b.type='button';b.setAttribute('aria-label',title);b.onclick=fn;
    }
    function draw() {
      if(dead)return;
      const W=canvas.clientWidth,H=canvas.clientHeight,dpr=Math.min(2,devicePixelRatio||1);
      if(!W||!H)return;
      if(canvas.width!==Math.round(W*dpr)||canvas.height!==Math.round(H*dpr)){
        canvas.width=Math.round(W*dpr);canvas.height=Math.round(H*dpr);
      }
      ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,W,H);
      const d=domain(),c=currentShot(), A=layers[Number(left.value)],B=layers[Number(right.value)];
      [viewW,viewH]=d==='geo'?[extent[2]-extent[0],extent[3]-extent[1]]:d==='photo'?c.size:grid.size;
      base=Math.min(W/viewW,H/viewH)*mag*(d==='geo'?.78:1);
      originX=(W-viewW*base)/2+px;originY=(H-viewH*base)/2+py;
      const tx=x=>originX+(x-extent[0])*base, ty=y=>originY+(y-extent[1])*base;
      function overlay(points,color,fill,width=2) {
        ctx.beginPath();points.forEach(([x,y],i)=>i?ctx.lineTo(tx(x),ty(y)):ctx.moveTo(tx(x),ty(y)));ctx.closePath();
        if(fill){ctx.fillStyle=fill;ctx.fill();}ctx.lineWidth=width;ctx.strokeStyle=color;ctx.stroke();
      }
      function paint(uri) {
        const im=image(uri);
        if(im.naturalWidth)ctx.drawImage(im,originX,originY,viewW*base,viewH*base);
        else note(im.complete?'Local image unavailable':'Loading image…',16,H/2);
      }
      if(d==='geo') {
        footprints.forEach((p,i)=>overlay(p,i===Number(shot.value)?'#f4bc72':'#9c927f',null,i===Number(shot.value)?2:1));
        overlay(uas,'#b2a3ff',null);overlay(crop,'#76e6bc','#76e6bc30',3);
        cameras.forEach(([x,y],i)=>{ctx.beginPath();ctx.arc(tx(x),ty(y),3,0,2*Math.PI);ctx.fillStyle=i===Number(shot.value)?'#f4bc72':'#a2b2bd';ctx.fill();});
        note('N ↑',12,24);
        note(captures.length?'Mint: crop   ·   Lilac: UAS extent   ·   Gold: selected camera footprint':'Mint: crop   ·   Lilac: UAS extent',10,H-14);
        measure.textContent='Local east/north approximation · camera points are aircraft positions, not image centers';
      } else if(d==='photo'){
        paint(c.preview);note(`${c.id.split('_')[0]} · oblique`,12,H-14);
        measure.textContent=`${c.size.join(' × ')} source pixels · 2400 px preview · open original for native pixels`;
      } else {
        const split=swipeX();
        if(mode.value==='swipe'){
          paint(B.url);ctx.save();ctx.beginPath();ctx.rect(0,0,split,H);ctx.clip();ctx.clearRect(0,0,W,H);paint(A.url);ctx.restore();
          ctx.strokeStyle='white';ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(split,0);ctx.lineTo(split,H);ctx.stroke();
          if(split>48)note(A.date,12,H-14);
          if(W-split>48)note(B.date,W-12,H-14,'right');
        }else{paint(A.url);note(A.date,12,H-14);}
        measure.textContent=`${grid.crs} · ${grid.gsd_m} m/pixel output · ${(grid.size[0]*grid.gsd_m).toFixed(0)} m across · north up`;
      }
    }
    function update() {
      const d=domain(), isMap=d==='map', c=currentShot(), a=layers[Number(left.value)],b=layers[Number(right.value)];
      if(lastDomain!==d){fit();coords.textContent='';lastDomain=d;}
      left.parentElement.hidden=!isMap; right.parentElement.hidden=mode.value!=='swipe';
      rangeBox.hidden=mode.value!=='swipe';shot.parentElement.hidden=!captures.length||isMap;
      steps.hidden=d!=='photo';prev.disabled=shot.selectedIndex<=0;next.disabled=shot.selectedIndex>=captures.length-1;
      const flight=d==='photo'&&c.source_url.split('/').pop().replace(/_jpgs\.tar$/,'');
      const ortho=flight&&layers.find(l=>l.id===`noaa-${flight}`);
      reference.hidden=!ortho;panels.classList.toggle('fl-pair',Boolean(ortho));
      links.replaceChildren();info.replaceChildren();
      if(d==='photo'){
        const i=shot.selectedIndex;
        const clock=t=>Date.parse(t.slice(0,10).replaceAll(':','-')+'T'+t.slice(11)+'Z');
        const gap=i?`+${(clock(c.exif.timestamp)-clock(captures[i-1].exif.timestamp))/1000} s from previous frame`:'First frame in this selection';
        status.textContent=`${c.exif.timestamp} (EXIF; timezone untagged) · ${gap} · Survey stills, not video`;
        if(ortho){
          refCaption.textContent=`Flight ${flight} · north-up orthophoto`;
          refImage.alt=`${scene.title} · ${ortho.date} NOAA orthophoto crop`;
          if(refImage.getAttribute('src')!==ortho.url)refImage.src=ortho.url;
          link(links,'Open flight orthophoto',ortho.url);
          add('p',info,`${ortho.date} · ${ortho.credit}. ${ortho.date_source}. The map shows a crop within the survey, not a pixel-aligned version of the oblique photograph.`);
        }
        link(links,`Open original JPEG · ${(c.bytes/1e6).toFixed(1)} MB`,c.url);
        link(links,'OSSIM camera model',c.geometry);
        add('p',info,`${c.exif.camera} · EXIF ${c.exif.focalLengthMm} mm, f/${c.exif.fNumber}, ISO ${c.exif.ISO}. Camera position ${c.exif.positionLonLat.map(v=>v.toFixed(6)).join(', ')}°; GPS altitude ${c.exif.gpsAltitudeM.toFixed(1)} m (not AGL).`);
        add('p',info,`Source calibration ${c.calibratedFocalMm} mm focal length · pitch ${c.pixelPitchMm.join(' × ')} mm. Native ω, φ, κ: ${Object.values(c.anglesDeg).map(v=>v.toFixed(3)).join(', ')}°. ${c.nativeModelNote}`);
        add('p',info,`Source ground quadrilateral covers ${(100*c.cropCoverageFraction).toFixed(1)}% of the common grid. This is projected footprint coverage, not a per-pixel correspondence.`);
        add('p',info,`Unmodified TAR member ${c.members.jpg.name}, byte offset ${c.members.jpg.offset}; SHA-256 ${c.sha256}.`);
        link(info,'NOAA flight archive (multi-GB; importer uses ranges)',c.source_url);
      }else if(d==='geo'){
        status.textContent=`${scene.title} · Lee County, Florida · WGS84 survey footprints`;
        add('p',info,`Crop W/S/E/N: ${scene.bounds.map(v=>v.toFixed(6)).join(', ')}°; footprint geometry is not independent surveyed ground truth.`);
        if(c)add('p',info,`Selected original: ${c.id}; nominal ground footprint from UL/UR/LR/LL in the NOAA geometry sidecar. Camera dot from original EXIF.`);
      }else{
        const chosen=mode.value==='swipe'?[a,b]:[a];
        status.textContent=chosen.map(l=>`${l.date} · ${l.sensor}`).join('  ↔  ');
        for(const l of new Set(chosen)){
          link(links,`${l.date} raster`,l.url);
          add('p',info,`${l.date} · ${l.kind} · ${l.credit}. ${l.date_source}. ${l.method}`);
          link(info,`Source ${l.date}`,l.source_url);info.append(' · ');link(info,'Terms',l.terms);
          if(l.provenance){info.append(' · ');link(info,'Catalog record',l.provenance);}
        }
        if(captures.length)add('p',info,'The NOAA crewed map may share its flight with a CRASAR CREWED clip. It is not an independent second acquisition.');
      }
      link(links,'Parent UAS survey',`#explorer/crasar/${overlap.parent}`).target='_self';
      add('p',info,`Jointly valid map/UAS area: ${overlap.jointAreaM2.toLocaleString()} m² · ${overlap.jointPixels.toLocaleString()} of ${overlap.gridPixels.toLocaleString()} grid pixels. Shared grid does not establish landmark-level registration or storm damage.`);
      queue();
    }
    function pointer(e) {
      const rect=canvas.getBoundingClientRect();return [e.clientX-rect.left,e.clientY-rect.top];
    }
    canvas.onpointerdown=e=>{if(!e.isPrimary)return;canvas.focus({preventScroll:true});canvas.setPointerCapture(e.pointerId);drag=pointer(e);
      dividerDrag=mode.value==='swipe'&&Math.abs(drag[0]-swipeX())<=14;};
    canvas.onpointermove=e=>{
      const [x,y]=pointer(e);
      if(drag){
        if(dividerDrag){const [lo,hi]=swipeEdges();if(hi>lo)swipe.value=Math.max(0,Math.min(100,100*(x-lo)/(hi-lo)));}
        else{px+=x-drag[0];py+=y-drag[1];}
        drag=[x,y];queue();
      }
      const u=(x-originX)/base,v=(y-originY)/base,d=domain();
      if(d==='geo')coords.textContent=`${((u+extent[0])/(111320*cos)+lon0).toFixed(5)}, ${(lat0-(v+extent[1])/111320).toFixed(5)}° lon, lat`;
      else if(u<0||v<0||u>=viewW||v>=viewH)coords.textContent='';
      else if(d==='photo')coords.textContent=`Source pixel ${Math.floor(u)}, ${Math.floor(v)}`;
      else coords.textContent=`E ${(grid.bounds[0]+u*grid.gsd_m).toFixed(1)} · N ${(grid.bounds[3]-v*grid.gsd_m).toFixed(1)} m`;
    };
    canvas.onpointerup=canvas.onpointercancel=()=>{drag=null;};
    canvas.addEventListener('wheel',e=>{e.preventDefault();zoom(e.deltaY<0?1.18:.85,...pointer(e));},{passive:false});
    canvas.onkeydown=e=>{
      const dirs={ArrowUp:[0,30],ArrowDown:[0,-30],ArrowLeft:[30,0],ArrowRight:[-30,0]};
      if(dirs[e.key]){e.preventDefault();px+=dirs[e.key][0];py+=dirs[e.key][1];queue();}
      else if(['Home','+','=','-'].includes(e.key)){e.preventDefault();if(e.key==='Home')fit();else zoom(e.key==='-'?.7:1.4);}
    };
    for(const s of [mode,left,right,shot])s.onchange=update;
    swipe.oninput=queue;
    observer=new ResizeObserver(queue);observer.observe(stage);update();
  }
  start().catch(err=>{if(!dead){status.classList.add('fl-warn');status.textContent=`Could not load Florida evidence: ${err.message}`;}});
  return ()=>{dead=true;abort.abort();observer?.disconnect();cancelAnimationFrame(raf);
    for(const im of images.values()){im.onload=null;im.onerror=null;if(!im.complete)im.removeAttribute('src');}
    images.clear();root.remove();};
}
