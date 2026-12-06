(() => {
    "use strict";

    /* =========================================================
       1. PREVENT DUPLICATE INITIALIZATION
    ========================================================= */

    if (window.__INTELLIGENCE_ENHANCEMENTS_LOADED__) {
        return;
    }

    const API_BASE = "/api/intelligence";

    let networkInstance = null;
    let searchTimer = null;
    let selectedFirId = null;
    let currentSearchResults = [];
    let searchRequestId = 0;
    let initializationStarted = false;

    /* =========================================================
       2. AUTHENTICATION
    ========================================================= */

    function getAuthHeaders() {
        const token =
            sessionStorage.getItem("access_token") ||
            localStorage.getItem("access_token") ||
            sessionStorage.getItem("token") ||
            localStorage.getItem("token");

        const headers = {
            Accept: "application/json"
        };

        if (token) {
            headers.Authorization = `Bearer ${token}`;
        }

        return headers;
    }

    async function apiRequest(endpoint) {
        let response;

        try {
            response = await fetch(`${API_BASE}${endpoint}`, {
                method: "GET",
                headers: getAuthHeaders(),
                credentials: "include",
                cache: "no-store"
            });
        } catch (error) {
            throw new Error(
                `Backend connection failed: ${error.message}`
            );
        }

        const contentType =
            response.headers.get("content-type") || "";

        const rawBody = await response.text();

        let data = {};

        if (rawBody) {
            try {
                data = JSON.parse(rawBody);
            } catch {
                throw new Error(
                    `Invalid JSON response from ${endpoint}.`
                );
            }
        }

        if (response.status === 401) {
            throw new Error(
                "Session expired. Please login again."
            );
        }

        if (response.status === 403) {
            throw new Error(
                data.detail ||
                "You do not have permission to access this data."
            );
        }

        if (!response.ok) {
            throw new Error(
                data.detail ||
                `API request failed: HTTP ${response.status}`
            );
        }

        if (
            !contentType.toLowerCase().includes("application/json")
        ) {
            throw new Error(
                `Expected JSON from ${endpoint}, received ${
                    contentType || "unknown response"
                }.`
            );
        }

        if (
            !data ||
            typeof data !== "object" ||
            Array.isArray(data)
        ) {
            throw new Error(
                `Invalid response structure from ${endpoint}.`
            );
        }

        return data;
    }
    
    // =========================================================
// MONTHLY FIR RECORDS MODAL
// =========================================================

function escapeMonthlyHTML(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}


function getMonthlyMonthName(month) {
    return new Date(2000, month - 1, 1).toLocaleString(
        "en-IN",
        { month: "long" }
    );
}


function createMonthlyFirModal() {
    let modal = document.getElementById("ieMonthlyFirModal");

    if (modal) return modal;

    modal = document.createElement("div");

    modal.id = "ieMonthlyFirModal";
    modal.className = "ie-monthly-modal";

    modal.innerHTML = `
        <div class="ie-monthly-modal-content">

            <div class="ie-monthly-modal-header">

                <div>
                    <h3
                        class="ie-monthly-modal-title"
                        id="ieMonthlyModalTitle"
                    >
                        Monthly FIR Records
                    </h3>

                    <div
                        class="ie-monthly-modal-subtitle"
                        id="ieMonthlyModalSubtitle"
                    >
                        Loading records...
                    </div>
                </div>

                <button
                    type="button"
                    class="ie-monthly-modal-close"
                    id="ieMonthlyModalClose"
                    aria-label="Close"
                >
                    &times;
                </button>

            </div>

            <div class="ie-monthly-modal-body">

                <div
                    class="ie-monthly-record-toolbar"
                    id="ieMonthlyRecordToolbar"
                    style="display:none;"
                >

                    <input
                        type="search"
                        class="ie-monthly-record-search"
                        id="ieMonthlyRecordSearch"
                        placeholder="Search FIR number, title, location..."
                    >

                    <span
                        class="ie-monthly-record-count"
                        id="ieMonthlyRecordCount"
                    ></span>

                </div>

                <div id="ieMonthlyRecordsContent">
                    <div class="ie-monthly-record-loading">
                        Loading FIR records...
                    </div>
                </div>

            </div>

        </div>
    `;

    document.body.appendChild(modal);

    modal.querySelector("#ieMonthlyModalClose")
        .addEventListener("click", closeMonthlyFirModal);

    modal.addEventListener("click", function (event) {
        if (event.target === modal) {
            closeMonthlyFirModal();
        }
    });

    modal.querySelector("#ieMonthlyRecordSearch")
        .addEventListener("input", function () {
            filterMonthlyFirRecords(this.value);
        });

    // =========================================================
// MONTHLY GAUGE CARD CLICK EVENTS
// =========================================================

if (!window.__MONTHLY_FIR_MODAL_EVENTS__) {

    window.__MONTHLY_FIR_MODAL_EVENTS__ = true;

    function handleMonthlyGaugeSelection(card) {

        if (!card) return;

        const month = Number(card.dataset.month);
        const year = Number(card.dataset.year);

        if (
            !Number.isInteger(month) ||
            month < 1 ||
            month > 12 ||
            !Number.isInteger(year)
        ) {
            return;
        }

        loadMonthlyFirRecords(month, year);
    }

    // Mouse click
    document.addEventListener("click", function (event) {

        const card = event.target.closest(
            ".ie-monthly-gauge-card[data-month][data-year]"
        );

        if (!card) return;

        handleMonthlyGaugeSelection(card);
    });

    // Keyboard accessibility: Enter / Space
    document.addEventListener("keydown", function (event) {

        const card = event.target.closest(
            ".ie-monthly-gauge-card[data-month][data-year]"
        );

        if (!card) return;

        if (event.key === "Enter" || event.key === " ") {

            event.preventDefault();

            handleMonthlyGaugeSelection(card);
        }

        if (event.key === "Escape") {
            closeMonthlyFirModal();
        }
    });

}

    return modal;
}


function closeMonthlyFirModal() {
    const modal = document.getElementById("ieMonthlyFirModal");

    if (modal) {
        modal.classList.remove("is-open");
    }

    document.body.style.overflow = "";
}


function showMonthlyFirModal() {
    const modal = createMonthlyFirModal();

    modal.classList.add("is-open");

    document.body.style.overflow = "hidden";
}


function filterMonthlyFirRecords(searchValue) {
    const rows = document.querySelectorAll(
        "#ieMonthlyRecordsTable tbody tr"
    );

    const search = String(searchValue || "").toLowerCase().trim();

    let visibleCount = 0;

    rows.forEach(function (row) {
        const matches = row.textContent.toLowerCase().includes(search);

        row.style.display = matches ? "" : "none";

        if (matches) visibleCount++;
    });

    const countElement = document.getElementById(
        "ieMonthlyRecordCount"
    );

    if (countElement) {
        countElement.textContent = `${visibleCount} records shown`;
    }
}


function renderMonthlyFirRecords(records) {
    const content = document.getElementById(
        "ieMonthlyRecordsContent"
    );

    const toolbar = document.getElementById(
        "ieMonthlyRecordToolbar"
    );

    const countElement = document.getElementById(
        "ieMonthlyRecordCount"
    );

    if (!content) return;

    if (!Array.isArray(records) || records.length === 0) {
        if (toolbar) toolbar.style.display = "none";

        content.innerHTML = `
            <div class="ie-monthly-record-empty">
                <div style="font-size:32px;margin-bottom:10px;">
                    <i class="fas fa-folder-open"></i>
                </div>

                No FIR records found for this month.
            </div>
        `;

        return;
    }

    if (toolbar) toolbar.style.display = "flex";

    if (countElement) {
        countElement.textContent = `${records.length} records`;
    }

    const rows = records.map(function (fir) {
        const date = fir.incident_date
            ? new Date(fir.incident_date).toLocaleDateString("en-IN")
            : "Not available";

        const location = [
            fir.incident_location,
            fir.city,
            fir.district
        ].filter(Boolean).join(", ");

        return `
            <tr>

                <td>
                    <span class="ie-monthly-record-fir-number">
                        ${escapeMonthlyHTML(fir.fir_number)}
                    </span>
                </td>

                <td>
                    ${escapeMonthlyHTML(fir.title || "Untitled FIR")}
                </td>

                <td>
                    ${escapeMonthlyHTML(fir.incident_type || "Not specified")}
                </td>

                <td>
                    ${escapeMonthlyHTML(date)}
                </td>

                <td>
                    ${escapeMonthlyHTML(location || "Not available")}
                </td>

                <td>
                    ${escapeMonthlyHTML(fir.station_name || "Unknown Station")}
                </td>

                <td>
                    <span class="ie-monthly-record-status">
                        ${escapeMonthlyHTML(fir.status || "Unknown")}
                    </span>
                </td>

            </tr>
        `;
    }).join("");

    content.innerHTML = `
        <div class="ie-monthly-record-table-wrap">

            <table class="ie-monthly-record-table" id="ieMonthlyRecordsTable">

                <thead>
                    <tr>
                        <th>FIR Number</th>
                        <th>Title</th>
                        <th>Incident Type</th>
                        <th>Incident Date</th>
                        <th>Location</th>
                        <th>Police Station</th>
                        <th>Status</th>
                    </tr>
                </thead>

                <tbody>
                    ${rows}
                </tbody>

            </table>

        </div>
    `;
}


async function loadMonthlyFirRecords(month, year) {
    const modal = createMonthlyFirModal();

    const title = modal.querySelector("#ieMonthlyModalTitle");
    const subtitle = modal.querySelector("#ieMonthlyModalSubtitle");
    const content = modal.querySelector("#ieMonthlyRecordsContent");
    const toolbar = modal.querySelector("#ieMonthlyRecordToolbar");
    const search = modal.querySelector("#ieMonthlyRecordSearch");

    const monthName = getMonthlyMonthName(month);

    title.textContent = `${monthName} ${year} — FIR Records`;
    subtitle.textContent = "Fetching records from the database...";

    content.innerHTML = `
        <div class="ie-monthly-record-loading">
            Loading FIR records...
        </div>
    `;

    toolbar.style.display = "none";
    search.value = "";

    showMonthlyFirModal();

    try {
        const response = await apiRequest(
    `/monthly-records?month=${encodeURIComponent(month)}&year=${encodeURIComponent(year)}`
);

        const records = response.items || [];

        subtitle.textContent =
            `${response.total} FIR records found for ${monthName} ${year}`;

        renderMonthlyFirRecords(records);

        if (response.total > records.length) {
            const note = document.createElement("div");

            note.className = "ie-monthly-record-count";
            note.style.marginTop = "12px";

            note.textContent =
                `Showing ${records.length} of ${response.total} records.`;

            content.appendChild(note);
        }

    } catch (error) {
        console.error("Monthly FIR records error:", error);

        subtitle.textContent = "Unable to fetch FIR records.";

        content.innerHTML = `
            <div class="ie-monthly-record-error">
                Failed to load FIR records.

                <div style="margin-top:8px;font-size:12px;">
                    ${escapeMonthlyHTML(error.message || "Please try again.")}
                </div>
            </div>
        `;
    }
}


// Click handling for monthly gauge cards
if (!window.__MONTHLY_FIR_MODAL_EVENTS__) {
    window.__MONTHLY_FIR_MODAL_EVENTS__ = true;

    document.addEventListener("click", function (event) {
        const card = event.target.closest(
            ".ie-monthly-gauge-card[data-month][data-year]"
        );

        if (!card) return;

        const month = Number(card.dataset.month);
        const year = Number(card.dataset.year);

        if (
            !Number.isInteger(month) ||
            month < 1 ||
            month > 12 ||
            !Number.isInteger(year)
        ) {
            return;
        }

        loadMonthlyFirRecords(month, year);
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            closeMonthlyFirModal();
        }
    });
}


    /* =========================================================
       3. COMMON HELPERS
    ========================================================= */

    function escapeHTML(value) {
        return String(value ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }

    function safeNumber(value, fallback = 0) {
        const number = Number(value);

        return Number.isFinite(number)
            ? number
            : fallback;
    }

    function formatDate(value) {
        if (!value) {
            return "Not available";
        }

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return escapeHTML(value);
        }

        return date.toLocaleDateString("en-IN", {
            day: "2-digit",
            month: "short",
            year: "numeric"
        });
    }

    function formatLabel(value) {
        return String(value ?? "")
            .replace(/_/g, " ")
            .replace(/\b\w/g, character =>
                character.toUpperCase()
            );
    }

    function getNodeData(node) {
        return node?.data || node || {};
    }

    function showError(container, message) {
        if (!container) return;

        container.innerHTML = `
            <div class="ie-error">
                ${escapeHTML(message)}
            </div>
        `;
    }

    function showEmpty(container, message) {
        if (!container) return;

        container.innerHTML = `
            <div class="ie-empty">
                ${escapeHTML(message)}
            </div>
        `;
    }

    /* =========================================================
       4. LIGHT THEME CSS
    ========================================================= */

    function injectEnhancementStyles() {
        if (
            document.getElementById(
                "intelligence-enhancement-styles"
            )
        ) {
            return;
        }

        const style = document.createElement("style");

        style.id = "intelligence-enhancement-styles";

        style.textContent = `

            #intelligence-enhancements-root {
                width: 100%;
                margin: 28px 0;
                color: #172b4d;
                font-family: inherit;
                animation: ieFadeIn .65s ease both;
            }

            #intelligence-enhancements-root,
            #intelligence-enhancements-root * {
                box-sizing: border-box;
            }

            @keyframes ieFadeIn {
                from {
                    opacity: 0;
                    transform: translateY(14px);
                }

                to {
                    opacity: 1;
                    transform: translateY(0);
                }
            }

            @keyframes ieSlideUp {
                from {
                    opacity: 0;
                    transform: translateY(18px);
                }

                to {
                    opacity: 1;
                    transform: translateY(0);
                }
            }

            @keyframes ieProgress {
                from { width: 0; }
            }

            @keyframes ieSpin {
                to { transform: rotate(360deg); }
            }

            .ie-animated {
                animation: ieSlideUp .55s ease both;
            }

            .ie-delay-1 { animation-delay: .06s; }
            .ie-delay-2 { animation-delay: .12s; }
            .ie-delay-3 { animation-delay: .18s; }
            .ie-delay-4 { animation-delay: .24s; }

            .ie-section-heading {
                display: flex;
                align-items: center;
                justify-content: space-between;
                flex-wrap: wrap;
                gap: 12px;
                margin: 30px 0 16px;
            }

            .ie-heading-left {
                display: flex;
                align-items: center;
                gap: 12px;
            }

            .ie-heading-icon {
                width: 42px;
                height: 42px;
                display: flex;
                align-items: center;
                justify-content: center;
                border-radius: 12px;
                background: #eaf2ff;
                color: #2563eb;
                font-size: 19px;
                flex-shrink: 0;
            }

            .ie-heading-title {
                margin: 0;
                font-size: 19px;
                font-weight: 750;
                color: #172b4d;
            }

            .ie-heading-subtitle {
                margin: 4px 0 0;
                color: #718096;
                font-size: 12px;
            }

            .ie-card {
                background: #ffffff;
                border: 1px solid #e5eaf2;
                border-radius: 15px;
                padding: 20px;
                box-shadow: 0 3px 12px rgba(31,55,90,.045);
                transition: .25s ease;
                min-width: 0;
            }

            .ie-card:hover {
                transform: translateY(-3px);
                border-color: #c8d8f5;
                box-shadow: 0 9px 24px rgba(31,55,90,.09);
            }

            .ie-card-title {
                margin: 0;
                color: #263b5c;
                font-size: 14px;
                font-weight: 750;
            }

            .ie-card-description {
                margin: 6px 0 0;
                font-size: 12px;
                line-height: 1.6;
                color: #718096;
            }

            .ie-card-grid {
                display: grid;
                grid-template-columns: repeat(2,minmax(0,1fr));
                gap: 16px;
            }

            .ie-stat-grid {
                display: grid;
                grid-template-columns: repeat(4,minmax(0,1fr));
                gap: 14px;
                margin-bottom: 18px;
            }

            .ie-stat-card {
                background: #ffffff;
                border: 1px solid #e5eaf2;
                border-radius: 14px;
                padding: 18px;
                min-width: 0;
                transition: .25s ease;
            }

            .ie-stat-card:hover {
                transform: translateY(-3px);
                box-shadow: 0 8px 22px rgba(31,55,90,.08);
            }

            .ie-stat-label {
                color: #718096;
                font-size: 11px;
                font-weight: 650;
                text-transform: uppercase;
                letter-spacing: .45px;
            }

            .ie-stat-value {
                color: #1e3a5f;
                font-size: 27px;
                line-height: 1.3;
                font-weight: 800;
                margin-top: 9px;
                font-variant-numeric: tabular-nums;
                overflow-wrap: anywhere;
            }

            .ie-stat-note {
                color: #8795a8;
                font-size: 11px;
                margin-top: 5px;
            }

            .ie-blue { color: #2563eb; }
            .ie-green { color: #16845b; }
            .ie-orange { color: #d97706; }
            .ie-red { color: #dc4c4c; }

            .ie-status {
                display: inline-flex;
                align-items: center;
                gap: 6px;
                padding: 5px 9px;
                border-radius: 20px;
                font-size: 10px;
                font-weight: 750;
                white-space: nowrap;
            }

            .ie-status-blue {
                background: #eaf2ff;
                color: #2459b8;
            }

            .ie-status-green {
                background: #e8f7ef;
                color: #18794e;
            }

            .ie-status-orange {
                background: #fff5df;
                color: #a96708;
            }

            .ie-status-red {
                background: #ffeded;
                color: #b83232;
            }

            .ie-review-row {
                margin-top: 19px;
            }

            .ie-review-label {
                display: flex;
                justify-content: space-between;
                gap: 10px;
                margin-bottom: 8px;
                font-size: 12px;
                color: #52647e;
            }

            .ie-progress-track {
                width: 100%;
                height: 9px;
                background: #edf1f7;
                border-radius: 20px;
                overflow: hidden;
            }

            .ie-progress-fill {
                height: 100%;
                width: 0;
                border-radius: 20px;
                animation: ieProgress 1s ease forwards;
                transition: width .6s ease;
            }

            .ie-fill-blue { background: #4385ed; }
            .ie-fill-green { background: #29a36a; }
            .ie-fill-orange { background: #e9a23b; }
            .ie-fill-red { background: #e16b6b; }

            .ie-empty {
                padding: 28px 15px;
                text-align: center;
                border-radius: 12px;
                background: #f7f9fc;
                border: 1px dashed #d8e1ed;
                color: #718096;
                font-size: 12px;
                line-height: 1.7;
            }

            .ie-empty-icon {
                display: block;
                font-size: 26px;
                margin-bottom: 8px;
                color: #91a4bf;
            }

            .ie-error {
                background: #fff5f5;
                border: 1px solid #f4cccc;
                color: #a53d3d;
                padding: 12px 14px;
                border-radius: 10px;
                font-size: 12px;
                line-height: 1.6;
            }

            .ie-spinner {
                width: 20px;
                height: 20px;
                border: 2px solid #dce7f8;
                border-top-color: #3478df;
                border-radius: 50%;
                animation: ieSpin .75s linear infinite;
                display: inline-block;
                vertical-align: middle;
            }

            .ie-graph-card {
                overflow: hidden;
            }

            .ie-graph-toolbar {
                display: flex;
                align-items: flex-end;
                flex-wrap: wrap;
                gap: 12px;
                margin-top: 18px;
            }

            .ie-search-field {
                flex: 1;
                min-width: 220px;
            }

            .ie-search-field label {
                display: block;
                margin-bottom: 7px;
                font-size: 11px;
                font-weight: 750;
                color: #536781;
            }

            .ie-input {
                display: block;
                width: 100%;
                min-height: 43px;
                padding: 10px 13px;
                border: 1px solid #d8e1ed;
                background: #ffffff;
                color: #243b5a;
                border-radius: 9px;
                outline: none;
                font-family: inherit;
                font-size: 13px;
                transition: .2s ease;
            }

            .ie-input:focus {
                border-color: #4385ed;
                box-shadow: 0 0 0 3px rgba(67,133,237,.12);
            }

            .ie-input::placeholder {
                color: #9aa8b9;
            }

            .ie-button {
                min-height: 43px;
                border: none;
                padding: 0 18px;
                border-radius: 9px;
                background: #2869cf;
                color: #ffffff;
                font-size: 12px;
                font-weight: 750;
                cursor: pointer;
                transition: .2s ease;
                font-family: inherit;
                white-space: nowrap;
            }

            .ie-button:hover {
                background: #1d56b1;
                transform: translateY(-1px);
                box-shadow: 0 5px 12px rgba(37,99,235,.2);
            }

            .ie-button:disabled {
                opacity: .6;
                cursor: not-allowed;
                transform: none;
                box-shadow: none;
            }

            .ie-button-secondary {
                background: #edf3fc;
                color: #315c9b;
                border: 1px solid #d9e5f7;
            }

            .ie-button-secondary:hover {
                background: #e0ebfb;
                color: #244d87;
                box-shadow: none;
            }

            .ie-search-results {
                margin-top: 12px;
                display: none;
                border: 1px solid #e0e7f0;
                border-radius: 10px;
                overflow: hidden;
                background: #ffffff;
            }

            .ie-search-result {
                display: block;
                width: 100%;
                padding: 12px 14px;
                border: none;
                border-bottom: 1px solid #edf1f6;
                text-align: left;
                background: #ffffff;
                cursor: pointer;
                color: #263b5c;
                transition: background .2s ease;
                font-family: inherit;
            }

            .ie-search-result:last-child {
                border-bottom: none;
            }

            .ie-search-result:hover {
                background: #f1f6ff;
            }

            .ie-result-number {
                display: block;
                font-size: 12px;
                font-weight: 800;
                color: #245db9;
            }

            .ie-result-title {
                display: block;
                margin-top: 4px;
                font-size: 12px;
                color: #536781;
            }

            .ie-result-meta {
                display: block;
                margin-top: 5px;
                font-size: 10px;
                color: #8a98aa;
            }

            .ie-selected-fir {
                display: none;
                margin-top: 16px;
                padding: 14px;
                background: #f1f6ff;
                border: 1px solid #dce8fa;
                border-radius: 10px;
            }

            .ie-selected-fir strong {
                color: #245db9;
            }

            .ie-selected-fir p {
                margin: 5px 0 0;
                font-size: 12px;
                color: #536781;
                line-height: 1.6;
            }

            .ie-graph-stats {
                display: grid;
                grid-template-columns: repeat(3,minmax(0,1fr));
                gap: 10px;
                margin: 17px 0;
            }

            .ie-graph-stat {
                background: #f7f9fc;
                border: 1px solid #e7edf5;
                border-radius: 10px;
                padding: 12px;
            }

            .ie-graph-stat span {
                display: block;
                font-size: 10px;
                color: #718096;
                font-weight: 650;
            }

            .ie-graph-stat strong {
                display: block;
                margin-top: 5px;
                color: #244b80;
                font-size: 20px;
                font-weight: 800;
            }

            #ieFirNetworkGraph {
                width: 100%;
                height: 490px;
                min-height: 350px;
                border: 1px solid #e2e9f2;
                border-radius: 12px;
                background:
                    radial-gradient(#dce5f1 .7px,transparent .7px);
                background-size: 18px 18px;
                overflow: hidden;
                position: relative;
            }

            .ie-graph-legend {
                display: flex;
                flex-wrap: wrap;
                gap: 17px;
                align-items: center;
                margin-top: 13px;
                font-size: 11px;
                color: #64748b;
            }

            .ie-legend-item {
                display: inline-flex;
                align-items: center;
                gap: 7px;
            }

            .ie-legend-dot {
                width: 10px;
                height: 10px;
                border-radius: 50%;
                display: inline-block;
            }

            .ie-graph-help {
                margin-top: 12px;
                color: #8190a4;
                font-size: 11px;
                line-height: 1.6;
            }

            .ie-network-metric {
                display: flex;
                align-items: center;
                justify-content: space-between;
                padding: 13px 0;
                border-bottom: 1px solid #edf1f6;
                gap: 12px;
            }

            .ie-network-metric:last-child {
                border-bottom: none;
            }

            .ie-network-metric span {
                color: #687b94;
                font-size: 12px;
            }

            .ie-network-metric strong {
                color: #244b80;
                font-size: 14px;
                font-weight: 800;
            }

            .ie-data-table-wrap {
                width: 100%;
                overflow-x: auto;
                margin-top: 14px;
            }

            .ie-data-table {
                width: 100%;
                border-collapse: collapse;
                font-size: 12px;
                color: #40536d;
                min-width: 450px;
            }

            .ie-data-table th {
                padding: 11px;
                background: #f3f6fb;
                text-align: left;
                border-bottom: 1px solid #e5eaf2;
                white-space: nowrap;
                color: #344a68;
                font-weight: 750;
            }

            .ie-data-table td {
                padding: 11px;
                border-bottom: 1px solid #edf1f6;
                vertical-align: top;
            }

            .ie-data-table tr:hover td {
                background: #fafcff;
            }

/* MONTHLY FIR RECORDS MODAL */

.ie-monthly-modal {
    position: fixed;
    inset: 0;
    z-index: 10050;
    display: none;
    align-items: center;
    justify-content: center;
    padding: 20px;
    background: rgba(15, 23, 42, 0.65);
    backdrop-filter: blur(4px);
}

.ie-monthly-modal.is-open {
    display: flex;
}

.ie-monthly-modal-content {
    width: min(1100px, 96vw);
    max-height: 88vh;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    background: #ffffff;
    border-radius: 16px;
    box-shadow: 0 20px 60px rgba(0, 0, 0, 0.25);
}

.ie-monthly-modal-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 20px 24px;
    border-bottom: 1px solid #e5e7eb;
}

.ie-monthly-modal-title {
    margin: 0;
    color: #111827;
    font-size: 19px;
    font-weight: 700;
}

.ie-monthly-modal-subtitle {
    margin-top: 5px;
    color: #64748b;
    font-size: 13px;
}

.ie-monthly-modal-close {
    width: 36px;
    height: 36px;
    border: 0;
    border-radius: 9px;
    background: #f1f5f9;
    color: #334155;
    font-size: 22px;
    cursor: pointer;
}

.ie-monthly-modal-close:hover {
    background: #e2e8f0;
}

.ie-monthly-modal-body {
    padding: 20px 24px;
    overflow: auto;
}

.ie-monthly-record-toolbar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 16px;
}

.ie-monthly-record-search {
    width: min(320px, 100%);
    padding: 10px 12px;
    border: 1px solid #dbe2ea;
    border-radius: 9px;
    outline: none;
    color: #1e293b;
}

.ie-monthly-record-search:focus {
    border-color: #3b82f6;
    box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.12);
}

.ie-monthly-record-count {
    color: #64748b;
    font-size: 13px;
    font-weight: 600;
}

.ie-monthly-record-table-wrap {
    width: 100%;
    overflow-x: auto;
}

.ie-monthly-record-table {
    width: 100%;
    border-collapse: collapse;
    min-width: 760px;
}

.ie-monthly-record-table th {
    padding: 12px;
    background: #f8fafc;
    color: #475569;
    text-align: left;
    font-size: 12px;
    font-weight: 700;
    border-bottom: 1px solid #e2e8f0;
}

.ie-monthly-record-table td {
    padding: 13px 12px;
    color: #334155;
    font-size: 13px;
    border-bottom: 1px solid #edf1f5;
    vertical-align: middle;
}

.ie-monthly-record-table tr:hover td {
    background: #f8fafc;
}

.ie-monthly-record-fir-number {
    color: #2563eb;
    font-weight: 700;
}

.ie-monthly-record-status {
    display: inline-block;
    padding: 5px 9px;
    border-radius: 20px;
    background: #eff6ff;
    color: #1d4ed8;
    font-size: 11px;
    font-weight: 700;
    white-space: nowrap;
}

.ie-monthly-record-empty,
.ie-monthly-record-loading,
.ie-monthly-record-error {
    padding: 40px 15px;
    text-align: center;
    color: #64748b;
    font-size: 14px;
}

.ie-monthly-record-error {
    color: #dc2626;
}

.ie-monthly-gauge-card {
    cursor: pointer;
    transition: transform 0.2s ease, box-shadow 0.2s ease;
}

.ie-monthly-gauge-card:hover {
    transform: translateY(-3px);
    box-shadow: 0 8px 22px rgba(15, 23, 42, 0.10);
}

.ie-monthly-gauge-card:focus-visible {
    outline: 3px solid #3b82f6;
    outline-offset: 3px;
}

@media (max-width: 600px) {
    .ie-monthly-modal {
        padding: 8px;
    }

    .ie-monthly-modal-content {
        width: 100%;
        max-height: 94vh;
    }

    .ie-monthly-modal-header,
    .ie-monthly-modal-body {
        padding: 15px;
    }
}
            

/* =========================================
   MONTHLY FIR SEMICIRCLE SPEEDOMETERS
========================================= */

.ie-monthly-gauge-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 16px;
    margin-top: 18px;
}

.ie-monthly-gauge-card {
    min-width: 0;
    padding: 17px 12px 15px;
    background: #ffffff;
    border: 1px solid #e5eaf2;
    border-radius: 15px;
    text-align: center;
    box-shadow: 0 3px 12px rgba(31,55,90,.045);
    transition: .25s ease;
}

.ie-monthly-gauge-card:hover {
    transform: translateY(-4px);
    border-color: #c8d8f5;
    box-shadow: 0 9px 22px rgba(31,55,90,.09);
}

.ie-monthly-gauge-month {
    color: #344a68;
    font-size: 13px;
    font-weight: 800;
    margin-bottom: 5px;
}

.ie-monthly-gauge-svg {
    display: block;
    width: 100%;
    max-width: 205px;
    height: auto;
    margin: 0 auto;
    overflow: visible;
}

.ie-gauge-track {
    fill: none;
    stroke: #e9eef5;
    stroke-width: 13;
    stroke-linecap: round;
}

.ie-gauge-progress {
    fill: none;
    stroke: #4385ed;
    stroke-width: 13;
    stroke-linecap: round;
    transition: stroke-dasharray 1s ease;
}

.ie-gauge-value {
    fill: #1e3a5f;
    font-size: 25px;
    font-weight: 800;
    text-anchor: middle;
}

.ie-gauge-caption {
    fill: #8190a4;
    font-size: 9px;
    text-anchor: middle;
}

.ie-monthly-gauge-scale {
    margin-top: -5px;
    color: #8290a4;
    font-size: 10px;
}

.ie-monthly-summary {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    margin-top: 18px;
    padding: 14px 16px;
    border: 1px solid #e3ebf6;
    border-radius: 11px;
    background: #f7faff;
}

.ie-monthly-summary-label {
    color: #718096;
    font-size: 11px;
    font-weight: 650;
}

.ie-monthly-summary-value {
    color: #245db9;
    font-size: 20px;
    font-weight: 800;
}

.ie-monthly-summary-note {
    color: #8190a4;
    font-size: 11px;
}

@media (max-width: 1050px) {
    .ie-monthly-gauge-grid {
        grid-template-columns: repeat(3, minmax(0, 1fr));
    }
}

@media (max-width: 700px) {
    .ie-monthly-gauge-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 11px;
    }

    .ie-monthly-gauge-card {
        padding: 14px 8px;
    }
}

@media (max-width: 360px) {
    .ie-monthly-gauge-grid {
        grid-template-columns: 1fr;
    }
}


            @media (max-width: 1050px) {
                .ie-stat-grid {
                    grid-template-columns: repeat(2,minmax(0,1fr));
                }
            }

            @media (max-width: 700px) {
                .ie-card-grid {
                    grid-template-columns: 1fr;
                }

                .ie-graph-stats {
                    grid-template-columns: 1fr;
                }

                #ieFirNetworkGraph {
                    height: 390px;
                }

                .ie-graph-toolbar {
                    align-items: stretch;
                }

                .ie-graph-toolbar .ie-button {
                    width: 100%;
                }
            }

            @media (max-width: 420px) {
                .ie-stat-grid {
                    grid-template-columns: 1fr;
                }

                .ie-card {
                    padding: 15px;
                }

                .ie-heading-title {
                    font-size: 16px;
                }
            }
        `;

        document.head.appendChild(style);
    }

    /* =========================================================
       5. CREATE ENHANCEMENT CONTAINER
    ========================================================= */

    function createEnhancementContainer() {
        let root = document.getElementById(
            "intelligence-enhancements-root"
        );

        if (root) return root;

        root = document.createElement("div");

        root.id = "intelligence-enhancements-root";

        const mainContainer =
            document.querySelector("main") ||
            document.querySelector(".main-content") ||
            document.querySelector(".dashboard-content") ||
            document.querySelector(".content-wrapper") ||
            document.body;

        const firExplorer =
            document.getElementById("firExplorerPanel");

        if (
            firExplorer &&
            firExplorer.parentElement
        ) {
            firExplorer.insertAdjacentElement(
                "afterend",
                root
            );
        } else {
            mainContainer.appendChild(root);
        }

        return root;
    }

    /* =========================================================
       6. RENDER ENHANCEMENT LAYOUT
    ========================================================= */

    function renderEnhancementLayout() {
        const root = createEnhancementContainer();

        root.innerHTML = `

           
           

         

            <!-- MONTHLY ACTIVITY -->

            <div class="ie-section-heading ie-animated">
                <div class="ie-heading-left">
                    <div class="ie-heading-icon">▥</div>

                    <div>
                        <h3 class="ie-heading-title">
                            Monthly FIR Activity
                        </h3>

                        <p class="ie-heading-subtitle">
                            Monthly incident record distribution
                        </p>
                    </div>
                </div>
            </div>

            <div id="ieMonthlyActivitySection">
                <div class="ie-empty">
                    Loading monthly activity...
                </div>
            </div>

            <!-- RECURRING ENTITIES -->

            <div class="ie-section-heading ie-animated">
                <div class="ie-heading-left">
                    <div class="ie-heading-icon">◎</div>

                    <div>
                        <h3 class="ie-heading-title">
                            Recurring Investigation Entities
                        </h3>

                        <p class="ie-heading-subtitle">
                            Persons, vehicles and evidence appearing
                            across FIR records
                        </p>
                    </div>
                </div>
            </div>

            <div id="ieRecurringEntitiesSection">
                <div class="ie-empty">
                    Loading recurring entities...
                </div>
            </div>

          

      
           

           
   
        `;

        bindGraphControls();
    }

    /* =========================================================
       7. REVIEW BOTTLENECK ANALYSIS
    ========================================================= */

    function getReviewCounts(overview) {
        const source =
            overview?.case_link_reviews ||
            overview?.review_distribution ||
            overview?.reviews ||
            {};

        return {
            pending: safeNumber(
                source.pending ??
                source.pending_reviews
            ),

            accepted: safeNumber(
                source.accepted ??
                source.accepted_links
            ),

            rejected: safeNumber(
                source.rejected ??
                source.rejected_links
            ),

            needsMore: safeNumber(
                source.needs_more_information ??
                source.needsMoreInformation ??
                source.needs_more_info
            )
        };
    }

    function renderReviewAnalytics(overview, enhancementData) {
        const container = document.getElementById(
            "ieReviewSection"
        );

        if (!container) return;

        const counts = getReviewCounts(overview);

        const total =
            counts.pending +
            counts.accepted +
            counts.rejected +
            counts.needsMore;

        const reviewAge =
            enhancementData?.review_age || {};

        const reviewAgeEntries =
            Object.entries(reviewAge);

        if (total === 0 && reviewAgeEntries.length === 0) {
            showEmpty(
                container,
                "No case-link review records are currently available."
            );

            return;
        }

        function percentage(value) {
            return total > 0
                ? ((value / total) * 100).toFixed(1)
                : "0.0";
        }

        const reviewAgeHTML = reviewAgeEntries.length
            ? `
                <div class="ie-card" style="margin-top:16px;">
                    <h3 class="ie-card-title">
                        Review Age Analysis
                    </h3>

                    <div class="ie-data-table-wrap">
                        <table class="ie-data-table">
                            <thead>
                                <tr>
                                    <th>Review Status</th>
                                    <th>Total</th>
                                    <th>Average Pending Hours</th>
                                    <th>Pending Over 7 Days</th>
                                </tr>
                            </thead>

                            <tbody>
                                ${reviewAgeEntries.map(([status, item]) => `
                                    <tr>
                                        <td>${escapeHTML(formatLabel(status))}</td>
                                        <td>${safeNumber(item?.total)}</td>
                                        <td>${safeNumber(item?.average_pending_hours).toFixed(1)}</td>
                                        <td>${safeNumber(item?.pending_over_7_days)}</td>
                                    </tr>
                                `).join("")}
                            </tbody>
                        </table>
                    </div>
                </div>
            `
            : "";

        const summaryHTML = total > 0
            ? `
                <div class="ie-stat-grid">

                    <div class="ie-stat-card">
                        <div class="ie-stat-label">Total Reviews</div>
                        <div class="ie-stat-value">${total}</div>
                        <div class="ie-stat-note">
                            Available case-link review records
                        </div>
                    </div>

                    <div class="ie-stat-card">
                        <div class="ie-stat-label">Pending Reviews</div>
                        <div class="ie-stat-value ie-orange">
                            ${counts.pending}
                        </div>
                        <div class="ie-stat-note">
                            Awaiting review
                        </div>
                    </div>

                    <div class="ie-stat-card">
                        <div class="ie-stat-label">Accepted Links</div>
                        <div class="ie-stat-value ie-green">
                            ${counts.accepted}
                        </div>
                        <div class="ie-stat-note">
                            Accepted review decisions
                        </div>
                    </div>

                    <div class="ie-stat-card">
                        <div class="ie-stat-label">Rejected Links</div>
                        <div class="ie-stat-value ie-red">
                            ${counts.rejected}
                        </div>
                        <div class="ie-stat-note">
                            Rejected review decisions
                        </div>
                    </div>

                </div>

                <div class="ie-card">
                    <h3 class="ie-card-title">
                        Review Status Distribution
                    </h3>

                    ${[
                        ["Pending", counts.pending, "orange"],
                        ["Accepted", counts.accepted, "green"],
                        ["Rejected", counts.rejected, "red"],
                        ["Needs More Information", counts.needsMore, "blue"]
                    ].map(([label, value, color]) => `
                        <div class="ie-review-row">
                            <div class="ie-review-label">
                                <span>${label}</span>
                                <strong>${value} (${percentage(value)}%)</strong>
                            </div>

                            <div class="ie-progress-track">
                                <div
                                    class="ie-progress-fill ie-fill-${color}"
                                    style="width:${percentage(value)}%"
                                ></div>
                            </div>
                        </div>
                    `).join("")}
                </div>
            `
            : `
                <div class="ie-empty">
                    Review ageing information is available, but
                    no review distribution counts were returned.
                </div>
            `;

        container.innerHTML = summaryHTML + reviewAgeHTML;
    }

    /* =========================================================
       8. NETWORK STRUCTURE ANALYSIS
    ========================================================= */

    function calculateNetworkMetrics(nodes, edges) {
        const nodeIds = new Set();
        const adjacency = new Map();

        nodes.forEach(node => {
            const data = getNodeData(node);

            if (data.id == null) return;

            const id = String(data.id);

            nodeIds.add(id);
            adjacency.set(id, new Set());
        });

        let validEdges = 0;

        edges.forEach(edge => {
            const data = getNodeData(edge);

            const source = String(data.source ?? "");
            const target = String(data.target ?? "");

            if (
                !source ||
                !target ||
                !adjacency.has(source) ||
                !adjacency.has(target)
            ) {
                return;
            }

            adjacency.get(source).add(target);
            adjacency.get(target).add(source);

            validEdges++;
        });

        let degreeTotal = 0;
        let isolated = 0;

        adjacency.forEach(neighbors => {
            degreeTotal += neighbors.size;

            if (neighbors.size === 0) {
                isolated++;
            }
        });

        let components = 0;
        const visited = new Set();

        adjacency.forEach((_, startingNode) => {
            if (visited.has(startingNode)) return;

            components++;

            const queue = [startingNode];
            let queueIndex = 0;

            visited.add(startingNode);

            while (queueIndex < queue.length) {
                const current = queue[queueIndex++];

                adjacency.get(current).forEach(neighbor => {
                    if (!visited.has(neighbor)) {
                        visited.add(neighbor);
                        queue.push(neighbor);
                    }
                });
            }
        });

        const nodeCount = nodeIds.size;

        const averageDegree =
            nodeCount > 0
                ? degreeTotal / nodeCount
                : 0;

        const possibleEdges =
            nodeCount > 1
                ? (nodeCount * (nodeCount - 1)) / 2
                : 0;

        const density =
            possibleEdges > 0
                ? (validEdges / possibleEdges) * 100
                : 0;

        return {
            nodes: nodeCount,
            edges: validEdges,
            components,
            isolated,
            averageDegree,
            density
        };
    }

    function renderNetworkAnalytics(network) {
        const container = document.getElementById(
            "ieNetworkSection"
        );

        if (!container) return;

        const nodes = Array.isArray(network?.nodes)
            ? network.nodes
            : [];

        const edges = Array.isArray(network?.edges)
            ? network.edges
            : [];

        if (!nodes.length) {
            showEmpty(
                container,
                "No network nodes are available for the current user's authorized FIR records."
            );

            return;
        }

        const metrics = calculateNetworkMetrics(
            nodes,
            edges
        );

        container.innerHTML = `

            <div class="ie-stat-grid">

                <div class="ie-stat-card">
                    <div class="ie-stat-label">Network Nodes</div>
                    <div class="ie-stat-value ie-blue">
                        ${metrics.nodes}
                    </div>
                    <div class="ie-stat-note">
                        FIR network entities
                    </div>
                </div>

                <div class="ie-stat-card">
                    <div class="ie-stat-label">Network Connections</div>
                    <div class="ie-stat-value">
                        ${metrics.edges}
                    </div>
                    <div class="ie-stat-note">
                        Available network edges
                    </div>
                </div>

                <div class="ie-stat-card">
                    <div class="ie-stat-label">Components</div>
                    <div class="ie-stat-value">
                        ${metrics.components}
                    </div>
                    <div class="ie-stat-note">
                        Connected components
                    </div>
                </div>

                <div class="ie-stat-card">
                    <div class="ie-stat-label">Isolated Nodes</div>
                    <div class="ie-stat-value ie-orange">
                        ${metrics.isolated}
                    </div>
                    <div class="ie-stat-note">
                        Nodes without connections
                    </div>
                </div>

            </div>

            <div class="ie-card">
                <h3 class="ie-card-title">
                    Graph Structure Metrics
                </h3>

                <div class="ie-network-metric">
                    <span>Average Degree</span>
                    <strong>${metrics.averageDegree.toFixed(2)}</strong>
                </div>

                <div class="ie-network-metric">
                    <span>Graph Density</span>
                    <strong>${metrics.density.toFixed(2)}%</strong>
                </div>

                <div class="ie-network-metric">
                    <span>Connected Components</span>
                    <strong>${metrics.components}</strong>
                </div>

                <div class="ie-network-metric">
                    <span>Isolated Nodes</span>
                    <strong>${metrics.isolated}</strong>
                </div>
            </div>
        `;
    }

    /* =========================================================
       9. FIR SEARCH CONTROLS
    ========================================================= */

    function bindGraphControls() {
        const input = document.getElementById(
            "ieFirNumberInput"
        );

        const searchButton = document.getElementById(
            "ieFirSearchButton"
        );

        const clearButton = document.getElementById(
            "ieClearGraphButton"
        );

        if (!input || !searchButton || !clearButton) {
            return;
        }

        searchButton.addEventListener("click", () => {
            searchFir(false);
        });

        input.addEventListener("keydown", event => {
            if (event.key === "Enter") {
                event.preventDefault();
                searchFir(false);
            }
        });

        clearButton.addEventListener(
            "click",
            clearFirGraph
        );

        input.addEventListener("input", () => {
            clearTimeout(searchTimer);

            const query = input.value.trim();

            if (query.length < 2) {
                searchRequestId++;
                hideSearchResults();
                return;
            }

            searchTimer = setTimeout(() => {
                searchFir(true);
            }, 450);
        });
    }

    /* =========================================================
       10. SEARCH FIR FROM DATABASE
    ========================================================= */

    async function searchFir(isLiveSearch = false) {
        const input = document.getElementById(
            "ieFirNumberInput"
        );

        const button = document.getElementById(
            "ieFirSearchButton"
        );

        const status = document.getElementById(
            "ieFirSearchStatus"
        );

        const resultsContainer = document.getElementById(
            "ieFirSearchResults"
        );

        if (!input || !status || !resultsContainer) {
            return;
        }

        const query = input.value.trim();

        if (query.length < 2) {
            status.textContent =
                "Please enter at least 2 characters.";

            hideSearchResults();
            return;
        }

        const requestId = ++searchRequestId;

        if (!isLiveSearch && button) {
            button.disabled = true;
            button.innerHTML =
                `<span class="ie-spinner"></span> Searching`;
        }

        status.textContent = "Searching FIR records...";

        try {
            const data = await apiRequest(
                `/fir-search?q=${encodeURIComponent(query)}&limit=20`
            );

            /*
             * Ignore old responses if the user has
             * already started another search.
             */

            if (requestId !== searchRequestId) {
                return;
            }

            const items = Array.isArray(data.items)
                ? data.items
                : [];

            currentSearchResults = items;

            renderFirSearchResults(items);

            status.textContent = items.length
                ? `${items.length} matching FIR record(s) found. Select one to analyze its graph.`
                : "No matching FIR records found.";

        } catch (error) {
            if (requestId !== searchRequestId) {
                return;
            }

            status.textContent =
                `Unable to search FIR records: ${error.message}`;

            hideSearchResults();

        } finally {
            if (
                requestId === searchRequestId &&
                button
            ) {
                button.disabled = false;
                button.textContent = "Search FIR";
            }
        }
    }

    /* =========================================================
       11. DISPLAY SEARCH RESULTS
    ========================================================= */

    function renderFirSearchResults(items) {
        const container = document.getElementById(
            "ieFirSearchResults"
        );

        if (!container) return;

        if (!items.length) {
            container.innerHTML = "";
            container.style.display = "none";
            return;
        }

        container.innerHTML = items.map((fir, index) => `
            <button
                type="button"
                class="ie-search-result"
                data-fir-index="${index}"
            >
                <span class="ie-result-number">
                    ${escapeHTML(fir.fir_number || "FIR")}
                </span>

                <span class="ie-result-title">
                    ${escapeHTML(fir.title || "Untitled case")}
                </span>

                <span class="ie-result-meta">
                    ${escapeHTML(fir.incident_type || "Incident type unavailable")}
                    · ${escapeHTML(fir.station_name || "Station unavailable")}
                    · ${formatDate(fir.incident_date)}
                </span>
            </button>
        `).join("");

        container.style.display = "block";

        container
            .querySelectorAll(".ie-search-result")
            .forEach(button => {
                button.addEventListener("click", () => {
                    const index = Number(
                        button.dataset.firIndex
                    );

                    const fir = currentSearchResults[index];

                    if (fir) {
                        loadFirGraph(fir);
                    }
                });
            });
    }

    function hideSearchResults() {
        const container = document.getElementById(
            "ieFirSearchResults"
        );

        if (container) {
            container.style.display = "none";
            container.innerHTML = "";
        }
    }

    /* =========================================================
       12. SELECT FIR AND LOAD GRAPH
    ========================================================= */

    async function loadFirGraph(fir) {
        if (!fir || fir.id == null) return;

        selectedFirId = fir.id;

        hideSearchResults();

        const message = document.getElementById(
            "ieFirGraphMessage"
        );

        const graphContainer = document.getElementById(
            "ieFirNetworkGraph"
        );

        const statsContainer = document.getElementById(
            "ieFirGraphStats"
        );

        const legend = document.getElementById(
            "ieFirGraphLegend"
        );

        const selectedContainer = document.getElementById(
            "ieSelectedFir"
        );

        const status = document.getElementById(
            "ieFirSearchStatus"
        );

        if (message) {
            message.style.display = "block";
            message.innerHTML = `
                <span class="ie-spinner"></span>
                <p>Generating FIR investigation graph...</p>
            `;
        }

        if (graphContainer) {
            graphContainer.style.display = "none";
        }

        if (statsContainer) {
            statsContainer.style.display = "none";
        }

        if (legend) {
            legend.style.display = "none";
        }

        if (selectedContainer) {
            selectedContainer.style.display = "block";

            selectedContainer.innerHTML = `
                <strong>
                    ${escapeHTML(fir.fir_number || "Selected FIR")}
                </strong>

                <p>
                    ${escapeHTML(fir.title || "Case title unavailable")}
                    · ${escapeHTML(fir.station_name || "Station unavailable")}
                </p>
            `;
        }

        if (status) {
            status.textContent = "Loading FIR network...";
        }

        try {
            const [network, profileResult] =
                await Promise.all([
                    apiRequest(
                        `/fir-network/${encodeURIComponent(fir.id)}?limit=50`
                    ),

                    apiRequest(
                        `/fir-profile/${encodeURIComponent(fir.id)}?limit=50`
                    ).catch(() => null)
                ]);

            if (String(selectedFirId) !== String(fir.id)) {
                return;
            }

            const nodes = Array.isArray(network.nodes)
                ? network.nodes
                : [];

            const edges = Array.isArray(network.edges)
                ? network.edges
                : [];

            if (!nodes.length) {
                throw new Error(
                    network.notice ||
                    "No graph nodes were returned for this FIR."
                );
            }

            renderSelectedFirDetails(
                fir,
                profileResult?.fir || null
            );

            renderFirGraph(network, fir);

            const acceptedCount = edges.filter(edge => {
                const data = getNodeData(edge);

                return String(data.status || "")
                    .toLowerCase() === "accepted";
            }).length;

            const nodeCountElement = document.getElementById(
                "ieGraphNodeCount"
            );

            const edgeCountElement = document.getElementById(
                "ieGraphEdgeCount"
            );

            const acceptedCountElement = document.getElementById(
                "ieGraphAcceptedCount"
            );

            if (nodeCountElement) {
                nodeCountElement.textContent =
                    network.node_count ?? nodes.length;
            }

            if (edgeCountElement) {
                edgeCountElement.textContent =
                    network.edge_count ?? edges.length;
            }

            if (acceptedCountElement) {
                acceptedCountElement.textContent =
                    network.accepted_links ?? acceptedCount;
            }

            if (statsContainer) {
                statsContainer.style.display = "grid";
            }

            if (legend) {
                legend.style.display = "flex";
            }

            if (message) {
                message.style.display = "none";
            }

            if (status) {
                status.textContent =
                    `Graph loaded for ${fir.fir_number || "selected FIR"}.`;
            }

        } catch (error) {
            if (String(selectedFirId) !== String(fir.id)) {
                return;
            }

            destroyNetworkGraph();

            if (graphContainer) {
                graphContainer.style.display = "none";
            }

            if (statsContainer) {
                statsContainer.style.display = "none";
            }

            if (legend) {
                legend.style.display = "none";
            }

            if (message) {
                message.style.display = "block";

                message.innerHTML = `
                    <span class="ie-empty-icon">!</span>
                    Unable to generate FIR graph.
                    <br>
                    ${escapeHTML(error.message)}
                `;
            }

            if (status) {
                status.textContent =
                    "Graph analysis could not be completed.";
            }
        }
    }

    /* =========================================================
       13. SELECTED FIR DETAILS
    ========================================================= */

    function renderSelectedFirDetails(
        searchFir,
        profileFir
    ) {
        const container = document.getElementById(
            "ieSelectedFir"
        );

        if (!container) return;

        const fir = profileFir || searchFir;

        container.style.display = "block";

        container.innerHTML = `
            <strong>
                ${escapeHTML(
                    fir.fir_number || searchFir.fir_number
                )}
            </strong>

            <p>
                <b>Case:</b>
                ${escapeHTML(fir.title || "Not available")}
                <br>

                <b>Incident:</b>
                ${escapeHTML(fir.incident_type || "Not available")}
                <br>

                <b>Location:</b>
                ${escapeHTML(
                    [
                        fir.incident_location,
                        fir.city,
                        fir.district,
                        fir.state
                    ].filter(Boolean).join(", ") ||
                    "Not available"
                )}
                <br>

                <b>Station:</b>
                ${escapeHTML(
                    fir.station_name ||
                    searchFir.station_name ||
                    "Not available"
                )}
                <br>

                <b>Status:</b>
                ${escapeHTML(fir.status || "Not available")}
            </p>
        `;
    }

    /* =========================================================
       14. DESTROY PREVIOUS GRAPH
    ========================================================= */

    function destroyNetworkGraph() {
        if (networkInstance) {
            networkInstance.destroy();
            networkInstance = null;
        }
    }

    /* =========================================================
       15. RENDER FIR NETWORK USING CYTOSCAPE
    ========================================================= */

    function renderFirGraph(network, selectedFir) {
        const container = document.getElementById(
            "ieFirNetworkGraph"
        );

        if (!container) return;

        if (typeof window.cytoscape !== "function") {
            throw new Error(
                "Cytoscape.js is not loaded. Check the script include in intelligence_dashboard.html."
            );
        }

        destroyNetworkGraph();

        const rawNodes = Array.isArray(network.nodes)
            ? network.nodes
            : [];

        const rawEdges = Array.isArray(network.edges)
            ? network.edges
            : [];

        const nodes = rawNodes.map(node => {
            const original = getNodeData(node);

            const id = String(original.id ?? "");

            const isSelected =
                original.selected === true ||
                String(original.fir_id) === String(selectedFir.id) ||
                id === `FIR:${selectedFir.id}` ||
                id === String(selectedFir.id);

            return {
                data: {
                    ...original,
                    id,
                    label:
                        original.label ||
                        original.fir_number ||
                        id,
                    isSelected
                }
            };
        }).filter(node => node.data.id);

        const validNodeIds = new Set(
            nodes.map(node => node.data.id)
        );

        const edges = rawEdges.map((edge, index) => {
            const original = getNodeData(edge);

            const source = String(original.source ?? "");
            const target = String(original.target ?? "");

            return {
                data: {
                    ...original,

                    id: String(
                        original.id ||
                        original.link_id ||
                        `ie-edge-${index}`
                    ),

                    source,
                    target,
                    label: String(original.status || "").toLowerCase()
                }
            };
        }).filter(edge =>
            edge.data.source &&
            edge.data.target &&
            validNodeIds.has(edge.data.source) &&
            validNodeIds.has(edge.data.target)
        );

        if (!nodes.length) {
            throw new Error(
                "No valid FIR nodes are available in this graph."
            );
        }

        container.style.display = "block";

        /*
         * Updated Cose layout:
         * - Higher node repulsion
         * - Increased ideal edge length
         * - Node overlap prevention
         * - Labels included in node dimensions
         * - Increased component spacing
         */

        networkInstance = window.cytoscape({
            container,

            elements: [
                ...nodes,
                ...edges
            ],

            minZoom: 0.15,
            maxZoom: 2.5,
            wheelSensitivity: 0.18,

            layout: {
                name: "cose",

                animate: true,
                animationDuration: 900,
                animationEasing: "ease-out",

                fit: true,
                padding: 75,

                nodeDimensionsIncludeLabels: true,
                nodeOverlap: 55,

                nodeRepulsion: 18000,
                idealEdgeLength: 180,
                edgeElasticity: 80,

                nestingFactor: 1.2,
                gravity: 0.18,

                numIter: 1500,
                initialTemp: 200,
                coolingFactor: 0.96,
                minTemp: 1.0,

                randomize: true,
                componentSpacing: 170
            },

            style: [

                {
                    selector: "node",

                    style: {
                        "label": "data(label)",

                        "shape": "ellipse",

                        "width": 58,
                        "height": 58,

                        "background-color": "#75a9e8",

                        "border-width": 2,
                        "border-color": "#ffffff",

                        "color": "#23446d",

                        "font-size": 10,
                        "font-weight": 700,

                        "text-wrap": "wrap",
                        "text-max-width": 105,

                        "text-valign": "bottom",
                        "text-halign": "center",
                        "text-margin-y": 9,

                        "overlay-opacity": 0,

                        "transition-property":
                            "background-color, border-color, width, height",

                        "transition-duration": 250
                    }
                },

                {
                    selector: "node[?isSelected]",

                    style: {
                        "background-color": "#2563eb",
                        "border-color": "#174ea6",
                        "border-width": 5,

                        "width": 82,
                        "height": 82,

                        "color": "#173b72",

                        "font-size": 12,
                        "font-weight": 800,

                        "z-index": 20
                    }
                },

                {
                    selector: "edge",

                    style: {
                        "width": 2.2,

                        "line-color": "#a8bad1",
                        "target-arrow-color": "#a8bad1",

                        "target-arrow-shape": "triangle",

                        "curve-style": "bezier",

                        "arrow-scale": 0.8,
                        "opacity": 0.8
                    }
                },

                {
                    selector: 'edge[label = "accepted"]',

                    style: {
                        "line-color": "#29a36a",
                        "target-arrow-color": "#29a36a",
                        "width": 3,
                        "opacity": 0.95
                    }
                },

                {
                    selector: 'edge[label = "rejected"]',

                    style: {
                        "line-color": "#e16b6b",
                        "target-arrow-color": "#e16b6b",
                        "line-style": "dashed",
                        "opacity": 0.65
                    }
                },

                {
                    selector: 'edge[label = "pending"]',

                    style: {
                        "line-color": "#e4a33c",
                        "target-arrow-color": "#e4a33c",
                        "line-style": "dashed",
                        "opacity": 0.85
                    }
                },

                {
                    selector: "node:selected",

                    style: {
                        "border-width": 5,
                        "border-color": "#f3b641"
                    }
                }
            ]
        });

        /*
         * Clicking a node only displays its available
         * information. It does not update database records.
         */

        networkInstance.on("tap", "node", event => {
            const data = event.target.data();

            const label = data.label || data.id;
            const firId = data.fir_id;

            const status = document.getElementById(
                "ieFirSearchStatus"
            );

            if (status) {
                status.textContent =
                    `Selected graph node: ${label}` +
                    (firId != null
                        ? ` (FIR ID: ${firId})`
                        : "");
            }
        });

        networkInstance.one("layoutstop", () => {
            if (networkInstance) {
                networkInstance.fit(undefined, 60);
            }
        });
    }

    /* =========================================================
       16. CLEAR FIR GRAPH
    ========================================================= */

    function clearFirGraph() {
        selectedFirId = null;
        currentSearchResults = [];

        searchRequestId++;

        clearTimeout(searchTimer);

        const input = document.getElementById(
            "ieFirNumberInput"
        );

        const status = document.getElementById(
            "ieFirSearchStatus"
        );

        const selected = document.getElementById(
            "ieSelectedFir"
        );

        const graph = document.getElementById(
            "ieFirNetworkGraph"
        );

        const message = document.getElementById(
            "ieFirGraphMessage"
        );

        const stats = document.getElementById(
            "ieFirGraphStats"
        );

        const legend = document.getElementById(
            "ieFirGraphLegend"
        );

        const searchButton = document.getElementById(
            "ieFirSearchButton"
        );

        if (input) input.value = "";
        if (status) status.textContent = "";

        if (selected) {
            selected.style.display = "none";
        }

        if (searchButton) {
            searchButton.disabled = false;
            searchButton.textContent = "Search FIR";
        }

        hideSearchResults();
        destroyNetworkGraph();

        if (graph) {
            graph.style.display = "none";
        }

        if (stats) {
            stats.style.display = "none";
        }

        if (legend) {
            legend.style.display = "none";
        }

        if (message) {
            message.style.display = "block";

            message.innerHTML = `
                <span class="ie-empty-icon">⌕</span>
                Enter an FIR number above to visualize its
                connected investigation network.
            `;
        }
    }

    /* =========================================================
       17. DATA QUALITY ANALYTICS
    ========================================================= */

    function renderDataQuality(data) {
        const container = document.getElementById(
            "ieDataQualitySection"
        );

        if (!container) return;

        const quality = data?.data_quality;

        if (
            !quality ||
            typeof quality !== "object" ||
            Array.isArray(quality)
        ) {
            showEmpty(
                container,
                "No data quality information available."
            );

            return;
        }

        const entries = Object.entries(quality);

        if (!entries.length) {
            showEmpty(
                container,
                "No data quality records available."
            );

            return;
        }

        container.innerHTML = `
            <div class="ie-stat-grid">

                ${entries.map(([key, value]) => `
                    <div class="ie-stat-card">

                        <div class="ie-stat-label">
                            ${escapeHTML(formatLabel(key))}
                        </div>

                        <div class="ie-stat-value ie-blue">
                            ${escapeHTML(value ?? "N/A")}
                        </div>

                    </div>
                `).join("")}

            </div>
        `;
    }

    /* =========================================================
       18. MONTHLY FIR ACTIVITY
    ========================================================= */

    
/* =========================================================
   18. MONTHLY FIR ACTIVITY - SEMICIRCLE SPEEDOMETERS
========================================================= */

function renderMonthlyActivity(data) {
    const container = document.getElementById(
        "ieMonthlyActivitySection"
    );

    if (!container) return;

    const rows = Array.isArray(data?.monthly_activity)
        ? data.monthly_activity
        : [];

    if (!rows.length) {
        showEmpty(
            container,
            "No monthly activity records available."
        );
        return;
    }

    const monthNames = [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December"
    ];

    const monthLookup = {
        jan: 0, january: 0,
        feb: 1, february: 1,
        mar: 2, march: 2,
        apr: 3, april: 3,
        may: 4,
        jun: 5, june: 5,
        jul: 6, july: 6,
        aug: 7, august: 7,
        sep: 8, sept: 8, september: 8,
        oct: 9, october: 9,
        nov: 10, november: 10,
        dec: 11, december: 11
    };

    /*
     * Supports common backend month formats:
     * 2026-01
     * 2026-01-01
     * January 2026
     * Jan 2026
     * January
     */

    function parseMonth(value) {
        if (value == null) return null;

        const text = String(value).trim();

        if (!text) return null;

        // YYYY-MM or YYYY-MM-DD
        let match = text.match(
            /^(\d{4})[-/](\d{1,2})(?:[-/]\d{1,2})?$/
        );

        if (match) {
            const year = Number(match[1]);
            const month = Number(match[2]) - 1;

            if (month >= 0 && month <= 11) {
                return { year, month };
            }
        }

        // MM-YYYY or MM/YYYY
        match = text.match(
            /^(\d{1,2})[-/](\d{4})$/
        );

        if (match) {
            const month = Number(match[1]) - 1;
            const year = Number(match[2]);

            if (month >= 0 && month <= 11) {
                return { year, month };
            }
        }

        // Month name and optional year
        const normalized = text
            .toLowerCase()
            .replace(/[,]/g, " ")
            .replace(/\s+/g, " ")
            .trim();

        const tokens = normalized.split(" ");

        let monthIndex = -1;

        for (const token of tokens) {
            if (
                Object.prototype.hasOwnProperty.call(
                    monthLookup,
                    token
                )
            ) {
                monthIndex = monthLookup[token];
                break;
            }
        }

        if (monthIndex !== -1) {
            const yearToken = tokens.find(token =>
                /^\d{4}$/.test(token)
            );

            return {
                year: yearToken
                    ? Number(yearToken)
                    : new Date().getFullYear(),

                month: monthIndex
            };
        }

        // Fallback for parseable date strings
        const parsedDate = new Date(text);

        if (!Number.isNaN(parsedDate.getTime())) {
            return {
                year: parsedDate.getFullYear(),
                month: parsedDate.getMonth()
            };
        }

        return null;
    }

    /*
     * Determine the latest year present in the
     * database response.
     */

    const parsedRows = rows
        .map(row => {
            const period = parseMonth(row.month);

            if (!period) return null;

            return {
                year: period.year,
                month: period.month,
                count: Math.max(
                    0,
                    safeNumber(row.fir_count)
                )
            };
        })
        .filter(Boolean);

    if (!parsedRows.length) {
        showEmpty(
            container,
            "Monthly records were returned, but their month format could not be interpreted."
        );
        return;
    }

    const selectedYear = Math.max(
        ...parsedRows.map(row => row.year)
    );

    /*
     * Create all 12 months.
     * Months absent from the database response
     * will correctly display zero.
     */

    const monthlyCounts = Array(12).fill(0);

    parsedRows.forEach(row => {
        if (row.year === selectedYear) {
            monthlyCounts[row.month] += row.count;
        }
    });

    const totalFirCount = monthlyCounts.reduce(
        (sum, count) => sum + count,
        0
    );

    const highestMonthCount = Math.max(
        ...monthlyCounts,
        0
    );

    /*
     * Use a common rounded scale for all gauges.
     * This makes month-to-month comparison fair.
     */

    function calculateGaugeMaximum(value) {
        if (value <= 0) return 1;

        const exponent = Math.floor(
            Math.log10(value)
        );

        const base = Math.pow(10, exponent);
        const normalized = value / base;

        let step;

        if (normalized <= 1) {
            step = 1;
        } else if (normalized <= 2) {
            step = 2;
        } else if (normalized <= 5) {
            step = 5;
        } else {
            step = 10;
        }

        return step * base;
    }

    const gaugeMaximum = calculateGaugeMaximum(
        highestMonthCount
    );

    /*
     * Generate semicircle gauges.
     *
     * pathLength="100" allows the gauge to use
     * percentage-based stroke-dasharray.
     */

    const gaugesHTML = monthNames.map(
    (monthName, index) => {

        const count = monthlyCounts[index];

        const percentage = Math.min(
            100,
            (count / gaugeMaximum) * 100
        );

        const formattedCount =
            count.toLocaleString("en-IN");

        let gaugeColor = "#4385ed";

        if (percentage >= 80) {
            gaugeColor = "#16845b";
        } else if (percentage >= 50) {
            gaugeColor = "#3285d5";
        } else if (percentage > 0) {
            gaugeColor = "#e3a13b";
        }

        return `
            <div
                class="ie-monthly-gauge-card"
                data-month="${index + 1}"
                data-year="${selectedYear}"
                role="button"
                tabindex="0"
                aria-label="View ${monthName} ${selectedYear} FIR records"
                title="Click to view ${monthName} FIR records"
            >

                <div class="ie-monthly-gauge-month">
                    ${monthName}
                </div>

                <svg
                    class="ie-monthly-gauge-svg"
                    viewBox="0 0 200 120"
                    role="img"
                    aria-label="${monthName}: ${formattedCount} FIRs"
                >

                    <!-- BACKGROUND SEMICIRCLE -->

                    <path
                        class="ie-gauge-track"
                        d="M 20 100 A 80 80 0 0 1 180 100"
                    />

                    <!-- FILLED SEMICIRCLE -->

                    <path
                        class="ie-gauge-progress"
                        d="M 20 100 A 80 80 0 0 1 180 100"
                        pathLength="100"
                        stroke="${gaugeColor}"
                        stroke-dasharray="${percentage.toFixed(2)} 100"
                    />

                    <!-- FIR COUNT -->

                    <text
                        class="ie-gauge-value"
                        x="100"
                        y="83"
                    >
                        ${formattedCount}
                    </text>

                    <text
                        class="ie-gauge-caption"
                        x="100"
                        y="99"
                    >
                        FIR RECORDS
                    </text>

                </svg>

                <div class="ie-monthly-gauge-scale">
                    ${percentage.toFixed(1)}% of scale
                </div>

            </div>
        `;
    }
).join("");

    container.innerHTML = `
        <div class="ie-card">

            <h3 class="ie-card-title">
                Monthly FIR Distribution
            </h3>

            <p class="ie-card-description">
                Monthly FIR activity for ${selectedYear}.
                Each gauge uses the same scale for comparison.
            </p>

            <div class="ie-monthly-gauge-grid">
                ${gaugesHTML}
            </div>

            <div class="ie-monthly-summary">

                <div>
                    <div class="ie-monthly-summary-label">
                        TOTAL FIRs IN ${selectedYear}
                    </div>

                    <div class="ie-monthly-summary-value">
                        ${totalFirCount.toLocaleString("en-IN")}
                    </div>
                </div>

                <div>
                    <div class="ie-monthly-summary-label">
                        HIGHEST MONTHLY COUNT
                    </div>

                    <div class="ie-monthly-summary-value">
                        ${highestMonthCount.toLocaleString("en-IN")}
                    </div>
                </div>

                <div class="ie-monthly-summary-note">
                    Maximum gauge scale:
                    ${gaugeMaximum.toLocaleString("en-IN")}
                </div>

            </div>

        </div>
    `;
}


    /* =========================================================
       19. RECURRING ENTITIES
    ========================================================= */

    function createEntityTable(title, headers, rows) {
        if (!rows.length) {
            return `
                <div class="ie-card" style="margin-bottom:16px;">

                    <h3 class="ie-card-title">
                        ${escapeHTML(title)}
                    </h3>

                    <div class="ie-empty" style="margin-top:14px;">
                        No records available.
                    </div>

                </div>
            `;
        }

        return `
            <div class="ie-card" style="margin-bottom:16px;">

                <h3 class="ie-card-title">
                    ${escapeHTML(title)}
                </h3>

                <div class="ie-data-table-wrap">

                    <table class="ie-data-table">

                        <thead>
                            <tr>
                                ${headers.map(header => `
                                    <th>${escapeHTML(header)}</th>
                                `).join("")}
                            </tr>
                        </thead>

                        <tbody>
                            ${rows.map(row => `
                                <tr>
                                    ${row.map(value => `
                                        <td>
                                            ${escapeHTML(value ?? "N/A")}
                                        </td>
                                    `).join("")}
                                </tr>
                            `).join("")}
                        </tbody>

                    </table>

                </div>

            </div>
        `;
    }

    function renderRecurringEntities(data) {
        const container = document.getElementById(
            "ieRecurringEntitiesSection"
        );

        if (!container) return;

        const persons = Array.isArray(data?.recurring_persons)
            ? data.recurring_persons
            : [];

        const vehicles = Array.isArray(data?.recurring_vehicles)
            ? data.recurring_vehicles
            : [];

        const evidence = Array.isArray(data?.recurring_evidence)
            ? data.recurring_evidence
            : [];

        container.innerHTML =

            createEntityTable(
                "Recurring Persons",
                [
                    "Person",
                    "FIR Count",
                    "FIR Numbers"
                ],
                persons.map(person => [
                    person.full_name,
                    person.fir_count,

                    Array.isArray(person.fir_numbers)
                        ? person.fir_numbers.join(", ")
                        : person.fir_numbers
                ])
            ) +

            createEntityTable(
                "Recurring Vehicles",
                [
                    "Registration",
                    "Vehicle Type",
                    "Brand / Model",
                    "FIR Count"
                ],
                vehicles.map(vehicle => [
                    vehicle.registration_number,
                    vehicle.vehicle_type,

                    [
                        vehicle.brand,
                        vehicle.model
                    ].filter(Boolean).join(" "),

                    vehicle.fir_count
                ])
            ) +

            createEntityTable(
                "Recurring Evidence",
                [
                    "File Hash",
                    "FIR Count",
                    "Evidence Count"
                ],
                evidence.map(item => [
                    item.file_hash,
                    item.fir_count,
                    item.evidence_count
                ])
            );
    }

    /* =========================================================
       20. OFFICER TASK WORKLOAD
    ========================================================= */

    function renderTaskWorkload(data) {
        const container = document.getElementById(
            "ieTaskWorkloadSection"
        );

        if (!container) return;

        const rows = Array.isArray(data?.task_workload)
            ? data.task_workload
            : [];

        if (!rows.length) {
            showEmpty(
                container,
                "No task workload records available."
            );

            return;
        }

        container.innerHTML = `
            <div class="ie-card">

                <h3 class="ie-card-title">
                    Station-wise Task Distribution
                </h3>

                <div class="ie-data-table-wrap">

                    <table class="ie-data-table">

                        <thead>
                            <tr>
                                <th>Station</th>
                                <th>Status</th>
                                <th>Tasks</th>
                                <th>Overdue</th>
                            </tr>
                        </thead>

                        <tbody>
                            ${rows.map(row => {
                                const overdue = safeNumber(
                                    row.overdue_count
                                );

                                return `
                                    <tr>

                                        <td>
                                            ${escapeHTML(
                                                row.station_name || "N/A"
                                            )}
                                        </td>

                                        <td>
                                            ${escapeHTML(
                                                formatLabel(row.status || "N/A")
                                            )}
                                        </td>

                                        <td>
                                            ${safeNumber(row.task_count)}
                                        </td>

                                        <td style="
                                            color:${overdue > 0 ? "#dc4c4c" : "#16845b"};
                                            font-weight:700;
                                        ">
                                            ${overdue}
                                        </td>

                                    </tr>
                                `;
                            }).join("")}
                        </tbody>

                    </table>

                </div>

            </div>
        `;
    }

    /* =========================================================
       21. LOAD ENHANCEMENT DATA
    ========================================================= */

    async function loadEnhancementData() {
        const reviewContainer = document.getElementById(
            "ieReviewSection"
        );

        const networkContainer = document.getElementById(
            "ieNetworkSection"
        );

        const qualityContainer = document.getElementById(
            "ieDataQualitySection"
        );

        const monthlyContainer = document.getElementById(
            "ieMonthlyActivitySection"
        );

        const recurringContainer = document.getElementById(
            "ieRecurringEntitiesSection"
        );

        const workloadContainer = document.getElementById(
            "ieTaskWorkloadSection"
        );

        /*
         * Fetch independently.
         *
         * If one endpoint fails, the remaining sections
         * can still render their available database data.
         */

        const requests = await Promise.allSettled([
            apiRequest("/overview?days=365"),
            apiRequest("/network"),
            apiRequest("/enhancement-data")
        ]);

        const overviewResult = requests[0];
        const networkResult = requests[1];
        const enhancementResult = requests[2];

        let overview = null;
        let network = null;
        let enhancementData = null;

        if (overviewResult.status === "fulfilled") {
            overview = overviewResult.value;
        } else {
            showError(
                reviewContainer,
                `Unable to load review analytics: ${overviewResult.reason?.message || "Unknown error"}`
            );
        }

        if (networkResult.status === "fulfilled") {
            network = networkResult.value;
        } else {
            showError(
                networkContainer,
                `Unable to load network analytics: ${networkResult.reason?.message || "Unknown error"}`
            );
        }

        if (enhancementResult.status === "fulfilled") {
            enhancementData = enhancementResult.value;
        } else {
            const errorMessage =
                enhancementResult.reason?.message ||
                "Unknown error";

            [
                qualityContainer,
                monthlyContainer,
                recurringContainer,
                workloadContainer
            ].forEach(container => {
                showError(
                    container,
                    `Unable to load database analytics: ${errorMessage}`
                );
            });
        }

        /*
         * Render only sections whose API request succeeded.
         */

        if (overview) {
            renderReviewAnalytics(
                overview,
                enhancementData
            );
        }

        if (network) {
            renderNetworkAnalytics(network);
        }

        if (enhancementData) {
            renderDataQuality(enhancementData);
            renderMonthlyActivity(enhancementData);
            renderRecurringEntities(enhancementData);
            renderTaskWorkload(enhancementData);
        }

        console.info(
            "Intelligence enhancement API status:",
            {
                overview:
                    overviewResult.status,

                network:
                    networkResult.status,

                enhancementData:
                    enhancementResult.status
            }
        );
    }

    /* =========================================================
       22. INITIALIZE
    ========================================================= */

    function initializeEnhancements() {
        if (initializationStarted) return;

        initializationStarted = true;

        try {
            injectEnhancementStyles();

            renderEnhancementLayout();

            /*
             * Set the global guard only after the layout
             * has been initialized successfully.
             */

            window.__INTELLIGENCE_ENHANCEMENTS_LOADED__ = true;

            loadEnhancementData();

        } catch (error) {
            initializationStarted = false;

            console.error(
                "Intelligence enhancement initialization failed:",
                error
            );

            const root = document.getElementById(
                "intelligence-enhancements-root"
            );

            if (root) {
                showError(
                    root,
                    `Enhancement initialization failed: ${error.message}`
                );
            }
        }
    }

    if (document.readyState === "loading") {
        document.addEventListener(
            "DOMContentLoaded",
            initializeEnhancements,
            { once: true }
        );
    } else {
        initializeEnhancements();
    }

})();