// App chrome that steps aside for content: the topbar condenses while reading and the
// workspace sidebar collapses to an icon rail, both restoring the moment they are needed.
const hubChrome = (() => {
    'use strict';
    const root = document.documentElement;
    const mobile = matchMedia('(max-width: 700px)');
    const narrow = matchMedia('(min-width: 701px) and (max-width: 1100px)');
    const finePointer = matchMedia('(hover: hover) and (pointer: fine)');

    // Topbar: condense on user-driven scroll down, restore on scroll up, at the top,
    // when the pointer reaches the top edge, or when keyboard focus enters it.
    const OFFSET = 48, TOLERANCE_DOWN = 10, TOLERANCE_UP = 24, INTENT_MS = 350, SETTLE_MS = 450;
    const positions = new WeakMap();
    let travel = 0, intentAt = 0, changedAt = -Infinity, pointerHeld = false;

    function setCompact(on) {
        const next = on ? 'compact' : 'full';
        if (root.dataset.chrome !== next) { root.dataset.chrome = next; changedAt = performance.now(); }
        travel = 0;
    }
    function ignored(node) {
        return !(node instanceof Element) || node.closest('.ws-side, dialog, .emoji-pop, .header, .side-menu');
    }
    function onScroll(event) {
        const node = event.target === document ? document.scrollingElement : event.target;
        if (ignored(node)) return;
        const top = node.scrollTop, last = positions.get(node);
        positions.set(node, top);
        if (last === undefined || top === last) return;
        // Programmatic scrolls (new chat messages, restored positions) never move the chrome.
        if (!pointerHeld && performance.now() - intentAt > INTENT_MS) return;
        // Collapsing bars resize the scrollers they sit above; that reflow is not the user scrolling.
        if (performance.now() - changedAt < SETTLE_MS) return;
        // Conversations rest at their newest message, so reading means scrolling up: mirror the rule.
        const anchoredEnd = node.matches('.chat-log, .agent-log');
        const fromRest = anchoredEnd ? node.scrollHeight - node.clientHeight - top : top;
        if (fromRest <= OFFSET) { setCompact(false); return; }
        const delta = anchoredEnd ? last - top : top - last;
        travel = Math.sign(delta) === Math.sign(travel) ? travel + delta : delta;
        if (travel > TOLERANCE_DOWN) setCompact(true);
        else if (travel < -TOLERANCE_UP) setCompact(false);
    }
    const intent = () => { intentAt = performance.now(); };

    // Chat bars on pointer devices: the channel header and thread settings rest folded under
    // the tab row and unfold while the pointer is over the bars (or focus/menus are inside).
    const BARS = '#wsMain > .pane-head, #wsMain .chat-modes, #wsMain .agent-sessionbar';
    const PEEK_IN_MS = 90, PEEK_OUT_MS = 380;
    let peekTimer = 0, hovering = false, keyboardDriven = false;
    function barsBusy() {
        const busy = document.querySelector('.emoji-pop:not([hidden])');
        // A field being edited or keyboard navigation holds the sheet open; a clicked button does not.
        const focused = document.activeElement;
        if (busy) return true;
        if (!focused?.closest?.(BARS)) return false;
        return focused.matches('input:not([type="checkbox"], [type="radio"], [type="button"]), textarea, [contenteditable]')
            || keyboardDriven;
    }
    // The sheet floats below the tab row, its settings half below the header half.
    function measureBars() {
        const main = document.getElementById('wsMain');
        const modes = main?.querySelector(':scope > .chat-modes'), head = main?.querySelector(':scope > .pane-head');
        if (!modes || !head) return;
        main.style.setProperty('--chat-modes-b', `${modes.offsetTop + modes.offsetHeight}px`);
        main.style.setProperty('--chat-head-h', `${head.offsetHeight}px`);
    }
    function setPeek(on) {
        clearTimeout(peekTimer);
        if (on) measureBars();
        peekTimer = setTimeout(() => {
            const next = on || barsBusy() ? 'peek' : 'rest';
            if (root.dataset.chatBars === next) return;
            root.dataset.chatBars = next;
            // Menus fold away with the sheet that holds them.
            if (next === 'rest') document.querySelectorAll('#wsMain > .pane-head details[open]').forEach(menu => { menu.open = false; });
        }, on ? PEEK_IN_MS : PEEK_OUT_MS);
    }
    function onPointerMove(event) {
        keyboardDriven = false;
        if (!finePointer.matches || root.dataset.view !== 'chat') return;
        const over = Boolean(event.target.closest?.(`${BARS}, .emoji-pop`));
        if (over !== hovering) { hovering = over; setPeek(over); }
    }
    const scrollKeys = new Set(['ArrowDown', 'ArrowUp', 'PageDown', 'PageUp', 'Home', 'End', ' ']);

    // Sidebar: expanded or rail on wide windows (the user's choice persists); on narrow
    // windows it rests as a rail and opens as a floating panel that dismisses itself.
    const KEY = 'hub:sidebar';
    let preference = 'expanded', overlay = false;
    try { preference = localStorage.getItem(KEY) === 'rail' ? 'rail' : 'expanded'; } catch { /* storage unavailable */ }
    const $ = id => document.getElementById(id);

    function sidebarState() {
        if (mobile.matches) return 'expanded';
        if (narrow.matches) return overlay ? 'overlay' : 'rail';
        return preference;
    }
    function applySidebar() {
        const ws = $('tab-workspace'), toggle = $('sideToggle');
        if (!ws || !toggle) return;
        if (!narrow.matches) overlay = false;
        const state = sidebarState(), open = state !== 'rail';
        ws.dataset.sidebar = state;
        toggle.setAttribute('aria-expanded', String(open));
        const label = open ? 'Collapse sidebar' : 'Expand sidebar';
        toggle.setAttribute('aria-label', label);
        toggle.title = `${label} (${/Mac|iP/.test(navigator.platform) ? '⌘' : 'Ctrl+'}B)`;
    }
    function toggleSidebar() {
        if (mobile.matches) return;
        if (narrow.matches) overlay = !overlay;
        else {
            preference = preference === 'rail' ? 'expanded' : 'rail';
            try { localStorage.setItem(KEY, preference); } catch { /* keep the in-memory choice */ }
        }
        applySidebar();
    }
    function closeOverlay() { if (overlay) { overlay = false; applySidebar(); } }
    function workspaceVisible() { const ws = $('tab-workspace'); return ws && !ws.hidden; }

    document.addEventListener('DOMContentLoaded', () => {
        root.dataset.chrome = 'full';
        document.addEventListener('scroll', onScroll, { capture: true, passive: true });
        document.addEventListener('wheel', intent, { capture: true, passive: true });
        document.addEventListener('touchmove', intent, { capture: true, passive: true });
        document.addEventListener('pointerdown', () => { pointerHeld = true; intent(); }, { capture: true, passive: true });
        document.addEventListener('pointerup', () => { pointerHeld = false; intent(); }, { capture: true, passive: true });
        document.addEventListener('pointercancel', () => { pointerHeld = false; }, { capture: true, passive: true });
        document.addEventListener('keydown', event => { if (scrollKeys.has(event.key)) intent(); }, { capture: true });
        document.addEventListener('mousemove', event => {
            if (finePointer.matches && event.clientY < 14 && root.dataset.chrome === 'compact') setCompact(false);
        }, { passive: true });
        document.querySelector('.header')?.addEventListener('focusin', () => setCompact(false));
        root.dataset.chatBars = 'rest';
        document.addEventListener('pointermove', onPointerMove, { passive: true });
        document.addEventListener('keydown', () => { keyboardDriven = true; }, { capture: true });
        document.addEventListener('focusin', () => { if (barsBusy()) setPeek(true); });
        addEventListener('resize', measureBars, { passive: true });
        document.addEventListener('focusout', () => { if (!hovering) setPeek(false); });
        document.documentElement.addEventListener('pointerleave', () => { hovering = false; setPeek(false); });
        new MutationObserver(() => setCompact(false)).observe(root, { attributes: true, attributeFilter: ['data-view'] });

        $('sideToggle')?.addEventListener('click', toggleSidebar);
        document.addEventListener('keydown', event => {
            if (event.key === 'Escape' && overlay) { closeOverlay(); $('sideToggle')?.focus({ preventScroll: true }); return; }
            if (event.defaultPrevented || event.altKey || event.shiftKey || event.key.toLowerCase() !== 'b'
                || !(event.metaKey || event.ctrlKey) || !workspaceVisible()) return;
            event.preventDefault();
            toggleSidebar();
        });
        document.addEventListener('pointerdown', event => {
            if (overlay && !event.target.closest?.('.ws-side, .side-menu')) closeOverlay();
        }, true);
        // Choosing an item from the floating sidebar is the end of that excursion.
        $('sideList')?.addEventListener('click', event => {
            if (overlay && event.target.closest('.side-item')) closeOverlay();
        });
        for (const query of [mobile, narrow]) query.addEventListener('change', applySidebar);
        applySidebar();
    });

    return { toggleSidebar, closeOverlay, sidebarState };
})();
