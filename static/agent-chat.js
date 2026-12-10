const BACKEND_TITLES = { copilot: 'GitHub Copilot', agy: 'Antigravity (agy)', claude: 'Claude Code', codex: 'OpenAI Codex' };
const BACKEND_LABELS = { copilot: 'Copilot', agy: 'Antigravity', claude: 'Claude Code', codex: 'Codex' };
const RESUME_COMMANDS = { copilot: 'copilot --resume=', agy: 'agy --conversation=', claude: 'claude --resume ', codex: 'codex resume ' };
const hubAgentIdentity = (() => {
    const EMOJI = ['🦊','🐙','🦉','🐳','🦄','🐲','🦖','🐼','🦩','🐸','🦔','🐝','🦋','🐧','🦝','🐯','🦜','🐢','🦦','🐨','👾','🛸','🧙','🧚'];
    const ACTOR = /^agent-([0-9a-f]{8})$/;
    function look(short) {
        let h = 2166136261, g = 0x9e3779b9;
        for (const c of short) { h = Math.imul(h ^ c.charCodeAt(0), 16777619) >>> 0; g = Math.imul(g ^ c.charCodeAt(0), 2246822519) >>> 0; }
        return { emoji: EMOJI[h % EMOJI.length], hue: h % 360, seed: h.toString(36) + g.toString(36) };
    }
    function avatar(short, className = 'msg-avatar') {
        const v = look(short), box = document.createElement('span');
        box.className = className; box.textContent = v.emoji; box.setAttribute('aria-hidden', 'true');
        box.style.background = `linear-gradient(145deg, hsl(${v.hue} 80% 65%), hsl(${(v.hue + 60) % 360} 80% 75%))`;
        const img = document.createElement('img');
        img.className = 'msg-avatar-img'; img.alt = ''; img.loading = 'lazy'; img.referrerPolicy = 'no-referrer';
        img.onload = () => { box.textContent = ''; box.append(img); };
        img.src = `https://api.dicebear.com/9.x/thumbs/svg?seed=${encodeURIComponent(v.seed)}`;
        return box;
    }
    const actorShort = actor => ACTOR.exec(actor || '')?.[1] || '';
    const name = short => `Agent ${short}`;
    return { avatar, actorShort, name };
})();


// Pure helpers for the agent chat timeline: icons, formatting, tool normalisation, diffs and forms.
const hubChatKit = (() => {
    const SVG_NS = 'http://www.w3.org/2000/svg';
    const ICONS = {
        read: 'M6 3h8l4 4v14H6z M14 3v4h4 M9 12h6 M9 16h6',
        edit: 'M4 20h4L19 9l-4-4L4 16z M13 7l4 4',
        delete: 'M5 7h14 M9 7V4h6v3 M7 7l1 13h8l1-13',
        move: 'M4 12h14 M14 7l5 5-5 5',
        search: 'M10.5 4a6.5 6.5 0 1 0 0 13a6.5 6.5 0 1 0 0-13z M15.5 15.5L20 20',
        execute: 'M4 5h16v14H4z M7 9l3 3-3 3 M12 15h5',
        think: 'M12 3a6 6 0 0 0-3.5 10.9V17h7v-3.1A6 6 0 0 0 12 3z M9.5 21h5',
        fetch: 'M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18z M3 12h18 M12 3c3 3 3 15 0 18 M12 3c-3 3-3 15 0 18',
        other: 'M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.4-.6-.6-2.4z',
        subagent: 'M12 4a3 3 0 1 0 0 6a3 3 0 1 0 0-6z M6 20v-1a6 6 0 0 1 12 0v1 M19 8l2 2-2 2 M5 8l-2 2 2 2',
        plan: 'M9 6h11 M9 12h11 M9 18h11 M4.5 6h.01 M4.5 12h.01 M4.5 18h.01',
        shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z M9 12l2 2 4-4',
        question: 'M12 21a9 9 0 1 0 0-18a9 9 0 1 0 0 18z M9.6 9.2a2.5 2.5 0 1 1 3.4 2.3c-.6.3-1 .9-1 1.6v.4 M12 17h.01',
        bell: 'M6 16v-5a6 6 0 0 1 12 0v5l2 2H4z M10 21h4',
        clock: 'M12 21a9 9 0 1 0 0-18a9 9 0 1 0 0 18z M12 7v5l3 2',
        copy: 'M9 9h11v11H9z M5 15H4V4h11v1',
        check: 'M5 12.5l4.5 4.5L19 7.5',
        warn: 'M12 3.5l9.5 16.5h-19z M12 10v4.5 M12 17.5h.01',
        x: 'M6 6l12 12 M18 6L6 18',
        chevron: 'M9 6l6 6-6 6',
        compact: 'M4 9h16 M4 15h16 M12 3v3.5 M12 17.5V21 M9.5 5l2.5 1.5L14.5 5 M9.5 19l2.5-1.5 2.5 1.5',
        down: 'M12 5v14 M6 13l6 6 6-6',
        stop: 'M7 7h10v10H7z',
        send: 'M4 12l16-8-6 16-2.5-6.5z',
        dot: 'M12 10a2 2 0 1 0 0 4a2 2 0 1 0 0-4z',
        hub: 'M4 6.5L12 3l8 3.5v11L12 21l-8-3.5z M4 6.5l8 3.5 8-3.5 M12 10v11',
        flow: 'M6 3v7a4 4 0 0 0 4 4h9 M15 10l4 4-4 4 M6 21v-4',
        spec: 'M7 3h10v18H7z M10 8h4 M10 12h4 M10 16h2',
        spark: 'M12 3l1.9 5.6L19.5 10.5l-5.6 1.9L12 18l-1.9-5.6L4.5 10.5l5.6-1.9z M19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z',
    };
    function icon(name, className = 'ic') {
        const svg = document.createElementNS(SVG_NS, 'svg');
        svg.setAttribute('viewBox', '0 0 24 24');
        svg.setAttribute('class', className);
        svg.setAttribute('aria-hidden', 'true');
        svg.setAttribute('fill', 'none');
        svg.setAttribute('stroke', 'currentColor');
        svg.setAttribute('stroke-width', '1.8');
        svg.setAttribute('stroke-linecap', 'round');
        svg.setAttribute('stroke-linejoin', 'round');
        const path = document.createElementNS(SVG_NS, 'path');
        path.setAttribute('d', ICONS[name] || ICONS.other);
        svg.append(path);
        return svg;
    }
    // Builds DOM nodes only; strings become text nodes so agent output never reaches innerHTML.
    function el(tag, className, ...children) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        for (const child of children) {
            if (child === null || child === undefined || child === false) continue;
            node.append(child instanceof Node ? child : String(child));
        }
        return node;
    }
    function parse(value, fallback = null) {
        if (value === null || value === undefined || value === '') return fallback;
        if (typeof value !== 'string') return value;
        try { return JSON.parse(value); } catch { return fallback; }
    }
    function duration(seconds) {
        if (!Number.isFinite(seconds) || seconds < 0) return '';
        if (seconds < 1) return `${Math.max(0.1, Math.round(seconds * 10) / 10).toFixed(1)} s`;
        if (seconds < 10) return `${(Math.floor(seconds * 10) / 10).toFixed(1)} s`;
        if (seconds < 60) return `${Math.floor(seconds)} s`;
        if (seconds < 3600) return `${Math.floor(seconds / 60)}m ${String(Math.floor(seconds % 60)).padStart(2, '0')}s`;
        return `${Math.floor(seconds / 3600)}h ${String(Math.floor((seconds % 3600) / 60)).padStart(2, '0')}m`;
    }
    function tokens(count) {
        const n = Number(count) || 0;
        if (n < 1000) return String(n);
        if (n < 1e6) return `${n < 10000 ? (Math.round(n / 100) / 10).toString() : Math.round(n / 1000)}k`;
        return `${Math.round(n / 1e5) / 10}M`;
    }
    const clock = seconds => new Date(seconds * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    const basename = path => String(path || '').replace(/[\\/]+$/, '').split(/[\\/]/).pop() || String(path || '');
    const oneLine = (text, limit = 90) => {
        const line = String(text ?? '').replace(/\s+/g, ' ').trim();
        return line.length > limit ? line.slice(0, limit - 1) + '…' : line;
    };
    const KIND_RULES = [
        [/^(task|agent|subagent|delegate|spawn_agent|run_subagent|launch_agent)$/i, 'subagent'],
        [/(^|_)(view|read|cat|open|read_file|get_file|ls|list_dir|list_files)($|_)/i, 'read'],
        [/(str_replace|edit|write|create|apply_patch|patch|insert|multi_edit|notebook_edit)/i, 'edit'],
        [/(delete|remove|^rm$)/i, 'delete'],
        [/(^|_)(move|rename|mv)($|_)/i, 'move'],
        [/(grep|glob|search|find|^rg$|lsp|code_search|semantic)/i, 'search'],
        [/(bash|shell|exec|run|terminal|powershell|command|^sh$)/i, 'execute'],
        [/(fetch|web|http|url|curl|browse)/i, 'fetch'],
        [/(think|reason)/i, 'think'],
    ];
    function guessKind(name) {
        for (const [rule, kind] of KIND_RULES) if (rule.test(String(name || ''))) return kind;
        return 'other';
    }
    const KNOWN_KINDS = new Set(['read', 'edit', 'delete', 'move', 'search', 'execute', 'think', 'fetch', 'other', 'subagent']);
    const pick = (object, ...keys) => {
        if (!object || typeof object !== 'object') return '';
        for (const key of keys) if (typeof object[key] === 'string' && object[key]) return object[key];
        return '';
    };
    const isSpawnInput = input => !!pick(input, 'agent_type', 'subagent_type', 'agentType', 'subagentType');

    // Rebuilds old/new text from a unified diff (Copilot sends edit approvals this way); hunks are separated by an ellipsis line.
    function fromUnified(path, diff) {
        const before = [], after = [];
        let hunks = 0, inHunk = false;
        for (const line of String(diff).split('\n')) {
            if (line.startsWith('@@')) { if (hunks++) { before.push('⋯'); after.push('⋯'); } inHunk = true; continue; }
            if (!inHunk || line.startsWith('\\')) continue;
            if (line.startsWith('+')) after.push(line.slice(1));
            else if (line.startsWith('-')) before.push(line.slice(1));
            else if (line.startsWith(' ')) { before.push(line.slice(1)); after.push(line.slice(1)); }
        }
        if (!hunks) return [];
        while (before.length && before.at(-1) === '' && after.at(-1) === '') { before.pop(); after.pop(); }
        return [{ path, old: before.join('\n'), new: after.join('\n') }];
    }
    function diffsFromInput(input) {
        const path = pick(input, 'path', 'file_path', 'filePath', 'file', 'fileName');
        if (!input || !path) return [];
        if (typeof input.diff === 'string' && input.diff.includes('@@')) return fromUnified(path, input.diff);
        if (typeof input.old_str === 'string' || typeof input.new_str === 'string') return [{ path, old: input.old_str || '', new: input.new_str || '' }];
        if (typeof input.old_string === 'string' || typeof input.new_string === 'string') return [{ path, old: input.old_string || '', new: input.new_string || '' }];
        if (typeof input.file_text === 'string') return [{ path, old: '', new: input.file_text }];
        if (typeof input.content === 'string' && /create|write/i.test(input.command || '')) return [{ path, old: '', new: input.content }];
        return [];
    }
    function normalizeError(error) {
        if (!error) return null;
        if (typeof error === 'string') return { message: error };
        if (typeof error === 'object') return { code: error.code || '', message: error.message || JSON.stringify(error) };
        return { message: String(error) };
    }
    function fromStructured(event) {
        const data = event.data || {};
        const input = data.input ?? data.rawInput ?? null;
        const title = data.title || event.text || '';
        let kind = data.kind && KNOWN_KINDS.has(data.kind) ? data.kind : guessKind(data.name || title);
        if (isSpawnInput(input) || data.subagent) kind = 'subagent';
        const diffs = Array.isArray(data.diffs) && data.diffs.length ? data.diffs : kind === 'edit' ? diffsFromInput(input) : [];
        return {
            key: `tool:${event.job}:${event.call_id || event.id}`, id: event.call_id || String(event.id), row: event.id, job: event.job,
            name: data.name || '', title, kind, status: event.status || 'completed', input,
            output: typeof data.output === 'string' ? data.output : data.output ? JSON.stringify(data.output, null, 2) : '',
            diffs, locations: Array.isArray(data.locations) ? data.locations : [],
            started: data.started || event.created, ended: data.ended || null,
            duration: Number.isFinite(data.duration) ? data.duration : null,
            error: normalizeError(data.error), permission: data.permission || null, truncated: !!data.truncated,
            agent: event.agent || '', parent: event.parent || '', updated: event.updated || event.created,
        };
    }
    function fromLegacy(start, complete, running) {
        const begin = parse(start?.text, {}) || {};
        const end = parse(complete?.text, {}) || {};
        const name = begin.toolName || end.toolName || 'tool';
        const input = begin.arguments ?? (Object.keys(begin).some(key => !['toolName', 'toolCallId'].includes(key))
            ? Object.fromEntries(Object.entries(begin).filter(([key]) => !['toolName', 'toolCallId'].includes(key))) : null);
        const result = end.result || {};
        const output = typeof result === 'string' ? result : result.detailedContent || result.content || '';
        const failed = complete && (end.success === false || !!end.error);
        const status = complete ? (failed ? 'failed' : 'completed') : running ? 'in_progress' : 'unknown';
        let kind = guessKind(name);
        if (isSpawnInput(input)) kind = 'subagent';
        const first = start || complete;
        return {
            key: `tool:${first.job}:${begin.toolCallId || end.toolCallId || first.id}`, id: begin.toolCallId || end.toolCallId || String(first.id),
            row: first.id, job: first.job, name, title: '', kind, status, input,
            output: typeof output === 'string' ? output : JSON.stringify(output, null, 2),
            diffs: kind === 'edit' ? diffsFromInput(input) : [], locations: [],
            started: start?.created || complete.created, ended: complete?.created || null,
            duration: start && complete ? complete.created - start.created : null,
            error: failed ? normalizeError(end.error) || { message: 'The tool reported a failure.' } : null,
            permission: null, truncated: false, agent: '', parent: '', legacy: true,
            updated: Math.max(start?.updated || start?.created || 0, complete?.updated || complete?.created || 0),
        };
    }
    function elapsed(tool, now = Date.now() / 1000) {
        if (Number.isFinite(tool.duration)) return tool.duration;
        if (tool.started && tool.ended) return tool.ended - tool.started;
        return null;
    }

    function diffStats(diffs) {
        let added = 0, removed = 0;
        for (const diff of diffs || []) {
            for (const op of lineDiff(diff.old || '', diff.new || '')) {
                if (op.t === '+') added++; else if (op.t === '-') removed++;
            }
        }
        return { added, removed };
    }
    const diffCache = new Map();
    function lineDiff(before, after) {
        const cacheKey = before.length + ':' + after.length + ':' + before.slice(0, 64) + after.slice(0, 64) + before.slice(-64) + after.slice(-64);
        const cached = diffCache.get(cacheKey);
        if (cached && cached.before === before && cached.after === after) return cached.ops;
        const a = before === '' ? [] : before.replace(/\n$/, '').split('\n');
        const b = after === '' ? [] : after.replace(/\n$/, '').split('\n');
        let head = 0;
        while (head < a.length && head < b.length && a[head] === b[head]) head++;
        let tail = 0;
        while (tail < a.length - head && tail < b.length - head && a[a.length - 1 - tail] === b[b.length - 1 - tail]) tail++;
        const ops = [];
        for (let i = 0; i < head; i++) ops.push({ t: ' ', a: i + 1, b: i + 1, s: a[i] });
        const midA = a.slice(head, a.length - tail), midB = b.slice(head, b.length - tail);
        const n = midA.length, m = midB.length;
        if (n * m <= 2e6 && n && m) {
            const width = m + 1, table = new Uint32Array((n + 1) * width);
            for (let i = n - 1; i >= 0; i--) {
                for (let j = m - 1; j >= 0; j--) {
                    table[i * width + j] = midA[i] === midB[j] ? table[(i + 1) * width + j + 1] + 1
                        : Math.max(table[(i + 1) * width + j], table[i * width + j + 1]);
                }
            }
            let i = 0, j = 0;
            while (i < n || j < m) {
                if (i < n && j < m && midA[i] === midB[j]) { ops.push({ t: ' ', a: head + i + 1, b: head + j + 1, s: midA[i] }); i++; j++; }
                else if (i < n && (j >= m || table[(i + 1) * width + j] >= table[i * width + j + 1])) { ops.push({ t: '-', a: head + i + 1, s: midA[i] }); i++; }
                else { ops.push({ t: '+', b: head + j + 1, s: midB[j] }); j++; }
            }
        } else {
            midA.forEach((line, i) => ops.push({ t: '-', a: head + i + 1, s: line }));
            midB.forEach((line, j) => ops.push({ t: '+', b: head + j + 1, s: line }));
        }
        for (let k = 0; k < tail; k++) ops.push({ t: ' ', a: a.length - tail + k + 1, b: b.length - tail + k + 1, s: a[a.length - tail + k] });
        if (diffCache.size > 200) diffCache.clear();
        diffCache.set(cacheKey, { before, after, ops });
        return ops;
    }
    function renderDiff(diff, { limit = 400 } = {}) {
        const ops = lineDiff(diff.old || '', diff.new || '');
        const added = ops.filter(op => op.t === '+').length, removed = ops.filter(op => op.t === '-').length;
        const box = el('div', 'diff');
        const head = el('div', 'diff-head', icon(diff.old ? 'edit' : 'read'), el('span', 'diff-path', `\u200e${diff.path || 'file'}\u200e`));
        head.title = diff.path || '';
        head.append(el('span', 'diff-stat', el('span', 'add', `+${added}`), ' ', el('span', 'del', `−${removed}`)));
        if (!diff.old) head.append(el('span', 'chip', 'new file'));
        box.append(head);
        const rows = [];
        const changed = ops.map(op => op.t !== ' ');
        const near = ops.map((_, i) => { for (let k = Math.max(0, i - 3); k <= Math.min(ops.length - 1, i + 3); k++) if (changed[k]) return true; return false; });
        let skipped = 0;
        const flush = () => { if (skipped) rows.push({ gap: skipped }); skipped = 0; };
        ops.forEach((op, i) => { if (near[i] || !diff.old) { flush(); rows.push(op); } else skipped++; });
        flush();
        const body = el('div', 'diff-body');
        body.setAttribute('role', 'table');
        body.setAttribute('aria-label', `Changes to ${diff.path || 'file'}`);
        const draw = count => {
            body.replaceChildren();
            for (const row of rows.slice(0, count)) {
                if (row.gap) { body.append(el('div', 'diff-gap', `⋯ ${row.gap} unchanged line${row.gap > 1 ? 's' : ''}`)); continue; }
                const line = el('div', `diff-line ${row.t === '+' ? 'is-add' : row.t === '-' ? 'is-del' : ''}`,
                    el('span', 'ln', row.a ?? ''), el('span', 'ln', row.b ?? ''), el('span', 'sign', row.t === ' ' ? '' : row.t === '-' ? '−' : '+'), el('span', 'code', row.s || ' '));
                line.setAttribute('role', 'row');
                body.append(line);
            }
            if (rows.length > count) {
                const more = el('button', 'link-btn diff-more', `Show ${rows.length - count} more lines`);
                more.type = 'button';
                more.addEventListener('click', () => draw(rows.length));
                body.append(more);
            }
        };
        draw(limit);
        box.append(body);
        return box;
    }
    function outputView(text, { lines = 30, className = 'tool-output' } = {}) {
        const all = String(text ?? '').replace(/\s+$/, '');
        const split = all.split('\n');
        const pre = el('pre', className);
        const wrap = el('div', 'tool-output-wrap', pre);
        if (split.length <= lines) { pre.textContent = all; return wrap; }
        pre.textContent = split.slice(0, lines).join('\n');
        const more = el('button', 'link-btn', `Show all ${split.length.toLocaleString()} lines`);
        more.type = 'button';
        more.addEventListener('click', () => { pre.textContent = all; more.remove(); });
        wrap.append(more);
        return wrap;
    }
    function prettyInput(input) {
        if (input === null || input === undefined || input === '') return '';
        if (typeof input === 'string') return input;
        try { return JSON.stringify(input, null, 2); } catch { return String(input); }
    }
    const shortUrl = url => { try { const u = new URL(url); return oneLine(u.host + u.pathname, 60); } catch { return oneLine(url, 60); } };

    // One-line human description of a tool call: [verb, code subject, trailing detail].
    // Hub tools run through the shell (`python3 hub_mcp.py call <tool> '<json>'`) because MCP servers can be
    // blocked by org policy; recognise them so the timeline reads "Scheduled wake-up" rather than a raw command.
    function hubCall(tool) {
        if (tool.kind !== 'execute' && tool.kind !== 'other') return null;
        const input = tool.input && typeof tool.input === 'object' ? tool.input : {};
        const command = pick(input, 'command', 'cmd', 'script') || (typeof tool.input === 'string' ? tool.input : '') || tool.title || '';
        const match = /hub_mcp\.py['"]?\s+(call\s+([A-Za-z_]+)(?:\s+(['"])([\s\S]*?)\3)?|tools\b)/.exec(command);
        if (!match) return null;
        if (!match[2]) return { name: 'tools', args: {} };
        let args = {};
        try { args = JSON.parse(match[4] || '{}') || {}; } catch { args = {}; }
        return { name: match[2], args: typeof args === 'object' ? args : {} };
    }
    function minutes(seconds) {
        const value = Number(seconds);
        if (!Number.isFinite(value) || value <= 0) return '';
        return value < 90 ? `${Math.round(value)} s` : value < 5400 ? `${Math.round(value / 60)} min` : `${(value / 3600).toFixed(1).replace(/\.0$/, '')} h`;
    }
    function hubSummary(call, live) {
        const a = call.args, verb = (done, doing) => live ? doing : done;
        const note = a.note ? ` · ${oneLine(a.note, 50)}` : '';
        switch (call.name) {
            case 'tools': return [verb('Listed hub tools', 'Listing hub tools'), '', ''];
            case 'log_search': return [verb('Searched Research Log', 'Searching Research Log'), a.query ? oneLine(a.query, 50) : '', ''];
            case 'log_get': return [verb('Read Research Log entry', 'Reading Research Log entry'), a.number ?? a.id ?? a.entry ? `log#${a.number ?? a.id ?? a.entry}` : '', ''];
            case 'list_projects': return [verb('Listed hub projects', 'Listing hub projects'), '', ''];
            case 'hub_links': return [verb('Built a hub link', 'Building a hub link'), a.target || a.kind || a.id ? oneLine(String(a.target || [a.kind, a.id].filter(Boolean).join(' ')), 40) : '', ''];
            case 'schedule_wakeup': return [verb('Scheduled wake-up', 'Scheduling wake-up'), '', `${minutes(a.seconds) ? ` in ${minutes(a.seconds)}` : ''}${note}`];
            case 'wait_for_process': return [verb('Waiting for process', 'Arming process wait'), a.pid ? `PID ${a.pid}` : '', note];
            case 'wait_for_file': return [verb('Waiting for file', 'Arming file wait'), a.path ? basename(a.path) : '', note];
            case 'wait_for_log': return [verb('Watching log for', 'Arming log watch'), a.pattern ? oneLine(a.pattern, 40) : '', a.path ? ` in ${basename(a.path)}${note}` : note];
            case 'wait_for_port': return [verb('Waiting for port', 'Arming port wait'), a.port ? String(a.port) : '', note];
            case 'run_background': return [verb('Started in background', 'Starting in background'), a.command ? oneLine(a.command, 60) : '', note];
            case 'list_waits': return [verb('Listed waits and runs', 'Listing waits and runs'), '', ''];
            case 'cancel_wait': return [verb('Cancelled wait', 'Cancelling wait'), a.id ? `#${a.id}` : '', ''];
            case 'stop_background': return [verb('Stopped background run', 'Stopping background run'), a.id ? `#${a.id}` : '', ''];
            case 'notify_user': return [verb('Notified you', 'Notifying you'), '', a.title ? ` · ${oneLine(a.title, 60)}` : ''];
            case 'gpu_status': return [verb('Checked GPU status', 'Checking GPU status'), '', ''];
            case 'validate_components': return [verb('Validated rich components', 'Validating rich components'), '', ''];
            default: return [verb('Used hub tool', 'Using hub tool'), call.name, ''];
        }
    }
    // Approval cards ask before the call runs, so they read as an imperative ("Create summary.txt", "Run …").
    const IMPERATIVE = { Ran: 'Run', Created: 'Create', Edited: 'Edit', Deleted: 'Delete', Moved: 'Move', Fetched: 'Fetch', Searched: 'Search',
        Listed: 'List', Built: 'Build', Cancelled: 'Cancel', Checked: 'Check', Delegated: 'Delegate', Notified: 'Notify', Scheduled: 'Schedule',
        Started: 'Start', Stopped: 'Stop', Used: 'Use', Validated: 'Validate', Thought: 'Think' };
    function toolSummary(tool) {
        if (tool.status !== 'approval') return describeTool(tool);
        const parts = describeTool({ ...tool, status: 'completed' });
        parts[0] = String(parts[0]).replace(/^[A-Z][a-z]+/, word => IMPERATIVE[word] || word);
        return parts;
    }
    function describeTool(tool) {
        const live = tool.status === 'in_progress' || tool.status === 'pending';
        const input = tool.input && typeof tool.input === 'object' ? tool.input : {};
        const hub = hubCall(tool);
        if (hub) return hubSummary(hub, live);
        const path = pick(input, 'path', 'file_path', 'filePath', 'file', 'fileName', 'notebook_path') || tool.locations?.[0]?.path || '';
        const verb = (done, doing) => live ? doing : done;
        switch (tool.kind) {
            case 'execute': {
                const command = pick(input, 'command', 'cmd', 'script') || (typeof tool.input === 'string' ? tool.input : '');
                return command ? [verb('Ran', 'Running'), oneLine(command, 72), ''] : [tool.title || verb('Ran a command', 'Running a command'), '', ''];
            }
            case 'read': {
                if (!path) return [tool.title || verb('Read a file', 'Reading a file'), '', ''];
                const range = Array.isArray(input.view_range) ? ` lines ${input.view_range[0]}–${input.view_range[1] === -1 ? 'end' : input.view_range[1]}`
                    : tool.locations?.[0]?.line ? ` line ${tool.locations[0].line}` : '';
                return [verb('Read', 'Reading'), basename(path), range];
            }
            case 'edit': {
                const stats = diffStats(tool.diffs);
                const created = tool.diffs.length && tool.diffs.every(diff => !diff.old);
                const files = new Set(tool.diffs.map(diff => diff.path));
                const subject = files.size > 1 ? `${files.size} files` : basename(path || tool.diffs[0]?.path || '');
                const delta = tool.diffs.length ? `+${stats.added} −${stats.removed}` : '';
                return subject ? [created ? verb('Created', 'Creating') : verb('Edited', 'Editing'), subject, delta] : [tool.title || verb('Edited a file', 'Editing a file'), '', delta];
            }
            case 'search': {
                const pattern = pick(input, 'pattern', 'query', 'regex', 'glob', 'q');
                return pattern ? [verb('Searched', 'Searching'), oneLine(pattern, 60), pick(input, 'path') ? ` in ${basename(input.path)}` : ''] : [tool.title || verb('Searched', 'Searching'), '', ''];
            }
            case 'fetch': {
                const url = pick(input, 'url', 'uri', 'href');
                return url ? [verb('Fetched', 'Fetching'), shortUrl(url), ''] : [tool.title || verb('Fetched a page', 'Fetching'), '', ''];
            }
            case 'delete': return path ? [verb('Deleted', 'Deleting'), basename(path), ''] : [tool.title || 'Deleted', '', ''];
            case 'move': return path ? [verb('Moved', 'Moving'), basename(path), ''] : [tool.title || 'Moved', '', ''];
            case 'think': return [tool.title || verb('Thought', 'Thinking'), '', ''];
            case 'subagent': return [verb('Delegated to', 'Delegating to'), subagentName(tool), ''];
            default: return tool.title ? [tool.title, '', ''] : [verb('Used', 'Using'), tool.name || 'a tool', ''];
        }
    }
    function subagentName(tool) {
        const input = tool.input && typeof tool.input === 'object' ? tool.input : {};
        return pick(input, 'name', 'agent_name', 'agent_type', 'subagent_type', 'agentType') || tool.title || 'subagent';
    }
    function subagentTask(tool) {
        const input = tool.input && typeof tool.input === 'object' ? tool.input : {};
        return pick(input, 'description', 'task', 'title') || oneLine(pick(input, 'prompt', 'instructions'), 140);
    }
    const PLURAL = { read: ['file', 'files', 'read'], search: ['search', 'searches', ''], fetch: ['page', 'pages', 'fetched'], execute: ['command', 'commands', 'ran'], think: ['thought', 'thoughts', ''], other: ['tool call', 'tool calls', ''], edit: ['file', 'files', 'edited'], hub: ['hub tool', 'hub tools', 'used'], delete: ['file', 'files', 'deleted'], move: ['file', 'files', 'moved'] };
    function groupSummary(tools) {
        const counts = new Map();
        for (const tool of tools) {
            if (tool.kind === 'read') {
                const set = counts.get('read') || new Set();
                set.add(pick(tool.input, 'path', 'file_path', 'filePath') || tool.locations?.[0]?.path || tool.key);
                counts.set('read', set);
            } else {
                const kind = hubCall(tool) ? 'hub' : tool.kind;
                counts.set(kind, (counts.get(kind) || 0) + 1);
            }
        }
        const parts = [];
        for (const [kind, value] of counts) {
            const count = value instanceof Set ? value.size : value;
            const [one, many, prefix] = PLURAL[kind] || PLURAL.other;
            parts.push(`${prefix ? prefix + ' ' : ''}${count} ${count === 1 ? one : many}`);
        }
        const text = parts.join(', ');
        return text.charAt(0).toUpperCase() + text.slice(1);
    }

    // Renders a small form for an elicitation JSON schema (string, enum, boolean, number, integer).
    function schemaForm(schema, idPrefix) {
        const form = el('div', 'schema-form');
        const properties = schema?.properties && typeof schema.properties === 'object' ? schema.properties : {};
        const required = new Set(Array.isArray(schema?.required) ? schema.required : []);
        const fields = [];
        for (const [name, spec] of Object.entries(properties)) {
            const id = `${idPrefix}-${name.replace(/[^a-z0-9_-]/gi, '_')}`;
            const label = el('label', `schema-label${required.has(name) ? ' is-required' : ''}`, spec.title || name);
            label.htmlFor = id;
            const values = Array.isArray(spec.enum) ? spec.enum : Array.isArray(spec.oneOf) ? spec.oneOf.map(item => item.const) : null;
            const names = Array.isArray(spec.enumNames) ? spec.enumNames : Array.isArray(spec.oneOf) ? spec.oneOf.map(item => item.title || item.const) : values;
            let control, read;
            if (spec.type === 'boolean') {
                control = el('input'); control.type = 'checkbox'; control.checked = !!spec.default;
                read = () => control.checked;
                const row = el('div', 'schema-check', control, label);
                fields.push({ name, read, row, control });
            } else {
                if (values) {
                    control = el('select');
                    if (!required.has(name) || spec.default === undefined) control.append(new Option('Choose…', ''));
                    values.forEach((value, i) => control.append(new Option(String(names?.[i] ?? value), String(value))));
                    if (spec.default !== undefined) control.value = String(spec.default);
                    read = () => { const index = values.map(String).indexOf(control.value); return index < 0 ? undefined : values[index]; };
                } else if (spec.type === 'number' || spec.type === 'integer') {
                    control = el('input'); control.type = 'number';
                    if (spec.type === 'integer') control.step = '1';
                    if (spec.minimum !== undefined) control.min = spec.minimum;
                    if (spec.maximum !== undefined) control.max = spec.maximum;
                    if (spec.default !== undefined) control.value = spec.default;
                    read = () => control.value === '' ? undefined : Number(control.value);
                } else {
                    const long = (spec.maxLength || 0) > 200 || spec.format === 'textarea';
                    control = el(long ? 'textarea' : 'input');
                    if (!long) control.type = spec.format === 'email' ? 'email' : spec.format === 'uri' ? 'url' : 'text';
                    if (spec.maxLength) control.maxLength = spec.maxLength;
                    if (spec.default !== undefined) control.value = spec.default;
                    read = () => control.value === '' ? undefined : control.value;
                }
                const row = el('div', 'schema-field', label, control);
                fields.push({ name, read, row, control });
            }
            control.id = id;
            if (required.has(name)) control.required = true;
            if (spec.description) {
                const help = el('p', 'schema-help', spec.description);
                help.id = `${id}-help`;
                control.setAttribute('aria-describedby', help.id);
                fields.at(-1).row.append(help);
            }
            form.append(fields.at(-1).row);
        }
        function value() {
            const answer = {};
            for (const field of fields) {
                const current = field.read();
                if (current === undefined) {
                    if (required.has(field.name)) throw Object.assign(new Error(`${properties[field.name].title || field.name} is required.`), { field: field.control });
                    continue;
                }
                if (typeof current === 'number' && !Number.isFinite(current)) throw Object.assign(new Error(`${field.name} must be a number.`), { field: field.control });
                answer[field.name] = current;
            }
            return answer;
        }
        return { form, value, fields };
    }

    // Hub reply protocol (LOG:/TASK_STATUS: lines, log-json/hub-watch/spawn-json/issue-json fences) is for the hub,
    // not the reader: split it out of the display text and describe it as chips. The stored text is never changed.
    const PROTOCOL_FENCES = new Set(['log-json', 'hub-watch', 'spawn-json', 'issue-json']);
    const TASK_LABELS = { DONE: 'done', NEEDS_INPUT: 'needs input', IN_PROGRESS: 'in progress' };
    function protocolChip(lang, body) {
        const data = parse(body, null);
        const count = (list, one, many) => Array.isArray(list) ? `${list.length} ${list.length === 1 ? one : many}` : '';
        if (lang === 'log-json') {
            const entries = Array.isArray(data) ? data : Array.isArray(data?.entries) ? data.entries : data ? [data] : [];
            const title = entries.length === 1 && entries[0] && typeof entries[0] === 'object' ? String(entries[0].title || '') : '';
            return { kind: 'log', label: data ? `Research Log: ${title ? oneLine(title, 60) : count(entries, 'entry', 'entries')}` : 'Research Log: entry (unreadable)' };
        }
        if (lang === 'hub-watch') return { kind: 'watch', label: `Hub wait${data ? `: ${count(data.watches, 'watch', 'watches') || 'armed'}` : ''}` };
        if (lang === 'spawn-json') return { kind: 'spawn', label: `Spawn${data ? `: ${count(data.workers || data.threads || data.agents, 'worker', 'workers') || 'workers'}` : ''}` };
        return { kind: 'issue', label: `Issue${data?.title ? `: ${oneLine(String(data.title), 60)}` : ''}` };
    }
    function splitProtocol(text, streaming = false) {
        const source = String(text ?? '');
        if (!/LOG:|TASK_STATUS:|```(?:log-json|hub-watch|spawn-json|issue-json)/i.test(source)) return { body: source, chips: [], raw: [] };
        const lines = source.split('\n'), kept = [], chips = [], raw = [];
        let fence = null;
        for (let index = 0; index < lines.length; index++) {
            const line = lines[index];
            const open = /^\s*(`{3,}|~{3,})\s*([\w-]*)/.exec(line);
            if (fence) {
                kept.push(line);
                if (open && open[1][0] === fence[0] && open[1].length >= fence.length && !open[2]) fence = null;
                continue;
            }
            if (open && PROTOCOL_FENCES.has(open[2].toLowerCase())) {
                const block = [line];
                let closed = false;
                for (index++; index < lines.length; index++) {
                    block.push(lines[index]);
                    if (new RegExp(`^\\s*${open[1][0] === '`' ? '`' : '~'}{${open[1].length},}\\s*$`).test(lines[index])) { closed = true; break; }
                }
                if (!closed && !streaming) { kept.push(...block); continue; }
                raw.push(block.join('\n'));
                if (closed) chips.push(protocolChip(open[2].toLowerCase(), block.slice(1, -1).join('\n')));
                continue;
            }
            if (open) { fence = open[1]; kept.push(line); continue; }
            const log = /^\s*LOG:\s*(none\b.*)$/i.exec(line);
            const status = /^\s*TASK_STATUS:\s*(DONE|NEEDS_INPUT|IN_PROGRESS)\s*$/.exec(line);
            if (log) {
                const reason = /^none\s*[-—:(]?\s*(.*?)\)?\s*$/i.exec(log[1])?.[1] || '';
                chips.push({ kind: 'log', label: `Research Log: none${reason ? ` — ${oneLine(reason, 60)}` : ''}` });
                raw.push(line.trim());
            } else if (status) {
                chips.push({ kind: `task is-${status[1].toLowerCase().replace('_', '-')}`, label: `Task: ${TASK_LABELS[status[1]]}` });
                raw.push(line.trim());
            } else kept.push(line);
        }
        if (!raw.length) return { body: source, chips: [], raw: [] };
        return { body: kept.join('\n').replace(/\s+$/, ''), chips, raw };
    }
    return { icon, el, parse, duration, tokens, clock, basename, oneLine, guessKind, fromStructured, fromLegacy, elapsed, lineDiff, diffStats,
        renderDiff, outputView, prettyInput, toolSummary, hubCall, groupSummary, subagentName, subagentTask, schemaForm, pick, splitProtocol };
})();

const hubAgents = (() => {
    let disposeCurrent = () => {};
    const selections = new Map();
    let drafts = {};
    try { drafts = JSON.parse(sessionStorage.getItem('hub:agent-drafts') || '{}'); } catch { /* Optional draft recovery. */ }

    function node(tag, className = '', content = '') {
        const element = document.createElement(tag);
        element.className = className;
        element.textContent = content;
        return element;
    }
    function button(label, action, className = 'btn') {
        const element = node('button', className, label);
        element.type = 'button';
        element.addEventListener('click', action);
        return element;
    }
    function input(label, placeholder, limit) {
        const element = node('input');
        element.setAttribute('aria-label', label);
        element.placeholder = placeholder;
        element.maxLength = limit;
        return element;
    }
    const INLINE_LIMIT = 16000;
    const PASTE_FILE_LIMIT = 2000;
    function saveDrafts() {
        try { sessionStorage.setItem('hub:agent-drafts', JSON.stringify(drafts)); return true; }
        catch { return false; }
    }

    function mount(main, channel) {
        disposeCurrent();
        let disposed = false, opened = false, authenticated = false, authKnown = false, busy = false;
        let selected = selections.get(channel.id) || null, channelState = null, threadState = null;
        let sending = false, creating = false, lastThread = null;
        let authVersion = 0;
        const abort = new AbortController();
        const threadTabs = new Map();
        const modes = node('div', 'chat-modes');
        const tabs = node('div', 'chat-tabs');
        tabs.setAttribute('role', 'tablist');
        tabs.setAttribute('aria-label', 'Channel chats');
        const shared = button('Shared', () => show(false), 'chat-tab');
        shared.id = 'sharedChatTab';
        shared.setAttribute('role', 'tab');
        shared.setAttribute('aria-controls', 'sharedChatPanel');
        shared.setAttribute('aria-selected', 'true');
        tabs.append(shared);
        modes.append(tabs);
        main.querySelector('.pane-head').after(modes);
        const panel = node('section', 'agent-panel');
        panel.id = 'agentChatPanel';
        panel.setAttribute('role', 'tabpanel');
        panel.hidden = true;
        const error = node('p', 'agent-error');
        error.setAttribute('role', 'alert');
        error.hidden = true;
        function fail(message) { error.textContent = message; error.hidden = !message; }
        const locked = node('form', 'agent-unlock');
        const key = input('Operator key', 'Paste your operator key', 200);
        key.type = 'password';
        key.autocomplete = 'off';
        const unlock = node('button', 'btn btn-primary', 'Unlock Agent chat');
        unlock.type = 'submit';
        const unlockNote = node('p', '', 'Private to operator-key holders. Agents act with full user permissions.');
        unlockNote.title = 'Use HTTPS or an SSH tunnel; plain HTTP does not protect your key or conversations.';
        locked.append(node('h3', '', 'Agent chat'), unlockNote, key, unlock);
        const content = node('div', 'agent-content');
        content.hidden = true;
        const toggle = button('Enable AI', async () => {
            if (!channelState) return;
            toggle.disabled = true;
            try {
                await api(`channels/${channel.id}`, 'PATCH', { enabled: !channelState.enabled });
                fail(''); await refresh();
            } catch (e) { fail(e.message); }
            finally { toggle.disabled = false; }
        });
        toggle.setAttribute('role', 'switch');
        toggle.setAttribute('aria-label', 'AI for this channel');
        toggle.setAttribute('aria-checked', 'false');
        toggle.title = 'Full user permissions · Each thread keeps its own context · Copilot usage is billed normally';
        let service = '';
        const lockButton = button('Lock', async () => {
            try {
                await api('session', 'DELETE');
                drafts = {}; saveDrafts();
                lock();
            } catch (e) { fail(e.message); }
        }, 'link-btn');
        const toolbar = node('div', 'agent-channel-controls');
        toolbar.hidden = true;
        const newButton = button('+ New', () => {
            creating = true;
            selected = null; threadState = null;
            history.replaceState(null, '', `#chat/${channel.id}`);
            show(true);
            if (authenticated) { title.focus(); loadModels(); }
            else key.focus();
        });
        newButton.id = 'newAgentChat';
        newButton.setAttribute('aria-controls', panel.id);
        newButton.title = 'New private agent chat';
        const lockHint = button('🔒 Private chats', () => { creating = false; show(true); key.focus(); }, 'btn chat-lock-hint');
        lockHint.hidden = true;
        lockHint.title = 'Private agent chat tabs are hidden until you unlock with the operator key';
        lockHint.setAttribute('aria-controls', panel.id);
        const archiveMenu = node('details', 'chat-archive');
        archiveMenu.hidden = true;
        const archiveSummary = node('summary', 'chat-archive-toggle');
        archiveSummary.setAttribute('aria-label', 'Archived chats');
        archiveSummary.title = 'Archived chats';
        archiveSummary.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M3 5h18v4H3zM5 9v10h14V9M10 13h4"/></svg>';
        const archiveCount = node('span', 'badge');
        archiveSummary.append(archiveCount);
        const archivePopover = node('div', 'chat-archive-pop');
        const archiveHead = node('div', 'chat-archive-head', 'Archived chats');
        const archiveList = node('div', 'chat-archive-list');
        archivePopover.append(archiveHead, archiveList);
        archiveMenu.append(archiveSummary, archivePopover);
        document.addEventListener('click', event => { if (!archiveMenu.contains(event.target)) archiveMenu.open = false; }, { signal: abort.signal });
        archiveMenu.addEventListener('keydown', event => { if (event.key === 'Escape') { archiveMenu.open = false; archiveSummary.focus(); } });
        async function setArchived(id, archived) {
            try {
                await api(`threads/${id}`, 'PATCH', { archived });
                fail('');
                if (archived && id === selected && opened) { selected = null; selections.delete(channel.id); show(false); }
                await refresh();
            } catch (e) { fail(e.message); }
        }
        modes.append(lockHint, newButton, archiveMenu);
        const newForm = node('form', 'agent-new-thread');
        newForm.hidden = true;
        const title = input('New thread title', 'What are we working on?', 120);
        title.required = true;
        const create = node('button', 'btn btn-primary', 'Create thread');
        create.type = 'submit';
        const backendSelect = node('select', 'agent-model agent-backend');
        backendSelect.setAttribute('aria-label', 'Agent backend');
        backendSelect.append(
            new Option('Default backend', ''),
            ...Object.entries(BACKEND_TITLES).map(([id, name]) => new Option(name, id)),
        );
        const modelSelect = node('select', 'agent-model');
        modelSelect.setAttribute('aria-label', 'Model');
        modelSelect.append(new Option('Default model', ''));
        let modelNames = new Map(), defaultModel = '', defaultBackend = 'copilot', modelsFailedAt = 0;
        modelSelect.disabled = true;
        let modelsLoaded = false, loadedBackend = null;
        async function loadModels(requestedBackend) {
            const target = requestedBackend !== undefined ? requestedBackend : (backendSelect.value || threadState?.thread.backend || '');
            if (modelsLoaded && loadedBackend === target) return;
            if (loadedBackend === target && Date.now() - modelsFailedAt < 30000) return;
            modelSelect.options[0].textContent = 'Loading models…';
            try {
                const { models, backend } = await api(target ? `models?backend=${encodeURIComponent(target)}` : 'models');
                if (backend) {
                    defaultBackend = backend;
                    backendSelect.options[0].textContent = `Default (${BACKEND_LABELS[backend] || backend})`;
                }
                const current = modelSelect.value;
                for (const model of models) modelNames.set(model.id, model.name);
                defaultModel = models.find(model => model.default)?.name || '';
                modelSelect.replaceChildren(new Option(defaultModel ? `Default (${defaultModel})` : 'Default model', ''));
                for (const model of models) {
                    modelSelect.append(new Option(model.cost ? `${model.name} — ${model.cost} cost` : model.name, model.id));
                }
                updateModelChip();
                modelSelect.value = current;
                modelsLoaded = true;
                loadedBackend = target;
            } catch (e) {
                modelsFailedAt = Date.now();
                loadedBackend = target;
                modelSelect.options[0].textContent = 'Default model';
                if (e.name !== 'AbortError' && creating) fail('Model list unavailable: ' + e.message);
            }
            modelSelect.disabled = false;
        }
        backendSelect.addEventListener('change', () => {
            modelSelect.value = '';
            modelsLoaded = false;
            modelsFailedAt = 0;
            fail('');
            loadModels(backendSelect.value);
        });
        newForm.append(title, backendSelect, modelSelect, create);
        const { el, icon } = hubChatKit;
        const backendOf = thread => thread?.backend || defaultBackend;
        const modelLabel = id => id ? (modelNames.get(id) || configModelName(id) || id) : defaultModel || 'default model';
        function agentLabel(thread) {
            const prefix = backendOf(thread) === 'copilot' ? '' : `${BACKEND_LABELS[backendOf(thread)] || backendOf(thread)} · `;
            return `Agent #${thread.id} · ${prefix}${modelLabel(thread.model || currentConfigValue(thread, 'model'))} · ${thread.session_id.slice(0, 8)}`;
        }
        // Session bar: selectors are filled only from what the runtime advertised for this thread.
        const sessionBar = node('div', 'agent-sessionbar');
        sessionBar.hidden = true;
        sessionBar.setAttribute('role', 'toolbar');
        sessionBar.setAttribute('aria-label', 'Thread settings');
        function pickerField(name, label, iconName) {
            const select = node('select', 'sb-select');
            select.setAttribute('aria-label', label);
            const field = el('label', `sb-field sb-${name}`, icon(iconName), select);
            field.hidden = true;
            select.addEventListener('change', () => patchSetting(name, select.value, select));
            return { field, select };
        }
        const pickers = {
            model: pickerField('model', 'Thread model', 'spark'),
            mode: pickerField('mode', 'Agent mode', 'plan'),
            effort: pickerField('effort', 'Reasoning effort', 'think'),
            permission: pickerField('permission', 'Tool permissions', 'shield'),
            workflow: pickerField('workflow', 'Workflow', 'flow'),
        };
        const WORKFLOW_CHOICES = [
            { value: 'direct', name: 'Direct', description: 'Just do it: no spec, no extra process' },
            { value: 'repair', name: 'Repair', description: 'Bounded diagnosis: reproduce, root cause, minimal fix, regression check' },
            { value: 'software', name: 'Software', description: 'Vanilla Spec Kit: specify, plan, tasks, implement' },
            { value: 'research:exploratory', name: 'Research · exploratory', description: 'Lightweight exploration note and small pilot' },
            { value: 'research:confirmatory', name: 'Research · confirmatory', description: 'Pre-registered protocol, review, run, evaluate, decide' },
        ];
        const specButton = node('button', 'sb-spec');
        specButton.type = 'button';
        specButton.hidden = true;
        specButton.setAttribute('aria-expanded', 'false');
        const specText = node('span', 'sb-spec-text');
        specButton.append(icon('spec'), specText);
        const specPop = node('div', 'spec-pop');
        specPop.hidden = true;
        specPop.setAttribute('role', 'dialog');
        specPop.setAttribute('aria-label', 'Active specification');
        specButton.addEventListener('click', () => toggleSpec());
        async function toggleSpec(force) {
            const open = force ?? specPop.hidden;
            specPop.hidden = !open;
            specButton.setAttribute('aria-expanded', String(open));
            if (!open) return;
            const rect = specButton.getBoundingClientRect();
            specPop.style.top = `${Math.round(rect.bottom)}px`;
            specPop.style.left = `${Math.round(Math.max(8, Math.min(rect.left, window.innerWidth - 528)))}px`;
            specPop.replaceChildren(el('div', 'ctx-pop-note', 'Loading…'));
            const id = selected;
            try {
                const view = await api(`threads/${id}/spec`);
                if (id !== selected || specPop.hidden) return;
                renderSpec(view);
            } catch (e) { specPop.replaceChildren(el('div', 'ctx-pop-note', e.message)); }
        }
        function renderSpec(view) {
            const state = view.workflow || {};
            const head = el('div', 'spec-pop-head', el('div', 'ctx-pop-title', `${state.mode || 'workflow'}${state.variant ? ' · ' + state.variant : ''}`),
                el('code', 'spec-pop-path', view.spec || 'No specification bound'));
            if (!view.bound) { specPop.replaceChildren(head, el('div', 'ctx-pop-note', 'The agent has not bound a spec or protocol to this thread yet.')); return; }
            const files = view.files.map((file, index) => {
                const box = el('details', 'spec-file');
                box.open = index === 0;
                const meta = file.tasks ? `${file.tasks.done}/${file.tasks.total} tasks` : `${Math.max(1, Math.round(file.size / 1024))} KB`;
                box.append(el('summary', '', el('span', 'spec-file-name', file.name), el('span', 'tl-meta', meta)),
                    el('div', 'spec-file-body', md(file.text + (file.truncated ? '\n\n_(truncated)_' : ''))));
                return box;
            });
            specPop.replaceChildren(head, el('div', 'spec-pop-note', 'Read live from the project directory; the files on disk are canonical.'), ...files);
        }
        const specWrap = el('div', 'spec-wrap', specButton);
        // Lives on <body>: blurred ancestors would otherwise become the containing block of a fixed popover.
        document.body.append(specPop);
        abort.signal.addEventListener('abort', () => specPop.remove());
        specPop.addEventListener('keydown', event => { if (event.key === 'Escape') { toggleSpec(false); specButton.focus(); } });
        document.addEventListener('click', event => { if (!specWrap.contains(event.target) && !specPop.contains(event.target)) { specPop.hidden = true; specButton.setAttribute('aria-expanded', 'false'); } }, { signal: abort.signal });
        specWrap.addEventListener('keydown', event => { if (event.key === 'Escape' && !specPop.hidden) { toggleSpec(false); specButton.focus(); } });
        function updateSpecChip(thread) {
            const state = thread.workflow_state || null;
            specButton.hidden = !state?.spec || thread.workflow_router === 'off';
            if (specButton.hidden) { specPop.hidden = true; return; }
            specText.textContent = state.spec.split('/').pop();
            specButton.title = `Active ${state.mode === 'research' ? 'research protocol' : 'specification'}: ${state.spec}`;
            specButton.setAttribute('aria-label', `Show active specification ${state.spec}`);
        }
        const contextButton = node('button', 'ctx-meter');
        contextButton.type = 'button';
        contextButton.hidden = true;
        contextButton.setAttribute('aria-expanded', 'false');
        const ring = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        ring.setAttribute('viewBox', '0 0 20 20');
        ring.setAttribute('class', 'ctx-ring');
        ring.setAttribute('aria-hidden', 'true');
        const ringTrack = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
        const ringFill = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
        for (const circle of [ringTrack, ringFill]) { circle.setAttribute('cx', '10'); circle.setAttribute('cy', '10'); circle.setAttribute('r', '7.5'); }
        ringTrack.setAttribute('class', 'track'); ringFill.setAttribute('class', 'fill');
        ringFill.setAttribute('pathLength', '100');
        ring.append(ringTrack, ringFill);
        const contextText = node('span', 'ctx-text');
        contextButton.append(ring, contextText);
        const contextPop = node('div', 'ctx-pop');
        contextPop.hidden = true;
        contextPop.setAttribute('role', 'dialog');
        contextPop.setAttribute('aria-label', 'Context window usage');
        contextButton.addEventListener('click', () => toggleContext());
        function toggleContext(force) {
            const open = force ?? contextPop.hidden;
            contextPop.hidden = !open;
            contextButton.setAttribute('aria-expanded', String(open));
            if (open) {
                // The session bar scrolls horizontally, so the popover is fixed-positioned under the meter.
                const rect = contextButton.getBoundingClientRect();
                contextPop.style.top = `${Math.round(rect.bottom)}px`;
                contextPop.style.left = `${Math.round(Math.max(8, Math.min(rect.right - 240, window.innerWidth - 248)))}px`;
            }
        }
        const contextWrap = el('div', 'ctx-wrap', contextButton, contextPop);
        document.addEventListener('click', event => { if (!contextWrap.contains(event.target)) toggleContext(false); }, { signal: abort.signal });
        contextWrap.addEventListener('keydown', event => { if (event.key === 'Escape' && !contextPop.hidden) { toggleContext(false); contextButton.focus(); } });
        const sessionCopy = node('button', 'sb-session');
        sessionCopy.type = 'button';
        const sessionText = node('span', 'sb-session-id');
        sessionCopy.append(icon('copy'), sessionText);
        sessionCopy.addEventListener('click', async () => {
            const id = threadState?.thread.session_id;
            if (!id) return;
            try {
                await navigator.clipboard.writeText(id);
                sessionCopy.classList.add('is-copied');
                say('Session ID copied');
                setTimeout(() => sessionCopy.classList.remove('is-copied'), 1400);
            } catch { fail('Clipboard is unavailable. Session ID: ' + id); }
        });
        const projectSlot = node('span', 'sb-project');
        sessionBar.append(pickers.model.field, pickers.mode.field, pickers.effort.field, pickers.permission.field,
            pickers.workflow.field, specWrap, node('span', 'sb-spacer'), contextWrap, projectSlot, sessionCopy);

        function configOptions(thread) {
            const config = thread?.config;
            const list = Array.isArray(config?.options) ? config.options : Array.isArray(config?.configOptions) ? config.configOptions : [];
            return list.filter(option => option && typeof option === 'object');
        }
        const OPTION_TESTS = {
            model: (id, category) => id === 'model' || category === 'model',
            mode: (id, category) => id === 'mode' || category === 'mode',
            effort: (id, category) => /effort|reasoning|thought/i.test(id) || /effort|thought_level|reasoning/i.test(category),
        };
        const findOption = (thread, name) => OPTION_TESTS[name] ? configOptions(thread).find(option => OPTION_TESTS[name](String(option.id || ''), String(option.category || ''))) : undefined;
        const flatChoices = options => (options || []).flatMap(item => Array.isArray(item?.options) ? flatChoices(item.options) : item && item.value !== undefined ? [item] : []);
        const shortMode = value => String(value || '').split('#').pop();
        function currentConfigValue(thread, name) {
            if (!thread) return '';
            const option = findOption(thread, name);
            if (name === 'mode') return shortMode(option?.currentValue ?? thread.config?.modes?.currentModeId);
            return option?.currentValue !== undefined ? String(option.currentValue) : '';
        }
        function configModelName(id) {
            const option = threadState && findOption(threadState.thread, 'model');
            return flatChoices(option?.options).find(item => String(item.value) === id)?.name || '';
        }
        function choicesFor(thread, name) {
            if (name === 'workflow') return thread.workflow_router && thread.workflow_router !== 'off' ? WORKFLOW_CHOICES : [];
            if (name === 'permission') {
                return [{ value: 'allow-all', name: 'Allow all tools', description: 'Tools run without asking' },
                    { value: 'ask', name: 'Ask before tools', description: 'Each tool call needs your approval' }];
            }
            const option = findOption(thread, name);
            let choices = flatChoices(option?.options).map(item => ({ value: name === 'mode' ? shortMode(item.value) : String(item.value), name: item.name || String(item.value), description: item.description || '' }));
            if (!choices.length && name === 'mode') {
                choices = (thread.config?.modes?.availableModes || []).map(mode => ({ value: shortMode(mode.id), name: mode.name || shortMode(mode.id), description: mode.description || '' }));
            }
            if (!choices.length && name === 'model' && !thread.config && modelsLoaded) {
                choices = [...modelNames].map(([value, label]) => ({ value, name: label, description: '' }));
            }
            return choices;
        }
        function fillPicker(name, thread) {
            const { field, select } = pickers[name];
            const choices = choicesFor(thread, name);
            const chosen = name === 'permission' ? (thread.permission || 'allow-all') : (thread[name] || '');
            const live = currentConfigValue(thread, name);
            const signature = JSON.stringify([choices, chosen, live]);
            field.hidden = !choices.length;
            if (select.dataset.sig === signature || document.activeElement === select) return;
            select.dataset.sig = signature;
            const options = [];
            if (name === 'workflow') {
                const auto = new Option('Auto', '');
                auto.title = 'Route each turn to the lightest sufficient workflow; the agent may correct it';
                options.push(auto);
            } else if (name !== 'permission') {
                const label = choices.find(item => item.value === live)?.name || live;
                options.push(new Option(label ? `Default (${label})` : 'Default', ''));
            }
            for (const item of choices) {
                const option = new Option(item.name, item.value);
                if (item.description) option.title = item.description;
                options.push(option);
            }
            if (chosen && !choices.some(item => item.value === chosen)) options.push(new Option(chosen, chosen));
            select.replaceChildren(...options);
            select.value = chosen;
            const current = select.selectedOptions[0];
            field.title = `${select.getAttribute('aria-label')}: ${current?.textContent || ''}${current?.title ? ' — ' + current.title : ''}`;
        }
        async function patchSetting(name, value, select) {
            const id = selected;
            const previous = threadState?.thread[name] ?? '';
            select.disabled = true;
            try {
                const thread = await api(`threads/${id}`, 'PATCH', { [name]: value });
                if (id !== selected || !threadState) return;
                threadState.thread = { ...threadState.thread, ...(thread && thread.id ? thread : { [name]: value }) };
                fail('');
                const running = (threadState.jobs || []).some(job => ['running', 'cancelling'].includes(job.status));
                say(`${select.getAttribute('aria-label')} set to ${select.selectedOptions[0]?.textContent || value}${running ? '. Applies from the next turn' : ''}.`);
                if (running) hubNotifyToast(`${select.getAttribute('aria-label')}: ${select.selectedOptions[0]?.textContent || value} applies from the next turn.`);
            } catch (e) {
                select.value = previous;
                fail(e.message);
            } finally {
                select.disabled = false;
                if (threadState) updateSessionBar();
            }
        }
        function latestContext() {
            let context = threadState?.thread.context && Number(threadState.thread.context.size) ? threadState.thread.context : null;
            for (const event of eventStore.values()) {
                if (event.kind !== 'usage' || !event.data || !Number(event.data.size)) continue;
                const at = event.updated || event.created;
                if (!context || at > (context.at || 0)) context = { used: event.data.used, size: event.data.size, at };
            }
            return context;
        }
        function updateContext() {
            const context = latestContext();
            contextButton.hidden = !context;
            if (!context) return;
            const used = Number(context.used) || 0, size = Number(context.size) || 1;
            const ratio = Math.min(1, used / size);
            ringFill.setAttribute('stroke-dasharray', `${Math.max(1, Math.round(ratio * 100))} 100`);
            contextButton.dataset.level = ratio >= 0.95 ? 'danger' : ratio >= 0.8 ? 'warn' : 'ok';
            contextText.textContent = `${hubChatKit.tokens(used)} / ${hubChatKit.tokens(size)}`;
            const percent = Math.round(ratio * 100);
            contextButton.setAttribute('aria-label', `Context window ${percent}% used: ${used.toLocaleString()} of ${size.toLocaleString()} tokens`);
            contextButton.title = `Context window: ${percent}% used`;
            const bar = el('div', 'ctx-bar', el('span'));
            bar.firstChild.style.width = `${percent}%`;
            contextPop.replaceChildren(
                el('div', 'ctx-pop-title', 'Context window'),
                el('div', 'ctx-pop-big', `${percent}%`, el('span', '', ' used')),
                bar,
                el('div', 'ctx-pop-row', el('span', '', 'Used'), el('b', '', `${used.toLocaleString()} tokens`)),
                el('div', 'ctx-pop-row', el('span', '', 'Window'), el('b', '', `${size.toLocaleString()} tokens`)),
                context.at ? el('div', 'ctx-pop-note', `Reported by the runtime at ${hubChatKit.clock(context.at)}`) : null,
            );
        }
        function updateSessionBar() {
            const thread = threadState?.thread;
            sessionBar.hidden = !thread || creating;
            if (!thread) return;
            for (const name of Object.keys(pickers)) fillPicker(name, thread);
            pickers.permission.field.hidden = false;
            updateSpecChip(thread);
            updateContext();
            const backend = backendOf(thread);
            sessionText.textContent = thread.session_id.slice(0, 8);
            const resume = `${RESUME_COMMANDS[backend] || RESUME_COMMANDS.copilot}${thread.session_id}`;
            sessionCopy.title = `Copy session ID · ${BACKEND_LABELS[backend] || backend} session ${thread.session_id}\nResume in a terminal: ${resume}`;
            sessionCopy.setAttribute('aria-label', `Copy session ID ${thread.session_id}`);
            if (projectSlot.dataset.project !== String(thread.project || '')) {
                projectSlot.dataset.project = String(thread.project || '');
                projectSlot.replaceChildren();
                if (thread.project && window.HubProjects) projectSlot.append(window.HubProjects.badge(thread.project));
            }
            if (backend !== 'copilot' && !projectSlot.querySelector('.sb-backend')) projectSlot.prepend(node('span', 'chip sb-backend', BACKEND_LABELS[backend] || backend));
            const model = thread.model || currentConfigValue(thread, 'model');
            message.placeholder = `Message the agent (${modelLabel(model)})… Type / for commands`;
        }
        const updateModelChip = () => { if (threadState) updateSessionBar(); };
        const threadControls = node('div', 'agent-thread-controls');
        const state = node('span', 'agent-run-state');
        state.setAttribute('role', 'status');
        const stop = button('Stop', async () => {
            try { await api(`threads/${selected}/stop`, 'POST', {}); fail(''); await refresh(); }
            catch (e) { fail(e.message); }
        }, 'btn danger');
        const close = button('Close thread', async () => {
            if (!threadState) return;
            try {
                await api(`threads/${selected}`, 'PATCH', { closed: !threadState.thread.closed });
                fail(''); await refresh();
            } catch (e) { fail(e.message); }
        }, 'link-btn');
        const more = node('details', 'agent-more');
        const moreSummary = node('summary', '', '⋯');
        moreSummary.setAttribute('aria-label', 'More options');
        const moreMenu = node('div', 'agent-more-menu');
        moreMenu.append(close, lockButton);
        more.append(moreSummary, moreMenu);
        more.addEventListener('click', event => { if (event.target.closest('.agent-more-menu')) more.open = false; });
        toolbar.append(toggle, more);
        main.querySelector('.pane-head').append(toolbar);
        const liveRegion = node('div', 'sr-only');
        liveRegion.setAttribute('role', 'status');
        liveRegion.setAttribute('aria-live', 'polite');
        let sayTimer = 0;
        function say(text) {
            clearTimeout(sayTimer);
            liveRegion.textContent = '';
            sayTimer = setTimeout(() => { liveRegion.textContent = text; }, 60);
        }
        function hubNotifyToast(text, options) {
            if (typeof hubNotify !== 'undefined' && hubNotify.toast) hubNotify.toast(text, options);
        }
        const reducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
        function md(text, streaming = false) {
            if (typeof hubMarkdown === 'undefined') return document.createTextNode(text);
            try { return hubMarkdown.render(text, { thread: selected, streaming }); }
            catch { try { return hubMarkdown.render(text); } catch { return document.createTextNode(text); } }
        }
        // Agent prose with the hub protocol lifted out into quiet chips (raw text stays one click away).
        function agentText(text, streaming = false) {
            const { body, chips, raw } = hubChatKit.splitProtocol(text, streaming);
            const out = document.createDocumentFragment();
            if (body.trim() || !raw.length) out.append(md(body, streaming));
            if (raw.length) out.append(protocolRow(chips, raw));
            return out;
        }
        function protocolRow(chips, raw) {
            const box = el('details', 'hub-protocol');
            const summary = el('summary', '', ...chips.map(chip => el('span', `proto-chip kind-${chip.kind}`, icon(chip.kind.startsWith('log') ? 'plan' : chip.kind.startsWith('task') ? 'check' : chip.kind === 'watch' ? 'clock' : 'hub'), chip.label)));
            summary.title = 'Hub protocol: instructions for the hub in this reply. Click to show the raw text.';
            summary.setAttribute('aria-label', `Hub protocol: ${chips.map(chip => chip.label).join(', ') || 'pending'}`);
            summary.append(el('span', 'proto-more', 'Hub protocol', icon('chevron', 'ic chev')));
            box.append(summary, el('pre', 'proto-raw', raw.join('\n\n')));
            return box;
        }
        threadControls.append(state, stop);
        threadControls.hidden = true;
        const queuedNote = node('span', 'agent-queued');
        queuedNote.hidden = true;
        state.after(queuedNote);
        const orphanApprovals = node('div', 'agent-approvals agent-approvals-orphan');
        const watchPanel = node('div', 'agent-watches');
        watchPanel.hidden = true;
        watchPanel.setAttribute('aria-label', 'Background waits and runs');
        const dock = el('div', 'agent-dock', orphanApprovals, watchPanel, threadControls);
        function renderWatches(data) {
            const armed = (data.watches || []).filter(watch => watch.state === 'armed');
            const runs = (data.runs || []).filter(run => run.state === 'running');
            watchPanel.hidden = !armed.length && !runs.length;
            const signature = JSON.stringify([armed, runs]);
            if (watchPanel.dataset.sig === signature) return;
            watchPanel.dataset.sig = signature;
            const head = el('div', 'agent-watch-head', icon('clock'), `Background · ${[armed.length ? `${armed.length} wait${armed.length > 1 ? 's' : ''}` : '', runs.length ? `${runs.length} run${runs.length > 1 ? 's' : ''}` : ''].filter(Boolean).join(', ')}`);
            const rows = [head];
            for (const run of runs) {
                const row = el('div', 'agent-watch is-run', icon('execute'),
                    el('span', 'agent-watch-main', el('span', 'chip', 'run'), el('code', '', hubChatKit.oneLine(run.command, 80)),
                        el('span', 'agent-watch-meta', `#${run.id} · PID ${run.pid}${run.log ? ` · log ${run.log}` : ''}`)));
                row.title = `${run.command}\nLog: ${run.log}`;
                rows.push(row);
            }
            for (const watch of armed) {
                const countdown = node('span', 'agent-watch-time');
                countdown.dataset.until = watch.expires;
                const timer = watch.kind === 'timer';
                if (timer) countdown.dataset.fires = '1';
                const cancel = button('Cancel', async () => {
                    cancel.disabled = true;
                    try { await api(`threads/${selected}/watches/${watch.id}/cancel`, 'POST', {}); fail(''); await refresh(true); }
                    catch (e) { fail(e.message); cancel.disabled = false; }
                }, 'btn btn-sm');
                cancel.setAttribute('aria-label', `Cancel wait #${watch.id}${watch.note ? ` (${watch.note})` : ''}`);
                const row = el('div', 'agent-watch', icon('clock'),
                    el('span', 'agent-watch-main', el('span', 'chip', watch.kind), el('span', 'agent-watch-note', watch.note || `Wait #${watch.id}`)),
                    countdown, cancel);
                row.title = `Wait #${watch.id} · ${timer ? 'fires' : 'gives up'} at ${new Date(watch.expires * 1000).toLocaleString()}`;
                rows.push(row);
            }
            watchPanel.replaceChildren(...rows);
            tick();
        }
        const logWrap = node('div', 'agent-log-wrap');
        const log = node('div', 'agent-log');
        log.tabIndex = 0;
        log.setAttribute('aria-label', 'Agent thread conversation and activity');
        const empty = node('p', 'agent-empty', 'Start a thread to begin.');
        const messages = node('div', 'agent-messages');
        const older = button('Load earlier activity', () => loadOlder(), 'link-btn agent-older');
        older.hidden = true;
        const jump = button('', () => scrollToBottom(true), 'agent-jump');
        jump.append(icon('down'), 'Jump to latest');
        jump.hidden = true;
        log.append(empty, older, messages);
        logWrap.append(log, jump);
        const atBottom = () => log.scrollTop + log.clientHeight >= log.scrollHeight - 48;
        function scrollToBottom(smooth) {
            log.scrollTo({ top: log.scrollHeight, behavior: smooth && !reducedMotion() ? 'smooth' : 'auto' });
            jump.hidden = true;
        }
        log.addEventListener('scroll', () => { jump.hidden = atBottom(); }, { passive: true });

        const form = node('form', 'agent-composer');
        const message = node('textarea');
        message.setAttribute('aria-label', 'Message agent');
        message.placeholder = 'Message the agent…';
        message.rows = 2;
        const send = node('button', 'btn btn-primary', 'Send');
        send.type = 'submit';
        let pendingInterrupt = false;
        const interrupt = button('', () => { pendingInterrupt = true; form.requestSubmit(); }, 'btn agent-interrupt');
        interrupt.append(icon('send'), el('span', 'btn-label', 'Interrupt & send'));
        interrupt.setAttribute('aria-label', 'Interrupt & send');
        interrupt.title = 'Stop the running turn and send this message now';
        interrupt.type = 'button';
        interrupt.hidden = true;
        interrupt.title = 'Stop the current turn and run this message next';
        const discard = node('button', 'btn', 'Discard');
        discard.type = 'button';
        discard.hidden = true;
        discard.addEventListener('click', () => {
            delete drafts[selected]; saveDrafts(); message.value = ''; fail(''); updateSend(); message.focus();
        });
        const chip = node('div', 'msg-file composer-file');
        chip.hidden = true;
        const chipName = node('span', 'msg-file-name', 'pasted-text.md');
        const chipSize = node('span', 'msg-file-size');
        const chipRemove = node('button', 'link-btn', '✕');
        chipRemove.type = 'button';
        chipRemove.setAttribute('aria-label', 'Remove attached file');
        chipRemove.addEventListener('click', () => {
            if (!drafts[selected] || drafts[selected].nonce) return;
            drafts[selected] = { text: message.value };
            saveDrafts(); updateSend(); message.focus();
        });
        chip.append(node('span', 'msg-file-icon', '📎'), chipName, chipSize, chipRemove);
        message.addEventListener('paste', event => {
            const pasted = event.clipboardData?.getData('text') || '';
            if (!selected || message.readOnly || pasted.length <= PASTE_FILE_LIMIT) return;
            event.preventDefault();
            const current = drafts[selected]?.attachment || '';
            drafts[selected] = { text: message.value, attachment: current ? `${current}\n\n${pasted}` : pasted };
            if (!saveDrafts()) fail('Draft storage is unavailable. Keep this page open until your message is confirmed.');
            updateSend();
        });

        // Slash command palette: runtime, skill and hub commands with honest support badges.
        const palette = node('div', 'cmd-palette');
        palette.id = `agentCommandPalette-${channel.id}`;
        palette.hidden = true;
        const paletteList = node('div', 'cmd-list');
        paletteList.id = `${palette.id}-list`;
        paletteList.setAttribute('role', 'listbox');
        paletteList.setAttribute('aria-label', 'Slash commands');
        const paletteNote = node('div', 'cmd-note');
        paletteNote.setAttribute('role', 'status');
        const paletteFoot = el('div', 'cmd-foot', el('span', '', el('kbd', '', '↑'), el('kbd', '', '↓'), ' navigate'),
            el('span', '', el('kbd', '', 'Tab'), ' or ', el('kbd', '', 'Enter'), ' select'), el('span', '', el('kbd', '', 'Esc'), ' close'));
        palette.append(paletteList, paletteNote, paletteFoot);
        message.setAttribute('aria-autocomplete', 'list');
        message.setAttribute('aria-controls', paletteList.id);
        let paletteItems = [], paletteIndex = 0, paletteToken = 0, paletteSuppressed = '';
        const commandCache = new Map();
        const FALLBACK_COMMANDS = [
            { name: 'model', description: 'Choose the model for this thread', hint: '', source: 'hub', support: 'native', action: 'model' },
            { name: 'permissions', description: 'Choose tool permissions (allow all or ask)', hint: '', source: 'hub', support: 'native', action: 'permission' },
            { name: 'stop', description: 'Stop the running turn', hint: '', source: 'hub', support: 'native', action: 'stop' },
            { name: 'new', description: 'Start a new thread', hint: '', source: 'hub', support: 'native', action: 'new' },
        ];
        function commandsFor(id) {
            const thread = threadState?.thread;
            const signature = `${id}:${JSON.stringify(thread?.commands || []).length}`;
            const cached = commandCache.get(id);
            if (cached && cached.signature === signature && (cached.ok || Date.now() - cached.at < 30000)) return cached.promise;
            const fallback = () => {
                const runtime = (Array.isArray(thread?.commands) ? thread.commands : []).filter(item => item?.name)
                    .map(item => ({ ...item, name: String(item.name).replace(/^\//, ''), source: 'runtime', support: 'prompt' }));
                const names = new Set(runtime.map(item => item.name));
                return [...runtime, ...FALLBACK_COMMANDS.filter(item => !names.has(item.name))];
            };
            const entry = { signature, at: Date.now(), ok: false };
            entry.promise = api(`threads/${id}/commands`).then(result => {
                if (!Array.isArray(result?.commands)) return fallback();
                entry.ok = true;
                return result.commands.filter(item => item?.name).map(item => ({ ...item, name: String(item.name).replace(/^\//, '') }));
            }).catch(() => fallback());
            commandCache.set(id, entry);
            return entry.promise;
        }
        function slashQuery() {
            const before = message.value.slice(0, message.selectionStart ?? message.value.length);
            const match = /^\/([^\s/]*)$/.exec(before);
            return match && !message.readOnly ? match[1] : null;
        }
        function rankCommand(command, query) {
            const name = command.name.toLowerCase();
            let q = query.toLowerCase();
            if (q.startsWith('speckit.') && !name.includes('.')) q = q.replace(/\./g, '-');
            if (!q) return 1;
            if (name === q) return 100;
            if (name.startsWith(q)) return 80 - name.length / 100;
            if (name.includes(q)) return 60 - name.indexOf(q) / 100;
            let i = 0;
            for (const char of name) if (char === q[i]) i++;
            if (i === q.length) return 40;
            if (`${command.description || ''} ${command.hint || ''}`.toLowerCase().includes(q)) return 20;
            return 0;
        }
        const SOURCE_ORDER = { hub: 0, runtime: 1, skill: 2 };
        const SUPPORT_LABELS = { native: 'hub control', prompt: 'sent to agent', unsupported: 'unavailable' };
        async function updatePalette() {
            const query = slashQuery();
            if (query === null || !selected || message.value === paletteSuppressed) { closePalette(); return; }
            const token = ++paletteToken;
            const commands = await commandsFor(selected);
            if (token !== paletteToken || slashQuery() === null) return;
            paletteItems = commands.map(command => ({ command, score: rankCommand(command, query) }))
                .filter(item => item.score > 0)
                .sort((a, b) => b.score - a.score || (SOURCE_ORDER[a.command.source] ?? 3) - (SOURCE_ORDER[b.command.source] ?? 3) || a.command.name.localeCompare(b.command.name))
                .slice(0, 60).map(item => item.command);
            paletteIndex = Math.min(paletteIndex, Math.max(0, paletteItems.length - 1));
            paletteNote.textContent = paletteItems.length ? '' : `No command matches “/${query}”. Sending will post it to the agent as text.`;
            paletteList.replaceChildren(...paletteItems.map((command, index) => {
                const unsupported = command.support === 'unsupported';
                const item = el('div', 'cmd-item',
                    el('span', 'cmd-icon', icon(command.support === 'native' ? 'shield' : command.source === 'skill' ? 'spark' : command.source === 'hub' ? 'dot' : 'execute')),
                    el('span', 'cmd-main',
                        el('span', 'cmd-title', el('span', 'cmd-name', `/${command.name}`), command.hint ? el('span', 'cmd-hint', command.hint) : null),
                        el('span', 'cmd-desc', unsupported ? command.reason || 'Not available in hub chat.' : command.description || command.reason || '')),
                    el('span', 'cmd-badges', el('span', `cmd-badge src-${command.source || 'runtime'}`, command.source || 'runtime'),
                        el('span', `cmd-badge sup-${command.support || 'prompt'}`, SUPPORT_LABELS[command.support] || command.support || 'prompt')));
                item.id = `${palette.id}-opt-${index}`;
                item.setAttribute('role', 'option');
                item.setAttribute('aria-selected', String(index === paletteIndex));
                if (unsupported) item.setAttribute('aria-disabled', 'true');
                if (command.reason && !unsupported) item.title = command.reason;
                item.addEventListener('pointerdown', event => event.preventDefault());
                item.addEventListener('click', () => { paletteIndex = index; pickCommand(); });
                item.addEventListener('pointermove', () => { if (paletteIndex !== index) { paletteIndex = index; highlightPalette(); } });
                return item;
            }));
            palette.hidden = false;
            message.setAttribute('aria-expanded', 'true');
            highlightPalette();
        }
        function highlightPalette() {
            [...paletteList.children].forEach((item, index) => item.setAttribute('aria-selected', String(index === paletteIndex)));
            const active = paletteList.children[paletteIndex];
            if (active) { message.setAttribute('aria-activedescendant', active.id); active.scrollIntoView({ block: 'nearest' }); }
            else message.removeAttribute('aria-activedescendant');
        }
        function closePalette() {
            paletteToken++;
            if (palette.hidden) return;
            palette.hidden = true;
            paletteItems = []; paletteIndex = 0;
            message.setAttribute('aria-expanded', 'false');
            message.removeAttribute('aria-activedescendant');
        }
        function setMessage(text) {
            message.value = text;
            message.setSelectionRange(text.length, text.length);
            message.dispatchEvent(new Event('input'));
        }
        function pickCommand() {
            const command = paletteItems[paletteIndex];
            if (!command) return;
            if (command.support === 'unsupported') {
                paletteNote.textContent = `/${command.name} is not available here: ${command.reason || 'the hub cannot run it.'}`;
                say(paletteNote.textContent);
                return;
            }
            const rest = message.value.replace(/^\/\S*\s?/, '');
            closePalette();
            if (command.support === 'native') {
                setMessage(rest);
                runNative(command);
                return;
            }
            setMessage(`/${command.name} ${rest}`);
            paletteSuppressed = message.value;
            message.focus();
        }
        function openPicker(name, label) {
            const { field, select } = pickers[name];
            if (field.hidden || sessionBar.hidden) {
                fail(`The agent has not advertised ${label} options for this thread yet. Send a message first, then try again.`);
                return;
            }
            select.focus();
            try { select.showPicker(); } catch { /* Focus is the fallback when the picker cannot open programmatically. */ }
        }
        function runNative(command) {
            const action = command.action || command.name;
            if (action === 'model') openPicker('model', 'model');
            else if (action === 'permission') openPicker('permission', 'permission');
            else if (action === 'effort') openPicker('effort', 'reasoning effort');
            else if (action === 'mode') {
                const choices = threadState ? choicesFor(threadState.thread, 'mode') : [];
                if (choices.some(item => item.value === command.name)) {
                    pickers.mode.select.value = command.name;
                    patchSetting('mode', command.name, pickers.mode.select);
                } else openPicker('mode', 'mode');
            } else if (action === 'stop') {
                if (stop.hidden) say('Nothing is running.'); else stop.click();
            } else if (action === 'new') newButton.click();
            else if (action === 'context') {
                if (contextButton.hidden) say('The agent has not reported context usage yet.');
                else { toggleContext(true); contextButton.focus(); }
            } else fail(`/${command.name} has no hub control yet.`);
        }
        // Returns true when the composer text was handled as a hub command instead of being sent.
        async function interceptCommand() {
            const match = /^\/(\S+)/.exec(message.value.trim());
            if (!match || drafts[selected]?.nonce || drafts[selected]?.attachment) return false;
            const commands = await commandsFor(selected);
            const command = commands.find(item => item.name === match[1]);
            if (!command) return false;
            if (command.support === 'unsupported') {
                fail(`/${command.name} is not available in hub chat: ${command.reason || 'the hub cannot run it.'} Nothing was sent.`);
                return true;
            }
            if (command.support === 'native') {
                setMessage(message.value.trim().replace(/^\/\S+\s*/, ''));
                runNative(command);
                return true;
            }
            return false;
        }
        message.addEventListener('keydown', event => {
            if (palette.hidden || event.isComposing) return;
            if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                event.preventDefault();
                if (!paletteItems.length) return;
                paletteIndex = (paletteIndex + (event.key === 'ArrowDown' ? 1 : -1) + paletteItems.length) % paletteItems.length;
                paletteNote.textContent = '';
                highlightPalette();
            } else if ((event.key === 'Enter' && !event.shiftKey) || event.key === 'Tab') {
                if (!paletteItems.length) { if (event.key === 'Tab') return; closePalette(); return; }
                event.preventDefault();
                event.stopImmediatePropagation();
                pickCommand();
            } else if (event.key === 'Escape') {
                event.preventDefault();
                event.stopPropagation();
                paletteSuppressed = message.value;
                closePalette();
            }
        });
        message.addEventListener('input', () => { if (message.value !== paletteSuppressed) paletteSuppressed = ''; updatePalette(); });
        message.addEventListener('click', () => updatePalette());
        message.addEventListener('blur', () => setTimeout(() => { if (document.activeElement !== message) closePalette(); }, 120));
        form.append(palette, chip, window.hubWithEmoji ? window.hubWithEmoji(message) : message, discard, interrupt, send);
        content.append(newForm, sessionBar, logWrap, dock, form, liveRegion);
        panel.append(error, locked, content);
        main.append(panel);
        // ---- Execution timeline -------------------------------------------------------------------
        let eventStore = new Map(), messageStore = new Map(), cursor = 0, liveDraft = null, hasOlder = false;
        let pendingApprovals = [], seenApprovals = new Set(), seenNotices = new Set(), primed = false;
        // Lowest id fetched by full/paged loads; live deltas may update older rows and must not move it.
        let oldestLoaded = null;
        const answered = new Map();
        const turns = new Map(), nodeCache = new Map(), openState = new Map(), messageRows = new Map();
        const RUNNING = new Set(['running', 'cancelling']);
        const ROUTINE = new Set(['read', 'search', 'fetch', 'think', 'other', 'execute']);
        const STATUS_TEXT = { pending: 'Pending', in_progress: 'Running', completed: 'Done', failed: 'Failed', unknown: 'Tool started · no completion recorded' };
        const jobRunning = job => !!job && RUNNING.has(job.status);
        // Story step chips render their own copies of timeline nodes, so they swap in a separate cache.
        let cacheScope = nodeCache;
        const storyCache = new Map();
        function cached(key, signature, build) {
            const hit = cacheScope.get(key);
            if (hit && hit.signature === signature) return hit.node;
            const fresh = build();
            if (hit?.node?.isConnected && hit.node.tagName === 'DETAILS' && fresh.tagName === 'DETAILS' && openState.get(key)) fresh.open = true;
            cacheScope.set(key, { signature, node: fresh });
            return fresh;
        }
        function remember(details, key, onOpen) {
            details.dataset.key = key;
            if (openState.get(key)) { details.open = true; onOpen?.(); }
            details.addEventListener('toggle', () => { openState.set(key, details.open); if (details.open) onOpen?.(); });
            return details;
        }
        // notify events carry {title, message, level} in data (and as JSON text); older drafts used `body`.
        function notice(event) {
            const data = event.data && typeof event.data === 'object' ? event.data : hubChatKit.parse(event.text, null);
            const payload = data && typeof data === 'object' ? data : {};
            return { title: String(payload.title || (data ? '' : event.text) || 'Agent notification'),
                body: String(payload.message || payload.body || ''), level: String(payload.level || event.status || 'info') };
        }
        function since(seconds) {
            const span = node('span', 'tl-time');
            span.dataset.since = seconds;
            span.textContent = hubChatKit.duration(Date.now() / 1000 - seconds);
            return span;
        }
        function statusIcon(status, kind) {
            if (status === 'in_progress' || status === 'pending' || status === 'running') return el('span', 'tl-spin', el('span'));
            if (status === 'failed') return icon('x', 'ic is-failed');
            return icon(kind, kind === 'hub' ? 'ic is-hub' : 'ic');
        }

        const SESSION_STATUS = /^(?:(?:Matched to|Bound to|Resumed|Created|Started) [\w ]*session\b|[\w ]*agent host started\b|Hub MCP tools are blocked\b|Info: |Warning: )/i;
        function sessionNoise(event) {
            if (event.kind === 'session.warning' || event.kind === 'session.info') return true;
            if (event.status === 'session-note' || event.data?.category === 'session-note') return true;
            if (event.kind === 'permission') return String(event.call_id || '').startsWith('extension-launch');
            return event.kind === 'status' && SESSION_STATUS.test(String(event.text || ''));
        }
        function buildJob(jobId, events, job) {
            const running = jobRunning(job);
            const items = [], tools = new Map(), subagents = new Map(), permissions = new Map(), legacy = new Map();
            let plan = null;
            const subagentFor = id => {
                let entry = subagents.get(id);
                if (!entry) {
                    entry = { key: `sub:${jobId}:${id}`, id, name: '', description: '', status: '', result: '', started: 0, ended: 0, duration: null, parent: '', row: Infinity, tools: [], notes: [], thoughts: [], updated: 0 };
                    subagents.set(id, entry);
                }
                return entry;
            };
            for (const event of events) {
                const kind = event.kind;
                if (kind === 'tool') {
                    const tool = hubChatKit.fromStructured(event);
                    tools.set(tool.id, tool);
                    if (tool.agent) { const owner = subagentFor(tool.agent); owner.tools.push(tool); owner.row = Math.min(owner.row, event.id); }
                    else items.push({ type: 'tool', row: event.id, tool });
                } else if (kind === 'tool.execution_start' || kind === 'tool.execution_complete') {
                    const body = hubChatKit.parse(event.text, {}) || {};
                    const callId = body.toolCallId || `row${event.id}`;
                    const pair = legacy.get(callId) || legacy.set(callId, { start: null, complete: null, row: event.id }).get(callId);
                    if (kind === 'tool.execution_start') pair.start = event; else pair.complete = event;
                    if (!pair.item) { pair.item = { type: 'legacy', row: event.id, pair }; items.push(pair.item); }
                } else if (kind === 'subagent') {
                    const entry = subagentFor(event.call_id || event.agent);
                    const data = event.data || {};
                    Object.assign(entry, { name: data.name || entry.name, description: data.description || entry.description, status: event.status || entry.status,
                        result: typeof data.result === 'string' && data.result.trim() ? data.result : entry.result,
                        started: data.started || entry.started || event.created, ended: data.ended || entry.ended, duration: Number.isFinite(data.duration) ? data.duration : entry.duration,
                        parent: event.parent || entry.parent, updated: Math.max(entry.updated, event.updated || 0) });
                    entry.row = Math.min(entry.row, event.id);
                } else if ((kind === 'assistant' || kind === 'thought') && event.agent) {
                    const entry = subagentFor(event.agent);
                    (kind === 'assistant' ? entry.notes : entry.thoughts).push(event);
                    entry.updated = Math.max(entry.updated, event.updated || 0);
                } else if (kind === 'assistant') items.push({ type: 'note', row: event.id, event });
                else if (kind === 'thought') items.push({ type: 'thought', row: event.id, event });
                else if (kind === 'plan') { if (!plan) items.push({ type: 'plan', row: event.id }); plan = event; }
                else if (sessionNoise(event)) items.push({ type: 'session', row: event.id, event });
                else if (kind === 'permission') { permissions.set(event.call_id, event); items.push({ type: 'permission', row: event.id, event }); }
                else if (kind === 'usage') continue;
                else if (kind === 'workflow') items.push({ type: 'workflow', row: event.id, event });
                else if (['question', 'compaction', 'notify'].includes(kind)) items.push({ type: kind, row: event.id, event });
                else items.push({ type: 'event', row: event.id, event });
            }
            for (const item of items) {
                if (item.type === 'legacy') { item.type = 'tool'; item.tool = hubChatKit.fromLegacy(item.pair.start, item.pair.complete, running); tools.set(item.tool.id, item.tool); }
                if (item.type === 'plan') item.event = plan;
            }
            for (const entry of subagents.values()) {
                const spawn = entry.parent && tools.get(entry.parent);
                if (spawn && !spawn.agent) { spawn.kind = 'subagent'; (spawn.subagents ||= []).push(entry); entry.spawn = spawn; }
                else items.push({ type: 'subagent', row: entry.row, entry });
            }
            items.sort((a, b) => a.row - b.row);
            const reply = [...messageStore.values()].find(item => item.job === jobId && item.role === 'assistant')?.text?.trim();
            const inReply = item => item.type === 'note' && reply && item.event.text.trim() && reply.includes(item.event.text.trim());
            const shown = items.filter(item => !(item.type === 'permission' && tools.has(item.event.call_id)) && !inReply(item));
            // Per-host startup chatter (session binding, extension policy, connector warnings) collapses into one quiet line.
            const session = shown.filter(item => item.type === 'session');
            const visible = shown.filter(item => item.type !== 'session');
            if (session.length) {
                const at = visible.findIndex(item => item.row > session[0].row);
                visible.splice(at < 0 ? visible.length : at, 0, { type: 'sessionnotes', row: session[0].row, key: `session:${jobId}`, members: session });
            }
            for (const tool of tools.values()) if (permissions.has(tool.id) && !tool.permission) tool.permission = { ...permissions.get(tool.id).data, status: permissions.get(tool.id).status };
            // The readable answer: every foreground text segment in order, with the work between them summarised.
            const story = [];
            let between = [];
            for (const item of visible) {
                if (item.type === 'note') { story.push({ event: item.event, before: between }); between = []; }
                else if (item.type !== 'sessionnotes' && item.type !== 'event') between.push(item);
            }
            return { items: visible, tools, subagents, story, tail: between, steps: visible.filter(item => item.type !== 'sessionnotes').length };
        }
        function groupItems(items, keyPrefix) {
            const out = [];
            for (const item of items) {
                const last = out.at(-1);
                if ((item.type === 'tool' && item.tool.kind === 'subagent') || item.type === 'subagent') {
                    if (last?.type === 'deleg') last.members.push(item);
                    else out.push({ type: 'deleg', key: `deleg:${keyPrefix}:${item.row}`, members: [item] });
                } else if (item.type === 'tool' && ROUTINE.has(item.tool.kind) && item.tool.status === 'completed' && !item.tool.error) {
                    if (last?.type === 'group') last.members.push(item);
                    else out.push({ type: 'group', key: `group:${keyPrefix}:${item.row}`, members: [item] });
                } else if (item.type === 'event' && item.event.kind === 'status') {
                    if (last?.type === 'statusrun') last.members.push(item);
                    else out.push({ type: 'statusrun', key: `status:${keyPrefix}:${item.row}`, members: [item] });
                } else out.push(item);
            }
            return out.flatMap(entry => (entry.type === 'group' && entry.members.length < 2) || (entry.type === 'statusrun' && entry.members.length < 4) ? entry.members : [entry]);
        }
        const toolSig = tool => `${tool.status}|${tool.updated}|${tool.ended}|${tool.output.length}|${tool.permission?.decision || ''}|${(tool.subagents || []).map(subSig).join(',')}`;
        const subSig = entry => `${entry.status}|${entry.updated}|${entry.tools.map(toolSig).join(';')}|${entry.notes.length}|${entry.result.length}`;
        function renderItem(item, context) {
            switch (item.type) {
                case 'tool': return toolCard(item.tool, context);
                case 'group': return cached(item.key, item.members.map(member => toolSig(member.tool)).join('/'), () => toolGroup(item, context));
                case 'deleg': return delegation(item, context);
                case 'subagent': return subagentCard(item.entry, null, context);
                case 'note': return cached(`note:${item.event.id}`, `${item.event.updated}|${item.event.status}`, () => {
                    const box = el('div', 'tl-note');
                    box.append(agentText(item.event.text, item.event.status === 'streaming'));
                    return box;
                });
                case 'thought': return cached(`thought:${item.event.id}`, String(item.event.updated), () => thoughtNode(item.event));
                case 'plan': return cached(`plan:${context.job}`, `${item.event.id}|${item.event.updated}`, () => planNode(item.event));
                case 'permission': return cached(`perm:${item.event.id}`, `${item.event.status}|${item.event.updated}`, () => {
                    const guard = item.event.data?.guard;
                    const cats = guard ? `Guard (${guard.flags.map(flag => flag.category).join(', ')}${guard.enforced ? '' : `, ${guard.mode}`}): ` : '';
                    const row = lineNode('shield', `${cats}Permission ${item.event.status || 'requested'}`, item.event.text || item.event.data?.title || '', item.event);
                    if (guard) { row.classList.add('tl-guard'); row.title += `\n${guard.flags.map(flag => `${flag.category}: ${flag.reason}`).join('\n')}`; }
                    return row;
                });
                case 'workflow': return cached(`wf:${item.event.id}`, String(item.event.updated), () => workflowLine(item.event));
                case 'question': return cached(`q:${item.event.id}`, `${item.event.status}|${item.event.updated}`, () => questionLine(item.event));
                case 'compaction': return cached(`c:${item.event.id}`, `${item.event.status}|${item.event.updated}`, () => lineNode('compact', item.event.status === 'running' ? 'Compacting context…' : item.event.status === 'failed' ? 'Context compaction failed' : 'Compacted context', '', item.event));
                case 'notify': return cached(`n:${item.event.id}`, String(item.event.updated), () => {
                    const { title, body, level } = notice(item.event);
                    const row = lineNode('bell', `Notified you: ${title}`, body, item.event);
                    row.dataset.level = level;
                    return row;
                });
                case 'sessionnotes': return cached(item.key, item.members.map(member => `${member.event.id}.${member.event.updated}`).join(','), () => {
                    const box = remember(el('details', 'session-notes'), item.key);
                    const warn = item.members.some(member => member.event.kind === 'session.warning' || /blocked|rejected|warning/i.test(`${member.event.status} ${member.event.text}`));
                    box.append(el('summary', 'session-notes-summary', icon(warn ? 'warn' : 'dot', 'ic'), el('span', '', `Session notes · ${item.members.length}`),
                        el('span', 'tl-meta', hubChatKit.oneLine([...new Set(item.members.map(member => sessionLabel(member.event)))].join(' · '), 140)), icon('chevron', 'ic chev')),
                    el('div', 'event-run-body', ...item.members.map(member => member.event.kind === 'permission'
                        ? lineNode('shield', `Permission ${member.event.status || 'requested'}${member.event.data?.by === 'policy' ? ' by policy' : ''}`, member.event.text || '', member.event)
                        : eventRow(member.event))));
                    return box;
                });
                case 'statusrun': return cached(item.key, `${item.members.length}|${item.members.at(-1).event.id}`, () => {
                    const box = remember(el('details', 'event-run'), item.key);
                    box.append(el('summary', 'event-run-summary', icon('chevron', 'ic chev'), `${item.members.length} status updates`, el('span', 'tl-meta', hubChatKit.oneLine(item.members.at(-1).event.text, 70))),
                        el('div', 'event-run-body', ...item.members.map(member => eventRow(member.event))));
                    return box;
                });
                default: return eventRow(item.event);
            }
        }
        function sessionLabel(event) {
            const text = String(event.text || '');
            if (event.kind === 'permission') return /extension/i.test(text) ? `extension ${event.status || 'blocked'}` : `permission ${event.status || ''}`;
            if (/agent host started/i.test(text)) return 'host started';
            if (/^(Matched|Bound|Resumed|Created|Started)/i.test(text)) return `${text.split(' ')[0].toLowerCase()} session`;
            if (/Hub MCP tools are blocked/i.test(text)) return 'hub MCP blocked by policy';
            if (/Connectors could not be loaded/i.test(text)) return 'connectors not loaded';
            if (event.data?.source === 'extension') return 'extension not started';
            return hubChatKit.oneLine(text.replace(/^(Info|Warning):\s*/i, ''), 40);
        }
        function eventRow(event) {
            return cached(`ev:${event.id}`, String(event.updated || event.created), () => {
                const text = String(event.text ?? '');
                const label = `${hubChatKit.clock(event.created)} · ${event.kind}`;
                const long = text.length > 160 || text.includes('\n');
                const row = el(long ? 'details' : 'div', 'agent-event');
                row.dataset.kind = event.kind;
                row.dataset.id = event.id;
                const head = el(long ? 'summary' : 'div', 'agent-event-line', el('span', 'ev-time', label), el('span', 'ev-text', long ? hubChatKit.oneLine(text, 120) : text));
                row.append(head);
                if (long) row.append(el('pre', '', text));
                return row;
            });
        }
        function lineNode(iconName, title, detail, event) {
            const row = el('div', `tl-line kind-${event.kind}`, icon(iconName), el('span', 'tl-line-title', title), detail ? el('span', 'tl-meta', hubChatKit.oneLine(detail, 140)) : null);
            row.title = `${hubChatKit.clock(event.created)} · ${event.kind}${detail ? `\n${detail}` : ''}`;
            return row;
        }
        const WORKFLOW_SOURCES = { auto: 'auto-routed', override: 'your choice', resume: 'resumed', command: 'command', escalation: 'escalated', agent: 'agent decides' };
        function workflowLine(event) {
            const data = event.data || {};
            const agent = data.agent;
            const label = agent ? agent.label : data.label || event.text || data.mode;
            const parts = [agent ? `agent corrected from ${data.label}` : WORKFLOW_SOURCES[data.source] || data.source];
            if (data.mandatory?.length) parts.push(`mandatory: ${data.mandatory.join(', ')}`);
            if (data.spec || data.resume) parts.push(`spec ${(data.spec || '').split('/').pop()}`);
            if (!data.injected && data.flag === 'shadow') parts.push('shadow');
            if (data.flag === 'agent' && !agent && data.advisory?.mode && data.advisory.mode !== data.mode) parts.push(`rules suggested ${data.advisory.mode}`);
            const row = lineNode('flow', `Workflow: ${label}`, parts.filter(Boolean).join(' · '), event);
            row.classList.add('tl-workflow');
            row.dataset.mode = (agent || data).mode || '';
            if (!data.injected) row.dataset.shadow = 'true';
            const reasons = (agent?.reasons?.length ? agent.reasons : data.reasons || []).join('; ');
            row.title = `${row.title}${reasons ? `\nWhy: ${reasons}` : ''}${data.injected ? '\nGuidance was added to the agent prompt.' : '\nShadow mode: recorded only, the prompt was not changed.'}`;
            return row;
        }
        function questionLine(event) {
            const data = event.data || {};
            const answer = data.answer && typeof data.answer === 'object' ? Object.entries(data.answer).map(([key, value]) => `${key}: ${value}`).join(', ') : '';
            const states = { pending: 'Waiting for your answer', answered: `Answered${data.by === 'user' ? ' by you' : ''}`, declined: 'Declined', expired: 'Expired unanswered', cancelled: 'Cancelled' };
            return lineNode('question', `${states[event.status] || 'Question'}: ${hubChatKit.oneLine(data.message || event.text, 80)}`, answer, event);
        }
        function thoughtNode(event) {
            const key = `thought:${event.id}`;
            const box = remember(el('details', 'tl-thought'), key);
            box.append(el('summary', '', icon('think'), el('span', 'tl-line-title', event.status === 'streaming' ? 'Thinking' : 'Thought'), el('span', 'tl-meta', hubChatKit.oneLine(event.text, 110))),
                el('div', 'tl-thought-body', event.text));
            return box;
        }
        function planNode(event) {
            const entries = Array.isArray(event.data?.entries) ? event.data.entries : [];
            const done = entries.filter(entry => entry.status === 'completed').length;
            const box = el('div', 'tl-plan');
            box.append(el('div', 'tl-plan-head', icon('plan'), el('span', 'tl-line-title', 'Plan'), el('span', 'tl-meta', `${done} of ${entries.length} done`)));
            const list = el('ol', 'tl-plan-list');
            for (const entry of entries) {
                const item = el('li', `plan-${entry.status || 'pending'}`, el('span', 'plan-mark', entry.status === 'completed' ? icon('check') : entry.status === 'in_progress' ? el('span', 'tl-spin', el('span')) : el('span', 'plan-dot')), el('span', '', entry.content || ''));
                if (entry.priority) item.title = `Priority: ${entry.priority}`;
                list.append(item);
            }
            box.append(list);
            return box;
        }
        function summaryText(tool) {
            const [verb, subject, detail] = hubChatKit.toolSummary(tool);
            const span = el('span', 'tl-text', verb);
            if (subject) span.append(' ', el('code', '', subject));
            if (detail) span.append(el('span', /^[+]/.test(detail) ? 'tl-delta' : 'tl-detail', detail.startsWith(' ') ? detail : ` ${detail}`));
            return span;
        }
        function toolTiming(tool) {
            if (tool.status === 'in_progress' || tool.status === 'pending') return tool.started ? since(tool.started) : el('span', 'tl-time', '');
            const seconds = hubChatKit.elapsed(tool);
            return el('span', 'tl-time', seconds === null ? '' : hubChatKit.duration(seconds));
        }
        function toolCard(tool, context) {
            if (tool.kind === 'subagent' && tool.subagents?.length === 1 && context.nested) return subagentCard(tool.subagents[0], tool, context);
            return cached(tool.key, `${toolSig(tool)}|${context.nested ? 1 : 0}`, () => {
                const card = el('details', `tool-card status-${tool.status}${context.nested ? ' is-nested' : ''}`);
                card.dataset.kind = tool.kind;
                card.dataset.status = tool.status;
                const statusLabel = STATUS_TEXT[tool.status] || tool.status;
                const hub = hubChatKit.hubCall(tool);
                if (hub) card.dataset.hub = hub.name;
                const summary = el('summary', 'tool-summary', el('span', 'tl-icon', statusIcon(tool.status, hub ? 'hub' : tool.kind)), summaryText(tool));
                if (tool.status === 'failed') summary.append(el('span', 'tl-badge is-failed', tool.error?.code === 'denied' ? 'Denied' : 'Failed'));
                if (tool.status === 'unknown') summary.append(el('span', 'tl-badge', statusLabel));
                if (tool.permission?.by === 'user') summary.append(el('span', 'tl-badge', 'Approved by you'));
                summary.append(toolTiming(tool), icon('chevron', 'ic chev'));
                summary.setAttribute('aria-label', `${summaryText(tool).textContent} · ${hubChatKit.duration(hubChatKit.elapsed(tool)) || ''} · ${statusLabel}`.replace(' ·  · ', ' · '));
                card.append(summary);
                let built = false;
                remember(card, tool.key, () => { if (!built) { built = true; card.append(toolBody(tool, context)); } });
                return card;
            });
        }
        function toolBody(tool, context) {
            const body = el('div', 'tool-body');
            const meta = el('dl', 'tool-meta');
            const add = (label, value) => { if (value) meta.append(el('dt', '', label), el('dd', '', value)); };
            const hub = hubChatKit.hubCall(tool);
        add('Tool', [tool.name, tool.title].filter(Boolean).join(' · ') || 'unnamed');
        if (hub) add('Hub tool', hub.name === 'tools' ? 'hub_mcp.py tools' : `${hub.name} (via hub_mcp.py)`);
            add('Kind', tool.kind);
            add('Status', STATUS_TEXT[tool.status] || tool.status);
            add('Started', tool.started ? hubChatKit.clock(tool.started) : '');
            const seconds = hubChatKit.elapsed(tool);
            add('Duration', seconds === null ? '' : hubChatKit.duration(seconds));
            add('Agent', tool.agent ? (context.agentName || tool.agent) : 'Main agent');
            if (tool.permission?.decision || tool.permission?.status) add('Permission', `${tool.permission.decision || tool.permission.status}${tool.permission.by ? ` · by ${tool.permission.by}` : ''}`);
            add('Call ID', tool.id);
            body.append(meta);
            if (tool.error) body.append(el('div', 'tool-error', icon('warn'), el('span', '', tool.error.code ? `${tool.error.code}: ` : '', tool.error.message || 'Failed')));
            for (const diff of tool.diffs || []) body.append(hubChatKit.renderDiff(diff));
            if (tool.locations?.length) {
                body.append(el('div', 'tool-section-title', 'Locations'),
                    el('ul', 'tool-locations', ...tool.locations.map(location => el('li', '', el('code', '', `${location.path}${location.line ? `:${location.line}` : ''}`)))));
            }
            const input = hubChatKit.prettyInput(tool.input);
            if (input) body.append(el('div', 'tool-section-title', 'Arguments'), hubChatKit.outputView(input, { lines: 16, className: 'tool-args' }));
            if (tool.output) body.append(el('div', 'tool-section-title', 'Output'), hubChatKit.outputView(tool.output));
            else if (tool.status === 'completed' && !tool.diffs?.length) body.append(el('p', 'tool-empty', 'No output recorded.'));
            if (tool.truncated) body.append(el('p', 'tool-empty', 'Large content was truncated by the hub.'));
            return body;
        }
        function toolGroup(group, context) {
            const tools = group.members.map(member => member.tool);
            const kinds = [...new Set(tools.map(tool => tool.kind))].slice(0, 3);
            const total = tools.reduce((sum, tool) => sum + (hubChatKit.elapsed(tool) || 0), 0);
            const box = el('details', 'tool-group');
            const summary = el('summary', 'tool-summary', el('span', 'tl-icon tl-stack', ...kinds.map(kind => icon(kind))),
                el('span', 'tl-text', hubChatKit.groupSummary(tools)), el('span', 'tl-time', total ? hubChatKit.duration(total) : ''), icon('chevron', 'ic chev'));
            box.append(summary);
            let built = false;
            remember(box, group.key, () => {
                if (built) return;
                built = true;
                box.append(el('div', 'tool-group-body', ...tools.map(tool => toolCard(tool, { ...context, nested: true }))));
            });
            return box;
        }
        function delegation(group, context) {
            const cards = group.members.map(item => item.type === 'subagent' ? subagentCard(item.entry, null, context)
                : item.tool.subagents?.length ? item.tool.subagents.map(entry => subagentCard(entry, item.tool, context)) : subagentCard(null, item.tool, context)).flat();
            const states = group.members.flatMap(item => item.type === 'subagent' ? [item.entry.status] : item.tool.subagents?.length ? item.tool.subagents.map(entry => entry.status || item.tool.status) : [item.tool.status]);
            const runningCount = states.filter(status => ['running', 'in_progress', 'pending'].includes(status)).length;
            const failed = states.filter(status => status === 'failed').length;
            const key = group.key;
            const hit = cacheScope.get(key);
            const box = hit?.node || el('div', 'deleg-group');
            if (!hit) cacheScope.set(key, { signature: '', node: box });
            const head = el('div', 'deleg-head', icon('subagent'), el('span', 'tl-line-title', `Delegated to ${cards.length} subagent${cards.length === 1 ? '' : 's'}`),
                el('span', 'tl-meta', [runningCount ? `${runningCount} running` : '', failed ? `${failed} failed` : '', !runningCount && !failed ? 'all finished' : ''].filter(Boolean).join(' · ')));
            box.classList.toggle('is-running', runningCount > 0);
            const list = box.querySelector(':scope > .deleg-list') || el('div', 'deleg-list');
            reconcile(list, cards);
            box.replaceChildren(head, list);
            return box;
        }
        function subagentCard(entry, spawn, context) {
            const key = entry?.key || `sub:${spawn.key}`;
            const signature = `${entry ? subSig(entry) : ''}|${spawn ? toolSig(spawn) : ''}`;
            return cached(key, signature, () => {
                const status = entry?.status || (spawn?.status === 'in_progress' || spawn?.status === 'pending' ? 'running' : spawn?.status) || 'running';
                const name = entry?.name || (spawn ? hubChatKit.subagentName(spawn) : '') || entry?.id || 'Subagent';
                const task = entry?.description || (spawn ? hubChatKit.subagentTask(spawn) : '');
                const card = el('details', `subagent-card status-${status}`);
                card.dataset.status = status;
                const started = entry?.started || spawn?.started;
                const seconds = Number.isFinite(entry?.duration) ? entry.duration : entry?.ended && started ? entry.ended - started : spawn ? hubChatKit.elapsed(spawn) : null;
                const isRunning = status === 'running' || status === 'in_progress';
                const blocking = spawn && (spawn.status === 'in_progress' || spawn.status === 'pending') && !/background|async/i.test(String(spawn.input?.mode || ''));
                const summary = el('summary', 'subagent-summary', el('span', 'sub-avatar', icon('subagent')),
                    el('span', 'sub-main', el('span', 'sub-name', name), task ? el('span', 'sub-task', hubChatKit.oneLine(task, 120)) : null),
                    blocking ? el('span', 'tl-badge', 'Main agent waiting') : null,
                    el('span', `sub-state is-${status}`, isRunning ? el('span', 'tl-spin', el('span')) : status === 'failed' ? icon('x') : icon('check'), isRunning ? 'Running' : status === 'failed' ? 'Failed' : 'Done'),
                    isRunning && started ? since(started) : el('span', 'tl-time', seconds === null || seconds === undefined ? '' : hubChatKit.duration(seconds)),
                    icon('chevron', 'ic chev'));
                card.append(summary);
                let built = false;
                remember(card, key, () => {
                    if (built) return;
                    built = true;
                    const body = el('div', 'subagent-body');
                    const prompt = spawn && hubChatKit.pick(spawn.input, 'prompt', 'instructions', 'task');
                    if (prompt) {
                        const brief = remember(el('details', 'sub-brief'), `${key}:brief`);
                        brief.append(el('summary', '', 'Instructions'), hubChatKit.outputView(prompt, { lines: 12, className: 'tool-args' }));
                        body.append(brief);
                    }
                    const steps = [...(entry?.tools || []).map(tool => ({ type: 'tool', row: tool.row, tool })),
                        ...(entry?.notes || []).map(event => ({ type: 'note', row: event.id, event })),
                        ...(entry?.thoughts || []).map(event => ({ type: 'thought', row: event.id, event }))].sort((a, b) => a.row - b.row);
                    const nested = { ...context, nested: true, agentName: name };
                    if (steps.length) body.append(el('div', 'sub-steps', ...groupItems(steps, key).map(item => renderItem(item, nested))));
                    else if (isRunning) body.append(el('p', 'tool-empty', 'No activity reported by this subagent yet.'));
                    // The subagent's own final result wins; the spawn tool output is often just a launch receipt.
                    const result = entry?.result || spawn?.output;
                    if (result) {
                        const receipt = !entry?.result && /^\s*Agent started in background/i.test(result);
                        const returned = el('div', `sub-result${receipt ? ' is-receipt' : ''}`, el('div', 'tool-section-title', receipt ? 'Launch acknowledgement' : 'Returned to the main agent'));
                        const text = el('div', 'sub-result-text');
                        text.append(md(result));
                        returned.append(text);
                        body.append(returned);
                    }
                    if (spawn?.error) body.append(el('div', 'tool-error', icon('warn'), spawn.error.message || 'Failed'));
                    card.append(body);
                });
                return card;
            });
        }
        function reconcile(parent, nodes) {
            // Drop stale nodes first so unchanged siblings are never detached (which would replay animations and lose focus).
            const keep = new Set(nodes);
            for (const stale of [...parent.children]) if (!keep.has(stale)) stale.remove();
            let index = 0;
            for (const child of nodes) {
                const current = parent.children[index];
                if (current !== child) parent.insertBefore(child, current || null);
                index++;
            }
            while (parent.children.length > nodes.length) parent.lastElementChild.remove();
        }
        // ---- Turns: activity, approvals and the streaming draft for one job ----------------------
        function turnFor(jobId) {
            let turn = turns.get(jobId);
            if (turn) return turn;
            const wrap = node('div', 'agent-turn');
            wrap.dataset.job = jobId;
            const activity = node('details', 'agent-activity');
            const summary = node('summary', 'thought-summary');
            const orb = node('span', 'thought-orb');
            orb.setAttribute('aria-hidden', 'true');
            const title = node('span', 'thought-title', 'Activity');
            const step = node('span', 'thought-step');
            const count = node('span', 'thought-count');
            const failed = node('span', 'thought-failed');
            const time = node('span', 'thought-time');
            summary.append(orb, title, step, failed, count, time, icon('chevron', 'ic thought-chevron'));
            const timeline = node('div', 'agent-events');
            activity.append(summary, timeline);
            const approvalsBox = node('div', 'agent-approvals');
            wrap.append(activity, approvalsBox);
            turn = { job: jobId, wrap, activity, title, step, count, failed, time, timeline, approvalsBox, draft: null, signature: '', expected: false, userToggled: false, draftText: null, draftAt: 0, draftTimer: 0 };
            activity.addEventListener('toggle', () => {
                if (activity.open !== turn.expected) turn.userToggled = true;
                turn.expected = activity.open;
            });
            turns.set(jobId, turn);
            return turn;
        }
        function renderTurn(jobId, job, events) {
            const turn = turnFor(jobId);
            const running = jobRunning(job);
            const signature = `${events.length}|${events.reduce((max, event) => Math.max(max, event.updated || event.created || 0), 0)}|${job?.status}|${job?.finished}|${messageStore.size}`;
            if (signature !== turn.signature) {
                turn.signature = signature;
                const model = buildJob(jobId, events, job);
                const items = groupItems(model.items, jobId);
                reconcile(turn.timeline, items.map(item => renderItem(item, { job: jobId, nested: false })));
                const tools = [...model.tools.values()];
                const failedCount = tools.filter(tool => tool.status === 'failed').length;
                const steps = model.steps + [...model.subagents.values()].reduce((sum, entry) => sum + entry.tools.length, 0);
                turn.count.textContent = steps ? `${steps} step${steps === 1 ? '' : 's'}` : '';
                turn.failed.textContent = failedCount ? `${failedCount} failed` : '';
                turn.activity.classList.toggle('is-working', running);
                turn.activity.classList.toggle('has-failed', failedCount > 0);
                turn.step.textContent = '';
                turn.time.replaceChildren();
                if (running) {
                    turn.title.textContent = job.status === 'cancelling' ? 'Stopping' : 'Working';
                    const active = tools.filter(tool => tool.status === 'in_progress' || tool.status === 'pending').at(-1);
                    const note = [...model.items].reverse().find(item => item.type === 'note');
                    turn.step.textContent = active ? hubChatKit.toolSummary(active).filter(Boolean).join(' ').replace(/\s+/g, ' ')
                        : note ? hubChatKit.oneLine(note.event.text, 90) : steps ? '' : 'Starting…';
                    turn.time.append(since(job.created));
                } else {
                    const spent = job?.finished && job?.created ? hubChatKit.duration(job.finished - job.created) : '';
                    const verb = job?.status === 'done' ? 'Worked' : job?.status === 'error' ? 'Failed' : ['cancelled', 'interrupted'].includes(job?.status) ? 'Stopped' : 'Worked';
                    turn.title.textContent = spent ? `${verb} for ${spent}` : verb === 'Worked' ? 'Activity' : verb;
                }
                const wantOpen = running && !turn.userToggled;
                if (!turn.userToggled && turn.activity.open !== wantOpen) { turn.expected = wantOpen; turn.activity.open = wantOpen; }
                turn.activity.hidden = !model.items.length && !running;
                turn.story = model.story;
                turn.tail = model.tail;
            }
            renderApprovals(turn.approvalsBox, pendingFor(jobId));
            renderDraft(turn, job);
            return !turn.activity.hidden || turn.approvalsBox.childElementCount || turn.draft?.isConnected ? turn.wrap : null;
        }
        function workSummary(items) {
            const tools = [], parts = [];
            let delegated = 0, thoughts = 0;
            for (const item of items) {
                if (item.type === 'subagent') delegated++;
                else if (item.type === 'tool' && item.tool.kind === 'subagent') delegated += item.tool.subagents?.length || 1;
                else if (item.type === 'tool') tools.push(item.tool);
                else if (item.type === 'thought') thoughts++;
            }
            if (tools.length) parts.push(hubChatKit.groupSummary(tools));
            if (delegated) parts.push(`delegated to ${delegated} subagent${delegated === 1 ? '' : 's'}`);
            if (thoughts && !parts.length) parts.push(`thought ${thoughts === 1 ? 'once' : `${thoughts} times`}`);
            const text = parts.join(', ');
            return { text: text.charAt(0).toUpperCase() + text.slice(1), tools, kinds: [...new Set(tools.map(tool => hubChatKit.hubCall(tool) ? 'hub' : tool.kind))].slice(0, 3), delegated };
        }
        function storySteps(items, key, jobId) {
            const work = workSummary(items);
            if (!work.text) return null;
            const failed = work.tools.filter(tool => tool.status === 'failed').length;
            const box = el('details', 'story-steps');
            remember(box, key, () => {
                if (box.querySelector('.story-steps-body')) return;
                cacheScope = storyCache;
                try { box.append(el('div', 'story-steps-body agent-events', ...groupItems(items, key).flatMap(entry => entry.type === 'group' ? entry.members : [entry]).map(item => renderItem(item, { job: jobId, nested: false })))); }
                finally { cacheScope = nodeCache; }
            });
            box.prepend(el('summary', 'story-steps-summary', el('span', 'tl-icon tl-stack', ...(work.kinds.length ? work.kinds : ['subagent']).map(kind => icon(kind))),
                el('span', 'tl-text', work.text), failed ? el('span', 'tl-badge is-failed', `${failed} failed`) : null, icon('chevron', 'ic chev')));
            return box;
        }
        // Finished turns read like one answer: earlier text segments precede the final reply, work collapsed between them.
        function paintStory(container, turn, jobId, running) {
            const story = running ? [] : turn?.story || [];
            const signature = `${story.map(part => `${part.event.id}.${part.event.updated}.${part.before.length}`).join(',')}|${story.length ? turn.tail.length : 0}`;
            if (container.dataset.sig === signature) return;
            container.dataset.sig = signature;
            const parts = [];
            story.forEach((part, index) => {
                if (index) parts.push(storySteps(part.before, `story:${jobId}:${part.event.id}`, jobId));
                const segment = el('div', 'story-seg');
                segment.dataset.event = part.event.id;
                segment.append(agentText(part.event.text));
                parts.push(segment);
            });
            if (story.length && turn.tail.length) parts.push(storySteps(turn.tail, `story:${jobId}:tail`, jobId));
            container.replaceChildren(...parts.filter(Boolean));
            container.hidden = !story.length;
        }
        // A turn that ended without a reply (stopped, failed) still shows what the agent said.
        function paintPartial(turn, source, jobId) {
            const story = source?.story || [];
            if (!story.length) { turn.partial?.remove(); return; }
            if (!turn.partial) {
                const row = node('article', 'agent-message assistant is-partial');
                const body = node('div', 'msg-body');
                const bubble = node('div', 'msg-text');
                body.append(node('div', 'msg-author', `${agentLabel(threadState.thread)} · partial answer`), bubble);
                row.append(hubAgentIdentity.avatar(threadState.thread.session_id.slice(0, 8)), body);
                turn.partial = row;
                turn.partialStory = node('div', 'msg-story');
                bubble.append(turn.partialStory);
            }
            paintStory(turn.partialStory, { story, tail: [] }, jobId, false);
            if (!turn.partial.isConnected || turn.partial.parentNode !== turn.wrap) turn.wrap.append(turn.partial);
        }
        function renderDraft(turn, job) {
            const replied = [...messageStore.values()].some(item => item.job === turn.job && item.role === 'assistant');
            const text = !replied && jobRunning(job) && liveDraft?.job === turn.job ? String(liveDraft.text || '') : '';
            if (!text) {
                clearTimeout(turn.draftTimer);
                turn.draftText = null;
                if (turn.draft) { turn.draft.remove(); turn.draft = null; }
                return;
            }
            if (!turn.draft) {
                const row = node('article', 'agent-message assistant is-draft');
                const body = node('div', 'msg-body');
                const bubble = node('div', 'msg-text');
                bubble.setAttribute('aria-busy', 'true');
                body.append(node('div', 'msg-author', `${agentLabel(threadState.thread)} · writing…`), bubble);
                row.append(hubAgentIdentity.avatar(threadState.thread.session_id.slice(0, 8)), body);
                turn.draft = row;
                turn.wrap.append(row);
            }
            if (turn.draftText === text) return;
            const paint = () => {
                turn.draftTimer = 0;
                if (!turn.draft || turn.draftText === turn.pendingText) return;
                const stick = atBottom();
                const bubble = turn.draft.querySelector('.msg-text');
                bubble.style.minHeight = `${bubble.offsetHeight}px`;
                bubble.replaceChildren(agentText(turn.pendingText, true), el('span', 'draft-caret'));
                bubble.style.minHeight = '';
                turn.draftText = turn.pendingText;
                turn.draftAt = Date.now();
                if (stick) scrollToBottom(false);
            };
            turn.pendingText = text;
            const wait = 160 - (Date.now() - turn.draftAt);
            if (wait <= 0 && !turn.draftTimer) paint();
            else if (!turn.draftTimer) turn.draftTimer = setTimeout(paint, Math.max(0, wait));
        }

        // ---- Approvals -----------------------------------------------------------------------------
        function pendingFor(jobId) {
            const list = pendingApprovals.filter(item => item.job === jobId);
            for (const [id, entry] of answered) if (entry.approval.job === jobId && !list.some(item => item.id === id)) list.push(entry.approval);
            // Stable order: moving a card in the DOM would replay its entrance animation.
            return list.sort((a, b) => a.id - b.id);
        }
        function renderApprovals(box, list) {
            reconcile(box, list.map(approval => approvalCard(approval)));
        }
        function approvalCard(approval) {
            const done = answered.get(approval.id);
            return cached(`appr:${approval.id}`, `${approval.state}|${done?.label || ''}`, () => {
                const request = hubChatKit.parse(approval.request, {}) || {};
                const isQuestion = approval.type === 'question';
                const card = el('section', `approval-card type-${approval.type}${done ? ' is-answered' : ''}`);
                const headId = `approval-${approval.id}-head`;
                card.setAttribute('aria-labelledby', headId);
                const error = el('p', 'approval-error');
                error.setAttribute('role', 'alert');
                error.hidden = true;
                async function answer(body, label, controls) {
                    controls.forEach(control => { control.disabled = true; });
                    error.hidden = true;
                    try {
                        await api(`threads/${selected}/approvals/${approval.id}`, 'POST', body);
                        answered.set(approval.id, { label, at: Date.now(), approval });
                        say(`${label}.`);
                        // Drop the confirmation later, but never shift a form the user is filling in.
                        const expire = () => {
                            if ([...log.querySelectorAll('.approval-card:not(.is-answered)')].some(other => other.contains(document.activeElement))) { setTimeout(expire, 2000); return; }
                            answered.delete(approval.id); render();
                        };
                        setTimeout(expire, 4000);
                        render();
                    } catch (e) {
                        error.textContent = /no longer pending|409/i.test(e.message) ? 'This request was already answered or expired.' : e.message;
                        error.hidden = false;
                        controls.forEach(control => { control.disabled = false; });
                    }
                }
                if (done) {
                    card.append(el('div', 'approval-head', icon('check'), el('span', 'approval-title', done.label)));
                    card.querySelector('.approval-title').id = headId;
                    return card;
                }
                if (!isQuestion) {
                    const call = request.toolCall || {};
                    const input = call.rawInput ?? null;
                    const tool = { kind: call.kind || hubChatKit.guessKind(call.title), title: call.title || 'Tool call', input, status: 'pending', diffs: [], locations: call.locations || [] };
                    if (tool.kind === 'edit') tool.diffs = hubChatKit.fromStructured({ job: approval.job, call_id: call.toolCallId, data: { kind: 'edit', input, title: call.title } }).diffs;
                    const head = el('div', 'approval-head', icon('shield'), el('span', 'approval-title', 'Allow this tool call?'), el('span', 'chip', tool.kind), since(approval.created));
                    head.querySelector('.approval-title').id = headId;
                    const preview = { ...tool, status: 'approval' };
                    const [verb, subject] = hubChatKit.toolSummary(preview);
                    card.append(head, el('div', 'approval-subject', icon(tool.kind), summaryText(preview)));
                    // Say exactly what is being allowed: the files, the full command, or the change.
                    const fields = input && typeof input === 'object' ? input : {};
                    const paths = [...new Set([...(Array.isArray(call.locations) ? call.locations.map(location => location?.path) : []),
                        hubChatKit.pick(fields, 'path', 'file_path', 'filePath', 'file', 'fileName', 'notebook_path'),
                        ...(Array.isArray(fields.paths) ? fields.paths : [])].filter(path => typeof path === 'string' && path))];
                    const command = tool.kind === 'execute' ? hubChatKit.pick(fields, 'command', 'cmd', 'script') || (typeof input === 'string' ? input : '') : '';
                    if (command) {
                        const block = el('pre', 'approval-command', el('code', '', command));
                        block.setAttribute('aria-label', 'Command to run');
                        card.append(block);
                    }
                    if (paths.length) {
                        const list = el('div', 'approval-paths', el('span', 'approval-label', paths.length === 1 ? 'File' : `${paths.length} files`));
                        for (const path of paths.slice(0, 6)) {
                            const code = el('code', '', path);
                            code.title = path;
                            list.append(code);
                        }
                        if (paths.length > 6) list.append(el('span', 'tl-meta', `+${paths.length - 6} more`));
                        card.append(list);
                    }
                    const restates = !call.title || call.title === command || `${verb} ${subject}`.trim() === call.title.trim()
                        || (/^(create|edit|write|view|read) file$/i.test(call.title.trim()) && (paths.length || tool.diffs.length));
                    if (!restates) card.append(el('p', 'approval-desc', call.title));
                    if (tool.diffs.length) {
                        const stats = hubChatKit.diffStats(tool.diffs);
                        const created = tool.diffs.every(diff => !diff.old);
                        card.append(el('div', 'approval-diffsum', `${created ? 'New file' : 'Change'}: `, el('span', 'tl-delta', `+${stats.added} −${stats.removed}`), ` line${stats.added + stats.removed === 1 ? '' : 's'}`));
                    }
                    for (const diff of tool.diffs) card.append(hubChatKit.renderDiff(diff, { limit: 60 }));
                    const args = hubChatKit.prettyInput(input);
                    if (args) {
                        const more = remember(el('details', 'approval-args'), `appr:${approval.id}:args`);
                        more.append(el('summary', '', 'Arguments'), hubChatKit.outputView(args, { lines: 14, className: 'tool-args' }));
                        card.append(more);
                    }
                    const actions = el('div', 'approval-actions');
                    actions.setAttribute('role', 'group');
                    actions.setAttribute('aria-label', 'Permission options');
                    const options = Array.isArray(request.options) ? request.options : [];
                    const controls = options.map(option => {
                        const kind = String(option.kind || '');
                        const control = button(option.name || option.optionId, () => answer({ option_id: option.optionId }, `${option.name || option.optionId} · ${call.title || 'tool call'}`, controls),
                            `btn btn-sm ${kind === 'allow_once' ? 'btn-primary' : kind.startsWith('reject') ? 'approval-reject' : ''}`);
                        control.dataset.kind = kind;
                        return control;
                    });
                    if (!controls.length) actions.append(el('span', 'tl-meta', 'The runtime offered no options.'));
                    actions.append(...controls);
                    card.append(actions, error);
                    return card;
                }
                const schema = request.requestedSchema || request.schema || {};
                const head = el('div', 'approval-head', icon('question'), el('span', 'approval-title', 'The agent has a question'), since(approval.created));
                head.querySelector('.approval-title').id = headId;
                const text = el('div', 'approval-message');
                text.append(md(String(request.message || '')));
                const formParts = hubChatKit.schemaForm(schema, `q${approval.id}`);
                const questionForm = el('form', 'approval-form', formParts.form);
                const submit = el('button', 'btn btn-primary btn-sm', 'Submit answer');
                submit.type = 'submit';
                const decline = button('Decline', () => answer({ decline: true }, 'Declined the question', [submit, decline]), 'btn btn-sm');
                questionForm.append(el('div', 'approval-actions', submit, decline));
                questionForm.addEventListener('submit', event => {
                    event.preventDefault();
                    let value;
                    try { value = formParts.value(); }
                    catch (e) { error.textContent = e.message; error.hidden = false; e.field?.focus(); return; }
                    answer({ answer: value }, 'Answer sent', [submit, decline]);
                });
                card.append(head, text, questionForm, error);
                return card;
            });
        }

        // ---- Message rows ----------------------------------------------------------------------------
        const isHubMessage = item => item.role === 'user' && (item.origin === 'hub' || item.source === 'hub' || item.hub === true || /^\[Hub wake-up\]/.test(String(item.text || '')));
        function messageRow(item, data) {
            let entry = messageRows.get(item.id);
            if (!entry) {
                const hub = isHubMessage(item);
                const row = node('article', `agent-message ${item.role}${hub ? ' is-hub' : ''}`);
                const isUser = item.role === 'user';
                const body = node('div', 'msg-body');
                const text = node('div', 'msg-text');
                const file = /^\[\[attachment:([^|\]]+)\|(\d+)\|[^\]]*\]\]\n[^\n]*(?:\n\n([\s\S]*))?$/.exec(item.text);
                const shown = file ? file[3] || '' : item.text;
                if (file) {
                    const attachment = node('div', 'msg-file');
                    attachment.append(node('span', 'msg-file-icon', '📎'), node('span', 'msg-file-name', file[1]), node('span', 'msg-file-size', `${Number(file[2]).toLocaleString()} chars`));
                    text.append(attachment);
                }
                let story = null;
                if (hub) {
                    // The wake-up text is addressed to the agent; lead with what happened and fold the instructions away.
                    const [, lead = shown, rest = ''] = /^\[Hub wake-up\]\s*([\s\S]*?)(\nInspect the current state and continue\.[\s\S]*)?$/.exec(shown) || [];
                    text.append(md(lead || shown));
                    if (rest.trim()) {
                        const more = el('details', 'hub-instructions');
                        more.append(el('summary', '', 'Instructions sent to the agent', icon('chevron', 'ic chev')), el('div', 'hub-instructions-body', rest.trim()));
                        text.append(more);
                    }
                } else if (isUser) text.append(md(shown));
                else {
                    story = node('div', 'msg-story');
                    story.hidden = true;
                    text.append(story, agentText(shown));
                }
                const author = node('div', 'msg-author', hub ? 'Hub' : isUser ? 'You' : agentLabel(data.thread));
                if (hub) author.append(el('span', 'msg-hub-tag', 'wake-up'));
                const pill = node('span', 'msg-queued', 'Queued');
                pill.hidden = true;
                pill.title = 'Runs after the current turn finishes';
                author.append(pill);
                author.append(window.hubCopy.button(() => (messageStore.get(item.id) || item).text, 'Copy message'));
                body.append(author, text);
                let avatar;
                if (hub) {
                    avatar = el('span', 'msg-avatar is-hub', icon('clock'));
                    avatar.title = 'Hub wake-up: a background wait fired and resumed the agent';
                } else avatar = isUser ? node('span', 'msg-avatar', '🧑‍🚀') : hubAgentIdentity.avatar(data.thread.session_id.slice(0, 8));
                row.append(avatar, body);
                entry = { row, pill, story };
                messageRows.set(item.id, entry);
            }
            return entry;
        }
        // ---- State merge, rendering and live updates --------------------------------------------
        function resetThreadState() {
            eventStore = new Map(); messageStore = new Map(); cursor = 0; liveDraft = null; hasOlder = false;
            pendingApprovals = []; seenApprovals = new Set(); seenNotices = new Set(); primed = false; oldestLoaded = null;
            answered.clear(); nodeCache.clear(); storyCache.clear(); openState.clear();
            for (const turn of turns.values()) clearTimeout(turn.draftTimer);
            turns.clear();
        }
        function clearTimeline() {
            messages.replaceChildren(); messageRows.clear(); resetThreadState();
            older.hidden = true; jump.hidden = true;
            orphanApprovals.replaceChildren();
            if (typeof hubNotify !== 'undefined' && hubNotify.setApprovals) hubNotify.setApprovals(0);
        }
        function applyDelta(data) {
            if (!threadState) {
                if (!data.thread) return;
                threadState = { thread: data.thread, messages: [], jobs: [], watches: [], runs: [], events: [] };
            }
            if (data.thread) threadState.thread = data.thread;
            for (const item of data.messages || []) messageStore.set(item.id, item);
            if (Array.isArray(data.jobs)) threadState.jobs = data.jobs;
            if (Array.isArray(data.watches)) threadState.watches = data.watches;
            if (Array.isArray(data.runs)) threadState.runs = data.runs;
            for (const event of data.events || []) eventStore.set(event.id, event);
            if ('live' in data) liveDraft = data.live || null;
            if (Array.isArray(data.approvals)) pendingApprovals = data.approvals;
            if (Number.isFinite(data.cursor)) cursor = Math.max(cursor, data.cursor);
            threadState.messages = [...messageStore.values()].sort((a, b) => a.id - b.id);
        }
        function announceNew() {
            const thread = threadState.thread;
            for (const approval of pendingApprovals) {
                if (seenApprovals.has(approval.id)) continue;
                seenApprovals.add(approval.id);
                if (!primed) continue;
                const request = hubChatKit.parse(approval.request, {}) || {};
                const what = approval.type === 'question' ? 'has a question' : `asks to run ${request.toolCall?.title || 'a tool'}`;
                say(`The agent ${what}.`);
                if (typeof hubNotify !== 'undefined') hubNotify.announce('waiting', `${thread.title}: the agent ${what}`, () => { location.hash = `#chat/${channel.id}/thread/${thread.id}`; });
            }
            for (const event of eventStore.values()) {
                if (event.kind !== 'notify' || seenNotices.has(event.id)) continue;
                seenNotices.add(event.id);
                if (!primed) continue;
                const { title, body, level } = notice(event);
                const kind = level === 'error' ? 'error' : level === 'warning' ? 'waiting' : 'done';
                const open = () => { location.hash = `#chat/${channel.id}/thread/${thread.id}`; };
                hubNotifyToast(body ? `${title} — ${body}` : title, { kind, timeout: 12000 });
                if (typeof hubNotify !== 'undefined') hubNotify.announce(kind, `${thread.title}: ${title}${body ? ` — ${hubChatKit.oneLine(body, 120)}` : ''}`, open);
            }
            primed = true;
            if (typeof hubNotify !== 'undefined' && hubNotify.setApprovals) hubNotify.setApprovals(pendingApprovals.length);
        }
        function render() {
            if (!threadState || disposed) return;
            const data = threadState;
            const stick = atBottom();
            if (!document.hidden) window.dispatchEvent(new CustomEvent('hub-thread-seen', { detail: data.thread.id }));
            const jobs = new Map((data.jobs || []).map(job => [job.id, job]));
            const eventsByJob = new Map();
            for (const event of [...eventStore.values()].sort((a, b) => a.id - b.id)) {
                if (!eventsByJob.has(event.job)) eventsByJob.set(event.job, []);
                eventsByJob.get(event.job).push(event);
            }
            const byJob = new Map();
            for (const item of data.messages) if (item.job != null) (byJob.get(item.job) || byJob.set(item.job, []).get(item.job)).push(item);
            const order = [], placed = new Set();
            const turnNode = jobId => {
                const job = jobs.get(jobId);
                if (!job && !eventsByJob.has(jobId)) return null;
                return renderTurn(jobId, job, eventsByJob.get(jobId) || []);
            };
            for (const item of data.messages) {
                const entry = messageRow(item, data);
                entry.pill.hidden = !(item.role === 'user' && jobs.get(item.job)?.status === 'queued');
                if (item.job == null || (!jobs.has(item.job) && !eventsByJob.has(item.job))) { order.push(entry.row); continue; }
                if (placed.has(item.job)) continue;
                placed.add(item.job);
                const job = jobs.get(item.job);
                const group = byJob.get(item.job);
                const lead = group.filter(row => row.role === 'user' || row.id === job?.message);
                for (const row of lead) order.push(messageRow(row, data).row);
                const turn = turnNode(item.job);
                if (turn) order.push(turn);
                const replies = group.filter(row => !lead.includes(row));
                const reply = replies.find(row => row.role === 'assistant');
                const turnState = turns.get(item.job);
                for (const row of replies) {
                    const entry = messageRow(row, data);
                    if (entry.story) paintStory(entry.story, row === reply ? turnState : null, item.job, jobRunning(job));
                    order.push(entry.row);
                }
                if (turnState) paintPartial(turnState, !reply && !jobRunning(job) && job ? turnState : null, item.job);
            }
            for (const jobId of new Set([...jobs.keys(), ...eventsByJob.keys()])) {
                if (placed.has(jobId)) continue;
                const turn = turnNode(jobId);
                if (turn) order.push(turn);
            }
            reconcile(messages, order);
            for (const item of data.messages) {
                if (item.nonce && item.nonce === drafts[selected]?.nonce) {
                    delete drafts[selected]; saveDrafts(); message.value = ''; fail('');
                }
            }
            const jobIds = new Set(jobs.keys());
            renderApprovals(orphanApprovals, [...pendingApprovals.filter(item => !jobIds.has(item.job)),
                ...[...answered.values()].filter(entry => !jobIds.has(entry.approval.job)).map(entry => entry.approval)].sort((a, b) => a.id - b.id));
            announceNew();
            older.hidden = !hasOlder;
            empty.hidden = data.messages.length > 0;
            const last = data.jobs.at(-1);
            const running = data.jobs.find(job => RUNNING.has(job.status));
            const queued = data.jobs.filter(job => job.status === 'queued').length;
            state.textContent = data.thread.closed ? 'Thread closed' : running
                ? (running.status === 'cancelling' ? 'Stopping…' : 'Working…')
                : last && !['done', 'queued'].includes(last.status) ? (last.error || last.status) : '';
            if (running && state.dataset.job !== String(running.id)) { state.dataset.job = String(running.id); say('The agent is working.'); }
            if (!running && state.dataset.job) { delete state.dataset.job; say(last?.status === 'done' ? 'The agent finished.' : `The agent stopped: ${last?.error || last?.status || ''}`); }
            queuedNote.hidden = !queued;
            queuedNote.textContent = queued ? `${queued} queued` : '';
            renderWatches(data);
            if (!state.textContent && service) state.textContent = service;
            threadControls.classList.toggle('is-working', !!running);
            threadControls.hidden = !state.textContent && !running && !queued;
            stop.hidden = !running && !queued;
            close.textContent = data.thread.closed ? 'Reopen thread' : 'Close thread';
            close.hidden = false;
            const tab = threadTabs.get(selected);
            const sessionLabel = BACKEND_LABELS[backendOf(data.thread)] || 'Copilot';
            if (tab) tab.title = `${data.thread.title} · Private agent chat · ${sessionLabel} session: ${data.thread.session_id}`;
            updateSessionBar();
            updateSend();
            tick();
            if (stick) scrollToBottom(false);
            else jump.hidden = atBottom();
        }
        function renderThread(data, fresh = true) {
            if (lastThread !== selected || fresh) {
                const first = lastThread !== selected;
                clearTimeline();
                threadState = null;
                if (first) { lastThread = selected; message.value = drafts[selected]?.text || ''; }
                applyDelta(data);
                const loaded = (data.events || []).map(event => event.id);
                oldestLoaded = loaded.length ? Math.min(...loaded) : null;
                hasOlder = !!data.has_older_events;
                // Opening a thread shows its history at once; entrance motion is reserved for new arrivals.
                render();
                for (const item of log.querySelectorAll('.agent-message, .approval-card')) item.classList.add('is-static');
                scrollToBottom(false);
            } else {
                applyDelta(data);
                render();
            }
            loadModels().then(updateModelChip);
        }
        async function loadOlder() {
            if (oldestLoaded == null) return;
            const id = selected;
            older.disabled = true;
            try {
                const history = await api(`threads/${id}?before=${oldestLoaded}`);
                if (id !== selected) return;
                for (const event of history.events) {
                    eventStore.set(event.id, event);
                    // Older notifications already happened; never replay their toasts or chimes.
                    if (event.kind === 'notify') seenNotices.add(event.id);
                    oldestLoaded = Math.min(oldestLoaded, event.id);
                }
                hasOlder = !!history.has_older_events;
                const height = log.scrollHeight, top = log.scrollTop;
                render();
                log.scrollTop = top + (log.scrollHeight - height);
            } catch (e) { fail(e.message); }
            finally { older.disabled = false; }
        }
        // SSE first; manual reconnect resumes from the cursor; repeated failures fall back to polling.
        let stream = null, streamThread = null, streamHealthy = false, streamFails = 0, streamRetry = 0, pollUntil = 0;
        function closeStream() {
            clearTimeout(streamRetry);
            if (stream) stream.close();
            stream = null; streamThread = null; streamHealthy = false;
        }
        function openStream(id) {
            if (disposed || !opened || creating || id !== selected || !threadState) return;
            if (stream && streamThread === id) return;
            closeStream();
            if (typeof EventSource === 'undefined' || Date.now() < pollUntil) return;
            const source = new EventSource(`/api/agents/threads/${id}/stream?since=${cursor}`, { withCredentials: true });
            stream = source; streamThread = id;
            source.addEventListener('update', event => {
                if (stream !== source || id !== selected || disposed) return;
                let data;
                try { data = JSON.parse(event.data); } catch { return; }
                streamFails = 0; streamHealthy = true;
                if (data.thread && data.thread.channel !== channel.id) { closeStream(); return; }
                applyDelta(data);
                render();
            });
            source.onerror = () => {
                if (stream !== source) return;
                source.close();
                stream = null; streamThread = null; streamHealthy = false;
                streamFails++;
                if (streamFails >= 4) { streamFails = 0; pollUntil = Date.now() + 60000; return; }
                clearTimeout(streamRetry);
                streamRetry = setTimeout(() => openStream(id), Math.min(15000, 400 * 2 ** streamFails));
            };
        }
        async function loadThread(id) {
            if (streamHealthy && streamThread === id && threadState?.thread.id === id && lastThread === id) return null;
            const fresh = !threadState || threadState.thread.id !== id || lastThread !== id;
            const data = await api(fresh ? `threads/${id}` : `threads/${id}?since=${cursor}`);
            return { data, fresh };
        }
        function tick() {
            const now = Date.now() / 1000;
            for (const span of panel.querySelectorAll('[data-since]')) span.textContent = hubChatKit.duration(Math.max(0, now - Number(span.dataset.since)));
            for (const span of panel.querySelectorAll('[data-until]')) {
                const left = Number(span.dataset.until) - now;
                const fires = span.dataset.fires === '1';
                span.textContent = left > 0 ? `${fires ? 'fires' : 'gives up'} in ${hubChatKit.duration(left)}` : fires ? 'firing…' : 'expiring…';
                span.classList.toggle('is-soon', left > 0 && left < 120);
            }
        }
        const ticker = setInterval(() => { if (opened && !document.hidden) tick(); }, 1000);
        function updateComposerExtras() {
            const running = !!threadState?.jobs?.some(job => RUNNING.has(job.status));
            interrupt.hidden = !running || !!drafts[selected]?.nonce;
            interrupt.disabled = send.disabled;
            send.title = running ? 'Queue this message to run after the current turn' : '';
        }
        async function api(path, method = 'GET', body) {
            const response = await fetch('/api/agents/' + path, {
                method, credentials: 'same-origin', signal: AbortSignal.any([abort.signal, AbortSignal.timeout(15000)]),
                ...(body === undefined ? {} : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
            });
            const data = await response.json();
            if (disposed) throw new DOMException('Panel closed', 'AbortError');
            if (!response.ok) {
                if (response.status === 401 && path !== 'session') lock();
                throw new Error(data.error || `Request failed (${response.status}).`);
            }
            return data;
        }
        function lock() {
            const wasAuthenticated = authenticated;
            authVersion++;
            authenticated = false; authKnown = true;
            locked.hidden = false; content.hidden = true;
            clearTimeline(); closeStream(); lastThread = null;
            threadState = null; channelState = null;
            if (wasAuthenticated) key.value = '';
            message.value = '';
            for (const tab of threadTabs.values()) tab.parentElement.remove();
            threadTabs.clear();
            archiveList.replaceChildren(); archiveMenu.hidden = true; archiveMenu.open = false;
            state.textContent = ''; threadControls.hidden = true;
            updateView();
        }
        function updateView() {
            shared.setAttribute('aria-selected', String(!opened));
            shared.tabIndex = !opened || creating || !authenticated ? 0 : -1;
            for (const [id, tab] of threadTabs) {
                const active = opened && !creating && id === selected;
                tab.setAttribute('aria-selected', String(active));
                tab.tabIndex = active ? 0 : -1;
            }
            panel.setAttribute('aria-labelledby', threadTabs.get(selected)?.id || newButton.id);
            toolbar.hidden = !opened || !authenticated;
            lockHint.hidden = authenticated || !authKnown;
            newForm.hidden = !creating;
            logWrap.hidden = creating || !selected;
            dock.hidden = creating || !selected;
            sessionBar.hidden = creating || !threadState;
            form.hidden = creating || !selected;
            if (creating) threadControls.hidden = true;
            updateSend();
        }
        function show(on) {
            opened = on;
            main.dataset.agentMode = String(on);
            panel.hidden = !on;
            main.querySelector('.shared-chat-panel').hidden = on;
            updateView();
            if (!on) { closeStream(); if (typeof hubNotify !== 'undefined' && hubNotify.setApprovals) hubNotify.setApprovals(0); }
            if (on) refresh();
            else if (location.hash.includes('/thread/')) history.replaceState(null, '', `#chat/${channel.id}`);
        }
        function choose(id) {
            creating = false;
            selected = Number(id);
            selections.set(channel.id, selected);
            history.replaceState(null, '', `#chat/${channel.id}/thread/${selected}`);
            message.value = drafts[selected]?.text || '';
            threadState = null; lastThread = null;
            clearTimeline();
            threadControls.hidden = true; sessionBar.hidden = true; empty.hidden = false;
            closeStream(); closePalette();
            message.readOnly = !!drafts[selected]?.nonce;
            updateSend();
            show(true);
            revealActiveTab();
        }
        const INDICATORS = {
            working: ['Working', '⏳'], done: ['Done', '✓'], waiting: ['Waiting for your input', '?'], error: ['Error', '!'],
        };
        function threadIndicator(thread) { return thread.indicator || ''; }
        function revealActiveTab() {
            if (opened && !creating) {
                threadTabs.get(selected)?.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'instant' });
            }
        }
        tabs.addEventListener('keydown', event => {
            if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
            const items = [...tabs.querySelectorAll('.chat-tab')];
            const current = items.indexOf(document.activeElement);
            if (current < 0) return;
            event.preventDefault();
            const next = event.key === 'Home' ? 0 : event.key === 'End' ? items.length - 1
                : (current + (event.key === 'ArrowRight' ? 1 : -1) + items.length) % items.length;
            items[next].focus();
            items[next].click();
        });
        locked.addEventListener('submit', async event => {
            event.preventDefault();
            unlock.disabled = true;
            try {
                await api('session', 'POST', { key: key.value });
                authVersion++;
                key.value = ''; authenticated = true; fail(''); await refresh();
                if (creating) { title.focus(); loadModels(); }
            } catch (e) { fail(e.message); }
            finally { unlock.disabled = false; }
        });
        newForm.addEventListener('submit', async event => {
            event.preventDefault();
            create.disabled = true;
            try {
                const payload = { title: title.value, model: modelSelect.value };
                if (backendSelect.value) payload.backend = backendSelect.value;
                const thread = await api(`channels/${channel.id}/threads`, 'POST', payload);
                fail(''); title.value = ''; newForm.hidden = true;
                choose(thread.id);
            } catch (e) { fail(e.message); }
            finally { create.disabled = false; }
        });
        message.addEventListener('input', () => {
            if (!selected) return;
            drafts[selected] = { text: message.value, attachment: drafts[selected]?.attachment };
            if (!saveDrafts()) fail('Draft storage is unavailable. Keep this page open until your message is confirmed.');
            updateSend();
        });
        message.addEventListener('keydown', event => {
            if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
                event.preventDefault(); form.requestSubmit();
            }
        });
        function updateSend() {
            const canSend = authenticated && channelState?.enabled && threadState && !threadState.thread.closed;
            message.disabled = !canSend || sending;
            const file = drafts[selected]?.attachment;
            send.disabled = !canSend || sending || !(message.value.trim() || file);
            chip.hidden = !file;
            chipSize.textContent = file ? `${file.length.toLocaleString()} chars` : '';
            chipRemove.hidden = !!drafts[selected]?.nonce;
            discard.hidden = !(drafts[selected]?.nonce || file) || sending;
            message.readOnly = !!drafts[selected]?.nonce;
            send.textContent = sending ? 'Sending…' : drafts[selected]?.nonce ? 'Retry' : 'Send';
            updateComposerExtras();
        }
        form.addEventListener('submit', async event => {
            event.preventDefault();
            if (send.disabled) { pendingInterrupt = false; return; }
            const viaInterrupt = pendingInterrupt;
            pendingInterrupt = false;
            closePalette();
            if (await interceptCommand()) return;
            const id = selected;
            const nonce = crypto.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`;
            const attached = drafts[id]?.attachment;
            const entry = drafts[id]?.nonce ? drafts[id] : attached
                ? { text: message.value, attachment: attached, nonce }
                : message.value.length > INLINE_LIMIT
                    ? { text: '', attachment: message.value, nonce } : { text: message.value, nonce };
            drafts[id] = entry; saveDrafts(); sending = true; updateSend();
            try {
                await api(`threads/${id}/${viaInterrupt ? 'interrupt' : 'messages'}`, 'POST', entry);
                if (viaInterrupt) say('Interrupting the current turn; your message runs next.');
                delete drafts[id]; saveDrafts();
                if (id === selected) message.value = '';
                fail('');
            } catch (e) {
                fail(`${e.message} Delivery was not confirmed. Retry uses the same request ID to avoid duplicate work.`);
            } finally {
                sending = false; updateSend(); refresh();
            }
        });
        async function refresh() {
            if (disposed || busy || document.hidden) return;
            busy = true;
            const requestedThread = selected;
            const requestedAuth = authVersion;
            try {
                if (!authenticated) {
                    const session = await api('session');
                    if (requestedAuth !== authVersion) return;
                    authenticated = session.authenticated; authKnown = true;
                    if (!authenticated) { lock(); return; }
                }
                locked.hidden = true; content.hidden = false;
                channelState = await api(`channels/${channel.id}`);
                if (disposed || !authenticated || requestedAuth !== authVersion) return;
                toggle.textContent = channelState.enabled ? 'AI on' : 'AI off';
                toggle.setAttribute('aria-checked', String(channelState.enabled));
                service = channelState.online ? '' : 'Coordinator offline · requests wait in the queue';
                const activeThreads = channelState.threads.filter(thread => !thread.archived);
                const archivedThreads = channelState.threads.filter(thread => thread.archived);
                const ids = new Set(activeThreads.map(thread => thread.id));
                for (const [id, tab] of threadTabs) {
                    if (!ids.has(id)) { tab.parentElement.remove(); threadTabs.delete(id); }
                }
                archiveMenu.hidden = !archivedThreads.length;
                archiveCount.textContent = archivedThreads.length;
                archiveList.replaceChildren(...archivedThreads.map(thread => {
                    const row = node('div', 'chat-archive-row');
                    const name = node('span', 'chat-archive-name', thread.title);
                    name.title = thread.title;
                    const restore = button('Restore', () => { archiveMenu.open = false; setArchived(thread.id, false); }, 'btn btn-sm');
                    restore.setAttribute('aria-label', `Restore chat ${thread.title}`);
                    row.append(name, restore);
                    return row;
                }));
                let revealSelection = false;
                activeThreads.forEach((thread, index) => {
                    let tab = threadTabs.get(thread.id);
                    if (!tab) {
                        const wrap = node('div', 'chat-tab-wrap');
                        const x = button('×', () => setArchived(thread.id, true), 'chat-tab-x');
                        x.setAttribute('aria-label', `Archive chat ${thread.title}`);
                        x.title = 'Archive chat';
                        tab = button('', () => choose(thread.id), 'chat-tab');
                        tab.id = `agentChatTab-${thread.id}`;
                        tab.setAttribute('role', 'tab');
                        tab.setAttribute('aria-controls', panel.id);
                        tab.title = 'Private agent chat';
                        wrap.append(tab, x);
                        threadTabs.set(thread.id, tab);
                        if (thread.id === selected) revealSelection = true;
                    }
                    const label = thread.closed ? `${thread.title} (closed)` : thread.title;
                    const indicator = threadIndicator(thread);
                    const [name] = INDICATORS[indicator] || [''];
                    if (tab.dataset.label !== label || (tab.dataset.indicator || '') !== indicator) {
                        tab.dataset.label = label; tab.dataset.indicator = indicator;
                        tab.replaceChildren();
                        if (indicator) {
                            const dot = node('span', `tab-indicator ${indicator}`, { error: '!', waiting: '?', done: '✓' }[indicator] || '');
                            dot.setAttribute('aria-hidden', 'true');
                            tab.append(dot);
                        }
                        tab.append(label);
                        if (name) tab.setAttribute('aria-description', name); else tab.removeAttribute('aria-description');
                    }
                    const wrap = tab.parentElement;
                    if (tabs.children[index + 1] !== wrap) tabs.insertBefore(wrap, tabs.children[index + 1] || null);
                });
                updateView();
                if (revealSelection) revealActiveTab();
                if (opened && selected && !creating) {
                    const id = selected;
                    const loaded = await loadThread(id);
                    if (!authenticated || requestedAuth !== authVersion) return;
                    if (loaded) {
                        const { data, fresh } = loaded;
                        if (data.thread.channel !== channel.id) throw new Error('This thread belongs to another channel. Choose a thread from this channel.');
                        if (id === selected) renderThread(data, fresh);
                    }
                    if (id === selected) openStream(id);
                } else {
                    closeStream(); threadState = null; if (typeof hubNotify !== 'undefined' && hubNotify.setApprovals) hubNotify.setApprovals(0); stop.hidden = true; close.hidden = true; state.textContent = service; threadControls.hidden = creating || !service;
                    updateSend();
                }
            } catch (e) { if (!disposed) fail(e.message); }
            finally {
                busy = false;
                if (!disposed && (requestedThread !== selected || (authenticated && requestedAuth !== authVersion))) queueMicrotask(refresh);
            }
        }
        const timer = setInterval(refresh, 2000);
        const resize = new ResizeObserver(revealActiveTab);
        resize.observe(tabs);
        disposeCurrent = () => {
            disposed = true; abort.abort(); clearInterval(timer); clearInterval(ticker); closeStream();
            if (typeof hubNotify !== 'undefined' && hubNotify.setApprovals) hubNotify.setApprovals(0); resize.disconnect(); delete main.dataset.agentMode;
        };
        function syncRoute() {
            const route = location.hash.split('/');
            if (disposed || route[0] !== '#chat' || route[1] !== String(channel.id)) return;
            if (route[2] === 'thread' && /^\d+$/.test(route[3] || '')) {
                if (!opened || creating || selected !== Number(route[3])) choose(route[3]);
            } else show(false);
        }
        window.addEventListener('hashchange', syncRoute, { signal: abort.signal });
        window.addEventListener('popstate', syncRoute, { signal: abort.signal });
        syncRoute();
        refresh();
    }
    return { mount, dispose: () => disposeCurrent() };
})();

