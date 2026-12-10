// Projects page layout: drag to reorder, archive to a collapsible shelf, undo, keyboard reorder.
// Drag and drop is SortableJS (MIT); the restore burst is canvas-confetti (ISC). Both are vendored.
// The layout is a personal preference, kept in this browser's localStorage.
(() => {
    const KEY = 'hub:projects-layout';
    const grid = document.getElementById('projectsGrid');
    const shelf = document.getElementById('archiveShelf');
    const shelfGrid = document.getElementById('archivedGrid');
    const toggle = document.getElementById('archiveToggle');
    const count = document.getElementById('archiveCount');
    const dock = document.getElementById('archiveDock');
    const toastBox = document.getElementById('layoutToast');
    if (!grid || !shelf || !shelfGrid) return;

    const reduced = matchMedia('(prefers-reduced-motion: reduce)');
    const EASE = 'cubic-bezier(.23, 1, .32, 1)';
    let layout = { order: [], archived: [], open: false };
    try {
        const saved = JSON.parse(localStorage.getItem(KEY) || '{}');
        layout = {
            order: Array.isArray(saved.order) ? saved.order.map(String) : [],
            archived: Array.isArray(saved.archived) ? saved.archived.map(String) : [],
            open: saved.open === true,
        };
    } catch { /* unreadable preference: start from the default order */ }

    const save = () => { try { localStorage.setItem(KEY, JSON.stringify(layout)); } catch { /* keep in memory */ } };
    const cardsIn = list => [...list.querySelectorAll(':scope > .card[data-project-id]')];
    const idOf = card => card.dataset.projectId;
    const nameOf = card => card.querySelector('h3')?.textContent || idOf(card);
    const motionOk = () => !reduced.matches && document.documentElement.dataset.input !== 'keyboard';
    const live = document.createElement('div');
    live.className = 'sr-only'; live.setAttribute('role', 'status');
    shelf.after(live);
    const announce = message => { live.textContent = ''; setTimeout(() => { live.textContent = message; }, 30); };

    function toast(message, label, action) {
        toastBox.replaceChildren();
        const text = document.createElement('span');
        text.textContent = message;
        toastBox.append(text);
        if (action) {
            const undo = document.createElement('button');
            undo.type = 'button'; undo.className = 'toast-action'; undo.textContent = label;
            undo.addEventListener('click', () => { action(); toastBox.classList.remove('show'); });
            toastBox.append(undo);
        }
        toastBox.classList.add('show');
        clearTimeout(toast.timer);
        toast.timer = setTimeout(() => toastBox.classList.remove('show'), 6000);
    }

    // Animate the cards from where they were to where they are now.
    function flip(change) {
        const nodes = [...cardsIn(grid), ...cardsIn(shelfGrid)];
        const before = new Map(nodes.map(node => [node, node.getBoundingClientRect()]));
        change();
        if (!motionOk()) return;
        for (const node of nodes) {
            const from = before.get(node), to = node.getBoundingClientRect();
            const dx = from.left - to.left, dy = from.top - to.top;
            if (!node.isConnected || (!dx && !dy) || !to.width) continue;
            node.animate([{ transform: `translate(${dx}px, ${dy}px)` }, { transform: 'none' }], { duration: 340, easing: EASE });
        }
    }

    function persist() {
        layout.order = [...cardsIn(grid), ...cardsIn(shelfGrid)].map(idOf);
        layout.archived = cardsIn(shelfGrid).map(idOf);
        save();
        refresh();
    }

    function refresh() {
        const archived = cardsIn(shelfGrid).length;
        count.textContent = String(archived);
        shelf.hidden = !archived && !shelf.classList.contains('dragging');
        shelf.classList.toggle('empty', !archived);
        const open = layout.open || shelf.classList.contains('dragging');
        shelf.classList.toggle('open', open);
        toggle.setAttribute('aria-expanded', String(layout.open));
        for (const card of cardsIn(grid)) card.classList.remove('archived');
        for (const card of cardsIn(shelfGrid)) card.classList.add('archived');
        for (const card of [...cardsIn(grid), ...cardsIn(shelfGrid)]) {
            const archive = card.querySelector('.card-archive');
            const isArchived = card.parentElement === shelfGrid;
            if (!archive) continue;
            archive.setAttribute('aria-label', `${isArchived ? 'Restore' : 'Archive'} ${nameOf(card)}`);
            archive.title = isArchived ? 'Restore' : 'Archive';
            archive.dataset.mode = isArchived ? 'restore' : 'archive';
        }
    }

    const ICON = {
        grip: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="9" cy="6" r="1.7"/><circle cx="15" cy="6" r="1.7"/><circle cx="9" cy="12" r="1.7"/><circle cx="15" cy="12" r="1.7"/><circle cx="9" cy="18" r="1.7"/><circle cx="15" cy="18" r="1.7"/></svg>',
        archive: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M3 5h18v4H3zM5 9v10h14V9M10 13h4"/></svg>',
        restore: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5"/></svg>',
    };

    function addTools(card) {
        if (card.querySelector(':scope > .card-tools')) return;
        const tools = document.createElement('div');
        tools.className = 'card-tools';
        const archive = document.createElement('button');
        archive.type = 'button'; archive.className = 'card-tool card-archive';
        archive.innerHTML = ICON.archive + ICON.restore;
        archive.addEventListener('click', () => (card.parentElement === shelfGrid ? restore(card) : archiveCard(card)));
        const grip = document.createElement('button');
        grip.type = 'button'; grip.className = 'card-tool card-grip';
        grip.innerHTML = ICON.grip;
        grip.title = 'Drag to reorder. Keyboard: Alt + arrow keys';
        grip.addEventListener('keydown', event => moveByKey(event, card, grip));
        tools.append(archive, grip);
        card.prepend(tools);
    }

    function moveByKey(event, card, grip) {
        if (!event.altKey || !['ArrowUp', 'ArrowLeft', 'ArrowDown', 'ArrowRight'].includes(event.key)) return;
        event.preventDefault();
        const list = card.parentElement, siblings = cardsIn(list);
        const from = siblings.indexOf(card);
        const to = from + (['ArrowUp', 'ArrowLeft'].includes(event.key) ? -1 : 1);
        if (to < 0 || to >= siblings.length) return;
        flip(() => list.insertBefore(card, to > from ? siblings[to].nextSibling : siblings[to]));
        persist();
        grip.focus({ preventScroll: true });
        announce(`${nameOf(card)} moved to position ${to + 1} of ${siblings.length}.`);
    }

    function archiveCard(card, quiet) {
        const done = () => {
            flip(() => shelfGrid.append(card));
            persist();
            card.querySelector('.card-archive')?.focus({ preventScroll: true });
            if (!quiet) toast(`Archived ${nameOf(card)}.`, 'Undo', () => restore(card, true));
            announce(`${nameOf(card)} archived.`);
        };
        if (!motionOk() || !card.getClientRects().length) return done();
        const out = card.animate([{ transform: 'none', opacity: 1 }, { transform: 'scale(.9) translateY(10px)', opacity: 0 }],
            { duration: 200, easing: EASE, fill: 'forwards' });
        out.finished.then(() => { out.cancel(); done(); }, done);
    }

    function restore(card, quiet) {
        flip(() => grid.append(card));
        persist();
        if (motionOk()) {
            card.animate([{ transform: 'scale(.92)', opacity: .3 }, { transform: 'scale(1.03)', offset: .6 }, { transform: 'none', opacity: 1 }],
                { duration: 420, easing: EASE });
            burst(card);
        }
        if (!quiet) toast(`Restored ${nameOf(card)}.`);
    }

    function burst(card) {
        if (typeof confetti !== 'function') return;
        const box = card.getBoundingClientRect();
        const color = getComputedStyle(card).getPropertyValue('--project-color').trim() || '#4a67e7';
        confetti({
            particleCount: 26, spread: 70, startVelocity: 22, ticks: 90, gravity: 1.1, scalar: .7,
            disableForReducedMotion: true, colors: [color, '#ffffff'],
            origin: { x: (box.left + box.width / 2) / innerWidth, y: (box.top + box.height / 2) / innerHeight },
        });
    }

    function applyLayout() {
        const all = new Map([...cardsIn(grid), ...cardsIn(shelfGrid)].map(card => [idOf(card), card]));
        for (const card of all.values()) addTools(card);
        const rank = id => { const index = layout.order.indexOf(id); return index < 0 ? Infinity : index; };
        const wanted = [...all.keys()].sort((a, b) => rank(a) - rank(b));
        const active = wanted.filter(id => !layout.archived.includes(id)).map(id => all.get(id));
        const shelved = wanted.filter(id => layout.archived.includes(id)).map(id => all.get(id));
        const differs = (list, cards) => {
            const current = cardsIn(list);
            return current.length !== cards.length || current.some((card, index) => card !== cards[index]);
        };
        if (differs(grid, active)) grid.append(...active);
        if (differs(shelfGrid, shelved)) shelfGrid.append(...shelved);
        refresh();
    }

    function setOpen(open) {
        layout.open = open;
        save();
        refresh();
    }
    toggle.addEventListener('click', () => setOpen(!layout.open));

    if (typeof Sortable === 'function') {
        const common = {
            group: 'projects', handle: '.card-grip', draggable: '.card[data-project-id]',
            animation: reduced.matches ? 0 : 280, easing: EASE,
            ghostClass: 'card-ghost', chosenClass: 'card-chosen', dragClass: 'card-drag',
            delay: 140, delayOnTouchOnly: true, touchStartThreshold: 4,
            forceFallback: false, fallbackTolerance: 3, scrollSensitivity: 80,
            onStart: () => { shelf.classList.add('dragging'); document.body.classList.add('dragging-card'); refresh(); },
            onEnd: event => {
                shelf.classList.remove('dragging');
                document.body.classList.remove('dragging-card');
                const card = event.item;
                // The dock only receives the card; it lives on the shelf.
                if (event.to === dock) shelfGrid.append(card);
                persist();
                if (event.from !== event.to) {
                    const archived = event.to !== grid;
                    if (archived) toast(`Archived ${nameOf(card)}.`, 'Undo', () => restore(card, true));
                    else { burst(card); toast(`Restored ${nameOf(card)}.`); }
                }
            },
        };
        Sortable.create(grid, common);
        Sortable.create(shelfGrid, common);
        if (dock) Sortable.create(dock, { group: 'projects', sort: false, animation: 0 });
    }

    // app.js renders and re-renders cards; keep the stored layout applied to whatever it adds.
    document.addEventListener('projects:rendered', applyLayout);
    applyLayout();
})();
