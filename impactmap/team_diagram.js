// Team diagram: draws the elements Python computed (positions included) with Cytoscape.js on a
// pannable, zoomable dark canvas. Nodes show only branch name and issue number; hovering shows
// the details, clicking a card reports it as the "selected" state value, double-clicking opens
// it on GitHub.
const CYTOSCAPE_URL = 'https://cdn.jsdelivr.net/npm/cytoscape@3.30.2/dist/cytoscape.esm.min.mjs';
const MIN_START_ZOOM = 0.85;   // below this the first view starts at the top-left instead of fitting
const DOT_SPACING = 22;

const C = {
    text: '#e6e8ef', muted: '#9aa1b1', node: '#262a35', line: '#4b5163', main: '#5b8def',
    pr: '#5b8def', branch: '#56b6c2', planned: '#a78bfa', unknown: '#7d8495', draft: '#e0af68',
    direct: '#ff6b6b', indirect: '#f0a04b',
};

// Kept across Streamlit reruns (every click reruns the script and redraws the component), so the
// view does not jump back: pan, zoom, and cards the user dragged. One entry per repository.
window.imDiagramMemory ??= {};
let memory = null;

function loadCytoscape() {
    // One download per page, shared by every rerender.
    window.imCytoscape ??= import(CYTOSCAPE_URL).then((m) => m.default);
    return window.imCytoscape;
}

const style = [
    { selector: 'node', style: {
        'label': 'data(label)', 'color': C.text, 'font-size': 12, 'font-weight': 500,
        'font-family': 'ui-sans-serif, system-ui, sans-serif',
        'text-valign': 'center', 'text-halign': 'center', 'border-width': 0 } },
    { selector: 'node.commit', style: {
        'width': 12, 'height': 12, 'background-color': C.line, 'label': '' } },
    { selector: 'node.commit.main', style: { 'width': 14, 'height': 14, 'background-color': C.main } },
    { selector: 'node.commit:active, node.commit.hover', style: {
        'overlay-opacity': 0, 'underlay-color': C.text, 'underlay-opacity': 0.15, 'underlay-padding': 5 } },
    { selector: 'node.more', style: {
        'shape': 'round-rectangle', 'width': 30, 'height': 18, 'background-color': C.node,
        'border-width': 1, 'border-color': C.line, 'color': C.muted, 'font-size': 10 } },
    { selector: 'node.ref', style: {
        'width': 1, 'height': 1, 'background-opacity': 0, 'color': C.muted, 'font-size': 11,
        'text-halign': 'left' } },
    // Cards: pills with the branch name and issue number; the border says what kind of work.
    { selector: 'node.card', style: {
        'shape': 'round-rectangle', 'corner-radius': 16, 'width': 'data(w)', 'height': 32,
        'background-color': C.node, 'border-width': 2, 'border-color': C.pr } },
    { selector: 'node.card.branch', style: { 'border-color': C.branch } },
    { selector: 'node.card.planned', style: { 'border-style': 'dashed', 'border-color': C.planned } },
    { selector: 'node.card.unknown', style: { 'border-style': 'dashed', 'border-color': C.unknown,
        'color': C.muted } },
    { selector: 'node.card.draft', style: { 'border-style': 'dotted', 'border-color': C.draft } },
    // Against my intention: my card glows, colliding cards are red (same files) or amber
    // (they edit files that import mine), and everything else fades back.
    { selector: 'node.card.mine', style: {
        'border-color': C.draft, 'border-width': 3, 'underlay-color': C.draft, 'underlay-opacity': 0.25,
        'underlay-padding': 7, 'underlay-shape': 'round-rectangle', 'font-weight': 700 } },
    { selector: 'node.card.hit.direct', style: { 'border-color': C.direct, 'border-width': 3 } },
    { selector: 'node.card.hit.indirect', style: { 'border-color': C.indirect, 'border-width': 3 } },
    { selector: 'node.card.dim', style: { 'opacity': 0.35 } },
    { selector: 'node.card.hover', style: { 'background-color': '#30354a', 'opacity': 1 } },
    { selector: 'node.card:selected', style: {
        'background-color': '#2f3b5c', 'underlay-color': C.main, 'underlay-opacity': 0.3,
        'underlay-padding': 7, 'underlay-shape': 'round-rectangle' } },
    // Branches drop from their base commit and turn right with a rounded corner.
    { selector: 'edge', style: { 'width': 2, 'line-color': C.line, 'curve-style': 'straight' } },
    { selector: 'edge.main', style: { 'line-color': C.main, 'width': 2.5 } },
    { selector: 'edge.fork', style: {
        'curve-style': 'round-taxi', 'taxi-direction': 'downward', 'taxi-turn': '100%',
        'taxi-radius': 14 } },
    { selector: 'edge.future', style: { 'line-style': 'dashed', 'line-dash-pattern': [6, 5] } },
    { selector: 'edge.attach', style: { 'line-style': 'dotted', 'width': 1.5 } },
    { selector: 'edge.overlap', style: {
        'curve-style': 'unbundled-bezier', 'control-point-distances': 'data(bend)',
        'control-point-weights': 0.5, 'source-endpoint': '50% 0%', 'target-endpoint': '50% 0%',
        'line-color': C.direct, 'width': 2, 'opacity': 0.75 } },
    { selector: 'edge.overlap.indirect', style: { 'line-color': C.indirect, 'line-style': 'dashed' } },
    { selector: 'edge.overlap.hover, edge.overlap.related', style: { 'width': 3, 'opacity': 1, 'z-index': 10 } },
];

// Tip lines are [style, text] pairs from Python; text is set with textContent, never as HTML,
// because titles and paths come from other people's PRs and issues.
function showTip(tip, lines, x, y, board) {
    tip.replaceChildren(...lines.map(([kind, text]) => {
        const div = document.createElement('div');
        div.className = kind;
        div.textContent = text;
        return div;
    }));
    tip.hidden = false;
    const pad = 14;
    const maxX = board.clientWidth - tip.offsetWidth - 8;
    const maxY = board.clientHeight - tip.offsetHeight - 8;
    tip.style.left = `${Math.max(8, Math.min(x + pad, maxX))}px`;
    tip.style.top = `${Math.max(8, Math.min(y + pad, maxY))}px`;
}

function startView(cy) {
    if (memory.viewport) {
        cy.viewport(memory.viewport);
        return;
    }
    cy.fit(undefined, 24);
    if (cy.zoom() > 1) {                // few cards on a big board: normal size, at the top
        const bb = cy.elements().boundingBox();
        cy.zoom(1);
        cy.pan({ x: (cy.width() - bb.w) / 2 - bb.x1, y: 24 - bb.y1 });
    } else if (cy.zoom() < MIN_START_ZOOM) {   // too small to read: start readable at the top-left
        const bb = cy.elements().boundingBox();
        cy.zoom(MIN_START_ZOOM);
        cy.pan({ x: 24 - bb.x1 * MIN_START_ZOOM, y: 24 - bb.y1 * MIN_START_ZOOM });
    }
}

export default function(component) {
    const { data, parentElement, setStateValue } = component;
    // parentElement is a shadow root: look things up inside it.
    const board = parentElement.querySelector('.im-board');
    const box = parentElement.querySelector('.im-diagram');
    const tip = parentElement.querySelector('.im-tip');
    const level = parentElement.querySelector('.im-level');
    // A CSS variable, not an inline height: full-screen mode's CSS must still win.
    box.style.setProperty('--rows-height', `${data.height}px`);
    memory = (window.imDiagramMemory[data.scope] ??= { viewport: null, moved: {} });
    let cy = null;
    let cancelled = false;

    loadCytoscape().catch((err) => {
        box.textContent = `Could not load the diagram library (${err.message}). Check the network connection.`;
    }).then((cytoscape) => {
        if (cancelled || !cytoscape) return;
        cy = cytoscape({
            container: box, elements: data.elements, style, layout: { name: 'preset', fit: false },
            minZoom: 0.2, maxZoom: 2.5, wheelSensitivity: 0.25, boxSelectionEnabled: false,
        });
        // Only cards move; the git graph's layout encodes time and branch order.
        cy.nodes().not('.card').ungrabify().unselectify();
        for (const [id, pos] of Object.entries(memory.moved)) {
            const node = cy.getElementById(id);
            if (node.nonempty()) node.position(pos);
        }
        startView(cy);

        // The dot grid moves and scales with the canvas, like a whiteboard.
        const syncGrid = () => {
            const z = cy.zoom(), p = cy.pan();
            box.style.backgroundSize = `${DOT_SPACING * z}px ${DOT_SPACING * z}px`;
            box.style.backgroundPosition = `${p.x}px ${p.y}px`;
            level.textContent = `${Math.round(z * 100)}%`;
            memory.viewport = { zoom: z, pan: { ...p } };
        };
        syncGrid();
        cy.on('viewport', () => { syncGrid(); tip.hidden = true; });

        const highlight = (id) => {
            cy.elements().removeClass('related');
            cy.nodes().unselect();
            const node = id ? cy.getElementById(id) : null;
            if (!node || node.empty()) return;
            node.select();
            node.connectedEdges('.overlap').addClass('related');
        };
        highlight(data.selected);

        // Hover is tracked here, not with Cytoscape's mouseover: inside Streamlit's shadow DOM,
        // Cytoscape's window-level mousemove listener never sees the pointer over its canvas.
        let hovered = null;
        const setHovered = (ele) => {
            if (hovered === ele) return;
            if (hovered && !hovered.removed()) hovered.removeClass('hover');
            hovered = ele;
            if (ele) ele.addClass('hover');
            box.style.cursor = ele && ele.isNode() && ele.hasClass('card') ? 'pointer' : '';
        };
        const elementAt = (x, y) => {
            const z = cy.zoom(), p = cy.pan();
            const model = { x: (x - p.x) / z, y: (y - p.y) / z };
            const renderer = cy.renderer();
            if (renderer && renderer.findNearestElement) {   // exact hit test, edges included
                const hit = renderer.findNearestElement(model.x, model.y, true, false);
                return hit && hit.data('tip') && hit.data('tip').length ? hit : null;
            }
            const inside = cy.nodes('[tip]').filter((n) => {   // fallback: node boxes only
                const bb = n.boundingBox();
                return model.x >= bb.x1 && model.x <= bb.x2 && model.y >= bb.y1 && model.y <= bb.y2;
            });
            return inside.nonempty() ? inside[0] : null;
        };
        box.addEventListener('mousemove', (ev) => {
            if (ev.buttons) { setHovered(null); tip.hidden = true; return; }   // panning or dragging
            const rect = box.getBoundingClientRect();
            const x = ev.clientX - rect.left, y = ev.clientY - rect.top;
            const ele = elementAt(x, y);
            setHovered(ele);
            if (ele) showTip(tip, ele.data('tip'), x, y, board);
            else tip.hidden = true;
        });
        box.addEventListener('mouseleave', () => { setHovered(null); tip.hidden = true; });
        cy.on('grab', 'node', () => { tip.hidden = true; });
        cy.on('dragfree', 'node.card', (e) => { memory.moved[e.target.id()] = { ...e.target.position() }; });

        cy.on('tap', 'node.card', (e) => {
            highlight(e.target.id());
            setStateValue('selected', e.target.id());
        });
        cy.on('tap', (e) => {
            if (e.target === cy) { highlight(null); setStateValue('selected', null); }
        });
        cy.on('dbltap', 'node.card', (e) => {
            const url = e.target.data('url');
            if (url && url.startsWith('https://github.com/')) window.open(url, '_blank', 'noopener');
        });

        // Full screen: the board fills the screen; the canvas keeps the same centre when it resizes.
        // If the browser refuses real full screen, the board fills the browser window instead.
        const fullButton = parentElement.querySelector('.im-full');
        const isFull = () => parentElement.fullscreenElement === board || board.classList.contains('im-max');
        const keepCentre = () => {
            const centre = { x: (box.clientWidth / 2 - cy.pan().x) / cy.zoom(),
                             y: (box.clientHeight / 2 - cy.pan().y) / cy.zoom() };
            requestAnimationFrame(() => {
                cy.resize();
                cy.pan({ x: box.clientWidth / 2 - centre.x * cy.zoom(), y: box.clientHeight / 2 - centre.y * cy.zoom() });
                fullButton.title = isFull() ? 'Leave full screen (Esc)' : 'Full screen (Esc to leave)';
            });
        };
        const leaveMax = () => { board.classList.remove('im-max'); keepCentre(); };
        fullButton.onclick = () => {
            if (parentElement.fullscreenElement === board) document.exitFullscreen();
            else if (board.classList.contains('im-max')) leaveMax();
            else board.requestFullscreen().catch(() => { board.classList.add('im-max'); keepCentre(); });
        };
        board.onfullscreenchange = keepCentre;
        board.tabIndex = -1;   // so Esc reaches it in window-filling mode
        board.onkeydown = (ev) => { if (ev.key === 'Escape' && board.classList.contains('im-max')) leaveMax(); };

        parentElement.querySelectorAll('.im-zoom button[data-zoom]').forEach((button) => {
            button.onclick = () => {
                const center = { x: box.clientWidth / 2, y: box.clientHeight / 2 };
                if (button.dataset.zoom === 'fit') cy.fit(undefined, 24);
                else cy.zoom({ level: cy.zoom() * (button.dataset.zoom === 'in' ? 1.25 : 0.8), renderedPosition: center });
            };
        });
    }).catch((err) => {
        box.textContent = `Could not draw the diagram: ${err.message}`;
    });

    return () => { cancelled = true; if (cy) cy.destroy(); };
}
