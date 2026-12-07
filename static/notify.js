// Attention cues for finished agents: chime, tab title, favicon badge and a desktop notification.
const hubNotify = (() => {
    const BASE_TITLE = document.title;
    const KEY = 'hub-notify-sound';
    const icon = document.querySelector('link[rel="icon"]');
    const baseHref = icon ? icon.href : '';
    const COLORS = { done: '#22c55e', waiting: '#f59e0b', error: '#ef4444' };
    const GLYPHS = { done: '✓', waiting: '?', error: '!' };
    let audio = null, pending = 0, kind = '', flash = null, flashOn = false, approvals = 0, toastTimer = 0;

    const soundOn = () => localStorage.getItem(KEY) !== 'off';
    function unlock() {
        try {
            audio = audio || new (window.AudioContext || window.webkitAudioContext)();
            if (audio.state === 'suspended') audio.resume();
        } catch { audio = null; }
        if ('Notification' in window && Notification.permission === 'default') Notification.requestPermission().catch(() => {});
    }
    for (const type of ['pointerdown', 'keydown']) window.addEventListener(type, unlock, { passive: true });

    function chime(type) {
        if (!soundOn() || !audio || audio.state !== 'running') return;
        const notes = type === 'done' ? [659.25, 880, 1318.5] : [880, 660, 880];
        const start = audio.currentTime + 0.02;
        notes.forEach((freq, i) => {
            const osc = audio.createOscillator(), gain = audio.createGain();
            const at = start + i * 0.16;
            osc.type = 'sine'; osc.frequency.value = freq;
            gain.gain.setValueAtTime(0.0001, at);
            gain.gain.exponentialRampToValueAtTime(0.35, at + 0.02);
            gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.6);
            osc.connect(gain).connect(audio.destination);
            osc.start(at); osc.stop(at + 0.65);
        });
    }

    function setFavicon(type) {
        if (!icon) return;
        if (!type) { icon.href = baseHref; return; }
        const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><image href="${baseHref}" width="64" height="64"/>`
            + `<circle cx="46" cy="18" r="17" fill="${COLORS[type]}" stroke="#fff" stroke-width="4"/>`
            + `<text x="46" y="25" font-size="22" font-weight="700" font-family="sans-serif" text-anchor="middle" fill="#fff">${GLYPHS[type]}</text></svg>`;
        icon.href = 'data:image/svg+xml,' + encodeURIComponent(svg);
    }

    function render() {
        if (flash) { clearInterval(flash); flash = null; }
        const total = pending + approvals;
        const shown = approvals ? 'waiting' : kind;
        if (!total) { document.title = BASE_TITLE; setFavicon(''); return; }
        setFavicon(shown);
        const marked = `(${total}) ${GLYPHS[shown] || '●'} ${BASE_TITLE}`;
        document.title = marked;
        if (document.hidden) {
            flash = setInterval(() => {
                flashOn = !flashOn;
                document.title = flashOn ? `🔔 ${approvals ? 'Agent needs your approval' : 'Agent finished'} · ${BASE_TITLE}` : marked;
            }, 1200);
        }
    }

    // Count and kind of chats needing attention, mirrored onto the tab.
    function setAttention(count, topKind) {
        if (pending === count && kind === (topKind || '')) return;
        pending = count; kind = topKind || ''; render();
    }

    function announce(type, message, onClick) {
        chime(type);
        if (document.hidden && 'Notification' in window && Notification.permission === 'granted') {
            try {
                const note = new Notification(message, { body: 'Project Hub', icon: baseHref, tag: 'hub-agent', renotify: true });
                note.onclick = () => { window.focus(); if (onClick) onClick(); note.close(); };
            } catch { /* some browsers only allow service-worker notifications */ }
        }
    }

    // Pending approvals in the open agent thread; merged into the tab badge until answered.
    function setApprovals(count) {
        const next = Math.max(0, Number(count) || 0);
        if (approvals === next) return;
        approvals = next; render();
    }

    // Shared workspace toast; text is set with textContent only.
    function toast(message, { kind: toastKind = '', action = null, label = 'Open', timeout = 8000 } = {}) {
        const box = document.getElementById('workspaceToast');
        if (!box) return;
        const text = document.createElement('span');
        text.textContent = message;
        box.replaceChildren(text);
        if (toastKind) box.dataset.kind = toastKind; else delete box.dataset.kind;
        if (action) {
            const go = document.createElement('button');
            go.type = 'button'; go.className = 'toast-action'; go.textContent = label;
            go.addEventListener('click', () => { box.hidden = true; action(); });
            box.append(go);
        }
        const dismiss = document.createElement('button');
        dismiss.type = 'button'; dismiss.className = 'icon-btn'; dismiss.textContent = '×';
        dismiss.setAttribute('aria-label', 'Dismiss notification');
        dismiss.addEventListener('click', () => { box.hidden = true; });
        box.append(dismiss);
        box.hidden = false;
        clearTimeout(toastTimer);
        if (timeout) toastTimer = setTimeout(() => { if (box.contains(text)) box.hidden = true; }, timeout);
    }

    document.addEventListener('visibilitychange', render);
    return { announce, setAttention, setApprovals, toast, unlock, setSound: on => localStorage.setItem(KEY, on ? 'on' : 'off'), soundOn };
})();
