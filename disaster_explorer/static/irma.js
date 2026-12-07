export async function mount(host, scene = null) {
  if (scene) throw Error('Irma has no released imagery scenes in this installation.');
  const response = await fetch('/readiness/irma-sorties.csv');
  if (!response.ok) throw Error('Cannot load the public mission index.');
  // These projected fields contain no quoted delimiters (coordinates are separate columns).
  const rows = (await response.text()).trimEnd().split(/\r?\n/).slice(1).map(r => r.split(','));
  host.innerHTML = `<section class="analysis-box">
    <h2>Public mission index</h2>
    <p class="note">Search the CDRP overview by mission or sortie ID. These are metadata records, not downloadable flights. Counts on merged rows are not repeated.</p>
    <div class="filter-bar"><label>Find mission<input type="search" placeholder="Goodland, Immokalee, Naples…"></label></div>
    <p data-count class="note" role="status"></p>
    <div class="table-wrap" style="max-height:360px" tabindex="0" aria-label="Mission inventory">
      <table class="shell-table" style="min-width:660px"><thead><tr><th style="min-width:250px">Published identifier</th><th>Photos</th><th>Videos</th><th>Photogrammetry</th><th>Mission metadata</th></tr></thead><tbody></tbody></table>
    </div>
    <details class="shell-details"><summary>Reported mission locations</summary>
      <p class="note">Each mark is a published mission location, not a camera position, image footprint or trajectory. Repeated coordinates coincide. The search filters these points.</p>
      <svg data-map viewBox="0 0 480 235" aria-label="Longitude and latitude overview of reported mission locations" role="img" style="display:block;width:min(100%,650px);background:var(--bg);border:1px solid var(--border)"></svg>
      <p class="note" data-places></p>
    </details>
    <div class="source-links" style="margin-top:12px">
      <a href="https://cdrp.crasar.org/dataset-overview/" target="_blank" rel="noopener">Original mission table ↗</a>
      <a href="https://www.arcgis.com/sharing/rest/content/items/4bd83bc358e74c5aa5c53c82bb9d5cf6/info/thumbnail/ago_downloaded.png" target="_blank" rel="noopener">Goodland map thumbnail · external preview ↗</a>
    </div><p class="note">The publisher’s map thumbnail is not a flight frame, a downloadable map or a georeferenced raster. A dash means not reported, not zero.</p></section>`;
  const search = host.querySelector('input'), tbody = host.querySelector('tbody');
  const map = host.querySelector('[data-map]'), ns = 'http://www.w3.org/2000/svg';
  const locations = rows.filter(r => r[7] && r[8]);
  const [w,e] = [Math.min(...locations.map(r => +r[8])),Math.max(...locations.map(r => +r[8]))];
  const [s,n] = [Math.min(...locations.map(r => +r[7])),Math.max(...locations.map(r => +r[7]))];
  const cos = Math.cos((n+s)/2*Math.PI/180), scale = Math.min(400/((e-w)*cos),165/(n-s));
  const px = lon => 240+(lon-(w+e)/2)*cos*scale, py = lat => 116-(lat-(s+n)/2)*scale;
  function mark(type, attrs, text) {
    const el = document.createElementNS(ns, type);
    for (const [name,value] of Object.entries(attrs)) el.setAttribute(name,value);
    if (text) el.textContent = text;
    map.append(el);
    return el;
  }
  function render() {
    const matching = rows.filter(r => r[0].toLowerCase().includes(search.value.trim().toLowerCase()));
    host.querySelector('[data-count]').textContent = `${matching.length} of ${rows.length} published records`;
    const fragment = document.createDocumentFragment();
    map.replaceChildren();
    mark('rect',{x:px(w),y:py(n),width:px(e)-px(w),height:py(s)-py(n),fill:'none',stroke:'var(--border)'});
    for (const lat of [s,n]) mark('text', {x:px(w),y:py(lat)-5,fill:'var(--muted)','font-size':10},`${lat.toFixed(3)}° N`);
    for (const [lon,anchor] of [[w,'start'],[e,'end']]) mark('text', {x:px(lon),y:py(s)+16,fill:'var(--muted)','font-size':10,'text-anchor':anchor},`${Math.abs(lon).toFixed(3)}° W`);
    const plotted = matching.filter(r => r[7] && r[8]);
    host.querySelector('[data-places]').textContent = `${plotted.length} of ${matching.length} matching records have an explicit location. Accuracy and datum not reported.`;
    for (const [id, , , , pg, photos, videos, lat, lon, platform, control, day, start, duration, travel, speed, altitude] of matching) {
      const tr = document.createElement('tr');
      for (const value of [id, photos, videos, pg === '✔' ? 'Yes' : pg === '✖' ? 'No' : '']) {
        const cell = tr.insertCell();
        cell.textContent = value || '—';
        cell.style.overflowWrap = 'anywhere';
      }
      const d = document.createElement('details'), summary = document.createElement('summary');
      summary.textContent = 'Details'; d.append(summary);
      const info = document.createElement('dl'); info.className = 'guide';
      for (const [term,value] of [['Day',day],['Start (source clock)',start],['Duration (h:mm:ss)',duration],
        ['Platform / control',[platform,control].filter(Boolean).join(' / ')],['Travel (m)',travel],
        ['Maximum speed (m/s)',speed],['Maximum altitude (m)',altitude],
        ['Mission latitude / longitude (°)',[lat,lon].filter(Boolean).join(', ')]]) {
        if (value) {
          const dt=document.createElement('dt'), dd=document.createElement('dd');
          dt.textContent=term;dd.textContent=value;info.append(dt,dd);
        }
      }
      d.append(info);tr.insertCell().append(d);
      if (lat && lon) {
        const dot = mark('circle',{cx:px(lon), cy:py(lat),
          r:3.5,fill:'var(--mint)',opacity:0.75});
        const title=document.createElementNS(ns,'title');title.textContent=`${id}: ${lat}, ${lon}`;dot.append(title);
      }
      fragment.append(tr);
    }
    tbody.replaceChildren(fragment);
  }
  search.addEventListener('input', render);
  render();
}
