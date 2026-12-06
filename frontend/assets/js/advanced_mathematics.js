
"use strict";

/* ============================================================
   POLICE CASE INTELLIGENCE SYSTEM
   MODULE: INVESTIGATION INTELLIGENCE HUB

   Features:
   1. Investigation Chain Builder
   2. Investigation Timeline

   Backend:
   /api/investigation-intelligence

   Authentication:
   sessionStorage.access_token
============================================================ */

(function () {
    "use strict";

    // --------------------------------------------------------
    // CONFIGURATION
    // --------------------------------------------------------

    const API_BASE = "/api/investigation-intelligence";

    const state = {
        selectedFirId: null,
        selectedFir: null,
        nodes: [],
        edges: [],
        events: [],
        graph: null,
        reviewModal: null,
        loading: false
    };

    // --------------------------------------------------------
    // DOM HELPERS
    // --------------------------------------------------------

    const $ = (id) => document.getElementById(id);

    function escapeHtml(value) {
        return String(value ?? "").replace(/[&<>"']/g, function (char) {
            const entities = {
                "&": "&amp;",
                "<": "&lt;",
                ">": "&gt;",
                '"': "&quot;",
                "'": "&#039;"
            };

            return entities[char];
        });
    }

    function selectedFirId() {
        const value = $("firSelector")?.value;
        return value ? Number(value) : null;
    }

    function getToken() {
        return sessionStorage.getItem("access_token");
    }

    function getAuthorizationHeader() {
        const token = getToken();

        if (!token) {
            return {};
        }

        let tokenType = sessionStorage.getItem("token_type") || "Bearer";

        tokenType = tokenType.trim();

        if (!tokenType) {
            tokenType = "Bearer";
        }

        return {
            Authorization: `${tokenType} ${token}`
        };
    }

    function showAlert(message, type = "success") {
        const area = $("alertArea");

        if (!area) {
            return;
        }

        const allowedTypes = [
            "success",
            "danger",
            "warning",
            "info"
        ];

        if (!allowedTypes.includes(type)) {
            type = "info";
        }

        area.innerHTML = `
            <div class="alert alert-${type} alert-dismissible fade show shadow-sm"
                 role="alert">
                ${escapeHtml(message)}
                <button type="button"
                        class="btn-close"
                        data-bs-dismiss="alert"
                        aria-label="Close"></button>
            </div>
        `;

        window.setTimeout(() => {
            const alert = area.querySelector(".alert");

            if (alert && window.bootstrap) {
                const instance = bootstrap.Alert.getOrCreateInstance(alert);
                instance.close();
            }
        }, 5000);
    }

    function setButtonLoading(button, loading, loadingText = "Please wait...") {
        if (!button) {
            return;
        }

        if (loading) {
            if (!button.dataset.originalHtml) {
                button.dataset.originalHtml = button.innerHTML;
            }

            button.disabled = true;
            button.innerHTML = `
                <span class="spinner-border spinner-border-sm me-2"
                      aria-hidden="true"></span>
                ${escapeHtml(loadingText)}
            `;
        } else {
            button.disabled = false;

            if (button.dataset.originalHtml) {
                button.innerHTML = button.dataset.originalHtml;
                delete button.dataset.originalHtml;
            }
        }
    }

    function setPanelLoading(panelId, loading) {
        const panel = $(panelId);

        if (!panel) {
            return;
        }

        panel.classList.toggle("ii-loading", Boolean(loading));
    }

    // --------------------------------------------------------
    // API HELPER
    // --------------------------------------------------------

    async function apiRequest(path, options = {}) {
        const method = options.method || "GET";

        const headers = {
            ...getAuthorizationHeader(),
            ...(options.headers || {})
        };

        let body = options.body;

        if (body !== undefined && body !== null && typeof body !== "string") {
            headers["Content-Type"] = "application/json";
            body = JSON.stringify(body);
        }

        let response;

        try {
            response = await fetch(`${API_BASE}${path}`, {
                method,
                headers,
                body
            });
        } catch (error) {
            throw new Error(
                "Unable to connect to the application server. Check whether the backend is running."
            );
        }

        const contentType = response.headers.get("content-type") || "";

        let result;

        if (contentType.includes("application/json")) {
            result = await response.json();
        } else {
            result = await response.text();
        }

        if (!response.ok) {
            if (response.status === 401) {
                throw new Error(
                    "Your session has expired. Please log in again."
                );
            }

            if (response.status === 403) {
                throw new Error(
                    "You do not have permission to perform this action."
                );
            }

            let message = "Something went wrong.";

            if (result && typeof result === "object") {
                message = result.detail || result.message || message;
            } else if (typeof result === "string" && result.trim()) {
                message = result;
            }

            throw new Error(message);
        }

        return result;
    }

    // --------------------------------------------------------
    // DATE HELPERS
    // --------------------------------------------------------

    function formatDate(value) {
        if (!value) {
            return "Date unavailable";
        }

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return "Invalid date";
        }

        return date.toLocaleString("en-IN", {
            day: "2-digit",
            month: "short",
            year: "numeric",
            hour: "2-digit",
            minute: "2-digit",
            hour12: true
        });
    }

    function formatDateOnly(value) {
        if (!value) {
            return "Date unavailable";
        }

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return "Invalid date";
        }

        return date.toLocaleDateString("en-IN", {
            day: "2-digit",
            month: "short",
            year: "numeric"
        });
    }

    // --------------------------------------------------------
    // STATUS HELPERS
    // --------------------------------------------------------

    function statusClass(status) {
        const value = String(status || "").toUpperCase();

        if (value === "VERIFIED") {
            return "status-verified";
        }

        if (value === "REJECTED") {
            return "status-rejected";
        }

        return "status-pending";
    }

    function statusBadge(status) {
        const value = String(status || "PENDING").toUpperCase();

        return `
            <span class="ii-status ${statusClass(value)}">
                ${escapeHtml(value)}
            </span>
        `;
    }

    // --------------------------------------------------------
    // INITIALIZATION
    // --------------------------------------------------------

    document.addEventListener("DOMContentLoaded", initialize);

    async function initialize() {
        bindTabs();
        bindEvents();

        if (!window.bootstrap) {
            console.error("Bootstrap JavaScript is not loaded.");
        } else {
            state.reviewModal = new bootstrap.Modal(
                $("reviewModal")
            );
        }

        if (!window.cytoscape) {
            showAlert(
                "Cytoscape library could not be loaded. Check your internet connection.",
                "danger"
            );
            return;
        }

        if (!getToken()) {
            showAlert(
                "Login session not found. Please log in again.",
                "warning"
            );
        }

        initializeEmptyGraph();
        await loadAccessibleFirs();
    }

    // --------------------------------------------------------
    // TAB NAVIGATION
    // --------------------------------------------------------

    function bindTabs() {
        document.querySelectorAll(".ii-tab").forEach((button) => {
            button.addEventListener("click", () => {
                const panelId = button.dataset.panel;

                document.querySelectorAll(".ii-tab").forEach((tab) => {
                    tab.classList.remove("active");
                });

                document.querySelectorAll(".ii-panel").forEach((panel) => {
                    panel.classList.remove("active");
                });

                button.classList.add("active");

                const panel = $(panelId);

                if (panel) {
                    panel.classList.add("active");
                }

                if (panelId === "chainPanel" && state.graph) {
                    window.setTimeout(() => {
                        state.graph.resize();
                        state.graph.fit(undefined, 35);
                    }, 100);
                }

                if (panelId === "timelinePanel" && state.selectedFirId) {
                    loadTimeline();
                }
            });
        });
    }

    // --------------------------------------------------------
    // EVENT BINDINGS
    // --------------------------------------------------------

    function bindEvents() {
        $("firSelector")?.addEventListener("change", async () => {
            const id = selectedFirId();

            state.selectedFirId = id;

            if (!id) {
                state.selectedFir = null;
                resetModuleData();
                return;
            }

            const option = $("firSelector").selectedOptions[0];

            state.selectedFir = {
                id,
                fir_number: option?.dataset.firNumber || "",
                title: option?.dataset.title || ""
            };

            await loadSelectedFir();
        });

        $("refreshGraphBtn")?.addEventListener("click", loadChainGraph);

        $("refreshTimelineBtn")?.addEventListener("click", loadTimeline);

        $("chainForm")?.addEventListener("submit", createChainLink);

        $("timelineForm")?.addEventListener("submit", createTimelineEvent);

        $("reviewForm")?.addEventListener("submit", submitReview);

        $("linkStatusFilter")?.addEventListener("change", renderRelationshipTable);

        $("relationshipTableBody")?.addEventListener("click", handleRelationshipAction);
    }

    // --------------------------------------------------------
    // LOAD ACCESSIBLE FIRS
    // --------------------------------------------------------

    async function loadAccessibleFirs() {
        const selector = $("firSelector");

        if (!selector) {
            return;
        }

        selector.innerHTML = `<option value="">Loading FIRs...</option>`;

        try {
            const result = await apiRequest("/firs");

            const firs = Array.isArray(result.firs) ? result.firs : [];

            selector.innerHTML = `<option value="">Select FIR</option>`;

            firs.forEach((fir) => {
                const option = document.createElement("option");

                option.value = fir.id;
                option.textContent = `${fir.fir_number} — ${fir.title || "Untitled FIR"}`;

                option.dataset.firNumber = fir.fir_number || "";
                option.dataset.title = fir.title || "";

                selector.appendChild(option);
            });

            if (firs.length === 0) {
                selector.innerHTML = `
                    <option value="">No accessible FIRs found</option>
                `;

                showAlert(
                    "No FIR records are currently available for your account.",
                    "info"
                );

                resetModuleData();
                return;
            }

            // Automatically load the first accessible FIR.
            selector.value = String(firs[0].id);

            state.selectedFirId = Number(firs[0].id);
            state.selectedFir = firs[0];

            await loadSelectedFir();

        } catch (error) {
            selector.innerHTML = `
                <option value="">Unable to load FIRs</option>
            `;

            showAlert(error.message, "danger");
            console.error("FIR loading error:", error);
        }
    }

    // --------------------------------------------------------
    // LOAD SELECTED FIR DATA
    // --------------------------------------------------------

    async function loadSelectedFir() {
        if (!state.selectedFirId) {
            resetModuleData();
            return;
        }

        await Promise.all([
            loadChainGraph(),
            loadTimeline()
        ]);
    }

    function resetModuleData() {
        state.nodes = [];
        state.edges = [];
        state.events = [];

        updateStatistics();
        populateEntitySelectors();
        renderRelationshipTable();
        renderTimeline();

        if (state.graph) {
            state.graph.elements().remove();
        }
    }

    // --------------------------------------------------------
    // GRAPH INITIALIZATION
    // --------------------------------------------------------

    function initializeEmptyGraph() {
        if (!window.cytoscape) {
            return;
        }

        state.graph = cytoscape({
            container: $("chainGraph"),

            elements: [],

            layout: {
                name: "grid",
                padding: 30
            },

            minZoom: 0.3,
            maxZoom: 2.5,
            wheelSensitivity: 0.2,

            style: [
                {
                    selector: "node",
                    style: {
                        "label": "data(label)",
                        "text-wrap": "wrap",
                        "text-max-width": "105px",
                        "font-size": 11,
                        "font-weight": 700,
                        "color": "#172033",
                        "text-valign": "bottom",
                        "text-halign": "center",
                        "text-margin-y": 8,
                        "width": 54,
                        "height": 54,
                        "border-width": 2,
                        "border-color": "#ffffff",
                        "overlay-opacity": 0,
                    }
                },
                {
                    selector: 'node[entity_type = "FIR"]',
                    style: {
                        "background-color": "#2563eb",
                        "shape": "round-rectangle",
                        "width": 76,
                        "height": 60,
                        "color": "#1e40af"
                    }
                },
                {
                    selector: 'node[entity_type = "PERSON"]',
                    style: {
                        "background-color": "#7c3aed",
                        "shape": "ellipse",
                        "color": "#6d28d9"
                    }
                },
                {
                    selector: 'node[entity_type = "VEHICLE"]',
                    style: {
                        "background-color": "#0891b2",
                        "shape": "diamond",
                        "color": "#0e7490"
                    }
                },
                {
                    selector: 'node[entity_type = "EVIDENCE"]',
                    style: {
                        "background-color": "#d97706",
                        "shape": "hexagon",
                        "color": "#b45309"
                    }
                },
                {
                    selector: 'node[entity_type = "LOCATION"]',
                    style: {
                        "background-color": "#059669",
                        "shape": "round-rectangle",
                        "color": "#047857"
                    }
                },
                {
                    selector: "edge",
                    style: {
                        "width": 2,
                        "curve-style": "bezier",
                        "line-color": "#94a3b8",
                        "target-arrow-color": "#94a3b8",
                        "target-arrow-shape": "triangle",
                        "arrow-scale": 1,
                        "label": "data(label)",
                        "font-size": 9,
                        "font-weight": 600,
                        "color": "#475569",
                        "text-background-color": "#ffffff",
                        "text-background-opacity": 0.9,
                        "text-background-padding": 3
                    }
                },
                {
                    selector: 'edge[review_status = "VERIFIED"]',
                    style: {
                        "line-color": "#16a34a",
                        "target-arrow-color": "#16a34a",
                        "line-style": "solid",
                        "width": 3
                    }
                },
                {
                    selector: 'edge[review_status = "REJECTED"]',
                    style: {
                        "line-color": "#dc2626",
                        "target-arrow-color": "#dc2626",
                        "line-style": "dashed",
                        "opacity": 0.55
                    }
                },
                {
                    selector: 'edge[review_status = "PENDING"]',
                    style: {
                        "line-color": "#d97706",
                        "target-arrow-color": "#d97706",
                        "line-style": "dashed"
                    }
                },
                {
                    selector: ":selected",
                    style: {
                        "border-width": 4,
                        "border-color": "#f59e0b",
                        "overlay-color": "#f59e0b",
                        "overlay-opacity": 0.12
                    }
                }
            ]
        });

        state.graph.on("tap", "node", (event) => {
            const node = event.target.data();

            showAlert(
                `${node.entity_type}: ${node.label} — ${node.detail || "No additional details"}`,
                "info"
            );
        });

        state.graph.on("tap", "edge", (event) => {
            const edge = event.target.data();

            const description = edge.description || "No description available.";

            showAlert(
                `${edge.label}: ${description} | Status: ${edge.review_status}`,
                "info"
            );
        });
    }

    // --------------------------------------------------------
    // LOAD CHAIN GRAPH
    // --------------------------------------------------------

    async function loadChainGraph() {
        if (!state.selectedFirId) {
            return;
        }

        setPanelLoading("chainPanel", true);

        try {
            const result = await apiRequest(
                `/entities/${state.selectedFirId}`
            );

            state.selectedFir = result.fir || state.selectedFir;
            state.nodes = Array.isArray(result.nodes) ? result.nodes : [];
            state.edges = Array.isArray(result.edges) ? result.edges : [];

            renderGraph();
            populateEntitySelectors();
            renderRelationshipTable();
            updateStatistics();

        } catch (error) {
            showAlert(error.message, "danger");
            console.error("Graph loading error:", error);
        } finally {
            setPanelLoading("chainPanel", false);
        }
    }

    // --------------------------------------------------------
    // RENDER GRAPH
    // --------------------------------------------------------

    function renderGraph() {
        if (!state.graph) {
            return;
        }

        const elements = [];

        state.nodes.forEach((node) => {
            elements.push({
                group: "nodes",
                data: {
                    id: node.id,
                    entity_type: node.entity_type,
                    entity_id: node.entity_id,
                    label: node.label || node.entity_type,
                    detail: node.detail || ""
                }
            });
        });

        const nodeIds = new Set(
            state.nodes.map((node) => String(node.id))
        );

        state.edges.forEach((edge) => {
            // Ignore invalid edges whose endpoints are not in the current FIR graph.
            if (
                !nodeIds.has(String(edge.source)) ||
                !nodeIds.has(String(edge.target))
            ) {
                return;
            }

            elements.push({
                group: "edges",
                data: {
                    id: String(edge.id),
                    source: String(edge.source),
                    target: String(edge.target),
                    label: edge.label || "RELATED",
                    description: edge.description || "",
                    review_status: edge.review_status || "PENDING",
                    link_id: edge.link_id,
                    source_label: edge.source_label || "",
                    target_label: edge.target_label || ""
                }
            });
        });

        state.graph.elements().remove();
        state.graph.add(elements);

        state.graph.layout({
            name: "cose",
            animate: true,
            animationDuration: 450,
            fit: true,
            padding: 45,
            nodeRepulsion: 6500,
            idealEdgeLength: 120,
            edgeElasticity: 100,
            gravity: 0.25,
            numIter: 700
        }).run();

        if (state.nodes.length === 0) {
            showAlert("No graph entities were returned for this FIR.", "info");
        }
    }

    // --------------------------------------------------------
    // ENTITY SELECTORS
    // --------------------------------------------------------

    function populateEntitySelectors() {
        const source = $("sourceEntity");
        const target = $("targetEntity");

        if (!source || !target) {
            return;
        }

        const previousSource = source.value;
        const previousTarget = target.value;

        const placeholder = `<option value="">Select entity</option>`;

        source.innerHTML = placeholder;
        target.innerHTML = placeholder;

        const groups = {
            FIR: "FIR",
            PERSON: "People",
            VEHICLE: "Vehicles",
            EVIDENCE: "Evidence",
            LOCATION: "Locations"
        };

        Object.keys(groups).forEach((type) => {
            const matchingNodes = state.nodes.filter(
                (node) => node.entity_type === type
            );

            if (matchingNodes.length === 0) {
                return;
            }

            [source, target].forEach((select) => {
                const optgroup = document.createElement("optgroup");
                optgroup.label = groups[type];

                matchingNodes.forEach((node) => {
                    const option = document.createElement("option");

                    option.value = `${node.entity_type}|${node.entity_id}`;
                    option.textContent = `${node.label} (${node.entity_type})`;

                    optgroup.appendChild(option);
                });

                select.appendChild(optgroup);
            });
        });

        if ([...source.options].some((option) => option.value === previousSource)) {
            source.value = previousSource;
        }

        if ([...target.options].some((option) => option.value === previousTarget)) {
            target.value = previousTarget;
        }
    }

    function parseEntitySelection(value) {
        if (!value || !value.includes("|")) {
            throw new Error("Please select both source and target entities.");
        }

        const [type, id] = value.split("|");

        if (!type || !id || !Number.isInteger(Number(id))) {
            throw new Error("Invalid entity selection.");
        }

        return {
            type,
            id: Number(id)
        };
    }

    // --------------------------------------------------------
    // CREATE CHAIN LINK
    // --------------------------------------------------------

    async function createChainLink(event) {
        event.preventDefault();

        const button = $("createLinkBtn");

        if (!state.selectedFirId) {
            showAlert("Please select a FIR first.", "warning");
            return;
        }

        try {
            const source = parseEntitySelection($("sourceEntity").value);
            const target = parseEntitySelection($("targetEntity").value);

            if (
                source.type === target.type &&
                source.id === target.id
            ) {
                showAlert("An entity cannot be linked to itself.", "warning");
                return;
            }

            const relationType = $("relationType").value;

            if (!relationType) {
                showAlert("Please select a relationship type.", "warning");
                return;
            }

            const payload = {
                fir_id: state.selectedFirId,
                source_type: source.type,
                source_id: source.id,
                target_type: target.type,
                target_id: target.id,
                relation_type: relationType,
                description: $("relationDescription").value.trim()
            };

            setButtonLoading(button, true, "Creating relationship...");

            const result = await apiRequest("/chain", {
                method: "POST",
                body: payload
            });

            $("chainForm").reset();

            showAlert(
                result.message || "Relationship created successfully.",
                "success"
            );

            await loadChainGraph();

        } catch (error) {
            showAlert(error.message, "danger");
            console.error("Create relationship error:", error);
        } finally {
            setButtonLoading(button, false);
        }
    }

    // --------------------------------------------------------
    // RELATIONSHIP REVIEW TABLE
    // --------------------------------------------------------

    function renderRelationshipTable() {
        const tbody = $("relationshipTableBody");

        if (!tbody) {
            return;
        }

        const filter = $("linkStatusFilter")?.value || "ALL";

        let links = [...state.edges];

        if (filter !== "ALL") {
            links = links.filter(
                (edge) => String(edge.review_status).toUpperCase() === filter
            );
        }

        if (links.length === 0) {
            tbody.innerHTML = `
                <tr>
                    <td colspan="6">
                        <div class="ii-empty">
                            <i class="bi bi-diagram-3"></i>
                            No relationships found for this filter.
                        </div>
                    </td>
                </tr>
            `;
            return;
        }

        tbody.innerHTML = links.map((edge) => {
            const sourceLabel = edge.source_label || edge.source;
            const targetLabel = edge.target_label || edge.target;
            const status = String(edge.review_status || "PENDING").toUpperCase();

            const actionButtons = status === "PENDING"
                ? `
                    <button class="btn btn-sm btn-success me-1"
                            data-action="review"
                            data-id="${Number(edge.link_id)}"
                            data-decision="VERIFIED"
                            type="button"
                            title="Verify relationship">
                        <i class="bi bi-check-lg"></i>
                    </button>

                    <button class="btn btn-sm btn-outline-danger me-1"
                            data-action="review"
                            data-id="${Number(edge.link_id)}"
                            data-decision="REJECTED"
                            type="button"
                            title="Reject relationship">
                        <i class="bi bi-x-lg"></i>
                    </button>
                `
                : `
                    <span class="ii-small-muted me-2">Reviewed</span>
                `;

            return `
                <tr>
                    <td>
                        <div class="fw-semibold">${escapeHtml(sourceLabel)}</div>
                        <div class="ii-small-muted">${escapeHtml(String(edge.source || "").split(":")[0])}</div>
                    </td>

                    <td>
                        <span class="badge text-bg-light border text-dark">
                            ${escapeHtml(edge.label)}
                        </span>
                    </td>

                    <td>
                        <div class="fw-semibold">${escapeHtml(targetLabel)}</div>
                        <div class="ii-small-muted">${escapeHtml(String(edge.target || "").split(":")[0])}</div>
                    </td>

                    <td style="min-width:160px">
                        ${escapeHtml(edge.description || "—")}
                    </td>

                    <td>${statusBadge(status)}</td>

                    <td class="text-nowrap">
                        ${actionButtons}

                        <button class="btn btn-sm btn-outline-secondary"
                                data-action="delete"
                                data-id="${Number(edge.link_id)}"
                                type="button"
                                title="Delete relationship">
                            <i class="bi bi-trash"></i>
                        </button>
                    </td>
                </tr>
            `;
        }).join("");
    }

    // --------------------------------------------------------
    // REVIEW / DELETE ACTION HANDLER
    // --------------------------------------------------------

    function handleRelationshipAction(event) {
        const button = event.target.closest("button[data-action]");

        if (!button) {
            return;
        }

        const action = button.dataset.action;
        const linkId = Number(button.dataset.id);

        if (!Number.isInteger(linkId) || linkId <= 0) {
            showAlert("Invalid relationship ID.", "danger");
            return;
        }

        if (action === "review") {
            openReviewModal(
                linkId,
                button.dataset.decision || "VERIFIED"
            );
        } else if (action === "delete") {
            deleteChainLink(linkId);
        }
    }

    function openReviewModal(linkId, decision) {
        $("reviewLinkId").value = linkId;
        $("reviewDecision").value = decision;
        $("reviewRemarks").value = "";

        if (state.reviewModal) {
            state.reviewModal.show();
        }
    }

    async function submitReview(event) {
        event.preventDefault();

        const button = $("submitReviewBtn");
        const linkId = Number($("reviewLinkId").value);

        if (!linkId) {
            showAlert("Invalid relationship selected.", "danger");
            return;
        }

        const payload = {
            review_status: $("reviewDecision").value,
            remarks: $("reviewRemarks").value.trim()
        };

        try {
            setButtonLoading(button, true, "Saving review...");

            const result = await apiRequest(
                `/chain/${linkId}/review`,
                {
                    method: "PATCH",
                    body: payload
                }
            );

            state.reviewModal?.hide();

            showAlert(
                result.message || "Review updated successfully.",
                "success"
            );

            await loadChainGraph();

        } catch (error) {
            showAlert(error.message, "danger");
            console.error("Review error:", error);
        } finally {
            setButtonLoading(button, false);
        }
    }

    async function deleteChainLink(linkId) {
        const confirmed = window.confirm(
            "Are you sure you want to delete this investigation relationship?"
        );

        if (!confirmed) {
            return;
        }

        try {
            const result = await apiRequest(
                `/chain/${linkId}`,
                {
                    method: "DELETE"
                }
            );

            showAlert(
                result.message || "Relationship deleted.",
                "success"
            );

            await loadChainGraph();

        } catch (error) {
            showAlert(error.message, "danger");
            console.error("Delete relationship error:", error);
        }
    }

    // --------------------------------------------------------
    // LOAD INVESTIGATION TIMELINE
    // --------------------------------------------------------

    async function loadTimeline() {
        if (!state.selectedFirId) {
            state.events = [];
            renderTimeline();
            return;
        }

        setPanelLoading("timelinePanel", true);

        try {
            const result = await apiRequest(
                `/timeline/${state.selectedFirId}`
            );

            state.events = Array.isArray(result.events)
                ? result.events
                : [];

            state.selectedFir = result.fir || state.selectedFir;

            renderTimeline();
            updateStatistics();

        } catch (error) {
            showAlert(error.message, "danger");
            console.error("Timeline loading error:", error);
        } finally {
            setPanelLoading("timelinePanel", false);
        }
    }

    // --------------------------------------------------------
    // TIMELINE ICONS
    // --------------------------------------------------------

    function timelineIcon(eventType) {
        const type = String(eventType || "").toUpperCase();

        const icons = {
            FIR_REGISTERED: "bi-file-earmark-text",
            EVIDENCE_ADDED: "bi-folder-check",
            TASK_CREATED: "bi-list-task",
            TASK_COMPLETED: "bi-check2-circle",
            INVESTIGATION_UPDATE: "bi-clipboard-data",
            OFFICER_VISIT: "bi-person-badge",
            WITNESS_STATEMENT: "bi-chat-left-text",
            QUESTIONING: "bi-person-lines-fill",
            SITE_INSPECTION: "bi-geo-alt",
            DOCUMENT_RECEIVED: "bi-file-earmark-arrow-down",
            COURT_UPDATE: "bi-bank",
            OTHER: "bi-three-dots"
        };

        return icons[type] || "bi-clock-history";
    }

    function timelineSourceBadge(source) {
        const value = String(source || "SYSTEM").toUpperCase();

        const classes = {
            SYSTEM: "text-bg-primary",
            EVIDENCE: "text-bg-warning",
            TASK: "text-bg-info",
            OFFICER: "text-bg-success"
        };

        return `
            <span class="badge ${classes[value] || "text-bg-secondary"}">
                ${escapeHtml(value)}
            </span>
        `;
    }

    // --------------------------------------------------------
    // RENDER TIMELINE
    // --------------------------------------------------------

    function renderTimeline() {
        const container = $("timelineContainer");

        if (!container) {
            return;
        }

        const events = [...state.events].sort((a, b) => {
            const dateA = new Date(a.event_date || 0).getTime();
            const dateB = new Date(b.event_date || 0).getTime();

            return dateB - dateA;
        });

        $("timelineCount").textContent = `${events.length} Events`;

        if (state.selectedFir) {
            $("timelineFirLabel").textContent =
                `FIR ${state.selectedFir.fir_number || ""} — ${state.selectedFir.title || ""}`;
        } else {
            $("timelineFirLabel").textContent = "No FIR selected";
        }

        if (events.length === 0) {
            container.innerHTML = `
                <div class="ii-empty">
                    <i class="bi bi-clock-history"></i>
                    No timeline events are available for this FIR yet.
                    <div class="small mt-2">
                        Add an officer-created event using the form.
                    </div>
                </div>
            `;

            updateStatistics();
            return;
        }

        container.innerHTML = `
            <div class="ii-timeline">
                ${events.map((item) => `
                    <article class="ii-timeline-item">
                        <span class="ii-timeline-marker"></span>

                        <div class="ii-timeline-content">
                            <div class="d-flex justify-content-between align-items-start gap-2 flex-wrap">
                                <span class="ii-timeline-date">
                                    <i class="bi bi-calendar3 me-1"></i>
                                    ${escapeHtml(formatDate(item.event_date))}
                                </span>

                                ${timelineSourceBadge(item.source)}
                            </div>

                            <h6 class="ii-timeline-title">
                                <i class="bi ${timelineIcon(item.event_type)} text-primary me-1"></i>
                                ${escapeHtml(item.title || "Investigation Event")}
                            </h6>

                            <div class="ii-small-muted mb-2">
                                ${escapeHtml(String(item.event_type || "").replaceAll("_", " "))}
                            </div>

                            <p class="mb-0 small text-secondary"
                               style="white-space:pre-wrap">
                                ${escapeHtml(item.description || "No additional description.")}
                            </p>
                        </div>
                    </article>
                `).join("")}
            </div>
        `;

        updateStatistics();
    }

    // --------------------------------------------------------
    // CREATE TIMELINE EVENT
    // --------------------------------------------------------

    async function createTimelineEvent(event) {
        event.preventDefault();

        const button = $("addEventBtn");

        if (!state.selectedFirId) {
            showAlert("Please select a FIR first.", "warning");
            return;
        }

        const title = $("eventTitle").value.trim();

        if (!title) {
            showAlert("Event title is required.", "warning");
            return;
        }

        const rawDate = $("eventDate").value;

        let isoDate = null;

        if (rawDate) {
            const parsedDate = new Date(rawDate);

            if (Number.isNaN(parsedDate.getTime())) {
                showAlert("Please select a valid event date and time.", "warning");
                return;
            }

            // Browser local time is converted to ISO UTC.
            isoDate = parsedDate.toISOString();
        }

        const payload = {
            fir_id: state.selectedFirId,
            event_type: $("eventType").value,
            title,
            description: $("eventDescription").value.trim(),
            event_date: isoDate
        };

        try {
            setButtonLoading(button, true, "Adding event...");

            const result = await apiRequest("/timeline", {
                method: "POST",
                body: payload
            });

            $("timelineForm").reset();

            showAlert(
                result.message || "Timeline event added successfully.",
                "success"
            );

            await loadTimeline();

        } catch (error) {
            showAlert(error.message, "danger");
            console.error("Add timeline event error:", error);
        } finally {
            setButtonLoading(button, false);
        }
    }

    // --------------------------------------------------------
    // STATISTICS
    // --------------------------------------------------------

    function updateStatistics() {
        const entities = state.nodes.length;
        const links = state.edges.length;

        const pending = state.edges.filter(
            (edge) => String(edge.review_status).toUpperCase() === "PENDING"
        ).length;

        const events = state.events.length;

        $("statEntities").textContent = entities;
        $("statLinks").textContent = links;
        $("statPending").textContent = pending;
        $("statEvents").textContent = events;
    }

})();
