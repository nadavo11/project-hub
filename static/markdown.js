const hubMarkdown = (() => {
    const SYMBOLS = {
        alpha: 'α', beta: 'β', gamma: 'γ', delta: 'δ', epsilon: 'ε', theta: 'θ', lambda: 'λ', mu: 'μ', pi: 'π',
        rho: 'ρ', sigma: 'σ', tau: 'τ', phi: 'φ', omega: 'ω', Gamma: 'Γ', Delta: 'Δ', Theta: 'Θ', Lambda: 'Λ',
        Pi: 'Π', Sigma: 'Σ', Phi: 'Φ', Omega: 'Ω', times: '×', cdot: '·', pm: '±', leq: '≤', le: '≤', geq: '≥',
        ge: '≥', neq: '≠', ne: '≠', approx: '≈', infty: '∞', sum: '∑', prod: '∏', int: '∫', partial: '∂',
        nabla: '∇', rightarrow: '→', to: '→', leftarrow: '←', Rightarrow: '⇒', Leftrightarrow: '⇔', in: '∈',
        forall: '∀', exists: '∃', ldots: '…', dots: '…', cdots: '⋯', sqrt: '√', degree: '°',
    };

    function el(tag, className, text) {
        const e = document.createElement(tag);
        if (className) e.className = className;
        if (text !== undefined) e.textContent = text;
        return e;
    }

    // Parses a TeX subset into DOM: \frac, \sqrt, ^, _, {}, Greek and operator symbols.
    function math(src) {
        let i = 0;
        function group() {
            if (src[i] === '{') {
                i++;
                const out = seq('}');
                i++;
                return out;
            }
            const frag = document.createDocumentFragment();
            if (i < src.length) {
                if (src[i] === '\\') frag.append(command());
                else frag.append(src[i++]);
            }
            return frag;
        }
        function command() {
            i++;
            let name = '';
            while (i < src.length && /[a-zA-Z]/.test(src[i])) name += src[i++];
            if (!name) return src[i] ? src[i++] : '';
            if (name === 'frac') {
                const f = el('span', 'md-frac');
                const n = el('span', 'md-num'), d = el('span', 'md-den');
                n.append(group()); d.append(group()); f.append(n, d);
                return f;
            }
            if (name === 'sqrt') {
                const s = el('span', 'md-sqrt');
                s.append('√', el('span', 'md-radicand'));
                s.lastChild.append(group());
                return s;
            }
            if (name === 'text' || name === 'mathrm') return group();
            return SYMBOLS[name] || name;
        }
        function seq(stop) {
            const frag = document.createDocumentFragment();
            while (i < src.length && src[i] !== stop) {
                const c = src[i];
                if (c === '^' || c === '_') {
                    i++;
                    const s = el('span', c === '^' ? 'md-sup' : 'md-sub');
                    s.append(group());
                    frag.append(s);
                } else if (c === '{') frag.append(group());
                else if (c === '\\') frag.append(command());
                else { frag.append(c); i++; }
            }
            return frag;
        }
        return seq();
    }

    // Real LaTeX via the vendored KaTeX; the subset parser above is the fallback.
    function tex(src, display) {
        if (typeof katex !== 'undefined') {
            const s = el('span', 'md-katex');
            try {
                katex.render(src, s, { displayMode: !!display, throwOnError: false, trust: false, strict: 'ignore' });
                return s;
            } catch (e) { /* fall through */ }
        }
        return math(src);
    }

    const INLINE = /(`[^`\n]+`)|(\$\$[^$]+\$\$)|(\$[^$\n]+\$)|(\*\*[^*]+\*\*|__[^_]+__)|(\*[^*\s][^*]*\*|\b_[^_\s][^_]*_\b)|(~~[^~]+~~)|(\[[^\]]+\]\([^)\s]+\))|(https?:\/\/[^\s<]+)|(\blog#\d+\b)|(!\[[^\]]*\]\([^)\s]+\))|((?<![\w/#&])#(?:log|chat|issues|notes|tasks)\/\d+(?:\/thread\/\d+)?\b)/i;
    // In-app targets open in the same tab: #log/N, #chat/N, log#N, project:<id>.
    const INTERNAL = /^(log#\d+|#(log|chat|issues|notes|tasks|projects)(\/[\w.-]+)*|project:[\w.-]+)$/i;

    function safeUrl(url) {
        try {
            const u = new URL(url, location.href);
            return ['http:', 'https:', 'mailto:'].includes(u.protocol) ? u.href : null;
        } catch { return null; }
    }
    function link(label, url, parent) {
        if (INTERNAL.test(url)) {
            if (typeof hubRich !== 'undefined') { parent.append(hubRich.anchor(url, label, 'md-logref')); return; }
            const a = el('a', 'md-logref', label);
            a.href = /^log#/i.test(url) ? '#log/' + url.slice(4) : url.startsWith('#') ? url : '#projects';
            parent.append(a);
            return;
        }
        const href = safeUrl(url);
        if (!href) { parent.append(label); return; }
        const a = el('a', '', label);
        a.href = href; a.target = '_blank'; a.rel = 'noopener noreferrer';
        parent.append(a);
    }

    function inline(text, parent, ctx) {
        while (text) {
            const m = INLINE.exec(text);
            if (!m) { parent.append(text); return; }
            if (m.index) parent.append(text.slice(0, m.index));
            const t = m[0];
            if (m[1]) parent.append(el('code', 'md-code', t.slice(1, -1)));
            else if (m[2]) { const s = el('span', 'md-math md-math-block'); s.append(tex(t.slice(2, -2), true)); parent.append(s); }
            else if (m[3]) { const s = el('span', 'md-math'); s.append(tex(t.slice(1, -1), false)); parent.append(s); }
            else if (m[4]) { const s = el('strong'); inline(t.slice(2, -2), s, ctx); parent.append(s); }
            else if (m[5]) { const s = el('em'); inline(t.slice(1, -1), s, ctx); parent.append(s); }
            else if (m[6]) { const s = el('del'); inline(t.slice(2, -2), s, ctx); parent.append(s); }
            else if (m[7]) { const k = t.indexOf(']('); link(t.slice(1, k), t.slice(k + 2, -1), parent); }
            else if (m[9]) { const a = el('a', 'md-logref', t); a.href = '#log/' + t.slice(4); parent.append(a); }
            else if (m[10]) {
                const k = t.indexOf('](');
                const alt = t.slice(2, k), src = t.slice(k + 2, -1);
                if (typeof hubRich !== 'undefined') parent.append(hubRich.inlineImage(alt, src, ctx));
                else link(alt || src, src, parent);
            }
            else if (m[11]) { const a = el('a', 'md-logref', t); a.href = t; parent.append(a); }
            else { const url = t.replace(/[.,;:!?)]+$/, ''); link(url, url, parent); parent.append(t.slice(url.length)); }
            text = text.slice(m.index + t.length);
        }
    }

    // ctx (optional): {thread, streaming}. thread resolves project-relative files; streaming shows placeholders
    // for component fences that are still being written.
    function render(source, ctx) {
        const root = el('div', 'md');
        const lines = String(source).replace(/\r\n?/g, '\n').split('\n');
        let i = 0;
        const isRow = (l) => l !== undefined && l.includes('|');
        const isSep = (l) => l !== undefined && /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/.test(l) && l.includes('|');
        const cells = (l) => l.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(c => c.trim());
        const isBlockStart = (l) => /^(#{1,6}\s|```|>\s?|\s*([-*+]|\d+[.)])\s|\s*(---+|\*\*\*+)\s*$|\$\$)/.test(l);
        while (i < lines.length) {
            const line = lines[i];
            if (!line.trim()) { i++; continue; }
            let m;
            if (/^```/.test(line)) {
                const info = (line.slice(3).trim().split(/\s+/)[0] || '').toLowerCase();
                const code = [];
                i++;
                while (i < lines.length && !/^```/.test(lines[i])) code.push(lines[i++]);
                const closed = i < lines.length;
                i++;
                if (typeof hubRich !== 'undefined' && hubRich.handles(info)) {
                    root.append(hubRich.block(info, code.join('\n'), { thread: ctx?.thread, streaming: !!ctx?.streaming, closed }));
                    continue;
                }
                const pre = el('pre', 'md-pre');
                pre.append(el('code', '', code.join('\n')));
                root.append(pre);
            } else if (line.trim().startsWith('$$')) {
                let body = line.trim().slice(2);
                const one = body.endsWith('$$') && body.length >= 2;
                if (one) body = body.slice(0, -2);
                i++;
                while (!one && i < lines.length) {
                    const l = lines[i++];
                    if (l.includes('$$')) { body += '\n' + l.slice(0, l.indexOf('$$')); break; }
                    body += '\n' + l;
                }
                const d = el('div', 'md-math md-math-block');
                d.append(tex(body.trim(), true));
                root.append(d);
            } else if (isRow(line) && isSep(lines[i + 1])) {
                const aligns = cells(lines[i + 1]).map(c => c.startsWith(':') && c.endsWith(':') ? 'center' : c.endsWith(':') ? 'right' : '');
                const table = el('table', 'md-table');
                const addRow = (parent, tag, row) => {
                    const tr = el('tr');
                    row.forEach((c, k) => { const cell = el(tag); if (aligns[k]) cell.style.textAlign = aligns[k]; inline(c, cell, ctx); tr.append(cell); });
                    parent.append(tr);
                };
                const thead = el('thead'), tbody = el('tbody');
                addRow(thead, 'th', cells(line));
                i += 2;
                while (i < lines.length && lines[i].trim() && isRow(lines[i])) addRow(tbody, 'td', cells(lines[i++]));
                table.append(thead, tbody);
                const wrap = el('div', 'md-table-wrap');
                wrap.append(table);
                root.append(wrap);
            } else if ((m = /^(#{1,6})\s+(.*?)\s*#*$/.exec(line))) {
                const h = el('h' + m[1].length, 'md-h');
                inline(m[2], h, ctx);
                root.append(h); i++;
            } else if (/^\s*(---+|\*\*\*+)\s*$/.test(line)) {
                root.append(el('hr')); i++;
            } else if (/^>\s?/.test(line)) {
                const q = el('blockquote');
                const body = [];
                while (i < lines.length && /^>\s?/.test(lines[i])) body.push(lines[i++].replace(/^>\s?/, ''));
                q.append(...render(body.join('\n'), ctx).childNodes);
                root.append(q);
            } else if (/^\s*([-*+]|\d+[.)])\s/.test(line)) {
                const ordered = /^\s*\d/.test(line);
                const list = el(ordered ? 'ol' : 'ul');
                while (i < lines.length && /^\s*([-*+]|\d+[.)])\s/.test(lines[i]) && /^\s*\d/.test(lines[i]) === ordered) {
                    const li = el('li');
                    inline(lines[i].replace(/^\s*([-*+]|\d+[.)])\s+/, ''), li, ctx);
                    list.append(li); i++;
                }
                root.append(list);
            } else {
                const p = el('p');
                const body = [];
                while (i < lines.length && lines[i].trim() && (body.length === 0 || !(isBlockStart(lines[i]) || (isRow(lines[i]) && isSep(lines[i + 1]))))) body.push(lines[i++]);
                body.forEach((l, k) => { if (k) p.append(el('br')); inline(l, p, ctx); });
                root.append(p);
            }
        }
        return root;
    }

    return { render, inline, tex };
})();
