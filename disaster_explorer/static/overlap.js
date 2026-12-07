// Geographic envelopes are deliberately separate from local 3D bounding boxes.
const layers={preMap:'Pre-event map',postMap:'Post-event map',original:'Original observations',geometry:'Geometry',labels:'Labels'};
const colors={xbd:'#c0a6ff',crasar:'#76e6bc',aero:'#f4bc72',zackenberg:'#cee584',noaa:'#87bbff',fdot:'#ffac83',irma:'#f0a6d3',disasterview:'#8bdde5',rescuenet:'#e0b96d',michael:'#82c1ef',a7:'#aba5ed'};
const valid=b=>Array.isArray(b)&&b.length===4&&b.every(Number.isFinite)&&b[0]>=-180&&b[2]<=180&&b[1]>=-90&&b[3]<=90&&b[0]<b[2]&&b[1]<b[3];
const meet=(a,b)=>{const r=[Math.max(a[0],b[0]),Math.max(a[1],b[1]),Math.min(a[2],b[2]),Math.min(a[3],b[3])];return valid(r)?r:null;};
const extent=bs=>bs.reduce((a,b)=>a?[Math.min(a[0],b[0]),Math.min(a[1],b[1]),Math.max(a[2],b[2]),Math.max(a[3],b[3])]:b,null);
const coords=b=>b.map(n=>Number(n.toFixed(6))).join(', ');
const centersOnly=(r,k)=>r.s.layerBoundsKind?.[k]==='camera-centers'||(k==='original'&&r.id==='zackenberg');
function sceneLayers({id,s}){
  if(Array.isArray(s.overlapLayers))return s.overlapLayers.filter(k=>Object.hasOwn(layers,k));
  // Legacy sources: xBD native pre/post pairs, CRASAR derived orthos/DSM, Aero labeled point clouds.
  const mods=(s.modalities||[]).join(' '), keys=[];
  if(id==='xbd'&&/paired satellite/i.test(mods))keys.push('preMap','postMap');
  if(/DSM|DEM|point cloud|mesh/i.test(mods))keys.push('geometry');
  if(/annotations|damage labels|building footprints/i.test(mods)||id==='crasar'&&s.stats?.buildingCount>0)keys.push('labels');
  return keys;
}

export function createOverlap(root,{esc,href,title,datasetName,roleLabel}){
  let rows=[],scope='',absent=[],area='ian',layer='all',selected='',pinned=false,zoom='extent',missingOpen=false;
  const narrow=window.matchMedia('(max-width:560px)');
  const name=r=>`${datasetName(r.id)} · ${title(r.s)}`;
  const selectOptions=(items,value)=>items.map(([v,l])=>`<option value="${esc(v)}"${v===value?' selected':''}>${esc(l)}</option>`).join('');
  const link=r=>`<a href="${href('explorer',r.id,r.s)}">${esc(name(r))} ↗</a>`;
  const modalities=r=>r.kinds.map(k=>layers[k]).join(' · ')||(r.s.modalities||[]).join(' · ')||'Modalities not reported';
  const isIan=r=>/\bian\b/i.test([r.s.event,r.s.title,...(r.s.tags||[])].join(' '));
  function draw(){
    const focus=root.contains(document.activeElement)?document.activeElement.id:'';
    const inArea=r=>area==='ian'?isIan(r):area==='michael'?/\bmichael\b/i.test(`${r.s.event} ${r.s.title}`):r.id==='a7';
    const areaBounds=rows.filter(r=>inArea(r)&&r.bounds);
    const region=area==='all'?rows:rows.filter(r=>inArea(r)||(r.bounds&&areaBounds.some(i=>meet(i.bounds,r.bounds))));
    const filtered=region.filter(r=>layer==='all'||r.kinds.includes(layer));
    const mapped=filtered.filter(r=>r.bounds).map(r=>({...r,box:layer!=='all'&&valid(r.s.layerBounds?.[layer])?r.s.layerBounds[layer]:r.bounds}));
    const missing=rows.filter(r=>!r.bounds&&(layer==='all'||r.kinds.includes(layer)));
    const sel=(pinned&&mapped.find(r=>r.key===selected))||mapped.find(r=>r.id==='crasar'&&isIan(r))||mapped[0];
    if(sel?.key!==selected)zoom='extent';
    selected=sel?.key||'';
    const peers=sel?mapped.filter(r=>r.key!==sel.key).map(r=>({r,c:meet(sel.box,r.box)})).filter(p=>p.c):[];
    const crossLayer=sel?region.filter(r=>r.bounds).map(r=>({r,hits:r.kinds.filter(k=>meet(sel.box,valid(r.s.layerBounds?.[k])?r.s.layerBounds[k]:r.bounds))})).filter(x=>x.hits.length):[];
    const windowBounds=zoom==='scene'&&sel?sel.box:extent(mapped.map(r=>r.box));
    function plot(b){
      if(!b)return '<div class="empty"><strong>No mappable extents in this scope.</strong>Try All eligible scenes or another layer or browse split.</div>';
      const w=narrow.matches?440:720,h=narrow.matches?320:396,left=68,right=w-20,top=25,bottom=h-42;
      const cx=(b[0]+b[2])/2,cy=(b[1]+b[3])/2,cos=Math.max(.001,Math.cos(cy*Math.PI/180));
      const scale=Math.min((right-left)/((b[2]-b[0])*cos),(bottom-top)/(b[3]-b[1]))*.88;
      const x=lon=>(left+right)/2+(lon-cx)*scale*cos,y=lat=>(bottom+top)/2-(lat-cy)*scale;
      const digits=span=>Math.max(0,Math.min(7,2-Math.floor(Math.log10(span))));
      const axis=(min,max,pixels,vertical)=>{
        const span=max-min, raw=span/(vertical?4:5), ten=10**Math.floor(Math.log10(raw)), step=[1,2,5,10].find(n=>n*ten>=raw)*ten;
        const labels=[];
        for(let n=Math.ceil(min/step)*step;n<=max;n+=step){
          if(Math.abs(n)>(vertical?90:180))continue;
          const p=pixels(n),value=`${Number(n.toFixed(digits(span)))}°`;
          labels.push(vertical?`<line x1="${left}" x2="${right}" y1="${p}" y2="${p}"/><text x="${left-6}" y="${p+4}" text-anchor="end">${value}</text>`:`<line y1="${top}" y2="${bottom}" x1="${p}" x2="${p}"/><text x="${p}" y="${bottom+18}" text-anchor="middle">${value}</text>`);
        }
        return labels.join('');
      };
      const rect=(bb,attrs)=>`<rect x="${x(bb[0])}" y="${y(bb[3])}" width="${(bb[2]-bb[0])*scale*cos}" height="${(bb[3]-bb[1])*scale}" ${attrs}/>`;
      const bySize=[...mapped].sort((a,b)=>(b.box[2]-b.box[0])*(b.box[3]-b.box[1])-(a.box[2]-a.box[0])*(a.box[3]-a.box[1]));
      const corners=layer==='original'&&sel.s.layerBoundsKind?.original==='ground-footprints'?(sel.s.originalFootprints||[]):[];
      const outlines=corners.filter(poly=>Array.isArray(poly)&&poly.length>=3&&poly.every(p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite)&&Math.abs(p[0])<=180&&Math.abs(p[1])<=90)).map(poly=>`<polygon class="original-footprint" points="${poly.map(([lon,lat])=>`${x(lon)},${y(lat)}`).join(' ')}"/>`).join('');
      return `<svg id="overlap-plot" viewBox="0 0 ${w} ${h}" role="group" aria-label="WGS84 scene envelopes by longitude and latitude. Use scene selector for small or overlapping extents."><defs><clipPath id="map-clip"><rect x="${left}" y="${top}" width="${right-left}" height="${bottom-top}"/></clipPath><pattern id="map-hatch" width="7" height="7" patternUnits="userSpaceOnUse"><path d="M-1 1l2-2M0 7l7-7M6 8l2-2" stroke="white" stroke-width="1"/></pattern></defs>
      <text x="${left}" y="16">Latitude ↑ N</text><text x="${right}" y="${h-4}" text-anchor="end">Longitude → E</text>
      ${axis(cx-(right-left)/(2*scale*cos),cx+(right-left)/(2*scale*cos),x,false)}${axis(cy-(bottom-top)/(2*scale),cy+(bottom-top)/(2*scale),y,true)}
      <g clip-path="url(#map-clip)">${bySize.map(r=>rect(r.box,`class="extent-hit" data-occ="${esc(r.key)}" style="--series:${colors[r.id]}"`)).join('')}
      ${peers.map(({c})=>rect(c,'class="intersection" fill="url(#map-hatch)"')).join('')}${outlines}${rect(sel.box,'class="selected-extent"')}</g></svg>`;
    }
    root.innerHTML=`<div class="map-toolbar analysis-controls">
      <label>Area<select id="overlap-area">${selectOptions([['ian','Hurricane Ian region'],['michael','Hurricane Michael region'],['a7','A-7 landslide region'],['all','All eligible scenes']],area)}</select></label>
      <label>Evidence layer<select id="overlap-layer">${selectOptions([['all','All modalities'],...Object.entries(layers)],layer)}</select></label>
      <label>Scene<select id="overlap-scene" ${mapped.length?'':'disabled'}>${selectOptions(mapped.length?mapped.map(r=>[r.key,`${name(r)} · ${roleLabel(r.s)}`]):[['','None in scope']],selected)}</select></label>
      <label>Zoom<select id="overlap-zoom"${sel?'':' disabled'}>${selectOptions([['extent','Fit visible extents'],['scene','Fit selected scene']],zoom)}</select></label></div>
      <p class="note">${esc(scope)} · ${mapped.length} mapped ${mapped.length===1?'scene':'scenes'} in this view. ${area==='ian'?'Includes Ian records and records intersecting an eligible Ian scene envelope.':''}</p>
      ${absent.length?`<p class="note">Inventory unavailable or pending: ${esc(absent.join(', '))}.</p>`:''}
      <div class="map-layout"><div class="map-frame">${plot(windowBounds)}
      <div class="map-key">${[...new Set(mapped.map(r=>r.id))].map(id=>`<span style="--series:${colors[id]}"><i></i>${esc(datasetName(id))}</span>`).join('')}<span>Dashed: selection</span><span>Hatching: shared extent</span>${layer==='original'&&sel?.s.originalFootprints?.length?'<span>White outlines: original image ground corners</span>':''}</div></div>
      <div id="overlap-details" class="map-info">${sel?`<div class="overline">Selected extent · ${esc(roleLabel(sel.s))}</div><h2>${esc(title(sel.s))}</h2><p>${esc(datasetName(sel.id))} · ${esc((sel.s.modalities||[]).join(' · ')||modalities(sel))}</p>${centersOnly(sel,layer)?'<p><strong>Camera-center envelope, not image footprints.</strong> The rectangle encloses EXIF GPS locations; it does not describe what each camera saw.</p>':''}<p><code>${esc(coords(sel.box))}</code><br>West, south, east, north · degrees</p><a class="shell-btn" href="${href('explorer',sel.id,sel.s)}">Open scene viewer ↗</a>
      <h3>Intersecting scenes (${peers.length})</h3>${peers.length?`<ul>${peers.map(({r,c})=>`<li>${link(r)}<small>${esc(modalities(r))}<br>Intersection: ${esc(coords(c))}</small></li>`).join('')}</ul>`:'<p>No other eligible extent in this view intersects the selection with positive area.</p>'}`:'<h2>No scene selected</h2>'}</div></div>
      <p class="note">WGS84 longitude/latitude, scaled at the view’s center latitude. Rectangles are bounds, not valid-pixel masks or proof of alignment. Layers use their own bounds when supplied, otherwise the scene envelope. Coincident rectangles can be selected from the scene menu.</p>
      ${sel?`<h2 class="layer-heading">Layers at the selected extent</h2><p class="note">Includes other modalities even when the map shows just one layer. “Extent” uses the layer’s own bounds; “Scene” uses its scene envelope as a proxy. A dash means no documented overlap for that layer.</p>
      <div class="table-wrap" tabindex="0" role="region" aria-label="Scene and layer extents at selection"><table class="shell-table"><thead><tr><th scope="col">Inspect source</th>${Object.values(layers).map(l=>`<th scope="col">${esc(l)}</th>`).join('')}</tr></thead><tbody>${crossLayer.map(({r,hits})=>`<tr><th scope="row">${link(r)}</th>${Object.keys(layers).map(k=>`<td>${hits.includes(k)?centersOnly(r,k)?'Camera-center envelope (not image footprints)':valid(r.s.layerBounds?.[k])?'Extent':'Scene':'—'}</td>`).join('')}</tr>`).join('')||'<tr><td colspan="6">No supported layer metadata at this extent.</td></tr>'}</tbody></table></div>`:''}
      <details id="overlap-unmapped" class="shell-details"${missingOpen?' open':''}><summary>Not mapped · ${missing.length} eligible scenes without WGS84 bounds (all areas)</summary><p class="note">Missing coordinates, center points and reconstruction-local bounds do not define geographic footprints.</p>${missing.length?`<ul>${missing.map(r=>`<li>${link(r)} · ${esc(roleLabel(r.s))}</li>`).join('')}</ul>`:''}</details>`;
    if(focus)root.querySelector(`#${CSS.escape(focus)}`)?.focus({preventScroll:true});
  }
  root.addEventListener('change',e=>{
    if(e.target.id==='overlap-area'){area=e.target.value;zoom='extent';}
    else if(e.target.id==='overlap-layer'){layer=e.target.value;zoom='extent';}
    else if(e.target.id==='overlap-scene'){selected=e.target.value;pinned=true;}
    else if(e.target.id==='overlap-zoom')zoom=e.target.value;else return;
    draw();
  });
  root.addEventListener('click',e=>{const rect=e.target.closest('[data-occ]');if(rect){selected=rect.dataset.occ;pinned=true;draw();}});
  root.addEventListener('toggle',e=>{if(e.target.id==='overlap-unmapped'&&e.target.isConnected)missingOpen=e.target.open;},true);
  narrow.addEventListener('change',()=>{if(root.offsetWidth)draw();});
  return (records,split,unavailable)=>{
    rows=records.map(r=>({...r,key:JSON.stringify([r.id,r.s.id]),bounds:[r.s.geoBounds,r.s.bounds].find(valid)||null,kinds:sceneLayers(r)}));
    scope=split;absent=unavailable;draw();
  };
}
