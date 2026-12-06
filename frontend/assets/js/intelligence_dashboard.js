import { GraphEnhancements } from "./graph_enhancements.js";

document.addEventListener("DOMContentLoaded", () => {

    "use strict";

    // =====================================================
    // CONFIGURATION
    // =====================================================

    const API = "/api/intelligence";

    const $ = (id) => document.getElementById(id);

    let networkInstance = null;
    let monthlyChartInstance = null;

    // FIR EXPLORER STATE

    let selectedFirId = null;
    let selectedFirData = null;

    let firSearchTimer = null;
    let firSearchRequestNumber = 0;
    let firSelectionRequestNumber = 0;
    let networkRequestNumber = 0;


    // =====================================================
    // AUTHENTICATION
    // =====================================================

    function getToken() {

        return (
            sessionStorage.getItem("access_token") ||
            sessionStorage.getItem("token") ||
            localStorage.getItem("access_token") ||
            localStorage.getItem("token") ||
            ""
        );
    }


    function authHeaders() {

        const token = getToken();

        return token
            ? {
                "Authorization": `Bearer ${token}`,
                "Accept": "application/json"
            }
            : {
                "Accept": "application/json"
            };
    }


    function redirectToLogin() {

        sessionStorage.removeItem("access_token");
        sessionStorage.removeItem("token");

        localStorage.removeItem("access_token");
        localStorage.removeItem("token");

        window.location.replace("/");
    }


    async function getJSON(url) {

        let response;

        try {

            response = await fetch(url, {
                method: "GET",

                headers: {
                    ...authHeaders(),
                    "Accept": "application/json"
                },

                credentials: "include",

                cache: "no-store"
            });

        } catch (error) {

            throw new Error(
                `Cannot connect to backend: ${error.message}. Check whether FastAPI is running.`
            );
        }

        const contentType =
            response.headers.get("content-type") || "";

        const rawBody = await response.text();

        let data = {};

        if (rawBody) {

            try {
                data = JSON.parse(rawBody);
            } catch (_) {
                data = {};
            }
        }

        if (response.status === 401) {

            throw new Error(
                "401 Unauthorized: Login session/token was not accepted. Login again and refresh."
            );
        }

        if (response.status === 403) {

            throw new Error(
                data.detail ||
                "403 Forbidden: Your account role or station permissions do not allow this API."
            );
        }

        if (!response.ok) {

            throw new Error(
                data.detail ||
                `Backend request failed: HTTP ${response.status} for ${url}`
            );
        }

        if (!contentType.toLowerCase().includes("application/json")) {

            throw new Error(
                `Expected JSON from ${url}, but received ${contentType || "unknown response"}. Check API route or login redirect.`
            );
        }

        if (!data || typeof data !== "object" || Array.isArray(data)) {

            throw new Error(
                `Invalid JSON response received from ${url}.`
            );
        }

        return data;
    }


    // =====================================================
    // GENERAL HELPERS
    // =====================================================

    function escapeHTML(value) {

        return String(value ?? "").replace(
            /[&<>"']/g,
            (character) => ({
                "&": "&amp;",
                "<": "&lt;",
                ">": "&gt;",
                '"': "&quot;",
                "'": "&#039;"
            })[character]
        );
    }


    function formatNumber(value) {

        const number = Number(value);

        if (!Number.isFinite(number)) {
            return "0";
        }

        return number.toLocaleString("en-IN");
    }


    function formatPercent(value) {

        if (
            value === null ||
            value === undefined ||
            value === ""
        ) {
            return "N/A";
        }

        const number = Number(value);

        if (!Number.isFinite(number)) {
            return "N/A";
        }

        return `${(number * 100).toFixed(1)}%`;
    }


    function statusClass(status) {

        return String(status || "unknown")
            .toLowerCase()
            .replace(/[^a-z0-9_]/g, "");
    }


    function showError(message) {

        const box = $("intelError");

        if (!box) return;

        box.hidden = false;
        box.textContent = message;
    }


    function clearError() {

        const box = $("intelError");

        if (!box) return;

        box.hidden = true;
        box.textContent = "";
    }


    function showEmpty(container, message) {

        if (!container) return;

        container.innerHTML = `
            <div class="detail-empty">
                ${escapeHTML(message)}
            </div>
        `;
    }


    function setText(id, value) {

        const element = $(id);

        if (element) {
            element.textContent = value;
        }
    }


    // =====================================================
    // FIR EXPLORER RESPONSE HELPERS
    // =====================================================

    function getArrayFromResponse(data, possibleKeys) {

        if (Array.isArray(data)) {
            return data;
        }

        if (!data || typeof data !== "object") {
            return [];
        }

        for (const key of possibleKeys) {

            if (Array.isArray(data[key])) {
                return data[key];
            }
        }

        return [];
    }


    function getFirId(fir) {

        const value =
            fir?.id ??
            fir?.fir_id ??
            fir?.fir?.id ??
            null;

        const number = Number(value);

        return Number.isInteger(number) && number > 0
            ? number
            : null;
    }


    function getFirNumber(fir) {

        return (
            fir?.fir_number ||
            fir?.fir?.fir_number ||
            "FIR Record"
        );
    }


    function getCandidateLinksFromProfile(data) {

        return getArrayFromResponse(
            data,
            [
                "candidate_links",
                "case_links",
                "links",
                "relationships",
                "candidates"
            ]
        );
    }


    function getProfileObject(data) {

        if (!data || typeof data !== "object") {
            return {};
        }

        return (
            data.profile ||
            data.fir ||
            data.selected_fir ||
            data
        );
    }


    function normalizeFirSearchResults(data) {

        return getArrayFromResponse(
            data,
            [
                "results",
                "items",
                "firs",
                "records",
                "data"
            ]
        );
    }


    // =====================================================
    // SCORE CARDS
    // =====================================================

    function renderScores(overview) {

        overview = overview || {};

        const mathScore =
            overview.average_math_score_recent_links;

        const mlScore =
            overview.average_ml_score_recent_links;

        if (
            mathScore === null ||
            mathScore === undefined
        ) {

            setText("averageMath", "N/A");

            if ($("mathScoreBar")) {
                $("mathScoreBar").style.width = "0%";
            }

        } else {

            const numericMathScore = Number(mathScore);

            const percentage = Number.isFinite(numericMathScore)
                ? Math.max(0, Math.min(100, numericMathScore * 100))
                : 0;

            setText(
                "averageMath",
                formatPercent(mathScore)
            );

            if ($("mathScoreBar")) {
                $("mathScoreBar").style.width =
                    `${percentage}%`;
            }
        }


        if (
            mlScore === null ||
            mlScore === undefined
        ) {

            setText("averageML", "N/A");

            if ($("mlScoreBar")) {
                $("mlScoreBar").style.width = "0%";
            }

        } else {

            const numericMLScore = Number(mlScore);

            const percentage = Number.isFinite(numericMLScore)
                ? Math.max(0, Math.min(100, numericMLScore * 100))
                : 0;

            setText(
                "averageML",
                formatPercent(mlScore)
            );

            if ($("mlScoreBar")) {
                $("mlScoreBar").style.width =
                    `${percentage}%`;
            }
        }
    }


    // =====================================================
    // OFFICER REVIEW DISTRIBUTION
    // =====================================================

    function renderReviewBars(reviews) {

        reviews = reviews || {};

        const container = $("reviewBars");

        if (!container) return;

        const items = [
            {
                label: "Pending",
                value: Number(reviews.pending || 0)
            },
            {
                label: "Accepted",
                value: Number(reviews.accepted || 0)
            },
            {
                label: "Rejected",
                value: Number(reviews.rejected || 0)
            },
            {
                label: "Needs More Information",
                value: Number(
                    reviews.needs_more_information || 0
                )
            }
        ];

        const max = Math.max(
            1,
            ...items.map(item => item.value)
        );

        container.innerHTML = items.map(item => {

            const width = Math.max(
                0,
                (item.value / max) * 100
            );

            return `
                <div class="bar-list-item">

                    <div class="bar-label">
                        <span>${escapeHTML(item.label)}</span>
                        <strong>${formatNumber(item.value)}</strong>
                    </div>

                    <div class="bar-track">
                        <span style="width:${width}%"></span>
                    </div>

                </div>
            `;

        }).join("");
    }


    // =====================================================
    // FIR-PAIR GROUND-TRUTH DISTRIBUTION
    // =====================================================

    function firstAvailable(object, keys, fallback = 0) {

        for (const key of keys) {

            if (
                object &&
                Object.prototype.hasOwnProperty.call(object, key) &&
                object[key] !== null &&
                object[key] !== undefined
            ) {
                return object[key];
            }
        }

        return fallback;
    }


    function renderPairLabelDistribution(distribution) {

        const data = distribution || {};

        const strong = Number(firstAvailable(data, [
            "strong",
            "strong_pairs",
            "STRONG",
            "strong_count"
        ]));

        const partial = Number(firstAvailable(data, [
            "partial",
            "partial_pairs",
            "PARTIAL",
            "partial_count"
        ]));

        const nonMatch = Number(firstAvailable(data, [
            "non_match",
            "non_match_pairs",
            "NON_MATCH",
            "non_match_count"
        ]));

        const calculatedTotal =
            (Number.isFinite(strong) ? strong : 0) +
            (Number.isFinite(partial) ? partial : 0) +
            (Number.isFinite(nonMatch) ? nonMatch : 0);

        const total = Number(firstAvailable(data, [
            "total_pairs",
            "total",
            "pair_count"
        ], calculatedTotal));

        setText(
            "strongPairs",
            formatNumber(strong)
        );

        setText(
            "partialPairs",
            formatNumber(partial)
        );

        setText(
            "nonMatchPairs",
            formatNumber(nonMatch)
        );

        setText(
            "pairLabelTotal",
            `${formatNumber(total)} PAIRS`
        );


        const bars = $("pairLabelBars");

        if (bars) {

            const items = [
                { label: "Strong", value: strong },
                { label: "Partial", value: partial },
                { label: "Non-Match", value: nonMatch }
            ];

            const max = Math.max(
                1,
                ...items.map(item =>
                    Number.isFinite(item.value)
                        ? item.value
                        : 0
                )
            );

            bars.innerHTML = items.map(item => {

                const value = Number.isFinite(item.value)
                    ? item.value
                    : 0;

                const width = Math.max(
                    0,
                    Math.min(100, (value / max) * 100)
                );

                return `
                    <div class="bar-list-item">

                        <div class="bar-label">
                            <span>${escapeHTML(item.label)}</span>
                            <strong>${formatNumber(value)}</strong>
                        </div>

                        <div class="bar-track">
                            <span style="width:${width}%"></span>
                        </div>

                    </div>
                `;

            }).join("");
        }


        const panel = $("pairLabelPanel");

        if (panel) {
            panel.dataset.groundTruthAvailable =
                calculatedTotal > 0 ? "true" : "false";
        }


        const note = $("pairLabelNote");

        if (note) {

            note.textContent = calculatedTotal > 0
                ? "Ground-truth labels from the evaluation dataset. These are separate from officer review decisions."
                : "Ground-truth distribution was not supplied by the API for this response.";
        }
    }


    // =====================================================
    // RECENT CASE LINKS
    // =====================================================

    function renderLinks(items) {

        const body = $("linksBody");

        if (!body) return;

        if (!Array.isArray(items) || items.length === 0) {

            body.innerHTML = `
                <tr>
                    <td colspan="8" class="text-center text-muted">
                        No case-link suggestions available.
                    </td>
                </tr>
            `;

            return;
        }

        body.innerHTML = items.map(link => {

            const fir1 = link.fir_1 || {};
            const fir2 = link.fir_2 || {};

            const status = String(
                link.review_status || "PENDING"
            ).toUpperCase();

            const linkId = Number(link.id);

            const validLinkId =
                Number.isInteger(linkId) &&
                linkId > 0;

            const canReview = [
                "PENDING",
                "NEEDS_MORE_INFORMATION"
            ].includes(status) && validLinkId;

            return `
                <tr>

                    <td>
                        ${escapeHTML(
                            fir1.fir_number || "Restricted"
                        )}
                    </td>

                    <td>
                        ${escapeHTML(
                            fir1.station_name || "Restricted"
                        )}
                    </td>

                    <td>
                        ${escapeHTML(
                            fir2.fir_number || "Restricted"
                        )}
                    </td>

                    <td>
                        ${escapeHTML(
                            fir2.station_name || "Restricted"
                        )}
                    </td>

                    <td>
                        ${formatPercent(link.math_score)}
                    </td>

                    <td>
                        ${formatPercent(link.ml_score)}
                    </td>

                    <td>
                        <span class="status-pill ${statusClass(status)}">
                            ${escapeHTML(status)}
                        </span>
                    </td>

                    <td>

                        <div class="d-flex flex-wrap gap-1">

                            ${
                                validLinkId
                                ? `
                                    <button
                                        type="button"
                                        class="btn btn-sm btn-outline-primary"
                                        data-link-details="${linkId}"
                                    >
                                        View
                                    </button>
                                `
                                : ""
                            }

                            ${
                                canReview
                                ? `
                                    <button
                                        type="button"
                                        class="btn btn-sm btn-success"
                                        data-review-link="${linkId}"
                                        data-review-status="ACCEPTED"
                                    >
                                        Accept
                                    </button>

                                    <button
                                        type="button"
                                        class="btn btn-sm btn-danger"
                                        data-review-link="${linkId}"
                                        data-review-status="REJECTED"
                                    >
                                        Reject
                                    </button>

                                    <button
                                        type="button"
                                        class="btn btn-sm btn-warning"
                                        data-review-link="${linkId}"
                                        data-review-status="NEEDS_MORE_INFORMATION"
                                    >
                                        More Info
                                    </button>
                                `
                                : `
                                    <span class="text-muted small">
                                        Decision recorded
                                    </span>
                                `
                            }

                        </div>

                    </td>

                </tr>
            `;

        }).join("");
    }

// =====================================================
// PRIORITY CENTER
// =====================================================

function renderPriorityCenter(caseLinks, dashboardStats) {
    const container = $("priorityCenterList");
    if (!container) return;

    const priorities = [];
    const stats = dashboardStats || {};
    const firs = Array.isArray(stats.recent_firs)
        ? stats.recent_firs
        : [];

    const links = Array.isArray(caseLinks)
        ? caseLinks
        : [];

    // 1. HIGH / CRITICAL PRIORITY FIRs
    firs.forEach(fir => {
        const priority = String(fir.priority || "NORMAL").toUpperCase();

        if (["HIGH", "CRITICAL", "URGENT"].includes(priority)) {
            priorities.push({
                type: "FIR",
                title: fir.fir_number || "Restricted FIR",
                description: `${fir.station_name || "Station unavailable"} · ${priority} priority`,
                date: fir.created_at,
                status: priority,
                firId: fir.id
            });
        }
    });

    // 2. PENDING CASE-LINK REVIEWS
    links.forEach(link => {
        const status = String(link.review_status || "PENDING").toUpperCase();

        if (
            status === "PENDING" ||
            status === "NEEDS_MORE_INFORMATION"
        ) {
            const a = link.fir_1 || {};
            const b = link.fir_2 || {};

            priorities.push({
                type: "LINK",
                title: `${a.fir_number || "FIR"} ↔ ${b.fir_number || "FIR"}`,
                description:
                    `${a.station_name || "Station"} → ${b.station_name || "Station"} · ` +
                    (status === "NEEDS_MORE_INFORMATION"
                        ? "Additional information required"
                        : "Officer review pending"),
                date: link.created_at,
                status,
                linkId: link.id
            });
        }
    });

    // 3. OVERDUE TASKS SUMMARY
    const overdueTasks = Number(stats.tasks?.overdue || 0);

    if (overdueTasks > 0) {
        priorities.push({
            type: "TASK",
            title: `${overdueTasks} overdue investigation task(s)`,
            description: "Investigation tasks require attention",
            date: stats.generated_at,
            status: "OVERDUE"
        });
    }

    priorities.sort((a, b) => {
        const da = new Date(a.date || 0).getTime();
        const db = new Date(b.date || 0).getTime();
        return db - da;
    });

    setText("priorityCount", `${priorities.length} ACTIONS`);

    if (!priorities.length) {
        container.innerHTML = `
            <div class="feature-empty">
                No urgent actions are currently available for your account.
            </div>
        `;
        return;
    }

    container.innerHTML = priorities.slice(0, 8).map(item => {
        const date = item.date ? new Date(item.date) : null;

        const dateText = date && !Number.isNaN(date.getTime())
            ? date.toLocaleDateString("en-IN")
            : "Date unavailable";

        const action = item.linkId
            ? `<button class="detail-button mt-1"
                       type="button"
                       data-link-details="${Number(item.linkId)}">
                    Review Link
               </button>`
            : "";

        return `
            <div class="feature-row">
                <div>
                    <strong>${escapeHTML(item.title)}</strong>
                    <small>
                        ${escapeHTML(item.description)}<br>
                        ${escapeHTML(dateText)}
                    </small>
                    ${action}
                </div>

                <div class="feature-meta">
                    <span class="status-pill ${statusClass(item.status)}">
                        ${escapeHTML(item.status)}
                    </span>
                </div>
            </div>
        `;
    }).join("");
}


// =====================================================
// RECENT INVESTIGATION ACTIVITY
// =====================================================

function renderRecentActivity(caseLinks, dashboardStats) {
    const container = $("recentActivityList");
    if (!container) return;

    const activities = [];

    const links = Array.isArray(caseLinks)
        ? caseLinks
        : [];

    const recentFirs = Array.isArray(dashboardStats?.recent_firs)
        ? dashboardStats.recent_firs
        : [];

    // 1. RECENT FIR REGISTRATION
    recentFirs.forEach(fir => {
        activities.push({
            title: "FIR registered",
            description:
                `${fir.fir_number || "Restricted FIR"} · ` +
                `${fir.station_name || "Station unavailable"}`,
            date: fir.created_at,
            firId: fir.id,
            type: "FIR"
        });
    });

    // 2. RECENT CASE-LINK ACTIVITIES
    links.forEach(link => {
        const a = link.fir_1 || {};
        const b = link.fir_2 || {};

        const status = String(
            link.review_status || "PENDING"
        ).toUpperCase();

        let title = "Candidate link created";

        if (status === "ACCEPTED") {
            title = "Case link accepted";
        } else if (status === "REJECTED") {
            title = "Case link rejected";
        } else if (status === "NEEDS_MORE_INFORMATION") {
            title = "Additional information requested";
        }

        activities.push({
            title,
            description:
                `${a.fir_number || "FIR"} ↔ ${b.fir_number || "FIR"} · ` +
                `${a.station_name || "Station"} / ${b.station_name || "Station"}`,
            date: link.created_at,
            linkId: link.id,
            type: "LINK"
        });
    });

    // Sort newest first
    activities.sort((a, b) => {
        return new Date(b.date || 0) - new Date(a.date || 0);
    });

    if (!activities.length) {
        container.innerHTML = `
            <div class="feature-empty">
                No recent investigation activity is available.
            </div>
        `;
        return;
    }

    container.innerHTML = activities.slice(0, 8).map(item => {
        const date = item.date ? new Date(item.date) : null;

        const dateText = date && !Number.isNaN(date.getTime())
            ? date.toLocaleString("en-IN")
            : "Date unavailable";

        const action = item.linkId
            ? `<button class="detail-button mt-1"
                       type="button"
                       data-link-details="${Number(item.linkId)}">
                    View
               </button>`
            : "";

        return `
            <div class="feature-row">
                <div>
                    <strong>
                        <i class="bi bi-clock-history me-1"></i>
                        ${escapeHTML(item.title)}
                    </strong>
                    <small>
                        ${escapeHTML(item.description)}
                    </small>
                    ${action}
                </div>

                <div class="feature-meta">
                    <small>${escapeHTML(dateText)}</small>
                </div>
            </div>
        `;
    }).join("");
}

     function renderCrossStationIntelligence(items) {

        const container = $("crossStationList");

        if (!container) return;

        const rows = (Array.isArray(items) ? items : []).filter(link => {

            const a = link.fir_1 || {};
            const b = link.fir_2 || {};

            const stationA = String(a.station_name || "").trim();
            const stationB = String(b.station_name || "").trim();

            return (
                stationA &&
                stationB &&
                stationA !== "Restricted" &&
                stationB !== "Restricted" &&
                stationA !== stationB
            );
        });

        setText(
            "crossStationCount",
            `${rows.length} LINKS`
        );

        if (!rows.length) {

            container.innerHTML =
                '<div class="feature-empty">No cross-station candidate links were present in the latest API records.</div>';

            return;
        }

        container.innerHTML = rows.slice(0, 6).map(link => {

            const a = link.fir_1 || {};
            const b = link.fir_2 || {};

            const status = String(
                link.review_status || "PENDING"
            ).toUpperCase();

            const id = Number(link.id);

            return `
                <div class="feature-row">

                    <div>
                        <strong>
                            ${escapeHTML(a.station_name)} ↔
                            ${escapeHTML(b.station_name)}
                        </strong>

                        <small>
                            ${escapeHTML(a.fir_number || "FIR")} ↔
                            ${escapeHTML(b.fir_number || "FIR")}<br>
                            Math ${formatPercent(link.math_score)} ·
                            ML ${formatPercent(link.ml_score)}
                        </small>
                    </div>

                    <div class="feature-meta">

                        <span class="status-pill ${statusClass(status)}">
                            ${escapeHTML(status)}
                        </span>

                        ${
                            Number.isInteger(id) && id > 0
                                ? `<button class="detail-button mt-1" type="button" data-link-details="${id}">Details</button>`
                                : ""
                        }

                    </div>

                </div>
            `;

        }).join("");
    }


    // =====================================================
    // FIR EXPLORER: SEARCH
    // =====================================================

    function setFirSearchStatus(message) {

        setText("firSearchStatus", message);
    }


    function renderFirSearchResults(items) {

        const container = $("firSearchResults");

        if (!container) return;

        if (!Array.isArray(items) || items.length === 0) {

            container.innerHTML = `
                <div class="p-3 text-muted small">
                    No authorized FIR records found.
                </div>
            `;

            container.hidden = false;

            return;
        }

        container.innerHTML = items.map(fir => {

            const firId = getFirId(fir);

            if (!firId) {
                return "";
            }

            const firNumber = getFirNumber(fir);

            const station = fir.station_name || "Station unavailable";

            const incidentType =
                fir.incident_type || "Incident type unavailable";

            const date =
                fir.date || fir.incident_date || "Date unavailable";

            return `
                <div
                    class="fir-search-result"
                    data-select-fir="${firId}"
                    role="button"
                    tabindex="0"
                >

                    <strong>
                        ${escapeHTML(firNumber)}
                    </strong>

                    <small>
                        ${escapeHTML(station)}
                        &nbsp; | &nbsp;
                        ${escapeHTML(incidentType)}
                        &nbsp; | &nbsp;
                        ${escapeHTML(date)}
                    </small>

                </div>
            `;

        }).join("");

        container.hidden = false;
    }


    async function searchFirs(query) {

        const cleanQuery = String(query || "").trim();

        const resultsContainer = $("firSearchResults");

        if (cleanQuery.length < 2) {

            if (resultsContainer) {
                resultsContainer.hidden = true;
                resultsContainer.innerHTML = "";
            }

            setFirSearchStatus(
                "Enter at least 2 characters to search authorized FIR records."
            );

            return;
        }

        const requestNumber = ++firSearchRequestNumber;

        setFirSearchStatus("Searching authorized FIR records...");

        if (resultsContainer) {

            resultsContainer.hidden = false;

            resultsContainer.innerHTML = `
                <div class="p-3 text-muted small">
                    <span class="spinner-border spinner-border-sm me-2"></span>
                    Searching...
                </div>
            `;
        }

        try {

            const data = await getJSON(
                `${API}/fir-search?q=${encodeURIComponent(cleanQuery)}&limit=20`
            );

            if (requestNumber !== firSearchRequestNumber) {
                return;
            }

            const results = normalizeFirSearchResults(data);

            renderFirSearchResults(results);

            setFirSearchStatus(
                `${results.length} matching authorized FIR record(s) found.`
            );

        } catch (error) {

            if (requestNumber !== firSearchRequestNumber) {
                return;
            }

            if (resultsContainer) {

                resultsContainer.innerHTML = `
                    <div class="p-3 text-danger small">
                        ${escapeHTML(error.message)}
                    </div>
                `;

                resultsContainer.hidden = false;
            }

            setFirSearchStatus("FIR search failed.");
        }
    }


    // =====================================================
    // FIR EXPLORER: SELECT OPTIONS
    // =====================================================

    function addFirToSelect(fir) {

        const select = $("firExplorerSelect");

        if (!select) return;

        const firId = getFirId(fir);

        if (!firId) return;

        const existing = Array.from(select.options).find(
            option => Number(option.value) === firId
        );

        if (existing) {
            existing.selected = true;
            return;
        }

        const option = document.createElement("option");

        option.value = String(firId);

        option.textContent =
            `${getFirNumber(fir)} — ${fir.station_name || "Station unavailable"}`;

        option.selected = true;

        select.appendChild(option);

        select.disabled = false;
    }


    function updateFirExplorerControls() {

        const clearButton = $("clearFirExplorerButton");
        const select = $("firExplorerSelect");

        if (clearButton) {
            clearButton.disabled = !selectedFirId;
        }

        if (select) {
            select.disabled = !selectedFirId;
        }
    }


    // =====================================================
    // FIR EXPLORER: PROFILE RENDERING
    // =====================================================

    function renderFirProfile(profile) {

        const container = $("firExplorerProfile");

        if (!container) return;

        const firNumber = getFirNumber(profile);

        const stationName =
            profile.station_name || "Not available";

        const incidentType =
            profile.incident_type || "Not available";

        const incidentDate =
            profile.date ||
            profile.incident_date ||
            "Not available";

        const caseStatus =
            profile.status || "Not available";

        const title =
            profile.title || profile.description || "Not available";

        container.innerHTML = `

            <div class="d-flex justify-content-between align-items-center flex-wrap gap-2">

                <div>
                    <h5 class="mb-1 fw-bold text-primary">
                        ${escapeHTML(firNumber)}
                    </h5>

                    <div class="muted-text">
                        Selected FIR profile
                    </div>
                </div>

                <span class="status-pill">
                    AUTHORIZED FIR
                </span>

            </div>

            <div class="fir-profile-grid">

                <div class="fir-profile-item">
                    <small>Police Station</small>
                    <strong>${escapeHTML(stationName)}</strong>
                </div>

                <div class="fir-profile-item">
                    <small>Incident Type</small>
                    <strong>${escapeHTML(incidentType)}</strong>
                </div>

                <div class="fir-profile-item">
                    <small>Incident Date</small>
                    <strong>${escapeHTML(incidentDate)}</strong>
                </div>

                <div class="fir-profile-item">
                    <small>Case Status</small>
                    <strong>${escapeHTML(caseStatus)}</strong>
                </div>

            </div>

            <div class="mt-3 muted-text">
                <strong>Title / Description:</strong>
                ${escapeHTML(title)}
            </div>
        `;
    }


    // =====================================================
    // FIR EXPLORER: CANDIDATE LINK TABLE
    // =====================================================

    function renderFirCandidates(items) {

        const body = $("firCandidatesBody");

        if (!body) return;

        const count = Array.isArray(items)
            ? items.length
            : 0;

        setText(
            "firCandidateCount",
            `${formatNumber(count)} CANDIDATES`
        );

        if (!Array.isArray(items) || items.length === 0) {

            body.innerHTML = `
                <tr>
                    <td colspan="8" class="text-center text-muted">
                        No candidate relationships were found for this FIR.
                    </td>
                </tr>
            `;

            return;
        }

        body.innerHTML = items.map(link => {

            const fir1 = link.fir_1 || {};
            const fir2 = link.fir_2 || {};

            const status = String(
                link.review_status || "PENDING"
            ).toUpperCase();

            const linkId = Number(link.id);

            const validLinkId =
                Number.isInteger(linkId) &&
                linkId > 0;

            const canReview = [
                "PENDING",
                "NEEDS_MORE_INFORMATION"
            ].includes(status) && validLinkId;

            return `
                <tr>

                    <td>
                        ${escapeHTML(
                            fir1.fir_number || "Restricted"
                        )}
                    </td>

                    <td>
                        ${escapeHTML(
                            fir1.station_name || "Restricted"
                        )}
                    </td>

                    <td>
                        ${escapeHTML(
                            fir2.fir_number || "Restricted"
                        )}
                    </td>

                    <td>
                        ${escapeHTML(
                            fir2.station_name || "Restricted"
                        )}
                    </td>

                    <td>
                        ${formatPercent(link.math_score)}
                    </td>

                    <td>
                        ${formatPercent(link.ml_score)}
                    </td>

                    <td>
                        <span class="status-pill ${statusClass(status)}">
                            ${escapeHTML(status)}
                        </span>
                    </td>

                    <td>

                        <div class="d-flex flex-wrap gap-1">

                            ${
                                validLinkId
                                ? `
                                    <button
                                        type="button"
                                        class="btn btn-sm btn-outline-primary"
                                        data-link-details="${linkId}"
                                    >
                                        View
                                    </button>
                                `
                                : ""
                            }

                            ${
                                canReview
                                ? `
                                    <button
                                        type="button"
                                        class="btn btn-sm btn-success"
                                        data-review-link="${linkId}"
                                        data-review-status="ACCEPTED"
                                    >
                                        Accept
                                    </button>

                                    <button
                                        type="button"
                                        class="btn btn-sm btn-danger"
                                        data-review-link="${linkId}"
                                        data-review-status="REJECTED"
                                    >
                                        Reject
                                    </button>

                                    <button
                                        type="button"
                                        class="btn btn-sm btn-warning"
                                        data-review-link="${linkId}"
                                        data-review-status="NEEDS_MORE_INFORMATION"
                                    >
                                        More Info
                                    </button>
                                `
                                : `
                                    <span class="text-muted small">
                                        Decision recorded
                                    </span>
                                `
                            }

                        </div>

                    </td>

                </tr>
            `;

        }).join("");
    }


    // =====================================================
    // FIR EXPLORER: LOAD PROFILE AND CANDIDATES
    // =====================================================

    async function loadSelectedFir(firId, firObject = null) {

        const numericId = Number(firId);

        if (
            !Number.isInteger(numericId) ||
            numericId <= 0
        ) {
            return;
        }

        const requestNumber = ++firSelectionRequestNumber;

        selectedFirId = numericId;

        selectedFirData = firObject || {
            id: numericId
        };

        updateFirExplorerControls();

        const profileContainer = $("firExplorerProfile");

        if (profileContainer) {

            profileContainer.innerHTML = `
                <div class="p-3 text-muted small">
                    <span class="spinner-border spinner-border-sm me-2"></span>
                    Loading selected FIR profile...
                </div>
            `;
        }

        const candidateBody = $("firCandidatesBody");

        if (candidateBody) {

            candidateBody.innerHTML = `
                <tr>
                    <td colspan="8" class="text-center text-muted">
                        Loading candidate relationships...
                    </td>
                </tr>
            `;
        }

        setText("firCandidateCount", "LOADING");

        setText(
            "networkDescription",
            "Loading focused network for the selected FIR..."
        );

        try {

            const data = await getJSON(
                `${API}/fir-profile/${encodeURIComponent(numericId)}?limit=50`
            );
            // const dashboardStats = await getJSON("/api/dashboard/stats");
            if (
                requestNumber !== firSelectionRequestNumber ||
                selectedFirId !== numericId
            ) {
                return;
            }

            const profile = getProfileObject(data);

            const candidates = getCandidateLinksFromProfile(data);

            if (!profile.id && !profile.fir_id) {
                profile.id = numericId;
            }

            selectedFirData = {
                ...selectedFirData,
                ...profile
            };

            renderFirProfile(selectedFirData);

            renderFirCandidates(candidates);

            setFirSearchStatus(
                `Selected FIR: ${getFirNumber(selectedFirData)}`
            );

            const searchResults = $("firSearchResults");

            if (searchResults) {
                searchResults.hidden = true;
            }

            await loadNetwork();

            const explorerPanel = $("firExplorerPanel");

            if (explorerPanel) {

                explorerPanel.scrollIntoView({
                    behavior: "smooth",
                    block: "start"
                });
            }

        } catch (error) {

            if (
                requestNumber !== firSelectionRequestNumber ||
                selectedFirId !== numericId
            ) {
                return;
            }

            if (profileContainer) {

                profileContainer.innerHTML = `
                    <div class="error-box">
                        Unable to load FIR profile:
                        ${escapeHTML(error.message)}
                    </div>
                `;
            }

            if (candidateBody) {

                candidateBody.innerHTML = `
                    <tr>
                        <td colspan="8" class="text-center text-danger">
                            ${escapeHTML(error.message)}
                        </td>
                    </tr>
                `;
            }

            setText("firCandidateCount", "UNAVAILABLE");

            showError(error.message);
        }
    }


    // =====================================================
    // FIR EXPLORER: CLEAR SELECTION
    // =====================================================

    function clearFirExplorer() {

        firSelectionRequestNumber++;
        firSearchRequestNumber++;

        selectedFirId = null;
        selectedFirData = null;

        const searchInput = $("firExplorerSearch");
        const select = $("firExplorerSelect");
        const results = $("firSearchResults");

        if (searchInput) {
            searchInput.value = "";
        }

        if (select) {

            select.innerHTML = `
                <option value="">No FIR selected</option>
            `;

            select.disabled = true;
        }

        if (results) {
            results.innerHTML = "";
            results.hidden = true;
        }

        const profile = $("firExplorerProfile");

        if (profile) {

            profile.innerHTML = `
                <div class="notice">
                    No FIR selected. The dashboard currently displays
                    the full authorized investigation network.
                </div>
            `;
        }

        const candidateBody = $("firCandidatesBody");

        if (candidateBody) {

            candidateBody.innerHTML = `
                <tr>
                    <td colspan="8" class="text-center text-muted">
                        Select an FIR to load its candidate relationships.
                    </td>
                </tr>
            `;
        }

        setText("firCandidateCount", "0 CANDIDATES");

        setFirSearchStatus(
            "Enter at least 2 characters to search authorized FIR records."
        );

        updateFirExplorerControls();

        setText(
            "networkDescription",
            "Interactive visualization of authorized FIRs and officer-accepted case relationships."
        );

        loadNetwork();
    }


    // =====================================================
    // FIR EXPLORER: EVENT LISTENERS
    // =====================================================

    const firSearchInput = $("firExplorerSearch");

    if (firSearchInput) {

        firSearchInput.addEventListener(
            "input",
            () => {

                clearTimeout(firSearchTimer);

                const query = firSearchInput.value.trim();

                if (query.length < 2) {

                    firSearchRequestNumber++;

                    const results = $("firSearchResults");

                    if (results) {
                        results.hidden = true;
                        results.innerHTML = "";
                    }

                    setFirSearchStatus(
                        "Enter at least 2 characters to search authorized FIR records."
                    );

                    return;
                }

                firSearchTimer = setTimeout(
                    () => searchFirs(query),
                    300
                );
            }
        );


        firSearchInput.addEventListener(
            "keydown",
            event => {

                if (event.key === "Escape") {

                    const results = $("firSearchResults");

                    if (results) {
                        results.hidden = true;
                    }
                }
            }
        );
    }


    const firSelect = $("firExplorerSelect");

    if (firSelect) {

        firSelect.addEventListener(
            "change",
            () => {

                const firId = Number(firSelect.value);

                if (
                    Number.isInteger(firId) &&
                    firId > 0
                ) {

                    const selectedOption =
                        firSelect.options[firSelect.selectedIndex];

                    loadSelectedFir(firId, {
                        id: firId,
                        fir_number: selectedOption?.textContent || "FIR Record"
                    });
                }
            }
        );
    }


    const clearFirButton = $("clearFirExplorerButton");

    if (clearFirButton) {

        clearFirButton.addEventListener(
            "click",
            clearFirExplorer
        );
    }


    // =====================================================
    // ATTRIBUTE EXPLANATION
    // =====================================================

    function renderAttributeGroup(
        containerId,
        value,
        emptyMessage
    ) {

        const container = $(containerId);

        if (!container) return;

        if (
            value === null ||
            value === undefined ||
            (
                Array.isArray(value) &&
                value.length === 0
            ) ||
            (
                typeof value === "object" &&
                !Array.isArray(value) &&
                Object.keys(value).length === 0
            )
        ) {

            showEmpty(
                container,
                emptyMessage
            );

            return;
        }

        let entries = [];

        if (Array.isArray(value)) {

            entries = value.map((item, index) => [
                `Item ${index + 1}`,
                item
            ]);

        } else if (typeof value === "object") {

            entries = Object.entries(value);

        } else {

            entries = [
                ["Information", value]
            ];
        }

        container.innerHTML = entries.map(
            ([key, item]) => {

                let displayValue = item;

                if (
                    typeof item === "object" &&
                    item !== null
                ) {
                    displayValue = JSON.stringify(item);
                }

                return `
                    <div class="detail-item">

                        <strong>
                            ${escapeHTML(key)}
                        </strong>

                        <div class="text-muted mt-1">
                            ${escapeHTML(displayValue)}
                        </div>

                    </div>
                `;
            }
        ).join("");
    }


    // =====================================================
    // CASE LINK REVIEW SUBMISSION
    // =====================================================

    async function submitCaseLinkReview(linkId, reviewStatus) {

        const allowedStatuses = [
            "ACCEPTED",
            "REJECTED",
            "NEEDS_MORE_INFORMATION"
        ];

        if (
            !Number.isInteger(Number(linkId)) ||
            Number(linkId) <= 0 ||
            !allowedStatuses.includes(reviewStatus)
        ) {

            alert("Invalid case-link review request.");
            return;
        }

        if (!getToken()) {
            redirectToLogin();
            return;
        }

        let remarks = "";

        if (
            reviewStatus === "REJECTED" ||
            reviewStatus === "NEEDS_MORE_INFORMATION"
        ) {

            remarks = window.prompt(
                reviewStatus === "REJECTED"
                    ? "Enter the reason for rejecting this case link:"
                    : "What additional information is required?"
            );

            if (remarks === null) return;

            remarks = remarks.trim();

            if (!remarks) {
                alert("Remarks are required.");
                return;
            }
        }

        const confirmed = window.confirm(
            `Are you sure you want to mark this link as ${reviewStatus}?`
        );

        if (!confirmed) return;

        try {

            const response = await fetch(
                `/api/linking/links/${encodeURIComponent(Number(linkId))}/review`,
                {
                    method: "PATCH",

                    headers: {
                        ...authHeaders(),
                        "Content-Type": "application/json"
                    },

                    credentials: "same-origin",

                    body: JSON.stringify({
                        review_status: reviewStatus,
                        review_remarks: remarks || null
                    })
                }
            );

            const result = await response.json().catch(
                () => ({})
            );

            if (response.status === 401) {
                redirectToLogin();
                return;
            }

            if (response.status === 403) {
                throw new Error(
                    result.detail ||
                    "You are not authorized to review this case link."
                );
            }

            if (!response.ok) {
                throw new Error(
                    result.detail ||
                    "Unable to save the case-link review."
                );
            }

            alert(
                result.message ||
                `Case link ${reviewStatus} successfully.`
            );

            await loadDashboard();

        } catch (error) {

            alert(
                error.message ||
                "An unexpected error occurred."
            );
        }
    }


    // =====================================================
    // DYNAMIC VIEW / REVIEW BUTTON EVENTS
    // =====================================================

    document.addEventListener("click", async function(event) {

        const target = event.target;

        if (!(target instanceof Element)) return;


        // FIR SEARCH RESULT SELECTION

        const firResult = target.closest(
            "[data-select-fir]"
        );

        if (firResult) {

            const firId = Number(
                firResult.dataset.selectFir
            );

            if (
                Number.isInteger(firId) &&
                firId > 0
            ) {

                const resultsContainer = $("firSearchResults");

                const matchingResult = Array.from(
                    resultsContainer?.querySelectorAll("[data-select-fir]") || []
                ).find(
                    element =>
                        Number(element.dataset.selectFir) === firId
                );

                const firNumber =
                    matchingResult?.querySelector("strong")?.textContent ||
                    "FIR Record";

                const firDetails =
                    matchingResult?.querySelector("small")?.textContent || "";

                const parts = firDetails
                    .split("|")
                    .map(value => value.trim());

                const firObject = {
                    id: firId,
                    fir_number: firNumber,
                    station_name: parts[0] || "Not available",
                    incident_type: parts[1] || "Not available",
                    date: parts[2] || "Not available"
                };

                addFirToSelect(firObject);

                await loadSelectedFir(
                    firId,
                    firObject
                );
            }

            return;
        }


        // REVIEW BUTTON

        const reviewButton = target.closest(
            "[data-review-link]"
        );

        if (reviewButton) {

            const linkId = Number(
                reviewButton.dataset.reviewLink
            );

            const status =
                reviewButton.dataset.reviewStatus;

            if (
                !Number.isInteger(linkId) ||
                linkId <= 0
            ) {
                return;
            }

            reviewButton.disabled = true;

            try {

                await submitCaseLinkReview(
                    linkId,
                    status
                );

            } finally {

                if (reviewButton.isConnected) {
                    reviewButton.disabled = false;
                }
            }

            return;
        }


        // DETAIL BUTTON

        const detailButton = target.closest(
            "[data-link-details]"
        );

        if (detailButton) {

            const linkId = Number(
                detailButton.dataset.linkDetails
            );

            if (
                Number.isInteger(linkId) &&
                linkId > 0
            ) {
                await loadLinkDetails(linkId);
            }
        }
    });


    // FIR SEARCH RESULT KEYBOARD SUPPORT

    document.addEventListener("keydown", async function(event) {

        const target = event.target;

        if (!(target instanceof Element)) return;

        if (
            !target.matches(".fir-search-result") ||
            !["Enter", " "].includes(event.key)
        ) {
            return;
        }

        event.preventDefault();

        const firId = Number(
            target.dataset.selectFir
        );

        if (
            !Number.isInteger(firId) ||
            firId <= 0
        ) {
            return;
        }

        const firNumber =
            target.querySelector("strong")?.textContent ||
            "FIR Record";

        const details =
            target.querySelector("small")?.textContent || "";

        const parts = details
            .split("|")
            .map(value => value.trim());

        const firObject = {
            id: firId,
            fir_number: firNumber,
            station_name: parts[0] || "Not available",
            incident_type: parts[1] || "Not available",
            date: parts[2] || "Not available"
        };

        addFirToSelect(firObject);

        await loadSelectedFir(
            firId,
            firObject
        );
    });
        // =====================================================
    // SINGLE CASE-LINK DETAIL
    // =====================================================

    async function loadLinkDetails(linkId) {

        const summary = $("linkDetailSummary");

        if (!summary) return;

        summary.textContent =
            "Loading case-link explanation...";

        try {

            const link = await getJSON(
                `${API}/case-links/${encodeURIComponent(linkId)}`
            );

            if (!link || typeof link !== "object") {
                throw new Error(
                    "Invalid case-link response from the server."
                );
            }

            const fir1 = link.fir_1 || {};
            const fir2 = link.fir_2 || {};

            setText(
                "detailReviewStatus",
                link.review_status || "UNKNOWN"
            );

            if ($("detailReviewStatus")) {

                $("detailReviewStatus").className =
                    `status-pill ${statusClass(link.review_status)}`;
            }

            summary.innerHTML = `

                <div class="mb-2">
                    <strong>FIR A:</strong>
                    ${escapeHTML(
                        fir1.fir_number || "Restricted"
                    )}

                    &nbsp; | &nbsp;

                    <strong>Station:</strong>
                    ${escapeHTML(
                        fir1.station_name || "Restricted"
                    )}
                </div>

                <div class="mb-2">
                    <strong>FIR B:</strong>
                    ${escapeHTML(
                        fir2.fir_number || "Restricted"
                    )}

                    &nbsp; | &nbsp;

                    <strong>Station:</strong>
                    ${escapeHTML(
                        fir2.station_name || "Restricted"
                    )}
                </div>

                <div class="mb-2">
                    <strong>Mathematical Score:</strong>
                    ${formatPercent(link.math_score)}

                    &nbsp; | &nbsp;

                    <strong>ML Score:</strong>
                    ${formatPercent(link.ml_score)}
                </div>

                <div class="mb-2">
                    <strong>Final Review Score:</strong>
                    ${formatPercent(link.final_review_score)}
                </div>

                <div class="mb-2">
                    <strong>ML Model:</strong>
                    ${escapeHTML(
                        link.ml_model_version || "Not recorded"
                    )}
                </div>

                <div>
                    <strong>Review Remarks:</strong>
                    ${escapeHTML(
                        link.review_remarks || "No remarks recorded"
                    )}
                </div>
            `;


            if (!link.both_firs_visible) {

                summary.insertAdjacentHTML(
                    "beforeend",
                    `
                    <div class="notice mt-3">
                        One FIR is outside your direct authorization.
                        Attribute-level details are restricted.
                    </div>
                    `
                );

                renderAttributeGroup(
                    "matchedAttributes",
                    {},
                    "Attribute details are restricted."
                );

                renderAttributeGroup(
                    "differentAttributes",
                    {},
                    "Attribute details are restricted."
                );

                renderAttributeGroup(
                    "missingAttributes",
                    [],
                    "Attribute details are restricted."
                );

                return;
            }


            renderAttributeGroup(
                "matchedAttributes",
                link.matched_attributes,
                "No matched attributes recorded."
            );

            renderAttributeGroup(
                "differentAttributes",
                link.different_attributes,
                "No different attributes recorded."
            );

            renderAttributeGroup(
                "missingAttributes",
                link.missing_attributes,
                "No missing attributes recorded."
            );


            const detailPanel = $("linkDetailPanel");

            if (detailPanel) {

                detailPanel.scrollIntoView({
                    behavior: "smooth",
                    block: "start"
                });
            }

        } catch (error) {

            summary.textContent =
                `Unable to load details: ${error.message}`;

            renderAttributeGroup(
                "matchedAttributes",
                {},
                "Unable to load."
            );

            renderAttributeGroup(
                "differentAttributes",
                {},
                "Unable to load."
            );

            renderAttributeGroup(
                "missingAttributes",
                [],
                "Unable to load."
            );
        }
    }


    // =====================================================
    // GENERIC BAR CHARTS
    // =====================================================

    function renderBars(
        containerId,
        items,
        labelKey,
        valueKey
    ) {

        const container = $(containerId);

        if (!container) return;

        if (!Array.isArray(items) || items.length === 0) {

            showEmpty(
                container,
                "No records available for this period."
            );

            return;
        }

        const max = Math.max(
            1,
            ...items.map(
                item => Number(item[valueKey] || 0)
            )
        );

        container.innerHTML = items.map(item => {

            const value = Number(
                item[valueKey] || 0
            );

            const width = Math.max(
                0,
                (value / max) * 100
            );

            return `
                <div class="bar-list-item">

                    <div class="bar-label">

                        <span>
                            ${escapeHTML(
                                item[labelKey] ?? "Not specified"
                            )}
                        </span>

                        <strong>
                            ${formatNumber(value)}
                        </strong>

                    </div>

                    <div class="bar-track">
                        <span style="width:${width}%"></span>
                    </div>

                </div>
            `;

        }).join("");
    }


    // =====================================================
    // MONTHLY TREND CHART
    // =====================================================

    
function renderMonthlyChart(items) {
    const canvas = document.getElementById("monthlyChart");

    if (!canvas) return;

    if (typeof Chart === "undefined") {
        const parent = canvas.parentElement;

        if (parent) {
            parent.innerHTML = `
                <div class="detail-empty">
                    Chart.js could not be loaded.
                    Please check the Chart.js script.
                </div>
            `;
        }
        return;
    }

    // Destroy previous chart before refreshing
    if (monthlyChartInstance) {
        monthlyChartInstance.destroy();
        monthlyChartInstance = null;
    }

    // Accept only valid API records
    const monthlyItems = (Array.isArray(items) ? items : [])
        .map(item => {
            const period =
                item.period ??
                item.month ??
                item.label ??
                item.month_name ??
                "";

            const count = Number(
                item.count ??
                item.total_firs ??
                item.fir_count ??
                item.total ??
                0
            );

            return {
                period: String(period).trim(),
                count
            };
        })
        .filter(item =>
            item.period &&
            Number.isFinite(item.count) &&
            item.count >= 0
        )
        .sort((a, b) => a.period.localeCompare(b.period));

    if (monthlyItems.length === 0) {
        const parent = canvas.parentElement;

        if (parent) {
            parent.innerHTML = `
                <div class="detail-empty">
                    No monthly FIR records are available from the API.
                </div>
            `;
        }
        return;
    }

    const labels = monthlyItems.map(item => item.period);
    const values = monthlyItems.map(item => item.count);

    monthlyChartInstance = new Chart(canvas.getContext("2d"), {
        type: "bar",

        data: {
            labels: labels,
            datasets: [{
                label: "Number of FIRs",
                data: values,
                backgroundColor: "rgba(37, 99, 235, 0.75)",
                borderColor: "rgb(37, 99, 235)",
                borderWidth: 1,
                borderRadius: 6,
                maxBarThickness: 48
            }]
        },

        options: {
            responsive: true,
            maintainAspectRatio: false,

            interaction: {
                intersect: false,
                mode: "index"
            },

            plugins: {
                legend: {
                    display: true,
                    position: "top"
                },

                tooltip: {
                    callbacks: {
                        label: context =>
                            `FIR Records: ${context.parsed.y}`
                    }
                }
            },

            scales: {
                x: {
                    title: {
                        display: true,
                        text: "Incident Month"
                    },

                    grid: {
                        display: false
                    }
                },

                y: {
                    beginAtZero: true,

                    title: {
                        display: true,
                        text: "Number of FIRs"
                    },

                    ticks: {
                        precision: 0,
                        stepSize: 1
                    }
                }
            }
        }
    });
}



    // =====================================================
    // GEOGRAPHIC HOTSPOTS
    // =====================================================

    function renderHotspots(items) {

        const container = $("hotspotsList");

        if (!container) return;

        if (!Array.isArray(items) || items.length === 0) {

            showEmpty(
                container,
                "No coordinate clusters available. FIR records need valid latitude and longitude values."
            );

            return;
        }

        container.innerHTML = items
            .slice(0, 10)
            .map(item => {

                const latitude = Number(item.latitude);
                const longitude = Number(item.longitude);

                const validCoordinates =
                    Number.isFinite(latitude) &&
                    Number.isFinite(longitude);

                return `
                    <div class="hotspot-item">

                        <strong>
                            ${escapeHTML(
                                item.label || "Recorded location"
                            )}
                        </strong>

                        <div class="mt-1">
                            ${formatNumber(item.fir_count)}
                            FIR record(s)
                        </div>

                        <div class="muted-text mt-1">
                            ${
                                validCoordinates
                                    ? `${latitude.toFixed(4)}, ${longitude.toFixed(4)}`
                                    : "Coordinates unavailable"
                            }
                        </div>

                    </div>
                `;

            }).join("");
    }


    // =====================================================
    // MODEL PERFORMANCE
    // =====================================================

    function renderModel(model) {

        const info = $("modelInfo");
        const metricsContainer = $("modelMetrics");
        const comparisonBody = $("modelComparison");

        if (!info || !metricsContainer || !comparisonBody) {
            return;
        }

        if (!model || !model.available) {

            info.textContent =
                model?.message ||
                "Model metadata is not available.";

            metricsContainer.innerHTML = "";

            comparisonBody.innerHTML = `
                <tr>
                    <td colspan="7">
                        Model comparison is unavailable.
                    </td>
                </tr>
            `;

            return;
        }

        info.innerHTML = `

            <div>
                <strong>
                    ${escapeHTML(
                        model.model_name || "Unknown model"
                    )}
                </strong>
            </div>

            <div class="mt-2">
                <strong>Version:</strong>
                ${escapeHTML(
                    model.model_version || "Not recorded"
                )}
            </div>

            <div class="mt-1">
                <strong>Trained at:</strong>
                ${escapeHTML(
                    model.trained_at || "Not recorded"
                )}
            </div>

            <div class="mt-1">
                <strong>Dataset:</strong>
                ${formatNumber(model.dataset_size)}
                evaluation FIR-pair records
            </div>

            <div class="mt-1">
                <strong>Training records:</strong>
                ${formatNumber(model.train_records)}

                &nbsp; | &nbsp;

                <strong>Test records:</strong>
                ${formatNumber(model.test_records)}
            </div>

            <div class="notice mt-3">
                Evaluation metrics are calculated from the saved
                evaluation dataset. They are prototype results and
                are not validated real-world police performance.
            </div>
        `;

        const metrics = model.selected_metrics || {};

        const metricNames = [
            ["Accuracy", "accuracy"],
            ["Precision", "precision"],
            ["Recall", "recall"],
            ["F1 Score", "f1_score"],
            ["ROC-AUC", "roc_auc"],
            ["False Positive Rate", "false_positive_rate"]
        ];

        metricsContainer.innerHTML = metricNames.map(
            ([label, key]) => {

                return `
                    <div class="metric-card">

                        <small>
                            ${escapeHTML(label)}
                        </small>

                        <strong>
                            ${formatPercent(metrics[key])}
                        </strong>

                    </div>
                `;
            }
        ).join("");


        const comparison = model.model_comparison || {};

        const rows = Object.entries(comparison);

        if (rows.length === 0) {

            comparisonBody.innerHTML = `
                <tr>
                    <td colspan="7">
                        No model comparison data available.
                    </td>
                </tr>
            `;

            return;
        }

        comparisonBody.innerHTML = rows.map(
            ([name, values]) => {

                values = values || {};

                return `
                    <tr>

                        <td>
                            <strong>
                                ${escapeHTML(name)}
                            </strong>
                        </td>

                        <td>
                            ${formatPercent(values.accuracy)}
                        </td>

                        <td>
                            ${formatPercent(values.precision)}
                        </td>

                        <td>
                            ${formatPercent(values.recall)}
                        </td>

                        <td>
                            ${formatPercent(values.f1_score)}
                        </td>

                        <td>
                            ${formatPercent(values.roc_auc)}
                        </td>

                        <td>
                            ${formatPercent(values.false_positive_rate)}
                        </td>

                    </tr>
                `;
            }
        ).join("");
    }


    // =====================================================
    // PROFESSIONAL INVESTIGATION RELATIONSHIP NETWORK
    // UPDATED: SPACING AND OVERLAP PREVENTION
    // =====================================================

    function renderNetwork(data) {
data = data || {};

const container = $("networkCanvas");

if (!container) return;


// =================================================
// NETWORK STATISTICS
// =================================================

setText("networkNodes", formatNumber(data.node_count));
setText("networkEdges", formatNumber(data.edge_count));
setText("networkComponents", formatNumber(data.component_count));
setText("networkAccepted", formatNumber(data.accepted_links));


// =================================================
// CHECK CYTOSCAPE
// =================================================

if (typeof cytoscape === "undefined") {

    container.innerHTML = `
        <div class="network-empty">
            <i class="bi bi-exclamation-circle"></i>
            <h4>Network library unavailable</h4>
            <p>Unable to load Cytoscape.js.</p>
        </div>
    `;

    return;
}


// =================================================
// DESTROY PREVIOUS GRAPH INSTANCE
// =================================================

if (networkInstance) {

    networkInstance.destroy();

    networkInstance = null;
}


// =================================================
// GET API ELEMENTS
// =================================================

const sourceNodes = Array.isArray(data.nodes)
    ? data.nodes
    : [];

const sourceEdges = Array.isArray(data.edges)
    ? data.edges
    : [];


if (!sourceNodes.length) {

    container.innerHTML = `
        <div class="network-empty">
            <i class="bi bi-diagram-3"></i>
            <h4>No investigation network available</h4>
            <p>
                No authorized FIR records are available
                for the current account.
            </p>
        </div>
    `;

    return;
}


// =================================================
// CLONE API NODES
// =================================================

const nodes = sourceNodes.map(element => {

    const cloned = JSON.parse(JSON.stringify(element));

    cloned.data = cloned.data || {};

    const nodeType = String(
        cloned.data.type || ""
    ).toUpperCase();

    const nodeId = String(
        cloned.data.id || ""
    );

    const isExternal =
        nodeType.includes("EXTERNAL") ||
        nodeId.startsWith("FIR_EXTERNAL:") ||
        nodeId.startsWith("EXTERNAL:");

    cloned.data.node_category = isExternal
        ? "EXTERNAL_FIR"
        : "FIR";


    if (isExternal) {

        cloned.data.original_label =
            cloned.data.label || "";

        cloned.data.label =
            "External FIR\n(Restricted)";

    } else {

        cloned.data.label =
            cloned.data.label || "FIR Record";
    }

    return cloned;
});


// =================================================
// CLONE API EDGES
// =================================================

const edges = sourceEdges.map(element => {

    const cloned = JSON.parse(JSON.stringify(element));

    cloned.data = cloned.data || {};

    return cloned;
});


// =================================================
// BUILD ADJACENCY LIST
// =================================================

const adjacency = new Map();

nodes.forEach(node => {

    const id = String(node.data.id);

    adjacency.set(id, []);

});


edges.forEach(edge => {

    const source = String(edge.data.source);
    const target = String(edge.data.target);

    if (
        adjacency.has(source) &&
        adjacency.has(target)
    ) {

        adjacency.get(source).push(target);
        adjacency.get(target).push(source);
    }

});


// =================================================
// FIND CONNECTED COMPONENTS USING BFS
// =================================================

const visited = new Set();

const components = [];

adjacency.forEach((_, startNode) => {

    if (visited.has(startNode)) {
        return;
    }

    const queue = [startNode];

    const component = [];

    visited.add(startNode);

    while (queue.length > 0) {

        const current = queue.shift();

        component.push(current);

        const neighbours =
            adjacency.get(current) || [];

        neighbours.forEach(neighbour => {

            if (!visited.has(neighbour)) {

                visited.add(neighbour);

                queue.push(neighbour);
            }

        });

    }

    components.push(component);

});


// =================================================
// ADAPTIVE FORCE-DIRECTED LAYOUT
// =================================================

const nodeCount = nodes.length;
const edgeCount = edges.length;

const isLargeNetwork = nodeCount >= 100;

const networkLayout =
    GraphEnhancements.getAdaptiveLayout(
        nodeCount,
        edgeCount
    );


// =================================================
// EMPTY GRAPH CONTAINER
// =================================================

container.innerHTML = "";


// =================================================
// CREATE CYTOSCAPE GRAPH
// =================================================

networkInstance = cytoscape({

    container: container,

    elements: [
        ...nodes,
        ...edges
    ],

    layout: networkLayout,

    minZoom: 0.15,

    maxZoom: 2.5,

    wheelSensitivity: 0.18,

    style: [

        // =========================================
        // DEFAULT FIR NODE
        // =========================================

        {
            selector: "node",

            style: {

                "label": "data(label)",

                "shape": "ellipse",

                "width": 68,

                "height": 68,

                "background-color": "#2563eb",

                "border-width": 3,

                "border-color": "#dbeafe",

                "color": "#172b4d",

                "font-family": "Inter, Segoe UI, sans-serif",

                "font-size": 10,

                "font-weight": 600,

                "text-wrap": "wrap",

                "text-max-width": 125,

                "text-valign": "bottom",

                "text-halign": "center",

                "text-margin-y": 14,

                "overlay-opacity": 0,

                "transition-property":
                    "background-color, border-width, width, height, opacity",

                "transition-duration": 180
            }
        },


        // =========================================
        // NORMAL FIR NODE
        // =========================================

        {
            selector: 'node[node_category = "FIR"]',

            style: {

                "background-color": "#2563eb",

                "border-color": "#bfdbfe",

                "shape": "ellipse",

                "width": 68,

                "height": 68

            }
        },


        // =========================================
        // RESTRICTED EXTERNAL FIR
        // =========================================

        {
            selector: 'node[node_category = "EXTERNAL_FIR"]',

            style: {

                "background-color": "#64748b",

                "border-color": "#cbd5e1",

                "border-style": "dashed",

                "shape": "diamond",

                "width": 58,

                "height": 58,

                "font-size": 9

            }
        },


        // =========================================
        // NODE HOVER
        // =========================================

        {
            selector: "node:active",

            style: {

                "border-width": 5,

                "border-color": "#93c5fd",

                "width": 76,

                "height": 76

            }
        },


        // =========================================
        // DEFAULT RELATIONSHIP EDGE
        // =========================================

        {
            selector: "edge",

            style: {

                "width": 3,

                "line-color": "#16a34a",

                "curve-style": "bezier",

                "target-arrow-shape": "none",

                "source-arrow-shape": "none",

                "line-cap": "round",

                "opacity": 0.85,

                "overlay-opacity": 0,

                "transition-property":
                    "line-color, width, opacity",

                "transition-duration": 180

            }
        },


        // =========================================
        // ACCEPTED RELATIONSHIPS
        // =========================================

        {
            selector: 'edge[status = "ACCEPTED"]',

            style: {

                "line-color": "#15803d",

                "width": 3.5,

                "opacity": 1

            }
        },


        // =========================================
        // EDGE HOVER
        // =========================================

        {
            selector: "edge:active",

            style: {

                "width": 6,

                "opacity": 1

            }
        },


        // =========================================
        // FOCUS MODE - DIM UNRELATED ELEMENTS
        // =========================================

        {
            selector: ".ge-dimmed",

            style: {

                "opacity": 0.12,

                "transition-property": "opacity",

                "transition-duration": 200

            }
        },


        // =========================================
        // FILTERED ELEMENTS
        // =========================================

        {
            selector: ".ge-filtered",

            style: {

                "display": "none"

            }
        },


        // =========================================
        // FOCUSED FIR NODE
        // =========================================

        {
            selector: "node.ge-focused",

            style: {

                "border-width": 6,

                "border-color": "#f59e0b",

                "background-color": "#1d4ed8",

                "opacity": 1

            }
        },


        // =========================================
        // CONNECTED FIR NODES
        // =========================================

        {
            selector: "node.ge-connected",

            style: {

                "border-width": 5,

                "border-color": "#facc15",

                "opacity": 1

            }
        },


        // =========================================
        // FOCUSED RELATIONSHIP
        // =========================================

        {
            selector: "edge.ge-focused",

            style: {

                "line-color": "#f59e0b",

                "width": 5,

                "opacity": 1

            }
        }

    ]

});


// =================================================
// INITIALIZE GRAPH ENHANCEMENTS
// IMPORTANT: AFTER CYTOSCAPE CREATION
// =================================================

GraphEnhancements.initialize(networkInstance);


// =================================================
// NETWORK READY
// =================================================

networkInstance.ready(() => {

    networkInstance.fit(
        undefined,
        isLargeNetwork ? 90 : 70
    );

    // Automatically focus selected FIR when available.
    if (selectedFirId) {

        const selectedNode = networkInstance.nodes().filter(node => {

            const nodeData = node.data();

            return (
                Number(nodeData.fir_id) === Number(selectedFirId) ||
                String(node.id()) === String(selectedFirId)
            );

        }).first();
        

        if (selectedNode && selectedNode.length) {

            GraphEnhancements.focusNode(
                selectedNode.id()
            );
        }
    }

});


// =================================================
// NODE CLICK
// =================================================

networkInstance.on(
    "tap",
    "node",
    event => {

        const selectedElement = event.target;

        const node = selectedElement.data();

        const isExternal =
            node.node_category === "EXTERNAL_FIR";

        if (isExternal) {

            const summary = $("linkDetailSummary");

            if (summary) {

                summary.textContent =
                    "This is an external FIR reference. " +
                    "Its identifying details are restricted " +
                    "under the current access permissions.";
            }

            return;
        }


        // Focus selected FIR and its connected elements.

        GraphEnhancements.focusNode(
            selectedElement.id()
        );


        if (node.fir_id) {

            const summary = $("linkDetailSummary");

            if (summary) {

                summary.textContent =
                    `Selected FIR: ${node.label}. ` +
                    "Select an accepted relationship " +
                    "to view its mathematical explanation.";
            }
        }

    }
);


// =================================================
// EDGE CLICK
// =================================================

networkInstance.on(
    "tap",
    "edge",
    event => {

        const edge = event.target.data();

        if (!edge || !edge.link_id) {
            return;
        }

        loadLinkDetails(edge.link_id);

        const detailPanel = $("linkDetailPanel");

        if (detailPanel) {

            detailPanel.scrollIntoView({

                behavior: "smooth",

                block: "start"

            });
        }

    }
);
}


    // =====================================================
    // LOAD NETWORK
    // Full network if no FIR selected.
    // Focused network if a FIR is selected.
    // =====================================================

    async function loadNetwork() {

        const requestNumber = ++networkRequestNumber;

        try {

            let endpoint = `${API}/network`;

            if (selectedFirId) {

                endpoint =
                    `${API}/fir-network/${encodeURIComponent(selectedFirId)}?limit=50`;
            }

            const data = await getJSON(endpoint);

            if (requestNumber !== networkRequestNumber) {
                return;
            }

            renderNetwork(data);

            if (selectedFirId) {

                setText(
                    "networkDescription",
                    `Focused accepted-relationship network for FIR ${getFirNumber(selectedFirData)}.`
                );

            } else {

                setText(
                    "networkDescription",
                    "Interactive visualization of authorized FIRs and officer-accepted case relationships."
                );
            }

        } catch (error) {

            if (requestNumber !== networkRequestNumber) {
                return;
            }

            const container = $("networkCanvas");

            if (container) {

                container.innerHTML = `
                    <div class="network-empty">
                        <i class="bi bi-exclamation-circle"></i>
                        <h4>Unable to load investigation network</h4>
                        <p>${escapeHTML(error.message)}</p>
                    </div>
                `;
            }

            setText("networkNodes", "—");

            setText("networkEdges", "—");

            setText("networkComponents", "—");

            setText("networkAccepted", "—");
        }
    }


    // =====================================================
    // LOAD OVERVIEW
    // =====================================================

    
async function loadOverview() {

    try {

        clearError();

        const periodSelect = $("periodSelect");

        const days = periodSelect
            ? periodSelect.value
            : "365";

        // FETCH OVERVIEW AND DASHBOARD STATS
        const [data, dashboardStats] = await Promise.all([

            getJSON(
                `${API}/overview?days=${encodeURIComponent(days)}`
            ),

            getJSON("/api/dashboard/stats")

        ]);

        const overview = data.overview || {};

        const reviews = data.case_link_reviews || {};

        const recentLinks = data.recent_case_links || [];


        // MAIN STATISTICS

        setText(
            "totalFirs",
            formatNumber(overview.total_firs)
        );

        setText(
            "totalLinks",
            formatNumber(overview.total_case_links)
        );

        setText(
            "pendingLinks",
            formatNumber(overview.pending_reviews)
        );

        setText(
            "acceptedLinks",
            formatNumber(overview.accepted_links)
        );


        // SCORE CARDS

        renderScores(overview);


        // OFFICER REVIEW DISTRIBUTION

        renderReviewBars(reviews);


        // GROUND-TRUTH DISTRIBUTION

        renderPairLabelDistribution(
            data.pair_label_distribution || {}
        );


        // RECENT CASE LINKS

        renderLinks(recentLinks);


        // PRIORITY CENTER

        renderPriorityCenter(
            recentLinks,
            dashboardStats
        );


        // RECENT INVESTIGATION ACTIVITY

        renderRecentActivity(
            recentLinks,
            dashboardStats
        );


        // CROSS-STATION INTELLIGENCE

        renderCrossStationIntelligence(recentLinks);


        // INCIDENT TYPE DISTRIBUTION

        renderBars(
            "incidentTypeBars",
            data.incident_type_distribution || [],
            "type",
            "count"
        );


        // STATION COMPARISON

        renderBars(
            "stationBars",
            data.station_comparison || [],
            "station_name",
            "total_firs"
        );


        // GEOGRAPHIC HOTSPOTS

        renderHotspots(
            data.spatial_analysis?.coordinate_hotspots || []
        );


        // MONTHLY TREND

        const monthlyData = data.temporal_analysis?.monthly || [];

console.log("MONTHLY API DATA:", monthlyData);

renderMonthlyChart(monthlyData);


        // MODEL PERFORMANCE

        renderModel(
            data.model_performance
        );


        // LAST UPDATED

        const updated = new Date().toLocaleString("en-IN");

        setText(
            "updatedAt",
            `Updated ${updated}`
        );

        setText(
            "lastUpdated",
            `Last refreshed: ${updated}`
        );

    } catch (error) {

        console.error(
            "Intelligence Dashboard Error:",
            error
        );

        showError(
            error.message || "Unable to load intelligence dashboard data."
        );

    }
}



    // =====================================================
    // DASHBOARD LOADER
    // =====================================================

    async function loadDashboard() {

        clearError();

        const refreshButton = $("refreshButton");

        if (refreshButton) {

            refreshButton.disabled = true;

            refreshButton.innerHTML = `
                <span class="spinner-border spinner-border-sm me-1"></span>
                Loading
            `;
        }

        try {

            await loadOverview();

            await loadNetwork();

        } catch (error) {

            showError(error.message);

            const body = $("linksBody");

            if (body) {

                body.innerHTML = `
                    <tr>
                        <td colspan="8" class="text-center text-danger">
                            ${escapeHTML(error.message)}
                        </td>
                    </tr>
                `;
            }

        } finally {

            if (refreshButton) {

                refreshButton.disabled = false;

                refreshButton.innerHTML = `
                    <i class="bi bi-arrow-clockwise me-1"></i>
                    Refresh
                `;
            }
        }
    }


    // =====================================================
    // EVENT LISTENERS
    // =====================================================


    // REFRESH BUTTON

    const refreshButton = $("refreshButton");

    if (refreshButton) {

        refreshButton.addEventListener(
            "click",
            loadDashboard
        );
    }


    // PERIOD SELECTOR

    const periodSelect = $("periodSelect");

    if (periodSelect) {

        periodSelect.addEventListener(
            "change",
            loadDashboard
        );
    }


    // FIT NETWORK BUTTON

    const fitNetworkButton = $("fitNetworkButton");

    if (fitNetworkButton) {

        fitNetworkButton.addEventListener(
            "click",
            () => {

                if (networkInstance) {

                    networkInstance.fit(
                        undefined,
                        70
                    );
                }
            }
        );
    }


    // LOGOUT BUTTON

    const logoutButton = $("logoutButton");

    if (logoutButton) {

        logoutButton.addEventListener(
            "click",
            () => {

                sessionStorage.clear();

                localStorage.removeItem("access_token");

                localStorage.removeItem("token");

                window.location.replace("/");
            }
        );
    }


    // =====================================================
    // INITIALIZATION
    // =====================================================

    updateFirExplorerControls();

    loadDashboard();

});