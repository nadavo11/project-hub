(() => {
    'use strict';
    const API = '/api/log';
    const SVG = 'http://www.w3.org/2000/svg';
    const KINDS = {
        direction: 'Direction', 'prior-art': 'Prior art', method: 'Method', intervention: 'Intervention', experiment: 'Experiment',
        diagnosis: 'Diagnosis', insight: 'Insight', decision: 'Decision', correction: 'Correction',
    };
    const KIND_GLYPH = { direction: '◎', 'prior-art': '❝', method: '▶', intervention: 'Δ', experiment: '▦', diagnosis: '⌕', insight: '◆', decision: '⚑', correction: '↺' };
    const STATUSES = { proposed: 'Proposed', running: 'Running', done: 'Done', abandoned: 'Abandoned' };
    const EVIDENCE = { proposed: 'Proposed', preliminary: 'Preliminary', supported: 'Supported', inconclusive: 'Inconclusive', contradicted: 'Contradicted', superseded: 'Superseded' };
    const VERDICTS = { CONTINUE: 'Continue', ITERATE: 'Iterate', INCONCLUSIVE: 'Inconclusive', 'NO-GO': 'No-go' };
    const RELATIONS = {
        builds_on: 'builds on', implements: 'implements', modifies: 'modifies', evaluates: 'evaluates', compares_to: 'compares to',
        diagnoses: 'diagnoses', supports: 'supports', contradicts: 'contradicts', supersedes: 'supersedes', corrects: 'corrects', motivates: 'motivates',
    };
    const RELATION_BACK = {
        builds_on: 'built on by', implements: 'implemented by', modifies: 'modified by', evaluates: 'evaluated by', compares_to: 'compared by',
        diagnoses: 'diagnosed by', supports: 'supported by', contradicts: 'contradicted by', supersedes: 'superseded by', corrects: 'corrected by', motivates: 'motivated',
    };
    // Eleven relations collapse into three visual edge families; the exact relation is in each edge's tooltip and the report.
    const EDGE_FAMILY = {
        builds_on: 'build', implements: 'build', modifies: 'build', motivates: 'build',
        evaluates: 'test', compares_to: 'test', diagnoses: 'test', supports: 'test',
        contradicts: 'against', supersedes: 'against', corrects: 'against',
    };
    const FAMILY_LABEL = { build: 'builds on · implements · modifies · motivates', test: 'evaluates · compares · diagnoses · supports', against: 'contradicts · supersedes · corrects' };
    const SUBSCRIPT = id => String(id).replace(/^I(\d+)$/, (_, n) => 'I' + [...n].map(d => '₀₁₂₃₄₅₆₇₈₉'[d]).join(''));
    const MAX_GRAPH = 400;
    const root = document.getElementById('tab-log');
    const store = {
        get(key, fallback) { try { return JSON.parse(localStorage.getItem('hub:log-' + key)) ?? fallback; } catch { return fallback; } },
        set(key, value) { try { localStorage.setItem('hub:log-' + key, JSON.stringify(value)); } catch { /* private mode */ } },
    };
    const filters = { q: '', project: '', kind: '', evidence: '', ...store.get('filters', {}) };
    const LAYOUTS = [['graph', 'Graph'], ['timeline', 'Timeline'], ['catalog', 'Catalog']];
    let layout = store.get('layout', 'graph');
    if (layout === 'list') layout = 'timeline';
    if (!LAYOUTS.some(([key]) => key === layout)) layout = 'graph';
    let zoom = store.get('zoom', 1);
    let entries = [], loaded = false, busy = false, route = null, detail = null, ui = null, editing = false, toastTimer = 0;

    const me = () => { try { return JSON.parse(localStorage.getItem('hub:name')) || 'Guest'; } catch { return 'Guest'; } };
    function el(tag, className = '', text, attrs = {}) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined && text !== null) node.textContent = text;
        for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
        return node;
    }
    function svg(tag, attrs = {}, text) {
        const node = document.createElementNS(SVG, tag);
        for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
        if (text !== undefined) node.textContent = text;
        return node;
    }
    function button(text, className, action, attrs) {
        const node = el('button', className || 'btn', text, { type: 'button', ...attrs });
        if (action) node.addEventListener('click', action);
        return node;
    }
    function select(options, value, onChange, label, blank) {
        const node = el('select', 'iss-select', undefined, { 'aria-label': label });
        if (blank !== undefined) node.append(new Option(blank, ''));
        for (const [key, text] of Object.entries(options)) node.append(new Option(text, key));
        node.value = value;
        node.addEventListener('change', () => onChange(node.value));
        return node;
    }
    function ago(stamp) {
        const seconds = Math.max(0, (Date.now() - Date.parse(stamp)) / 1000);
        for (const [size, unit] of [[86400 * 30, 'mo'], [86400, 'd'], [3600, 'h'], [60, 'm']]) {
            if (seconds >= size) return `${Math.floor(seconds / size)}${unit} ago`;
        }
        return 'just now';
    }
    const when = stamp => el('time', '', ago(stamp), { datetime: stamp, title: new Date(stamp).toLocaleString() });
    const hueOf = id => (id ? window.HubProjects.hue(id) : 220);
    const projectName = id => (id ? window.HubProjects.nameOf(id) : 'No project');
    const byNumber = number => entries.find(entry => entry.number === number);
    const safeHttp = url => { try { const u = new URL(url); return ['http:', 'https:'].includes(u.protocol) ? u.href : null; } catch { return null; } };
    function markdown(text) {
        return typeof hubMarkdown !== 'undefined' ? hubMarkdown.render(text || '') : el('p', '', text || '');
    }
    function logLink(number, extra) {
        const entry = byNumber(number);
        const a = el('a', 'log-ref', `log#${number}`, { href: `#log/${number}` });
        const wrap = el('span', 'log-ref-wrap');
        wrap.append(a);
        if (entry) wrap.append(' ', el('span', 'log-ref-title', entry.title));
        if (extra) wrap.prepend(el('span', 'log-rel', extra + ' '));
        return wrap;
    }
    function pill(kind, value, labels) {
        const title = { kind: 'Entry type', status: 'Completion status', evidence: 'Evidence status', verdict: 'Research verdict' }[kind];
        return el('span', `log-pill ${kind}-${value}`, `${kind === 'kind' ? KIND_GLYPH[value] + ' ' : ''}${labels[value] || value}`, title ? { title } : {});
    }
    const evidencePill = entry => pill('evidence', entry.evidence || 'proposed', EVIDENCE);
    const verdictPill = entry => (entry.verdict ? pill('verdict', entry.verdict, VERDICTS) : null);
    function toast(message, isError) {
        let node = document.getElementById('logToast');
        if (!node) { node = el('div', 'iss-toast', undefined, { id: 'logToast', role: 'status', 'aria-live': 'polite' }); document.body.append(node); }
        node.textContent = message;
        node.classList.toggle('error', Boolean(isError));
        node.classList.add('show');
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => node.classList.remove('show'), isError ? 6000 : 2500);
    }
    async function api(path, method = 'GET', body) {
        let response;
        try {
            response = await fetch(API + path, {
                method, headers: body ? { 'Content-Type': 'application/json' } : {},
                body: body ? JSON.stringify({ actor: me(), ...body }) : undefined,
            });
        } catch { throw new Error('Could not reach the server. Check your connection and retry.'); }
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw Object.assign(new Error(data.error || 'Request failed.'), { status: response.status, current: data.current });
        return data;
    }

    // ---- data ----
    async function load() {
        if (busy) return;
        busy = true;
        try {
            const data = await api('');
            const before = JSON.stringify(entries);
            entries = data.entries;
            const first = !loaded;
            loaded = true;
            if (root.hidden) return;
            if (first || before !== JSON.stringify(entries)) {
                if (!ui) show(); else { paintCanvas(); paintSummary(); }
                if (route && detail && byNumber(route)?.rev !== detail.rev) await openDetail(route, true);
            }
        } catch (error) {
            if (!root.hidden && !loaded) {
                root.replaceChildren(el('div', 'empty-state', error.message), button('Retry', 'btn btn-primary', load));
            }
        } finally { busy = false; }
    }
    function visible() {
        const needle = filters.q.trim().toLowerCase();
        return entries.filter(entry => (!filters.project || (entry.project || '') === (filters.project === '__none' ? '' : filters.project))
            && (!filters.kind || entry.kind === filters.kind)
            && (!filters.evidence || entry.evidence === filters.evidence)
            && (!needle || `log#${entry.number} ${entry.title} ${entry.summary} ${entry.direction} ${(entry.tags || []).join(' ')} ${entry.verdict} ${projectName(entry.project)} ${entry.author}`.toLowerCase().includes(needle)));
    }
    function lineage(number) {
        const up = new Set(), down = new Set();
        const children = new Map();
        for (const entry of entries) for (const parent of entry.parents) {
            if (!children.has(parent.number)) children.set(parent.number, []);
            children.get(parent.number).push(entry.number);
        }
        const walk = (start, next, seen) => {
            const stack = [start];
            while (stack.length) for (const n of next(stack.pop())) if (!seen.has(n)) { seen.add(n); stack.push(n); }
        };
        walk(number, n => (byNumber(n)?.parents || []).map(p => p.number), up);
        walk(number, n => children.get(n) || [], down);
        return { up, down };
    }

    // ---- layered DAG layout (shared by the research graph and Mermaid diagrams) ----
    function layered(ids, edges, sizeOf, { gapX = 70, gapY = 22, vertical = false } = {}) {
        const parents = new Map(ids.map(id => [id, []])), kids = new Map(ids.map(id => [id, []]));
        for (const e of edges) if (parents.has(e.to) && kids.has(e.from) && e.from !== e.to) { parents.get(e.to).push(e.from); kids.get(e.from).push(e.to); }
        const layer = new Map(), visiting = new Set();
        const depth = id => {
            if (layer.has(id)) return layer.get(id);
            if (visiting.has(id)) return 0;
            visiting.add(id);
            const value = parents.get(id).reduce((max, p) => Math.max(max, depth(p) + 1), 0);
            visiting.delete(id);
            layer.set(id, value);
            return value;
        };
        ids.forEach(depth);
        const layers = [];
        ids.forEach(id => { (layers[layer.get(id)] ||= []).push(id); });
        const pos = new Map();
        const index = () => layers.forEach(row => row.forEach((id, i) => pos.set(id, i)));
        index();
        const bary = (id, near) => { const list = near.get(id).filter(n => pos.has(n)); return list.length ? list.reduce((s, n) => s + pos.get(n), 0) / list.length : pos.get(id); };
        for (let sweep = 0; sweep < 4; sweep++) {
            const order = sweep % 2 ? [...layers.keys()].reverse() : [...layers.keys()];
            for (const k of order) {
                const near = sweep % 2 ? kids : parents;
                const row = layers[k];
                const score = new Map(row.map(id => [id, bary(id, near)]));
                row.sort((a, b) => score.get(a) - score.get(b));
                row.forEach((id, i) => pos.set(id, i));
            }
        }
        const coords = new Map();
        let along = 0, span = 0;
        const extents = layers.map(row => row.reduce((sum, id) => sum + (vertical ? sizeOf(id).w : sizeOf(id).h) + (vertical ? gapX / 2 : gapY), 0));
        const widest = Math.max(0, ...extents);
        layers.forEach((row, k) => {
            const depthSize = Math.max(...row.map(id => (vertical ? sizeOf(id).h : sizeOf(id).w)));
            let cross = (widest - extents[k]) / 2;
            for (const id of row) {
                const s = sizeOf(id);
                coords.set(id, vertical ? { x: cross, y: along, ...s } : { x: along, y: cross, ...s });
                cross += (vertical ? s.w + gapX / 2 : s.h + gapY);
            }
            along += depthSize + (vertical ? gapY * 2 : gapX);
            span = Math.max(span, cross);
        });
        const width = vertical ? widest : along - gapX;
        const height = vertical ? along - gapY * 2 : widest;
        return { coords, width: Math.max(width, 1), height: Math.max(height, 1) };
    }
    function edgePath(a, b, vertical) {
        if (vertical) {
            const x1 = a.x + a.w / 2, y1 = a.y + a.h, x2 = b.x + b.w / 2, y2 = b.y, mid = (y1 + y2) / 2;
            return `M${x1},${y1} C${x1},${mid} ${x2},${mid} ${x2},${y2}`;
        }
        const x1 = a.x + a.w, y1 = a.y + a.h / 2, x2 = b.x, y2 = b.y + b.h / 2, mid = (x1 + x2) / 2;
        return `M${x1},${y1} C${mid},${y1} ${mid},${y2} ${x2},${y2}`;
    }
    function wrap(text, width, maxLines) {
        const words = String(text).split(/\s+/).filter(Boolean), lines = [];
        let line = '';
        for (const word of words) {
            if ((line + ' ' + word).trim().length > width && line) { lines.push(line); line = word; } else line = (line + ' ' + word).trim();
        }
        if (line) lines.push(line);
        if (lines.length > maxLines) { lines.length = maxLines; lines[maxLines - 1] = lines[maxLines - 1].replace(/.{0,2}$/, '…'); }
        return lines.map(l => (l.length > width + 2 ? l.slice(0, width) + '…' : l));
    }
    function arrowDefs(id) {
        const defs = svg('defs');
        const marker = svg('marker', { id, viewBox: '0 0 10 10', refX: '9', refY: '5', markerWidth: '7', markerHeight: '7', orient: 'auto-start-reverse' });
        marker.append(svg('path', { d: 'M0,0 L10,5 L0,10 z', class: 'log-arrow' }));
        defs.append(marker);
        return defs;
    }

    // ---- page shell ----
    function show() {
        const parts = location.hash.slice(1).split('/');
        if (parts[0] !== 'log') return;
        const target = parts[1] === 'new' || parts[1] === 'protocol' ? parts[1] : /^\d+$/.test(parts[1] || '') ? Number(parts[1]) : null;
        if (!ui) buildShell();
        route = target;
        root.dataset.detail = String(route !== null);
        paintCanvas();
        if (route === 'new') renderForm(null);
        else if (route === 'protocol') { detail = null; editing = false; renderProtocol(); }
        else if (route !== null) openDetail(route);
        else { detail = null; editing = false; paintEmptyReport(); }
    }
    function buildShell() {
        root.replaceChildren();
        const bar = el('div', 'log-bar');
        const heading = el('div', 'log-heading');
        heading.append(el('h2', '', 'Research log'), el('p', 'log-summary', '', { id: 'logSummary', 'aria-live': 'polite' }));
        const search = el('input', 'iss-search', undefined, { type: 'search', placeholder: 'Search the log…', 'aria-label': 'Search the research log' });
        search.value = filters.q;
        search.addEventListener('input', () => { filters.q = search.value; saveFilters(); paintCanvas(); paintSummary(); });
        const seg = el('div', 'seg', undefined, { role: 'group', 'aria-label': 'Log view' });
        for (const [key, label] of LAYOUTS) {
            seg.append(button(label, 'seg-btn', () => { layout = key; store.set('layout', key); seg.querySelectorAll('.seg-btn').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.layout === key))); paintCanvas(); }, { 'data-layout': key, 'aria-pressed': String(layout === key) }));
        }
        const filterRow = el('div', 'log-filters', undefined, { role: 'group', 'aria-label': 'Filters' });
        const projects = Object.fromEntries([['__none', 'No project'], ...window.HubProjects.all().map(p => [p.id, p.name])]);
        filterRow.append(
            select(projects, filters.project, v => { filters.project = v; saveFilters(); paintCanvas(); paintSummary(); }, 'Filter by project', 'All projects'),
            select(KINDS, filters.kind, v => { filters.kind = v; saveFilters(); paintCanvas(); paintSummary(); }, 'Filter by kind', 'All kinds'),
            select(EVIDENCE, filters.evidence, v => { filters.evidence = v; saveFilters(); paintCanvas(); paintSummary(); }, 'Filter by evidence status', 'All evidence'),
        );
        const body = el('div', 'log-body');
        const canvas = el('section', 'log-canvas', undefined, { 'aria-label': 'Research lineage' });
        const report = el('section', 'log-report', undefined, { 'aria-label': 'Log entry report', tabindex: '-1' });
        body.append(canvas, report);
        const protocol = el('a', 'btn btn-secondary', 'Protocol', { href: '#log/protocol', title: 'How agents must document research in this log' });
        bar.append(heading, search, filterRow, seg, protocol, button('New entry', 'btn btn-primary', () => go('#log/new')));
        root.append(bar, body);
        ui = { canvas, report, summary: heading.querySelector('#logSummary') };
        paintSummary();
    }
    function saveFilters() { store.set('filters', { project: filters.project, kind: filters.kind, evidence: filters.evidence, q: filters.q }); }
    function paintSummary() {
        if (!ui) return;
        const shown = visible().length;
        const projects = new Set(entries.map(e => e.project).filter(Boolean)).size;
        ui.summary.textContent = !entries.length ? 'No entries yet'
            : `${shown === entries.length ? entries.length : `${shown} of ${entries.length}`} entries · ${projects} project${projects === 1 ? '' : 's'}`;
    }
    function go(hash) { if (location.hash === hash) show(); else location.hash = hash; }

    // ---- graph and list ----
    function paintCanvas() {
        if (!ui) return;
        hidePeek();
        const keep = ui.canvas.querySelector('.log-scroll');
        const scroll = keep ? [keep.scrollLeft, keep.scrollTop] : null;
        ui.canvas.replaceChildren();
        if (!loaded) { ui.canvas.append(el('div', 'empty-state', 'Loading the research log…')); return; }
        if (!entries.length) { ui.canvas.append(emptyState()); return; }
        const rows = visible();
        if (!rows.length) {
            const box = el('div', 'empty-state');
            box.append(el('p', '', 'No entries match these filters.'), button('Clear filters', 'btn', clearFilters));
            ui.canvas.append(box);
            return;
        }
        if (layout === 'timeline') paintList(rows); else if (layout === 'catalog') paintCatalog(rows); else paintGraph(rows, scroll);
    }
    function clearFilters() {
        Object.assign(filters, { q: '', project: '', kind: '', evidence: '' });
        saveFilters(); ui = null; show();
    }
    function emptyState() {
        const box = el('div', 'empty-state log-empty');
        box.append(
            el('h3', '', 'Nothing logged yet'),
            el('p', '', 'Every research direction, method, intervention, experiment, insight and decision gets a report here, linked to the work it builds on. Agents file entries with a log-json block in their final reply, following the protocol; you can also add one by hand.'),
            button('New entry', 'btn btn-primary', () => go('#log/new')), ' ', el('a', 'btn btn-secondary', 'Read the protocol', { href: '#log/protocol' }),
        );
        return box;
    }
    function paintGraph(rows, scroll) {
        const truncated = rows.length > MAX_GRAPH;
        const shown = truncated ? rows.slice(-MAX_GRAPH) : rows;
        const ids = shown.map(entry => entry.number);
        const idSet = new Set(ids);
        const edges = [];
        for (const entry of shown) for (const parent of entry.parents) {
            if (idSet.has(parent.number)) edges.push({ from: parent.number, to: entry.number, relation: parent.relation, block: parent.block || '' });
        }
        const W = 188, TEASER = 92, H = 144;
        const { coords, width, height } = layered(ids, edges, () => ({ w: W, h: H }), { gapX: 44, gapY: 26, vertical: true });
        const pad = 16;
        const selected = typeof route === 'number' && idSet.has(route) ? route : null;
        const family = selected ? lineage(selected) : null;
        const tools = el('div', 'log-graph-tools');
        const legend = el('div', 'log-legend', undefined, { 'aria-hidden': 'true' });
        for (const [family, label] of Object.entries(FAMILY_LABEL)) {
            const item = el('span', 'log-legend-item');
            const sample = svg('svg', { width: '26', height: '8', viewBox: '0 0 26 8' });
            sample.append(svg('line', { x1: '0', y1: '4', x2: '26', y2: '4', class: `log-edge fam-${family}` }));
            item.append(sample, label);
            legend.append(item);
        }
        const zoomBox = el('div', 'log-zoom', undefined, { role: 'group', 'aria-label': 'Zoom' });
        const setZoom = value => { zoom = Math.min(1.6, Math.max(0.35, Math.round(value * 100) / 100)); store.set('zoom', zoom); paintCanvas(); };
        zoomBox.append(
            button('−', 'icon-btn', () => setZoom(zoom - 0.15), { 'aria-label': 'Zoom out' }),
            button(`${Math.round(zoom * 100)}%`, 'link-btn log-zoom-level', () => setZoom(1), { 'aria-label': 'Reset zoom to 100%' }),
            button('+', 'icon-btn', () => setZoom(zoom + 0.15), { 'aria-label': 'Zoom in' }),
            button('Fit', 'link-btn', () => { const box = ui.canvas.clientWidth - 24; setZoom(Math.min(1, box / (width + pad * 2))); }, { 'aria-label': 'Fit graph to width' }),
        );
        tools.append(legend, zoomBox);
        ui.canvas.append(tools);
        if (truncated) ui.canvas.append(el('p', 'iss-hint', `Showing the newest ${MAX_GRAPH} of ${rows.length} matching entries. Filter by project to see the rest.`));
        const scroller = el('div', 'log-scroll');
        const graph = svg('svg', {
            class: 'log-graph', width: String((width + pad * 2) * zoom), height: String((height + pad * 2) * zoom),
            viewBox: `${-pad} ${-pad} ${width + pad * 2} ${height + pad * 2}`, role: 'group',
            'aria-label': `Research lineage graph with ${ids.length} entries. Use Tab to move between entries and Enter to open one; the List view offers the same entries as a list.`,
        });
        const defs = arrowDefs('logArrow');
        const glow = svg('linearGradient', { id: 'logCardGlow', x1: '0', y1: '0', x2: '1', y2: '1' });
        glow.append(svg('stop', { offset: '0', 'stop-color': '#fff', 'stop-opacity': '.16' }), svg('stop', { offset: '.7', 'stop-color': '#fff', 'stop-opacity': '0' }));
        defs.append(glow);
        graph.append(defs);
        const edgeLayer = svg('g', { class: 'log-edges' });
        for (const edge of edges) {
            const a = coords.get(edge.from), b = coords.get(edge.to);
            const on = family && (edge.to === selected ? true : edge.from === selected ? true : (family.up.has(edge.from) && (family.up.has(edge.to) || edge.to === selected)) || (family.down.has(edge.to) && (family.down.has(edge.from) || edge.from === selected)));
            const path = svg('path', { d: edgePath(a, b, true), class: `log-edge fam-${EDGE_FAMILY[edge.relation] || 'build'} rel-${edge.relation}${family ? (on ? ' on' : ' dim') : ''}`, 'marker-end': 'url(#logArrow)' });
            path.append(svg('title', {}, `log#${edge.to} ${RELATIONS[edge.relation] || edge.relation} log#${edge.from}${edge.block ? ` (at ${edge.block})` : ''}`));
            edgeLayer.append(path);
        }
        graph.append(edgeLayer);
        for (const entry of shown) {
            const c = coords.get(entry.number);
            const state = !family ? '' : entry.number === selected ? ' selected' : family.up.has(entry.number) ? ' ancestor' : family.down.has(entry.number) ? ' descendant' : ' dim';
            const node = svg('g', {
                class: `log-node kind-${entry.kind} status-${entry.status} evidence-${entry.evidence}${state}`, transform: `translate(${c.x},${c.y})`, tabindex: '0', role: 'link',
                'data-number': String(entry.number), style: `--node-hue:${hueOf(entry.project)}`,
                'aria-label': `log#${entry.number}: ${entry.title}. ${KINDS[entry.kind] || entry.kind}, evidence ${EVIDENCE[entry.evidence] || entry.evidence}, ${STATUSES[entry.status] || entry.status}${entry.verdict ? `, verdict ${VERDICTS[entry.verdict]}` : ''}, ${projectName(entry.project)}.${state === ' ancestor' ? ' Ancestor of the selected entry.' : state === ' descendant' ? ' Descendant of the selected entry.' : ''}`,
            });
            node.append(svg('rect', { class: 'log-node-box', width: String(W), height: String(H), rx: '14' }));
            node.append(svg('clipPath', { id: `logClip${entry.number}` }, undefined));
            node.lastChild.append(svg('rect', { width: String(W), height: String(TEASER), rx: '14' }));
            const art = svg('g', { 'clip-path': `url(#logClip${entry.number})`, class: 'log-card-art' });
            art.append(svg('rect', { class: 'log-card-tile', width: String(W), height: String(TEASER) }));
            art.append(svg('rect', { class: 'log-card-glow', width: String(W), height: String(TEASER) }));
            if (!miniFlow(entry, art, W, TEASER)) art.append(svg('text', { class: 'log-card-glyph', x: String(W / 2), y: String(TEASER / 2 + 14), 'text-anchor': 'middle' }, KIND_GLYPH[entry.kind] || '•'));
            node.append(art);
            node.append(svg('text', { class: 'log-card-kind', x: '10', y: '17' }, `${KIND_GLYPH[entry.kind] || '•'} ${KINDS[entry.kind] || entry.kind}`));
            if (entry.verdict) node.append(svg('text', { class: `log-node-verdict verdict-${entry.verdict}`, x: String(W - 10), y: '17', 'text-anchor': 'end' }, VERDICTS[entry.verdict].toUpperCase()));
            node.append(svg('circle', { class: 'log-card-dot', cx: String(W - 14), cy: String(TEASER + 16), r: '4.5' }));
            wrap(entry.title, 24, 2).forEach((line, i) => node.append(svg('text', { class: 'log-node-title', x: '12', y: String(TEASER + 20 + i * 16) }, line)));
            node.addEventListener('mouseenter', () => peek(entry, node));
            node.addEventListener('mouseleave', hidePeek);
            node.addEventListener('focus', () => peek(entry, node));
            node.addEventListener('blur', hidePeek);
            node.addEventListener('click', () => go(`#log/${entry.number}`));
            node.addEventListener('keydown', event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); go(`#log/${entry.number}`); } });
            graph.append(node);
        }
        scroller.append(graph);
        scroller.addEventListener('scroll', hidePeek, { passive: true });
        ui.canvas.append(scroller);
        if (scroll) [scroller.scrollLeft, scroller.scrollTop] = scroll;
        if (selected && !scroll) {
            const c = coords.get(selected);
            requestAnimationFrame(() => {
                scroller.scrollLeft = Math.max(0, (c.x + pad) * zoom - scroller.clientWidth / 2 + W * zoom / 2);
                scroller.scrollTop = Math.max(0, (c.y + pad) * zoom - scroller.clientHeight / 2 + H * zoom / 2);
            });
        }
    }
    // ---- card teaser and hover peek ----
    function miniFlow(entry, into, w, h) {
        const parsed = entry.teaser && parseMermaid(entry.teaser);
        if (!parsed) return false;
        const ids = [...parsed.nodes.keys()].slice(0, 8);
        const set = new Set(ids);
        const edges = parsed.edges.filter(e => set.has(e.from) && set.has(e.to));
        const vertical = ids.length > 4 && ['TB', 'TD', 'BT'].includes(parsed.dir);
        const { coords, width, height } = layered(ids, edges, () => ({ w: 34, h: 14 }), { gapX: 14, gapY: 8, vertical });
        const scale = Math.min(1.3, (w - 36) / width, (h - 34) / height);
        const group = svg('g', { transform: `translate(${(w - width * scale) / 2},${(h - height * scale) / 2 + 8}) scale(${scale})`, class: 'log-card-flow' });
        for (const e of edges) group.append(svg('path', { d: edgePath(coords.get(e.from), coords.get(e.to), vertical), class: 'log-card-link' }));
        for (const id of ids) {
            const c = coords.get(id);
            group.append(svg('rect', { class: `log-card-block${parsed.nodes.get(id).intervene ? ' intervene' : ''}`, x: String(c.x), y: String(c.y), width: String(c.w), height: String(c.h), rx: '4' }));
        }
        into.append(group);
        return true;
    }
    let peekTip = null;
    function hidePeek() { if (peekTip) peekTip.hidden = true; }
    function peek(entry, node) {
        if (!peekTip || !peekTip.isConnected) { peekTip = el('div', 'log-peek', undefined, { role: 'tooltip', 'aria-hidden': 'true' }); document.body.append(peekTip); }
        const tip = peekTip;
        tip.replaceChildren();
        tip.style.setProperty('--node-hue', hueOf(entry.project));
        const meta = [`log#${entry.number}`, KINDS[entry.kind] || entry.kind, STATUSES[entry.status] || entry.status, EVIDENCE[entry.evidence] || entry.evidence];
        tip.append(el('p', 'log-peek-meta', meta.join(' · ')), el('h4', '', entry.title));
        if (entry.verdict) tip.append(el('p', `log-peek-verdict verdict-${entry.verdict}`, `Verdict: ${VERDICTS[entry.verdict]}`));
        if (entry.summary) tip.append(el('p', 'log-peek-summary', entry.summary.length > 420 ? entry.summary.slice(0, 417) + '…' : entry.summary));
        const have = entry.counts || {};
        const counts = [[have.blocks, 'blocks'], [have.interventions, 'interventions'], [have.results, 'result tables'], [have.prior_art, 'prior-art links'], [entry.parents?.length, 'parents']]
            .filter(([n]) => n).map(([n, label]) => `${n} ${label}`);
        if (counts.length) tip.append(el('p', 'log-peek-counts', counts.join(' · ')));
        const foot = [entry.direction || projectName(entry.project), (entry.tags || []).slice(0, 4).map(t => '#' + t).join(' '), entry.author].filter(Boolean).join(' · ');
        tip.append(el('p', 'log-peek-foot', foot));
        tip.hidden = false;
        const box = node.getBoundingClientRect(), tw = tip.offsetWidth, th = tip.offsetHeight;
        let x = box.right + 12;
        if (x + tw > innerWidth - 8) x = Math.max(8, box.left - tw - 12);
        tip.style.left = `${x}px`;
        tip.style.top = `${Math.min(Math.max(8, box.top + box.height / 2 - th / 2), Math.max(8, innerHeight - th - 8))}px`;
    }
    function paintList(rows) {
        const selected = typeof route === 'number' ? route : null;
        const family = selected ? lineage(selected) : null;
        const list = el('ol', 'log-list', undefined, { 'aria-label': 'Research log entries, newest first' });
        let day = '';
        for (const entry of [...rows].sort((a, b) => b.created_at.localeCompare(a.created_at) || b.number - a.number)) {
            const date = new Date(entry.created_at).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
            if (date !== day) { day = date; list.append(el('li', 'log-day', date, { 'aria-hidden': 'true' })); }
            const item = el('li', `log-row${entry.number === selected ? ' selected' : family?.up.has(entry.number) ? ' ancestor' : family?.down.has(entry.number) ? ' descendant' : ''}`);
            item.style.setProperty('--node-hue', hueOf(entry.project));
            const head = el('div', 'log-row-head');
            const link = el('a', 'log-row-title', entry.title, { href: `#log/${entry.number}` });
            if (entry.number === selected) link.setAttribute('aria-current', 'true');
            head.append(el('span', 'log-num', `log#${entry.number}`), link);
            const meta = el('div', 'iss-meta');
            const badge = window.HubProjects.badge(entry.project);
            if (badge) meta.append(badge);
            meta.append(pill('kind', entry.kind, KINDS), evidencePill(entry));
            if (entry.verdict) meta.append(verdictPill(entry));
            if (entry.status !== 'done') meta.append(pill('status', entry.status, STATUSES));
            meta.append(when(entry.updated_at));
            if (family?.up.has(entry.number)) meta.append(el('span', 'log-lineage-tag', 'ancestor'));
            if (family?.down.has(entry.number)) meta.append(el('span', 'log-lineage-tag', 'descendant'));
            item.append(head, meta);
            if (entry.summary) item.append(el('p', 'log-row-summary', entry.summary));
            if (entry.parents.length) {
                const parents = el('p', 'log-row-parents');
                entry.parents.forEach((parent, i) => { if (i) parents.append(' · '); parents.append((RELATIONS[parent.relation] || parent.relation) + ' ', el('a', 'log-ref', `log#${parent.number}`, { href: `#log/${parent.number}` }), parent.block ? ` at ${SUBSCRIPT(parent.block)}` : ''); });
                item.append(parents);
            }
            list.append(item);
        }
        ui.canvas.append(list);
    }

    function paintCatalog(rows) {
        // Grouped by entry type in research order, so methods, experiments and findings are quick to find.
        const box = el('div', 'log-catalog', undefined, { 'aria-label': 'Research log catalog, grouped by type' });
        const selected = typeof route === 'number' ? route : null;
        for (const [kind, label] of Object.entries(KINDS)) {
            const group = rows.filter(entry => entry.kind === kind).sort((a, b) => b.updated_at.localeCompare(a.updated_at));
            if (!group.length) continue;
            const section = el('section', 'log-cat-group');
            const plural = { 'prior-art': 'Prior art', diagnosis: 'Diagnoses' }[kind] || label + 's';
            section.append(el('h3', '', `${KIND_GLYPH[kind]} ${group.length > 1 ? plural : label}`, { 'data-count': String(group.length) }));
            const grid = el('div', 'log-cat-grid');
            for (const entry of group) {
                const card = el('a', `log-card${entry.number === selected ? ' selected' : ''} evidence-${entry.evidence}`, undefined, { href: `#log/${entry.number}` });
                card.style.setProperty('--node-hue', hueOf(entry.project));
                const top = el('div', 'log-card-top');
                top.append(el('span', 'log-num', `log#${entry.number}`), evidencePill(entry));
                if (entry.verdict) top.append(verdictPill(entry));
                card.append(top, el('strong', 'log-card-title', entry.title));
                if (entry.summary) card.append(el('p', 'log-card-summary', entry.summary));
                const foot = el('div', 'log-card-foot');
                foot.append(el('span', '', entry.direction || projectName(entry.project)));
                const facts = [];
                if (entry.counts.blocks) facts.push(`${entry.counts.blocks} blocks`);
                if (entry.counts.interventions) facts.push(`${entry.counts.interventions} intervention pts`);
                if (entry.counts.results) facts.push(`${entry.counts.results} result table${entry.counts.results > 1 ? 's' : ''}`);
                if (facts.length) foot.append(el('span', '', facts.join(' · ')));
                card.append(foot);
                grid.append(card);
            }
            section.append(grid);
            box.append(section);
        }
        ui.canvas.append(box);
    }

    // ---- report ----
    function paintEmptyReport() {
        if (!ui) return;
        const box = el('div', 'log-report-empty');
        box.append(el('h3', '', 'Select an entry'),
            el('p', '', 'Open an entry to read its report: summary, method contract, pipeline, intervention points, results and conclusions. Its ancestors and descendants light up in the graph.'),
            el('a', 'link-btn', 'How entries are documented →', { href: '#log/protocol' }));
        ui.report.replaceChildren(box);
    }
    async function openDetail(number, refresh) {
        if (editing && refresh) { ui.report.querySelector('.log-remote')?.removeAttribute('hidden'); return; }
        if (!refresh) { editing = false; ui.report.replaceChildren(el('div', 'empty-state', 'Loading entry…')); }
        try {
            const data = await api(`/${number}`);
            if (route !== number) return;
            detail = data;
            renderReport();
        } catch (error) {
            if (route !== number) return;
            const box = el('div', 'empty-state');
            box.append(el('p', '', error.status === 404 ? `log#${number} does not exist.` : error.message), el('a', 'back-link', '← Back to the log', { href: '#log' }));
            ui.report.replaceChildren(box);
        }
    }
    function section(title, ...children) {
        const node = el('section', 'log-section', undefined, { 'data-section': title });
        node.append(el('h3', '', title), ...children);
        return node;
    }
    // Splits the narrative body on "## " headings so each part sits where the protocol expects it.
    function splitBody(body) {
        const parts = [{ title: '', text: '' }];
        let fenced = false;
        for (const line of String(body || '').split('\n')) {
            if (/^\s*```/.test(line)) fenced = !fenced;
            const m = !fenced && /^##\s+(.+?)\s*#*\s*$/.exec(line);
            if (m) parts.push({ title: m[1], text: '' }); else parts[parts.length - 1].text += line + '\n';
        }
        return parts.filter(part => part.text.trim() || part.title).map(part => ({ ...part, slot: slotOf(part.title) }));
    }
    function slotOf(title) {
        const t = title.toLowerCase();
        if (!t) return 'preamble';
        if (/^appendix\b/.test(t)) return 'appendix';
        if (/methodolog|protocol|setup|experimental design|evaluation design/.test(t)) return 'methodology';
        if (/motivation|context|background|question|hypothes|why/.test(t)) return 'context';
        if (/conclusion|verdict|next step|outlook/.test(t)) return 'conclusion';
        if (/interpret|discussion|analysis|observation|finding|unknown|implication/.test(t)) return 'interpretation';
        if (/method|mechanism|pipeline|architecture|how it works|algorithm/.test(t)) return 'method';
        return 'other';
    }
    function bulletList(items, className) {
        const list = el('ul', className);
        items.forEach(item => { const li = el('li'); li.append(markdown(item)); list.append(li); });
        return list;
    }
    // Scrolls only the report pane; scrollIntoView would also scroll the page and hide the hub header.
    function scrollReport(node, where = 'start') {
        const pane = ui.report, sticky = pane.querySelector('.log-jump')?.offsetHeight || 0;
        const offset = node.getBoundingClientRect().top - pane.getBoundingClientRect().top + pane.scrollTop;
        const top = where === 'center' ? offset - (pane.clientHeight - node.offsetHeight) / 2 : offset - sticky - 8;
        pane.scrollTo({ top: Math.max(0, top), behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
    }
    function openBlock(id) {
        const card = ui.report.querySelector(`.log-block[data-block="${CSS.escape(id)}"], .log-iv[data-iv="${CSS.escape(id)}"]`);
        if (!card) return;
        if (card.tagName === 'DETAILS') card.open = true;
        scrollReport(card, 'center');
        card.classList.remove('flash'); void card.offsetWidth; card.classList.add('flash');
        (card.querySelector('summary') || card).focus({ preventScroll: true });
    }
    function explorers(entry, ids) {
        return entry.children.filter(child => child.block && ids.includes(child.block));
    }
    function explorerList(items) {
        const list = el('ul', 'log-explored');
        for (const child of items) {
            const li = el('li');
            li.append(logLink(child.number, RELATION_BACK[child.relation] || child.relation), ' ', pill('evidence', child.evidence || 'proposed', EVIDENCE));
            if (child.verdict) li.append(' ', pill('verdict', child.verdict, VERDICTS));
            list.append(li);
        }
        return list;
    }
    function renderContract(contract) {
        const grid = el('div', 'log-contract');
        for (const [key, label] of [['inputs', 'Inputs'], ['outputs', 'Outputs'], ['success_criteria', 'Success criteria']]) {
            const col = el('div', `log-contract-col c-${key}`);
            col.append(el('h4', '', label));
            col.append(contract[key]?.length ? bulletList(contract[key]) : el('p', 'muted', 'Not specified.'));
            grid.append(col);
        }
        return grid;
    }
    function renderBlock(entry, block) {
        const card = el('details', `log-block origin-${block.origin || 'none'}`, undefined, { 'data-block': block.id });
        const head = el('summary', 'log-block-head');
        head.append(el('code', 'log-block-id', block.id), el('strong', '', block.name));
        if (block.origin) head.append(el('span', `log-pill origin-${block.origin}`, block.origin, { title: 'Original, borrowed or modified component' }));
        const ivs = entry.interventions.filter(iv => iv.block === block.id);
        if (ivs.length) head.append(el('span', 'log-block-flags', '⚑ ' + ivs.map(iv => SUBSCRIPT(iv.id)).join(' ')));
        if (block.summary) head.append(el('span', 'log-block-summary', block.summary));
        card.append(head);
        const inner = el('div', 'log-block-body');
        if (block.inputs || block.outputs) {
            const io = el('div', 'log-io');
            for (const [label, value] of [['In', block.inputs], ['Out', block.outputs]]) {
                if (!value) continue;
                const cell = el('div');
                cell.append(el('span', 'log-io-label', label), markdown(value));
                io.append(cell);
            }
            inner.append(io);
        }
        if (block.details) inner.append(markdown(block.details));
        else inner.append(el('p', 'muted', 'No mechanism documented for this block yet.'));
        if (block.source) { const src = el('p', 'log-source'); src.append('Source: ', el('code', 'log-path', block.source)); inner.append(src); }
        if (ivs.length) {
            const row = el('p', 'log-block-ivs');
            row.append('Intervention points: ');
            ivs.forEach((iv, i) => { if (i) row.append(' · '); row.append(button(`${SUBSCRIPT(iv.id)} ${iv.title}`, 'link-btn', () => openBlock(iv.id))); });
            inner.append(row);
        }
        const explored = explorers(entry, [block.id]);
        if (explored.length) inner.append(el('h4', 'log-mini-h', 'Explored by'), explorerList(explored));
        card.append(inner);
        return card;
    }
    function renderIntervention(entry, iv) {
        const card = el('article', `log-iv basis-${iv.basis}`, undefined, { 'data-iv': iv.id, tabindex: '-1' });
        const head = el('div', 'log-iv-head');
        head.append(el('span', 'log-iv-id', SUBSCRIPT(iv.id)));
        const titleBox = el('div', 'log-iv-title');
        titleBox.append(el('strong', '', iv.title));
        const block = entry.blocks.find(b => b.id === iv.block);
        head.append(titleBox, el('span', `log-pill basis-${iv.basis}`, iv.basis === 'established' ? 'established' : 'hypothesis',
            { title: iv.basis === 'established' ? 'Behaviour shown experimentally' : 'Proposed; not yet tested' }));
        card.append(head);
        if (block) { const at = el('div', 'log-iv-at'); at.append('on ', button(block.name, 'link-btn', () => openBlock(block.id))); card.append(at); }
        if (iv.change) card.append(markdown(iv.change));
        if (iv.observable) { const obs = el('div', 'log-iv-obs'); obs.append(el('span', 'log-io-label', 'Observable'), markdown(iv.observable)); card.append(obs); }
        const explored = explorers(entry, [iv.id, ...(iv.block ? [iv.block] : [])]);
        card.append(explored.length ? explorerList(explored) : el('p', 'log-iv-none', 'Not explored yet.'));
        return card;
    }
    // The protocol file is hard-wrapped for agents; join soft-wrapped lines so markdown.js does not render them as breaks.
    function unwrap(md) {
        const block = /^\s*([#>|]|[-*+] |\d+\. |\$\$|```|$)/;
        const out = [];
        let fence = false;
        for (const line of md.split('\n')) {
            if (/^\s*```/.test(line)) fence = !fence;
            const prev = out[out.length - 1];
            if (!fence && prev !== undefined && /^\s*>\s*\S/.test(prev) && /^\s*>\s*\S/.test(line)) { out[out.length - 1] = prev + ' ' + line.replace(/^\s*>\s*/, ''); continue; }
            if (!fence && !/^\s*```/.test(line) && prev !== undefined && prev.trim() && !block.test(line)
                && !/^\s*([#|]|\$\$|```)/.test(prev) && !/^\s*-{3,}\s*$/.test(prev)) out[out.length - 1] = prev + ' ' + line.trim();
            else out.push(line);
        }
        return out.join('\n');
    }
    function renderProtocol() {
        const box = el('article', 'log-doc log-protocol');
        const nav = el('div', 'log-doc-nav');
        nav.append(el('a', 'back-link', '← All entries', { href: '#log' }));
        box.append(nav, el('div', 'empty-state', 'Loading the protocol…'));
        ui.report.replaceChildren(box);
        document.title = 'Research log protocol · Project Hub';
        api('/protocol').then(data => {
            if (route !== 'protocol') return;
            const path = el('p', 'log-source');
            path.append('Agents read this file before finishing research work: ', el('code', 'log-path', data.path));
            box.replaceChildren(nav, path, markdown(unwrap(data.markdown)));
        }).catch(error => { if (route === 'protocol') box.replaceChildren(nav, el('div', 'empty-state', error.message)); });
    }
    function renderReport() {
        const entry = detail;
        const scroll = ui.report.scrollTop;
        const doc = el('article', 'log-doc');
        doc.style.setProperty('--node-hue', hueOf(entry.project));
        const nav = el('div', 'log-doc-nav');
        nav.append(el('a', 'back-link', '← All entries', { href: '#log' }));
        const actions = el('div', 'iss-actions');
        actions.append(button('Edit', 'btn btn-secondary btn-sm', () => renderForm(entry)), button('Delete', 'btn btn-danger btn-sm', remove));
        nav.append(actions);
        const title = el('div', 'dt-title');
        title.append(el('span', 'dt-num', `log#${entry.number}`), el('h2', '', entry.title));
        const meta = el('div', 'iss-meta log-doc-meta');
        const badge = window.HubProjects.badge(entry.project);
        if (badge) meta.append(badge);
        meta.append(pill('kind', entry.kind, KINDS), evidencePill(entry), pill('status', entry.status, STATUSES));
        if (entry.direction) meta.append(el('span', 'log-direction', entry.direction, { title: 'Research direction' }));
        for (const tag of entry.tags || []) meta.append(el('span', 'log-tag', '#' + tag));
        meta.append(el('span', '', `by ${entry.author}`), el('span', '', 'created '), when(entry.created_at));
        if (entry.updated_at !== entry.created_at) meta.append(el('span', '', `· rev ${entry.rev}, updated`), when(entry.updated_at));
        if (entry.thread) {
            meta.append(entry.channel ? el('a', 'log-thread', `agent thread #${entry.thread}`, { href: `#chat/${entry.channel}/thread/${entry.thread}` }) : el('span', '', `agent thread #${entry.thread}`));
        }
        for (const number of entry.issues) meta.append(el('a', 'log-issue', `issue #${number}`, { href: `#issues/${number}` }));
        doc.append(nav, title, meta, el('p', 'log-remote', 'This entry changed while you were editing. Save will fail until you reload it.', { hidden: '' }));
        if (entry.summary || entry.verdict) {
            const lead = el('div', 'log-exec');
            const text = el('div', 'log-exec-text');
            text.append(el('span', 'log-eyebrow', 'Executive summary'));
            if (entry.summary) text.append(el('p', 'log-lead', entry.summary));
            lead.append(text);
            if (entry.verdict) {
                const v = el('div', `log-verdict verdict-${entry.verdict}`, undefined, { title: 'Research verdict, justified in the conclusion' });
                v.append(el('span', 'log-eyebrow', 'Verdict'), el('strong', '', entry.verdict));
                lead.append(v);
            }
            doc.append(lead);
        }
        const jump = el('nav', 'log-jump', undefined, { 'aria-label': 'Report sections' });
        doc.append(jump);
        if (entry.parents.length || entry.children.length) {
            const box = el('div', 'log-lineage');
            const up = el('div');
            up.append(el('h4', '', 'Builds on'));
            const upList = el('ul');
            entry.parents.forEach(p => { const li = el('li'); li.append(logLink(p.number, RELATIONS[p.relation] || p.relation)); if (p.block) li.append(el('span', 'log-rel', ` at ${SUBSCRIPT(p.block)}`)); upList.append(li); });
            up.append(entry.parents.length ? upList : el('p', 'muted', 'A root entry.'));
            const down = el('div');
            down.append(el('h4', '', 'Led to'));
            const downList = el('ul');
            entry.children.forEach(c => { const li = el('li'); li.append(logLink(c.number, RELATION_BACK[c.relation] || c.relation)); if (c.block) li.append(el('span', 'log-rel', ` at ${SUBSCRIPT(c.block)}`)); downList.append(li); });
            down.append(entry.children.length ? downList : el('p', 'muted', 'Nothing builds on this yet.'));
            box.append(up, down);
            doc.append(box);
        }
        const parts = splitBody(entry.body);
        const narrative = slot => parts.filter(part => part.slot === slot).map(part => section(part.title || 'Report', markdown(part.text)));
        doc.append(...narrative('context'));
        if (Object.keys(entry.contract || {}).length) doc.append(section('Method contract', renderContract(entry.contract)));
        const blockIds = new Set(entry.blocks.map(b => b.id));
        const flags = new Map();
        for (const iv of entry.interventions) if (iv.block) flags.set(iv.block, [...(flags.get(iv.block) || []), SUBSCRIPT(iv.id)]);
        if (entry.diagrams.length || entry.blocks.length) {
            const pipeline = section('Pipeline', ...entry.diagrams.map(d => renderDiagram(d, { blocks: blockIds, flags, onNode: openBlock })));
            if (entry.blocks.length) {
                pipeline.append(el('p', 'log-hint', entry.diagrams.length ? 'Click a stage in the diagram or a block below to inspect its inputs, outputs and mechanism.' : 'Open a block to inspect its inputs, outputs and mechanism.'));
                const list = el('div', 'log-blocks');
                entry.blocks.forEach(block => list.append(renderBlock(entry, block)));
                pipeline.append(list);
            }
            doc.append(pipeline);
        }
        doc.append(...narrative('method'), ...narrative('preamble'));
        if (entry.interventions.length || entry.intervention_points.length) {
            const registry = el('div', 'log-ivs');
            entry.interventions.forEach(iv => registry.append(renderIntervention(entry, iv)));
            const box = section('Intervention registry', registry);
            if (entry.intervention_points.length) box.append(bulletList(entry.intervention_points, 'log-intervene'));
            doc.append(box);
        }
        doc.append(...narrative('methodology'));
        if (entry.results.length) doc.append(section('Results', ...entry.results.map(renderTable)));
        doc.append(...narrative('interpretation'), ...narrative('other'));
        if (entry.limitations.length) doc.append(section('Limitations', bulletList(entry.limitations, 'log-limits')));
        doc.append(...narrative('conclusion'));
        if (entry.next_steps.length) {
            const list = el('ol', 'log-next');
            entry.next_steps.forEach(item => { const li = el('li'); li.append(markdown(item)); list.append(li); });
            doc.append(section('Next steps', list));
        }
        const sources = entry.parents.map(p => ({ ...p, node: p.kind ? p : byNumber(p.number) })).filter(p => p.node?.kind === 'prior-art');
        if (entry.prior_art.length || sources.length) {
            const box = [];
            if (sources.length) {
                const nodes = el('ul', 'log-links log-source-nodes');
                for (const p of sources) {
                    const li = el('li');
                    li.append(el('a', 'log-ref', `log#${p.number}`, { href: `#log/${p.number}` }), ' ', el('strong', '', p.node.title),
                        el('span', 'muted', ` — this entry ${RELATIONS[p.relation] || p.relation} it`));
                    nodes.append(li);
                }
                box.push(el('h4', 'log-mini-h', 'Prior-art nodes in the graph'), nodes);
            }
            const list = el('ul', 'log-links');
            for (const item of entry.prior_art) {
                const li = el('li');
                const href = safeHttp(item.url);
                li.append(href ? el('a', '', item.title, { href, target: '_blank', rel: 'noopener noreferrer' }) : el('span', '', item.title));
                if (item.note) li.append(el('span', 'muted', ` — ${item.note}`));
                list.append(li);
            }
            if (entry.prior_art.length) { if (sources.length) box.push(el('h4', 'log-mini-h', 'Sources')); box.push(list); }
            doc.append(section('Prior art & provenance', ...box));
        }
        if (entry.artifacts.length) {
            const list = el('ul', 'log-links');
            for (const item of entry.artifacts) {
                const li = el('li');
                const href = safeHttp(item.path);
                li.append(el('strong', '', item.label), ' ');
                li.append(href ? el('a', '', item.path, { href, target: '_blank', rel: 'noopener noreferrer' }) : el('code', 'log-path', item.path));
                list.append(li);
            }
            doc.append(section('Artifacts', list));
        }
        // Appendices hold incremental follow-ups; they stay collapsed at the end so the main report reads cleanly.
        const appendices = parts.filter(part => part.slot === 'appendix');
        if (appendices.length) {
            doc.append(section('Appendices', ...appendices.map(part => {
                const box = el('details', 'log-appendix');
                const body = el('div', 'log-appendix-body');
                body.append(markdown(part.text));
                box.append(el('summary', '', part.title), body);
                return box;
            })));
        }
        doc.append(renderHistory(entry), renderComments(entry));
        const sections = [...doc.querySelectorAll(':scope > .log-section')];
        if (sections.length > 2) {
            for (const node of sections) {
                const name = node.dataset.section.replace(/^Discussion.*/, 'Discussion');
                jump.append(button(name, 'log-jump-btn', () => scrollReport(node)));
            }
        } else jump.remove();
        ui.report.replaceChildren(doc);
        ui.report.scrollTop = scroll;
        document.title = `log#${entry.number} ${entry.title} · Project Hub`;
    }
    function renderTable(table) {
        const box = el('figure', 'log-table');
        if (table.title) box.append(el('figcaption', '', table.title));
        const wrapBox = el('div', 'md-table-wrap');
        const t = el('table', 'md-table');
        const head = el('tr');
        table.columns.forEach(c => head.append(el('th', '', c, { scope: 'col' })));
        const thead = el('thead'); thead.append(head);
        const tbody = el('tbody');
        for (const row of table.rows) {
            const tr = el('tr');
            table.columns.forEach((_, i) => {
                const value = row[i];
                const numeric = typeof value === 'number' || (typeof value === 'string' && /^[-+±~≈<>]?\s*\d[\d,]*(\.\d+)?\s*(%|px|ms|s|MiB|GB)?$/.test(value.trim()));
                const td = el('td', numeric ? 'num' : value === null || value === undefined ? 'missing' : '');
                if (value === null || value === undefined) td.textContent = '—';
                else if (typeof value === 'number' || typeof value === 'boolean') td.textContent = String(value);
                else { const md = markdown(String(value)); const inner = md.childElementCount === 1 && md.firstElementChild.tagName === 'P' ? md.firstElementChild : md; td.append(...(inner.childNodes.length ? [...inner.childNodes] : [String(value)])); }
                tr.append(td);
            });
            tbody.append(tr);
        }
        t.append(thead, tbody);
        wrapBox.append(t);
        box.append(wrapBox);
        if (table.note) box.append(el('p', 'log-note', table.note));
        if (table.source) box.append(el('p', 'log-source', `Source: ${table.source}`));
        return box;
    }
    function renderDiagram(diagram, hooks) {
        const box = el('figure', 'log-diagram');
        if (diagram.title) box.append(el('figcaption', '', diagram.title));
        if (diagram.format === 'image') {
            const img = el('img', '', undefined, { src: '/log-assets/' + diagram.path.split('/').map(encodeURIComponent).join('/'), alt: diagram.caption || diagram.title || 'Diagram', loading: 'lazy' });
            const frame = el('div', 'log-diagram-frame'); frame.append(img); box.append(frame);
        } else {
            const graph = mermaid(diagram.source, (ui?.report?.clientWidth || 0) - 70, hooks);
            const frame = el('div', 'log-diagram-frame');
            frame.append(graph || el('p', 'iss-hint', 'This diagram type is not supported by the built-in renderer; its source is shown below.'));
            box.append(frame);
            const source = el('details', 'log-source-box');
            source.append(el('summary', '', 'Diagram source'));
            const pre = el('pre', 'md-pre'); pre.append(el('code', '', diagram.source));
            source.append(pre);
            if (!graph) source.open = true;
            box.append(source);
        }
        if (diagram.caption) box.append(el('p', 'log-note', diagram.caption));
        return box;
    }
    function renderHistory(entry) {
        const box = el('details', 'log-history');
        box.append(el('summary', '', `History (${entry.history.length} revision${entry.history.length === 1 ? '' : 's'})`));
        const list = el('ol', 'timeline');
        for (const item of [...entry.history].reverse()) {
            const li = el('li', 'tl-event');
            li.append(el('strong', '', item.actor), ` rev ${item.rev}: `, item.changed[0] === 'created' ? 'created the entry' : `changed ${item.changed.join(', ')}`, item.note ? ` (${item.note})` : '', ' ', when(item.at));
            const previous = Object.entries(item.previous || {});
            if (previous.length) {
                const more = el('details', 'log-previous');
                more.append(el('summary', '', 'Previous values'));
                const pre = el('pre', 'md-pre');
                pre.append(el('code', '', previous.map(([key, value]) => `${key}: ${typeof value === 'string' ? value : JSON.stringify(value, null, 1)}`).join('\n\n').slice(0, 20000)));
                more.append(pre);
                li.append(more);
            }
            list.append(li);
        }
        box.append(list);
        return box;
    }
    function renderComments(entry) {
        const box = section(`Discussion (${entry.comments.length})`);
        const list = el('ul', 'timeline');
        for (const comment of entry.comments) {
            const li = el('li', 'tl-comment');
            const head = el('div', 'dt-box-head');
            const by = el('span'); by.append(el('strong', '', comment.author), ' ', when(comment.created_at));
            head.append(by);
            if (comment.author === me()) head.append(button('Delete', 'link-btn danger', async () => {
                if (!confirm('Delete this comment?')) return;
                try { await api(`/${entry.number}/comments/${comment.id}`, 'DELETE'); openDetail(entry.number, true); } catch (error) { toast(error.message, true); }
            }));
            li.append(head, markdown(comment.text));
            list.append(li);
        }
        const form = el('form', 'comment-form');
        const area = el('textarea', 'iss-input', undefined, { rows: '3', maxlength: '10000', 'aria-label': 'Add a comment', placeholder: 'Add an observation, question or decision…' });
        const send = el('button', 'btn btn-primary btn-sm', 'Comment', { type: 'submit' });
        form.append(area, send);
        form.addEventListener('submit', async event => {
            event.preventDefault();
            if (!area.value.trim()) return;
            send.disabled = true;
            try { await api(`/${entry.number}/comments`, 'POST', { text: area.value }); area.value = ''; await openDetail(entry.number, true); } catch (error) { toast(error.message, true); } finally { send.disabled = false; }
        });
        box.append(list, form);
        return box;
    }
    async function remove() {
        if (!confirm(`Delete log#${detail.number}? Its history is deleted with it.`)) return;
        try { await api(`/${detail.number}`, 'DELETE'); toast(`Deleted log#${detail.number}.`); entries = entries.filter(e => e.number !== detail.number); go('#log'); load(); } catch (error) { toast(error.message, true); }
    }

    // ---- operator form ----
    function parseParents(text) {
        return text.split(/[,\s]+/).filter(Boolean).map(token => {
            const [head, block = ''] = token.split('@');
            const [ref, relation = 'builds_on'] = head.split(':');
            return { number: Number(ref.replace(/^(log)?#/i, '')), relation, block };
        });
    }
    function renderForm(entry) {
        editing = true;
        const form = el('form', 'iss-form log-form');
        const error = el('p', 'iss-error', undefined, { role: 'alert', hidden: '' });
        const field = (label, input, hint) => { const f = el('label', 'iss-field'); f.append(el('span', 'iss-label', label), input); if (hint) f.append(el('span', 'iss-hint', hint)); return f; };
        const titleInput = el('input', 'iss-input', undefined, { maxlength: '200', required: '' }); titleInput.value = entry?.title || '';
        const summary = el('textarea', 'iss-input', undefined, { rows: '3', maxlength: '1500' }); summary.value = entry?.summary || '';
        const direction = el('input', 'iss-input', undefined, { maxlength: '120', placeholder: 'e.g. Cross-view matching', list: 'logDirections' });
        direction.value = entry?.direction || '';
        const directions = el('datalist', '', undefined, { id: 'logDirections' });
        [...new Set(entries.map(e => e.direction).filter(Boolean))].forEach(d => directions.append(new Option(d)));
        const tags = el('input', 'iss-input', undefined, { placeholder: 'comma separated' }); tags.value = (entry?.tags || []).join(', ');
        const STRUCTURED = ['contract', 'blocks', 'interventions', 'results', 'diagrams', 'limitations', 'next_steps', 'prior_art', 'artifacts', 'intervention_points'];
        const structured = el('textarea', 'iss-input log-json-input', undefined, { rows: '14', spellcheck: 'false', 'aria-label': 'Structured fields as JSON' });
        structured.value = JSON.stringify(Object.fromEntries(STRUCTURED.map(key => [key, entry?.[key] ?? (key === 'contract' ? {} : [])])), null, 2);
        const body = el('textarea', 'iss-input iss-body', undefined, { rows: '12', maxlength: '60000' }); body.value = entry?.body || '';
        let kind = entry?.kind || 'method', status = entry?.status || 'proposed', evidence = entry?.evidence || 'proposed', verdict = entry?.verdict || '', project = entry?.project || '';
        const parents = el('input', 'iss-input', undefined, { placeholder: 'e.g. 3, 5:modifies' });
        parents.value = (entry?.parents || []).map(p => (p.relation === 'builds_on' ? String(p.number) : `${p.number}:${p.relation}`) + (p.block ? `@${p.block}` : '')).join(', ');
        const grid = el('div', 'iss-grid');
        grid.append(
            field('Kind', select(KINDS, kind, v => { kind = v; }, 'Kind')),
            field('Status', select(STATUSES, status, v => { status = v; }, 'Status')),
            field('Evidence', select(EVIDENCE, evidence, v => { evidence = v; }, 'Evidence status')),
            field('Verdict', select(VERDICTS, verdict, v => { verdict = v; }, 'Verdict', 'None')),
            field('Project', window.HubProjects.select(project, v => { project = v; }, 'Project for this entry')),
            field('Direction', direction),
        );
        const advanced = el('details', 'log-advanced');
        advanced.append(el('summary', '', 'Structured fields (JSON): contract, blocks, interventions, results…'),
            field('', structured, 'Same schema as the log-json block in the protocol. LaTeX backslashes must be escaped (\\frac).'));
        form.append(
            el('h2', '', entry ? `Edit log#${entry.number}` : 'New log entry'),
            field('Title', titleInput), grid, directions, field('Tags', tags), field('Summary', summary, 'Executive summary: question, what we did, what we learned, implication.'),
            field('Builds on', parents, `Entry numbers, comma separated. Add :relation (${Object.keys(RELATIONS).join(', ')}) and @I2 to target a block or intervention point.`),
            field('Report (markdown)', body, 'Use ## Motivation, ## Methodology, ## Interpretation and ## Conclusion headings; $LaTeX$ and tables render.'),
            advanced,
            el('p', 'log-remote', 'This entry changed while you were editing. Saving will report a conflict; copy your edits, then reload it.', { hidden: '' }),
            error,
        );
        const actions = el('div', 'iss-actions');
        const save = el('button', 'btn btn-primary', entry ? 'Save changes' : 'Create entry', { type: 'submit' });
        actions.append(save, button('Cancel', 'btn btn-secondary', () => { editing = false; if (entry) renderReport(); else go('#log'); }));
        form.append(actions);
        form.addEventListener('submit', async event => {
            event.preventDefault();
            error.hidden = true;
            let extra;
            try { extra = JSON.parse(structured.value || '{}'); } catch (failure) { error.textContent = `Structured fields are not valid JSON: ${failure.message}`; error.hidden = false; advanced.open = true; return; }
            if (!extra || typeof extra !== 'object' || Array.isArray(extra)) { error.textContent = 'Structured fields must be a JSON object.'; error.hidden = false; return; }
            const picked = Object.fromEntries(STRUCTURED.filter(key => key in extra).map(key => [key, extra[key]]));
            const payload = {
                ...picked, title: titleInput.value, summary: summary.value, body: body.value, kind, status, evidence, verdict, project,
                direction: direction.value, tags: tags.value.split(',').map(t => t.trim()).filter(Boolean), parents: parseParents(parents.value),
            };
            if (payload.parents.some(p => !Number.isInteger(p.number))) { error.textContent = 'Builds on must list entry numbers such as 3, 5:modifies or 5:evaluates@I2.'; error.hidden = false; return; }
            save.disabled = true;
            try {
                const result = entry ? await api(`/${entry.number}`, 'PATCH', { ...payload, rev: entry.rev }) : await api('', 'POST', payload);
                editing = false;
                toast(entry ? `Saved log#${result.number}.` : `Created log#${result.number}.`);
                await load();
                if (entry) { detail = result; renderReport(); paintCanvas(); } else go(`#log/${result.number}`);
            } catch (failure) {
                error.textContent = failure.status === 409 ? `${failure.message} Your edits are still here; copy them, then reload the entry.` : failure.message;
                error.hidden = false;
            } finally { save.disabled = false; }
        });
        ui.report.replaceChildren(form);
        titleInput.focus();
    }

    // ---- Mermaid flowchart subset (rendered natively; no third-party script runs) ----
    const SHAPES = [['((', '))', 'circle'], ['([', '])', 'stadium'], ['[[', ']]', 'subroutine'], ['[(', ')]', 'db'], ['{{', '}}', 'hex'], ['[', ']', 'rect'], ['(', ')', 'round'], ['{', '}', 'diamond'], ['>', ']', 'flag']];
    function parseMermaid(source) {
        const lines = [];
        for (const raw of String(source).replace(/%%.*$/gm, '').split('\n')) {
            let depth = 0, quoted = false, start = 0;
            for (let i = 0; i < raw.length; i++) {
                const c = raw[i];
                if (c === '"') quoted = !quoted;
                else if (!quoted && '[({'.includes(c)) depth++;
                else if (!quoted && '])}'.includes(c)) depth = Math.max(0, depth - 1);
                else if (c === ';' && !quoted && depth === 0) { lines.push(raw.slice(start, i)); start = i + 1; }
            }
            lines.push(raw.slice(start));
        }
        for (let i = lines.length - 1; i >= 0; i--) { lines[i] = lines[i].trim(); if (!lines[i]) lines.splice(i, 1); }
        const header = /^(flowchart|graph)\b\s*(LR|RL|TB|TD|BT)?/i.exec(lines[0] || '');
        if (!header) return null;
        const dir = (header[2] || 'TB').toUpperCase();
        const nodes = new Map(), edges = [], marked = new Set(), interveneClasses = new Set(['intervene', 'intervention']);
        const node = (id, label, shape, cls) => {
            const existing = nodes.get(id) || { id, label: id, shape: 'rect', intervene: false };
            if (label !== undefined) { existing.label = label; existing.shape = shape; }
            if (cls && interveneClasses.has(cls)) existing.intervene = true;
            nodes.set(id, existing);
            return id;
        };
        const cleanLabel = text => text.trim().replace(/^"(.*)"$/s, '$1').replace(/<br\s*\/?>/gi, '\n').replace(/<[^>]*>/g, '');
        function readNode(text) {
            const m = /^([A-Za-z0-9_][\w-]*)/.exec(text);
            if (!m) return null;
            let rest = text.slice(m[0].length), label, shape;
            for (const [open, close, name] of SHAPES) {
                if (rest.startsWith(open)) {
                    const end = rest.indexOf(close, open.length);
                    if (end < 0) return null;
                    label = cleanLabel(rest.slice(open.length, end)); shape = name;
                    rest = rest.slice(end + close.length);
                    break;
                }
            }
            let cls;
            const c = /^:::([\w-]+)/.exec(rest);
            if (c) { cls = c[1]; rest = rest.slice(c[0].length); }
            return { id: node(m[1], label, shape, cls), rest: rest.trimStart() };
        }
        function readGroup(text) {
            const ids = [];
            let rest = text;
            for (;;) {
                const n = readNode(rest);
                if (!n) return null;
                ids.push(n.id); rest = n.rest;
                if (!rest.startsWith('&')) return { ids, rest };
                rest = rest.slice(1).trimStart();
            }
        }
        const EDGE = [
            [/^(?:--|==)\s*([^-=>|][^>]*?)\s*(--[->ox]|==>)/, m => ({ label: m[1], style: m[2] === '==>' ? 'thick' : 'solid' })],
            [/^-\.\s*([^.]+?)\s*\.->/, m => ({ label: m[1], style: 'dotted' })],
            [/^(<?)(-->|==>|-\.->|---|===|-\.-|--[ox]|~~~)/, m => ({ label: '', style: m[2].includes('.') ? 'dotted' : m[2].startsWith('=') ? 'thick' : m[2] === '~~~' ? 'hidden' : 'solid' })],
        ];
        for (const line of lines.slice(1)) {
            if (/^(subgraph|end$|direction|style|linkStyle|click|classDef)\b/.test(line)) continue;
            const cls = /^class\s+([\w,\s-]+?)\s+([\w-]+)$/.exec(line);
            if (cls) { if (interveneClasses.has(cls[2])) cls[1].split(',').forEach(id => marked.add(id.trim())); continue; }
            let group = readGroup(line);
            if (!group) continue;
            let rest = group.rest;
            while (rest) {
                let edge = null;
                for (const [re, make] of EDGE) { const m = re.exec(rest); if (m) { edge = make(m); rest = rest.slice(m[0].length).trimStart(); break; } }
                if (!edge) break;
                const label = /^\|([^|]*)\|/.exec(rest);
                if (label) { edge.label = cleanLabel(label[1]); rest = rest.slice(label[0].length).trimStart(); }
                const next = readGroup(rest);
                if (!next) break;
                for (const from of group.ids) for (const to of next.ids) if (edge.style !== 'hidden') edges.push({ from, to, ...edge });
                group = next; rest = next.rest;
            }
        }
        marked.forEach(id => { if (nodes.has(id)) nodes.get(id).intervene = true; });
        return nodes.size ? { dir, nodes, edges } : null;
    }
    let diagramCount = 0;
    function mermaid(source, fitWidth = 0, hooks = null) {
        const parsed = parseMermaid(source);
        if (!parsed) return null;
        for (const n of parsed.nodes.values()) if (hooks?.flags?.has(n.id)) { n.intervene = true; n.flag = '⚑ ' + hooks.flags.get(n.id).join(' '); }
        let vertical = ['TB', 'TD', 'BT'].includes(parsed.dir);
        const sizes = new Map();
        for (const n of parsed.nodes.values()) {
            const lines = n.label.split('\n').flatMap(part => wrap(part, 24, 3)).slice(0, 4);
            n.lines = lines.length ? lines : [''];
            const w = Math.min(220, Math.max(70, Math.max(...n.lines.map(l => l.length)) * 7.2 + 26));
            sizes.set(n.id, { w: n.shape === 'diamond' ? w + 30 : w, h: 18 + n.lines.length * 15 + (n.shape === 'diamond' ? 14 : 0) });
        }
        const ids = [...parsed.nodes.keys()];
        let { coords, width, height } = layered(ids, parsed.edges, id => sizes.get(id), { gapX: 56, gapY: 16, vertical });
        if (!vertical && fitWidth > 200 && width + 24 > fitWidth) {
            // A left-to-right chart wider than the report reads better stacked than scrolled.
            const stacked = layered(ids, parsed.edges, id => sizes.get(id), { gapX: 56, gapY: 16, vertical: true });
            if (stacked.width < width) { ({ coords, width, height } = stacked); vertical = true; parsed.dir = parsed.dir === 'RL' ? 'BT' : 'TB'; }
        }
        if (parsed.dir === 'RL' || parsed.dir === 'BT') for (const c of coords.values()) { if (vertical) c.y = height - c.y - c.h; else c.x = width - c.x - c.w; }
        const pad = 12, marker = `logFlowArrow${++diagramCount}`;
        const graph = svg('svg', { class: 'log-flow', viewBox: `${-pad} ${-pad} ${width + pad * 2} ${height + pad * 2}`, width: String(width + pad * 2), role: 'img',
            'aria-label': `Diagram: ${[...parsed.nodes.values()].map(n => n.label.replace(/\n/g, ' ') + (n.intervene ? ' (intervention point)' : '')).join(', ')}` });
        graph.style.minWidth = `${Math.round(width + pad * 2)}px`;
        graph.setAttribute('role', hooks?.blocks?.size ? 'group' : 'img');
        graph.append(arrowDefs(marker));
        for (const edge of parsed.edges) {
            const a = coords.get(edge.from), b = coords.get(edge.to);
            if (!a || !b || edge.from === edge.to) continue;
            const flip = (parsed.dir === 'RL' || parsed.dir === 'BT');
            graph.append(svg('path', { d: flip ? edgePath(b, a, vertical) : edgePath(a, b, vertical), class: `log-flow-edge ${edge.style}`, [flip ? 'marker-start' : 'marker-end']: `url(#${marker})` }));
            if (edge.label) {
                const x = (a.x + a.w / 2 + b.x + b.w / 2) / 2, y = (a.y + a.h / 2 + b.y + b.h / 2) / 2;
                const t = svg('text', { class: 'log-flow-label', x: String(x), y: String(y - 4), 'text-anchor': 'middle' }, edge.label.slice(0, 40));
                graph.append(t);
            }
        }
        for (const n of parsed.nodes.values()) {
            const c = coords.get(n.id);
            const linked = hooks?.blocks?.has(n.id);
            const g = svg('g', { class: `log-flow-node shape-${n.shape}${n.intervene ? ' intervene' : ''}${linked ? ' linked' : ''}`, transform: `translate(${c.x},${c.y})`, 'data-node': n.id });
            if (linked) {
                g.setAttribute('tabindex', '0');
                g.setAttribute('role', 'button');
                g.setAttribute('aria-label', `Inspect block ${n.label.replace(/\n/g, ' ')}`);
                g.addEventListener('click', () => hooks.onNode(n.id));
                g.addEventListener('keydown', event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); hooks.onNode(n.id); } });
            }
            if (n.shape === 'diamond') g.append(svg('polygon', { points: `${c.w / 2},0 ${c.w},${c.h / 2} ${c.w / 2},${c.h} 0,${c.h / 2}` }));
            else g.append(svg('rect', { width: String(c.w), height: String(c.h), rx: n.shape === 'round' || n.shape === 'stadium' || n.shape === 'circle' ? String(c.h / 2) : '7' }));
            const top = c.h / 2 - (n.lines.length - 1) * 7.5 + 4;
            n.lines.forEach((line, i) => g.append(svg('text', { x: String(c.w / 2), y: String(top + i * 15), 'text-anchor': 'middle' }, line)));
            if (n.intervene) g.append(svg('text', { class: 'log-flow-flag', x: String(c.w - 4), y: '-3', 'text-anchor': 'end' }, n.flag || '⚑ intervene'));
            graph.append(g);
        }
        const holder = el('div', 'log-flow-holder');
        holder.append(graph);
        if ([...parsed.nodes.values()].some(n => n.intervene)) holder.append(el('p', 'log-flow-legend', '⚑ marks an intervention point: a stage where the method can be tweaked or broken.'));
        return holder;
    }

    window.addEventListener('hub-view', event => {
        if (event.detail.view !== 'log') { if (document.title.includes('log#') || document.title.startsWith('Log')) document.title = 'Project Hub'; return; }
        document.title = 'Log · Project Hub';
        show();
        load();
    });
    window.HubLog = { parseMermaid };
    window.HubProjects.ready.then(() => { if (!root.hidden && ui) { ui = null; show(); } });
    document.addEventListener('DOMContentLoaded', load);
    setInterval(() => { if (!document.hidden && !root.hidden) load(); }, 10000);
})();
