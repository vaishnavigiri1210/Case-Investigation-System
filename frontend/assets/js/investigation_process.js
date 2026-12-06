
"use strict";

/*
 * Investigation Process Mining
 *
 * Backend:
 * GET /api/math-intelligence/process-mining
 *
 * Uses actual InvestigationEvent records only.
 * No dummy events, synthetic process data, or fabricated metrics.
 */

const PM_API = "/api/math-intelligence/process-mining";

const pmState = {
    loading: false,
    events: [],
    activities: [],
    flow: [],
    transitions: [],
    bottlenecks: [],
    caseDurations: [],
    conformance: {},
    summary: {},
    raw: {}
};

/* -------------------------------------------------------
   INITIALIZATION
------------------------------------------------------- */

document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("refreshBtn")
        ?.addEventListener("click", loadProcessAnalysis);

    document.getElementById("analyzeBtn")
        ?.addEventListener("click", loadProcessAnalysis);

    document.getElementById("applyFilterBtn")
        ?.addEventListener("click", applyFilters);

    document.getElementById("processSearch")
        ?.addEventListener("input", applyFilters);

    document.getElementById("processType")
        ?.addEventListener("change", applyFilters);

    document.getElementById("eventLimit")
        ?.addEventListener("change", renderEventTable);

    loadProcessAnalysis();
});


/* -------------------------------------------------------
   AUTHENTICATION
------------------------------------------------------- */

function pmHeaders() {
    const token =
        sessionStorage.getItem("access_token") ||
        sessionStorage.getItem("token");

    const tokenType =
        sessionStorage.getItem("token_type") || "Bearer";

    if (!token) {
        throw new Error("Login session not found. Please log in again.");
    }

    return {
        Authorization: `${tokenType} ${token}`,
        Accept: "application/json"
    };
}


/* -------------------------------------------------------
   API REQUEST
------------------------------------------------------- */

async function pmRequest() {
    const response = await fetch(PM_API, {
        method: "GET",
        headers: pmHeaders(),
        credentials: "same-origin"
    });

    if (response.status === 401) {
        throw new Error("Your session has expired. Please log in again.");
    }

    if (response.status === 403) {
        throw new Error(
            "You are not authorized to access this process analysis."
        );
    }

    if (!response.ok) {
        let message = `API request failed (${response.status}).`;

        try {
            const errorData = await response.json();

            if (typeof errorData.detail === "string") {
                message = errorData.detail;
            } else if (Array.isArray(errorData.detail)) {
                message = errorData.detail
                    .map(item => item.msg || JSON.stringify(item))
                    .join("; ");
            } else {
                message = errorData.message || message;
            }
        } catch (_) {
            // Keep the HTTP error message.
        }

        throw new Error(message);
    }

    return response.json();
}


/* -------------------------------------------------------
   LOAD AND NORMALIZE BACKEND DATA
------------------------------------------------------- */

async function loadProcessAnalysis() {
    if (pmState.loading) return;

    pmState.loading = true;
    setBusy(true);
    clearAlert();

    try {
        const payload = await pmRequest();
        const data = unwrapResponse(payload);

        if (!data || typeof data !== "object" || Array.isArray(data)) {
            throw new Error("The process-mining API returned an invalid response.");
        }

        pmState.raw = data;

        pmState.summary = isObject(data.summary)
            ? data.summary
            : {};

        pmState.events = firstArray(
            data.events
        );

        pmState.activities = firstArray(
            data.activities
        );

        pmState.flow = firstArray(
            data.process_flow
        );

        pmState.transitions = firstArray(
            data.transitions
        );

        pmState.bottlenecks = firstArray(
            data.bottlenecks
        );

        pmState.caseDurations = firstArray(
            data.case_durations
        );

        pmState.conformance = isObject(data.conformance)
            ? data.conformance
            : {};

        renderAll();

      const eventCount = pmState.events.length;

const analysisStatus = String(
    pmState.raw.status ||
    pmState.conformance.status ||
    ""
).toLowerCase();

if (
    analysisStatus === "insufficient_data" ||
    analysisStatus === "not_available" ||
    eventCount === 0
) {
    showAlert(
        "Insufficient investigation-event data is available for process mining. No process metrics or events have been fabricated.",
        "warning"
    );
} else {
    showAlert(
        `Process analysis loaded successfully. ${formatNumber(eventCount)} actual investigation events received.`,
        "success"
    );
}

    } catch (error) {
        console.error("Process mining error:", error);

        showAlert(
            error.message || "Unable to load process analysis.",
            "danger"
        );

        renderError();

    } finally {
        pmState.loading = false;
        setBusy(false);
    }
}


function unwrapResponse(payload) {
    if (!payload || typeof payload !== "object") {
        return {};
    }

    if (
        payload.data &&
        typeof payload.data === "object" &&
        !Array.isArray(payload.data)
    ) {
        return payload.data;
    }

    return payload;
}


function firstArray(...values) {
    for (const value of values) {
        if (Array.isArray(value)) {
            return value;
        }
    }

    return [];
}


function isObject(value) {
    return (
        value !== null &&
        typeof value === "object" &&
        !Array.isArray(value)
    );
}


/* -------------------------------------------------------
   RENDER ALL SECTIONS
------------------------------------------------------- */

function renderAll() {
    renderSummary();
    renderProcessFlow();
    renderActivityFrequency();
    renderBottlenecks();
    renderConformance();
    renderEventTable();
}


/* -------------------------------------------------------
   SUMMARY CARDS
------------------------------------------------------- */

function renderSummary() {
    const summary = pmState.summary;

    const totalEvents = readNumber(
        pmState.raw.total_events,
        summary.total_events,
        summary.event_count,
        pmState.events.length
    );

    const totalProcesses = readNumber(
        pmState.raw.total_cases_with_events,
        summary.total_cases_with_events
    );

    const totalActivities = readNumber(
        summary.total_activities,
        summary.activity_count,
        pmState.activities.length
    );

    const bottleneckCount = pmState.bottlenecks.length;

    setText("totalEvents", formatNumber(totalEvents));

    setText(
        "totalProcesses",
        formatNumber(totalProcesses)
    );

    setText(
        "totalActivities",
        formatNumber(totalActivities)
    );

    setText(
        "bottleneckCount",
        formatNumber(bottleneckCount)
    );

    // Optional HTML element: displayed only if it exists.
    const averageDuration = readOptionalNumber(
        pmState.raw.average_duration_days,
        summary.average_duration_days
    );

    if (averageDuration !== null) {
        setText(
            "averageDuration",
            `${averageDuration.toFixed(2)} days`
        );
    }

    const notice = pmState.raw.notice;

    if (notice) {
        setText("processMiningNotice", notice);
    }
}


/* -------------------------------------------------------
   PROCESS FLOW
------------------------------------------------------- */

function renderProcessFlow() {
    const container = document.getElementById("processFlow");

    if (!container) return;

    const flowData = pmState.flow.length
        ? pmState.flow
        : pmState.transitions;

    if (!flowData.length) {
        container.innerHTML = emptyState(
            "No process flow or transitions were returned by the backend."
        );
        return;
    }

    const isTransitionData = flowData.some(item =>
        isObject(item) &&
        (
            item.from !== undefined ||
            item.to !== undefined
        )
    );

    if (isTransitionData) {
        renderTransitionFlow(container, flowData);
        return;
    }

    const steps = flowData.map(item => {
        if (typeof item === "string") {
            return item;
        }

        if (!isObject(item)) {
            return String(item);
        }

        return (
            item.activity ||
            item.event_type ||
            item.event ||
            item.name ||
            item.label ||
            item.title ||
            "Unnamed activity"
        );
    });

    container.innerHTML = `
        <div class="pm-flow">
            ${steps.map((step, index) => `
                ${index > 0
                    ? `<span class="pm-flow-arrow" aria-hidden="true">→</span>`
                    : ""}
                <div class="pm-flow-step">
                    ${escapeHTML(step)}
                </div>
            `).join("")}
        </div>
    `;
}


function renderTransitionFlow(container, transitions) {
    container.innerHTML = `
        <div class="pm-transition-list">
            ${transitions.map(item => {
                const from = item.from ?? "Unknown";
                const to = item.to ?? "Unknown";

                const count = readOptionalNumber(
                    item.count,
                    item.frequency,
                    item.occurrences
                );

                return `
                    <div class="pm-alert-item">
                        <div class="d-flex align-items-center flex-wrap gap-2">
                            <span class="pm-flow-step">
                                ${escapeHTML(from)}
                            </span>

                            <span class="pm-flow-arrow">→</span>

                            <span class="pm-flow-step">
                                ${escapeHTML(to)}
                            </span>
                        </div>

                        ${count !== null ? `
                            <div class="small pm-muted mt-2">
                                Observed transitions: ${formatNumber(count)}
                            </div>
                        ` : ""}
                    </div>
                `;
            }).join("")}
        </div>
    `;
}


/* -------------------------------------------------------
   ACTIVITY FREQUENCY
------------------------------------------------------- */

function renderActivityFrequency() {
    const container = document.getElementById("activityFrequency");

    if (!container) return;

    if (!pmState.activities.length) {
        container.innerHTML = emptyState(
            "No activity frequency information is available."
        );
        return;
    }

    const normalized = pmState.activities.map(item => {
        if (typeof item === "string") {
            return {
                name: item,
                count: 0
            };
        }

        return {
            name:
                item.activity ||
                item.event_type ||
                item.name ||
                item.label ||
                "Unknown activity",

            count: readNumber(
                item.count,
                item.frequency,
                item.total,
                item.occurrences
            )
        };
    });

    const maxCount = Math.max(
        1,
        ...normalized.map(item => item.count)
    );

    container.innerHTML = normalized.map(item => {
        const percentage = (item.count / maxCount) * 100;

        return `
            <div class="mb-3">
                <div class="d-flex justify-content-between gap-2 mb-1">
                    <span class="small fw-semibold">
                        ${escapeHTML(item.name)}
                    </span>

                    <span class="small pm-muted">
                        ${formatNumber(item.count)}
                    </span>
                </div>

                <div class="pm-bar"
                     role="progressbar"
                     aria-valuenow="${percentage.toFixed(1)}"
                     aria-valuemin="0"
                     aria-valuemax="100"
                     aria-label="${escapeHTML(item.name)} frequency">
                    <div style="width:${percentage.toFixed(1)}%"></div>
                </div>
            </div>
        `;
    }).join("");
}


/* -------------------------------------------------------
   BOTTLENECK OBSERVATIONS
------------------------------------------------------- */

function renderBottlenecks() {
    const container = document.getElementById("bottleneckContainer");

    if (!container) return;

    if (!pmState.bottlenecks.length) {
        container.innerHTML = emptyState(
            "No bottleneck observations were returned by the backend."
        );
        return;
    }

    container.innerHTML = `
        <div class="small pm-muted mb-3">
            These are frequently occurring activities in the recorded
            investigation events. Frequency alone does not prove an
            operational delay or actual bottleneck.
        </div>

        ${pmState.bottlenecks.map(item => {
            const activity =
                item.activity ||
                item.event_type ||
                item.name ||
                "Unnamed activity";

            const count = readOptionalNumber(
                item.count,
                item.frequency,
                item.occurrences
            );

            const reason =
                item.reason ||
                item.explanation ||
                item.description ||
                "Frequent activity observed in the recorded event data.";

            return `
                <div class="pm-alert-item">
                    <div class="d-flex justify-content-between gap-2 flex-wrap">
                        <strong>${escapeHTML(activity)}</strong>

                        <span class="pm-badge">
                            Frequency observation
                        </span>
                    </div>

                    <div class="small pm-muted mt-2">
                        ${escapeHTML(reason)}
                    </div>

                    ${count !== null ? `
                        <div class="small mt-2">
                            Recorded occurrences:
                            <strong>${formatNumber(count)}</strong>
                        </div>
                    ` : ""}
                </div>
            `;
        }).join("")}
    `;
}


/* -------------------------------------------------------
   PROCESS CONFORMANCE
------------------------------------------------------- */

function renderConformance() {
    const data = pmState.conformance;

    const unavailable =
    data.available === false ||
    [
        "not_available",
        "unavailable",
        "insufficient_data"
    ].includes(
        String(data.status || "").toLowerCase()
    );

    if (unavailable) {
        setText("conformingProcesses", "N/A");
        setText("deviatingProcesses", "N/A");
        setText("conformanceRate", "N/A");

        setText(
            "conformanceDetails",
            data.explanation ||
            data.message ||
            "Formal conformance analysis is unavailable because a reference process model has not been configured."
        );

        return;
    }

    const conforming = readOptionalNumber(
        data.conforming_processes,
        data.conforming,
        data.passed
    );

    const deviating = readOptionalNumber(
        data.deviating_processes,
        data.deviating,
        data.failed
    );

    let rate = readOptionalNumber(data.conformance_rate);

    if (rate !== null && rate >= 0 && rate <= 1) {
        rate *= 100;
    }

    if (
        rate === null &&
        conforming !== null &&
        deviating !== null &&
        conforming + deviating > 0
    ) {
        rate = (
            conforming /
            (conforming + deviating)
        ) * 100;
    }

    setText(
        "conformingProcesses",
        conforming === null ? "N/A" : formatNumber(conforming)
    );

    setText(
        "deviatingProcesses",
        deviating === null ? "N/A" : formatNumber(deviating)
    );

    setText(
        "conformanceRate",
        rate === null || !Number.isFinite(rate)
            ? "N/A"
            : `${rate.toFixed(2)}%`
    );

    setText(
        "conformanceDetails",
        data.explanation ||
        data.message ||
        "Conformance information was returned by the backend."
    );
}


/* -------------------------------------------------------
   EVENT TABLE FILTERS
------------------------------------------------------- */

function applyFilters() {
    renderEventTable();
}


function renderEventTable() {
    const tbody = document.getElementById("eventTableBody");

    if (!tbody) return;

    const search = (
        document.getElementById("processSearch")?.value || ""
    ).trim().toLowerCase();

    const category = (
        document.getElementById("processType")?.value || "all"
    ).toLowerCase();

    let filtered = pmState.events.filter(event => {
        if (!isObject(event)) return false;

        const searchable = [
            event.fir_number,
            event.fir,
            event.activity,
            event.event_type,
            event.title,
            event.description,
            event.officer_name,
            event.created_by_name
        ].map(value => String(value ?? "")).join(" ").toLowerCase();

        const matchesSearch =
            !search || searchable.includes(search);

        const eventType = String(
            event.category ||
            event.type ||
            event.event_type ||
            "investigation"
        ).toLowerCase();

        const matchesCategory =
            category === "all" ||
            eventType.includes(category) ||
            (
                category === "investigation" &&
                eventType.includes("event")
            );

        return matchesSearch && matchesCategory;
    });

    const limitValue =
        document.getElementById("eventLimit")?.value || "50";

    if (limitValue !== "all") {
        const limit = Number(limitValue);

        if (Number.isFinite(limit) && limit > 0) {
            filtered = filtered.slice(0, limit);
        }
    }

    setText(
        "eventCountLabel",
        `${formatNumber(filtered.length)} events`
    );

    if (!filtered.length) {
        tbody.innerHTML = `
            <tr>
                <td colspan="5" class="text-center text-secondary py-4">
                    No event records match the selected filters.
                </td>
            </tr>
        `;
        return;
    }

    tbody.innerHTML = filtered.map(event => {
        const fir =
            event.fir_number ||
            event.fir ||
            "Not provided";

        const activity =
            event.activity ||
            event.event_type ||
            event.title ||
            "Unknown activity";

        const date =
            event.event_date ||
            event.created_at ||
            null;

        const officer =
            event.officer_name ||
            event.created_by_name ||
            event.created_by ||
            "Not provided";

        const description =
            event.description ||
            "No description";

        return `
            <tr>
                <td class="fw-semibold">
                    ${escapeHTML(fir)}
                </td>

                <td>
                    ${escapeHTML(activity)}
                </td>

                <td>
                    ${escapeHTML(formatDate(date))}
                </td>

                <td>
                    ${escapeHTML(officer)}
                </td>

                <td>
                    ${escapeHTML(description)}
                </td>
            </tr>
        `;
    }).join("");
}


/* -------------------------------------------------------
   ERROR STATE
------------------------------------------------------- */

function renderError() {
    pmState.events = [];
    pmState.activities = [];
    pmState.flow = [];
    pmState.transitions = [];
    pmState.bottlenecks = [];
    pmState.caseDurations = [];
    pmState.summary = {};
    pmState.conformance = {};

    [
        "totalEvents",
        "totalProcesses",
        "totalActivities",
        "bottleneckCount"
    ].forEach(id => setText(id, "—"));

    const containers = [
        ["processFlow", "Unable to load process flow."],
        ["activityFrequency", "Unable to load activity frequency."],
        ["bottleneckContainer", "Unable to load bottleneck observations."]
    ];

    containers.forEach(([id, message]) => {
        const element = document.getElementById(id);

        if (element) {
            element.innerHTML = emptyState(message);
        }
    });

    setText("conformingProcesses", "—");
    setText("deviatingProcesses", "—");
    setText("conformanceRate", "—");

    setText(
        "conformanceDetails",
        "Process analysis could not be loaded from the server."
    );

    setText("eventCountLabel", "Unavailable");

    const tbody = document.getElementById("eventTableBody");

    if (tbody) {
        tbody.innerHTML = `
            <tr>
                <td colspan="5" class="text-center text-danger py-4">
                    API data unavailable. Please refresh and try again.
                </td>
            </tr>
        `;
    }
}


/* -------------------------------------------------------
   LOADING STATE
------------------------------------------------------- */

function setBusy(busy) {
    ["refreshBtn", "analyzeBtn"].forEach(id => {
        const element = document.getElementById(id);

        if (element) {
            element.disabled = busy;
        }
    });

    const analyzeButton = document.getElementById("analyzeBtn");

    if (analyzeButton) {
        analyzeButton.textContent = busy
            ? "Analyzing..."
            : "Analyze Process";
    }

    const refreshButton = document.getElementById("refreshBtn");

    if (refreshButton) {
        refreshButton.textContent = busy
            ? "Loading..."
            : "↻ Refresh";
    }
}


/* -------------------------------------------------------
   HELPERS
------------------------------------------------------- */

function readNumber(...values) {
    const value = readOptionalNumber(...values);
    return value === null ? 0 : value;
}


function readOptionalNumber(...values) {
    for (const value of values) {
        if (
            value === undefined ||
            value === null ||
            value === ""
        ) {
            continue;
        }

        const number = Number(value);

        if (Number.isFinite(number)) {
            return number;
        }
    }

    return null;
}


function formatNumber(value) {
    const number = Number(value);

    if (!Number.isFinite(number)) {
        return "—";
    }

    return number.toLocaleString("en-IN", {
        maximumFractionDigits: 2
    });
}


function formatDate(value) {
    if (!value) {
        return "Not provided";
    }

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return String(value);
    }

    return date.toLocaleString("en-IN", {
        dateStyle: "medium",
        timeStyle: "short"
    });
}


function setText(id, value) {
    const element = document.getElementById(id);

    if (element) {
        element.textContent = String(value ?? "");
    }
}


function emptyState(message) {
    return `
        <div class="pm-empty">
            ${escapeHTML(message)}
        </div>
    `;
}


function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, character => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[character]);
}


/* -------------------------------------------------------
   ALERTS
------------------------------------------------------- */

function showAlert(message, type = "info") {
    const area = document.getElementById("alertArea");

    if (!area) return;

    const allowedTypes = [
        "success",
        "danger",
        "warning",
        "info"
    ];

    const safeType = allowedTypes.includes(type)
        ? type
        : "info";

    area.innerHTML = `
        <div class="alert alert-${safeType} alert-dismissible fade show"
             role="alert">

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
    const area = document.getElementById("alertArea");

    if (area) {
        area.innerHTML = "";
    }
}
