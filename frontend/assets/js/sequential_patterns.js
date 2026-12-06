
"use strict";

/*
 * Sequential Pattern & Behavior Analysis
 *
 * Backend API:
 * GET /api/math-intelligence/sequential-patterns?min_support=10
 *
 * Actual backend response:
 * {
 *   success: true,
 *   module: "...",
 *   data: {
 *     status,
 *     sequence_count,
 *     total_events,
 *     minimum_support,
 *     sequence_source,
 *     patterns
 *   }
 * }
 *
 * No dummy data.
 * No fabricated sequences.
 */

const SP_API_URL = "/api/math-intelligence/sequential-patterns";

const spState = {
    rawPatterns: [],
    rawSequences: [],
    summary: {},
    loading: false,
    lastError: null,
    currentPage: 1,
    pageSize: 10
};


/* =========================================================
   INITIALIZATION
========================================================= */


document.addEventListener("DOMContentLoaded", () => {

    document.getElementById("refreshBtn")
        ?.addEventListener("click", loadSequentialPatterns);

    document.getElementById("analyzeBtn")
        ?.addEventListener("click", loadSequentialPatterns);

    document.getElementById("applyFilterBtn")
        ?.addEventListener("click", resetPatternPageAndFilter);

    document.getElementById("patternSearch")
        ?.addEventListener("input", resetPatternPageAndFilter);

    document.getElementById("sequenceType")
        ?.addEventListener("change", resetPatternPageAndFilter);

    document.getElementById("patternPageSize")
        ?.addEventListener("change", function () {

            spState.pageSize = Number(this.value);

            resetPatternPageAndFilter();
        });

    loadSequentialPatterns();
});



/* =========================================================
   AUTHENTICATION
========================================================= */

function getAuthHeaders() {

    const token =
        sessionStorage.getItem("access_token") ||
        sessionStorage.getItem("token");

    const tokenType =
        sessionStorage.getItem("token_type") || "Bearer";

    if (!token) {
        throw new Error(
            "Authentication token not found. Please log in again."
        );
    }

    return {
        "Authorization": `${tokenType} ${token}`,
        "Accept": "application/json"
    };
}


/* =========================================================
   API REQUEST
========================================================= */

async function loadSequentialPatterns() {

    if (spState.loading) return;

    spState.loading = true;

    setLoadingState(true);
    clearAlert();

    try {

        const minSupportInput =
            document.getElementById("minSupport");

        const minSupport = Number(
            minSupportInput?.value ?? 10
        );

        /*
         * Backend receives min_support as an integer.
         * It is an occurrence threshold, not a percentage.
         */

        if (
            !Number.isInteger(minSupport) ||
            minSupport < 1
        ) {
            throw new Error(
                "Minimum support must be a positive integer."
            );
        }

        const params = new URLSearchParams({
            min_support: String(minSupport)
        });

        const response = await fetch(
            `${SP_API_URL}?${params.toString()}`,
            {
                method: "GET",
                headers: getAuthHeaders(),
                credentials: "same-origin"
            }
        );

        if (response.status === 401) {
            throw new Error(
                "Your session has expired. Please log in again."
            );
        }

        if (response.status === 403) {
            throw new Error(
                "You are not authorized to access sequential pattern analysis."
            );
        }

        const contentType =
            response.headers.get("content-type") || "";

        let payload;

        if (contentType.includes("application/json")) {

            payload = await response.json();

        } else {

            const responseText = await response.text();

            throw new Error(
                responseText ||
                `Unexpected server response (${response.status}).`
            );
        }

        if (!response.ok) {

            const detail =
                payload?.detail ||
                payload?.message ||
                `API request failed (${response.status}).`;

            throw new Error(
                typeof detail === "string"
                    ? detail
                    : JSON.stringify(detail)
            );
        }

        if (
            payload &&
            payload.success === false
        ) {
            throw new Error(
                payload.message ||
                payload.detail ||
                "The server could not complete sequential pattern analysis."
            );
        }

        const data = unwrapPayload(payload);

        normalizeResponse(data);

        spState.lastError = null;

        renderDashboard();

        const analysisStatus = String(
    spState.summary.status || ""
).toLowerCase();

if (
    analysisStatus === "insufficient_data" ||
    analysisStatus === "not_available"
) {
    showAlert(
        "Insufficient investigation-event data is available for sequential pattern analysis. No patterns have been generated.",
        "warning"
    );
} else if (spState.rawPatterns.length === 0) {
    showAlert(
        `Analysis completed, but no frequent patterns were found for minimum support ${minSupport}. You can try a lower support value.`,
        "info"
    );
} else {
    showAlert(
        `${spState.rawPatterns.length} actual sequential patterns loaded successfully. Minimum support: ${minSupport}.`,
        "success"
    );
}

    } catch (error) {

        console.error(
            "Sequential pattern analysis error:",
            error
        );

        spState.lastError =
            error?.message ||
            "Unable to load sequential pattern analysis.";

        showAlert(
            spState.lastError,
            "danger"
        );

        renderApiError();

    } finally {

        spState.loading = false;

        setLoadingState(false);
    }
}


/* =========================================================
   RESPONSE NORMALIZATION
========================================================= */

function unwrapPayload(payload) {

    if (
        !payload ||
        typeof payload !== "object" ||
        Array.isArray(payload)
    ) {
        throw new Error(
            "Invalid response received from sequential pattern API."
        );
    }

    /*
     * The route returns a standard success wrapper:
     * { success, module, data }
     */

    if (
        payload.data &&
        typeof payload.data === "object" &&
        !Array.isArray(payload.data)
    ) {
        return payload.data;
    }

    /*
     * Also supports a direct data object if the API
     * response wrapper is not used.
     */

    return payload;
}


function normalizeResponse(data) {

    if (
        !data ||
        typeof data !== "object" ||
        Array.isArray(data)
    ) {
        throw new Error(
            "Sequential pattern API returned an invalid data object."
        );
    }

    if (
        data.patterns !== undefined &&
        !Array.isArray(data.patterns)
    ) {
        throw new Error(
            "Invalid patterns format received from the backend."
        );
    }

    spState.rawPatterns =
        Array.isArray(data.patterns)
            ? data.patterns
            : [];

    spState.summary = {

        status:
            data.status ?? "Not specified",

        total_sequences:
            readNumber(data.sequence_count),

        total_events:
            readNumber(data.total_events),

        total_patterns:
            spState.rawPatterns.length,

        minimum_support:
            readNumber(data.minimum_support),

        sequence_source:
            data.sequence_source ?? "Not specified"

    };

    /*
     * Current backend contract does not return
     * individual sequence records.
     *
     * Do not construct sequence records from patterns.
     */

    spState.rawSequences = [];
}


/* =========================================================
   DASHBOARD RENDERING
========================================================= */

function renderDashboard() {

    renderSummary();

    applyPatternFilters();

    renderSequenceTable();
}


/* =========================================================
   SUMMARY
========================================================= */

function renderSummary() {

    const summary = spState.summary;

    setText(
        "totalSequences",
        formatNumber(summary.total_sequences)
    );

    setText(
        "totalEvents",
        formatNumber(summary.total_events)
    );

    setText(
        "totalPatterns",
        formatNumber(summary.total_patterns)
    );

    setText(
        "supportValue",
        formatNumber(summary.minimum_support)
    );

    setText(
        "sequenceSource",
        summary.sequence_source
    );

    setText(
        "sequenceStatus",
        summary.status
    );
}


/* =========================================================
   PATTERN FILTERING
========================================================= */


function applyPatternFilters() {

    const search = (
        document.getElementById("patternSearch")?.value || ""
    ).trim().toLowerCase();

    const category =
        document.getElementById("sequenceType")?.value || "all";

    const filtered = spState.rawPatterns.filter(pattern => {

        const text = getPatternText(pattern).toLowerCase();

        const patternCategory = String(
            pattern?.pattern_type ||
            pattern?.category ||
            pattern?.type ||
            pattern?.event_type ||
            ""
        ).toLowerCase();

        const matchesSearch =
            !search || text.includes(search);

        const matchesCategory =
            category === "all" ||
            !patternCategory ||
            patternCategory.includes(category) ||
            (
                category === "event" &&
                (
                    patternCategory.includes("investigation") ||
                    patternCategory.includes("event")
                )
            ) ||
            (
                category === "crime" &&
                patternCategory.includes("crime")
            );

        return matchesSearch && matchesCategory;
    });

    // Do not reset currentPage here.
    // Pagination needs to preserve the selected page.
    renderPatterns(filtered);
}
function resetPatternPageAndFilter() {
    spState.currentPage = 1;
    applyPatternFilters();
}


/* =========================================================
   PATTERN RENDERING
========================================================= */


function renderPatterns(patterns) {

    const container = document.getElementById("patternsContainer");
    const countLabel = document.getElementById("patternCountLabel");
    const paginationInfo = document.getElementById("paginationInfo");

    if (!container) {
        console.error("patternsContainer not found in HTML");
        return;
    }

    const pageSize = Number(spState.pageSize);

    if (!Number.isInteger(pageSize) || pageSize < 1) {
        console.error("Invalid pagination page size:", spState.pageSize);
        return;
    }

    if (countLabel) {
        countLabel.textContent =
            `${patterns.length} pattern${patterns.length === 1 ? "" : "s"}`;
    }

    const totalPages = Math.ceil(patterns.length / pageSize);

    if (totalPages === 0) {

        spState.currentPage = 1;

        container.innerHTML = `
            <div class="sp-empty">
                <i class="bi bi-inbox"></i>
                <strong>No Patterns Found</strong>
                <span>No patterns match the selected filters.</span>
            </div>
        `;

        if (paginationInfo) {
            paginationInfo.textContent = "No records found";
        }

        renderPatternPagination(0);
        return;
    }

    // Ensure current page is valid
    spState.currentPage = Math.min(
        Math.max(1, Number(spState.currentPage) || 1),
        totalPages
    );

    const start = (spState.currentPage - 1) * pageSize;
    const end = Math.min(start + pageSize, patterns.length);

    const pagePatterns = patterns.slice(start, end);

    container.innerHTML = pagePatterns.map((pattern, index) => {

        const steps = extractSteps(pattern);

        const supportCount = readOptionalNumber(
            pattern?.support,
            pattern?.support_count,
            pattern?.frequency,
            pattern?.count,
            pattern?.occurrences
        );

        const supportPercentage = readOptionalNumber(
            pattern?.support_rate,
            pattern?.support_percentage,
            pattern?.support_percent
        );

        const confidence = readOptionalNumber(
            pattern?.confidence,
            pattern?.confidence_percentage,
            pattern?.confidence_percent
        );

        const patternId =
            pattern?.pattern_id ??
            pattern?.id ??
            start + index + 1;

        const description =
            pattern?.description ||
            pattern?.pattern_text ||
            "Frequent investigation event sequence";

        const category =
            pattern?.pattern_type ||
            pattern?.category ||
            pattern?.type ||
            "Sequential Pattern";

        return `
            <article class="sp-pattern">

                <div class="d-flex justify-content-between align-items-start gap-2 flex-wrap">

                    <div>
                        <div class="fw-bold">
                            Pattern ${escapeHTML(String(patternId))}
                        </div>

                        <div class="small text-secondary">
                            ${escapeHTML(description)}
                        </div>
                    </div>

                    <span class="sp-status">
                        ${escapeHTML(category)}
                    </span>

                </div>

                <div class="sp-sequence">
                    ${renderSteps(steps)}
                </div>

                <div class="d-flex flex-wrap gap-4 mt-3">

                    <div class="sp-metric">
                        Support:
                        <strong>
                            ${supportCount !== null
                                ? formatNumber(supportCount)
                                : "Not provided"}
                        </strong>
                    </div>

                    <div class="sp-metric">
                        Support rate:
                        <strong>
                            ${supportPercentage !== null
                                ? formatPercentage(supportPercentage)
                                : "Not provided"}
                        </strong>
                    </div>

                    <div class="sp-metric">
                        Confidence:
                        <strong>
                            ${confidence !== null
                                ? formatPercentage(confidence)
                                : "Not provided"}
                        </strong>
                    </div>

                </div>

                ${
                    pattern?.explanation
                        ? `
                            <div class="small text-secondary mt-3">
                                ${escapeHTML(pattern.explanation)}
                            </div>
                        `
                        : ""
                }

            </article>
        `;

    }).join("");

    if (paginationInfo) {
        paginationInfo.textContent =
            `Showing ${start + 1}-${end} of ${patterns.length} patterns`;
    }

    renderPatternPagination(totalPages);
}




/* =========================================================
   EXTRACT PATTERN STEPS
========================================================= */

function extractSteps(pattern) {

    if (!pattern || typeof pattern !== "object") {
        return [];
    }

    const sequence =
        pattern.sequence ??
        pattern.pattern ??
        pattern.items ??
        pattern.events ??
        pattern.steps ??
        [];

    if (Array.isArray(sequence)) {

        return sequence.map(item => {

            if (
                typeof item === "object" &&
                item !== null
            ) {

                return (
                    item.event_type ||
                    item.event ||
                    item.activity ||
                    item.label ||
                    item.name ||
                    JSON.stringify(item)
                );
            }

            return String(item);

        });
    }

    if (typeof sequence === "string") {

        return sequence
            .split(/(?:\s*->\s*|\s*>\s*|\s*,\s*)/)
            .map(item => item.trim())
            .filter(Boolean);
    }

    /*
     * Some backends may return a single event label
     * rather than an array or delimited string.
     */

    if (
        typeof sequence === "number" ||
        typeof sequence === "boolean"
    ) {
        return [String(sequence)];
    }

    return [];
}


/* =========================================================
   PATTERN SEQUENCE DISPLAY
========================================================= */

function renderSteps(steps) {

    if (!steps.length) {

        return `

            <span class="text-secondary small">

                Sequence details not provided by API.

            </span>

        `;
    }

    return steps.map((step, index) => `

        ${index > 0
            ? `<span class="sp-arrow">→</span>`
            : ""}

        <span class="sp-step">

            ${escapeHTML(step)}

        </span>

    `).join("");
}


/* =========================================================
   SEQUENCE OVERVIEW TABLE
========================================================= */

function renderSequenceTable() {

    const tbody =
        document.getElementById("sequenceTableBody");

    if (!tbody) return;

    /*
     * The current backend returns:
     * sequence_count, total_events, minimum_support,
     * sequence_source and patterns.
     *
     * It does not return individual sequence records.
     */

    if (!spState.rawSequences.length) {

        tbody.innerHTML = `

            <tr>

                <td
                    colspan="4"
                    class="text-center text-secondary py-4">

                    The current API returns discovered patterns,
                    not individual sequence-level records.

                </td>

            </tr>

        `;

        return;
    }
}


/* =========================================================
   API ERROR STATE
========================================================= */

function renderApiError() {

    setText("totalSequences", "—");
    setText("totalPatterns", "—");
    setText("totalEvents", "—");
    setText("supportValue", "—");

    setText("sequenceSource", "Unavailable");
    setText("sequenceStatus", "Unavailable");

    const patterns =
        document.getElementById("patternsContainer");

    const table =
        document.getElementById("sequenceTableBody");

    if (patterns) {

        patterns.innerHTML = `

            <div class="sp-empty">

                <div class="fs-2 mb-2">⚠</div>

                Analysis data could not be loaded from the server.

                <br>

                <span class="small text-secondary">

                    ${escapeHTML(
                        spState.lastError || "Please try again."
                    )}

                </span>

            </div>

        `;
    }

    if (table) {

        table.innerHTML = `

            <tr>

                <td
                    colspan="4"
                    class="text-center text-danger py-4">

                    Unable to retrieve sequence information.

                </td>

            </tr>

        `;
    }

    setText(
        "patternCountLabel",
        "Unavailable"
    );
}


/* =========================================================
   LOADING STATE
========================================================= */

function setLoadingState(loading) {

    const analyzeBtn =
        document.getElementById("analyzeBtn");

    const refreshBtn =
        document.getElementById("refreshBtn");

    const filterBtn =
        document.getElementById("applyFilterBtn");

    if (analyzeBtn) {

        analyzeBtn.disabled = loading;

        analyzeBtn.textContent =
            loading ? "Analyzing..." : "Run Analysis";
    }

    if (refreshBtn) {

        refreshBtn.disabled = loading;

        refreshBtn.textContent =
            loading ? "Loading..." : "↻ Refresh";
    }

    if (filterBtn) {
        filterBtn.disabled = loading;
    }
}


/* =========================================================
   ALERTS
========================================================= */

function showAlert(message, type = "info") {

    const area =
        document.getElementById("alertArea");

    if (!area) return;

    const allowedTypes = [
        "success",
        "danger",
        "warning",
        "info",
        "primary",
        "secondary"
    ];

    const alertType =
        allowedTypes.includes(type)
            ? type
            : "info";

    area.innerHTML = `

        <div
            class="alert alert-${alertType} alert-dismissible fade show"
            role="alert">

            ${escapeHTML(message)}

            <button
                type="button"
                class="btn-close"
                data-bs-dismiss="alert"
                aria-label="Close">
            </button>

        </div>

    `;
}


function clearAlert() {

    const area =
        document.getElementById("alertArea");

    if (area) {
        area.innerHTML = "";
    }
}


/* =========================================================
   GENERAL HELPERS
========================================================= */

function readNumber(value) {

    if (
        value === undefined ||
        value === null ||
        value === ""
    ) {
        return 0;
    }

    const number = Number(value);

    return Number.isFinite(number)
        ? number
        : 0;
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



function getPatternText(pattern) {

    if (
        pattern === null ||
        pattern === undefined
    ) {
        return "";
    }

    if (typeof pattern !== "object") {
        return String(pattern);
    }

    const values = [
        pattern.description,
        pattern.pattern_text,
        pattern.pattern_type,
        pattern.category,
        pattern.type,
        pattern.sequence,
        pattern.pattern,
        pattern.events,
        pattern.steps,
        pattern.items,
        pattern.explanation
    ];

    return values.map(value => {

        if (Array.isArray(value)) {
            return value.map(item =>
                typeof item === "object" && item !== null
                    ? JSON.stringify(item)
                    : String(item)
            ).join(" ");
        }

        if (value && typeof value === "object") {
            return JSON.stringify(value);
        }

        return value ?? "";

    }).join(" ");
}



function formatNumber(value) {

    const number = Number(value ?? 0);

    if (!Number.isFinite(number)) {
        return "0";
    }

    return number.toLocaleString("en-IN");
}


function formatPercentage(value) {

    if (
        value === null ||
        value === undefined ||
        value === ""
    ) {
        return "Not provided";
    }

    const number = Number(value);

    if (!Number.isFinite(number)) {
        return "Not provided";
    }

    const percentage =
        number >= 0 && number <= 1
            ? number * 100
            : number;

    return `${percentage.toFixed(2)}%`;
}

function setupPagination({
    items,
    container,
    pagination,
    pageSize = 10,
    renderItem
}) {
    let currentPage = 1;

    function renderPage() {
        const totalPages = Math.ceil(items.length / pageSize);
        const start = (currentPage - 1) * pageSize;
        const end = start + pageSize;

        const pageItems = items.slice(start, end);

        container.innerHTML = "";

        pageItems.forEach(item => {
            container.appendChild(renderItem(item));
        });

        renderButtons(totalPages);

        const info = document.getElementById("paginationInfo");

        if (info) {
            info.textContent = items.length
                ? `Showing ${start + 1}-${Math.min(end, items.length)} of ${items.length} records`
                : "No records found";
        }
    }

    function renderButtons(totalPages) {
        pagination.innerHTML = "";

        if (totalPages <= 1) return;

        function addButton(label, page, disabled = false, active = false) {
            const button = document.createElement("button");

            button.textContent = label;
            button.disabled = disabled;

            if (active) button.classList.add("active");

            button.addEventListener("click", () => {
                currentPage = page;
                renderPage();
            });

            pagination.appendChild(button);
        }

        addButton("Previous", currentPage - 1, currentPage === 1);

        for (let i = 1; i <= totalPages; i++) {
            addButton(
                i,
                i,
                false,
                i === currentPage
            );
        }

        addButton(
            "Next",
            currentPage + 1,
            currentPage === totalPages
        );
    }

    renderPage();

    return {
        refresh(newItems) {
            items = newItems;
            currentPage = 1;
            renderPage();
        }
    };
}




function setText(id, value) {

    const element =
        document.getElementById(id);

    if (element) {

        element.textContent =
            String(value ?? "");
    }
}


function escapeHTML(value) {

    return String(value ?? "").replace(
        /[&<>"']/g,

        character => ({

            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"

        })[character]
    );
}




function renderPatternPagination(totalPages) {

    const pagination =
        document.getElementById("patternPagination");

    if (!pagination) {
        console.error("patternPagination element not found in HTML");
        return;
    }

    pagination.innerHTML = "";

    if (totalPages <= 1) return;

    function createButton(label, page, disabled = false, active = false) {

        const button = document.createElement("button");

        button.type = "button";
        button.textContent = label;

        button.className = active
            ? "btn btn-primary btn-sm"
            : "btn btn-outline-secondary btn-sm";

        button.disabled = disabled;

        button.addEventListener("click", () => {

            spState.currentPage = page;

            // Reapply filters without resetting current page
            applyPatternFilters();

            document.getElementById("patternsContainer")
                ?.scrollIntoView({
                    behavior: "smooth",
                    block: "start"
                });
        });

        pagination.appendChild(button);
    }

    const current = spState.currentPage;

    createButton(
        "Previous",
        current - 1,
        current === 1
    );

    const pages = [...new Set([
        1,
        current - 1,
        current,
        current + 1,
        totalPages
    ])]
        .filter(page => page >= 1 && page <= totalPages)
        .sort((a, b) => a - b);

    let previous = 0;

    pages.forEach(page => {

        if (previous && page - previous > 1) {

            const dots = document.createElement("span");
            dots.textContent = "...";
            dots.className = "px-2 text-secondary";

            pagination.appendChild(dots);
        }

        createButton(
            String(page),
            page,
            false,
            page === current
        );

        previous = page;
    });

    createButton(
        "Next",
        current + 1,
        current === totalPages
    );
}
