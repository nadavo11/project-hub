// Display the saved local reconstruction; no geometry is fitted in the browser.
export function mountSfm(host) {
  const base = '/data/rescuenet/michael-train/sfm/';
  const panel = document.createElement('details');
  panel.className = 'shell-details';
  panel.innerHTML = `<summary>Inspect sparse 3D reconstruction</summary>
    <p class="note" role="status">Open to load measured geometry.</p>
    <div hidden data-result>
      <canvas aria-label="Orthographic projection of sparse landmarks and estimated camera centers"
        style="display:block;width:100%;height:clamp(240px,35vw,400px);background:#10171e;border-radius:6px"></canvas>
      <div class="card-actions"><label>View angle <input type="range" min="-90" max="90" value="30" step="1"></label>
      <label><input type="checkbox" checked> Camera centers</label></div>
      <p class="note">Point colors come from the first seed image. Diamonds mark estimated cameras. Local coordinates only; no metric scale or ground truth.</p>
    </div>
    <div class="source-links"><a href="${base}correspondences.jpg" target="_blank" rel="noopener">View matched features ↗</a>
    <a href="${base}report.json" target="_blank" rel="noopener">Read pair evidence ↗</a>
    <a data-export href="${base}sparse.ply" hidden download>Download colored PLY</a></div>`;
  host.append(panel);
  const find = s => panel.querySelector(s);
  const status = find('[role=status]'), canvas = find('canvas');
  let loaded = false;
  panel.addEventListener('toggle', async () => {
    if (!panel.open || loaded) return;
    loaded = true;
    status.textContent = 'Reading the saved trial…';
    try {
      const get = async file => {
        const response = await fetch(base + file);
        if (!response.ok) throw Error(`HTTP ${response.status}`);
        return response;
      };
      const report = await (await get('report.json')).json(), model = report.reconstruction;
      if (!model) {
        status.textContent = 'No triplet passed the published geometry checks.';
        return;
      }
      const text = await (await get(model.export)).text();
      const points = text.split('end_header\n')[1].trim().split('\n').map(l => l.split(/\s+/).map(Number));
      if (points.length !== model.points || points.some(p => p.length !== 6 || !p.every(Number.isFinite))) {
        throw Error('Invalid point export');
      }
      const cameras = model.worldToCamera.map(({R, t, frame}) =>
        [...[0, 1, 2].map(j => -R.reduce((sum, row, i) => sum + row[j]*t[i], 0)), frame]);
      const tilt = find('[type=range]'), show = find('[type=checkbox]');
      const draw = () => {
        if (!panel.open || !panel.isConnected) return;
        const w = canvas.clientWidth, h = canvas.clientHeight;
        if (!w || !h) return;
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        canvas.width = Math.round(dpr*w); canvas.height = Math.round(dpr*h);
        const ctx = canvas.getContext('2d');
        ctx.scale(dpr,dpr);
        const rad = Number(tilt.value)*Math.PI/180;
        const proj = ([x,y,z]) => [x, y*Math.cos(rad)-z*Math.sin(rad), y*Math.sin(rad)+z*Math.cos(rad)];
        const projected = [...points, ...(show.checked ? cameras : [])].map(proj);
        const xs = projected.map(p => p[0]), ys = projected.map(p => p[1]);
        const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
        const scale = Math.min((w-94)/(x1-x0 || 1), (h-45)/(y1-y0 || 1));
        const screen = ([x,y]) => [w/2 + scale*(x-(x0+x1)/2), h/2 + scale*(y-(y0+y1)/2)];
        const ordered = points.map((p,i) => [projected[i],p]).sort((a,b) => b[0][2]-a[0][2]);
        for (const [p, [,,,r,g,b]] of ordered) {
          const [x,y] = screen(p);
          ctx.fillStyle = `rgb(${r},${g},${b})`; ctx.beginPath(); ctx.arc(x,y,3,0,2*Math.PI); ctx.fill();
        }
        if (show.checked) cameras.forEach((c,i) => {
          const [x,y] = screen(projected[points.length+i]);
          ctx.fillStyle = '#72e1cb'; ctx.beginPath(); ctx.moveTo(x,y-5); ctx.lineTo(x+5,y);
          ctx.lineTo(x,y+5); ctx.lineTo(x-5,y); ctx.closePath(); ctx.fill();
          ctx.fillStyle = '#e6f1f2'; ctx.font = '12px system-ui'; ctx.fillText(c[3],x+7,y+3);
        });
      };
      find('[data-result]').hidden = false;
      find('[data-export]').hidden = false;
      status.textContent = `${report.run.pairCount} pairs tested · ${model.points} points from captures ${model.frames.join(', ')}. `
        + `Third view: ${model.heldOutWithin2Px}/${model.heldOutFromPnP} tracks withheld from pose fitting reproject within 2 px at ${report.run.workingSize.join(' × ')}.`;
      tilt.addEventListener('input', draw); show.addEventListener('change', draw);
      panel.addEventListener('toggle', draw);
      new ResizeObserver(draw).observe(canvas);
      draw();
    } catch (error) {
      loaded = false;
      status.textContent = `Could not read the saved geometry (${error.message}). Close and reopen to retry.`;
    }
  });
}
