// Shared diagram toolkit: layered DAG layout and the native Mermaid flowchart subset.
// Used by the research log (log.js) and by chat rich components (rich.js); no third-party script runs.
const hubDiagram = (() => {
    'use strict';
    const SVG = 'http://www.w3.org/2000/svg';

    function el(tag, className = '', text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined && text !== null) node.textContent = text;
        return node;
    }
    function svg(tag, attrs = {}, text) {
        const node = document.createElementNS(SVG, tag);
        for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
        if (text !== undefined) node.textContent = text;
        return node;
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
        const coords = new Map(), starts = [], depths = [];
        let along = 0, span = 0;
        const extents = layers.map(row => row.reduce((sum, id) => sum + (vertical ? sizeOf(id).w : sizeOf(id).h) + (vertical ? gapX / 2 : gapY), 0));
        const widest = Math.max(0, ...extents);
        layers.forEach((row, k) => {
            const depthSize = Math.max(...row.map(id => (vertical ? sizeOf(id).h : sizeOf(id).w)));
            starts[k] = along; depths[k] = depthSize;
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
        return { coords, width: Math.max(width, 1), height: Math.max(height, 1), layers, starts, depths };
    }
    // Left-to-right layout folded into rows that fit `limit` (reading order stays left to right, top to bottom).
    function wrapRows(layout, sizeOf, limit, gapY, rowGap) {
        const { layers, starts, depths } = layout, groups = [];
        if (layers.some((row, k) => !row || depths[k] > limit)) return null;
        let current = null;
        layers.forEach((row, k) => {
            if (!current || starts[k] + depths[k] - current.start > limit) { current = { start: starts[k], layers: [] }; groups.push(current); }
            current.layers.push(k);
        });
        if (groups.length < 2) return null;
        const coords = new Map(), rowOf = new Map();
        const extent = k => layers[k].reduce((sum, id) => sum + sizeOf(id).h + gapY, 0) - gapY;
        let top = 0, width = 0;
        groups.forEach((group, r) => {
            const tall = Math.max(...group.layers.map(extent));
            for (const k of group.layers) {
                let y = top + (tall - extent(k)) / 2;
                for (const id of layers[k]) {
                    const c = layout.coords.get(id);
                    coords.set(id, { ...c, x: c.x - group.start, y });
                    rowOf.set(id, r);
                    y += c.h + gapY;
                }
            }
            const last = group.layers.at(-1);
            width = Math.max(width, starts[last] + depths[last] - group.start);
            Object.assign(group, { top, bottom: top + tall });
            top += tall + rowGap;
        });
        return { coords, width, height: top - rowGap, rows: { rowOf, groups, gap: rowGap } };
    }
    // An edge that continues on a later row drops into the gap, runs back left, then drops onto its target.
    function rowEdge(a, b, mid) {
        const x1 = a.x + a.w / 2, y1 = a.y + a.h, x2 = b.x + b.w / 2, y2 = b.y;
        const r = Math.max(0, Math.min(8, Math.abs(x1 - x2) / 2, (mid - y1) / 2, (y2 - mid) / 2));
        const dir = x2 < x1 ? -1 : 1;
        return `M${x1},${y1} V${mid - r} Q${x1},${mid} ${x1 + dir * r},${mid} H${x2 - dir * r} Q${x2},${mid} ${x2},${mid + r} V${y2}`;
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
    // hooks (all optional): flags Map<nodeId, string[]>, blocks Set<nodeId> + onNode(id) for clickable nodes (log),
    // tooltips: true adds a native tooltip with the full label to every node (chat).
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
        const layout = layered(ids, parsed.edges, id => sizes.get(id), { gapX: 56, gapY: 16, vertical });
        let { coords, width, height } = layout, rows = null;
        // hooks.wrapLR (chat): fold a too-wide left-to-right chart into rows instead of turning it vertical.
        const wrapped = !vertical && hooks?.wrapLR && parsed.dir === 'LR' && fitWidth > 200 && width + 24 > fitWidth
            ? wrapRows(layout, id => sizes.get(id), fitWidth - 24, 16, 40) : null;
        if (wrapped) ({ coords, width, height, rows } = wrapped);
        else if (!vertical && fitWidth > 200 && width + 24 > fitWidth) {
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
        const labels = [];
        for (const edge of parsed.edges) {
            const a = coords.get(edge.from), b = coords.get(edge.to);
            if (!a || !b || edge.from === edge.to) continue;
            const flip = (parsed.dir === 'RL' || parsed.dir === 'BT');
            const fromRow = rows?.rowOf.get(edge.from), toRow = rows?.rowOf.get(edge.to);
            const mid = rows && toRow > fromRow ? rows.groups[toRow].top - rows.gap / 2 : null;
            const d = mid !== null ? rowEdge(a, b, mid) : rows && toRow < fromRow ? edgePath(a, b, true) : flip ? edgePath(b, a, vertical) : edgePath(a, b, vertical);
            graph.append(svg('path', { d, class: `log-flow-edge ${edge.style}`, [flip ? 'marker-start' : 'marker-end']: `url(#${marker})` }));
            if (edge.label) {
                // Centre the label in the gap between the two boxes (not between their centres, which can fall inside a
                // wide box) and draw it after the nodes so neither nodes nor edges hide it.
                let x = (a.x + a.w / 2 + b.x + b.w / 2) / 2, y = mid !== null ? mid + 4 : (a.y + a.h / 2 + b.y + b.h / 2) / 2;
                const [lo, hi] = a.x <= b.x ? [a, b] : [b, a], [up, down] = a.y <= b.y ? [a, b] : [b, a];
                if (mid === null && !vertical && hi.x > lo.x + lo.w) x = (lo.x + lo.w + hi.x) / 2;
                if (mid === null && vertical && down.y > up.y + up.h) y = (up.y + up.h + down.y) / 2 + 4;
                labels.push(svg('text', { class: 'log-flow-label', x: String(x), y: String(y - 4), 'text-anchor': 'middle' }, edge.label.slice(0, 40)));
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
            if (hooks?.tooltips) g.append(svg('title', {}, n.label.replace(/\n/g, ' ') + (n.intervene ? ' — intervention point' : '')));
            if (n.shape === 'diamond') g.append(svg('polygon', { points: `${c.w / 2},0 ${c.w},${c.h / 2} ${c.w / 2},${c.h} 0,${c.h / 2}` }));
            else g.append(svg('rect', { width: String(c.w), height: String(c.h), rx: n.shape === 'round' || n.shape === 'stadium' || n.shape === 'circle' ? String(c.h / 2) : '7' }));
            const top = c.h / 2 - (n.lines.length - 1) * 7.5 + 4;
            n.lines.forEach((line, i) => g.append(svg('text', { x: String(c.w / 2), y: String(top + i * 15), 'text-anchor': 'middle' }, line)));
            if (n.intervene) g.append(svg('text', { class: 'log-flow-flag', x: String(c.w - 4), y: '-3', 'text-anchor': 'end' }, n.flag || '⚑ intervene'));
            graph.append(g);
        }
        graph.append(...labels);
        const holder = el('div', 'log-flow-holder');
        holder.append(graph);
        if ([...parsed.nodes.values()].some(n => n.intervene)) holder.append(el('p', 'log-flow-legend', '⚑ marks an intervention point: a stage where the method can be tweaked or broken.'));
        return holder;
    }

    return { svg, layered, edgePath, wrap, arrowDefs, parseMermaid, mermaid };
})();
