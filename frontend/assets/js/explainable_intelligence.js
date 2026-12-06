"use strict";

/* ============================================================
   EXPLAINABLE CRIME INTELLIGENCE
   API: GET /api/math-intelligence/explainability

   This frontend uses the existing backend response.
   No dummy data is generated.
============================================================ */


/* ============================================================
   DOM ELEMENTS
============================================================ */

const elements = {
    totalLinks: document.getElementById("totalLinks"),
    acceptedLinks: document.getElementById("acceptedLinks"),
    pendingLinks: document.getElementById("pendingLinks"),
    needsInfoLinks: document.getElementById("needsInfoLinks"),

    errorContainer: document.getElementById("errorContainer"),
    errorMessage: document.getElementById("errorMessage"),

    tableLoading: document.getElementById("tableLoading"),
    tableEmpty: document.getElementById("tableEmpty"),
    noSearchResults: document.getElementById("noSearchResults"),
    tableContainer: document.getElementById("tableContainer"),
    tableBody: document.getElementById("linksTableBody"),
    resultCount: document.getElementById("resultCount"),
    pagination: document.getElementById("pagination"),
    paginationInfo: document.getElementById("paginationInfo"),
    searchInput: document.getElementById("searchInput"),
    statusFilter: document.getElementById("statusFilter"),

    detailPanel: document.getElementById("detailPanel"),
    selectedLinkTitle: document.getElementById("selectedLinkTitle"),

    detailMathScore: document.getElementById("detailMathScore"),
    detailMLScore: document.getElementById("detailMLScore"),
    detailFinalScore: document.getElementById("detailFinalScore"),

    mathScoreBar: document.getElementById("mathScoreBar"),
    mlScoreBar: document.getElementById("mlScoreBar"),
    finalScoreBar: document.getElementById("finalScoreBar"),

    matchedAttributes: document.getElementById("matchedAttributes"),
    differentAttributes: document.getElementById("differentAttributes"),
    missingAttributes: document.getElementById("missingAttributes"),

    linkExplanation: document.getElementById("linkExplanation"),
    detailReviewStatus: document.getElementById("detailReviewStatus"),
    detailModelVersion: document.getElementById("detailModelVersion"),

    humanReviewNotice: document.getElementById("humanReviewNotice"),

    refreshButton: document.getElementById("refreshAnalysis"),
    backButton: document.getElementById("backToLab"),
    closeDetailsButton: document.getElementById("closeDetails"),
    sidebarToggle: document.getElementById("sidebarToggle"),
    sidebar: document.getElementById("sidebar")
};


/* ============================================================
   APPLICATION STATE
============================================================ */

let allLinks = [];
let filteredLinks = [];
let selectedLink = null;
let isLoading = false;

// Pagination
let currentPage = 1;
const pageSize = 10;


/* ============================================================
   AUTHENTICATION
============================================================ */

function getAccessToken() {

    return (
        sessionStorage.getItem("access_token") ||
        sessionStorage.getItem("token") ||
        ""
    );
}


function getTokenType() {

    return (
        sessionStorage.getItem("token_type") ||
        "Bearer"
    );
}


function getAuthHeaders() {

    const token = getAccessToken();

    if (!token) {
        throw new Error(
            "Your login session was not found. Please log in again."
        );
    }

    return {
        "Authorization": `${getTokenType()} ${token}`,
        "Accept": "application/json"
    };
}


/* ============================================================
   GENERAL HELPERS
============================================================ */

function escapeHTML(value) {

    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}


function getValue(value, fallback = "—") {

    if (
        value === null ||
        value === undefined ||
        value === ""
    ) {
        return fallback;
    }

    return value;
}


function normalizeStatus(status) {

    return String(status ?? "")
        .trim()
        .toUpperCase();
}


function getStatusLabel(status) {

    const normalized = normalizeStatus(status);

    const labels = {
        "PENDING": "Pending",
        "ACCEPTED": "Accepted",
        "REJECTED": "Rejected",
        "NEEDS_MORE_INFORMATION": "Needs More Information"
    };

    return labels[normalized] || normalized || "Unknown";
}


function getStatusClass(status) {

    const normalized = normalizeStatus(status);

    const classes = {
        "ACCEPTED": "status-accepted",
        "REJECTED": "status-rejected",
        "PENDING": "status-pending",
        "NEEDS_MORE_INFORMATION": "status-needs"
    };

    return classes[normalized] || "status-default";
}


function createStatusBadge(status) {

    return `
        <span class="status-badge ${getStatusClass(status)}">
            ${escapeHTML(getStatusLabel(status))}
        </span>
    `;
}


/*
    Scores are displayed as percentages when they are in the
    0–1 or 0–100 range.

    Example:
        0.75  -> 75.00%
        75    -> 75.00%

    Values greater than 100 are displayed as numeric values.
*/

function getScorePercentage(value) {

    if (
        value === null ||
        value === undefined ||
        value === ""
    ) {
        return null;
    }

    const number = Number(value);

    if (!Number.isFinite(number)) {
        return null;
    }

    if (number >= 0 && number <= 1) {
        return number * 100;
    }

    if (number >= 0 && number <= 100) {
        return number;
    }

    return null;
}


function formatScore(value) {

    if (
        value === null ||
        value === undefined ||
        value === ""
    ) {
        return "—";
    }

    const number = Number(value);

    if (!Number.isFinite(number)) {
        return "—";
    }

    const percentage = getScorePercentage(number);

    if (percentage !== null) {
        return `${percentage.toFixed(2)}%`;
    }

    return number.toFixed(4);
}

function getMLScore(link) {
    const possibleFields = [
        "ml_score",
        "ml_link_probability",
        "ml_probability",
        "link_probability",
        "ml_confidence",
        "prediction_probability"
    ];

    for (const field of possibleFields) {
        const value = link?.[field];

        if (
            value !== null &&
            value !== undefined &&
            value !== "" &&
            Number.isFinite(Number(value))
        ) {
            return Number(value);
        }
    }

    return null;
}


function getScoreBarWidth(value) {

    const percentage = getScorePercentage(value);

    if (percentage === null) {
        return 0;
    }

    return Math.max(
        0,
        Math.min(100, percentage)
    );
}


function showError(message) {

    elements.errorMessage.textContent = message;

    elements.errorContainer.classList.remove("hidden");
}


function hideError() {

    elements.errorContainer.classList.add("hidden");

    elements.errorMessage.textContent = "";
}


function setLoadingState(loading) {

    isLoading = loading;

    elements.refreshButton.disabled = loading;

    elements.refreshButton.innerHTML = loading
        ? `
            <span class="spinner-border spinner-border-sm me-1"
                  role="status"></span>
            Loading...
          `
        : `
            <i class="bi bi-arrow-clockwise me-1"></i>
            Refresh
          `;

    elements.tableLoading.classList.toggle(
        "hidden",
        !loading
    );
}


/* ============================================================
   API REQUEST
============================================================ */

async function fetchExplainabilityData() {

    const response = await fetch(
        "/api/math-intelligence/explainability",
        {
            method: "GET",
            headers: getAuthHeaders()
        }
    );

    let payload;

    try {
        payload = await response.json();
    } catch (error) {
        throw new Error(
            "The server returned an invalid response. Please check the backend."
        );
    }


    if (response.status === 401) {

        throw new Error(
            "Your session has expired. Please log in again."
        );
    }


    if (response.status === 403) {

        throw new Error(
            "You do not have permission to access Explainable Crime Intelligence."
        );
    }


    if (!response.ok) {

        const detail =
            payload?.detail ||
            payload?.message ||
            `Request failed with status ${response.status}.`;

        throw new Error(detail);
    }


    if (payload?.success !== true) {

        throw new Error(
            payload?.detail ||
            "The backend could not complete explainability analysis."
        );
    }


    /*
        Expected response:

        {
            "success": true,
            "module": "Explainable Crime Intelligence",
            "data": {
                "status": "success",
                "total_links": 10,
                "links": [...]
            }
        }
    */

    const data = payload.data;

    if (!data || typeof data !== "object") {

        throw new Error(
            "The backend response does not contain valid explainability data."
        );
    }


    if (!Array.isArray(data.links)) {

        throw new Error(
            "The explainability response does not contain a valid links array."
        );
    }


    return data;
}


/* ============================================================
   LOAD ANALYSIS
============================================================ */

async function loadExplainability() {

    if (isLoading) {
        return;
    }

    hideError();

    setLoadingState(true);

    elements.tableEmpty.classList.add("hidden");
    elements.noSearchResults.classList.add("hidden");
    elements.tableContainer.classList.add("hidden");

    elements.detailPanel.classList.add("hidden");

    try {

        const data = await fetchExplainabilityData();

        allLinks = data.links;
        console.log("Explainability API response:", data);
console.log("First link ML fields:", data.links?.[0]);

        /*
            Only actual backend records are used.
            No sample or dummy case links are inserted.
        */

        updateSummary(data);

        applyFilters();

        if (allLinks.length === 0) {

            elements.tableEmpty.classList.remove("hidden");

            elements.tableContainer.classList.add("hidden");

            elements.resultCount.textContent = "0 records";
        }

    } catch (error) {

        console.error(
            "Explainability API error:",
            error
        );

        allLinks = [];
        filteredLinks = [];

        updateSummary({
            total_links: 0,
            links: []
        });

        renderTable();

        showError(
            error.message ||
            "Unable to load explainability analysis."
        );

    } finally {

        setLoadingState(false);
    }
}


/* ============================================================
   SUMMARY CARDS
============================================================ */

function updateSummary(data) {

    const links = Array.isArray(data.links)
        ? data.links
        : [];

    const accepted = links.filter(
        item =>
            normalizeStatus(item.review_status) === "ACCEPTED"
    ).length;


    const pending = links.filter(
        item =>
            normalizeStatus(item.review_status) === "PENDING"
    ).length;


    const needsInformation = links.filter(
        item =>
            normalizeStatus(item.review_status) ===
            "NEEDS_MORE_INFORMATION"
    ).length;


    elements.totalLinks.textContent = getValue(
        data.total_links,
        links.length
    );


    elements.acceptedLinks.textContent = accepted;

    elements.pendingLinks.textContent = pending;

    elements.needsInfoLinks.textContent = needsInformation;
}


/* ============================================================
   SEARCH AND STATUS FILTER
============================================================ */

function applyFilters() {

    const searchTerm = (
        elements.searchInput.value || ""
    ).trim().toLowerCase();


    const selectedStatus = normalizeStatus(
        elements.statusFilter.value
    );


    filteredLinks = allLinks.filter(link => {

        const fir1 = String(
            link.fir_id_1 ?? ""
        ).toLowerCase();


        const fir2 = String(
            link.fir_id_2 ?? ""
        ).toLowerCase();


        const linkId = String(
            link.link_id ?? ""
        ).toLowerCase();


        const status = normalizeStatus(
            link.review_status
        );


        const matchesSearch =
            !searchTerm ||
            fir1.includes(searchTerm) ||
            fir2.includes(searchTerm) ||
            linkId.includes(searchTerm);


        const matchesStatus =
            selectedStatus === "ALL" ||
            status === selectedStatus;


        return matchesSearch && matchesStatus;
    });


    currentPage = 1;
renderTable();
}


/* ============================================================
   TABLE RENDERING
============================================================ */


function renderTable() {
    elements.tableBody.innerHTML = "";

    elements.tableEmpty.classList.add("hidden");
    elements.noSearchResults.classList.add("hidden");
    elements.tableContainer.classList.add("hidden");

    // No backend records
    if (allLinks.length === 0) {
        elements.tableEmpty.classList.remove("hidden");
        elements.resultCount.textContent = "0 records";

        elements.pagination.innerHTML = "";
        elements.paginationInfo.textContent = "";

        return;
    }

    // No records matching search/filter
    if (filteredLinks.length === 0) {
        elements.noSearchResults.classList.remove("hidden");
        elements.resultCount.textContent =
            `0 of ${allLinks.length} records`;

        elements.pagination.innerHTML = "";
        elements.paginationInfo.textContent = "";

        return;
    }

    const totalPages = Math.ceil(filteredLinks.length / pageSize);

    // Keep current page valid
    currentPage = Math.max(1, Math.min(currentPage, totalPages));

    const start = (currentPage - 1) * pageSize;
    const end = Math.min(start + pageSize, filteredLinks.length);

    // Only display records belonging to current page
    const pageLinks = filteredLinks.slice(start, end);

    const rows = pageLinks.map((link, index) => {

        const linkId = getValue(link.link_id);
        const fir1 = getValue(link.fir_id_1);
        const fir2 = getValue(link.fir_id_2);

        const mathScore = formatScore(link.math_score);
       const mlScoreValue = getMLScore(link);
const mlScore = formatScore(mlScoreValue);
        const finalScore = formatScore(link.final_review_score);

        const statusBadge = createStatusBadge(link.review_status);

        // Actual index in filteredLinks, not just current page
        const actualIndex = start + index;

        return `
            <tr>
                <td>
                    <span class="fw-semibold">
                        ${escapeHTML(linkId)}
                    </span>
                </td>

                <td>
                    <span class="fir-link">
                        ${escapeHTML(fir1)}
                    </span>
                </td>

                <td>
                    <span class="fir-link">
                        ${escapeHTML(fir2)}
                    </span>
                </td>

                <td>
                    <span class="score-value">
                        ${escapeHTML(mathScore)}
                    </span>
                </td>

                <td>
                    <span class="score-value">
                        ${escapeHTML(mlScore)}
                    </span>
                </td>

                <td>
                    <span class="score-value text-primary">
                        ${escapeHTML(finalScore)}
                    </span>
                </td>

                <td>
                    ${statusBadge}
                </td>

                <td>
                    <button
                        type="button"
                        class="view-button"
                        data-link-index="${actualIndex}">

                        <i class="bi bi-eye me-1"></i>
                        View
                    </button>
                </td>
            </tr>
        `;
    }).join("");

    elements.tableBody.innerHTML = rows;

    elements.tableContainer.classList.remove("hidden");

    elements.resultCount.textContent =
        `${filteredLinks.length} of ${allLinks.length} records`;

    renderPagination(totalPages, start, end);
}


// Generate pagination buttons
function renderPagination(totalPages, start, end) {

    elements.pagination.innerHTML = "";

    if (totalPages <= 1) {
        elements.paginationInfo.textContent =
            `Showing ${start + 1}-${end} of ${filteredLinks.length} records`;

        return;
    }

    function addButton(label, page, disabled = false, active = false) {
        const button = document.createElement("button");

        button.type = "button";
        button.textContent = label;
        button.disabled = disabled;

        if (active) {
            button.classList.add("active");
            button.setAttribute("aria-current", "page");
        }

        button.dataset.page = page;

        elements.pagination.appendChild(button);
    }

    // Previous button
    addButton(
        "Previous",
        currentPage - 1,
        currentPage === 1
    );

    // Show first page
    if (currentPage > 3) {
        addButton("1", 1);
        
        const dots = document.createElement("span");
        dots.textContent = "...";
        elements.pagination.appendChild(dots);
    }

    // Show nearby page numbers
    const firstPage = Math.max(1, currentPage - 2);
    const lastPage = Math.min(totalPages, currentPage + 2);

    for (let page = firstPage; page <= lastPage; page++) {
        addButton(
            String(page),
            page,
            false,
            page === currentPage
        );
    }

    // Show last page
    if (currentPage < totalPages - 2) {
        const dots = document.createElement("span");
        dots.textContent = "...";
        elements.pagination.appendChild(dots);

        addButton(String(totalPages), totalPages);
    }

    // Next button
    addButton(
        "Next",
        currentPage + 1,
        currentPage === totalPages
    );

    elements.paginationInfo.textContent =
        `Showing ${start + 1}-${end} of ${filteredLinks.length} records`;
}



/* ============================================================
   ATTRIBUTE NORMALIZATION
============================================================ */

/*
    The backend may return attribute collections as:

    1. List:
       ["person", "vehicle"]

    2. Dictionary:
       {"person": "Matched", "vehicle": "Different"}

    3. String:
       "person, vehicle"

    This function presents the received information without
    creating additional attributes.
*/

function normalizeAttributes(value) {

    if (
        value === null ||
        value === undefined ||
        value === ""
    ) {
        return [];
    }


    if (Array.isArray(value)) {

        return value.map(item => {

            if (
                item !== null &&
                typeof item === "object"
            ) {
                return JSON.stringify(item);
            }

            return String(item);
        });
    }


    if (typeof value === "object") {

        return Object.entries(value).map(
            ([key, item]) => {

                if (
                    item !== null &&
                    typeof item === "object"
                ) {
                    return `${key}: ${JSON.stringify(item)}`;
                }

                return `${key}: ${String(item)}`;
            }
        );
    }


    if (typeof value === "string") {

        return value
            .split(/\r?\n/)
            .map(item => item.trim())
            .filter(Boolean);
    }


    return [String(value)];
}


/* ============================================================
   ATTRIBUTE DISPLAY
============================================================ */

function renderAttributes(container, attributes, emptyMessage) {

    const items = normalizeAttributes(attributes);

    container.innerHTML = "";


    if (items.length === 0) {

        container.innerHTML = `
            <div class="text-muted small">
                ${escapeHTML(emptyMessage)}
            </div>
        `;

        return;
    }


    container.innerHTML = items.map(item => {

        return `
            <div class="attribute-item">
                <i class="bi bi-dot text-secondary"></i>
                <span>${escapeHTML(item)}</span>
            </div>
        `;

    }).join("");
}


/* ============================================================
   SCORE DETAILS
============================================================ */

function updateScoreDetail(value, labelElement, barElement) {

    labelElement.textContent = formatScore(value);

    const width = getScoreBarWidth(value);

    barElement.style.width = `${width}%`;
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


/* ============================================================
   SELECTED LINK DETAILS
============================================================ */

function showLinkDetails(link) {

    if (!link) {
        return;
    }

    selectedLink = link;


    elements.selectedLinkTitle.textContent =
        `Link ${getValue(link.link_id)} | FIR ${getValue(link.fir_id_1)} ↔ FIR ${getValue(link.fir_id_2)}`;


    updateScoreDetail(
        link.math_score,
        elements.detailMathScore,
        elements.mathScoreBar
    );

updateScoreDetail(
    getMLScore(link),
    elements.detailMLScore,
    elements.mlScoreBar
);


    updateScoreDetail(
        link.final_review_score,
        elements.detailFinalScore,
        elements.finalScoreBar
    );


    renderAttributes(
        elements.matchedAttributes,
        link.matched_attributes,
        "No matched attributes provided."
    );


    renderAttributes(
        elements.differentAttributes,
        link.different_attributes,
        "No different attributes provided."
    );


    renderAttributes(
        elements.missingAttributes,
        link.missing_attributes,
        "No missing attributes provided."
    );


    elements.linkExplanation.textContent =
        getValue(
            link.explanation,
            "No explanation was provided for this case link."
        );


    elements.detailReviewStatus.innerHTML =
        createStatusBadge(link.review_status);


    elements.detailModelVersion.textContent =
        getValue(link.ml_model_version, "Not provided");


    /*
        Human review is always emphasized.
        The backend field is displayed when available.
    */

    const humanReviewRequired =
        link.human_review_required;


    if (humanReviewRequired === false) {

        elements.humanReviewNotice.innerHTML = `
            <i class="bi bi-shield-exclamation me-2"></i>
            The backend indicates that human review is not marked
            as required for this record. Officers should still
            interpret the scores and attributes carefully before
            making an investigative conclusion.
        `;

    } else {

        elements.humanReviewNotice.innerHTML = `
            <i class="bi bi-shield-exclamation me-2"></i>
            Human review is required. These scores and attribute
            comparisons are decision-support information and do
            not independently establish a connection between FIRs.
        `;
    }


    elements.detailPanel.classList.remove("hidden");

    elements.detailPanel.scrollIntoView({
        behavior: "smooth",
        block: "start"
    });
}
/* ============================================================
   PAGINATION EVENT
============================================================ */

elements.pagination.addEventListener("click", function (event) {

    const button = event.target.closest("button[data-page]");

    if (!button || button.disabled) {
        return;
    }

    const page = Number(button.dataset.page);

    if (
        !Number.isInteger(page) ||
        page < 1 ||
        page > Math.ceil(filteredLinks.length / pageSize)
    ) {
        return;
    }

    currentPage = page;

    renderTable();

    // Bring the table back into view
    elements.tableContainer.scrollIntoView({
        behavior: "smooth",
        block: "start"
    });
});

/* ============================================================
   TABLE BUTTON EVENT
============================================================ */

elements.tableBody.addEventListener("click", function (event) {

    const button = event.target.closest(
        "[data-link-index]"
    );

    if (!button) {
        return;
    }


    const index = Number(
        button.dataset.linkIndex
    );


    if (
        !Number.isInteger(index) ||
        index < 0 ||
        index >= filteredLinks.length
    ) {
        return;
    }


    const selected = filteredLinks[index];

    showLinkDetails(selected);
});


/* ============================================================
   EVENT LISTENERS
============================================================ */

elements.refreshButton.addEventListener(
    "click",
    loadExplainability
);


elements.searchInput.addEventListener(
    "input",
    applyFilters
);


elements.statusFilter.addEventListener(
    "change",
    applyFilters
);


elements.backButton.addEventListener(
    "click",
    function () {

        window.location.href = "/pages/math_intelligence.html";
    }
);


elements.closeDetailsButton.addEventListener(
    "click",
    function () {

        elements.detailPanel.classList.add("hidden");

        selectedLink = null;
    }
);


if (elements.sidebarToggle) {

    elements.sidebarToggle.addEventListener(
        "click",
        function () {

            elements.sidebar.classList.toggle("show");
        }
    );
}


/* ============================================================
   INITIALIZATION
============================================================ */

document.addEventListener(
    "DOMContentLoaded",
    function () {

        loadExplainability();
    }
);