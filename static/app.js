const hubMotion = (() => {
    const root = document.documentElement;
    const reduced = matchMedia('(prefers-reduced-motion: reduce)');
    const running = new WeakMap();
    const active = new Set();
    const easing = 'cubic-bezier(.23, 1, .32, 1)';
    root.dataset.input = 'pointer';
    document.addEventListener('pointerdown', () => { root.dataset.input = 'pointer'; }, { capture: true, passive: true });
    function stopMotion() {
        active.forEach(animation => animation.cancel());
        active.clear();
    }
    document.addEventListener('keydown', () => {
        root.dataset.input = 'keyboard';
        stopMotion();
    }, true);
    reduced.addEventListener('change', () => { if (reduced.matches) stopMotion(); });

    function animate(node, frames, options = {}) {
        if (!node?.getClientRects().length || reduced.matches || root.dataset.input === 'keyboard') return;
        running.get(node)?.cancel();
        const animation = node.animate(frames, { duration: 220, easing, ...options });
        running.set(node, animation);
        active.add(animation);
        animation.finished.then(() => active.delete(animation), () => active.delete(animation));
    }

    document.addEventListener('DOMContentLoaded', () => {
        const nav = document.querySelector('.navigation');
        const indicator = document.createElement('span');
        indicator.className = 'nav-highlight';
        indicator.setAttribute('aria-hidden', 'true');
        nav.prepend(indicator);
        let positioned = false;
        let last = '';
        let previousView = root.dataset.view;
        function position() {
            const target = nav.querySelector('[aria-current="page"]');
            if (!target) return;
            const { offsetLeft: x, offsetTop: y, offsetWidth: width, offsetHeight: height } = target;
            const next = [x, y, width, height].join(':');
            if (next === last) return;
            const from = indicator.getBoundingClientRect();
            const bounds = nav.getBoundingClientRect();
            const [lastX, , lastWidth] = last.split(':').map(Number);
            running.get(indicator)?.cancel();
            Object.assign(indicator.style, { width: `${width}px`, height: `${height}px`, transform: `translate(${x}px, ${y}px)` });
            // A condensing topbar only changes height; follow it directly rather than restarting motion.
            if (positioned && (x !== lastX || width !== lastWidth)) animate(indicator, [
                { transform: `translate(${from.left - bounds.left}px, ${from.top - bounds.top}px) scale(${from.width / width}, ${from.height / height})` },
                { transform: `translate(${x}px, ${y}px) scale(1)` },
            ]);
            positioned = true; last = next;
        }
        new ResizeObserver(position).observe(nav);
        new MutationObserver(() => {
            position();
            if (previousView !== root.dataset.view && root.dataset.view === 'projects') {
                reveal(document.getElementById('tab-projects'));
            }
            previousView = root.dataset.view;
        }).observe(root, { attributes: true, attributeFilter: ['data-view'] });
        position();
        reveal(document.querySelector('.hero'));
    });

    function reveal(node, delay = 0) {
        animate(node, [{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'translateY(0)' }],
            { duration: 240, delay, fill: 'backwards' });
    }
    return { reveal, complete: node => animate(node, [
        { transform: 'scale(1)' }, { transform: 'scale(.84)', offset: .35 }, { transform: 'scale(1)' },
    ], { duration: 200 }) };
})();

const urls = {
    'disaster-explorer': `http://${location.hostname}:8796/`,
    georefer: `http://${location.hostname}:8016/`,
    'prior-art': '/prior-art/',
    'color-pursuit': '/color-pursuit/',
    'research-radar': `http://${location.hostname}:8776/`,
    aerial: `http://${location.hostname}:8011/aerial`,
    'video-agents': `http://${location.hostname}:8000/`,
    sample4geo: `http://${location.hostname}:8025/`,
    crossview: `http://${location.hostname}:8012/`,
    orthotrack: `http://${location.hostname}:8011/orthotrack`,
    pointmatching: `http://${location.hostname}:8013/`,
    'roma-v2': `http://${location.hostname}:8014/`,
    'temporal-survival': 'http://127.0.0.1:8036/',
    'pointing-atlas': `http://${location.hostname}:8015/`,
    'describe-atlas': `http://${location.hostname}:8037/`,
};
const hostUrl = url => (url ? url.replace('//127.0.0.1:', `//${location.hostname}:`) : url);
const labels = { ready: 'Running', stopped: 'On demand', starting: 'Starting', error: 'Needs attention', unavailable: 'Unavailable' };
const icons = {
    'disaster-explorer': ['m2 8 10-5 10 5-10 5Z', 'm2 12 10 5 10-5', 'm2 16 10 5 10-5'],
    georefer: ['M3 4h7v16H3Z', 'M14 4h7v16h-7Z', 'circle:6.5,9,1.5', 'circle:17.5,15,1.5', 'M8 10l8 4'],
    'color-pursuit': ['M12 3a9 9 0 1 0 0 18c1.5 0 2-1 2-2s-.7-1.6-.7-2.6c0-1 .8-1.7 1.8-1.7H17a4 4 0 0 0 4-4c0-4-4-7.7-9-7.7Z', 'circle:7.5,11,1', 'circle:10,7,1', 'circle:15,7,1'],
    'prior-art': ['M11 21H5V3h9l5 5v3M14 3v5h5', 'M8 12h3M8 16h2', 'M19 19l3 3', 'circle:16,16,4'],
    'research-radar': ['circle:12,12,9', 'circle:12,12,5', 'M12 12l7-7'],
    aerial: ['circle:12,12,8', 'circle:12,12,3', 'M12 1v4M12 19v4M1 12h4M19 12h4'],
    'video-agents': ['M15 5H3v14h12Z', 'm15 9 6-4v14l-6-4Z', 'm7 9 4 3-4 3Z'],
    sample4geo: ['m3 5 6-2 6 2 6-2v16l-6 2-6-2-6 2Z', 'M9 3v16M15 5v16', 'M3 12l6-3 6 5 6-4'],
    pointmatching: ['circle:6,7,2.5', 'circle:18,17,2.5', 'M8 8l8 8', 'M4 17h4M16 7h4'],
    'roma-v2': ['M3 4h7v16H3Z', 'M14 4h7v16h-7Z', 'M7 9l10 6', 'circle:7,9,1', 'circle:17,15,1'],
    'temporal-survival': ['M3 4v16h18', 'M4 6h5v4h5v4h5v3h2'],
    'pointing-atlas': ['M3 4h7v16H3Z', 'M14 4h7v16h-7Z', 'circle:7,10,2', 'M7 10l10 5', 'M15 13h4v4h-4Z'],
    'describe-atlas': ['M3 3h18v13H8l-5 5Z', 'circle:9,9.5,2.5', 'M13 8h5M13 11h4'],
    crossview: ['M2 4h8v16H2Z', 'M14 4h8v16h-8Z', 'm6 11 2-3 2 3', 'm16 13 2 3 2-3'],
    orthotrack: ['M3 18l5-6 5 3 8-11', 'circle:8,12,2', 'circle:13,15,2', 'M17 4h4v4'],
};
const pending = new Map();
const errors = new Map();
const manualLinks = new Set();
const cards = new Map();
let projects = [];
let connected = false;
let fetching = false;
let pollTimer;

function element(tag, className, text) {
    const node = document.createElement(tag);
    node.className = className;
    if (text) node.textContent = text;
    return node;
}

function projectIcon(id) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    for (const [name, value] of Object.entries({ viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': '1.6', 'aria-hidden': 'true' })) {
        svg.setAttribute(name, value);
    }
    for (const shape of icons[id] || []) {
        const circle = shape.startsWith('circle:');
        const child = document.createElementNS(svg.namespaceURI, circle ? 'circle' : 'path');
        if (circle) {
            const [cx, cy, r] = shape.slice(7).split(',');
            for (const [name, value] of Object.entries({ cx, cy, r })) child.setAttribute(name, value);
        } else child.setAttribute('d', shape);
        svg.append(child);
    }
    return svg;
}

function schedulePoll() {
    clearTimeout(pollTimer);
    const starting = pending.size || projects.some(project => project.state === 'starting');
    pollTimer = setTimeout(fetchProjects, starting ? 2000 : 8000);
}

async function request(path, options = {}) {
    const response = await fetch(path, { ...options, signal: AbortSignal.timeout(10000) });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
    return data;
}

async function fetchProjects() {
    if (fetching) return;
    fetching = true;
    try {
        const data = await request('/api/projects');
        if (!Array.isArray(data.projects)) throw new Error('Invalid project response');
        projects = data.projects.filter(project => Object.hasOwn(urls, project.id));
        connected = true;
        for (const project of projects) {
            const launch = pending.get(project.id);
            if (!launch || launch.phase !== 'starting') continue;
            if (project.state === 'ready') complete(project.id, project.url);
            else if (['error', 'unavailable', 'stopped'].includes(project.state)) {
                fail(project.id, project.message || 'Startup stopped. Please retry.');
            } else {
                launch.message = project.message || 'Getting things ready...';
                waitingMessage(launch.tab, launch.message);
            }
        }
    } catch (error) {
        connected = false;
        for (const launch of pending.values()) {
            waitingMessage(launch.tab, 'Connection interrupted. Reconnecting automatically...');
        }
    } finally {
        fetching = false;
        render();
        schedulePoll();
    }
}

const profiles = {
    'color-pursuit': { color: '#e0527a', kicker: 'Perception · Art', goal: 'Understand where an artist lets an outline dissolve, and why it still reads.', tags: ['Lost edges', 'Study protocol', 'Gallery'] },
    'prior-art': { color: '#9266ce', kicker: 'Literature', goal: 'Map what is already known about fine and coarse geo-localization before building.', tags: ['Slideshows', 'Survey', 'Benchmarks'] },
    'disaster-explorer': { color: '#e2693a', kicker: 'Dataset', goal: 'Read damage in post-disaster imagery against historical reference geometry.', tags: ['Before / after', 'Annotations', 'Geometry'] },
    georefer: { color: '#2e9bd6', kicker: 'Experiment', goal: 'Test whether language alone can locate the same physical point across views.', tags: ['Language', 'Cross-view', '4 conditions'] },
    'research-radar': { color: '#2c8798', kicker: 'Discovery', goal: 'Turn sources into falsifiable research opportunities, then try to break them.', tags: ['Evidence', 'Adversarial audit', 'Falsification'] },
    aerial: { color: '#3977d8', kicker: 'Workbench', goal: 'Compare drone and aerial datasets and diagnose coarse localization.', tags: ['Datasets', 'Diagnostics', 'Drone'] },
    'video-agents': { color: '#c75a83', kicker: 'Agents', goal: 'Search long video for evidence with cooperating visual agents.', tags: ['Visual search', 'Evidence', 'Agents'] },
    sample4geo: { color: '#248b7f', kicker: 'Retrieval', goal: 'Match drone views to satellite tiles and inspect what the embeddings encode.', tags: ['Drone → satellite', 'Embeddings', 'Benchmarks'] },
    pointmatching: { color: '#7a5ce0', kicker: 'Correspondence', goal: 'Match points across image pairs with real models and judge the evidence.', tags: ['Real inference', 'Inliers', 'Evidence'] },
    'roma-v2': { color: '#d9822f', kicker: 'Failure atlas', goal: 'Find where dense matching breaks on historical imagery, and why.', tags: ['Dense warps', 'Uncertainty', 'Failures'] },
    'temporal-survival': { color: '#b79a2a', kicker: 'Study', goal: 'Measure which image features survive decades of change.', tags: ['Time series', 'Landmarks', 'Survival'] },
    'pointing-atlas': { color: '#2fa58a', kicker: 'Grounding', goal: 'Inspect how GAGeo grounds objects, and where its geometry fails.', tags: ['Grounding', 'Camera geometry', 'Failures'] },
    'describe-atlas': { color: '#b457d6', kicker: 'Language × Vision', goal: 'Ask how much spatial information survives when a region becomes a description.', tags: ['DAM-3B', 'vs DINOv2', 'Language atlas'] },
    crossview: { color: '#b17436', kicker: 'Explorer', goal: 'Search full reference maps from UAV views and audit the matches.', tags: ['UAV', 'Reference maps', 'Landmarks'] },
    orthotrack: { color: '#4a67e7', kicker: 'Tracking', goal: 'Track a drone against orthophotos and compare historical experiments.', tags: ['Tracking', 'Orthophoto', 'Evaluation'] },
};

function makeCard(project) {
    const profile = profiles[project.id] || { color: '#4a67e7', kicker: 'Project', goal: '', tags: [] };
    const card = element('article', 'card');
    card.dataset.projectId = project.id;
    card.style.setProperty('--project-color', profile.color);
    const banner = element('div', 'card-banner');
    const art = document.createElement('img');
    art.src = profiles[project.id] ? `/banners/${project.id}.svg` : '/banners/default.svg';
    art.alt = '';
    // Servers started before the /banners route existed still serve the same files from log-assets.
    art.addEventListener('error', () => {
        const fallback = art.src.replace('/banners/', '/log-assets/project-banners/');
        if (art.src !== fallback) art.src = fallback;
    }, { once: true });
    art.decoding = 'async';
    const icon = element('div', `card-icon ${project.id}`);
    icon.append(projectIcon(project.id));
    icon.setAttribute('aria-hidden', 'true');
    const badge = element('div', 'card-state');
    const badgeText = element('span', '');
    badge.append(element('span', 'state-dot'), badgeText);
    const frame = element('span', 'card-art');
    frame.append(art);
    banner.append(frame, element('span', 'card-kicker', profile.kicker), badge, icon);
    const body = element('div', 'card-body');
    const header = element('div', 'card-header');
    const title = element('h3', '');
    header.append(title);
    const description = element('p', 'card-description');
    body.append(header, description);
    if (profile.goal) {
        const goal = element('p', 'card-goal');
        goal.append(element('strong', '', 'Goal '), profile.goal);
        body.append(goal);
    }
    if (profile.tags.length) {
        const tags = element('ul', 'card-tags');
        for (const tag of profile.tags) tags.append(element('li', '', tag));
        body.append(tags);
    }
    const message = element('p', 'card-message');
    message.setAttribute('aria-live', 'polite');
    const actions = element('div', 'card-actions');
    const button = element('button', 'btn btn-primary');
    button.type = 'button';
    button.addEventListener('click', () => launchProject(project.id));
    const link = element('a', 'btn btn-secondary', 'Open in new tab');
    link.href = urls[project.id];
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    actions.append(button, link);
    if (project.id === 'roma-v2' && ['127.0.0.1', 'localhost', '[::1]'].includes(location.hostname)) {
        const study = element('a', 'btn btn-secondary', 'Temporal landmark study');
        study.href = urls['temporal-survival'];
        study.target = '_blank';
        study.rel = 'noopener noreferrer';
        actions.append(study);
    }
    if (['roma-v2', 'temporal-survival'].includes(project.id) && ['127.0.0.1', 'localhost', '[::1]'].includes(location.hostname)) {
        const story = element('a', 'btn btn-secondary', 'Time Witness · visual field guide');
        story.href = `${urls['temporal-survival']}time-witness/`;
        story.target = '_blank';
        story.rel = 'noopener noreferrer';
        actions.append(story);
    }
    body.append(message, actions);
    card.append(banner, body);
    if (project.id === 'pointing-atlas') {
        const sections = element('nav', 'card-actions');
        sections.setAttribute('aria-label', 'Pointing Atlas workspaces');
        sections.style.flexWrap = 'wrap';
        for (const [view, label] of [
            ['explore', 'Explore'], ['pipeline', 'Pipeline'], ['attention', 'Attention & Features'],
            ['geometry', 'Geometry & Camera'], ['evaluations', 'Evaluations'], ['failures', 'Failure Atlas'],
        ]) {
            const section = element('a', 'btn btn-secondary', label);
            section.href = `${urls[project.id]}#${view}`;
            section.target = '_blank';
            section.rel = 'noopener noreferrer';
            sections.append(section);
        }
        body.append(sections);
    }
    if (project.id === 'describe-atlas') {
        const sections = element('nav', 'card-actions');
        sections.setAttribute('aria-label', 'Describe Anything Atlas workspaces');
        sections.style.flexWrap = 'wrap';
        for (const [view, label] of [
            ['describe', 'Describe'], ['represent', 'Representations'], ['versus', 'DAM vs DINO'],
            ['language', 'Language Atlas'], ['method', 'Method & Data'],
        ]) {
            const section = element('a', 'btn btn-secondary', label);
            section.href = `${urls[project.id]}#ws=${view}`;
            section.target = '_blank';
            section.rel = 'noopener noreferrer';
            sections.append(section);
        }
        body.append(sections);
    }
    document.getElementById('projectsGrid').append(card);
    hubMotion.reveal(card, Math.min(cards.size * 40, 160));
    const nodes = { card, title, description, badge, badgeText, message, button, link };
    cards.set(project.id, nodes);
    return nodes;
}

function render() {
    const status = document.getElementById('connectionStatus');
    status.querySelector('.status-dot').className = `status-dot ${connected ? 'connected' : 'disconnected'}`;
    const statusText = status.querySelector('.status-text');
    const connectionLabel = connected ? 'Connected' : 'Reconnecting…';
    if (statusText.textContent !== connectionLabel) statusText.textContent = connectionLabel;
    document.getElementById('errorBanner').style.display = connected ? 'none' : 'flex';
    document.getElementById('errorMessage').textContent =
        'The dashboard connection was interrupted. Retrying automatically.';
    if (projects.length) {
        document.querySelectorAll('.skeleton').forEach(node => node.remove());
    }
    const summary = document.getElementById('projectSummary');
    const summaryText = connected
        ? `${projects.length} projects · ${projects.filter(project => project.state === 'ready').length} ready to open`
        : 'Reconnecting to your projects…';
    if (summary && summary.textContent !== summaryText) summary.textContent = summaryText;
    for (const project of projects) {
        const nodes = cards.get(project.id) || makeCard(project);
        const launching = pending.has(project.id);
        const failed = errors.get(project.id);
        const effective = launching ? 'starting' : failed ? 'error' : project.state;
        nodes.card.dataset.state = effective;
        nodes.card.classList.toggle('disabled', effective === 'unavailable');
        nodes.card.classList.toggle('launching', launching);
        nodes.title.textContent = project.name;
        nodes.description.textContent = project.description;
        nodes.badge.className = `card-state ${effective}`;
        nodes.badgeText.textContent = labels[effective] || 'Unknown';
        const message = failed || (launching ? pending.get(project.id).message :
            ['starting', 'error', 'unavailable'].includes(effective) ? project.message : '') || '';
        if (nodes.message.textContent !== message) nodes.message.textContent = message;
        nodes.message.hidden = !message;
        nodes.message.className = `card-message ${effective === 'error' ? 'error-msg' : ''}`;
        nodes.button.disabled = !connected || ['starting', 'unavailable'].includes(effective);
        nodes.button.textContent = {
            ready: 'Open', stopped: 'Start', starting: 'Starting…',
            error: 'Retry', unavailable: 'Not available',
        }[effective] || 'Not available';
        nodes.button.setAttribute('aria-label', `${nodes.button.textContent} ${project.name}${effective === 'ready' ? ' in a new tab' : ''}`);
        nodes.button.setAttribute('aria-busy', String(effective === 'starting'));
        nodes.link.setAttribute('aria-label', `Open ${project.name} in a new tab`);
        nodes.link.hidden = !connected || effective !== 'ready' || !manualLinks.has(project.id);
    }
    document.dispatchEvent(new Event('projects:rendered'));
}

function waitingMessage(tab, message) {
    if (!tab || tab.closed) return;
    try {
        const doc = tab.document;
        doc.title = 'Preparing your workspace';
        let text = doc.getElementById('launch-status');
        if (!text) {
            doc.documentElement.style.colorScheme = 'light dark';
            doc.body.style.cssText = 'margin:0;background:Canvas;color:CanvasText;font:16px system-ui;padding:10vh 10vw;line-height:1.6';
            const heading = doc.createElement('h1');
            heading.textContent = 'Opening your workspace';
            text = doc.createElement('p');
            text.id = 'launch-status';
            text.setAttribute('role', 'status');
            const hint = doc.createElement('p');
            hint.textContent = 'You can return to Project Hub while this finishes. No terminal needed.';
            doc.body.replaceChildren(heading, text, hint);
        }
        text.textContent = message;
    } catch {
        // A user may have navigated the waiting tab elsewhere.
    }
}

function complete(id, url) {
    const launch = pending.get(id);
    if (url !== urls[id]) url = hostUrl(url);
    if (url !== urls[id]) {
        fail(id, 'The project returned an unexpected address. Please retry.');
        return;
    }
    if (launch?.tab && !launch.tab.closed) {
        try {
            launch.tab.location.href = url;
        } catch {
            manualLinks.add(id);
        }
    } else {
        manualLinks.add(id);
    }
    pending.delete(id);
    errors.delete(id);
}

function fail(id, message) {
    const launch = pending.get(id);
    waitingMessage(launch?.tab, `${message} Return to Project Hub to retry.`);
    pending.delete(id);
    errors.set(id, message);
}

async function launchProject(id) {
    if (!connected || pending.has(id)) return;
    const project = projects.find(item => item.id === id);
    if (!project || project.state === 'unavailable') return;
    const tab = window.open('', '_blank');
    if (tab) tab.opener = null;
    errors.delete(id);
    manualLinks.delete(id);
    const launch = { tab, phase: 'request', message: 'Preparing your workspace...' };
    pending.set(id, launch);
    waitingMessage(tab, launch.message);
    render();
    try {
        const data = await request(`/api/projects/${id}/launch`, { method: 'POST' });
        if (data.state === 'ready') {
            project.state = 'ready';
            project.url = data.url;
            complete(id, project.url);
        } else if (data.state === 'starting') {
            launch.phase = 'starting';
            launch.message = data.message || 'Starting. Your workspace will open automatically.';
            project.state = 'starting';
            waitingMessage(tab, launch.message);
        } else {
            throw new Error('Unexpected startup response. Please retry.');
        }
    } catch (error) {
        fail(id, error.message);
    }
    render();
    schedulePoll();
}

document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('errorRetry').addEventListener('click', fetchProjects);
    document.querySelector('.skip-link').addEventListener('click', event => {
        event.preventDefault();
        const main = document.querySelector('main:not([hidden])');
        main?.focus();
    });
    fetchProjects();
});
