// Generic temporal-collection viewer (schema temporal-collection/v1, probes temporal-probe/v1).
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const num = v => typeof v === 'number' && Number.isFinite(v);
const web = v => { try { const u = new URL(v, location.href); return ['http:', 'https:'].includes(u.protocol) ? u.href : ''; } catch { return ''; } };
const DAMAGE = {'no-damage': '#5fd49a', 'minor-damage': '#f2dc6b', 'major-damage': '#f49a4a', destroyed: '#f2625f', 'un-classified': '#9aa7b0'};
const PLAIN = '#76e6bc';
const CHANGE = {added: '#76e6bc', removed: '#f2625f', reappeared: '#f4bc72'};
const MODELS = [['roma-v2', 'RoMaV2', '#76e6bc'], ['dinov2', 'DINOv2', '#f4bc72'], ['gageo', 'GAGeo', '#b2a3ff']];
const EXTRA_COLORS = ['#8bc7f5', '#f2a7a5', '#d9e27a'];
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const MODES = [['compare', 'Side by side'], ['swipe', 'Swipe'], ['flicker', 'Flicker'], ['timelapse', 'Time-lapse']];

export const dateLabel = f => !f.date ? 'Unknown date' : f.date_precision === 'year' ? f.date.slice(0, 4) : f.date_precision === 'month' ? f.date.slice(0, 7) : f.date;
const dateTime = f => {
  if (!f.date) return null;
  const t = Date.parse(/^\d{4}$/.test(f.date) ? f.date + '-01-01' : /^\d{4}-\d{2}$/.test(f.date) ? f.date + '-01' : f.date);
  return Number.isNaN(t) ? null : t;
};
export const sortFrames = frames => frames.map((f, i) => ({...f, t: dateTime(f), order: i}))
  .sort((a, b) => (a.t === null) - (b.t === null) || (a.t ?? 0) - (b.t ?? 0) || a.order - b.order);

function positions(frames, spaced) {
  const n = frames.length, dated = frames.filter(f => f.t !== null), unknown = n - dated.length;
  if (!spaced || dated.length < 2 || dated[0].t === dated.at(-1).t) return frames.map((_, i) => (i + .5) / n);
  const end = unknown ? .8 : .96, t0 = dated[0].t, span = dated.at(-1).t - t0;
  let u = 0;
  return frames.map(f => f.t !== null ? .04 + (f.t - t0) / span * (end - .04) : .88 + .09 * (unknown > 1 ? u++ / (unknown - 1) : 0));
}

// Pixel-space polygons from temporal-polygons/v1, GeoJSON, or sn7-footprints/v1 (per-frame); CRS coordinates map through scene bounds.
function polygonsOf(doc, scene, space, frameId) {
  const [w, h] = scene.size || [0, 0], b = scene.bounds;
  let project = p => p;
  if (space === 'crs') {
    if (!Array.isArray(b) || b.length < 4 || !w || !h) return {error: 'CRS overlay needs scene bounds and size'};
    project = ([x, y]) => [(x - b[0]) / (b[2] - b[0]) * w, (b[3] - y) / (b[3] - b[1]) * h];
  }
  const out = [], push = (cls, rings, id) => out.push({cls: cls || 'unclassified', id, rings: rings.map(r => r.map(project))});
  if (Array.isArray(doc?.polygons)) doc.polygons.forEach(p => push(p.class, p.rings));
  else if (doc?.frames && typeof doc.frames === 'object' && !Array.isArray(doc.frames)) (doc.frames[frameId]?.features || []).forEach(f => push('footprint', [f.polygon], f.id));
  else if (Array.isArray(doc?.features)) for (const f of doc.features) {
    const g = f.geometry, cls = f.properties?.class ?? f.properties?.subtype;
    if (g?.type === 'Polygon') push(cls, g.coordinates);
    else if (g?.type === 'MultiPolygon') g.coordinates.forEach(c => push(cls, c));
  } else return {error: 'Unrecognized overlay format'};
  return {polygons: out};
}
const pathData = rings => rings.map(r => 'M' + r.map(p => p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join('L') + 'Z').join('');

export async function mount(host, opts = {}) {
  const json = async url => { const r = await fetch(url, {cache: 'no-cache'}); if (!r.ok) throw Error('HTTP ' + r.status); return r.json(); };
  const S = {
    list: [], doc: null, scene: null, frames: [], a: 0, b: 0, mode: 'compare', spaced: false, tl: 0, swipe: 50,
    rate: 2, fps: 1, playing: false, shown: 'a', view: {x: 0, y: 0, k: 1}, fitted: true, size: null,
    overlayOn: new Set(), overlayData: new Map(), legend: new Set(), errs: new Set(), probes: {}, probeOn: new Set(), pick: false, custom: [], focus: '', timer: 0, raf: 0, gen: 0
  };
  const $ = sel => host.querySelector(sel);
  const frameUrl = f => `/data/temporal/${S.doc.id}/${f.url}`;
  const anchorIndex = () => Math.max(0, S.frames.findIndex(f => f.id === (S.scene.anchor_frame || S.frames[0]?.id)));
  const registered = () => S.scene?.registration === 'georeferenced-identical';
  const keep = fn => {
    const k = host.contains(document.activeElement) ? document.activeElement.dataset.k : null;
    fn();
    if (k) host.querySelector(`[data-k="${CSS.escape(k)}"]`)?.focus({preventScroll: true});
  };

  host.innerHTML = '<div class="tv-load" role="status">Loading temporal collections…</div>';
  try { S.list = await json('/api/temporal'); } catch { S.list = null; }
  host.innerHTML = `<div class="tv-top"></div><div class="tv-body"></div>`;

  async function update(collection, sceneId) {
    const gen = ++S.gen;
    stop();
    if (!Array.isArray(S.list)) { $('.tv-top').innerHTML = ''; $('.tv-body').innerHTML = empty('Temporal collections unavailable', 'The /api/temporal listing could not be read.'); return; }
    if (!S.list.length) { $('.tv-top').innerHTML = ''; $('.tv-body').innerHTML = empty('No temporal collections installed', 'Importers write data/temporal/&lt;id&gt;/manifest.json; none were found.'); return; }
    const c = S.list.find(x => x.id === collection) || S.list[0];
    if (S.doc?.id !== c.id) {
      S.doc = null;
      try { const d = await json('/api/temporal/' + c.id); if (gen !== S.gen) return; S.doc = d; } catch { if (gen !== S.gen) return; S.doc = null; }
    }
    const scenes = scenesOf();
    S.scene = scenes.find(s => s.id === sceneId) || scenes[0] || null;
    drawTop(c.id);
    if (!S.doc) { $('.tv-body').innerHTML = empty('Collection unavailable', `The manifest for ${c.id} could not be read.`); return; }
    if (!S.scene) { $('.tv-body').innerHTML = empty('This collection has no scenes', S.doc.hiddenScenes ? 'Scenes outside the train/validation browse policy are not shown.' : 'The manifest lists no scenes.'); return; }
    S.frames = sortFrames(S.scene.frames || []);
    if (!S.frames.length) { $('.tv-body').innerHTML = empty('This scene has no frames', 'Nothing to compare yet.'); return; }
    S.a = Math.min(anchorIndex(), S.frames.length - 1); S.b = S.frames.length - 1 === S.a ? Math.max(0, S.a - 1) : S.frames.length - 1;
    S.tl = 0; S.shown = 'a'; S.size = S.scene.size?.length === 2 ? S.scene.size : null; S.fitted = true;
    S.overlayOn = new Set((S.scene.overlays || []).filter(o => o.kind === 'polygons').map(o => o.id)); S.overlayData = new Map(); S.legend = new Set(); S.errs = new Set();
    S.probes = {}; S.probeOn = new Set(); S.custom = []; S.focus = ''; S.pick = false;
    buildBody();
    loadProbes(gen);
  }
  const scenesOf = () => (S.doc?.scenes || []).filter(s => !opts.filter || opts.filter(s));
  const empty = (h, m) => `<div class="empty"><strong>${h}</strong>${m}</div>`;

  function drawTop(current) {
    const scenes = scenesOf();
    $('.tv-top').innerHTML = `<div class="scene-toolbar"><label>Collection<select data-k="coll" data-bind="collection">${S.list.map(c => `<option value="${esc(c.id)}"${c.id === current ? ' selected' : ''}>${esc(c.title)} (${c.scenes})</option>`).join('')}</select></label>
      <label>Scene<select data-k="scene" data-bind="scene"${scenes.length ? '' : ' disabled'}>${scenes.map(s => `<option value="${esc(s.id)}"${s === S.scene ? ' selected' : ''}>${esc((s.split === 'val' ? 'Validation' : 'Train') + ' · ' + (s.title || s.id))}</option>`).join('')}</select></label></div>
      ${S.doc ? `<p class="tv-credit note">${esc(S.doc.description || '')} <span>Source: ${web(S.doc.source) ? `<a href="${esc(web(S.doc.source))}" target="_blank" rel="noopener noreferrer">${esc(S.doc.source)} ↗</a>` : esc(S.doc.source || 'not stated')} · License: ${esc(S.doc.license || 'not stated')} · Credit: ${esc(S.doc.credit || 'not stated')}</span></p>` : ''}`;
  }

  function buildBody() {
    const sc = S.scene, warn = registered() ? '' : `<div class="tv-warn" role="note"><strong>Not pixel-registered.</strong> These frames are separate acquisitions (${esc(sc.registration || 'registration not stated')}) with different viewing geometry. Swipe and flicker show whole-image appearance only; features can sit at different pixels, so apparent motion is not measured change.</div>`;
    $('.tv-body').innerHTML = `${warn}<section class="tv-block" aria-labelledby="tv-tl-h"><h2 id="tv-tl-h">Timeline</h2><div class="tv-timeline"></div></section>
      <div class="tv-controls"></div>
      <div class="tv-stagewrap"><div class="tv-stage" data-mode="compare"></div><div class="tv-legend"></div></div>
      <div class="tv-cols"><section class="tv-block" aria-labelledby="tv-meta-h"><h2 id="tv-meta-h">Frame metadata</h2><div class="tv-meta"></div></section>
      <section class="tv-block tv-probe" aria-labelledby="tv-probe-h"><h2 id="tv-probe-h">Landmark probing</h2><div class="tv-probe-body"></div></section></div>`;
    drawTimeline(); drawControls(); drawStage(); drawMeta(); drawProbe();
  }

  function drawTimeline() {
    const pos = positions(S.frames, S.spaced), unknown = S.frames.some(f => f.t === null);
    $('.tv-timeline').innerHTML = `<div class="tv-tl-head"><label class="tv-check"><input type="checkbox" data-k="spaced" data-bind="spaced"${S.spaced ? ' checked' : ''}> True time spacing</label>${unknown ? '<span class="note">Frames with unknown dates are placed last and are not spaced in time.</span>' : ''}</div>
      <ol class="tv-track" style="--n:${S.frames.length}">${S.frames.map((f, i) => `<li class="tv-tick${i === S.a ? ' is-a' : ''}${i === S.b ? ' is-b' : ''}${i % 2 ? ' low' : ''}${f.t === null ? ' unknown' : ''}" style="left:${(pos[i] * 100).toFixed(2)}%">
        <button type="button" class="tv-dot" data-k="tick-${i}" data-act="tick" data-i="${i}" aria-label="Show frame ${esc(f.id)}, ${esc(dateLabel(f))}${f.date ? ', precision ' + esc(f.date_precision || 'not stated') : ''}" aria-pressed="${i === S.b}"></button>
        <span class="tv-tick-label"><b>${esc(dateLabel(f))}</b><small>${esc(f.id)}${f.date ? ' · ' + esc(f.date_precision || 'precision n/a') : ''}</small>
        <button type="button" class="tv-mini" data-k="tick-a-${i}" data-act="set-a" data-i="${i}" aria-pressed="${i === S.a}" title="Use as frame A (reference)">A</button></span></li>`).join('')}</ol>`;
  }

  const frameSelect = (name, key, val) => `<label>${name}<select data-k="${key}" data-bind="${key}">${S.frames.map((f, i) => `<option value="${i}"${i === val ? ' selected' : ''}>${esc(dateLabel(f))} · ${esc(f.id)}</option>`).join('')}</select></label>`;
  function drawControls() {
    keep(() => {
      const m = S.mode, tag = registered() ? '' : ' <span class="tv-tag">unregistered · appearance only</span>';
      const pair = m === 'timelapse' ? '' : frameSelect('Frame A', 'a', S.a) + frameSelect('Frame B', 'b', S.b);
      const extra = {
        compare: '',
        swipe: `<label class="tv-range">Swipe position<input type="range" min="0" max="100" step="1" value="${S.swipe}" data-k="swipe" data-bind="swipe" aria-valuetext="${S.swipe}% of image shows frame A"></label>`,
        flicker: `<button type="button" class="shell-btn" data-k="play" data-act="play" aria-pressed="${S.playing}">${S.playing ? 'Pause flicker' : 'Start flicker'}</button><button type="button" class="shell-btn" data-k="toggle" data-act="toggle">Show ${S.shown === 'a' ? 'B' : 'A'}</button><label class="tv-range">Rate <output data-out="rate">${S.rate} Hz</output><input type="range" min="0.5" max="3" step="0.5" value="${S.rate}" data-k="rate" data-bind="rate"></label>`,
        timelapse: `<button type="button" class="shell-btn" data-k="prev" data-act="step" data-d="-1" aria-label="Previous frame">◀</button><button type="button" class="shell-btn primary-btn" data-k="play" data-act="play" aria-pressed="${S.playing}">${S.playing ? 'Pause' : 'Play'}</button><button type="button" class="shell-btn" data-k="next" data-act="step" data-d="1" aria-label="Next frame">▶</button>
          <label class="tv-range">Frame <output data-out="tl">${esc(dateLabel(S.frames[S.tl]))}</output><input type="range" min="0" max="${S.frames.length - 1}" step="1" value="${S.tl}" data-k="tl" data-bind="tl" aria-valuetext="${esc(dateLabel(S.frames[S.tl]))}"></label>
          <label>Speed<select data-k="fps" data-bind="fps">${[.5, 1, 2, 4].map(v => `<option value="${v}"${v === S.fps ? ' selected' : ''}>${v} frame${v === 1 ? '' : 's'}/s</option>`).join('')}</select></label>`
      }[m];
      const overlays = (S.scene.overlays || []).filter(o => o.kind === 'polygons' || o.kind === 'ids');
      $('.tv-controls').innerHTML = `<div class="tv-modes" role="group" aria-label="Comparison mode">${MODES.map(([id, l]) => `<button type="button" class="shell-btn" data-k="mode-${id}" data-act="mode" data-mode="${id}" aria-pressed="${m === id}">${l}${id === 'flicker' || id === 'swipe' ? tag : ''}</button>`).join('')}</div>
        <div class="tv-row">${pair}${extra}</div>
        <div class="tv-row"><span class="tv-group" role="group" aria-label="Zoom"><button type="button" class="shell-btn" data-act="zoom" data-d="1.4" aria-label="Zoom in" data-k="zin">＋</button><button type="button" class="shell-btn" data-act="zoom" data-d="0.714" aria-label="Zoom out" data-k="zout">−</button><button type="button" class="shell-btn" data-act="fit" data-k="fit">Fit</button></span>
        ${overlays.length ? `<fieldset class="tv-fieldset"><legend>Overlays</legend>${overlays.map(o => `<label class="tv-check"><input type="checkbox" data-k="ov-${esc(o.id)}" data-bind="overlay" data-id="${esc(o.id)}"${S.overlayOn.has(o.id) ? ' checked' : ''}> ${esc(o.title || o.id)}</label>`).join('')}</fieldset>` : '<span class="note">No overlays in this scene.</span>'}</div>
        <p class="note tv-keys">Drag to pan · wheel or ＋/− to zoom · focus the image: arrows pan, + − zoom, 0 fit${m === 'flicker' || m === 'timelapse' ? ', Space play/pause' : ''}, [ ] step frames.</p>`;
    });
  }

  // ---- stage -------------------------------------------------------------
  const layers = new Map();
  function world(i) {
    const w = document.createElement('div');
    w.className = 'tv-world';
    return w;
  }
  function makeLayer(idx) {
    const f = S.frames[idx], d = document.createElement('div');
    d.className = 'tv-layer'; d.dataset.frame = f.id;
    const img = new Image();
    img.alt = `${S.scene.title || S.scene.id}, ${dateLabel(f)}`; img.decoding = 'async'; img.draggable = false;
    img.onload = () => { if (!S.size) { S.size = [img.naturalWidth, img.naturalHeight]; sizeWorlds(); fit(); drawOverlaysAll(); } };
    img.onerror = () => { d.classList.add('failed'); d.insertAdjacentHTML('beforeend', `<span class="tv-fail">Image unavailable: ${esc(f.url)}</span>`); };
    img.src = frameUrl(f);
    d.append(img);
    d.insertAdjacentHTML('beforeend', '<svg class="tv-svg" preserveAspectRatio="none"><g class="ov"></g><g class="probe"></g></svg>');
    return d;
  }
  const layerFor = idx => { const f = S.frames[idx]; const key = f.id + '#' + idx; let l = layers.get(key); if (!l) { l = makeLayer(idx); layers.set(key, l); } l.dataset.idx = idx; return l; };
  const worlds = () => [...host.querySelectorAll('.tv-world')];
  function sizeWorlds() {
    if (!S.size) return;
    for (const w of worlds()) { w.style.width = S.size[0] + 'px'; w.style.height = S.size[1] + 'px'; }
    host.querySelectorAll('.tv-svg').forEach(s => s.setAttribute('viewBox', `0 0 ${S.size[0]} ${S.size[1]}`));
  }

  function drawStage() {
    const stage = $('.tv-stage'), m = S.mode;
    layers.clear(); stage.dataset.mode = m;
    stage.style.setProperty('--cols', m === 'compare' ? 2 : 1);
    const pane = (label, build) => {
      const vp = document.createElement('div');
      vp.className = 'tv-vp'; vp.tabIndex = 0; vp.setAttribute('role', 'group');
      vp.setAttribute('aria-label', `${label}. Arrow keys pan, plus and minus zoom.`);
      const w = world(); build(w); vp.append(w);
      vp.insertAdjacentHTML('beforeend', `<span class="tv-cap"></span>`);
      return vp;
    };
    const panes = [];
    if (m === 'compare') {
      panes.push(pane('Frame A', w => w.append(layerFor(S.a))), pane('Frame B', w => w.append(layerFor(S.b))));
    } else if (m === 'swipe') {
      panes.push(pane('Swipe comparison', w => {
        const top = layerFor(S.a), bottom = layerFor(S.b);
        top.classList.add('tv-clip'); w.append(bottom, top);
        w.insertAdjacentHTML('beforeend', '<span class="tv-divider"></span>');
      }));
    } else if (m === 'flicker') {
      panes.push(pane('Flicker between frames A and B', w => w.append(layerFor(S.a), layerFor(S.b))));
    } else {
      panes.push(pane('Time-lapse', w => w.append(layerFor(S.tl))));
    }
    stage.replaceChildren(...panes);
    sizeWorlds(); applyShown(); drawOverlaysAll(); drawProbeMarks(); fit(true);
  }
  function applyShown() {
    const stage = $('.tv-stage'); if (!stage) return;
    const m = S.mode;
    stage.dataset.swipe = S.swipe;
    stage.style.setProperty('--swipe', S.swipe + '%');
    if (m === 'flicker') {
      const show = S.shown === 'a' ? S.a : S.b;
      stage.dataset.showing = S.shown;
      stage.querySelectorAll('.tv-layer').forEach(l => l.classList.toggle('is-off', Number(l.dataset.idx) !== show));
    }
    if (m === 'timelapse') {
      stage.dataset.frameId = S.frames[S.tl].id;
      stage.querySelectorAll('.tv-layer').forEach(l => l.classList.toggle('is-off', Number(l.dataset.idx) !== S.tl));
    }
    captions();
  }
  function captions() {
    const caps = [...host.querySelectorAll('.tv-cap')], f = i => `${dateLabel(S.frames[i])} · ${S.frames[i].id}`;
    const m = S.mode, text = m === 'compare' ? [`A · ${f(S.a)}`, `B · ${f(S.b)}`] : m === 'swipe' ? [`A (left of divider) ${f(S.a)} | B ${f(S.b)}`]
      : m === 'flicker' ? [`${S.shown.toUpperCase()} · ${f(S.shown === 'a' ? S.a : S.b)}`] : [f(S.tl)];
    caps.forEach((c, i) => { c.textContent = text[i] || ''; });
  }

  // ---- pan / zoom --------------------------------------------------------
  const vpSize = () => { const vp = $('.tv-vp'); return vp ? [vp.clientWidth, vp.clientHeight] : [1, 1]; };
  const fitK = () => { const [vw, vh] = vpSize(), [w, h] = S.size || [vw, vh]; return Math.min(vw / w, vh / h); };
  function fit(force) {
    if (!S.size || !(force || S.fitted)) return;
    const [vw, vh] = vpSize(), k = fitK();
    S.view = {k, x: (vw - S.size[0] * k) / 2, y: (vh - S.size[1] * k) / 2}; S.fitted = true; paint();
  }
  function paint() {
    cancelAnimationFrame(S.raf);
    S.raf = requestAnimationFrame(() => {
      const {x, y, k} = S.view, t = `translate(${x}px,${y}px) scale(${k})`;
      for (const w of worlds()) w.style.transform = t;
      $('.tv-stage')?.style.setProperty('--k', k);
    });
  }
  function zoomAt(f, cx, cy) {
    const {x, y, k} = S.view, lo = fitK() * .5, nk = Math.min(Math.max(k * f, lo), 48), r = nk / k;
    S.view = {k: nk, x: cx - (cx - x) * r, y: cy - (cy - y) * r}; S.fitted = false; paint();
  }
  function wireStage(stage) {
    let drag = null;
    stage.addEventListener('pointerdown', e => {
      const vp = e.target.closest('.tv-vp'); if (!vp || e.button) return;
      drag = {id: e.pointerId, x: e.clientX, y: e.clientY, ox: S.view.x, oy: S.view.y, moved: false, vp};
      vp.setPointerCapture(e.pointerId); vp.classList.add('grabbing');
    });
    stage.addEventListener('pointermove', e => {
      if (!drag || e.pointerId !== drag.id) return;
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 4) drag.moved = true;
      if (drag.moved) { S.view = {...S.view, x: drag.ox + dx, y: drag.oy + dy}; S.fitted = false; paint(); }
    });
    const end = e => {
      if (!drag || e.pointerId !== drag.id) return;
      const d = drag; drag = null; d.vp.classList.remove('grabbing');
      if (!d.moved && e.type === 'pointerup' && S.pick) pickAt(d.vp, e);
    };
    stage.addEventListener('pointerup', end); stage.addEventListener('pointercancel', end);
    stage.addEventListener('wheel', e => {
      const vp = e.target.closest('.tv-vp'); if (!vp) return;
      e.preventDefault();
      const r = vp.getBoundingClientRect();
      zoomAt(Math.exp(-e.deltaY * (e.ctrlKey ? .01 : .0015)), e.clientX - r.left, e.clientY - r.top);
    }, {passive: false});
    stage.addEventListener('keydown', e => {
      if (!e.target.classList.contains('tv-vp')) return;
      const [vw, vh] = vpSize(), step = 60, K = e.key;
      if (K === 'ArrowLeft') S.view.x += step; else if (K === 'ArrowRight') S.view.x -= step;
      else if (K === 'ArrowUp') S.view.y += step; else if (K === 'ArrowDown') S.view.y -= step;
      else if (K === '+' || K === '=') return zoomAt(1.25, vw / 2, vh / 2), e.preventDefault();
      else if (K === '-' || K === '_') return zoomAt(.8, vw / 2, vh / 2), e.preventDefault();
      else if (K === '0') { S.fitted = true; fit(true); return e.preventDefault(); }
      else if (K === ' ' && (S.mode === 'flicker' || S.mode === 'timelapse')) { togglePlay(); return e.preventDefault(); }
      else if (K === '[' || K === ']') { step_(K === ']' ? 1 : -1); return e.preventDefault(); }
      else return;
      S.fitted = false; paint(); e.preventDefault();
    });
  }
  wireStage($('.tv-body'));
  new ResizeObserver(() => fit()).observe(host);

  // ---- overlays ----------------------------------------------------------
  const rawOverlay = o => {
    if (!S.overlayData.has(o.id)) S.overlayData.set(o.id, fetch(`/data/temporal/${S.doc.id}/${o.url}`, {cache: 'no-cache'})
      .then(r => { if (!r.ok) throw Error('HTTP ' + r.status); return r.json(); }).catch(e => ({__error: e.message})));
    return S.overlayData.get(o.id);
  };
  // sn7-changes/v1 lists ids; the polygons come from the scene's per-frame footprint overlay.
  async function changePolygons(raw, fid) {
    const fp = (S.scene.overlays || []).find(x => x.kind === 'polygons'), fr = raw.frames?.[fid];
    if (!fp) return {error: 'No footprint overlay to resolve change ids'};
    const doc = await rawOverlay(fp); if (doc.__error) return {error: doc.__error};
    const prev = S.frames[S.frames.findIndex(f => f.id === fid) - 1]?.id, out = [];
    if (!fr) return {polygons: out};
    const pick = (frame, ids, cls) => { const set = new Set(ids || []); for (const p of polygonsOf(doc, S.scene, fp.coordinate_space || 'pixel', frame).polygons || []) if (set.has(p.id)) out.push({...p, cls}); };
    pick(fid, fr.added, 'added'); pick(fid, fr.reappeared, 'reappeared'); if (prev) pick(prev, fr.removed, 'removed');
    return {polygons: out};
  }
  async function overlayPolygons(o, fid) {
    const raw = await rawOverlay(o);
    if (raw.__error) return {error: raw.__error};
    return o.kind === 'ids' ? changePolygons(raw, fid) : polygonsOf(raw, S.scene, o.coordinate_space || 'pixel', fid);
  }
  async function drawOverlaysAll() {
    const gen = S.gen, scene = S.scene, classes = S.legend, errors = S.errs;
    for (const o of (scene.overlays || []).filter(x => x.kind === 'polygons' || x.kind === 'ids')) {
      for (const layer of [...host.querySelectorAll('.tv-layer')]) {
        const f = S.frames[Number(layer.dataset.idx)];
        if (o.frame_ids && !o.frame_ids.includes(f.id)) continue;
        const g = layer.querySelector('.ov');
        if (g.querySelector(`[data-ov="${CSS.escape(o.id)}"]`)) continue;
        const data = await overlayPolygons(o, f.id); if (gen !== S.gen) return;
        if (data.error) { errors.add(`${o.title || o.id}: ${data.error}`); continue; }
        if (!data.polygons.length && o.kind === 'polygons') errors.add(`${o.title || o.id}: no polygons in ${f.id} (none annotated)`);
        if (g.querySelector(`[data-ov="${CSS.escape(o.id)}"]`)) continue;
        const group = document.createElementNS('http://www.w3.org/2000/svg', 'g');
        group.dataset.ov = o.id; group.classList.toggle('off', !S.overlayOn.has(o.id));
        const byClass = new Map();
        for (const p of data.polygons) (byClass.get(p.cls) || byClass.set(p.cls, []).get(p.cls)).push(...p.rings);
        for (const [cls, rings] of byClass) {
          const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
          const colored = (o.color_by === 'damage' && DAMAGE[cls]) || (o.kind === 'ids' && CHANGE[cls]);
          path.setAttribute('d', pathData(rings)); path.setAttribute('fill-rule', 'evenodd');
          path.style.setProperty('--c', colored || PLAIN);
          if (o.color_by === 'damage') classes.add(cls); else if (o.kind === 'ids') classes.add('change:' + cls);
          group.append(path);
        }
        g.append(group);
      }
    }
    const key = c => c.startsWith('change:') ? [`${c.slice(7)} vs previous frame`, CHANGE[c.slice(7)]] : [c, DAMAGE[c] || '#9aa7b0'];
    $('.tv-legend').innerHTML = (classes.size ? `<span class="note">Legend</span>${[...classes].sort().map(c => { const [l, col] = key(c); return `<span class="tv-key"><i style="background:${col}"></i>${esc(l)}</span>`; }).join('')}` : '') + [...errors].map(e => `<span class="tv-warn-inline">${esc(e)}</span>`).join('');
  }
  function toggleOverlay(id, on) {
    on ? S.overlayOn.add(id) : S.overlayOn.delete(id);
    host.querySelectorAll(`[data-ov="${CSS.escape(id)}"]`).forEach(g => g.classList.toggle('off', !on));
  }

  // ---- playback ----------------------------------------------------------
  function stop() { S.playing = false; clearTimeout(S.timer); }
  function schedule() {
    clearTimeout(S.timer);
    if (!S.playing) return;
    const every = S.mode === 'flicker' ? 1000 / S.rate : 1000 / S.fps;
    S.timer = setTimeout(() => {
      if (!S.playing || !host.isConnected) return;
      if (S.mode === 'flicker') S.shown = S.shown === 'a' ? 'b' : 'a';
      else S.tl = (S.tl + 1) % S.frames.length;
      tickUi(); schedule();
    }, every);
  }
  function tickUi() {
    if (S.mode === 'timelapse') {
      const w = $('.tv-world');
      if (w) { const l = layerFor(S.tl); if (!l.isConnected) { w.append(l); sizeWorlds(); drawOverlaysAll(); drawProbeMarks(); } layerFor((S.tl + 1) % S.frames.length); }
      const r = $('[data-bind="tl"]'); if (r) { r.value = S.tl; r.setAttribute('aria-valuetext', dateLabel(S.frames[S.tl])); }
      const o = $('[data-out="tl"]'); if (o) o.textContent = dateLabel(S.frames[S.tl]);
    } else { const t = $('[data-act="toggle"]'); if (t) t.textContent = `Show ${S.shown === 'a' ? 'B' : 'A'}`; }
    applyShown(); drawMeta();
  }
  function togglePlay() { S.playing = !S.playing; if (S.mode === 'timelapse') { const w = $('.tv-world'); if (w) { w.append(layerFor(S.tl)); } } schedule(); drawControls(); }
  function step_(d) {
    if (S.mode === 'timelapse') { S.tl = (S.tl + d + S.frames.length) % S.frames.length; tickUi(); }
    else if (S.mode === 'flicker') { S.shown = S.shown === 'a' ? 'b' : 'a'; tickUi(); drawControls(); }
    else { S.b = (S.b + d + S.frames.length) % S.frames.length; drawTimeline(); drawControls(); drawStage(); drawMeta(); drawProbe(); }
  }
  function setMode(m) {
    stop(); S.mode = m; S.fitted = true;
    $('.tv-stage').dataset.mode = m;
    drawControls(); drawStage(); drawMeta(); drawProbe();
  }
  function setFrames(a, b) {
    if (a !== undefined) S.a = a; if (b !== undefined) S.b = b;
    drawTimeline(); drawControls(); drawStage(); drawMeta(); drawProbe();
  }

  // ---- metadata ------------------------------------------------------------
  function drawMeta() {
    const idxs = S.mode === 'timelapse' ? [S.tl] : S.a === S.b ? [S.a] : [S.a, S.b], sc = S.scene, nr = x => x === undefined || x === null || x === '' ? '<span class="muted">not recorded</span>' : esc(x);
    const row = (k, v) => `<dt>${k}</dt><dd>${v}</dd>`;
    const card = (i, label) => {
      const f = S.frames[i], link = web(f.source_url);
      return `<article class="tv-meta-card"><h3>${label ? label + ' · ' : ''}${esc(dateLabel(f))} <small>${esc(f.id)}</small></h3><dl>
        ${row('Date', f.date ? `${esc(f.date)} <span class="tv-tag">${esc(f.date_precision || 'precision not stated')}</span>` : '<span class="tv-unknown">unknown</span>')}
        ${row('Date source', nr(f.date_source))}${f.captured_at ? row('Captured at', esc(f.captured_at)) : ''}
        ${row('Source', nr(S.doc.source))}${row('Sensor', nr(f.sensor))}${row('GSD', num(f.gsd_m) ? esc(f.gsd_m.toFixed(3)) + ' m' : nr(null))}
        ${row('SHA-256', f.sha256 ? `<code title="${esc(f.sha256)}">${esc(f.sha256.slice(0, 16))}…</code>` : nr(null))}
        ${row('Source URL', link ? `<a href="${esc(link)}" target="_blank" rel="noopener noreferrer">${esc(f.source_url)}</a>` : nr(f.source_url))}
        ${row('Fetched', nr(f.fetched_at))}
        ${row('Registration', registered() ? 'georeferenced-identical (shared pixel grid)' : `<span class="tv-warn-inline">${esc(sc.registration || 'not stated')} — not pixel-registered</span>`)}
      </dl></article>`;
    };
    $('.tv-meta').innerHTML = idxs.map((i, n) => card(i, S.mode === 'timelapse' ? '' : n ? 'B' : 'A')).join('') + `<p class="note">Scene: ${esc(sc.title || sc.id)} · size ${sc.size ? sc.size.join('×') : 'unknown'} · CRS ${esc(sc.crs || 'none')} · ${sc.bounds ? 'bounds ' + esc(sc.bounds.join(', ')) : 'no bounds'}</p>`;
  }

  // ---- probing ---------------------------------------------------------------
  async function loadProbes(gen) {
    const entries = MODELS.map(([k, l, c]) => ({key: k, label: l, color: c, url: `probes/${S.scene.id}/${k}.json`}));
    await Promise.all(entries.map(async e => {
      try {
        const r = await fetch(`/data/temporal/${S.doc.id}/${e.url}`, {cache: 'no-cache'});
        if (gen !== S.gen) return;
        if (r.status === 404) { S.probes[e.key] = {...e, status: 'none'}; return; }
        if (!r.ok) throw Error('HTTP ' + r.status);
        const d = await r.json();
        if (d?.schema !== 'temporal-probe/v1' || !Array.isArray(d.landmarks) || !Array.isArray(d.frames)) throw Error('not a temporal-probe/v1 file');
        if (d.scene !== S.scene.id) throw Error('scene mismatch');
        const tols = Array.isArray(d.tolerances_px) ? d.tolerances_px : [];
        S.probes[e.key] = {...e, label: d.model_info?.name || e.label, status: 'ok', doc: d, tols, tol: num(d.primary_tolerance_px) ? d.primary_tolerance_px : tols[0] ?? null};
        S.probeOn.add(e.key);
      } catch (err) { if (gen === S.gen) S.probes[e.key] = {...e, status: 'invalid', error: err.message}; }
    }));
    if (gen !== S.gen) return;
    S.probeKeys = entries.map(e => e.key);
    drawProbe(); drawProbeMarks();
  }
  const probeList = () => (S.probeKeys || Object.keys(S.probes)).map(k => S.probes[k]).filter(Boolean);
  const loaded = () => probeList().filter(p => p.status === 'ok');
  const landmarks = () => {
    const m = new Map();
    for (const p of loaded()) for (const it of p.doc.landmarks) if (!m.has(it.id) && Array.isArray(it.xy)) m.set(it.id, {id: it.id, xy: it.xy, stratum: it.stratum, custom: false});
    return m;
  };
  const framesOf = p => p.doc.frames.filter(f => !f.control);
  const resultsOf = (p, frameId) => new Map((p.doc.frames.find(f => f.frame === frameId)?.predictions || []).map(r => [r.id, r]));
  const lived = (p, r) => (r.survived_at && p.tol !== null && p.tol in r.survived_at) ? r.survived_at[p.tol] === true : r.survived === true;
  const probeAnchor = () => loaded()[0]?.doc.anchor_frame || S.scene.anchor_frame || S.frames[anchorIndex()].id;

  function drawProbeMarks() {
    const svgNS = 'http://www.w3.org/2000/svg', anchor = probeAnchor(), lms = landmarks();
    const mk = (tag, attrs, cls) => { const e = document.createElementNS(svgNS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (cls) e.setAttribute('class', cls); return e; };
    for (const layer of host.querySelectorAll('.tv-layer')) {
      const g = layer.querySelector('.probe'); if (!g) continue;
      g.replaceChildren();
      const f = S.frames[Number(layer.dataset.idx)];
      if (f.id === anchor) {
        for (const l of lms.values()) g.append(mk('circle', {cx: l.xy[0], cy: l.xy[1]}, 'lm' + (l.id === S.focus ? ' focus' : '')));
        for (const c of S.custom) g.append(mk('circle', {cx: c.xy[0], cy: c.xy[1]}, 'lm custom'));
        continue;
      }
      for (const p of loaded()) {
        if (!S.probeOn.has(p.key)) continue;
        for (const [id, r] of resultsOf(p, f.id)) {
          if (!Array.isArray(r.xy)) continue;
          const truth = Array.isArray(r.expected_xy) ? r.expected_xy : null;
          if (truth) g.append(mk('line', {x1: r.xy[0], y1: r.xy[1], x2: truth[0], y2: truth[1]}, 'err'));
          const d = mk('circle', {cx: r.xy[0], cy: r.xy[1]}, 'pred' + (lived(p, r) ? '' : ' lost') + (id === S.focus ? ' focus' : ''));
          d.style.setProperty('--c', p.color);
          g.append(d);
        }
      }
    }
  }
  function pickAt(vp, e) {
    const layer = [...vp.querySelectorAll('.tv-layer')].filter(l => !l.classList.contains('is-off')).find(l => S.frames[Number(l.dataset.idx)].id === probeAnchor()) || vp.querySelector('.tv-layer');
    const aId = probeAnchor();
    if (!layer || S.frames[Number(layer.dataset.idx)].id !== aId) { S.pickMsg = `Landmarks are picked on the anchor frame (${aId}). Show it in a pane first.`; drawProbe(); return; }
    const r = vp.getBoundingClientRect(), x = (e.clientX - r.left - S.view.x) / S.view.k, y = (e.clientY - r.top - S.view.y) / S.view.k;
    if (!S.size || x < 0 || y < 0 || x > S.size[0] || y > S.size[1]) return;
    S.pickMsg = ''; S.custom.push({id: 'U' + (S.custom.length + 1), xy: [Math.round(x), Math.round(y)]});
    drawProbeMarks(); drawProbe();
  }
  function suggestGrid(n) {
    if (!S.size) return;
    S.custom = [];
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) S.custom.push({id: `G${j * n + i}`, xy: [Math.round((i + .5) * S.size[0] / n), Math.round((j + .5) * S.size[1] / n)]});
    drawProbeMarks(); drawProbe();
  }

  const survivors = (p, fr) => fr.predictions.filter(r => lived(p, r)).length;
  function survivalChart(models) {
    const W = 560, H = 190, L = 40, R = 14, T = 12, B = 44, pos = positions(S.frames, S.spaced);
    const px = i => L + pos[i] * (W - L - R), py = v => T + (1 - v) * (H - T - B);
    const aId = probeAnchor();
    const lines = models.map(p => {
      const total = p.doc.landmarks.length;
      const pts = S.frames.map((f, i) => {
        const fr = framesOf(p).find(x => x.frame === f.id);
        return fr && total ? {i, n: survivors(p, fr), total, f} : null;
      }).filter(Boolean);
      return `<g style="--c:${p.color}"><polyline class="sv-line" points="${pts.map(q => `${px(q.i).toFixed(1)},${py(q.n / q.total).toFixed(1)}`).join(' ')}"/>${pts.map(q => `<circle class="sv-dot" cx="${px(q.i).toFixed(1)}" cy="${py(q.n / q.total).toFixed(1)}" r="4"><title>${esc(p.label)} · ${esc(dateLabel(q.f))}: ${q.n}/${q.total} survived at ${p.tol} px</title></circle>`).join('')}</g>`;
    }).join('');
    return `<svg class="sv-plot" viewBox="0 0 ${W} ${H}" role="img" aria-label="Landmark survival versus acquisition time per model">
      ${[0, .5, 1].map(v => `<line x1="${L}" x2="${W - R}" y1="${py(v)}" y2="${py(v)}"/><text x="${L - 6}" y="${py(v) + 3}" text-anchor="end">${v * 100}%</text>`).join('')}
      ${S.frames.map((f, i) => `<text x="${px(i)}" y="${H - 24 + (i % 2) * 12}" text-anchor="middle"${f.id === aId ? ' class="anchor"' : ''}>${esc(dateLabel(f))}</text>`).join('')}${lines}</svg>`;
  }
  const median = a => { const s = a.filter(num).sort((x, y) => x - y); return s.length ? (s.length % 2 ? s[(s.length - 1) / 2] : (s[s.length / 2 - 1] + s[s.length / 2]) / 2) : null; };

  function drawProbe() {
    const box = $('.tv-probe-body'); if (!box) return;
    keep(() => {
      const ok = loaded(), all = probeList(), aId = probeAnchor();
      const status = all.length ? `<ul class="tv-models">${all.map(p => `<li style="--c:${p.color}"><i></i>${ok.includes(p) ? `<label class="tv-check"><input type="checkbox" data-k="pm-${esc(p.key)}" data-bind="probe" data-id="${esc(p.key)}"${S.probeOn.has(p.key) ? ' checked' : ''}> ${esc(p.label)}</label> <span class="note">${p.doc.landmarks.length} landmarks</span>${p.tols.length ? `<label class="tv-tol">Tolerance <select data-k="tol-${esc(p.key)}" data-bind="tol" data-id="${esc(p.key)}">${p.tols.map(t => `<option value="${t}"${t === p.tol ? ' selected' : ''}>${t} px</option>`).join('')}</select></label>` : ''}` : `${esc(p.label)} <span class="note">${p.status === 'none' ? 'no results yet' : 'invalid file: ' + esc(p.error)}</span>`}</li>`).join('')}</ul>` : '<p class="note">Looking for probe results…</p>';
      const tools = `<div class="tv-row"><label class="tv-check"><input type="checkbox" data-k="pick" data-bind="pick"${S.pick ? ' checked' : ''}> Pick landmarks on the anchor frame (${esc(aId)})</label>
        <button type="button" class="shell-btn" data-act="grid" data-n="4" data-k="grid">Suggest 4×4 grid</button>${S.custom.length ? `<button type="button" class="shell-btn" data-act="clear" data-k="clear">Clear ${S.custom.length}</button><button type="button" class="shell-btn" data-act="copy" data-k="copy">Copy landmarks JSON</button>` : ''}</div>
        ${S.pickMsg ? `<p class="tv-warn-inline" role="status">${esc(S.pickMsg)}</p>` : ''}
        ${S.custom.length ? `<p class="note">${S.custom.length} custom landmark${S.custom.length > 1 ? 's' : ''} (dashed) have <b>no model results</b>: probing runs offline on a landmark set fixed before models run. Export the set for the probing backend.</p>` : ''}`;
      let results;
      if (!ok.length) results = `<div class="empty"><strong>No probe results yet</strong>Nothing has been run for this scene. Results appear when <code>/data/temporal/${esc(S.doc.id)}/probes/${esc(S.scene.id)}/&lt;model&gt;.json</code> (roma-v2, dinov2, gageo) exist; none are simulated here.</div>`;
      else {
        const lms = [...landmarks().values()], models = ok.filter(p => S.probeOn.has(p.key));
        const sel = lms.find(l => l.id === S.focus), first = ok[0].doc;
        const later = S.frames.filter(f => f.id !== aId);
        results = `${models.length ? survivalChart(models) : '<p class="note">Enable a model to plot its survival curve.</p>'}
          <p class="note">Survival = share of all landmarks whose prediction lies within the selected tolerance of the expected position. Anchor frame: <b>${esc(aId)}</b>. Dashed lines join each prediction to its expected position, which comes from annotations and never from the model. ${first.selection_rule ? 'Landmarks: ' + esc(first.selection_rule) : ''}</p>
          <div class="table-wrap"><table class="shell-table"><thead><tr><th scope="col">Frame</th>${ok.map(p => `<th scope="col">${esc(p.label)}</th>`).join('')}</tr></thead><tbody>${later.map(f => `<tr><th scope="row">${esc(dateLabel(f))} <small>${esc(f.id)}</small></th>${ok.map(p => {
            const fr = framesOf(p).find(x => x.frame === f.id); if (!fr) return '<td class="muted">no result</td>';
            const med = median(fr.predictions.map(r => r.error_px));
            return `<td>${survivors(p, fr)}/${p.doc.landmarks.length} survived${med === null ? '' : `<small>median error ${med.toFixed(1)} px</small>`}</td>`; }).join('')}</tr>`).join('')}</tbody></table></div>
          <label class="tv-range">Inspect landmark<select data-k="focus" data-bind="focus"><option value="">None</option>${lms.map(l => `<option value="${esc(l.id)}"${l.id === S.focus ? ' selected' : ''}>${esc(l.id)}${l.stratum ? ' · ' + esc(l.stratum) : ''} (${Math.round(l.xy[0])}, ${Math.round(l.xy[1])})</option>`).join('')}</select></label>
          ${sel ? `<div class="table-wrap"><table class="shell-table"><thead><tr><th scope="col">Frame</th>${ok.map(p => `<th scope="col">${esc(p.label)}</th>`).join('')}</tr></thead><tbody>${later.map(f => `<tr><th scope="row">${esc(dateLabel(f))}</th>${ok.map(p => { const r = resultsOf(p, f.id).get(sel.id); if (!r) return '<td class="muted">no result</td>'; return `<td>${Array.isArray(r.xy) ? `(${r.xy.map(v => Math.round(v)).join(', ')})` : 'no prediction'}<small>${num(r.error_px) ? r.error_px.toFixed(1) + ' px' : 'error n/a'}${num(r.confidence) ? ' · conf ' + r.confidence.toFixed(2) : ''} · ${lived(p, r) ? 'survived' : 'lost'}${r.inside_image === false ? ' · outside image' : ''}</small>${r.expected_basis ? `<small>expected: ${esc(r.expected_basis)}</small>` : ''}</td>`; }).join('')}</tr>`).join('')}</tbody></table></div>` : ''}`;
      }
      box.innerHTML = status + tools + results;
    });
  }

  // ---- events ------------------------------------------------------------
  const body = host;
  body.addEventListener('click', e => {
    const b = e.target.closest('[data-act]'); if (!b) return;
    const act = b.dataset.act, i = Number(b.dataset.i);
    if (act === 'tick') { if (e.shiftKey) setFrames(i); else if (S.mode === 'timelapse') { S.tl = i; applyShown(); drawTimeline(); drawControls(); drawMeta(); tickUi(); } else setFrames(undefined, i); }
    else if (act === 'set-a') setFrames(i);
    else if (act === 'mode') setMode(b.dataset.mode);
    else if (act === 'play') togglePlay();
    else if (act === 'toggle') { S.shown = S.shown === 'a' ? 'b' : 'a'; tickUi(); drawControls(); }
    else if (act === 'step') step_(Number(b.dataset.d));
    else if (act === 'zoom') { const [vw, vh] = vpSize(); zoomAt(Number(b.dataset.d), vw / 2, vh / 2); }
    else if (act === 'fit') { S.fitted = true; fit(true); }
    else if (act === 'grid') suggestGrid(Number(b.dataset.n));
    else if (act === 'clear') { S.custom = []; drawProbeMarks(); drawProbe(); }
    else if (act === 'copy') {
      const text = JSON.stringify({scene: S.scene.id, anchor_frame: probeAnchor(), selection_rule: S.custom.every(c => c.id[0] === 'G') ? 'viewer 4x4 grid' : 'manual picks on anchor frame', items: S.custom}, null, 1);
      navigator.clipboard?.writeText(text).then(() => { b.textContent = 'Copied'; }, () => { b.textContent = 'Copy failed'; });
    }
  });
  body.addEventListener('input', e => {
    const bind = e.target.dataset.bind;
    if (bind === 'swipe') { S.swipe = Number(e.target.value); e.target.setAttribute('aria-valuetext', `${S.swipe}% of image shows frame A`); applyShown(); }
    else if (bind === 'rate') { S.rate = Number(e.target.value); const o = $('[data-out="rate"]'); if (o) o.textContent = S.rate + ' Hz'; if (S.playing) schedule(); }
    else if (bind === 'tl') { S.tl = Number(e.target.value); const w = $('.tv-world'); if (w) w.append(layerFor(S.tl)); sizeWorlds(); drawOverlaysAll(); drawProbeMarks(); tickUi(); }
  });
  body.addEventListener('change', e => {
    const t = e.target, bind = t.dataset.bind; if (!bind) return;
    if (bind === 'collection') opts.go?.(t.value, '');
    else if (bind === 'scene') opts.go?.(S.doc.id, t.value);
    else if (bind === 'a') setFrames(Number(t.value));
    else if (bind === 'b') setFrames(undefined, Number(t.value));
    else if (bind === 'spaced') { S.spaced = t.checked; drawTimeline(); if (loaded().length) drawProbe(); }
    else if (bind === 'fps') { S.fps = Number(t.value); if (S.playing) schedule(); }
    else if (bind === 'overlay') toggleOverlay(t.dataset.id, t.checked);
    else if (bind === 'probe') { t.checked ? S.probeOn.add(t.dataset.id) : S.probeOn.delete(t.dataset.id); drawProbe(); drawProbeMarks(); }
    else if (bind === 'pick') { S.pick = t.checked; $('.tv-stage')?.classList.toggle('picking', S.pick); }
    else if (bind === 'tol') { S.probes[t.dataset.id].tol = Number(t.value); drawProbe(); drawProbeMarks(); }
    else if (bind === 'focus') { S.focus = t.value; drawProbeMarks(); drawProbe(); }
  });

  const api = {update, destroy() { S.gen++; stop(); host.replaceChildren(); }};
  return api;
}
