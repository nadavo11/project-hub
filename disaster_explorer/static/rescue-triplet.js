// A camera-center marker locates a capture, not pixels from its segmentation mask.
export function linkTriplet(host, scene, figure, selector) {
  if (!scene.mapIndex) return;
  const wrap = document.createElement('div');
  wrap.className = 'rescue-triplet';
  figure.before(wrap);
  wrap.append(figure);
  const maps = document.createElement('div');
  maps.className = 'rescue-maps';
  wrap.append(maps);
  const note = document.createElement('p');
  note.className = 'note';
  maps.append(note);
  note.textContent = 'Loading the two map dates…';
  const zoom = document.createElement('select'), zoomLabel=document.createElement('label');
  for (const n of [1,2,4]) zoom.add(new Option(`${n}×`,String(n)));
  zoomLabel.append('Both maps · display zoom ',zoom);maps.append(zoomLabel);
  let index;
  const pins = [];
  function mark() {
    if (!index) return;
    const id = scene.frames[Number(selector.value)].id;
    const xy = index.cameras[id];
    for (const pin of pins) {
      pin.hidden = !xy;
      if (xy) {
        pin.style.left = `${100 * xy[0]}%`;
        pin.style.top = `${100 * xy[1]}%`;
        pin.title = `GPS position of camera ${id}`;
      }
      const image=pin.previousElementSibling;
      image.style.transformOrigin=xy?`${100*xy[0]}% ${100*xy[1]}%`:'center';
      image.style.transform=`scale(${xy?zoom.value:1})`;

    }
    note.textContent = xy ? `Camera ${id} · crosshairs show its EXIF location on both maps, not a registered image footprint. Masks stay in the drone image.`
      : `Camera ${id} · no verified map position.`;
  }
  selector.addEventListener('change', mark);
  zoom.onchange=mark;
  fetch(scene.mapIndex).then(r => {
    if (!r.ok) throw Error(`HTTP ${r.status}`);
    return r.json();
  }).then(doc => {
    if (!host.isConnected) return;
    index = doc;
    for (const layer of doc.layers) {
      const fig = document.createElement('figure'), view = document.createElement('div');
      const image = new Image(), pin = document.createElement('span');
      const label = document.createElement('figcaption'), source = document.createElement('a');
      image.src = layer.url; image.alt = `${layer.sensor} orthophoto · ${layer.date}`;
      pin.className = 'rescue-pin'; pins.push(pin);
      view.append(image, pin); fig.append(view, label);
      source.href = layer.geotiff; source.textContent = `${layer.date} · ${layer.sensor} ↗`;
      label.append(source); maps.insertBefore(fig, note);
    }
    mark();
  }).catch(() => {note.textContent = 'Map evidence unavailable. No camera registration is shown.';});
}

export function linkAgreement(host, scene){
  if(!scene.agreement)return;
  for(const [id,url] of [['10778',scene.agreement],['10780',scene.damageAgreement]]){
    if(url)agreementPanel(host,id,url);
  }
}

function agreementPanel(host,id,url){
  const panel=document.createElement('details');
  panel.className='shell-details';panel.innerHTML=`<summary>Temporal agreement pilot · fixed query ${id}</summary>
    <p class="note">For each fixed query pixel, compare where the same method placed it on the pre- and post-hurricane maps. Smaller displacement means the method agreed with itself, not that it found the right landmark. The native mask supplies the label at the query pixel.</p>
    <p class="note" data-sample></p><div class="table-wrap"><table class="shell-table"><thead><tr><th>Query anchor</th><th>Native class</th><th>RoMaV2 displacement</th><th>DINOv2 displacement</th></tr></thead><tbody></tbody></table></div>`;
  host.append(panel);
  panel.addEventListener('toggle',async()=>{
    if(!panel.open||panel.dataset.loaded)return;
    panel.dataset.loaded='1';
    const note=panel.querySelector('[data-sample]');
    try {
      const r=await fetch(url);if(!r.ok)throw Error();
      const doc=await r.json();
      if(doc.sourceFrame!==id)throw Error();
      for(const row of doc.rows){
        const tr=panel.querySelector('tbody').insertRow();
        const value=k=>row[k].displacementM==null?'No in-view pair':`${row[k].displacementM.toFixed(2)} m`;
        for(const v of [row.anchor,row.label,value('roma-v2'),value('dinov2')])tr.insertCell().textContent=v;
      }
      const intact=doc.rows.filter(r=>r.classId===2).length,damaged=doc.rows.filter(r=>r.classId>=3&&r.classId<=5).length;
      note.textContent=`One frame, ${doc.rows.length} grid anchors (${intact} on undamaged buildings, ${damaged} on damaged buildings). These correlated pixels do not establish a damage-class effect.`;
      const a=document.createElement('a');a.href=url;a.textContent=' Download native endpoints & mask provenance ↗';note.append(a);
    }catch{note.textContent='Saved agreement results unavailable.';delete panel.dataset.loaded;}
  });
}
