
"use strict";

/*no work now
=========================================================
GRAPH ENHANCEMENTS
Police Case Intelligence System
=========================================================

Features:
1. Adaptive force-directed layout
2. Focus Mode
3. Direct connection highlighting
4. Station filtering
5. Link status filtering
6. Connection strength filtering
7. Reset filters
8. Clear focus

This module does NOT:
- Create another Cytoscape instance
- Change backend API responses
- Modify original graph data
- Replace existing BFS logic
- Replace existing node/edge click handlers
=========================================================
*/


const GraphEnhancements = (() => {

    let cy = null;

    let focusedNodeId = null;

    let filters = {
        station: "all",
        status: "all",
        strength: "all"
    };

    let originalElements = [];

    let focusEnabled = false;


    // =====================================================
    // HELPERS
    // =====================================================

    function normalize(value) {

        return String(value ?? "")
            .trim()
            .toLowerCase();
    }


    function getNodeId(node) {

        return String(
            node?.data("id") ?? ""
        );
    }


    function getNodeStation(node) {

        const data = node.data();

        return (
            data.station_name ||
            data.station ||
            data.police_station ||
            data.station_id ||
            ""
        );
    }


    function getEdgeStatus(edge) {

        const data = edge.data();

        return normalize(
            data.status ||
            data.review_status ||
            "unknown"
        );
    }


    function getEdgeStrength(edge) {

        const data = edge.data();

        const possibleValues = [
            data.math_score,
            data.ml_score,
            data.final_review_score,
            data.weight,
            data.strength
        ];

        for (const value of possibleValues) {

            if (
                value !== null &&
                value !== undefined &&
                value !== ""
            ) {

                const number = Number(value);

                if (Number.isFinite(number)) {

                    return number > 1
                        ? number / 100
                        : number;
                }
            }
        }

        return null;
    }


    function isNode(element) {

        return element.isNode();
    }


    function isEdge(element) {

        return element.isEdge();
    }


    // =====================================================
    // ADAPTIVE FORCE-DIRECTED LAYOUT
    // =====================================================

    function getAdaptiveLayout(nodeCount, edgeCount) {

        const density = nodeCount > 1
            ? edgeCount / nodeCount
            : 0;

        let repulsion = 15000;
        let edgeLength = 155;
        let componentSpacing = 150;
        let iterations = 1200;
        let padding = 70;

        if (nodeCount >= 50) {

            repulsion = 22000;
            edgeLength = 190;
            componentSpacing = 200;
            iterations = 1500;
            padding = 90;
        }

        if (nodeCount >= 100) {

            repulsion = 30000;
            edgeLength = 220;
            componentSpacing = 240;
            iterations = 1800;
            padding = 110;
        }

        if (nodeCount >= 250) {

            repulsion = 42000;
            edgeLength = 250;
            componentSpacing = 280;
            iterations = 2000;
            padding = 130;
        }

        if (nodeCount >= 500) {

            repulsion = 50000;
            edgeLength = 280;
            componentSpacing = 320;
            iterations = 2200;
            padding = 150;
        }

        if (density > 3) {

            repulsion *= 1.25;
            edgeLength *= 1.1;
        }

        return {

            name: "cose",

            animate: false,

            randomize: true,

            fit: true,

            nodeOverlap: 60,

            nodeRepulsion: repulsion,

            idealEdgeLength: edgeLength,

            edgeElasticity: 100,

            nestingFactor: 1.2,

            gravity: 0.12,

            gravityRange: 3.8,

            componentSpacing,

            numIter: iterations,

            initialTemp: 200,

            coolingFactor: 0.95,

            minTemp: 1,

            padding
        };
    }


    // =====================================================
    // INITIALIZE MODULE
    // =====================================================

    function initialize(cytoscapeInstance) {

        if (
            !cytoscapeInstance ||
            cytoscapeInstance.destroyed()
        ) {

            console.warn(
                "[GraphEnhancements] Invalid Cytoscape instance."
            );

            return false;
        }

        cy = cytoscapeInstance;

        focusedNodeId = null;

        focusEnabled = false;

        filters = {
            station: "all",
            status: "all",
            strength: "all"
        };

        originalElements = cy.elements().toArray();

        cy.elements().removeClass(
            "ge-dimmed ge-filtered ge-focused ge-connected"
        );

        console.info(
            "[GraphEnhancements] Initialized:",
            {
                nodes: cy.nodes().length,
                edges: cy.edges().length
            }
        );

        return true;
    }


    // =====================================================
    // FOCUS MODE
    // =====================================================

    function focusNode(nodeId) {

        if (!cy || cy.destroyed()) {
            return;
        }

        const node = cy.getElementById(
            String(nodeId)
        );

        if (!node || node.empty() || !node.isNode()) {
            return;
        }

        focusedNodeId = String(nodeId);

        focusEnabled = true;

        applyFocus();
    }


    function applyFocus() {

        if (!cy || cy.destroyed()) {
            return;
        }

        if (!focusedNodeId || !focusEnabled) {
            return;
        }

        const selectedNode = cy.getElementById(
            focusedNodeId
        );

        if (selectedNode.empty()) {
            return;
        }

        const connectedEdges = selectedNode.connectedEdges();

        const connectedNodes = connectedEdges.connectedNodes();

        const visibleElements = selectedNode
            .union(connectedEdges)
            .union(connectedNodes);

        cy.elements().removeClass(
            "ge-dimmed ge-focused ge-connected"
        );

        cy.elements().addClass("ge-dimmed");

        visibleElements.removeClass("ge-dimmed");

        selectedNode.addClass("ge-focused");

        connectedNodes.addClass("ge-connected");

        connectedEdges.addClass("ge-focused");
    }


    function clearFocus() {

        if (!cy || cy.destroyed()) {
            return;
        }

        focusedNodeId = null;

        focusEnabled = false;

        cy.elements().removeClass(
            "ge-dimmed ge-focused ge-connected"
        );

        applyFilters();
    }


    // =====================================================
    // STATION FILTER
    // =====================================================

    function getAvailableStations() {

        if (!cy || cy.destroyed()) {
            return [];
        }

        const stations = new Set();

        cy.nodes().forEach(node => {

            const station = getNodeStation(node);

            if (station) {
                stations.add(String(station));
            }
        });

        return Array.from(stations).sort(
            (a, b) => a.localeCompare(b)
        );
    }


    function filterByStation(station) {

        filters.station = normalize(station || "all");

        applyFilters();
    }


    // =====================================================
    // STATUS FILTER
    // =====================================================

    function filterByStatus(status) {

        filters.status = normalize(status || "all");

        applyFilters();
    }


    // =====================================================
    // CONNECTION STRENGTH FILTER
    // =====================================================

    function filterByStrength(strength) {

        filters.strength = normalize(strength || "all");

        applyFilters();
    }


    function matchesStrength(edge) {

        const selectedStrength = filters.strength;

        if (selectedStrength === "all") {
            return true;
        }

        const score = getEdgeStrength(edge);

        if (score === null) {

            return selectedStrength === "unknown";
        }

        if (selectedStrength === "strong") {
            return score >= 0.70;
        }

        if (selectedStrength === "medium") {
            return score >= 0.40 && score < 0.70;
        }

        if (selectedStrength === "weak") {
            return score < 0.40;
        }

        if (selectedStrength === "unknown") {
            return false;
        }

        return true;
    }


    // =====================================================
    // FILTER APPLICATION
    // =====================================================

    function applyFilters() {

        if (!cy || cy.destroyed()) {
            return;
        }

        const stationFilter = filters.station;

        const statusFilter = filters.status;

        const visibleNodes = new Set();

        cy.nodes().forEach(node => {

            const station = normalize(
                getNodeStation(node)
            );

            const matchesStation =
                stationFilter === "all" ||
                station === stationFilter;

            if (matchesStation) {

                visibleNodes.add(getNodeId(node));
            }
        });


        cy.nodes().forEach(node => {

            const id = getNodeId(node);

            if (visibleNodes.has(id)) {

                node.removeClass("ge-filtered");

            } else {

                node.addClass("ge-filtered");
            }
        });


        cy.edges().forEach(edge => {

            const status = getEdgeStatus(edge);

            const matchesStatus =
                statusFilter === "all" ||
                status === statusFilter;

            const matchesScore =
                matchesStrength(edge);

            const source = String(
                edge.data("source") ?? ""
            );

            const target = String(
                edge.data("target") ?? ""
            );

            const matchesStation =
                stationFilter === "all" ||
                (
                    visibleNodes.has(source) &&
                    visibleNodes.has(target)
                );

            const shouldShow =
                matchesStatus &&
                matchesScore &&
                matchesStation;

            if (shouldShow) {

                edge.removeClass("ge-filtered");

            } else {

                edge.addClass("ge-filtered");
            }
        });


        if (focusEnabled && focusedNodeId) {

            applyFocus();
        }
    }


    // =====================================================
    // RESET FILTERS
    // =====================================================

    function resetFilters() {

        filters = {
            station: "all",
            status: "all",
            strength: "all"
        };

        if (!cy || cy.destroyed()) {
            return;
        }

        cy.elements().removeClass("ge-filtered");

        if (focusEnabled && focusedNodeId) {

            applyFocus();

        } else {

            cy.elements().removeClass(
                "ge-dimmed ge-focused ge-connected"
            );
        }
    }


    function resetAll() {

        resetFilters();

        clearFocus();
    }


    // =====================================================
    // FILTER COUNTS
    // =====================================================

    function getVisibleCounts() {

        if (!cy || cy.destroyed()) {

            return {
                nodes: 0,
                edges: 0
            };
        }

        return {

            nodes: cy.nodes(":visible").length,

            edges: cy.edges(":visible").length
        };
    }


    // =====================================================
    // LAYOUT REFRESH
    // =====================================================

    function optimizeLayout() {

        if (!cy || cy.destroyed()) {
            return;
        }

        const nodeCount = cy.nodes().length;

        const edgeCount = cy.edges().length;

        const layoutOptions = getAdaptiveLayout(
            nodeCount,
            edgeCount
        );

        cy.layout(layoutOptions).run();
    }


    // =====================================================
    // PUBLIC API
    // =====================================================

    return {

        initialize,

        focusNode,

        clearFocus,

        filterByStation,

        filterByStatus,

        filterByStrength,

        getAvailableStations,

        getVisibleCounts,

        applyFilters,

        resetFilters,

        resetAll,

        optimizeLayout,

        getAdaptiveLayout,

        getState() {

            return {

                focusedNodeId,

                focusEnabled,

                filters: {
                    ...filters
                }
            };
        }
    };

})();


export {
    GraphEnhancements
};
