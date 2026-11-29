// Team diagram: draws the elements Python computed (positions included) with Cytoscape.js and
// reports which node the user clicked as the "selected" state value.
const CYTOSCAPE_URL = 'https://cdn.jsdelivr.net/npm/cytoscape@3.30.2/dist/cytoscape.esm.min.mjs';

function loadCytoscape() {
    // One download per page, shared by every rerender.
    window.imCytoscape ??= import(CYTOSCAPE_URL).then((m) => m.default);
    return window.imCytoscape;
}

function themeColors(el) {
    const css = getComputedStyle(el);
    const pick = (name, fallback) => css.getPropertyValue(name).trim() || fallback;
    return {
        text: pick('--st-text-color', '#31333f'),
        panel: pick('--st-secondary-background-color', '#f0f2f6'),
        line: pick('--st-border-color', '#9aa0a6'),
    };
}

function style(c) {
    return [
        { selector: 'node', style: {
            'label': 'data(label)', 'color': c.text, 'font-size': 11, 'text-wrap': 'wrap',
            'text-valign': 'center', 'text-halign': 'center', 'border-width': 1, 'border-color': c.line } },
        { selector: 'node.commit', style: {
            'width': 14, 'height': 14, 'background-color': c.line, 'label': '' } },
        { selector: 'node.commit.main', style: { 'background-color': '#5b8def' } },
        { selector: 'node.more', style: {
            'shape': 'round-rectangle', 'width': 34, 'height': 18, 'background-color': c.panel,
            'font-size': 10 } },
        { selector: 'node.ref', style: {
            'shape': 'round-rectangle', 'width': 'data(w)', 'height': 18, 'background-opacity': 0,
            'border-width': 0, 'font-size': 10, 'text-halign': 'left' } },
        { selector: 'node.card', style: {
            'shape': 'round-rectangle', 'width': 'data(w)', 'height': 'data(h)',
            'background-color': c.panel, 'text-halign': 'center', 'text-max-width': 'data(w)',
            'border-width': 2, 'border-color': '#7aa2f7' } },
        { selector: 'node.card.planned', style: { 'border-style': 'dashed', 'border-color': '#9d7cd8' } },
        { selector: 'node.card.unknown', style: { 'border-style': 'dashed', 'border-color': c.line } },
        { selector: 'node.card.draft', style: { 'border-style': 'dotted', 'border-color': '#e0af68' } },
        { selector: 'node.card.conflict', style: { 'border-color': '#e5534b', 'border-width': 3 } },
        { selector: 'node.related', style: {
            'underlay-color': '#e5534b', 'underlay-opacity': 0.25, 'underlay-padding': 6 } },
        { selector: 'node:selected', style: {
            'underlay-color': '#5b8def', 'underlay-opacity': 0.3, 'underlay-padding': 6 } },
        // Invisible corner where a branch turns from "down from its base commit" to "along its row".
        { selector: 'node.elbow', style: { 'width': 1, 'height': 1, 'opacity': 0, 'events': 'no' } },
        // All edges are straight: Python places the corners, so the layout matches `git log --graph`.
        { selector: 'edge', style: { 'width': 2, 'line-color': c.line, 'curve-style': 'straight' } },
        { selector: 'edge.main', style: { 'line-color': '#5b8def' } },
        { selector: 'edge.future', style: { 'line-style': 'dashed' } },
        { selector: 'edge.attach', style: { 'line-style': 'dotted', 'width': 1 } },
        { selector: 'edge.overlap', style: {
            'curve-style': 'unbundled-bezier', 'control-point-distances': 'data(bend)',
            'control-point-weights': 0.5, 'source-endpoint': '50% 0%', 'target-endpoint': '50% 0%',
            'line-color': '#e5534b', 'width': 1.5, 'opacity': 0.7,
            'label': 'data(label)', 'font-size': 10, 'color': '#e5534b', 'text-background-color': c.panel,
            'text-background-opacity': 1, 'text-background-padding': 2 } },
        { selector: 'edge.overlap.related', style: { 'width': 3, 'opacity': 1, 'z-index': 10 } },
    ];
}

export default function(component) {
    const { data, parentElement, setStateValue } = component;
    const box = parentElement.querySelector('.im-diagram');
    box.style.height = `${data.height}px`;
    let cy = null;
    let cancelled = false;

    // parentElement is a shadow root, so styles are read from the box inside it.
    loadCytoscape().catch((err) => {
        box.textContent = `Could not load the diagram library (${err.message}). Check the network connection.`;
    }).then((cytoscape) => {
        if (cancelled || !cytoscape) return;
        cy = cytoscape({
            container: box, elements: data.elements, style: style(themeColors(box)),
            layout: { name: 'preset', fit: true, padding: 24 },
            // Only cards move; the git graph's layout encodes time and branch order.
            autoungrabify: false, boxSelectionEnabled: false, wheelSensitivity: 0.3,
        });
        cy.nodes().not('.card').ungrabify();
        cy.nodes('.commit, .ref, .more, .elbow').unselectify();

        const highlight = (id) => {
            cy.elements().removeClass('related');
            const node = id ? cy.getElementById(id) : null;
            if (!node || node.empty()) return;
            node.select();
            for (const other of node.data('overlaps') || []) cy.getElementById(other).addClass('related');
            node.connectedEdges('.overlap').addClass('related');
        };
        highlight(data.selected);
        cy.on('tap', 'node.card', (e) => {
            highlight(e.target.id());
            setStateValue('selected', e.target.id());
        });
        cy.on('tap', (e) => {
            if (e.target === cy) { highlight(null); setStateValue('selected', null); }
        });
    }).catch((err) => {
        box.textContent = `Could not draw the diagram: ${err.message}`;
    });

    return () => { cancelled = true; if (cy) cy.destroy(); };
}
