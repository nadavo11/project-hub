// Rich components for agent markdown: ```chart, ```table, ```metrics, ... fences (JSON) and ```mermaid diagrams.
// Specs are validated against rich-schema.json (shared with rich_components.py); renderers build DOM only (no innerHTML).
const hubRich = (() => {
    'use strict';
    const TYPES = ['chart', 'table', 'metrics', 'images', 'compare', 'overlay', 'sources', 'links', 'artifact', 'callout'];
    const LABELS = { chart: 'chart', table: 'table', metrics: 'metrics', images: 'images', compare: 'comparison', overlay: 'overlay', sources: 'sources', links: 'links', artifact: 'artifact', callout: 'callout', mermaid: 'diagram' };
    const BASE = new URL('.', document.currentScript?.src || location.href).href;
    const MAX_ERRORS = 20;
    const PALETTE = ['#8fb3ff', '#7fdfd2', '#f3cf86', '#ff9e8a', '#c7a6ff', '#8ec7a8', '#ff9ec4', '#6fc8ff', '#d9e27a', '#adb6ce'];
    const ROUTE = /^#(log|chat|issues|notes|tasks|projects)(\/[\w.-]+)*$/;

    let schema = null, schemaError = null;
    const ready = fetch(BASE + 'rich-schema.json', { credentials: 'same-origin' })
        .then(r => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
        .then(s => { schema = s; return s; })
        .catch(e => { schemaError = e; return null; });

    // ---------- small DOM helpers ----------
    function el(tag, className, text, attrs) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined && text !== null) node.textContent = text;
        if (attrs) for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v === true ? '' : v);
        return node;
    }
    function button(text, className, onClick, attrs) {
        const b = el('button', className, text, { type: 'button', ...attrs });
        if (onClick) b.addEventListener('click', onClick);
        return b;
    }
    function md(text, ctx) {
        return typeof hubMarkdown !== 'undefined' ? hubMarkdown.render(String(text), { thread: ctx?.thread }) : el('p', '', String(text));
    }
    function inlineMd(text, parent, ctx) {
        if (typeof hubMarkdown !== 'undefined' && hubMarkdown.inline) hubMarkdown.inline(String(text), parent, { thread: ctx?.thread });
        else parent.append(String(text));
        return parent;
    }

    // ---------- validation (mirrors rich_components.py) ----------
    function typeName(v) {
        if (v === null) return 'null';
        if (Array.isArray(v)) return 'array';
        if (typeof v === 'number') return 'number';
        return typeof v;
    }
    function isType(v, kind) {
        if (kind === 'integer') return typeof v === 'number' && Number.isInteger(v);
        return typeName(v) === kind;
    }
    const join = (path, key) => (path ? `${path}.${key}` : String(key));
    function makeValidator(root) {
        const errors = [];
        const err = (path, message) => errors.push(path ? `${path}: ${message}` : message);
        const resolve = node => {
            while (node && node.$ref) {
                let target = root;
                for (const part of node.$ref.replace(/^#\//, '').split('/')) target = target[part];
                const rest = { ...node }; delete rest.$ref;
                node = { ...target, ...rest };
            }
            return node;
        };
        const kindsOf = node => (node.type === undefined ? [] : Array.isArray(node.type) ? node.type : [node.type]);
        function check(value, node, path) {
            node = resolve(node);
            if (node.anyOf) {
                const branches = node.anyOf.map(resolve);
                for (const branch of branches) if (kindsOf(branch).some(k => isType(value, k))) { check(value, branch, path); return; }
                const allowed = [];
                for (const branch of branches) for (const k of kindsOf(branch)) if (!allowed.includes(k)) allowed.push(k);
                err(path, `expected ${allowed.join(' or ')}, got ${typeName(value)}`);
                return;
            }
            if (node.type !== undefined) {
                const kinds = kindsOf(node);
                if (!kinds.some(k => isType(value, k))) { err(path, `expected ${kinds.join(' or ')}, got ${typeName(value)}`); return; }
            }
            if (node.enum && !node.enum.some(e => typeof e === typeof value && e === value)) { err(path, 'must be one of: ' + node.enum.join(', ')); return; }
            const kind = typeName(value);
            if (kind === 'string') {
                if (node.minLength !== undefined && value.length < node.minLength) err(path, node.minLength === 1 ? 'must not be empty' : `must be at least ${node.minLength} characters`);
                if (node.maxLength !== undefined && value.length > node.maxLength) err(path, `must be at most ${node.maxLength} characters (got ${value.length})`);
                if (node.pattern && !new RegExp(node.pattern).test(value)) err(path, 'must look like ' + (node.patternHint || node.pattern));
            } else if (kind === 'number') {
                if (node.minimum !== undefined && value < node.minimum) err(path, `must be >= ${node.minimum}`);
                if (node.maximum !== undefined && value > node.maximum) err(path, `must be <= ${node.maximum}`);
            } else if (kind === 'array') {
                if (node.minItems !== undefined && value.length < node.minItems) err(path, `must have at least ${node.minItems} item${node.minItems !== 1 ? 's' : ''}`);
                if (node.maxItems !== undefined && value.length > node.maxItems) { err(path, `must have at most ${node.maxItems} items (got ${value.length})`); return; }
                if (node.items) for (let i = 0; i < value.length; i++) { check(value[i], node.items, `${path}[${i}]`); if (errors.length > MAX_ERRORS) return; }
            } else if (kind === 'object') checkObject(value, node, path);
        }
        function checkObject(value, node, path) {
            const props = node.properties || {};
            const has = k => Object.prototype.hasOwnProperty.call(value, k);
            for (const key of node.required || []) if (!has(key)) err(path, `missing required field "${key}"`);
            const keys = Object.keys(value);
            if (node.maxProperties !== undefined && keys.length > node.maxProperties) err(path, `must have at most ${node.maxProperties} fields (got ${keys.length})`);
            const extra = node.additionalProperties === undefined ? true : node.additionalProperties;
            for (const key of keys) {
                if (Object.prototype.hasOwnProperty.call(props, key)) check(value[key], props[key], join(path, key));
                else if (extra === false) err(path, `unknown field "${key}" (allowed: ${Object.keys(props).join(', ')})`);
                else if (extra && typeof extra === 'object') check(value[key], extra, join(path, key));
                if (errors.length > MAX_ERRORS) return;
            }
            for (const group of node.exactlyOne || []) {
                const present = group.filter(has);
                if (!present.length) err(path, 'provide one of: ' + group.join(', '));
                else if (present.length > 1) err(path, `provide only one of: ${group.join(', ')} (got ${present.join(', ')})`);
            }
            for (const group of node.atMostOne || []) {
                const present = group.filter(has);
                if (present.length > 1) err(path, `provide at most one of: ${group.join(', ')} (got ${present.join(', ')})`);
            }
            for (const [key, rules] of Object.entries(node.onlyWith || {})) {
                if (!has(key)) continue;
                for (const [other, allowed] of Object.entries(rules)) {
                    const actual = has(other) ? value[other] : resolve(props[other] || {}).default;
                    if (!allowed.includes(actual)) err(path, `"${key}" is only allowed when ${other} is ${allowed.join(' or ')}`);
                }
            }
            const refs = node.columnRefs;
            if (refs) {
                const records = value[refs.records];
                if (Array.isArray(records) && records.length && records.every(r => typeName(r) === 'object')) {
                    const columns = [];
                    for (const r of records) for (const k of Object.keys(r)) if (!columns.includes(k)) columns.push(k);
                    for (const field of refs.fields) {
                        const named = value[field];
                        const list = typeof named === 'string' ? [named] : Array.isArray(named) ? named : [];
                        for (const name of list) if (typeof name === 'string' && !columns.includes(name)) err(join(path, field), `column "${name}" not found in ${refs.records} (columns: ${columns.join(', ')})`);
                    }
                }
            }
            const arity = node.rowArity;
            if (arity) {
                const columns = value[arity.columns], rows = value[arity.rows];
                if (Array.isArray(rows)) {
                    if (Array.isArray(columns)) {
                        rows.forEach((row, i) => { if (Array.isArray(row) && row.length !== columns.length) err(join(path, `${arity.rows}[${i}]`), `has ${row.length} cell${row.length === 1 ? '' : 's'} but there are ${columns.length} columns`); });
                    } else if (rows.some(Array.isArray)) err(join(path, arity.columns), 'required when rows are arrays');
                }
            }
        }
        return { errors, check };
    }
    // Validates one component; `spec` is the fence body (string) or a parsed object. Returns a list of error strings,
    // or null while the schema is still loading.
    function validate(kind, spec) {
        if (!schema) return schemaError ? [`component schema unavailable (${schemaError.message})`] : null;
        if (!Object.prototype.hasOwnProperty.call(schema.components, kind)) return [`unknown component type "${kind}" (known: ${Object.keys(schema.components).join(', ')})`];
        if (typeof spec === 'string') {
            const size = new TextEncoder().encode(spec).length, limit = schema.limits.max_block_bytes;
            if (size > limit) return [`spec is too large (${size} bytes; limit ${limit}); put the data in a file and use source`];
            if (!spec.trim()) return ['empty block: expected a JSON object'];
            try { spec = JSON.parse(spec); } catch (e) { return [`invalid JSON: ${e.message}`]; }
        }
        const v = makeValidator(schema);
        if (typeName(spec) !== 'object') v.errors.push(`expected a JSON object, got ${typeName(spec)}`);
        else v.check(spec, schema.components[kind], '');
        return v.errors.slice(0, MAX_ERRORS);
    }
    const defaultOf = (kind, field) => schema?.components?.[kind]?.properties?.[field]?.default;

    // ---------- file / link resolution ----------
    function fileUrl(path, thread) {
        return `${BASE}api/agents/threads/${encodeURIComponent(thread)}/file?path=${encodeURIComponent(path)}`;
    }
    // → { url } | { remote: url } | { error }
    function resolveSrc(src, ctx, { images = false } = {}) {
        src = String(src || '').trim();
        if (!src) return { error: 'empty path' };
        if (/^log-asset:/i.test(src)) {
            const rel = src.slice(10).replace(/^\/+/, '');
            if (!rel || rel.split('/').includes('..')) return { error: `invalid log asset "${src}"` };
            return { url: BASE + 'log-assets/' + rel.split('/').map(encodeURIComponent).join('/') };
        }
        if (/^data:/i.test(src)) {
            if (images && /^data:image\/(png|jpe?g|webp|gif);base64,[a-z0-9+/=\s]+$/i.test(src)) return { url: src };
            return { error: 'only base64 PNG, JPEG, WebP or GIF data URIs are allowed' };
        }
        if (/^https?:\/\//i.test(src)) return { remote: src };
        if (/^[a-z][a-z0-9+.-]*:/i.test(src) && !/^[a-z]:[\\/]/i.test(src)) return { error: `unsupported address "${src.slice(0, 80)}"` };
        if (!ctx?.thread) return { error: 'file references need a chat thread (use log-asset:… outside chat)' };
        return { url: fileUrl(src, ctx.thread) };
    }
    // Hub link targets: log#N, #log/N, #chat/N, #issues/N, project:<id>, http(s) URLs.
    function linkFor(target) {
        target = String(target || '').trim();
        let m;
        if ((m = /^log#(\d+)$/i.exec(target))) return { href: '#log/' + m[1], kind: 'log' };
        if (ROUTE.test(target)) return { href: target, kind: target.split('/')[0].slice(1) };
        if ((m = /^project:([\w.-]+)$/.exec(target))) return { href: '#projects', kind: 'project', project: m[1] };
        if (/^https?:\/\/\S+$/i.test(target)) {
            try { return { href: new URL(target).href, kind: 'url', external: true }; } catch { return null; }
        }
        return null;
    }
    function focusProject(id) {
        const started = Date.now();
        const find = () => {
            const card = document.querySelector(`[data-project-id="${CSS.escape(id)}"]`);
            if (card && card.offsetParent) {
                card.scrollIntoView({ block: 'center', behavior: 'smooth' });
                card.classList.remove('rich-flash'); void card.offsetWidth; card.classList.add('rich-flash');
                setTimeout(() => card.classList.remove('rich-flash'), 1800);
            } else if (Date.now() - started < 3000) setTimeout(find, 120);
        };
        find();
    }
    function anchor(target, label, className) {
        const link = linkFor(target);
        if (!link) return el('span', className, label);
        const a = el('a', className, label, { href: link.href });
        if (link.external) { a.target = '_blank'; a.rel = 'noopener noreferrer'; }
        if (link.project) {
            a.dataset.project = link.project;
            a.addEventListener('click', event => {
                if (event.button || event.metaKey || event.ctrlKey || event.shiftKey) return;
                event.preventDefault();
                if (location.hash !== '#projects') location.hash = '#projects';
                focusProject(link.project);
            });
        }
        return a;
    }

    // ---------- data loading ----------
    const NUMERIC = /^\s*[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?\s*$/;
    const coerce = v => (v === '' ? null : NUMERIC.test(v) ? Number(v) : v);
    function parseDelimited(text, delimiter) {
        const rows = [];
        let row = [], cell = '', quoted = false;
        for (let i = 0; i < text.length; i++) {
            const c = text[i];
            if (quoted) {
                if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else quoted = false; } else cell += c;
            } else if (c === '"' && cell === '') quoted = true;
            else if (c === delimiter) { row.push(cell); cell = ''; }
            else if (c === '\n' || c === '\r') {
                if (c === '\r' && text[i + 1] === '\n') i++;
                row.push(cell); cell = '';
                if (row.length > 1 || row[0] !== '') rows.push(row);
                row = [];
            } else cell += c;
        }
        if (cell !== '' || row.length) { row.push(cell); rows.push(row); }
        if (!rows.length) return { columns: [], records: [] };
        const columns = rows[0].map((c, i) => c.trim() || `column ${i + 1}`);
        const records = rows.slice(1).map(r => Object.fromEntries(columns.map((c, i) => [c, coerce(r[i] === undefined ? '' : r[i])])));
        return { columns, records };
    }
    function recordsFromJson(data) {
        if (Array.isArray(data) && data.every(r => typeName(r) === 'object')) return data;
        if (data && Array.isArray(data.data) && data.data.every(r => typeName(r) === 'object')) return data.data;
        if (data && Array.isArray(data.columns) && Array.isArray(data.rows)) {
            return data.rows.map(row => (Array.isArray(row) ? Object.fromEntries(data.columns.map((c, i) => [String(c), row[i] ?? null])) : row));
        }
        throw new Error('JSON data must be a list of records, {"columns", "rows"} or {"data": [...]}');
    }
    const columnsOf = records => { const cols = []; for (const r of records) for (const k of Object.keys(r)) if (!cols.includes(k)) cols.push(k); return cols; };
    async function loadSource(src, ctx) {
        const where = resolveSrc(src, ctx);
        if (where.remote) throw new Error('remote data is not loaded; save the file in the project and reference its path');
        if (where.error) throw new Error(where.error);
        const response = await fetch(where.url, { credentials: 'same-origin' });
        if (!response.ok) {
            let detail = response.statusText || 'request failed';
            try { const body = await response.json(); if (body?.error) detail = body.error; } catch { /* not JSON */ }
            throw new Error(`${src}: ${detail} (HTTP ${response.status})`);
        }
        const limit = schema?.limits?.max_source_bytes || 26214400;
        if (Number(response.headers.get('content-length')) > limit) throw new Error(`${src} is larger than ${Math.round(limit / 1048576)} MB`);
        const text = await response.text();
        const type = (response.headers.get('content-type') || '').toLowerCase();
        const ext = (/\.([a-z0-9]+)(?:$|\?)/i.exec(String(src)) || [])[1]?.toLowerCase();
        let records, columns;
        if (ext === 'json' || (!ext && type.includes('json'))) {
            let data;
            try { data = JSON.parse(text); } catch (e) { throw new Error(`${src}: invalid JSON (${e.message})`); }
            records = recordsFromJson(data);
            columns = Array.isArray(data?.columns) ? data.columns.map(String) : columnsOf(records);
        } else if (ext === 'csv' || ext === 'tsv' || ext === 'txt' || type.includes('csv') || type.includes('tab-separated') || type.startsWith('text/')) {
            const delimiter = ext === 'tsv' || type.includes('tab-separated') || (!text.split('\n', 1)[0].includes(',') && text.includes('\t')) ? '\t' : ',';
            ({ records, columns } = parseDelimited(text, delimiter));
        } else throw new Error(`${src}: unsupported data format (use csv, tsv or json)`);
        const maxRows = schema?.limits?.max_source_rows || 20000;
        const truncated = records.length > maxRows ? records.length : 0;
        if (truncated) records = records.slice(0, maxRows);
        return { records, columns, truncated, url: where.url };
    }

    // ---------- formatting ----------
    function fmt(v) {
        if (v === null || v === undefined) return '—';
        if (typeof v === 'number') {
            if (!Number.isFinite(v)) return String(v);
            if (Number.isInteger(v)) return String(v);
            const mag = Math.floor(Math.log10(Math.abs(v)));
            const digits = Math.min(6, Math.max(0, 3 - mag));
            return String(Number(v.toFixed(digits)));
        }
        return String(v);
    }
    const asNumber = v => (typeof v === 'number' ? v : typeof v === 'string' && NUMERIC.test(v.replace(/[,%]/g, '')) ? Number(v.replace(/[,%]/g, '')) : null);
    const plotText = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

    // ---------- shared card chrome ----------
    function card(kind, spec, { tools } = {}) {
        const fig = el('figure', `rich-card rich-card-${kind}`);
        const title = spec?.title;
        if (title || tools?.length) {
            const head = el('div', 'rich-head');
            const t = el('div', 'rich-title');
            if (title) inlineMd(title, t);
            head.append(t);
            if (tools?.length) { const box = el('div', 'rich-tools'); box.append(...tools); head.append(box); }
            fig.append(head);
        }
        const body = el('div', 'rich-body');
        fig.append(body);
        if (spec?.caption) { const cap = el('figcaption', 'rich-caption'); inlineMd(spec.caption, cap); fig.append(cap); }
        return { fig, body };
    }
    function segmented(options, value, onChange, label) {
        const group = el('div', 'rich-seg', undefined, { role: 'group', 'aria-label': label });
        const buttons = options.map(([key, text]) => {
            const b = button(text, 'rich-seg-btn', () => { buttons.forEach(x => x.setAttribute('aria-pressed', String(x === b))); onChange(key); }, { 'aria-pressed': String(key === value), 'data-key': key });
            return b;
        });
        group.append(...buttons);
        return group;
    }
    function notice(text, tone = 'muted') { return el('div', `rich-notice ${tone}`, text); }
    function skeleton(height, text) {
        const box = el('div', 'rich-skeleton', undefined, { role: 'status' });
        box.style.height = `${height}px`;
        box.append(el('span', 'rich-skeleton-text', text));
        return box;
    }
    function errorCard(kind, errors, raw) {
        const box = el('div', 'rich-card rich-error', undefined, { role: 'note' });
        const head = el('div', 'rich-error-head');
        head.append(el('span', 'rich-error-icon', '!', { 'aria-hidden': 'true' }), el('span', '', `Couldn't render ${LABELS[kind] || kind}`));
        box.append(head);
        const list = el('ul', 'rich-error-list');
        errors.slice(0, 6).forEach(e => list.append(el('li', '', e)));
        if (errors.length > 6) list.append(el('li', 'more', `… and ${errors.length - 6} more`));
        box.append(list);
        if (raw !== undefined) {
            const details = el('details', 'rich-raw');
            details.append(el('summary', '', 'Show raw spec'));
            const pre = el('pre', 'md-pre');
            pre.append(el('code', '', raw));
            details.append(pre);
            box.append(details);
        }
        return box;
    }

    // ---------- table ----------
    function normColumns(columns, records) {
        const list = columns || columnsOf(records);
        return list.map(c => (typeof c === 'string' ? { key: c, label: c } : { label: c.key, ...c }));
    }
    function dataTable(columns, rows, { sortable = true, ctx, limit = 0 } = {}) {
        // rows: arrays aligned with columns
        const numeric = columns.map((_, i) => {
            const vals = rows.map(r => r[i]).filter(v => v !== null && v !== undefined && v !== '');
            return vals.length > 0 && vals.every(v => asNumber(v) !== null);
        });
        const best = columns.map((c, i) => {
            if (!c.better) return null;
            const nums = rows.map(r => asNumber(r[i])).filter(v => v !== null);
            if (!nums.length) return null;
            return c.better === 'higher' ? Math.max(...nums) : Math.min(...nums);
        });
        const wrap = el('div', 'rich-table-wrap');
        const table = el('table', 'rich-table');
        const thead = el('thead'), tbody = el('tbody');
        const headRow = el('tr');
        let order = rows.map((_, i) => i), sortCol = -1, sortDir = 0, expanded = !limit || rows.length <= limit;
        const ths = columns.map((c, i) => {
            const th = el('th', numeric[i] ? 'num' : '', undefined, { scope: 'col' });
            if (c.align) th.style.textAlign = c.align;
            const label = el('span', 'rich-th-label');
            inlineMd(c.label ?? c.key, label);
            if (c.unit) label.append(el('span', 'rich-unit', ` (${c.unit})`));
            if (c.better) label.append(el('span', 'rich-better', c.better === 'higher' ? ' ↑' : ' ↓', { title: c.better === 'higher' ? 'Higher is better' : 'Lower is better' }));
            if (sortable) {
                const b = button('', 'rich-sort', () => sortBy(i));
                b.append(label, el('span', 'rich-sort-icon', '', { 'aria-hidden': 'true' }));
                th.append(b);
                th.setAttribute('aria-sort', 'none');
            } else th.append(label);
            headRow.append(th);
            return th;
        });
        thead.append(headRow);
        function sortBy(i) {
            sortDir = sortCol === i ? (sortDir === 1 ? -1 : sortDir === -1 ? 0 : 1) : 1;
            sortCol = sortDir ? i : -1;
            ths.forEach((th, k) => th.setAttribute('aria-sort', k === sortCol ? (sortDir === 1 ? 'ascending' : 'descending') : 'none'));
            order = rows.map((_, k) => k);
            if (sortCol >= 0) {
                const key = r => { const v = rows[r][sortCol]; const n = asNumber(v); return numeric[sortCol] ? (n === null ? -Infinity : n) : String(v ?? ''); };
                order.sort((a, b) => { const x = key(a), y = key(b); return (x < y ? -1 : x > y ? 1 : 0) * sortDir || a - b; });
            }
            paint();
        }
        const more = el('div', 'rich-table-more');
        function paint() {
            tbody.replaceChildren();
            const shown = expanded ? order : order.slice(0, limit);
            for (const r of shown) {
                const tr = el('tr');
                columns.forEach((c, i) => {
                    const v = rows[r][i];
                    const td = el('td', numeric[i] ? 'num' : '');
                    if (c.align) td.style.textAlign = c.align;
                    if (v === null || v === undefined || v === '') { td.textContent = '—'; td.classList.add('missing'); }
                    else if (typeof v === 'number' || typeof v === 'boolean') { td.textContent = fmt(v); if (typeof v === 'number' && fmt(v) !== String(v)) td.title = String(v); }
                    else inlineMd(v, td, ctx);
                    if (best[i] !== null && asNumber(v) === best[i]) { td.classList.add('rich-best'); td.title = (c.better === 'higher' ? 'Best (highest)' : 'Best (lowest)'); }
                    tr.append(td);
                });
                tbody.append(tr);
            }
            more.replaceChildren();
            if (!expanded) more.append(button(`Show all ${rows.length} rows`, 'rich-link-btn', () => { expanded = true; paint(); }));
        }
        paint();
        table.append(thead, tbody);
        wrap.append(table);
        const box = el('div', 'rich-table-box');
        box.append(wrap, more);
        return box;
    }
    function rowsFor(columns, rows) {
        return rows.map(row => (Array.isArray(row) ? columns.map((_, i) => row[i] ?? null) : columns.map(c => row[c.key] ?? null)));
    }
    function renderTable(spec, ctx) {
        const { fig, body } = card('table', spec);
        const sortable = spec.sortable ?? defaultOf('table', 'sortable') ?? true;
        if (spec.rows) {
            const columns = normColumns(spec.columns, spec.rows.filter(r => !Array.isArray(r)));
            body.append(dataTable(columns, rowsFor(columns, spec.rows), { sortable, ctx, limit: 50 }));
            return fig;
        }
        body.append(skeleton(120, 'Loading table…'));
        loadSource(spec.source, ctx).then(({ records, columns: fileColumns, truncated }) => {
            const columns = normColumns(spec.columns || fileColumns, records);
            const missing = columns.filter(c => !fileColumns.includes(c.key)).map(c => c.key);
            body.replaceChildren();
            if (missing.length) body.append(notice(`Column${missing.length > 1 ? 's' : ''} not in ${spec.source}: ${missing.join(', ')} (file has: ${fileColumns.join(', ')})`, 'warn'));
            body.append(dataTable(columns, rowsFor(columns, records), { sortable, ctx, limit: 50 }));
            if (truncated) body.append(notice(`Showing the first ${records.length} of ${truncated} rows.`));
        }).catch(e => body.replaceChildren(notice(`Couldn't load data: ${e.message}`, 'warn')));
        return fig;
    }

    // ---------- chart ----------
    let plotlyPromise = null;
    function loadPlotly() {
        if (window.Plotly) return Promise.resolve(window.Plotly);
        return (plotlyPromise ||= new Promise((resolve, reject) => {
            const s = document.createElement('script');
            s.src = BASE + 'vendor/plotly/plotly-cartesian.min.js';
            s.async = true;
            s.onload = () => (window.Plotly ? resolve(window.Plotly) : reject(new Error('chart library did not initialise')));
            s.onerror = () => { plotlyPromise = null; reject(new Error('could not load the chart library')); };
            document.head.append(s);
        }));
    }
    function theme() {
        const css = getComputedStyle(document.documentElement);
        const v = (name, fallback) => css.getPropertyValue(name).trim() || fallback;
        return { text: v('--text', '#f1f3fc'), muted: v('--muted', '#adb6ce'), border: 'rgba(188,202,244,0.12)', surface: v('--surface', '#1a1e2b'), font: getComputedStyle(document.body).fontFamily };
    }
    function axisTitle(label, column, unit) {
        const base = label || column || '';
        return plotText(unit ? `${base}${base ? ' ' : ''}(${unit})` : base);
    }
    function chartModel(spec, records, columns) {
        const type = spec.chart_type || defaultOf('chart', 'chart_type') || 'line';
        if (type === 'heatmap') {
            if (spec.matrix) {
                const m = spec.matrix;
                return { type, traces: [{ type: 'heatmap', z: m.values, x: m.x?.map(plotText), y: m.y?.map(plotText), colorscale: 'Viridis', hoverongaps: false, colorbar: { outlinewidth: 0, thickness: 12 } }],
                    table: { columns: [{ key: '', label: '' }, ...(m.x || m.values[0].map((_, i) => i)).map(k => ({ key: String(k), label: String(k) }))], rows: m.values.map((row, i) => [m.y?.[i] ?? i, ...row]) } };
            }
            const x = spec.x || columns[0], y = typeof spec.y === 'string' ? spec.y : spec.y?.[0] || columns[1], z = spec.z || columns.find(c => c !== x && c !== y && records.some(r => typeof r[c] === 'number'));
            const xs = [...new Set(records.map(r => r[x]))], ys = [...new Set(records.map(r => r[y]))];
            const grid = ys.map(() => xs.map(() => null));
            for (const r of records) grid[ys.indexOf(r[y])][xs.indexOf(r[x])] = r[z];
            return { type, x, y: [y], z, traces: [{ type: 'heatmap', z: grid, x: xs.map(v => plotText(v)), y: ys.map(v => plotText(v)), colorscale: 'Viridis', hoverongaps: false, colorbar: { outlinewidth: 0, thickness: 12, title: { text: plotText(z || ''), side: 'right' } } }] };
        }
        const x = spec.x || (type === 'histogram' ? columns.find(c => records.some(r => typeof r[c] === 'number')) : columns[0]);
        const skip = new Set([x, spec.group_by, spec.z, ...[].concat(spec.error_y || [])]);
        let ys = spec.y === undefined ? columns.filter(c => !skip.has(c) && records.some(r => typeof r[c] === 'number')) : [].concat(spec.y);
        if (type === 'histogram') ys = [x];
        const errs = [].concat(spec.error_y || []);
        const groups = spec.group_by ? [...new Set(records.map(r => r[spec.group_by]))] : [null];
        const traces = [];
        const horizontal = type === 'bar' && spec.horizontal;
        const many = records.length > 60;
        ys.forEach((col, i) => {
            for (const g of groups) {
                const rows = g === null ? records : records.filter(r => r[spec.group_by] === g);
                const name = plotText(g === null ? col : ys.length > 1 ? `${g} · ${col}` : g);
                const xv = rows.map(r => (typeof r[x] === 'string' ? plotText(r[x]) : r[x]));
                const yv = rows.map(r => asNumber(r[col]));
                const t = { name };
                if (type === 'histogram') Object.assign(t, { type: 'histogram', x: yv, nbinsx: spec.bins, opacity: groups.length > 1 ? 0.7 : 0.9 });
                else if (type === 'bar') Object.assign(t, { type: 'bar', x: horizontal ? yv : xv, y: horizontal ? xv : yv, orientation: horizontal ? 'h' : 'v', marker: { line: { width: 0 } } });
                else {
                    Object.assign(t, { type: 'scatter', x: xv, y: yv, mode: type === 'scatter' ? 'markers' : many ? 'lines' : 'lines+markers', line: { width: 2.2, shape: 'linear' }, marker: { size: type === 'scatter' ? 8 : 6 } });
                    if (type === 'area') Object.assign(t, spec.stacked ? { stackgroup: 'one' } : { fill: 'tozeroy' });
                }
                if (errs[i] && type !== 'histogram') {
                    const e = { type: 'data', array: rows.map(r => asNumber(r[errs[i]])), visible: true, thickness: 1.4, width: 4 };
                    if (horizontal) t.error_x = e; else t.error_y = e;
                }
                t.hovertemplate = undefined;
                traces.push(t);
            }
        });
        return { type, x, y: ys, traces, horizontal };
    }
    // Log axes: label the data's own values when there are few of them, else a 1-2-5 ladder, always as plain numbers.
    function logTicks(values) {
        const nums = [...new Set(values.flat().filter(v => typeof v === 'number' && v > 0))].sort((a, b) => a - b);
        if (!nums.length) return {};
        let ticks = nums;
        if (nums.length > 8) {
            const lo = nums[0], hi = nums[nums.length - 1];
            const ladder = steps => { const out = []; for (let e = Math.floor(Math.log10(lo)); e <= Math.ceil(Math.log10(hi)); e++) for (const m of steps) { const v = m * 10 ** e; if (v >= lo / 1.5 && v <= hi * 1.5) out.push(Number(v.toPrecision(6))); } return out; };
            ticks = ladder([1, 2, 5]);
            if (ticks.length > 10) ticks = ladder([1]);
        }
        const label = v => (v >= 1e6 ? `${fmt(v / 1e6)}M` : v >= 1e4 ? `${fmt(v / 1e3)}k` : fmt(v));
        return { tickvals: ticks, ticktext: ticks.map(label) };
    }
    function chartLayout(spec, model, t) {
        const xTitle = axisTitle(spec.x_label, model.type === 'heatmap' && spec.matrix ? '' : model.x, spec.x_unit);
        const yTitle = axisTitle(spec.y_label, model.type === 'histogram' ? 'count' : model.y?.length === 1 ? model.y[0] : '', spec.y_unit);
        const axis = (title, log, range, values) => ({
            ...(log ? logTicks(values) : {}),
            title: { text: title, standoff: 10, font: { size: 12, color: t.muted } }, type: log ? 'log' : undefined, automargin: true,
            gridcolor: t.border, zerolinecolor: 'rgba(188,202,244,0.22)', linecolor: 'rgba(188,202,244,0.2)', tickcolor: 'rgba(0,0,0,0)',
            tickfont: { size: 11, color: t.muted }, range: range ? range.map(v => (v === null ? null : log ? Math.log10(v) : v)) : undefined,
        });
        const layout = {
            height: spec.height || defaultOf('chart', 'height') || 340, autosize: true,
            paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)', colorway: PALETTE,
            font: { family: t.font, color: t.text, size: 12 },
            margin: { l: 56, r: 18, t: model.traces.length > 1 ? 36 : 14, b: 48 },
            hoverlabel: { bgcolor: '#121624', bordercolor: 'rgba(188,202,244,0.25)', font: { color: t.text, family: t.font, size: 12 } },
            showlegend: model.traces.length > 1 && model.type !== 'heatmap',
            legend: { orientation: 'h', x: 0, y: 1.02, yanchor: 'bottom', font: { size: 12, color: t.muted }, bgcolor: 'rgba(0,0,0,0)' },
            xaxis: axis(model.horizontal ? yTitle : xTitle, model.horizontal ? spec.log_y : spec.log_x, model.horizontal ? spec.y_range : spec.x_range, model.traces.map(tr => tr.x || [])),
            yaxis: axis(model.horizontal ? xTitle : yTitle, model.horizontal ? spec.log_x : spec.log_y, model.horizontal ? spec.x_range : spec.y_range, model.traces.map(tr => tr.y || [])),
            bargap: 0.28, bargroupgap: 0.06, barmode: model.type === 'histogram' ? (model.traces.length > 1 ? 'overlay' : undefined) : spec.stacked ? 'stack' : 'group',
            hovermode: model.type === 'scatter' || model.type === 'heatmap' ? 'closest' : 'x unified',
            shapes: [], annotations: [],
        };
        if (model.type === 'heatmap') layout.margin.r = 8;
        for (const ref of spec.reference || []) {
            const onY = (ref.axis || 'y') === 'y' ? !model.horizontal : model.horizontal;
            layout.shapes.push(onY
                ? { type: 'line', xref: 'paper', x0: 0, x1: 1, yref: 'y', y0: ref.value, y1: ref.value, line: { color: '#f3cf86', width: 1.4, dash: 'dash' } }
                : { type: 'line', yref: 'paper', y0: 0, y1: 1, xref: 'x', x0: ref.value, x1: ref.value, line: { color: '#f3cf86', width: 1.4, dash: 'dash' } });
            if (ref.label) {
                layout.annotations.push(onY
                    ? { xref: 'paper', x: 1, xanchor: 'right', yref: 'y', y: ref.value, yanchor: 'bottom', text: plotText(ref.label), showarrow: false, font: { size: 11, color: '#f3cf86' } }
                    : { yref: 'paper', y: 1, yanchor: 'top', xref: 'x', x: ref.value, xanchor: 'left', text: plotText(ref.label), showarrow: false, font: { size: 11, color: '#f3cf86' } });
            }
        }
        return layout;
    }
    function renderChart(spec, ctx) {
        let view = 'chart';
        const plotBox = el('div', 'rich-plot');
        const dataBox = el('div', 'rich-chart-data');
        dataBox.hidden = true;
        const tools = [segmented([['chart', 'Chart'], ['data', 'Data']], 'chart', key => { view = key; plotBox.hidden = key !== 'chart'; dataBox.hidden = key !== 'data'; if (key === 'chart') resize(); }, 'Chart view')];
        const { fig, body } = card('chart', spec, { tools });
        const height = spec.height || defaultOf('chart', 'height') || 340;
        plotBox.style.minHeight = `${height}px`;
        plotBox.append(skeleton(height, 'Loading chart…'));
        body.append(plotBox, dataBox);
        let plotted = false;
        const resize = () => { if (plotted && window.Plotly && plotBox.isConnected && !plotBox.hidden) window.Plotly.Plots.resize(plotBox); };
        const fail = message => { plotBox.replaceChildren(notice(message, 'warn')); plotBox.style.minHeight = ''; };
        const records = spec.data ? Promise.resolve({ records: spec.data, columns: columnsOf(spec.data) }) : spec.matrix ? Promise.resolve({ records: [], columns: [] }) : loadSource(spec.source, ctx);
        Promise.all([records, loadPlotly()]).then(([data, Plotly]) => {
            const columns = data.columns;
            if (!spec.matrix) {
                const missing = ['x', 'y', 'z', 'group_by', 'error_y'].flatMap(f => [].concat(spec[f] ?? [])).filter(c => !columns.includes(c));
                if (missing.length) { fail(`Column${missing.length > 1 ? 's' : ''} not found: ${missing.join(', ')} (available: ${columns.join(', ')})`); return; }
                if (!data.records.length) { fail('No data rows.'); return; }
            }
            const model = chartModel(spec, data.records, columns);
            if (!model.traces.length) { fail('No numeric columns to plot; set "y".'); return; }
            const t = theme();
            const layout = chartLayout(spec, model, t);
            plotBox.replaceChildren();
            plotBox.setAttribute('role', 'img');
            plotBox.setAttribute('aria-label', `${model.type} chart${spec.title ? ': ' + spec.title : ''}. ${model.type === 'heatmap' ? '' : `x: ${model.x}; series: ${model.y.join(', ')}. `}Use the Data button for a table.`);
            const config = { displaylogo: false, responsive: false, displayModeBar: 'hover', modeBarButtonsToRemove: ['select2d', 'lasso2d', 'autoScale2d', 'toggleSpikelines', 'hoverClosestCartesian', 'hoverCompareCartesian'], toImageButtonOptions: { filename: (spec.title || 'chart').replace(/[^\w.-]+/g, '_').slice(0, 60), scale: 2 } };
            return Plotly.newPlot(plotBox, model.traces, layout, config).then(() => {
                plotted = true;
                plotBox.style.minHeight = '';
                if (typeof ResizeObserver !== 'undefined') {
                    let frame = 0;
                    new ResizeObserver(() => { cancelAnimationFrame(frame); frame = requestAnimationFrame(resize); }).observe(fig);
                }
                const tableCols = model.table ? model.table.columns : columns.map(c => ({ key: c, label: c }));
                const tableRows = model.table ? model.table.rows : rowsFor(tableCols, data.records);
                dataBox.append(dataTable(tableCols, tableRows, { sortable: true, ctx, limit: 100 }));
                if (data.truncated) dataBox.append(notice(`Showing the first ${data.records.length} of ${data.truncated} rows.`));
            });
        }).catch(e => fail(`Couldn't draw chart: ${e.message}`));
        return fig;
    }

    // ---------- images, lightbox ----------
    let lightbox = null;
    function openLightbox(items, index) {
        if (!lightbox) {
            const d = el('dialog', 'rich-lightbox', undefined, { 'aria-label': 'Image viewer' });
            const img = el('img', 'rich-lightbox-img', undefined, { alt: '' });
            const cap = el('div', 'rich-lightbox-caption');
            const close = button('×', 'rich-lightbox-close', () => d.close(), { 'aria-label': 'Close' });
            const prev = button('‹', 'rich-lightbox-nav prev', () => d._go(-1), { 'aria-label': 'Previous image' });
            const next = button('›', 'rich-lightbox-nav next', () => d._go(1), { 'aria-label': 'Next image' });
            const open = el('a', 'rich-lightbox-open', 'Open original ↗', { target: '_blank', rel: 'noopener noreferrer' });
            const foot = el('div', 'rich-lightbox-foot');
            foot.append(cap, open);
            d.append(close, prev, img, next, foot);
            d.addEventListener('click', e => { if (e.target === d) d.close(); });
            d.addEventListener('keydown', e => { if (e.key === 'ArrowLeft') d._go(-1); if (e.key === 'ArrowRight') d._go(1); });
            d._go = step => { d._index = (d._index + step + d._items.length) % d._items.length; d._show(); };
            d._show = () => {
                const it = d._items[d._index];
                img.src = it.url; img.alt = it.alt || '';
                cap.textContent = [it.label, it.caption].filter(Boolean).join(' — ') + (d._items.length > 1 ? `  (${d._index + 1}/${d._items.length})` : '');
                open.href = it.url; open.hidden = it.url.startsWith('data:');
                prev.hidden = next.hidden = d._items.length < 2;
            };
            document.body.append(d);
            lightbox = d;
        }
        lightbox._items = items; lightbox._index = index;
        lightbox._show();
        if (!lightbox.open) lightbox.showModal();
    }
    // Builds an <img> (or a placeholder for remote / unresolvable sources).
    function picture(item, ctx, { onOpen, className = 'rich-img' } = {}) {
        const where = resolveSrc(item.src, ctx, { images: true });
        const alt = item.alt || item.caption || item.label || '';
        if (where.error) return el('div', 'rich-img-missing', `Image unavailable: ${where.error}`, { role: 'img', 'aria-label': alt || 'Image unavailable' });
        if (where.remote) {
            const box = el('div', 'rich-img-missing remote');
            box.append(el('span', '', 'Remote image not loaded'), el('span', 'rich-img-url', where.remote));
            box.append(button('Load image', 'rich-link-btn', () => { const img = el('img', className, undefined, { src: where.remote, alt, referrerpolicy: 'no-referrer' }); box.replaceWith(img); }));
            return box;
        }
        const img = el('img', className, undefined, { src: where.url, alt, loading: 'lazy', decoding: 'async' });
        img.addEventListener('error', () => {
            const box = el('div', 'rich-img-missing', `Image unavailable: ${item.src}`, { role: 'img', 'aria-label': alt || 'Image unavailable' });
            img.replaceWith(box);
            // The file endpoint explains refusals in JSON; surface that reason when there is one.
            if (!where.url.startsWith('data:')) fetch(where.url, { credentials: 'same-origin' }).then(r => (r.ok ? null : r.json())).then(b => { if (b?.error) box.textContent = `Image unavailable: ${item.src} — ${b.error}`; }).catch(() => {});
        });
        if (onOpen) {
            img.tabIndex = 0;
            img.setAttribute('role', 'button');
            img.setAttribute('aria-label', `Enlarge${alt ? ': ' + alt : ' image'}`);
            img.addEventListener('click', onOpen);
            img.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onOpen(); } });
        }
        img._url = where.url;
        return img;
    }
    function renderImages(spec, ctx) {
        const { fig, body } = card('images', spec);
        const n = spec.items.length;
        const cols = spec.columns || (n === 1 ? 1 : n === 2 || n === 4 ? 2 : 3);
        const grid = el('div', cols > 1 ? 'rich-grid multi' : 'rich-grid');
        grid.style.setProperty('--cols', cols);
        const viewable = [];
        spec.items.forEach(item => {
            const cell = el('figure', 'rich-tile');
            const frame = el('div', 'rich-tile-frame');
            const entry = { ...item };
            const img = picture(item, ctx, { onOpen: () => openLightbox(viewable, viewable.indexOf(entry)) });
            if (img._url) { entry.url = img._url; viewable.push(entry); }
            frame.append(img);
            if (item.label) frame.append(el('span', 'rich-tile-label', item.label));
            cell.append(frame);
            if (item.caption) { const c = el('figcaption', 'rich-tile-caption'); inlineMd(item.caption, c, ctx); cell.append(c); }
            grid.append(cell);
        });
        body.append(grid);
        return fig;
    }

    // ---------- compare ----------
    function renderCompare(spec, ctx) {
        let mode = spec.mode || defaultOf('compare', 'mode') || 'slider';
        const stage = el('div', 'rich-compare-stage');
        const tools = [segmented([['slider', 'Slider'], ['side_by_side', 'Side by side']], mode, key => { mode = key; paint(); }, 'Comparison mode')];
        const { fig, body } = card('compare', spec, { tools });
        body.append(stage);
        const label = (side, fallback) => spec[side].label || fallback;
        function paint() {
            stage.replaceChildren();
            stage.dataset.mode = mode;
            if (mode === 'side_by_side') {
                const grid = el('div', 'rich-grid');
                grid.style.setProperty('--cols', 2);
                const items = [];
                for (const [side, fallback] of [['before', 'Before'], ['after', 'After']]) {
                    const cell = el('figure', 'rich-tile');
                    const frame = el('div', 'rich-tile-frame');
                    const entry = { ...spec[side], label: label(side, fallback) };
                    const img = picture(spec[side], ctx, { onOpen: () => openLightbox(items, items.indexOf(entry)) });
                    if (img._url) { entry.url = img._url; items.push(entry); }
                    frame.append(img, el('span', 'rich-tile-label', label(side, fallback)));
                    cell.append(frame);
                    if (spec[side].caption) cell.append(el('figcaption', 'rich-tile-caption', spec[side].caption));
                    grid.append(cell);
                }
                stage.append(grid);
                return;
            }
            const box = el('div', 'rich-compare');
            const after = picture(spec.after, ctx, { className: 'rich-compare-img after' });
            const beforeWrap = el('div', 'rich-compare-before');
            const before = picture(spec.before, ctx, { className: 'rich-compare-img before' });
            beforeWrap.append(before);
            const handle = el('div', 'rich-compare-handle', undefined, { 'aria-hidden': 'true' });
            handle.append(el('span', 'rich-compare-knob', '‹ ›'));
            const range = el('input', 'rich-compare-range', undefined, { type: 'range', min: '0', max: '100', step: '0.5', value: '50', 'aria-label': `Reveal ${label('before', 'before')} versus ${label('after', 'after')}`, 'aria-valuetext': '50% before' });
            const set = pct => {
                box.style.setProperty('--pos', `${pct}%`);
                range.setAttribute('aria-valuetext', `${Math.round(pct)}% ${label('before', 'before')}`);
            };
            range.addEventListener('input', () => set(Number(range.value)));
            set(50);
            box.append(after, beforeWrap, handle, range, el('span', 'rich-compare-tag left', label('before', 'Before')), el('span', 'rich-compare-tag right', label('after', 'After')));
            stage.append(box);
        }
        paint();
        return fig;
    }

    // ---------- overlay ----------
    function renderOverlay(spec, ctx) {
        const { fig, body } = card('overlay', spec);
        const box = el('div', 'rich-overlay');
        const base = picture({ src: spec.base, alt: spec.base_label || spec.title || 'Base image' }, ctx, { className: 'rich-overlay-base' });
        box.append(base);
        const controls = el('div', 'rich-overlay-controls');
        if (spec.base_label) controls.append(el('div', 'rich-overlay-base-label', spec.base_label));
        spec.layers.forEach((layer, i) => {
            const img = picture({ src: layer.src, alt: layer.label || `Layer ${i + 1}` }, ctx, { className: 'rich-overlay-layer' });
            const opacity = layer.opacity ?? 0.5;
            img.style.opacity = String(opacity);
            img.style.mixBlendMode = layer.blend && layer.blend !== 'normal' ? layer.blend : '';
            const visible = layer.visible ?? true;
            img.hidden = !visible;
            box.append(img);
            const row = el('div', 'rich-overlay-row');
            const id = `rich-ov-${Math.random().toString(36).slice(2, 9)}`;
            const toggle = el('input', '', undefined, { type: 'checkbox', id });
            toggle.checked = visible;
            const name = el('label', 'rich-overlay-name', layer.label || `Layer ${i + 1}`, { for: id });
            const slider = el('input', 'rich-overlay-opacity', undefined, { type: 'range', min: '0', max: '1', step: '0.05', value: String(opacity), 'aria-label': `${layer.label || `Layer ${i + 1}`} opacity` });
            const pct = el('span', 'rich-overlay-pct', `${Math.round(opacity * 100)}%`);
            toggle.addEventListener('change', () => { img.hidden = !toggle.checked; row.classList.toggle('off', !toggle.checked); });
            slider.addEventListener('input', () => { img.style.opacity = slider.value; pct.textContent = `${Math.round(slider.value * 100)}%`; });
            row.classList.toggle('off', !visible);
            row.append(toggle, name, slider, pct);
            controls.append(row);
        });
        body.append(box, controls);
        return fig;
    }

    // ---------- sources, links, metrics, callout, artifact ----------
    const SOURCE_ICON = { paper: '📄', repo: '⌥', dataset: '▦', web: '🌐', log: '◆', file: '🗎', other: '•' };
    function renderSources(spec, ctx) {
        const { fig, body } = card('sources', { title: spec.title || 'Sources' });
        const list = el('ol', 'rich-sources');
        spec.items.forEach(item => {
            const kind = item.kind || (item.log ? 'log' : item.path ? 'file' : item.url && /arxiv\.org|doi\.org|openreview|aclanthology|proceedings|\.pdf$/i.test(item.url) ? 'paper' : item.url && /github\.com|gitlab\.com|huggingface\.co\/(?!datasets)/i.test(item.url) ? 'repo' : item.url ? 'web' : 'other');
            const li = el('li', `rich-source kind-${kind}`);
            li.append(el('span', 'rich-source-icon', SOURCE_ICON[kind] || '•', { 'aria-hidden': 'true', title: kind }));
            const main = el('div', 'rich-source-main');
            let title;
            if (item.log) title = anchor(`log#${item.log}`, item.title, 'rich-source-title');
            else if (item.url) title = anchor(item.url, item.title, 'rich-source-title');
            else if (item.path) {
                const where = resolveSrc(item.path, ctx);
                title = where.url ? el('a', 'rich-source-title', item.title, { href: where.url, target: '_blank', rel: 'noopener noreferrer' }) : el('span', 'rich-source-title', item.title);
            } else title = el('span', 'rich-source-title', item.title);
            main.append(title);
            const meta = [item.authors, item.year, item.log ? `log#${item.log}` : item.url ? (() => { try { return new URL(item.url).hostname.replace(/^www\./, ''); } catch { return ''; } })() : item.path].filter(Boolean);
            if (meta.length) main.append(el('div', 'rich-source-meta', meta.join(' · ')));
            if (item.note) { const note = el('div', 'rich-source-note'); inlineMd(item.note, note, ctx); main.append(note); }
            li.append(main);
            list.append(li);
        });
        body.append(list);
        return fig;
    }
    const LINK_ICON = { log: '◆', chat: '💬', issues: '⊙', project: '▣', projects: '▣', notes: '▤', tasks: '✓', url: '↗' };
    function renderLinks(spec) {
        const { fig, body } = card('links', spec);
        const row = el('div', 'rich-links');
        for (const item of spec.items) {
            const link = linkFor(item.target);
            const a = anchor(item.target, '', 'rich-chip');
            a.append(el('span', 'rich-chip-icon', LINK_ICON[link?.kind] || '→', { 'aria-hidden': 'true' }), el('span', 'rich-chip-label', item.label));
            const hint = item.note ? `${item.label} — ${item.note}` : item.target;
            a.title = hint;
            if (item.note) a.append(el('span', 'rich-chip-note', item.note));
            row.append(a);
        }
        body.append(row);
        return fig;
    }
    function deltaSign(delta) {
        if (typeof delta === 'number') return Math.sign(delta);
        const s = String(delta).trim();
        if (/^[+↑▲]/.test(s)) return 1;
        if (/^[-−–↓▼]/.test(s)) return -1;
        return 0;
    }
    function renderMetrics(spec, ctx) {
        const { fig, body } = card('metrics', spec);
        const grid = el('div', 'rich-metrics');
        grid.style.setProperty('--n', Math.min(spec.items.length, 4));
        for (const item of spec.items) {
            const tile = item.href ? anchor(item.href, '', 'rich-metric linked') : el('div', 'rich-metric');
            tile.append(el('div', 'rich-metric-label', item.label));
            const value = el('div', 'rich-metric-value');
            value.append(el('span', '', typeof item.value === 'number' ? fmt(item.value) : item.value));
            if (item.unit) value.append(el('span', 'rich-metric-unit', item.unit));
            tile.append(value);
            if (item.delta !== undefined && item.delta !== '') {
                const sign = deltaSign(item.delta);
                const dir = item.direction || 'up_good';
                const tone = dir === 'neutral' || !sign ? 'neutral' : (sign > 0) === (dir === 'up_good') ? 'good' : 'bad';
                const text = typeof item.delta === 'number' ? (item.delta > 0 ? '+' : '') + fmt(item.delta) : item.delta;
                const d = el('div', `rich-metric-delta ${tone}`);
                d.append(el('span', 'rich-metric-arrow', sign > 0 ? '▲' : sign < 0 ? '▼' : '●', { 'aria-hidden': 'true' }), el('span', '', text));
                d.title = tone === 'good' ? 'Improvement' : tone === 'bad' ? 'Regression' : 'Change';
                tile.append(d);
            }
            if (item.note) { const note = el('div', 'rich-metric-note'); inlineMd(item.note, note, ctx); tile.append(note); }
            if (tile.tagName === 'A') {
                const link = linkFor(item.href);
                const go = link.kind === 'log' ? item.href.trim().toLowerCase() : '↗';
                tile.append(el('span', 'rich-metric-go', go, { 'aria-hidden': 'true' }));
                tile.title = link.kind === 'log' ? `Open ${go} in the Research Log` : `Open ${item.href}`;
            }
            grid.append(tile);
        }
        body.append(grid);
        return fig;
    }
    const CALLOUT_ICON = { info: 'i', warning: '!', success: '✓', failure: '×' };
    function renderCallout(spec, ctx) {
        const tone = spec.tone || defaultOf('callout', 'tone') || 'info';
        const box = el('aside', `rich-card rich-callout tone-${tone}`, undefined, { role: tone === 'failure' || tone === 'warning' ? 'alert' : 'note' });
        box.removeAttribute('role');
        box.setAttribute('aria-label', `${tone[0].toUpperCase() + tone.slice(1)}${spec.title ? ': ' + spec.title : ''}`);
        box.append(el('span', 'rich-callout-icon', CALLOUT_ICON[tone], { 'aria-hidden': 'true' }));
        const main = el('div', 'rich-callout-main');
        if (spec.title) { const t = el('div', 'rich-callout-title'); inlineMd(spec.title, t, ctx); main.append(t); }
        main.append(md(spec.text, ctx));
        box.append(main);
        return box;
    }
    function renderArtifact(spec, ctx) {
        const where = resolveSrc(spec.path, ctx);
        const tools = [];
        let frame = null;
        if (where.url) {
            tools.push(button('Reload', 'rich-tool-btn', () => { if (frame) frame.src = where.url; }, { title: 'Reload the artifact' }));
            tools.push(el('a', 'rich-tool-btn', 'Open ↗', { href: where.url, target: '_blank', rel: 'noopener noreferrer', title: 'Open in a new tab' }));
        }
        const { fig, body } = card('artifact', { title: spec.title || spec.path.split('/').pop(), caption: spec.caption }, { tools });
        if (where.remote) { body.append(notice('Artifacts must be project files; remote pages are not embedded.', 'warn')); return fig; }
        if (where.error) { body.append(notice(`Artifact unavailable: ${where.error}`, 'warn')); return fig; }
        frame = el('iframe', 'rich-artifact-frame', undefined, { src: where.url, sandbox: 'allow-scripts', loading: 'lazy', referrerpolicy: 'no-referrer', title: spec.title || `Artifact ${spec.path}` });
        frame.style.height = `${spec.height || defaultOf('artifact', 'height') || 520}px`;
        body.append(frame);
        return fig;
    }

    // ---------- mermaid ----------
    function renderMermaid(source, host) {
        const fig = el('figure', 'rich-card rich-diagram');
        const frame = el('div', 'rich-diagram-frame');
        const width = (host?.clientWidth || host?.parentElement?.clientWidth || 640) - 34;
        let graph = null;
        try { graph = typeof hubDiagram !== 'undefined' ? hubDiagram.mermaid(source, width, { tooltips: true, wrapLR: true }) : null; } catch { graph = null; }
        frame.append(graph || el('p', 'rich-notice', 'This diagram type is not supported by the built-in renderer; its source is shown below.'));
        fig.append(frame);
        const details = el('details', 'rich-raw');
        details.append(el('summary', '', 'Diagram source'));
        const pre = el('pre', 'md-pre');
        pre.append(el('code', '', source));
        details.append(pre);
        if (!graph) details.open = true;
        fig.append(details);
        return fig;
    }

    const RENDERERS = { chart: renderChart, table: renderTable, metrics: renderMetrics, images: renderImages, compare: renderCompare, overlay: renderOverlay, sources: renderSources, links: renderLinks, artifact: renderArtifact, callout: renderCallout };

    // ---------- custom element ----------
    // Re-rendered streaming drafts hand finished components over instead of rebuilding them (charts keep state).
    const streamCache = new Map();
    const cacheKey = (kind, body, ctx) => `${ctx?.thread ?? ''}\u0000${kind}\u0000${body}`;

    class HubRichElement extends HTMLElement {
        connectedCallback() {
            if (this._started || !this._kind) return;
            this._started = true;
            this.classList.add('rich-host');
            if (this._kind === 'mermaid') { this.draw(); return; }
            if (schema || schemaError) this.draw();
            else {
                this.append(skeleton(64, `Preparing ${LABELS[this._kind] || this._kind}…`));
                ready.then(() => this.draw());
            }
        }
        draw() {
            let node;
            try {
                node = this.build();
            } catch (e) {
                node = errorCard(this._kind, [`renderer error: ${e.message}`], this._body);
            }
            this.replaceChildren(node);
        }
        build() {
            const kind = this._kind, body = this._body, ctx = this._ctx || {};
            if (kind === 'mermaid') return renderMermaid(body, this);
            const errors = validate(kind, body) || ['component schema unavailable'];
            if (errors.length) return errorCard(kind, errors, body);
            const spec = JSON.parse(body);
            if (kind === 'artifact' && ctx.streaming) {
                const { fig, body: inner } = card('artifact', { title: spec.title || spec.path });
                inner.append(skeleton(Math.min(spec.height || 520, 220), 'The artifact loads when the reply finishes…'));
                return fig;
            }
            return RENDERERS[kind](spec, ctx);
        }
    }
    if (!customElements.get('hub-rich')) customElements.define('hub-rich', HubRichElement);

    function handles(info) { return info === 'mermaid' || TYPES.includes(info); }
    // Builds the element for one fenced block. ctx: {thread, streaming, closed}.
    function block(kind, body, ctx = {}) {
        if (ctx.streaming && ctx.closed === false) {
            const host = el('div', 'rich-host rich-pending');
            host.append(skeleton(kind === 'chart' ? 220 : 72, `Writing ${LABELS[kind] || kind}…`));
            return host;
        }
        const cacheable = kind !== 'artifact';
        const key = cacheKey(kind, body, ctx);
        if (cacheable && streamCache.has(key)) {
            const node = streamCache.get(key);
            if (!ctx.streaming) streamCache.delete(key);
            return node;
        }
        const node = document.createElement('hub-rich');
        node._kind = kind; node._body = body; node._ctx = { thread: ctx.thread, streaming: !!ctx.streaming };
        node.dataset.type = kind;
        if (ctx.streaming && cacheable) {
            streamCache.set(key, node);
            if (streamCache.size > 48) streamCache.delete(streamCache.keys().next().value);
        }
        return node;
    }
    // Markdown image ![alt](src): local / log-asset / data images inline; remote images become links.
    function inlineImage(alt, src, ctx) {
        const where = resolveSrc(src, ctx, { images: true });
        if (where.remote) { const a = el('a', '', alt || where.remote, { href: where.remote, target: '_blank', rel: 'noopener noreferrer' }); return a; }
        if (where.error) return el('span', 'rich-inline-missing', `[image unavailable: ${alt || src}]`, { title: where.error });
        const item = { src, alt, caption: alt, url: where.url };
        return picture(item, ctx, { className: 'md-img', onOpen: () => openLightbox([item], 0) });
    }

    return { TYPES, ready, handles, block, validate, resolveSrc, fileUrl, linkFor, anchor, inlineImage, loadPlotly, get schema() { return schema; } };
})();
