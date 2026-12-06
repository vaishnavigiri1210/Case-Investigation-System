
"use strict";

/*
 * POLICE CASE INTELLIGENCE SYSTEM
 * File: frontend/assets/js/graph.js
 *
 * FEATURES:
 * 1. Authenticated Graph API
 * 2. Role-scoped graph visualization
 * 3. FIR starting-node selection
 * 4. BFS and DFS
 * 5. Connected components
 * 6. Articulation points and bridges
 * 7. Search and node filtering
 * 8. Accepted / Pending relationship styling
 * 9. Node and edge details
 * 10. PNG export
 * 11. Graph Clustering for 1000+ nodes
 * 12. Expand Cluster on Click
 * 13. Expand FIR / Person Neighbourhood on Double Click
 * 14. Preserve original graph relationships
 * 15. Progressive rendering of large graphs
 */

document.addEventListener("DOMContentLoaded", () => {

    // =====================================================
    // CONFIGURATION
    // =====================================================

    const API_BASE = window.location.origin;
    const API_ENDPOINT = "/api/graph/analysis";

    const $ = (id) => document.getElementById(id);

   const LARGE_GRAPH_THRESHOLD = 250;

    // Maximum actual nodes expanded in one operation.
    const EXPANSION_BATCH_SIZE = 100;

    // Maximum nodes shown in the initial selected FIR view.
    const INITIAL_NEIGHBOUR_LIMIT = 150;

    // Small graphs can be rendered completely.
    const SMALL_GRAPH_LIMIT = 1000;

    const MAX_EXPANSION_DEPTH = 2;

    const NODE_TYPES = [
        "FIR",
        "PERSON",
        "VEHICLE",
        "EVIDENCE",
        "STATION",
        "EXTERNAL_FIR"
    ];

    // =====================================================
    // DOM ELEMENTS
    // =====================================================

    const graphCanvas = $("graphCanvas");
    const startFirSelect = $("startFirSelect");
    const includePending = $("includePending");
    const analyzeBtn = $("analyzeBtn");
    const refreshBtn = $("refreshBtn");
    const alertArea = $("alertArea");

    let graphInstance = null;
    let latestGraphData = null;

    let isLoading = false;

    // Original complete graph data.
    let originalNodes = [];
    let originalEdges = [];

    // Fast lookup maps.
    let nodeMap = new Map();
    let adjacencyMap = new Map();

    // Actual nodes currently expanded.
    let expandedNodeIds = new Set();

    // Current cluster membership.
    let clusterMembership = new Map();

    // Current visualization mode.
    let isClusterMode = false;

    // Current search/filter state.
    let currentSearch = "";
    let currentNodeType = "ALL";

    // Double-click detection.
    let lastTappedNode = null;
    let lastTapTime = 0;

    // =====================================================
    // INITIAL VALIDATION
    // =====================================================

    if (
        !graphCanvas ||
        !startFirSelect ||
        !includePending ||
        !analyzeBtn ||
        !refreshBtn
    ) {
        console.error(
            "Graph Analysis: Required HTML elements are missing."
        );
        return;
    }

    if (typeof cytoscape === "undefined") {
        showAlert(
            "Cytoscape library could not be loaded. Check your internet connection."
        );
        return;
    }

    // =====================================================
    // AUTHENTICATION
    // =====================================================

    function getAuthHeaders() {

        const token = sessionStorage.getItem("access_token");

        const tokenType =
            sessionStorage.getItem("token_type") || "bearer";

        if (!token) {

            window.location.replace("/");

            throw new Error(
                "Authentication session not found."
            );
        }

        return {
            Authorization: `${tokenType} ${token}`,
            Accept: "application/json"
        };
    }

    // =====================================================
    // COMMON HELPERS
    // =====================================================

    function escapeHTML(value) {

        return String(value ?? "").replace(/[&<>"']/g, (char) => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        })[char]);
    }

    function normalizeType(value) {

        return String(value ?? "")
            .trim()
            .toUpperCase();
    }

    function normalizeNodeId(value) {

        if (value === null || value === undefined) {
            return "";
        }

        if (typeof value === "object") {

            return String(
                value.id ??
                value.node_id ??
                value.fir_id ??
                ""
            );
        }

        return String(value);
    }

    function showAlert(message, type = "danger") {

        if (!alertArea) return;

        alertArea.innerHTML = `
            <div class="alert alert-${escapeHTML(type)}
                        alert-dismissible fade show">

                ${escapeHTML(message)}

                <button type="button"
                        class="btn-close"
                        data-bs-dismiss="alert"
                        aria-label="Close">
                </button>

            </div>
        `;
    }

    function clearAlert() {

        if (alertArea) {
            alertArea.innerHTML = "";
        }
    }

    function setText(id, value) {

        const element = $(id);

        if (element) {
            element.textContent = String(value ?? 0);
        }
    }

    function resetStatistics() {

        [
            "totalNodes",
            "totalEdges",
            "totalComponents",
            "totalArticulation",
            "totalBridges",
            "acceptedLinks",
            "pendingLinks"
        ].forEach((id) => setText(id, 0));
    }

    function setAlgorithmMessage(message) {

        [
            "bfsOutput",
            "dfsOutput",
            "componentsOutput",
            "articulationOutput",
            "bridgesOutput"
        ].forEach((id) => {

            const element = $(id);

            if (element) {
                element.textContent = message;
            }
        });
    }

    // =====================================================
    // API REQUEST
    // =====================================================

    async function apiRequest(url) {

        const response = await fetch(
            `${API_BASE}${url}`,
            {
                method: "GET",
                headers: getAuthHeaders()
            }
        );

        const responseText = await response.text();

        let data = null;

        if (responseText) {

            try {
                data = JSON.parse(responseText);
            } catch {
                data = { detail: responseText };
            }
        }

        if (response.status === 401) {

            sessionStorage.clear();

            window.location.replace("/");

            throw new Error(
                "Session expired. Please login again."
            );
        }

        if (response.status === 403) {

            throw new Error(
                data?.detail ||
                "You are not authorized to view this graph."
            );
        }

        if (!response.ok) {

            const detail =
                data?.detail ||
                `Request failed (${response.status}).`;

            throw new Error(
                typeof detail === "string"
                    ? detail
                    : JSON.stringify(detail)
            );
        }

        return data;
    }

    // =====================================================
    // NODE COLOURS
    // =====================================================

    function getNodeColor(type) {

        const colors = {
            FIR: "#315f9b",
            PERSON: "#16866a",
            VEHICLE: "#d58a22",
            EVIDENCE: "#8055b5",
            STATION: "#64748b",
            EXTERNAL_FIR: "#9b5960",
            CLUSTER: "#334155"
        };

        return colors[normalizeType(type)] || "#64748b";
    }

    // =====================================================
    // GRAPH DATA NORMALIZATION
    // =====================================================

    function normalizeNode(node) {

        const data = node?.data ?? node;

        if (!data || typeof data !== "object") {
            return null;
        }

        const id = normalizeNodeId(data.id);

        if (!id) return null;

        const type = normalizeType(data.type);

        return {
            data: {
                ...data,
                id,
                type,
                label: String(data.label ?? id),
                color: getNodeColor(type)
            }
        };
    }

    function normalizeEdge(edge, index) {

        const data = edge?.data ?? edge;

        if (!data || typeof data !== "object") {
            return null;
        }

        const source = normalizeNodeId(data.source);
        const target = normalizeNodeId(data.target);

        if (!source || !target) {
            return null;
        }

        const id = String(
            data.id ?? `EDGE:${source}:${target}:${index}`
        );

        return {
            data: {
                ...data,
                id,
                source,
                target,
                type: normalizeType(data.type),
                status: normalizeType(data.status)
            }
        };
    }

    function normalizeGraphData(data) {

        const rawNodes = Array.isArray(data?.nodes)
            ? data.nodes
            : [];

        const rawEdges = Array.isArray(data?.edges)
            ? data.edges
            : [];

        const nodes = rawNodes
            .map(normalizeNode)
            .filter(Boolean);

        const validNodeIds = new Set(
            nodes.map(node => node.data.id)
        );

        const edges = rawEdges
            .map(normalizeEdge)
            .filter(edge =>
                edge &&
                validNodeIds.has(edge.data.source) &&
                validNodeIds.has(edge.data.target)
            );

        return { nodes, edges };
    }

    // =====================================================
    // PRESERVE COMPLETE ORIGINAL GRAPH
    // =====================================================

    function initializeGraphModel(nodes, edges) {

        originalNodes = nodes;
        originalEdges = edges;

        nodeMap = new Map();

        adjacencyMap = new Map();

        expandedNodeIds.clear();

        clusterMembership.clear();

        originalNodes.forEach(node => {

            const id = node.data.id;

            nodeMap.set(id, node);

            adjacencyMap.set(id, new Set());
        });

        originalEdges.forEach(edge => {

            const source = edge.data.source;
            const target = edge.data.target;

            adjacencyMap.get(source)?.add(target);

            adjacencyMap.get(target)?.add(source);
        });

        isClusterMode =
            originalNodes.length > LARGE_GRAPH_THRESHOLD;

    }

    // =====================================================
    // STARTING FIR DROPDOWN
    // =====================================================

    function getFirId(node) {

        const data = node.data;

        if (
            data.fir_id !== undefined &&
            data.fir_id !== null
        ) {
            return String(data.fir_id);
        }

        const match = String(data.id).match(/^FIR:(\d+)$/i);

        return match ? match[1] : "";
    }

    function populateFirOptions(nodes) {

        const previousValue = startFirSelect.value;

        startFirSelect.innerHTML = `
            <option value="">
                All FIRs / No starting FIR
            </option>
        `;

        nodes
            .filter(node =>
                normalizeType(node.data.type) === "FIR"
            )
            .sort((a, b) =>
                String(a.data.label).localeCompare(
                    String(b.data.label)
                )
            )
            .forEach(node => {

                const firId = getFirId(node);

                if (!firId) return;

                const option = document.createElement("option");

                option.value = firId;

                option.textContent = node.data.label;

                startFirSelect.appendChild(option);
            });

        if (
            previousValue &&
            [...startFirSelect.options].some(
                option => option.value === previousValue
            )
        ) {
            startFirSelect.value = previousValue;
        }
    }

    function getNodeLabel(nodeId) {

        const node = nodeMap.get(
            normalizeNodeId(nodeId)
        );

        return node?.data?.label || String(nodeId ?? "");
    }

    // =====================================================
    // STATISTICS
    // =====================================================

    function updateStatistics(data, nodes, edges) {

        const components =
            data.connected_components ??
            data.components ??
            [];

        const articulationPoints =
            data.articulation_points ?? [];

        const bridges = data.bridges ?? [];

        setText(
            "totalNodes",
            data.total_nodes ?? data.node_count ?? nodes.length
        );

        setText(
            "totalEdges",
            data.total_edges ?? data.edge_count ?? edges.length
        );

        setText(
            "totalComponents",
            data.total_components ??
            data.component_count ??
            components.length
        );

        setText(
            "totalArticulation",
            data.articulation_point_count ??
            articulationPoints.length
        );

        setText(
            "totalBridges",
            data.bridge_count ?? bridges.length
        );

        setText(
            "acceptedLinks",
            data.accepted_case_links ??
            data.accepted_links ??
            0
        );

        setText(
            "pendingLinks",
            data.pending_case_links ??
            data.pending_links ??
            0
        );
    }

    // =====================================================
    // BFS / DFS OUTPUT
    // =====================================================

    function renderTraversal(containerId, values, emptyMessage) {

        const container = $(containerId);

        if (!container) return;

        if (!Array.isArray(values) || values.length === 0) {

            container.textContent = emptyMessage;

            return;
        }

        container.innerHTML = `
            <div class="mb-2">
                <strong>
                    ${values.length} node(s) visited
                </strong>
            </div>

            <div>
                ${values.map((value, index) => {

                    const nodeId = normalizeNodeId(value);

                    return `
                        <span class="node-chip">
                            ${index + 1}.
                            ${escapeHTML(getNodeLabel(nodeId))}
                        </span>
                    `;

                }).join("")}
            </div>
        `;
    }

    // =====================================================
    // CONNECTED COMPONENTS
    // =====================================================

    function renderComponents(components) {

        const container = $("componentsOutput");

        if (!container) return;

        if (!Array.isArray(components) || components.length === 0) {

            container.textContent =
                "No connected components found.";

            return;
        }

        container.innerHTML = components.map(
            (component, index) => {

                const members = Array.isArray(component)
                    ? component
                    : component?.nodes ?? component?.members ?? [];

                return `
                    <div class="component-card">

                        <div class="component-heading">
                            Component ${index + 1}

                            <span class="badge text-bg-light border ms-1">
                                ${members.length} nodes
                            </span>
                        </div>

                        <div>
                            ${members.map(node => `
                                <span class="node-chip">
                                    ${escapeHTML(
                                        getNodeLabel(normalizeNodeId(node))
                                    )}
                                </span>
                            `).join("")}
                        </div>

                    </div>
                `;
            }
        ).join("");
    }

    // =====================================================
    // ARTICULATION POINTS
    // =====================================================

    function renderArticulationPoints(points) {

        const container = $("articulationOutput");

        if (!container) return;

        if (!Array.isArray(points) || points.length === 0) {

            container.innerHTML = `
                <span class="text-success">
                    No articulation points detected.
                </span>
            `;

            return;
        }

        container.innerHTML = `
            <div class="mb-2">
                <strong>
                    ${points.length} articulation point(s) detected.
                </strong>
            </div>

            <div>
                ${points.map(point => {

                    const id = normalizeNodeId(point);

                    return `
                        <span class="node-chip">
                            ${escapeHTML(getNodeLabel(id))}
                        </span>
                    `;

                }).join("")}
            </div>

            <div class="small text-muted mt-2">
                These nodes are structural connection points in this graph.
            </div>
        `;
    }

    // =====================================================
    // BRIDGES
    // =====================================================

    function getBridgeEndpoints(bridge) {

        if (Array.isArray(bridge)) {

            return {
                source: normalizeNodeId(bridge[0]),
                target: normalizeNodeId(bridge[1])
            };
        }

        return {
            source: normalizeNodeId(
                bridge?.source ?? bridge?.u ?? bridge?.from
            ),

            target: normalizeNodeId(
                bridge?.target ?? bridge?.v ?? bridge?.to
            )
        };
    }

    function renderBridges(bridges) {

        const container = $("bridgesOutput");

        if (!container) return;

        if (!Array.isArray(bridges) || bridges.length === 0) {

            container.textContent = "No bridges detected.";

            return;
        }

        container.innerHTML = bridges.map((bridge, index) => {

            const endpoints = getBridgeEndpoints(bridge);

            return `
                <div class="component-card">

                    <div class="component-heading">
                        Bridge ${index + 1}
                    </div>

                    <div>
                        <span class="node-chip">
                            ${escapeHTML(getNodeLabel(endpoints.source))}
                        </span>

                        <span class="mx-1">↔</span>

                        <span class="node-chip">
                            ${escapeHTML(getNodeLabel(endpoints.target))}
                        </span>
                    </div>

                </div>
            `;

        }).join("");
    }

    // =====================================================
    // NODE DETAILS
    // =====================================================

    function showNodeDetails(node) {

        const data = node.data();

        const container = $("selectedNodeInfo");

        if (!container) return;

        const excluded = new Set([
            "id",
            "label",
            "type",
            "color"
        ]);

        const details = Object.entries(data).filter(
            ([key, value]) =>
                !excluded.has(key) &&
                value !== null &&
                value !== undefined &&
                value !== ""
        );

        container.innerHTML = `
            <div class="component-card mt-3">

                <div class="component-heading">

                    ${escapeHTML(data.label || data.id)}

                    <span class="badge text-bg-secondary ms-2">
                        ${escapeHTML(data.type)}
                    </span>

                </div>

                <div class="row g-2">

                    ${
                        details.length
                            ? details.map(([key, value]) => {

                                const displayValue =
                                    typeof value === "object"
                                        ? JSON.stringify(value)
                                        : String(value);

                                return `
                                    <div class="col-md-6">

                                        <div class="small text-muted">
                                            ${escapeHTML(
                                                key.replaceAll("_", " ")
                                            )}
                                        </div>

                                        <div class="small fw-semibold">
                                            ${escapeHTML(displayValue)}
                                        </div>

                                    </div>
                                `;

                            }).join("")
                            : `
                                <div class="small text-muted">
                                    No additional details available.
                                </div>
                            `
                    }

                </div>

            </div>
        `;
    }

    // =====================================================
    // EDGE DETAILS
    // =====================================================

    function showEdgeDetails(edge) {

        const data = edge.data();

        const container = $("selectedNodeInfo");

        if (!container) return;

        const optionalDetails = [
            ["Math Score", data.math_score],
            ["ML Score", data.ml_score],
            ["Review Score", data.final_review_score],
            ["Explanation", data.explanation]
        ].filter(([, value]) =>
            value !== undefined &&
            value !== null &&
            value !== ""
        );

        container.innerHTML = `
            <div class="component-card mt-3">

                <div class="component-heading">
                    Relationship Details
                </div>

                <div class="small">
                    <strong>Type:</strong>
                    ${escapeHTML(data.type)}
                </div>

                <div class="small">
                    <strong>Status:</strong>
                    ${escapeHTML(data.status || "Not specified")}
                </div>

                <div class="small">
                    <strong>From:</strong>
                    ${escapeHTML(getNodeLabel(data.source))}
                </div>

                <div class="small">
                    <strong>To:</strong>
                    ${escapeHTML(getNodeLabel(data.target))}
                </div>

                ${
                    optionalDetails.map(([label, value]) => `
                        <div class="small mt-1">
                            <strong>${escapeHTML(label)}:</strong>
                            ${escapeHTML(
                                typeof value === "object"
                                    ? JSON.stringify(value)
                                    : value
                            )}
                        </div>
                    `).join("")
                }

            </div>
        `;
    }

    // =====================================================
    // CLUSTERING ENGINE
    // =====================================================

    function getClusterId(type) {

        return `__CLUSTER__:${normalizeType(type)}`;
    }

    function getNodeTypeCount() {

        const counts = {};

        originalNodes.forEach(node => {

            const type = normalizeType(node.data.type);

            counts[type] = (counts[type] || 0) + 1;
        });

        return counts;
    }

    // -----------------------------------------------------
    // BUILD INITIAL FIR NEIGHBOURHOOD
    // -----------------------------------------------------

    function buildInitialExpansion() {

        expandedNodeIds.clear();

        const selectedFir = startFirSelect.value;

        if (!selectedFir) {
            return;
        }

        const firNode = originalNodes.find(node =>
            normalizeType(node.data.type) === "FIR" &&
            getFirId(node) === String(selectedFir)
        );

        if (!firNode) return;

        const startId = firNode.data.id;

        const queue = [{ id: startId, depth: 0 }];

        const visited = new Set([startId]);

        while (
            queue.length > 0 &&
            expandedNodeIds.size < INITIAL_NEIGHBOUR_LIMIT
        ) {

            const current = queue.shift();

            expandedNodeIds.add(current.id);

            if (current.depth >= MAX_EXPANSION_DEPTH) {
                continue;
            }

            const neighbours =
                adjacencyMap.get(current.id) || new Set();

            for (const neighbourId of neighbours) {

                if (visited.has(neighbourId)) {
                    continue;
                }

                visited.add(neighbourId);

                queue.push({
                    id: neighbourId,
                    depth: current.depth + 1
                });
            }
        }
    }

    // -----------------------------------------------------
    // ADD NEIGHBOURHOOD OF SELECTED NODE
    // -----------------------------------------------------

    function expandNode(nodeId) {

        const id = normalizeNodeId(nodeId);

        if (!nodeMap.has(id)) return;

        const neighbours =
            adjacencyMap.get(id) || new Set();

        let added = 0;

        for (const neighbourId of neighbours) {

            if (expandedNodeIds.has(neighbourId)) {
                continue;
            }

            if (added >= EXPANSION_BATCH_SIZE) {
                break;
            }

            expandedNodeIds.add(neighbourId);

            added++;
        }

        if (added === 0) {

            showAlert(
                "No additional neighbouring nodes are available.",
                "info"
            );

            return;
        }

        clearAlert();

        rebuildClusteredGraph();

        showAlert(
            `${added} related node(s) expanded successfully.`,
            "success"
        );
    }

    // -----------------------------------------------------
    // EXPAND CLUSTER
    // -----------------------------------------------------

    function expandCluster(clusterId) {

        const members = clusterMembership.get(clusterId);

        if (!members || members.length === 0) {
            return;
        }

        const batch = members.slice(
            0,
            EXPANSION_BATCH_SIZE
        );

        batch.forEach(id => {
            expandedNodeIds.add(id);
        });

        rebuildClusteredGraph();

        const remaining = members.length - batch.length;

        if (remaining > 0) {

            showAlert(
                `${batch.length} nodes expanded. ${remaining} nodes remain in the cluster. Click the cluster again to expand more.`,
                "info"
            );

        } else {

            showAlert(
                `${batch.length} cluster nodes expanded successfully.`,
                "success"
            );
        }
    }

    // =====================================================
    // BUILD CLUSTERED GRAPH
    // =====================================================

    function buildClusteredElements() {

        const visibleNodes = originalNodes.filter(
            node => expandedNodeIds.has(node.data.id)
        );

        const visibleIds = new Set(
            visibleNodes.map(node => node.data.id)
        );

        const hiddenByType = new Map();

        originalNodes.forEach(node => {

            const id = node.data.id;

            if (visibleIds.has(id)) return;

            const type = normalizeType(node.data.type);

            if (!hiddenByType.has(type)) {
                hiddenByType.set(type, []);
            }

            hiddenByType.get(type).push(id);
        });

        clusterMembership = new Map();

        const clusterNodes = [];

        hiddenByType.forEach((members, type) => {

            const clusterId = getClusterId(type);

            clusterMembership.set(clusterId, members);

            clusterNodes.push({

                data: {
                    id: clusterId,
                    type: "CLUSTER",
                    originalType: type,

                    label:
                        `${type}\n${members.length} records\nClick to expand`,

                    color: getNodeColor(type),

                    memberCount: members.length,

                    isCluster: true
                }

            });
        });

        // Map every original node to its visible representation.
        function getDisplayId(originalId) {

            if (visibleIds.has(originalId)) {
                return originalId;
            }

            const node = nodeMap.get(originalId);

            if (!node) return null;

            return getClusterId(
                normalizeType(node.data.type)
            );
        }

        const visibleEdges = [];

        const clusterEdges = new Map();

        originalEdges.forEach(edge => {

            const data = edge.data;

            const sourceDisplay = getDisplayId(data.source);

            const targetDisplay = getDisplayId(data.target);

            if (!sourceDisplay || !targetDisplay) {
                return;
            }

            // Actual relationship between visible nodes.
            if (
                visibleIds.has(data.source) &&
                visibleIds.has(data.target)
            ) {

                visibleEdges.push(edge);

                return;
            }

            // Skip internal relationships inside the same cluster.
            if (sourceDisplay === targetDisplay) {
                return;
            }

            // Aggregate edges between clusters and visible nodes.
            const key = [
                sourceDisplay,
                targetDisplay
            ].sort().join("::");

            if (!clusterEdges.has(key)) {

                clusterEdges.set(key, {

                    id: `__AGGREGATE__:${key}`,

                    source: sourceDisplay,

                    target: targetDisplay,

                    count: 0,

                    statuses: new Set(),

                    types: new Set()

                });
            }

            const aggregate = clusterEdges.get(key);

            aggregate.count++;

            if (data.status) {
                aggregate.statuses.add(data.status);
            }

            if (data.type) {
                aggregate.types.add(data.type);
            }
        });

        const aggregateEdges = Array.from(
            clusterEdges.values()
        ).map(edge => {

            const statuses = [...edge.statuses];

            return {

                data: {

                    id: edge.id,

                    source: edge.source,

                    target: edge.target,

                    type: "CLUSTER_RELATIONSHIP",

                    status: "AGGREGATED",

                    count: edge.count,

                    relationshipTypes: [...edge.types],

                    relationshipStatuses: statuses,

                    isAggregate: true,

                    label: `${edge.count} relationships`

                }

            };
        });

        return {

            nodes: [
                ...visibleNodes,
                ...clusterNodes
            ],

            edges: [
                ...visibleEdges,
                ...aggregateEdges
            ]

        };
    }

    // =====================================================
    // LAYOUT ENGINE
    // =====================================================

    function getScalableLayout(elements) {

        const nodeCount = elements.nodes.length;

        return {

            name: "cose",

            animate: false,

            randomize: true,

            fit: true,

            padding: 90,

            nodeOverlap: 100,

            nodeDimensionsIncludeLabels: true,

            nodeRepulsion: function(node) {

                return 16000 +
                    Math.min(node.degree() * 1000, 20000);
            },

            idealEdgeLength: function(edge) {

                const degree =
                    edge.source().degree() +
                    edge.target().degree();

                return 110 +
                    Math.min(degree * 2, 100);
            },

            edgeElasticity: function() {
                return 100;
            },

            nestingFactor: 1.2,

            gravity: 0.15,

            componentSpacing: 150,

            numIter:
                nodeCount > 1500 ? 350 :
                nodeCount > 700 ? 500 :
                nodeCount > 300 ? 700 :
                1000,

            initialTemp: 200,

            coolingFactor: 0.95,

            minTemp: 1,

            tile: true,

            tilingPaddingVertical: 50,

            tilingPaddingHorizontal: 50
        };
    }

    // =====================================================
    // COLLISION DETECTION
    // =====================================================

    function resolveNodeOverlaps() {

        if (!graphInstance) return;

        const nodes = graphInstance.nodes().toArray();

        if (nodes.length <= 1) return;

        const GAP = 24;

        const CELL_SIZE = 180;

        const MAX_ITERATIONS = 80;

        function getBounds(node) {

            return {

                x: node.position("x"),

                y: node.position("y"),

                width: node.width(),

                height: node.height()

            };
        }

        function buildSpatialGrid() {

            const grid = new Map();

            nodes.forEach((node, index) => {

                const pos = node.position();

                const col = Math.floor(pos.x / CELL_SIZE);

                const row = Math.floor(pos.y / CELL_SIZE);

                const key = `${col},${row}`;

                if (!grid.has(key)) {
                    grid.set(key, []);
                }

                grid.get(key).push(index);
            });

            return grid;
        }

        function resolvePair(a, b) {

            const A = getBounds(a);

            const B = getBounds(b);

            const dx = B.x - A.x;

            const dy = B.y - A.y;

            const overlapX =
                (A.width + B.width) / 2 +
                GAP -
                Math.abs(dx);

            const overlapY =
                (A.height + B.height) / 2 +
                GAP -
                Math.abs(dy);

            if (overlapX <= 0 || overlapY <= 0) {
                return false;
            }

            if (overlapX < overlapY) {

                const direction =
                    dx === 0
                        ? (a.id() < b.id() ? 1 : -1)
                        : Math.sign(dx);

                const movement = overlapX / 2 + 1;

                a.position({
                    x: A.x - direction * movement,
                    y: A.y
                });

                b.position({
                    x: B.x + direction * movement,
                    y: B.y
                });

            } else {

                const direction =
                    dy === 0
                        ? (a.id() < b.id() ? 1 : -1)
                        : Math.sign(dy);

                const movement = overlapY / 2 + 1;

                a.position({
                    x: A.x,
                    y: A.y - direction * movement
                });

                b.position({
                    x: B.x,
                    y: B.y + direction * movement
                });
            }

            return true;
        }

        for (
            let iteration = 0;
            iteration < MAX_ITERATIONS;
            iteration++
        ) {

            let collisionFound = false;

            const grid = buildSpatialGrid();

            nodes.forEach((node, index) => {

                const pos = node.position();

                const col = Math.floor(pos.x / CELL_SIZE);

                const row = Math.floor(pos.y / CELL_SIZE);

                for (let dx = -1; dx <= 1; dx++) {

                    for (let dy = -1; dy <= 1; dy++) {

                        const key = `${col + dx},${row + dy}`;

                        const neighbours = grid.get(key) || [];

                        neighbours.forEach(otherIndex => {

                            if (otherIndex <= index) return;

                            if (
                                resolvePair(
                                    node,
                                    nodes[otherIndex]
                                )
                            ) {
                                collisionFound = true;
                            }
                        });
                    }
                }
            });

            if (!collisionFound) {
                break;
            }
        }

        graphInstance.nodes().unlock();
    }

    // =====================================================
    // GRAPH STYLES
    // =====================================================

    function getGraphStyles() {

        return [

            {
                selector: "node",

                style: {

                    "background-color": "data(color)",

                    "label": "data(label)",

                    "color": "#ffffff",

                    "font-size": 10,

                    "font-weight": 600,

                    "text-valign": "center",

                    "text-halign": "center",

                    "text-wrap": "wrap",

                    "text-max-width": 100,

                    "width": 70,

                    "height": 70,

                    "border-width": 2,

                    "border-color": "#ffffff",

                    "overlay-opacity": 0

                }
            },

            {
                selector: 'node[type = "FIR"]',

                style: {

                    "shape": "round-rectangle",

                    "width": 88,

                    "height": 54,

                    "font-size": 11

                }
            },

            {
                selector: 'node[type = "PERSON"]',

                style: {

                    "shape": "ellipse",

                    "width": 70,

                    "height": 70

                }
            },

            {
                selector: 'node[type = "VEHICLE"]',

                style: {

                    "shape": "diamond",

                    "width": 75,

                    "height": 75

                }
            },

            {
                selector: 'node[type = "EVIDENCE"]',

                style: {

                    "shape": "round-rectangle",

                    "width": 76,

                    "height": 60

                }
            },

            {
                selector: 'node[type = "STATION"]',

                style: {

                    "shape": "hexagon",

                    "width": 78,

                    "height": 68

                }
            },

            {
                selector: 'node[type = "EXTERNAL_FIR"]',

                style: {

                    "shape": "round-rectangle",

                    "width": 88,

                    "height": 54,

                    "border-style": "dashed",

                    "border-color": "#9b5960"

                }
            },

            {
                selector: 'node[type = "CLUSTER"]',

                style: {

                    "shape": "hexagon",

                    "background-color": "data(color)",

                    "border-width": 5,

                    "border-color": "#f0a52b",

                    "width": 125,

                    "height": 110,

                    "font-size": 12,

                    "font-weight": 700,

                    "text-wrap": "wrap",

                    "text-max-width": 110,

                    "color": "#ffffff"

                }
            },

            {
                selector: "edge",

                style: {

                    "width": 2,

                    "line-color": "#aebaca",

                    "curve-style": "bezier",

                    "target-arrow-shape": "none",

                    "opacity": 0.85

                }
            },

            {
                selector: 'edge[type = "CASE_LINK"][status = "ACCEPTED"]',

                style: {

                    "line-color": "#16866a",

                    "width": 3

                }
            },

            {
                selector: 'edge[type = "CASE_LINK"][status = "PENDING"]',

                style: {

                    "line-color": "#d58a22",

                    "line-style": "dashed",

                    "width": 2

                }
            },

            {
                selector: 'edge[type = "CASE_LINK"][status = "PROPOSED"]',

                style: {

                    "line-color": "#d58a22",

                    "line-style": "dashed",

                    "width": 2

                }
            },

            {
                selector: 'edge[type = "CASE_LINK"][status = "NEEDS_MORE_INFORMATION"]',

                style: {

                    "line-color": "#8055b5",

                    "line-style": "dashed",

                    "width": 2

                }
            },

            {
                selector: 'edge[isAggregate = true]',

                style: {

                    "width": 4,

                    "line-color": "#64748b",

                    "line-style": "dotted",

                    "opacity": 0.75,

                    "label": "data(label)",

                    "font-size": 9,

                    "color": "#475569",

                    "text-background-color": "#ffffff",

                    "text-background-opacity": 0.9,

                    "text-background-padding": 3

                }
            },

            {
                selector: ":selected",

                style: {

                    "border-width": 4,

                    "border-color": "#f0a52b",

                    "overlay-opacity": 0.12,

                    "overlay-color": "#f0a52b"

                }
            },

            {
                selector: ".search-match",

                style: {

                    "border-width": 5,

                    "border-color": "#f0a52b"

                }
            }

        ];
    }

    // =====================================================
    // CLUSTER GRAPH CONTROLS
    // =====================================================

    function createClusterControls() {

        if ($("clusterGraphControls")) {
            return;
        }

        graphCanvas.style.position = "relative";

        const controls = document.createElement("div");

        controls.id = "clusterGraphControls";

        controls.style.cssText = `
            position:absolute;
            top:12px;
            left:12px;
            z-index:20;
            display:flex;
            flex-wrap:wrap;
            gap:8px;
            align-items:center;
        `;

        controls.innerHTML = `

            <button type="button"
                    id="graphBackOverview"
                    class="btn btn-sm btn-dark">
                <i class="bi bi-diagram-3"></i>
                Overview
            </button>

            <span id="graphViewStatus"
                  class="badge text-bg-primary p-2">
                Graph View
            </span>

        `;

        graphCanvas.appendChild(controls);

        $("graphBackOverview").addEventListener(
            "click",
            showGraphOverview
        );
    }

    function updateClusterStatus() {

        const status = $("graphViewStatus");

        if (!status) return;

        const visibleCount = graphInstance
            ? graphInstance.nodes().filter(
                node => node.data("type") !== "CLUSTER"
            ).length
            : 0;

        const clusterCount = graphInstance
            ? graphInstance.nodes().filter(
                node => node.data("type") === "CLUSTER"
            ).length
            : 0;

        status.textContent = isClusterMode
            ? `${visibleCount} expanded | ${clusterCount} clusters`
            : "Complete Graph";
    }

    // =====================================================
    // GRAPH OVERVIEW
    // =====================================================

    function showGraphOverview() {

        if (!originalNodes.length) return;

        expandedNodeIds.clear();

        rebuildClusteredGraph();

        if (graphInstance) {
            graphInstance.fit(undefined, 70);
        }

        showAlert(
            "Graph overview restored. Click a cluster to explore its records.",
            "info"
        );
    }

    // =====================================================
    // GRAPH RENDERING
    // =====================================================

    function renderGraph(nodes, edges) {

        if (graphInstance) {

            graphInstance.destroy();

            graphInstance = null;
        }

        if (!nodes.length) {

            graphCanvas.innerHTML = `
                <div class="empty-state">
                    No graph relationships are available
                    for your account.
                </div>
            `;

            const info = $("selectedNodeInfo");

            if (info) {
                info.textContent =
                    "No graph nodes are currently available.";
            }

            return;
        }

        graphCanvas.innerHTML = "";

        graphInstance = cytoscape({

            container: graphCanvas,

            elements: [...nodes, ...edges],

            style: getGraphStyles(),

            layout: getScalableLayout({ nodes, edges }),

            minZoom: 0.12,

            maxZoom: 3,

            wheelSensitivity: 0.2,

            boxSelectionEnabled: true,

            selectionType: "single"

        });

        // -------------------------------------------------
        // CLUSTER CLICK
        // -------------------------------------------------

        graphInstance.on("tap", "node", event => {

            const node = event.target;

            const data = node.data();

            if (data.isCluster) {

                expandCluster(data.id);

                return;
            }

            showNodeDetails(node);

            // Double-click expands the actual neighbourhood.
            const now = Date.now();

            if (
                lastTappedNode === node.id() &&
                now - lastTapTime < 400
            ) {

                lastTappedNode = null;

                lastTapTime = 0;

                expandNode(node.id());

                return;
            }

            lastTappedNode = node.id();

            lastTapTime = now;
        });

        // -------------------------------------------------
        // EDGE CLICK
        // -------------------------------------------------

        graphInstance.on("tap", "edge", event => {

            const edge = event.target;

            const data = edge.data();

            if (data.isAggregate) {

                const container = $("selectedNodeInfo");

                if (container) {

                    container.innerHTML = `
                        <div class="component-card mt-3">

                            <div class="component-heading">
                                Aggregated Relationships
                            </div>

                            <div class="small">
                                <strong>Relationship count:</strong>
                                ${escapeHTML(data.count)}
                            </div>

                            <div class="small">
                                <strong>From:</strong>
                                ${escapeHTML(data.source)}
                            </div>

                            <div class="small">
                                <strong>To:</strong>
                                ${escapeHTML(data.target)}
                            </div>

                            <div class="small mt-2 text-muted">
                                Expand the related cluster to inspect
                                individual relationships.
                            </div>

                        </div>
                    `;
                }

                return;
            }

            showEdgeDetails(edge);
        });

        createClusterControls();

        updateClusterStatus();

        const info = $("selectedNodeInfo");

        if (info) {

            info.textContent = isClusterMode
                ? "Click a cluster to expand it. Double-click an FIR or Person node to explore related records."
                : "Select a graph node or relationship to view its details.";
        }

        graphInstance.one("layoutstop", () => {

            resolveNodeOverlaps();

            if (graphInstance) {
                graphInstance.fit(undefined, 70);
            }
        });
    }

    // =====================================================
    // REBUILD CLUSTERED GRAPH
    // =====================================================

    function rebuildClusteredGraph() {

        if (!originalNodes.length) return;

        let view;

        if (!isClusterMode) {

            view = {

                nodes: originalNodes,

                edges: originalEdges

            };

        } else {

            view = buildClusteredElements();

        }

        renderGraph(
            view.nodes,
            view.edges
        );

        applyGraphFilters();

        updateClusterStatus();
    }

    // =====================================================
    // SEARCH AND FILTER
    // =====================================================

    function applyGraphFilters() {

        if (!graphInstance) return;

        const searchText =
            ($("graphSearch")?.value || "")
                .trim()
                .toLowerCase();

        const selectedType =
            $("nodeTypeFilter")?.value || "ALL";

        currentSearch = searchText;

        currentNodeType = selectedType;

        graphInstance.elements().show();

        graphInstance.nodes().removeClass("search-match");

        graphInstance.nodes().forEach(node => {

            const type = normalizeType(
                node.data("originalType") || node.data("type")
            );

            const label = String(
                node.data("label") || ""
            ).toLowerCase();

            const typeMatches =
                selectedType === "ALL" ||
                type === normalizeType(selectedType);

            const searchMatches =
                !searchText ||
                label.includes(searchText);

            if (!typeMatches || !searchMatches) {

                node.hide();

            } else if (searchText) {

                node.addClass("search-match");
            }
        });

        graphInstance.edges().forEach(edge => {

            if (
                edge.source().hidden() ||
                edge.target().hidden()
            ) {
                edge.hide();
            }
        });
    }

    // =====================================================
    // LOAD GRAPH ANALYSIS
    // =====================================================

    async function loadGraphAnalysis() {

        if (isLoading) return;

        isLoading = true;

        clearAlert();

        analyzeBtn.disabled = true;

        refreshBtn.disabled = true;

        analyzeBtn.innerHTML = `
            <span class="spinner-border spinner-border-sm me-2"></span>
            Analyzing...
        `;

        try {

            const params = new URLSearchParams();

            params.set(
                "include_pending",
                includePending.checked ? "true" : "false"
            );

            if (startFirSelect.value) {

                params.set(
                    "start_fir_id",
                    startFirSelect.value
                );
            }

            const response = await apiRequest(
                `${API_ENDPOINT}?${params.toString()}`
            );

            if (
                response?.status !== "success" ||
                !response.analysis
            ) {

                throw new Error(
                    "Invalid graph analysis response."
                );
            }

            const data = response.analysis;

            const normalized = normalizeGraphData(data);

            const nodes = normalized.nodes;

            const edges = normalized.edges;

            latestGraphData = data;

            // Preserve original graph.
            initializeGraphModel(nodes, edges);

            // Populate FIR dropdown.
            populateFirOptions(nodes);

            // Statistics use complete graph data.
            updateStatistics(data, nodes, edges);

            // Initialize graph display.
            if (isClusterMode) {

                buildInitialExpansion();

                rebuildClusteredGraph();

                showAlert(
                    `Large graph detected: ${nodes.length} nodes and ${edges.length} relationships. Clustered visualization enabled. Click clusters to explore.`,
                    "info"
                );

            } else {

                expandedNodeIds = new Set(
                    nodes.map(node => node.data.id)
                );

                rebuildClusteredGraph();
            }

            // Original algorithm outputs.
            renderTraversal(
                "bfsOutput",
                data.bfs,
                "Select a starting FIR to run BFS."
            );

            renderTraversal(
                "dfsOutput",
                data.dfs,
                "Select a starting FIR to run DFS."
            );

            renderComponents(
                data.connected_components ??
                data.components
            );

            renderArticulationPoints(
                data.articulation_points
            );

            renderBridges(
                data.bridges
            );

            applyGraphFilters();

            if (data.message) {
                showAlert(data.message, "info");
            }

            if (!nodes.length) {

                showAlert(
                    "No graph data is currently available for your authorized account.",
                    "warning"
                );
            }

        } catch (error) {

            console.error(
                "Graph Analysis Error:",
                error
            );

            if (graphInstance) {

                graphInstance.destroy();

                graphInstance = null;
            }

            latestGraphData = null;

            originalNodes = [];

            originalEdges = [];

            nodeMap.clear();

            adjacencyMap.clear();

            expandedNodeIds.clear();

            graphCanvas.innerHTML = `
                <div class="empty-state">
                    Graph data could not be loaded.
                </div>
            `;

            resetStatistics();

            setAlgorithmMessage(
                "Analysis unavailable."
            );

            showAlert(
                `Graph analysis failed: ${error.message}`
            );

        } finally {

            isLoading = false;

            analyzeBtn.disabled = false;

            refreshBtn.disabled = false;

            analyzeBtn.innerHTML = `
                <i class="bi bi-cpu me-1"></i>
                Analyze Graph
            `;
        }
    }

    // =====================================================
    // GRAPH TOOLBAR
    // =====================================================

    $("fitBtn")?.addEventListener("click", () => {

        if (graphInstance) {
            graphInstance.fit(undefined, 70);
        }
    });

    $("layoutBtn")?.addEventListener("click", () => {

        if (!graphInstance) return;

        const layout = graphInstance.layout(
            getScalableLayout({
                nodes: graphInstance.nodes().toArray(),
                edges: graphInstance.edges().toArray()
            })
        );

        layout.one("layoutstop", () => {

            resolveNodeOverlaps();

            graphInstance.fit(undefined, 70);
        });

        layout.run();
    });

    // =====================================================
    // EXPORT PNG
    // =====================================================

    $("exportBtn")?.addEventListener("click", () => {

        if (
            !graphInstance ||
            graphInstance.nodes().length === 0
        ) {

            showAlert(
                "There is no graph available to export.",
                "warning"
            );

            return;
        }

        try {

            const png = graphInstance.png({

                output: "blob",

                full: true,

                scale: 2,

                bg: "#ffffff"

            });

            const url = URL.createObjectURL(png);

            const link = document.createElement("a");

            link.href = url;

            link.download =
                "police-investigation-graph.png";

            document.body.appendChild(link);

            link.click();

            link.remove();

            setTimeout(() => {

                URL.revokeObjectURL(url);

            }, 1000);

        } catch (error) {

            console.error(
                "Graph PNG Export Error:",
                error
            );

            showAlert(
                "Unable to export the graph as PNG."
            );
        }
    });

    // =====================================================
    // RESET FILTERS
    // =====================================================

    $("resetFilterBtn")?.addEventListener("click", () => {

        if ($("graphSearch")) {
            $("graphSearch").value = "";
        }

        if ($("nodeTypeFilter")) {
            $("nodeTypeFilter").value = "ALL";
        }

        applyGraphFilters();

        if (graphInstance) {
            graphInstance.fit(undefined, 70);
        }
    });

    // =====================================================
    // SEARCH EVENTS
    // =====================================================

    $("graphSearch")?.addEventListener(
        "input",
        applyGraphFilters
    );

    $("nodeTypeFilter")?.addEventListener(
        "change",
        applyGraphFilters
    );

    // =====================================================
    // MAIN EVENTS
    // =====================================================

    analyzeBtn.addEventListener(
        "click",
        loadGraphAnalysis
    );

    refreshBtn.addEventListener(
        "click",
        loadGraphAnalysis
    );

    // =====================================================
    // FIR SELECTION CHANGE
    // =====================================================

    startFirSelect.addEventListener("change", () => {

        if (!originalNodes.length) return;

        if (isClusterMode) {

            buildInitialExpansion();

            rebuildClusteredGraph();

        }

    });

    // =====================================================
    // LOGOUT
    // =====================================================

    $("logoutBtn")?.addEventListener("click", event => {

        event.preventDefault();

        sessionStorage.clear();

        window.location.replace("/");
    });

    // =====================================================
    // INITIALIZATION
    // =====================================================

    resetStatistics();

    setAlgorithmMessage(
        "Loading graph analysis..."
    );

    loadGraphAnalysis();

});
