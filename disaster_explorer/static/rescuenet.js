import {linkAgreement,linkTriplet} from './rescue-triplet.js';
import {mountSfm} from './rescue-sfm.js';

// Display palette only: original PNG values are integer class IDs, not RGB colors.
const colors = ['#64748b','#409af0','#58ad83','#ece467','#f7ac4b','#ec5868',
  '#ba8ae4','#c5cad0','#97714e','#498e52','#4fd5ce'];
const rgb = colors.map(c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16)));

export function mount(host, scene) {
  const {frames, classes} = scene;
  if (!frames?.length) throw Error('No verified RescueNet train pairs installed.');
  host.innerHTML = `<section class="analysis-box"><div class="overline">Hurricane Michael · official training subset</div>
    <h2>Mexico Beach · drone capture and damage mask</h2>
    <p class="note">Eight time-ordered stills over 20 seconds, not continuous video. Source 10781 is absent from this training subset; no flight identifier or surveyed camera trajectory is supplied.</p>
    <div class="card-actions"><label>Capture <select aria-label="Capture"></select></label>
    <button class="shell-btn" type="button" data-prev>Previous capture</button>
    <button class="shell-btn" type="button" data-next>Next capture</button>
    <label>Mask opacity <input type="range" min="0" max="100" value="45" step="5" aria-label="Mask opacity"> <output>45%</output></label></div>
    <figure style="margin:10px 0;max-width:1000px">
      <div style="position:relative;background:#10171e;aspect-ratio:4/3;overflow:hidden;border-radius:6px">
        <img alt="Original post-hurricane UAV photograph" style="display:block;width:100%;height:auto">
        <canvas aria-label="Colorized native semantic mask" style="position:absolute;inset:0;width:100%;height:100%;image-rendering:pixelated;pointer-events:none"></canvas>
      </div><figcaption class="note" aria-live="polite"></figcaption></figure>
    <p class="note" data-gps></p>
    <div class="card-actions" aria-label="Mask presets"><button class="shell-btn" data-preset="all">All classes</button>
    <button class="shell-btn" data-preset="damaged">Damaged buildings only</button><button class="shell-btn" data-preset="intact">Undamaged buildings only</button></div>
    <div data-legend aria-label="Mask classes" style="display:flex;flex-wrap:wrap;gap:4px 12px;font-size:.85rem"></div>
    <details class="shell-details"><summary>Camera metadata, pixel counts &amp; sources</summary>
      <p class="note" data-camera></p><p class="note" data-xmp></p><p class="note" data-counts></p>
      <p class="note">The paper reports 80 flights near Mexico Beach and other impacted areas, October 11–14, 2018. That describes the collection, not a flight assignment. These are eight training stills, ordered by embedded camera time, not video frames. Camera GPS is not a footprint, registered orthophoto, or surveyed pose.</p>
      <div class="source-links"><a data-photo target="_blank" rel="noopener">Original JPEG ↗</a>
      <a data-mask target="_blank" rel="noopener">Original class-ID PNG ↗</a>
      <a href="https://doi.org/10.6084/m9.figshare.22825511.v1" target="_blank" rel="noopener">Official train release ↗</a>
      <a href="https://doi.org/10.6084/m9.figshare.22826606.v1" target="_blank" rel="noopener">Label key ↗</a>
      <a href="https://doi.org/10.1038/s41597-023-02799-4" target="_blank" rel="noopener">Paper ↗</a></div>
      <p class="note">Rahnemoonfar, Chowdhury &amp; Murphy (2023). Figshare lists CC0; the authors’ repository specifies CC BY-NC-ND 4.0. Originals are unchanged; preview colors are for inspection only.</p>
    </details></section>`;
  const q = s => host.querySelector(s);
  const select = q('select'), opacity = q('input'), canvas = q('canvas'), photo = q('img');
  const caption = q('figcaption');
  let generation = 0, classIds;
  const enabled = new Set(classes.map((_,i)=>i)), toggles = [];
  const ctx = canvas.getContext('2d', {willReadFrequently:true});
  function paint(){
    if(!classIds) return;
    const pixels = ctx.createImageData(canvas.width,canvas.height);
    for(let i=0;i<classIds.length;i++){
      const id=classIds[i], p=4*i, c=rgb[id];
      pixels.data[p]=c[0];pixels.data[p+1]=c[1];pixels.data[p+2]=c[2];pixels.data[p+3]=enabled.has(id)?255:0;
    }
    ctx.putImageData(pixels,0,0);
  }
  classes.forEach((name,i)=>{
    const label=document.createElement('label'),input=document.createElement('input');
    input.type='checkbox';input.checked=true;input.onchange=()=>{if(input.checked)enabled.add(i);else enabled.delete(i);paint();};
    label.append(input,` ${name}`);label.style.borderBottom=`2px solid ${colors[i]}`;
    q('[data-legend]').append(label);toggles.push(input);
  });
  for(const button of host.querySelectorAll('[data-preset]'))button.onclick=()=>{
    const preset=button.dataset.preset;
    toggles.forEach((input,i)=>{input.checked=preset==='all'||(preset==='damaged'?i>=3&&i<=5:i===2);
      if(input.checked)enabled.add(i);else enabled.delete(i);});
    paint();
  };
  frames.forEach((f, i) => select.add(new Option(`${i + 1} / ${frames.length} · ${f.id}`, String(i))));
  for(const [key,step] of [['prev',-1],['next',1]]) q(`[data-${key}]`).onclick=()=>{
    select.selectedIndex+=step;select.dispatchEvent(new Event('change'));
  };
  linkTriplet(host,scene,q('figure'),select);
  if(scene.sfmReport)mountSfm(host);
  linkAgreement(host,scene);
  if(scene.pointmatchCohort){
    const links=document.createElement('p');links.className='source-links';
    const cohort=document.createElement('a');cohort.href=scene.pointmatchCohort;cohort.textContent='PointMatch inputs: drone query + two map dates ↗';links.append(cohort);host.append(links);
  }
  async function show() {
    const generationHere = ++generation, f = frames[Number(select.value)], m = f.metadata;
    classIds=null;
    q('[data-prev]').disabled=select.selectedIndex===0;q('[data-next]').disabled=select.selectedIndex===frames.length-1;
    canvas.hidden = true; photo.hidden = true; photo.style.visibility = 'hidden';
    photo.parentElement.style.aspectRatio = `${f.width}/${f.height}`;
    caption.textContent = `Loading original pair ${f.id}…`;
    q('[data-photo]').href = f.image; q('[data-mask]').href = f.mask;
    const time = m.dateTimeOriginal ? m.dateTimeOriginal.replace(/^(\d+):(\d+):/, '$1-$2-') : 'Unavailable';
    q('[data-gps]').textContent = `EXIF capture: ${time} (${m.offsetTimeOriginal || 'camera clock, offset not recorded'}) · EXIF camera GPS: ${
      m.latitude == null || m.longitude == null ? 'unavailable' : `${m.latitude.toFixed(6)}°, ${m.longitude.toFixed(6)}°`}`;
    q('[data-camera]').textContent = `${m.cameraModel} · focal length ${m.focalLengthMm ?? 'unknown'} mm · EXIF GPS altitude ${m.gpsAltitudeM ?? 'unknown'} m. Altitude datum and accuracy not independently verified.`;
    q('[data-xmp]').textContent = `XMP CreateDate and ModifyDate report 2014-10-13, conflicting with 2018 EXIF DateTimeOriginal. Neither clock is independently validated. Native XMP fields: ${Object.entries(m.xmp).map(([k,v]) => `${k}: ${v}`).join(' · ') || 'none verified'}.`;
    const present = f.classPixels.map((count, i) => ({count, i})).filter(c => c.count);
    q('[data-counts]').textContent = `Native mask counts: ${present.map(({i,count}) => `${classes[i]}: ${count.toLocaleString()} px`).join(' · ')}.`;
    toggles.forEach((input,i)=>{input.disabled=!f.classPixels[i];input.title=`${f.classPixels[i].toLocaleString()} labeled pixels in this photograph`;});
    const mask = new Image(); mask.src = f.mask; photo.src = f.image;
    try {
      await Promise.all([photo.decode(), mask.decode()]);
      if (generationHere !== generation) return;
      if (mask.naturalWidth !== f.width || photo.naturalWidth !== f.width ||
          mask.naturalHeight !== f.height || photo.naturalHeight !== f.height) throw Error('Dimension mismatch');
      canvas.width = Math.min(1000, f.width); canvas.height = Math.round(canvas.width * f.height / f.width);
      ctx.imageSmoothingEnabled = false; ctx.drawImage(mask, 0, 0, canvas.width, canvas.height);
      const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height);
      classIds = new Uint8Array(canvas.width*canvas.height);
      for (let i=0;i<classIds.length;i++) {
        const id=pixels.data[4*i];if(!rgb[id])throw Error('Unknown mask value');classIds[i]=id;
      }
      paint(); photo.hidden = false; photo.style.visibility = ''; canvas.hidden = false;
      caption.textContent = `Source ${f.id} · ${f.width} × ${f.height} pixels · human-annotated semantic classes · nearest-sample mask preview`;
    } catch {
      if (generationHere === generation) caption.textContent = `Cannot display original pair ${f.id}. Check installed assets.`;
    }
  }
  function blend() { canvas.style.opacity = String(Number(opacity.value) / 100); q('output').value = `${opacity.value}%`; }
  select.onchange = show; opacity.oninput = blend; blend(); show();
  return () => { generation++; };
}
