const classes = {
  "no-damage": ["No damage", "#62d7bb"], "minor-damage": ["Minor", "#eac763"],
  "major-damage": ["Major", "#ff954e"], destroyed: ["Destroyed", "#f06888"],
  "un-classified": ["Unclassified", "#aaa6c5"],
};
const modes = {pair:"Side by side", swipe:"Swipe", blink:"Flicker", checker:"Checkerboard",
  blend:"Transparency", diff:"RGB difference", density:"Spatial footprint density"};
const clamp = (v, a, b) => Math.max(a, Math.min(v, b));
function make(tag, text, attrs = {}) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
}
function select(label, choices) {
  const el = make("select", null, {"aria-label": label});
  for (const [value, text] of Object.entries(choices)) el.append(make("option", text, {value}));
  return el;
}
function label(text, input) {
  const l = make("label", text + " "); l.append(input); return l;
}
function range(name, min, max, value, step = 1) {
  return make("input", null, {type:"range", "aria-label":name, min, max, value, step});
}
function details(title) {
  const el = make("details"); el.append(make("summary", title)); return el;
}
function link(text, href) {
  return make("a", text, {href, target:"_blank", rel:"noopener noreferrer"});
}
function panel(epoch) {
  const el = make("figure"), canvas = make("canvas", null, {tabindex:"0", "aria-label":epoch+" imagery; arrow keys pan, plus and minus zoom"}),
    caption = make("figcaption", epoch);
  el.append(canvas, caption); return {el, canvas, caption};
}

export function mount(host, scene) {
  if (!document.querySelector("link[data-xbd]")) {
    document.head.append(make("link", null, {rel:"stylesheet",href:"/xbd.css","data-xbd":""}));
  }
  const root = make("div", null, {class:"xbd-view"}), status = make("p","Loading original satellite pair…",{role:"status"});
  root.append(status); host.replaceChildren(root);
  const ac = new AbortController(); let observer, timer, raf, updateFlicker, active = true;
  const halt = () => {clearInterval(timer); timer = null;};
  const visibility = () => {if (document.hidden && timer) {halt();updateFlicker?.();}};
  document.addEventListener("visibilitychange",visibility);
  async function start() {
    const res = await fetch(scene.detail, {signal:ac.signal});
    if (!res.ok) throw new Error(`Annotations: HTTP ${res.status}`);
    const d = await res.json();
    if (!active) return;
    if (d.id !== scene.id) throw new Error("Annotation ID does not match the selected scene");
    const imgs = {}, shapes = {};
    await Promise.all(["pre","post"].map(async epoch => {
      const im = new Image();
      im.src = d.assets[`images/${d.id}_${epoch}_disaster.png`].url;
      await im.decode();
      if (im.naturalWidth !== 1024 || im.naturalHeight !== 1024) throw new Error("Unexpected image dimensions");
      imgs[epoch] = im;
      shapes[epoch] = Object.entries(d.features[epoch]).map(([uid, f]) => {
        const path = new Path2D(); let left=Infinity, top=Infinity, right=-Infinity, bottom=-Infinity;
        for (const r of f.rings) {
          r.forEach(([x,y],i) => {if(i) path.lineTo(x,y); else path.moveTo(x,y);
            left=Math.min(left,x);right=Math.max(right,x);top=Math.min(top,y);bottom=Math.max(bottom,y);});
          path.closePath();
        }
        return {uid, path, bbox:[left,top,right,bottom], damage:d.features.post[uid]?.damage};
      });
    }));
    if (!active) return;
    const intent = host.dataset.intent;
    let mode = host.dataset.section === "comparison" || intent === "alignment" ? "swipe" : "pair";
    const state = {x:512,y:512,zoom:1,px:512,py:512,uid:null};
    let epoch = "pre", heatmap = null, pointer = null;
    const blendLayer = make("canvas");
    const sideA=panel("Before"), sideB=panel("After"), stage=make("div",null,{class:"xbd-stage"}),
      toolbar=make("div",null,{class:"xbd-toolbar"}), modePick=select("Comparison mode",modes),
      zoomIn=make("button","+",{"aria-label":"Zoom in"}),zoomOut=make("button","−",{"aria-label":"Zoom out"}),
      fit=make("button","Fit"), zoomLabel=make("output","1×"), mix=range("Comparison position or opacity",0,100,50),
      mixLabel=label("",mix), flip=make("button","Switch epoch"), play=make("button","Play 1 s flicker"),
      pairInfo=make("p",null,{class:"xbd-note"});
    stage.append(sideA.el,sideB.el);
    const filter=select("Footprint filter", {all:"All footprints",damaged:"Any damage",...Object.fromEntries(Object.entries(classes).map(([k,v])=>[k,v[0]]))});
    filter.value = intent === "stable" ? "no-damage" : intent === "change" ? "damaged" : "all";
    const overlays=make("input",null,{type:"checkbox",checked:""}), opacity=range("Footprint opacity",0,100,35),
      mask=make("input",null,{type:"checkbox"}), controls=details("Footprints & masking"), row=make("div",null,{class:"xbd-toolbar"}),
      legend=make("div",null,{class:"xbd-legend"});
    row.append(label("Show footprints",overlays),label("Class",filter),label("Fill opacity",opacity),
      label("Occlude damaged buildings",mask));
    for (const [k,[v,color]] of Object.entries(classes)) {
      const b=make("button",`${v} · ${scene.counts[k]}`,{"aria-label":`Filter ${v}`}); b.style.setProperty("--swatch",color);
      b.onclick=()=>{filter.value=filter.value===k?"all":k; overlays.checked=true; filterChange();};
      legend.append(b);
    }
    controls.append(row,make("p","Damage colors refer to post-event human labels. Before outlines use before-event geometry and are linked by release UID. Occlusion covers only labeled damaged footprints; it does not remove their surroundings.",{class:"xbd-note"}));
    const n=scene.stats, count=make("strong",`${n.buildingCount} buildings`), headline=make("div",null,{class:"xbd-headline"});
    headline.append(count,make("span",`${n.damagedCount} labeled damaged · ${n.stableCount} no damage · ${scene.counts["un-classified"]} unclassified`));
    const area=d.coverage, px=area.exclusivePixels, pct=(a,b=area.chipPixels)=>a===0?"0%":100*a/b<.01?"<0.01%":`${(100*a/b).toFixed(2)}%`,
      densityPick=select("Density class",{damaged:"Any damage",noDamage:"No damage"}),
      densityLabel=label("Cell density",densityPick), report=details("How much of the map has building labels?"),
      areaNote=make("p",`Whole chip: ${pct(px.noDamage)} no-damage footprints · ${pct(px.damaged)} damaged footprints · ${pct(px.unlabeled)} outside all building labels (unknown, not stable).`,{class:"xbd-note"});
    densityPick.value=intent==="stable"?"noDamage":"damaged";
    const table=make("table");table.append(make("caption","Post-event pixel-center coverage · whole 1,024 × 1,024 chip"));
    const hr=make("tr");for(const t of ["Exclusive category","Pixels","% of chip"])hr.append(make("th",t,{scope:"col"}));table.append(hr);
    for(const [k,t] of Object.entries({noDamage:"No damage",damaged:"Any damage",unclassified:"Unclassified only",conflict:"Conflicting groups",unlabeled:"Outside footprints"})){
      const tr=make("tr");tr.append(make("th",t,{scope:"row"}),make("td",px[k].toLocaleString()),make("td",pct(px[k])));table.append(tr);
    }
    const densityButton=make("button","Inspect spatial density");
    densityButton.onclick=()=>{modePick.value="density";modePick.onchange();stage.scrollIntoView({block:"nearest"});};
    const reportActions=make("div",null,{class:"xbd-toolbar"});reportActions.append(densityButton);
    report.append(table,make("p",`Per-class union (may overlap): ${Object.entries(classes).map(([k,[v]])=>`${v} ${pct(area.classUnionPixels[k])}`).join(" · ")}.`),
      make("p","Rings use original post-event pixel coordinates. Holes are excluded; nested or overlapping buildings within a group count once. Pixels shared between no damage, any damage and unclassified groups are conflicts, not stable or damaged area. Empty chips have zero labeled coverage. These are footprint areas, not damage probability or proven stable landmarks."),
      reportActions);
    const mag=details("Inspect a building or magnify a region"), magRow=make("div",null,{class:"xbd-toolbar"}),
      pick=select("Building ID",{}), selection=make("p",null,{class:"xbd-note","aria-live":"polite"}),
      loupe=make("div",null,{class:"xbd-loupe"}), crops=[panel("Before · detail"),panel("After · detail")],
      centerOn=make("button","Zoom to region");
    crops.forEach(p=>{p.canvas.removeAttribute("tabindex");p.canvas.setAttribute("aria-label",p.caption.textContent);loupe.append(p.el);});
    magRow.append(label("Building",pick),centerOn); mag.append(magRow,selection,loupe);
    const sources=details("Source imagery, annotations & limitations");
    const credit=make("p",d.credit+" "), urls=make("div",null,{class:"xbd-links"});
    credit.append(link("CC BY-NC-SA 4.0",d.license));
    for(const [rel,a] of Object.entries(d.assets)) urls.append(link(rel.split("/")[1],a.url));
    const md=make("dl");
    for(const e of ["pre","post"]) {
      const m=d.metadata[e];md.append(make("dt",e==="pre"?"Before capture":"After capture"),
        make("dd",`${m.capture_date} · ${m.sensor} · off-nadir ${m.off_nadir_angle ?? "unknown"}° · catalog ${m.catalog_id}`));
    }
    sources.append(credit,link("Original release","https://xview2.org/dataset"),document.createTextNode(" · "),
      link("Paper","https://arxiv.org/abs/1911.09296"),document.createTextNode(" · "),link(`Distribution · ${d.split}`,d.source),
      md,urls,make("p","Original PNGs and annotation JSONs are unchanged. Derived: thumbnails, rounded display outlines, counts and the RGB difference view. Destroyed fraction is destroyed / classified post-event buildings, not area lost. Unclassified is unknown. No damage does not prove pixel stability, map alignment or structural safety. There are no drone queries, camera trajectories or localization ground truth here."));
    toolbar.append(label("View",modePick),zoomOut,zoomLabel,zoomIn,fit,mixLabel,flip,play,densityLabel);
    modePick.value=mode;
    root.replaceChildren(headline,toolbar,stage,pairInfo,legend,areaNote,controls,report,mag,sources);

    const matches = c => filter.value==="all" || (filter.value==="damaged" ? ["minor-damage","major-damage","destroyed"].includes(c) : c===filter.value);
    const emptyFilter=() => !shapes.post.some(s=>matches(s.damage));
    function filterChange() {
      if(state.uid && !matches(d.features.post[state.uid]?.damage)) state.uid=null;
      pick.replaceChildren(make("option","Point / no footprint",{value:""}));
      for(const s of shapes.post.filter(s=>matches(s.damage))) pick.append(make("option",`${classes[s.damage][0]} · ${s.uid}`,{value:s.uid}));
      pick.value=state.uid || "";
      [...legend.children].forEach((b,i)=>b.setAttribute("aria-pressed",String(filter.value===Object.keys(classes)[i])));
      sync();
    }
    function getHeat() {
      if(heatmap) return heatmap;
      const c=make("canvas");c.width=c.height=1024;
      const cx=c.getContext("2d",{willReadFrequently:true});
      cx.drawImage(imgs.pre,0,0);const a=cx.getImageData(0,0,1024,1024);
      cx.drawImage(imgs.post,0,0);const b=cx.getImageData(0,0,1024,1024);
      for(let i=0;i<a.data.length;i+=4) {
        const v=(Math.abs(a.data[i]-b.data[i])+Math.abs(a.data[i+1]-b.data[i+1])+Math.abs(a.data[i+2]-b.data[i+2]))/765;
        a.data[i]=255*Math.min(1,2*v);a.data[i+1]=255*v*v;a.data[i+2]=45*v;
      }
      cx.putImageData(a,0,0);heatmap=c;return c;
    }
    function footprint(cx,e,scale) {
      if(!overlays.checked && !mask.checked) return;
      for(const s of shapes[e]) {
        const damaged=["minor-damage","major-damage","destroyed"].includes(s.damage);
        if(mask.checked && damaged) {cx.fillStyle="#111922";cx.fill(s.path,"evenodd");}
        if(!overlays.checked || !matches(s.damage)) continue;
        const chosen=s.uid===state.uid;
        cx.fillStyle=classes[s.damage]?.[1] || "#c0cbd3";
        if(!(damaged && mask.checked)) {
          cx.globalAlpha=+opacity.value/100;cx.fill(s.path,"evenodd");cx.globalAlpha=1;
        }
        cx.strokeStyle=chosen?"white":cx.fillStyle;cx.lineWidth=(chosen?2.7:1.1)/scale;cx.stroke(s.path);
      }
    }
    function density(cx,scale) {
      const k=densityPick.value==="damaged"?1:0, g=area.cellSize, cols=area.cellsPerSide;
      cx.save();cx.font=`bold ${Math.min(24,12/scale)}px system-ui`;cx.textAlign="center";cx.textBaseline="middle";
      area.cells.forEach((a,i)=>{
        const x=(i%cols)*g,y=Math.floor(i/cols)*g, v=a[k]/(g*g),support=a[0]+a[1]>0;
        if(support){
          // Fixed ramp for the entire collection, independent of the selected chip.
          cx.fillStyle=k?`rgba(255,${Math.round(218-185*v)},70,${.15+.65*v})`:`rgba(65,${Math.round(155+85*v)},198,${.15+.65*v})`;
          cx.fillRect(x,y,g,g);
        } else {
          cx.fillStyle="rgba(12,20,28,.44)";cx.fillRect(x,y,g,g);
          cx.beginPath();cx.moveTo(x,y);cx.lineTo(x+g,y+g);cx.moveTo(x+g,y);cx.lineTo(x,y+g);
          cx.strokeStyle="rgba(220,230,235,.28)";cx.lineWidth=1/scale;cx.stroke();
        }
        cx.strokeStyle="rgba(255,255,255,.58)";cx.lineWidth=.8/scale;cx.strokeRect(x,y,g,g);
        const txt=support?(v===0?"0%":v<.01?"<1%":`${Math.round(100*v)}%`):"—";
        cx.lineWidth=3/scale;cx.strokeStyle="#13222a";cx.strokeText(txt,x+g/2,y+g/2);cx.fillStyle="white";cx.fillText(txt,x+g/2,y+g/2);
      });cx.restore();
    }
    function paint(p,e,crop=false) {
      const c=p.canvas,w=Math.max(1,Math.round(c.getBoundingClientRect().width*(window.devicePixelRatio||1)));
      if(c.width!==w || c.height!==w) c.width=c.height=w;
      const cx=c.getContext("2d"), size=crop?144:1024/state.zoom,
        left=(crop?state.px:state.x)-size/2,top=(crop?state.py:state.y)-size/2,scale=w/size;
      cx.resetTransform();cx.fillStyle="#10171e";cx.fillRect(0,0,w,w);
      cx.setTransform(scale,0,0,scale,-left*scale,-top*scale);
      function draw(ep) {cx.drawImage(imgs[ep],0,0);footprint(cx,ep,scale);}
      if(crop || mode==="pair") draw(e);
      else if(mode==="blink") draw(epoch);
      else if(mode==="diff"){cx.drawImage(getHeat(),0,0);footprint(cx,"post",scale);}
      else if(mode==="density"){draw("post");density(cx,scale);}
      else {
        draw("pre");cx.save();
        if(mode==="swipe" || mode==="checker"){
          cx.beginPath();
          if(mode==="swipe")cx.rect(left,top,size*(+mix.value/100),size);
          else for(let i=0;i<8;i++)for(let j=0;j<8;j++)if((i+j)%2===0)cx.rect(i*128,j*128,128,128);
          cx.clip();draw("post");
        } else {
          // Composite the entire after layer, including occlusion and outlines, at one opacity.
          if(blendLayer.width!==w || blendLayer.height!==w)blendLayer.width=blendLayer.height=w;
          const layer=blendLayer.getContext("2d");layer.resetTransform();layer.clearRect(0,0,w,w);
          layer.setTransform(cx.getTransform());layer.drawImage(imgs.post,0,0);footprint(layer,"post",scale);
          cx.resetTransform();cx.globalAlpha=+mix.value/100;cx.drawImage(blendLayer,0,0);
        }
        cx.restore();
        if(mode==="swipe"){cx.strokeStyle="#fff";cx.lineWidth=2/scale;cx.beginPath();
          const x=left+size*mix.value/100;cx.moveTo(x,top);cx.lineTo(x,top+size);cx.stroke();}
      }
      if(crop || mag.open){
        cx.lineWidth=2/scale;cx.strokeStyle="#fff";cx.beginPath();const r=7/scale;
        cx.moveTo(state.px-r,state.py);cx.lineTo(state.px+r,state.py);cx.moveTo(state.px,state.py-r);cx.lineTo(state.px,state.py+r);cx.stroke();
      }
    }
    function render() {
      if(!active || !root.isConnected)return;
      paint(sideA,"pre");if(mode==="pair")paint(sideB,"post");
      if(mag.open){paint(crops[0],"pre",true);paint(crops[1],"post",true);}
    }
    const schedule=()=>{cancelAnimationFrame(raf);raf=requestAnimationFrame(render);};
    function sync() {
      const pair=mode==="pair", adjustable=["swipe","blend"].includes(mode);
      sideB.el.hidden=!pair;stage.classList.toggle("xbd-single",!pair);
      mixLabel.hidden=!adjustable;if(adjustable) mixLabel.firstChild.textContent=mode==="swipe"?"Divider ":"After opacity ";
      densityLabel.hidden=mode!=="density";
      flip.hidden=play.hidden=mode!=="blink";
      play.textContent=timer?"Pause flicker":"Play 1 s flicker";
      zoomLabel.value=Number(state.zoom.toFixed(2))+"×";
      zoomOut.disabled=state.zoom<=1;zoomIn.disabled=state.zoom>=16;
      sideA.caption.textContent=pair?`Before · ${d.metadata.pre.capture_date.slice(0,10)}${overlays.checked?" · later damage labels":""}`:
        ({swipe:"Swipe · After on left / before on right",blink:epoch==="pre"?"Flicker · Before":"Flicker · After",
          checker:"Checkerboard · alternating 128 px source squares",blend:`Blend · ${mix.value}% after`,
          density:`After · ${densityPick.selectedOptions[0].text} footprint area / 128 × 128 px cell · fixed 0–100% · — no classified support`,
          diff:"Radiometric difference · black = 0, yellow = 255 mean absolute RGB levels"})[mode];
      sideB.caption.textContent=`After · ${d.metadata.post.capture_date.slice(0,10)}`;
      const group=filter.options[filter.selectedIndex].textContent;
      pairInfo.textContent=(mode==="diff"?"Color change is not a damage mask; lighting, viewpoint and registration also contribute. ":"")+
        `${overlays.checked?group+" · post-event labels":"Footprints off"}${overlays.checked && emptyFilter()?" · no matching footprints":""}. Drag to pan when zoomed; click a point to inspect.`;
      const s=state.uid && shapes.post.find(s=>s.uid===state.uid);
      const col=clamp(Math.floor(state.px/area.cellSize),0,area.cellsPerSide-1), row=clamp(Math.floor(state.py/area.cellSize),0,area.cellsPerSide-1),
        cell=area.cells[row*area.cellsPerSide+col], cellArea=area.cellSize**2;
      selection.textContent=`Source pixel (${state.px.toFixed(1)}, ${state.py.toFixed(1)}) · 144 × 144 px crop. `+
        (s?`${classes[s.damage][0]} · ${s.uid} · ${d.features.post[s.uid].rings.reduce((a,r)=>a+r.length-1,0)} post footprint vertices · bounding box [${s.bbox.map(v=>v.toFixed(1)).join(", ")}] px.`:"No building selected.")+
        ` Grid cell (${col+1}, ${row+1}): ${pct(cell[0],cellArea)} no damage · ${pct(cell[1],cellArea)} damaged · ${pct(cellArea-cell[0]-cell[1],cellArea)} unclassified, conflicting or unlabeled area.`;
      schedule();
    }
    function bounds() {
      const half=512/state.zoom;
      state.x=clamp(state.x,half,1024-half);state.y=clamp(state.y,half,1024-half);
    }
    function zoom(z,anchor={x:state.x,y:state.y}) {
      const old=state.zoom;state.zoom=clamp(z,1,16);
      state.x=anchor.x+(state.x-anchor.x)*old/state.zoom;state.y=anchor.y+(state.y-anchor.y)*old/state.zoom;
      bounds();sync();
    }
    function point(c,evt) {
      const b=c.getBoundingClientRect(),u=(evt.clientX-b.left)/b.width,v=(evt.clientY-b.top)/b.height;
      return {x:state.x+(u-.5)*1024/state.zoom,y:state.y+(v-.5)*1024/state.zoom,u};
    }
    const hit=make("canvas").getContext("2d");
    for(const [p,e] of [[sideA,"pre"],[sideB,"post"]]) {
      const c=p.canvas;
      c.onwheel=ev=>{ev.preventDefault();zoom(state.zoom*(ev.deltaY<0?1.25:.8),point(c,ev));};
      c.onpointerdown=ev=>{if(pointer || ev.button!==0)return;
        c.setPointerCapture(ev.pointerId);
        pointer={id:ev.pointerId,u:ev.clientX,v:ev.clientY,x:state.x,y:state.y,drag:false,
          divider:mode==="swipe" && Math.abs(point(c,ev).u-mix.value/100)*c.clientWidth<18};};
      c.onpointermove=ev=>{if(!pointer || pointer.id!==ev.pointerId)return;
        const dx=ev.clientX-pointer.u,dy=ev.clientY-pointer.v;
        if(Math.hypot(dx,dy)>3)pointer.drag=true;
        if(pointer.divider){mix.value=Math.round(clamp(point(c,ev).u*100,0,100));sync();}
        else if(pointer.drag){const k=1024/(state.zoom*c.getBoundingClientRect().width);
          state.x=pointer.x-dx*k;state.y=pointer.y-dy*k;bounds();schedule();}};
      c.onpointercancel=()=>{pointer=null;};
      c.onpointerup=ev=>{
        if(!pointer || pointer.id!==ev.pointerId)return;
        const inspect=!pointer.drag && !pointer.divider;pointer=null;
        if(!inspect)return;
        const {x,y,u}=point(c,ev);
        const source=mode==="pair"?e:mode==="blink"?epoch:mode==="swipe"?(u<mix.value/100?"post":"pre"):
          mode==="checker"?((Math.floor(x/128)+Math.floor(y/128))%2===0?"post":"pre"):"post";
        const s=shapes[source].find(s=>matches(s.damage) && x>=s.bbox[0] && y>=s.bbox[1] && x<=s.bbox[2] && y<=s.bbox[3] && hit.isPointInPath(s.path,x,y,"evenodd"));
        state.px=x;state.py=y;state.uid=s?.uid??null;pick.value=state.uid||"";mag.open=true;sync();};
      c.onkeydown=ev=>{
        const k=100/state.zoom, moves={ArrowLeft:[-k,0],ArrowRight:[k,0],ArrowUp:[0,-k],ArrowDown:[0,k]};
        if(moves[ev.key]){ev.preventDefault();state.x+=moves[ev.key][0];state.y+=moves[ev.key][1];bounds();sync();}
        else if(ev.key==="+" || ev.key==="=")zoom(state.zoom*2);else if(ev.key==="-")zoom(state.zoom/2);
        else if(ev.key==="Enter"){state.uid=null;pick.value="";state.px=state.x;state.py=state.y;mag.open=true;sync();}
      };
    }
    modePick.onchange=()=>{mode=modePick.value;epoch="pre";halt();sync();};
    densityPick.onchange=mix.oninput=opacity.oninput=overlays.onchange=mask.onchange=sync;filter.onchange=filterChange;
    zoomIn.onclick=()=>zoom(state.zoom*2);zoomOut.onclick=()=>zoom(state.zoom/2);
    fit.onclick=()=>zoom(1);flip.onclick=()=>{epoch=epoch==="pre"?"post":"pre";sync();};
    updateFlicker=sync;play.onclick=()=>{if(timer)halt();else timer=setInterval(()=>flip.onclick(),1000);sync();};
    centerOn.onclick=()=>{state.zoom=4;state.x=state.px;state.y=state.py;bounds();sync();};
    pick.onchange=()=>{state.uid=pick.value||null;
      const s=shapes.post.find(s=>s.uid===state.uid);
      if(s){state.px=(s.bbox[0]+s.bbox[2])/2;state.py=(s.bbox[1]+s.bbox[3])/2;}
      sync();};
    mag.ontoggle=schedule;
    observer=new ResizeObserver(schedule);observer.observe(stage);observer.observe(loupe);
    filterChange();
  }
  start().catch(err=>{if(active){status.textContent=`Unable to open this xBD pair: ${err.message}. Check the local release files and reopen the scene.`;root.replaceChildren(status);}});
  return ()=>{active=false;ac.abort();halt();observer?.disconnect();cancelAnimationFrame(raf);
    document.removeEventListener("visibilitychange",visibility);root.remove();};
}
