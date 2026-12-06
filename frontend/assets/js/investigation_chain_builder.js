
"use strict";

/* =========================================================
   POLICE CASE SYSTEM
   Investigation Chain Builder
   File: frontend/assets/js/investigation_chain_builder.js

   Features:
   1. Automatic investigation chain generation
   2. Selected FIR graph rendering
   3. Pending candidate review
   4. Verify / Reject candidate links
   5. Graph refresh after review
   6. Prevent stale requests from overwriting current FIR
========================================================= */

const API = "/api/investigation-intelligence";

/* -------------------- DOM ELEMENTS -------------------- */

const firSelect = document.getElementById("firSelect");
const graphElement = document.getElementById("graph");
const candidateList = document.getElementById("candidateList");

const nodeCountElement = document.getElementById("nodeCount");
const edgeCountElement = document.getElementById("edgeCount");
const pendingCountElement = document.getElementById("pendingCount");
const refreshBtn = document.getElementById("refreshBtn");

/* -------------------- STATE -------------------- */

let cy = null;
let currentFirId = null;
let currentLinks = [];
let currentBuildResult = null;

let selectionRequestId = 0;
let graphRequestId = 0;
let reviewInProgress = false;

/* -------------------- AUTHENTICATION -------------------- */

function getToken() {
    return (
        sessionStorage.getItem("access_token") ||
        sessionStorage.getItem("token") ||
        localStorage.getItem("access_token") ||
        localStorage.getItem("token")
    );
}

async function api(url, options = {}) {
    const token = getToken();

    if (!token) {
        window.location.href = "/pages/login.html";
        throw new Error("Authentication required.");
    }

    const response = await fetch(url, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            "Authorization": `Bearer ${token}`,
            ...(options.headers || {})
        }
    });

    if (response.status === 401) {
        window.location.href = "/pages/login.html";
        throw new Error("Session expired. Please login again.");
    }

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        const detail = data.detail;

        throw new Error(
            typeof detail === "string"
                ? detail
                : "Request failed. Please try again."
        );
    }

    return data;
}

/* -------------------- UTILITIES -------------------- */

function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[char]);
}

function showMessage(message, type = "info") {
    candidateList.innerHTML = `
        <div class="alert alert-${escapeHtml(type)}">
            ${escapeHtml(message)}
        </div>
    `;
}

function showLoading(message = "Building automatic investigation chain...") {
    candidateList.innerHTML = `
        <div class="text-center py-4">
            <div class="spinner-border text-primary" role="status"></div>
            <p class="muted mt-2">${escapeHtml(message)}</p>
        </div>
    `;
}

function setCount(element, value) {
    if (element) {
        element.textContent = String(value ?? 0);
    }
}

function getNodeData(item) {
    return item && item.data ? item.data : item;
}

function getFirIdFromNode(node) {
    const data = getNodeData(node) || {};

    return Number(
        data.fir_id ??
        data.id ??
        data.entity_id ??
        0
    );
}

/* -------------------- GRAPH CLEANUP -------------------- */

function destroyGraph() {
    if (cy) {
        cy.destroy();
        cy = null;
    }

    if (graphElement) {
        graphElement.innerHTML = "";
    }

    setCount(nodeCountElement, 0);
    setCount(edgeCountElement, 0);
}

function clearCurrentSelection() {
    destroyGraph();

    currentLinks = [];
    currentBuildResult = null;

    setCount(pendingCountElement, 0);

    if (candidateList) {
        candidateList.innerHTML = "";
    }
}

/* -------------------- LOAD ACCESSIBLE FIRS -------------------- */

async function loadFirs() {
    const data = await api(`${API}/firs`);

    const items = Array.isArray(data.items) ? data.items : [];

    firSelect.innerHTML = "";

    if (items.length === 0) {
        firSelect.innerHTML = `
            <option value="">No accessible FIRs</option>
        `;

        clearCurrentSelection();
        showMessage("No accessible FIRs found.", "warning");
        return;
    }

    items.forEach(fir => {
        const option = document.createElement("option");

        option.value = String(fir.id);

        option.textContent =
            `${fir.fir_number || "FIR"} — ${fir.title || "Untitled Case"}`;

        firSelect.appendChild(option);
    });

    const queryFir = new URLSearchParams(location.search).get("fir_id");

    if (
        queryFir &&
        items.some(item => String(item.id) === String(queryFir))
    ) {
        firSelect.value = String(queryFir);
    } else {
        firSelect.value = String(items[0].id);
    }

    await selectFir(firSelect.value);
}

/* -------------------- SELECT FIR -------------------- */

async function selectFir(firId) {
    if (!firId) return;

    const selectedId = Number(firId);

    if (!Number.isInteger(selectedId) || selectedId <= 0) {
        showMessage("Invalid FIR selected.", "danger");
        return;
    }

    /*
       Each selection gets a new request ID.
       Older requests cannot overwrite the new selection.
    */

    const requestId = ++selectionRequestId;

    currentFirId = selectedId;

    clearCurrentSelection();

    showLoading();

    try {
        /*
           STEP 1:
           Build automatic suggestions for selected FIR.
        */

        const buildResult = await api(
            `${API}/chain/build/${selectedId}?min_score=35`,
            {
                method: "POST"
            }
        );

        if (requestId !== selectionRequestId) return;

        currentBuildResult = buildResult;

        /*
           STEP 2:
           Load selected FIR graph.
           Backend must return:
           - Selected FIR
           - Its own entity nodes
           - VERIFIED linked FIRs and their entities only
        */

        await loadGraph(requestId);

        if (requestId !== selectionRequestId) return;

        /*
           STEP 3:
           Pending suggestions are taken from build response.
           They must not be taken from the verified-only graph.
        */

        renderReviewQueue(buildResult);

    } catch (error) {
        if (requestId !== selectionRequestId) return;

        destroyGraph();
        showMessage(error.message, "danger");
    }
}

/* -------------------- GRAPH DATA VALIDATION -------------------- */

function validateGraphData(data) {
    const rawNodes = Array.isArray(data.nodes) ? data.nodes : [];
    const rawEdges = Array.isArray(data.edges) ? data.edges : [];

    const nodes = [];
    const allowedIds = new Set();

    rawNodes.forEach(node => {
        if (!node || !node.data || node.data.id === undefined) {
            return;
        }

        const id = String(node.data.id);

        if (!id || allowedIds.has(id)) {
            return;
        }

        allowedIds.add(id);
        nodes.push(node);
    });

    /*
       An edge is valid only when both endpoints
       exist in the returned graph node set.
    */

    const safeEdges = rawEdges.filter(edge => {
        if (!edge || !edge.data) return false;

        const source = String(edge.data.source ?? "");
        const target = String(edge.data.target ?? "");

        return (
            allowedIds.has(source) &&
            allowedIds.has(target)
        );
    });

    return {
        nodes,
        edges: safeEdges
    };
}

/* -------------------- LOAD GRAPH -------------------- */

async function loadGraph(parentRequestId = selectionRequestId) {
    if (!currentFirId) return;

    const firId = currentFirId;
    const graphId = ++graphRequestId;

    const data = await api(
        `${API}/chain/graph/${firId}`
    );

    /*
       Ignore outdated graph responses.
    */

    if (
        parentRequestId !== selectionRequestId ||
        graphId !== graphRequestId ||
        firId !== currentFirId
    ) {
        return;
    }

    const graph = validateGraphData(data);

    destroyGraph();

    setCount(nodeCountElement, graph.nodes.length);
    setCount(edgeCountElement, graph.edges.length);

    if (graph.nodes.length === 0) {
        graphElement.innerHTML = `
            <div class="text-center text-muted py-5">
                No graph data available for this FIR.
            </div>
        `;
        return;
    }

    cy = cytoscape({
        container: graphElement,

        elements: [
            ...graph.nodes,
            ...graph.edges
        ],

        layout: {
            name: "cose",
            animate: true,
            animationDuration: 500,
            fit: true,
            padding: 45,
            nodeRepulsion: 7000,
            idealEdgeLength: 130,
            gravity: 0.25
        },

        minZoom: 0.25,
        maxZoom: 3,
        wheelSensitivity: 0.2,

        style: [
            {
                selector: "node",
                style: {
                    "label": "data(label)",
                    "font-size": 11,
                    "text-wrap": "wrap",
                    "text-max-width": 100,
                    "text-valign": "center",
                    "text-halign": "center",
                    "background-color": "#2457d6",
                    "color": "#172033",
                    "width": 48,
                    "height": 48,
                    "border-width": 2,
                    "border-color": "#ffffff"
                }
            },

            {
                selector: 'node[type="FIR"]',
                style: {
                    "background-color": "#2457d6",
                    "color": "#ffffff",
                    "shape": "round-rectangle",
                    "width": 105,
                    "height": 58,
                    "font-weight": "bold"
                }
            },

            {
                selector: 'node[type="PERSON"]',
                style: {
                    "background-color": "#16a36a",
                    "shape": "ellipse",
                    "color": "#ffffff"
                }
            },

            {
                selector: 'node[type="VEHICLE"]',
                style: {
                    "background-color": "#f0a52b",
                    "shape": "diamond",
                    "color": "#172033"
                }
            },

            {
                selector: 'node[type="EVIDENCE"]',
                style: {
                    "background-color": "#8b5cf6",
                    "shape": "hexagon",
                    "color": "#ffffff"
                }
            },

            {
                selector: 'node[selected = true]',
                style: {
                    "border-width": 5,
                    "border-color": "#0c1630"
                }
            },

            {
                selector: "edge",
                style: {
                    "width": 2,
                    "line-color": "#9aa8bc",
                    "target-arrow-color": "#9aa8bc",
                    "target-arrow-shape": "triangle",
                    "curve-style": "bezier",
                    "label": "data(label)",
                    "font-size": 9,
                    "text-background-color": "#ffffff",
                    "text-background-opacity": 1,
                    "text-background-padding": 3
                }
            }
        ]
    });

    /*
       Clicking a VERIFIED linked FIR changes the main
       selection to that FIR, if it exists in the selector.
    */

    cy.on("tap", "node", event => {
        const nodeData = event.target.data();

        if (nodeData.type !== "FIR") return;

        const clickedFirId = Number(nodeData.fir_id);

        if (
            !clickedFirId ||
            clickedFirId === currentFirId
        ) {
            return;
        }

        const optionExists = Array.from(firSelect.options)
            .some(option => Number(option.value) === clickedFirId);

        if (!optionExists) {
            return;
        }

        firSelect.value = String(clickedFirId);
        selectFir(clickedFirId);
    });
}

/* =========================================================
   PENDING REVIEW QUEUE

   IMPORTANT:
   The graph endpoint is expected to return VERIFIED links
   only. Therefore PENDING suggestions must come from the
   automatic chain-build response.

   This parser supports common response structures:
   - suggestions
   - candidates
   - links
   - items
   - nested data/results
========================================================= */

function extractCandidateArray(payload) {
    if (Array.isArray(payload)) {
        return payload;
    }

    if (!payload || typeof payload !== "object") {
        return [];
    }

    const possibleKeys = [
        "suggestions",
        "candidates",
        "pending_links",
        "links",
        "items",
        "results"
    ];

    for (const key of possibleKeys) {
        if (Array.isArray(payload[key])) {
            return payload[key];
        }
    }

    if (payload.data && typeof payload.data === "object") {
        const nested = extractCandidateArray(payload.data);

        if (nested.length) return nested;
    }

    if (payload.result && typeof payload.result === "object") {
        const nested = extractCandidateArray(payload.result);

        if (nested.length) return nested;
    }

    return [];
}

function normaliseCandidate(item) {
    const data = item && item.data ? item.data : item || {};

    const target =
        data.target_fir ||
        data.candidate_fir ||
        data.related_fir ||
        data.fir ||
        data.target ||
        {};

    const targetData = target && target.data ? target.data : target;

    const linkId = Number(
        data.link_id ??
        data.id ??
        data.chain_link_id ??
        0
    );

    const targetFirId = Number(
        data.target_fir_id ??
        data.candidate_fir_id ??
        data.related_fir_id ??
        data.fir_id ??
        targetData.id ??
        targetData.fir_id ??
        0
    );

    const firNumber =
        data.target_fir_number ||
        data.fir_number ||
        targetData.fir_number ||
        "";

    const title =
        data.target_title ||
        data.title ||
        targetData.title ||
        targetData.name ||
        "";

    const label =
        data.target_label ||
        data.label ||
        targetData.label ||
        (
            firNumber
                ? `FIR ${firNumber}`
                : targetFirId
                    ? `FIR #${targetFirId}`
                    : "Related FIR"
        );

    const score = Number(
        data.score ??
        data.similarity_score ??
        data.match_score ??
        0
    );

    return {
        linkId,
        targetFirId,
        label,
        firNumber,
        title,
        score,
        status: String(
            data.review_status ||
            data.status ||
            "PENDING"
        ).toUpperCase(),
        description:
            data.description ||
            data.reason ||
            data.match_reason ||
            data.label ||
            "Automatic investigation match"
    };
}

function renderReviewQueue(buildResult) {
    const rawCandidates = extractCandidateArray(buildResult);

    const candidates = rawCandidates
        .map(normaliseCandidate)
        .filter(item =>
            item.linkId > 0 &&
            item.status === "PENDING"
        );

    /*
       Avoid duplicate link cards.
    */

    const uniqueCandidates = Array.from(
        new Map(
            candidates.map(item => [item.linkId, item])
        ).values()
    );

    currentLinks = uniqueCandidates;

    setCount(
        pendingCountElement,
        uniqueCandidates.length
    );

    const reviewBadge = document.getElementById("reviewQueueBadge");

if (reviewBadge) {
    reviewBadge.textContent = `${uniqueCandidates.length} Pending`;
}

    if (uniqueCandidates.length === 0) {
        candidateList.innerHTML = `
            <div class="text-center py-4">
                <i class="bi bi-check-circle fs-2 text-success"></i>
                <p class="mt-2 mb-0">
                    No pending suggestions for this FIR.
                </p>
                <small class="text-muted">
                    New candidates will appear here when returned
                    by the automatic chain builder.
                </small>
            </div>
        `;

        return;
    }

    candidateList.innerHTML = uniqueCandidates.map(candidate => {
        const safeLabel = escapeHtml(candidate.label);
        const safeDescription = escapeHtml(candidate.description);
        const safeScore = Number.isFinite(candidate.score)
            ? candidate.score.toFixed(2)
            : "0.00";

        return `
            <div class="candidate" data-link-id="${candidate.linkId}">

                <div class="d-flex flex-wrap justify-content-between gap-2">

                    <div>
                        <div class="fw-bold">
                            ${safeLabel}
                        </div>

                        <div class="small muted">
                            Candidate relationship
                        </div>
                    </div>

                    <div class="text-end">
                        <div class="score">
                            ${safeScore}%
                        </div>

                        <span class="status">
                            PENDING REVIEW
                        </span>
                    </div>

                </div>

                <div class="small muted mt-2">
                    ${safeDescription}
                </div>

                <div class="d-flex gap-2 mt-3">

                    <button
                        type="button"
                        class="btn btn-success btn-sm"
                        onclick="reviewLink(${candidate.linkId}, 'VERIFIED')">

                        <i class="bi bi-check-lg"></i>
                        Verify

                    </button>

                    <button
                        type="button"
                        class="btn btn-outline-danger btn-sm"
                        onclick="reviewLink(${candidate.linkId}, 'REJECTED')">

                        <i class="bi bi-x-lg"></i>
                        Reject

                    </button>

                </div>

            </div>
        `;
    }).join("");
}

/* -------------------- REVIEW LINK -------------------- */

async function reviewLink(linkId, status) {
    if (reviewInProgress) return;

    const numericLinkId = Number(linkId);

    if (!Number.isInteger(numericLinkId) || numericLinkId <= 0) {
        alert("Invalid investigation link.");
        return;
    }

    if (!["VERIFIED", "REJECTED"].includes(status)) {
        alert("Invalid review status.");
        return;
    }

    let remarks = "";

    if (status === "REJECTED") {
        remarks = prompt("Enter rejection remarks:");

        if (remarks === null) return;

        remarks = remarks.trim();

        if (!remarks) {
            alert("Rejection remarks are required.");
            return;
        }
    }

    const selectedFirAtReview = currentFirId;
    const selectionAtReview = selectionRequestId;

    reviewInProgress = true;

    try {
        await api(`${API}/chain/${numericLinkId}/review`, {
            method: "PATCH",
            body: JSON.stringify({
                review_status: status,
                review_remarks: remarks
            })
        });

        /*
           If the user changed FIR while the review request
           was running, do not refresh the wrong FIR.
        */

        if (
            currentFirId !== selectedFirAtReview ||
            selectionRequestId !== selectionAtReview
        ) {
            return;
        }

        /*
           Remove reviewed candidate immediately.
        */

        currentLinks = currentLinks.filter(
            item => item.linkId !== numericLinkId
        );

        /*
           Refresh verified graph.
           The backend should now include the FIR only
           when the review status is VERIFIED.
        */

        await loadGraph(selectionAtReview);

        /*
           Refresh pending queue from the latest build response.
           Remove the reviewed item locally because the old
           build response may still contain it.
        */

        currentBuildResult = removeCandidateFromBuildResult(
            currentBuildResult,
            numericLinkId
        );

        renderReviewQueue(currentBuildResult);

        if (status === "VERIFIED") {
            console.info(
                `Investigation link ${numericLinkId} verified.`
            );
        }

    } catch (error) {
        alert(error.message);
    } finally {
        reviewInProgress = false;
    }
}

/* -------------------- REMOVE REVIEWED CANDIDATE -------------------- */

function removeCandidateFromBuildResult(payload, linkId) {
    if (Array.isArray(payload)) {
        return payload.filter(item => {
            const data = item && item.data ? item.data : item;

            return Number(
                data.link_id ??
                data.id ??
                data.chain_link_id ??
                0
            ) !== linkId;
        });
    }

    if (!payload || typeof payload !== "object") {
        return payload;
    }

    const result = { ...payload };

    const keys = [
        "suggestions",
        "candidates",
        "pending_links",
        "links",
        "items",
        "results"
    ];

    keys.forEach(key => {
        if (Array.isArray(result[key])) {
            result[key] = result[key].filter(item => {
                const data = item && item.data ? item.data : item;

                return Number(
                    data.link_id ??
                    data.id ??
                    data.chain_link_id ??
                    0
                ) !== linkId;
            });
        }
    });

    if (result.data && typeof result.data === "object") {
        result.data = removeCandidateFromBuildResult(
            result.data,
            linkId
        );
    }

    if (result.result && typeof result.result === "object") {
        result.result = removeCandidateFromBuildResult(
            result.result,
            linkId
        );
    }

    return result;
}

/* -------------------- EVENT LISTENERS -------------------- */

firSelect.addEventListener("change", () => {
    selectFir(firSelect.value);
});

if (refreshBtn) {
    refreshBtn.addEventListener("click", () => {
        selectFir(firSelect.value);
    });
}

/* -------------------- GLOBAL REVIEW FUNCTION -------------------- */

window.reviewLink = reviewLink;

/* -------------------- INITIALISE -------------------- */

loadFirs().catch(error => {
    destroyGraph();
    showMessage(error.message, "danger");
});

pendingCountElement