export async function mount(host, scene) {
  if (!document.querySelector('link[data-michael]')) {
    const css = document.createElement('link');
    css.rel = 'stylesheet'; css.dataset.michael = ''; css.href = new URL('./michael.css', import.meta.url);
    document.head.append(css);
  }
  const response = await fetch(scene.detail);
  if (!response.ok) throw Error(`Mexico Beach crop metadata unavailable (${response.status})`);
  const {grid, layers, jointValidPixels} = await response.json();
  const [pre, post] = layers;
  host.innerHTML = `<section class="analysis-box michael-view">
    <h2>Mexico Beach shoreline</h2>
    <div class="michael-labels"><span>Before · USDA NAIP <b data-date></b></span><span>After · NOAA NGS <b data-date></b></span></div>
    <figure><div class="michael-stage">
      <img data-post alt="NOAA post-storm orthomosaic: shoreline, streets and structures">
      <img data-pre alt="USDA pre-storm aerial map of the same shoreline">
      <i aria-hidden="true"></i>
    </div><figcaption class="note" role="status"></figcaption></figure>
    <label class="michael-swipe">Reveal pre-storm map <input type="range" min="0" max="100" value="50" aria-label="Pre-storm map coverage"></label>
    <p class="note">The baseline was flown in 2017, not immediately before landfall. Both maps share a grid; changes also include the intervening year. No surveyed alignment or damage labels.</p>
    <details class="shell-details"><summary>Acquisitions, coordinates &amp; downloads</summary>
      <p data-grid class="note"></p><div data-sources></div>
    </details></section>`;
  const q = s => host.querySelector(s), stage = q('.michael-stage'), slider = q('input'), caption = q('figcaption');
  const [width, height] = grid.size;
  stage.style.aspectRatio = `${width} / ${height}`;
  const labels = host.querySelectorAll('[data-date]');
  q('[data-grid]').textContent = `${width} × ${height} px · ${grid.gsd_m} m/px · ${grid.crs}. Bounds [west, south, east, north]: ${grid.bounds.join(', ')} m. WGS84: ${grid.boundsWgs84.map(x=>x.toFixed(6)).join(', ')}°. Joint valid coverage: ${jointValidPixels.toLocaleString()} / ${(width * height).toLocaleString()} pixels.`;
  function update() {
    stage.style.setProperty('--pre', slider.value + '%');
    slider.setAttribute('aria-valuetext', `${slider.value}% pre-storm on left; ${100-slider.value}% post-storm on right`);
  }
  update(); slider.oninput = update;
  for (const [i, layer] of layers.entries()) {
    labels[i].textContent = layer.date;
    const img = q(i ? '[data-post]' : '[data-pre]');
    img.src = layer.url;
    const group = document.createElement('section'), title = document.createElement('h3'), note = document.createElement('p');
    title.textContent = `${layer.sensor} · ${layer.date}`;
    const g = layer.sourceGrid;
    const res = layer.sourceResolutionAtCropM
      ? `≈ ${layer.sourceResolutionAtCropM.map(v=>v.toFixed(2)).join(' × ')} m/px at this crop`
      : `${g.resolution.join(' × ')} m/px`;
    note.className = 'note';
    note.textContent = `Source ${g.crs}, ${res}. ${layer.date_source} ${layer.method} Valid crop: ${layer.validPixels.toLocaleString()} px. ${layer.terms}`;
    group.append(title,note);
    const links = document.createElement('div'); links.className = 'source-links';
    for (const [label, href] of [['Crop GeoTIFF',layer.geotiff],['Source tile',layer.source_url],['Provider metadata',layer.metadata_url],['Collection / item',layer.item_url]]) {
      const a = document.createElement('a'); a.href = href; a.textContent = label; a.target = '_blank'; a.rel = 'noopener noreferrer'; links.append(a);
    }
    group.append(links); q('[data-sources]').append(group);
  }
  caption.textContent = 'Loading registered maps…';
  try {
    await Promise.all([...stage.querySelectorAll('img')].map(img=>img.decode()));
    caption.textContent = `Left: ${pre.date} · Right: ${post.date} · ${grid.gsd_m} m per pixel on the common grid`;
  } catch {
    stage.hidden = true; slider.disabled = true;
    caption.textContent = 'The local map pair could not load. Download the crop GeoTIFFs below or rerun the Michael importer.';
  }
}
