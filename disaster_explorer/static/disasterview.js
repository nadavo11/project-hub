const colors = ['#94a3b8','#ff6666','#a5d8ff','#ffa94d','#ff873e','#ffe066','#b197fc','#69db7c','#f783ac','#3bc9db'];

export function mount(host, scene) {
  const {frames, classes} = scene;
  if (!frames?.length) throw Error('No ordered source frames are available.');
  host.innerHTML = `<section class="analysis-box">
    <div class="overline">Drone survey · sparse keyframes</div>
    <h2>Milton, Kentucky · tornado damage</h2>
    <figure style="margin:10px 0;max-width:1000px">
      <div style="position:relative;overflow:hidden;border-radius:6px;background:#10171e">
        <img style="display:block;width:100%;height:auto" alt="NWS Louisville drone survey keyframe">
        <svg aria-label="Automated polygon overlay" viewBox="0 0 1 1" preserveAspectRatio="none" style="position:absolute;inset:0;width:100%;height:100%;pointer-events:none"></svg>
      </div><figcaption class="note"></figcaption>
    </figure>
    <div class="card-actions">
      <button class="shell-btn" type="button">Play sequence</button>
      <label>Frame <input type="range" aria-label="Frame" min="1" step="1"></label>
      <label><input type="checkbox"> Show semantic polygons</label>
    </div>
    <p class="note" data-legend></p>
    <details class="shell-details"><summary>Source frame, annotation &amp; rights</summary>
      <p class="note">Unmodified release JPEG and YOLO polygon file. The overlay visualizes DisasterView’s automated labels; it is not an NWS damage judgment or surveyed ground truth. Playback advances one extracted view at a time, not in real capture time.</p>
      <div class="source-links"><a data-rgb target="_blank" rel="noopener">Original JPEG ↗</a><a data-label target="_blank" rel="noopener">Original polygons ↗</a><a href="https://www.youtube.com/watch?v=kHiF1flRmqM" target="_blank" rel="noopener">NWS Louisville source video ↗</a><a href="https://huggingface.co/datasets/uav-disaster-dataset/disasterview/blob/bffc44a4cd5496b1ea1292a55a0eadcc8b62f558/LICENSE.txt" target="_blank" rel="noopener">DisasterView release license ↗</a></div>
      <p class="note">Imagery: National Weather Service Louisville. Labels: DisasterView, CC BY 4.0. March 14, 2024 is the tornado date, not an inferred camera timestamp.</p>
    </details></section>`;
  const q = s => host.querySelector(s);
  const img = q('img'), svg = q('svg'), slider = q('[type=range]'), toggle = q('[type=checkbox]'), play = q('button');
  slider.max = String(frames.length);
  slider.value = '1';
  let timer;
  function stop() {
    clearInterval(timer); timer = null; play.textContent = 'Play sequence';
  }
  function render() {
    const i = Number(slider.value)-1, f = frames[i];
    img.width = f.width; img.height = f.height;
    if (img.getAttribute('src') !== f.image) img.src = f.image;
    svg.replaceChildren();
    svg.style.display = toggle.checked ? 'block' : 'none';
    const ids = new Set();
    if (toggle.checked) for (const {classId, xy} of f.polygons) {
      const node = document.createElementNS('http://www.w3.org/2000/svg', 'polygon');
      node.setAttribute('points', xy.join(' ')); node.setAttribute('fill', colors[classId]);
      node.setAttribute('fill-opacity', '.25'); node.setAttribute('stroke', colors[classId]);
      node.setAttribute('vector-effect', 'non-scaling-stroke'); node.setAttribute('stroke-width', '1.5');
      svg.append(node); ids.add(classId);
    }
    const legend = q('[data-legend]'); legend.replaceChildren(); legend.hidden = !toggle.checked;
    for (const id of ids) {
      const item = document.createElement('span');
      item.textContent = `● ${id} · ${classes[id]}  `; item.style.color = colors[id]; legend.append(item);
    }
    if (toggle.checked && !ids.size) legend.textContent = 'No polygons supplied for this frame.';
    q('figcaption').textContent = `View ${i+1} / ${frames.length} · source frame ${f.index} · ${f.width} × ${f.height} px · ${f.polygons.length} automated polygons`;
    q('[data-rgb]').href = f.image; q('[data-label]').href = f.label;
  }
  slider.oninput = () => { stop(); render(); }; toggle.onchange = render;
  play.onclick = () => {
    if (timer) { stop(); return; }
    if (Number(slider.value) === frames.length) { slider.value = '1'; render(); }
    play.textContent = 'Pause sequence';
    timer = setInterval(() => {
      slider.value = String(Number(slider.value)+1); render();
      if (Number(slider.value) === frames.length) stop();
    }, 650);
  };
  img.onerror = () => { stop(); q('figcaption').textContent = 'Frame unavailable. Re-run the DisasterView importer to verify local assets.'; svg.replaceChildren(); };
  render();
  return stop;
}
