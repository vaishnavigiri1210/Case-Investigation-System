"use strict";

/* ============================================================
   LEGAL MANAGEMENT - FINAL
   Fixes:
   1. Invalid legal-section record
   2. Review ID works with input, hidden input, span or div
   3. Accept / Reject buttons work from pending cards and modal
   4. Reviewer and proposer details displayed when API provides them
   5. Global overview does not change with selected FIR
   6. Role-based access matches backend permissions
   ============================================================ */

const LEGAL_API_BASE = window.location.origin;
const LEGAL_PAGE_SIZE = 10;

const LEGAL_ROLE_CONFIG = {
    ADD: ["ADMIN", "CHIEF_OFFICER", "STATION_OFFICER", "INVESTIGATOR"],
    REVIEW: ["ADMIN", "CHIEF_OFFICER", "STATION_OFFICER"]
};

let legalCurrentUser = null;
let legalCurrentRole = "";
let legalToken = "";

let legalFIRRecords = [];
let legalProvisions = [];
let legalMappedProvisions = [];
let legalAllLinkedSections = [];
let legalPendingSections = [];

let legalSelectedFIR = null;
let legalSelectedProvision = null;

let legalProvisionPage = 1;
let legalReviewModal = null;
let legalManualModal = null;
let legalToast = null;
let legalSankeyChart = null;

let legalCurrentReviewLink = null;
let legalCurrentReviewDecision = null;
let legalLoading = false;

const legalState = {
    linkedStatus: "ALL",
    reviewedStatus: "ALL",
    queueSort: "OLDEST",
    search: "",
    act: ""
};

/* ============================================================
   DOM HELPERS
   ============================================================ */

function legalElement(id) {
    return document.getElementById(id);
}

function legalSetText(id, value) {
    const element = legalElement(id);
    if (element) element.textContent = value ?? "—";
}

function legalSetHTML(id, value) {
    const element = legalElement(id);
    if (element) element.innerHTML = value;
}

function legalEscape(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

function legalNormalizeRole(role) {
    return String(role ?? "")
        .trim()
        .toUpperCase()
        .replace(/[\s-]+/g, "_");
}

function legalArray(data) {
    if (Array.isArray(data)) return data;
    if (Array.isArray(data?.items)) return data.items;
    if (Array.isArray(data?.results)) return data.results;
    if (Array.isArray(data?.data)) return data.data;
    if (Array.isArray(data?.firs)) return data.firs;
    if (Array.isArray(data?.provisions)) return data.provisions;
    if (Array.isArray(data?.legal_sections)) return data.legal_sections;
    return [];
}

function legalCanAdd() {
    return LEGAL_ROLE_CONFIG.ADD.includes(legalCurrentRole);
}

function legalCanReview() {
    return LEGAL_ROLE_CONFIG.REVIEW.includes(legalCurrentRole);
}

function legalFormatDate(value) {
    if (!value) return "Not available";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) return "Not available";

    return date.toLocaleString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit"
    });
}

function legalFormatDateOnly(value) {
    if (!value) return "Not available";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) return "Not available";

    return date.toLocaleDateString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric"
    });
}

function legalGetStatusClass(status) {
    status = String(status ?? "").toUpperCase();

    if (status === "ACCEPTED") return "status-accepted";
    if (status === "REJECTED") return "status-rejected";

    return "status-proposed";
}

function legalStatusBadge(status) {
    const normalized = String(status ?? "PROPOSED").toUpperCase();
    const label = normalized === "PROPOSED" ? "PENDING" : normalized;

    return `
        <span class="status-badge ${legalGetStatusClass(normalized)}">
            ${legalEscape(label)}
        </span>
    `;
}

function legalEmptyState(icon, title, description) {
    return `
        <div class="empty-state">
            <i class="bi ${legalEscape(icon)}"></i>
            <h6>${legalEscape(title)}</h6>
            <p>${legalEscape(description)}</p>
        </div>
    `;
}

function legalGetFIRNumber(fir) {
    return fir?.fir_number ??
        fir?.fir_no ??
        fir?.number ??
        `FIR #${fir?.id ?? "N/A"}`;
}

function legalGetCrimeType(fir) {
    return fir?.crime_type?.name ??
        fir?.crime_type_name ??
        fir?.crime_type ??
        fir?.category ??
        "Not available";
}

function legalGetStationName(fir) {
    return fir?.station?.station_name ??
        fir?.station?.name ??
        fir?.police_station?.station_name ??
        fir?.police_station?.name ??
        fir?.station_name ??
        "Not available";
}

function legalGetPersonName(user) {
    if (!user) return null;
    if (typeof user === "string") return user;

    return user.full_name ??
        user.name ??
        user.username ??
        user.display_name ??
        [user.first_name, user.last_name].filter(Boolean).join(" ") ??
        null;
}

function legalGetReviewerName(link) {
    return link?.reviewed_by_name ??
        legalGetPersonName(link?.reviewer) ??
        link?.reviewer_name ??
        (link?.reviewed_by ? `User ID ${link.reviewed_by}` : "Not available");
}

function legalGetProposerName(link) {
    return link?.proposed_by_name ??
        legalGetPersonName(link?.proposer) ??
        link?.proposer_name ??
        (link?.proposed_by ? `User ID ${link.proposed_by}` : "Historical record / Not available");
}

function legalGetProvision(link) {
    return link?.legal_provision ?? link?.provision ?? null;
}

function legalGetProvisionTitle(provision) {
    if (!provision) return "Unknown provision";

    return `${provision.act_name ?? "Unknown Act"} - Section ${provision.section_number ?? "N/A"}`;
}

/* ============================================================
   REVIEW ID HANDLING - IMPORTANT FIX
   Supports input, hidden input, span, div and other elements.
   ============================================================ */

function legalSetReviewLinkId(id) {
    const element = legalElement("reviewLinkId");
    if (!element) return;

    const value = String(id);

    // For input and hidden input elements.
    if ("value" in element) {
        element.value = value;
    }

    // For span, div and other text elements.
    element.textContent = value;

    // Store ID independently as a fallback.
    element.dataset.linkId = value;
}

function legalGetReviewLinkId() {
    const element = legalElement("reviewLinkId");

    if (!element) {
        return Number(legalCurrentReviewLink?.id) || null;
    }

    const candidates = [
        element.value,
        element.dataset.linkId,
        element.textContent
    ];

    for (const candidate of candidates) {
        const id = Number(String(candidate ?? "").trim());

        if (Number.isInteger(id) && id > 0) {
            return id;
        }
    }

    return Number(legalCurrentReviewLink?.id) || null;
}

/* ============================================================
   TOAST
   ============================================================ */

function legalShowToast(message, type = "dark") {
    const toastElement = legalElement("appToast");
    const messageElement = legalElement("toastMessage");

    if (!toastElement || !messageElement || !window.bootstrap) {
        alert(message);
        return;
    }

    messageElement.textContent = message;
    toastElement.className = `toast align-items-center text-bg-${type} border-0`;

    if (!legalToast) {
        legalToast = new bootstrap.Toast(toastElement, {
            delay: 3500
        });
    }

    legalToast.show();
}

/* ============================================================
   API
   ============================================================ */

async function legalAPI(endpoint, options = {}) {
    const headers = {
        "Content-Type": "application/json",
        ...(options.headers || {})
    };

    if (legalToken) {
        headers.Authorization = `Bearer ${legalToken}`;
    }

    const response = await fetch(`${LEGAL_API_BASE}${endpoint}`, {
        ...options,
        headers
    });

    if (response.status === 401) {
        sessionStorage.removeItem("token");
        sessionStorage.removeItem("access_token");
        sessionStorage.removeItem("auth_token");

        window.location.href = "/login.html";
        throw new Error("Session expired. Please login again.");
    }

    if (response.status === 204) return null;

    const raw = await response.text();
    let data = null;

    if (raw) {
        try {
            data = JSON.parse(raw);
        } catch {
            data = raw;
        }
    }

    if (!response.ok) {
        const detail = data?.detail ?? data?.message ?? data?.error;

        throw new Error(
            typeof detail === "string"
                ? detail
                : detail
                    ? JSON.stringify(detail)
                    : `Request failed (${response.status})`
        );
    }

    return data;
}

/* ============================================================
   USER INITIALIZATION
   ============================================================ */

function legalReadCurrentUser() {
    const keys = ["current_user", "user", "currentUser"];

    for (const key of keys) {
        const raw = sessionStorage.getItem(key);
        if (!raw) continue;

        try {
            const user = JSON.parse(raw);
            if (user && typeof user === "object") return user;
        } catch {
            // Try next key.
        }
    }

    return null;
}

function legalInitializeUser() {
    legalCurrentUser = legalReadCurrentUser();

    legalToken =
        sessionStorage.getItem("access_token") ??
        sessionStorage.getItem("token") ??
        sessionStorage.getItem("auth_token") ??
        "";

    legalCurrentRole = legalNormalizeRole(
        legalCurrentUser?.role?.value ??
        legalCurrentUser?.role ??
        legalCurrentUser?.user_role ??
        legalCurrentUser?.designation ??
        ""
    );

    const name = legalGetPersonName(legalCurrentUser) || "User";

    legalSetText("userName", name);
    legalSetText("userRole", legalCurrentRole || "User");

    const avatar = legalElement("userAvatar");

    if (avatar) {
        if (avatar.tagName === "IMG") {
            avatar.alt = name;
        } else {
            avatar.textContent = name.charAt(0).toUpperCase();
        }
    }

    legalApplyRoleVisibility();
}

function legalApplyRoleVisibility() {
    document.querySelectorAll("[data-role-visible]").forEach(element => {
        const roles = element.dataset.roleVisible
            .split(",")
            .map(legalNormalizeRole);

        const visible = roles.includes(legalCurrentRole);

        element.classList.toggle("hidden-section", !visible);

        if (!visible) {
            element.style.display = "none";
        } else {
            element.style.display = "";
        }
    });
}

/* ============================================================
   BOOTSTRAP MODALS
   ============================================================ */

function legalInitializeModals() {
    if (!window.bootstrap) return;

    const reviewElement = legalElement("reviewModal");
    const manualElement = legalElement("manualSectionModal");
    const toastElement = legalElement("appToast");

    if (reviewElement && legalCanReview()) {
        legalReviewModal = bootstrap.Modal.getOrCreateInstance(reviewElement);
    }

    if (manualElement) {
        legalManualModal = bootstrap.Modal.getOrCreateInstance(manualElement);
    }

    if (toastElement) {
        legalToast = bootstrap.Toast.getOrCreateInstance(toastElement, {
            delay: 3500
        });
    }
}

/* ============================================================
   FIR LOADING
   ============================================================ */

async function loadLegalFIRs() {
    const select = legalElement("firSelect");
    if (!select) return;

    select.innerHTML = `<option value="">Loading FIR records...</option>`;

    try {
        const response = await legalAPI("/api/firs");

        legalFIRRecords = legalArray(response);

        select.innerHTML = `<option value="">Select FIR</option>`;

        legalFIRRecords.forEach(fir => {
            const option = document.createElement("option");
            option.value = fir.id;
            option.textContent =
                `${legalGetFIRNumber(fir)} - ${legalGetCrimeType(fir)}`;

            select.appendChild(option);
        });

        if (legalSelectedFIR) {
            const exists = legalFIRRecords.some(
                fir => Number(fir.id) === Number(legalSelectedFIR.id)
            );

            if (!exists) legalSelectedFIR = null;
        }

        if (!legalSelectedFIR && legalFIRRecords.length) {
            select.value = String(legalFIRRecords[0].id);
            await handleLegalFIRSelection(select.value);
        } else if (legalSelectedFIR) {
            select.value = String(legalSelectedFIR.id);
        } else {
            legalResetFIRWorkspace();
        }

    } catch (error) {
        select.innerHTML = `<option value="">Unable to load FIR records</option>`;
        legalShowToast(`Unable to load FIR records: ${error.message}`, "danger");
    }
}

function legalResetFIRWorkspace() {
    legalSelectedFIR = null;
    legalSelectedProvision = null;
    legalMappedProvisions = [];

    legalSetText("workspaceFirNumber", "—");
    legalSetText("workspaceCrimeType", "—");
    legalSetText("workspaceStation", "—");
    legalSetText("workspaceInvestigator", "—");

    legalSetHTML(
        "firInformation",
        `<i class="bi bi-info-circle me-1"></i>No accessible FIR records found.`
    );

    legalSetHTML(
        "provisionSelect",
        `<option value="">Select a provision</option>`
    );

    legalSetHTML(
        "recommendationsContainer",
        legalEmptyState("bi-lightbulb", "No FIR selected", "Select an FIR to view related provisions.")
    );

    legalSetHTML(
        "provisionsContainer",
        legalEmptyState("bi-journal-text", "No provisions available", "Select an FIR first.")
    );

    legalRenderLinkedSections();
}

/* ============================================================
   SELECT FIR
   ============================================================ */

async function handleLegalFIRSelection(firId) {
    if (!firId) {
        legalResetFIRWorkspace();
        return;
    }

    const fir = legalFIRRecords.find(
        item => Number(item.id) === Number(firId)
    );

    if (!fir) {
        legalShowToast("Selected FIR was not found.", "warning");
        return;
    }

    legalSelectedFIR = fir;

    legalSetText("workspaceFirNumber", legalGetFIRNumber(fir));
    legalSetText("workspaceCrimeType", legalGetCrimeType(fir));
    legalSetText("workspaceStation", legalGetStationName(fir));

    const investigator =
        fir?.assigned_officer?.full_name ??
        fir?.assigned_officer?.name ??
        fir?.assigned_investigator?.full_name ??
        fir?.investigator_name ??
        "Not available";

    legalSetText("workspaceInvestigator", investigator);

    legalSetHTML(
        "firInformation",
        `<i class="bi bi-check-circle me-1 text-success"></i>
         Selected FIR: <strong>${legalEscape(legalGetFIRNumber(fir))}</strong>`
    );

    await Promise.allSettled([
        loadMappedLegalProvisions(fir),
        loadSelectedFIRLegalSections(fir.id)
    ]);

    legalRenderLinkedSections();
}

/* ============================================================
   PROVISIONS
   ============================================================ */

async function loadAllLegalProvisions() {
    try {
        const response = await legalAPI("/api/legal-provisions");
        legalProvisions = legalArray(response);

        legalUpdateOverview();
        legalRenderComparisonOptions();

    } catch (error) {
        legalProvisions = [];
        legalShowToast(`Unable to load provisions: ${error.message}`, "danger");
    }
}

async function loadMappedLegalProvisions(fir) {
    const crimeTypeId =
        typeof fir?.crime_type === "object"
            ? fir.crime_type?.id
            : fir?.crime_type_id;

    try {
        const endpoint = crimeTypeId
            ? `/api/crime-types/${encodeURIComponent(crimeTypeId)}/legal-provisions`
            : "/api/legal-provisions";

        const response = await legalAPI(endpoint);

        legalMappedProvisions = legalArray(response);

        if (!legalMappedProvisions.length && legalProvisions.length) {
            legalMappedProvisions = [...legalProvisions];
        }

        legalProvisionPage = 1;

        legalRenderActFilter();
        legalRenderProvisionSelect();
        legalRenderRelatedProvisions();
        legalRenderComparisonOptions();

    } catch (error) {
        legalMappedProvisions = [];
        legalRenderRelatedProvisions();

        legalShowToast(
            `Unable to load related legal provisions: ${error.message}`,
            "danger"
        );
    }
}

function legalRenderActFilter() {
    const select = legalElement("actFilter");
    if (!select) return;

    const previous = select.value;

    const acts = [
        ...new Set(
            legalMappedProvisions
                .map(item => item.act_name)
                .filter(Boolean)
        )
    ].sort();

    select.innerHTML = `<option value="">All Related Acts</option>`;

    acts.forEach(act => {
        const option = document.createElement("option");
        option.value = act;
        option.textContent = act;
        select.appendChild(option);
    });

    if (acts.includes(previous)) select.value = previous;
}

function legalGetFilteredProvisions() {
    const search = String(
        legalElement("provisionSearch")?.value ?? ""
    ).trim().toLowerCase();

    const act = legalElement("actFilter")?.value ?? "";

    const linkedIds = new Set(
        legalAllLinkedSections
            .filter(link =>
                legalSelectedFIR &&
                Number(link.fir_id) === Number(legalSelectedFIR.id)
            )
            .map(link => Number(link.legal_provision_id))
    );

    return legalMappedProvisions
        .filter(provision => {
            const matchesAct = !act || provision.act_name === act;

            const searchable = [
                provision.act_name,
                provision.section_number,
                provision.section_title,
                provision.meaning,
                provision.punishment
            ].join(" ").toLowerCase();

            return matchesAct && (!search || searchable.includes(search));
        })
        .map(provision => ({
            ...provision,
            _isLinked: linkedIds.has(Number(provision.id))
        }));
}

function legalRenderProvisionSelect() {
    const select = legalElement("provisionSelect");
    if (!select) return;

    const previous = select.value;
    const filtered = legalGetFilteredProvisions();

    select.innerHTML = `<option value="">Select a provision</option>`;

    filtered.filter(item => !item._isLinked).forEach(provision => {
        const option = document.createElement("option");
        option.value = provision.id;
        option.textContent = legalGetProvisionTitle(provision);
        select.appendChild(option);
    });

    if ([...select.options].some(option => option.value === previous)) {
        select.value = previous;
    } else {
        legalSelectedProvision = null;
        legalRenderSelectedProvisionInfo();
    }
}

function legalRenderSelectedProvisionInfo() {
    const container = legalElement("selectedProvisionInfo");
    if (!container) return;

    if (!legalSelectedProvision) {
        container.innerHTML = `
            <i class="bi bi-info-circle me-1"></i>
            Select a legal provision to preview its details.
        `;
        return;
    }

    const provision = legalSelectedProvision;

    container.innerHTML = `
        <div class="fw-bold mb-2">
            ${legalEscape(provision.act_name)}
            - Section ${legalEscape(provision.section_number)}
        </div>

        <div class="mb-2">
            <strong>${legalEscape(provision.section_title || "Title not available")}</strong>
        </div>

        <div class="mb-2">
            ${legalEscape(provision.meaning || "Meaning not available.")}
        </div>

        <div>
            <strong>Punishment:</strong>
            ${legalEscape(provision.punishment || "Not specified")}
        </div>
    `;
}

function legalRenderRelatedProvisions() {
    const container = legalElement("provisionsContainer");
    if (!container) return;

    if (!legalSelectedFIR) {
        container.innerHTML = legalEmptyState(
            "bi-journal-text",
            "Select an FIR first",
            "Related provisions will appear here."
        );

        legalRenderProvisionPagination(0);
        return;
    }

    const filtered = legalGetFilteredProvisions();
    const total = filtered.length;
    const totalPages = Math.ceil(total / LEGAL_PAGE_SIZE);

    legalSetText("availableCount", `${total} provisions`);

    legalSetText(
        "recommendationCount",
        `${legalMappedProvisions.length} mapped provision(s)`
    );

    const recommendations = legalElement("recommendationsContainer");

    if (recommendations) {
        recommendations.innerHTML = legalMappedProvisions.length
            ? `<div class="info-box">
                <i class="bi bi-lightbulb me-1"></i>
                Provisions displayed are based on the crime-type mapping returned by the database.
                Verify legal applicability before use.
               </div>`
            : legalEmptyState(
                "bi-lightbulb",
                "No mapped provisions",
                "No mapped legal provisions were returned."
            );
    }

    if (total === 0) {
        container.innerHTML = legalEmptyState(
            "bi-search",
            "No matching provisions",
            "Try another search keyword or Act filter."
        );

        legalRenderProvisionPagination(0);
        return;
    }

    // Keep current page within valid range.
    legalProvisionPage = Math.max(
        1,
        Math.min(legalProvisionPage, totalPages)
    );

    const start = (legalProvisionPage - 1) * LEGAL_PAGE_SIZE;
    const items = filtered.slice(start, start + LEGAL_PAGE_SIZE);

    container.innerHTML = items.map(provision => `
        <div class="provision-card ${provision._isLinked ? "selected" : ""}">
            <div class="d-flex justify-content-between align-items-start gap-2">
                <div class="flex-grow-1">
                    <div class="provision-heading">
                        ${legalEscape(provision.act_name)}
                        - Section ${legalEscape(provision.section_number)}
                    </div>

                    <div class="provision-meta">
                        ${legalEscape(provision.section_title || "Title not available")}
                    </div>
                </div>

                ${
                    provision._isLinked
                        ? `<span class="badge text-bg-success">Already Linked</span>`
                        : `<button type="button"
                            class="btn btn-outline-primary btn-sm"
                            data-select-provision="${legalEscape(provision.id)}">
                            Select
                           </button>`
                }
            </div>

            <div class="provision-meaning">
                ${legalEscape(provision.meaning || "Meaning not available.")}
            </div>

            ${
                provision.punishment
                    ? `<div class="small-muted mt-2">
                        <strong>Punishment:</strong>
                        ${legalEscape(provision.punishment)}
                       </div>`
                    : ""
            }
        </div>
    `).join("");

    legalRenderProvisionPagination(total);
}

function legalRenderProvisionPagination(total) {
    const pagination = legalElement("provisionsPagination");
    if (!pagination) return;

    const totalPages = Math.ceil(total / LEGAL_PAGE_SIZE);

    if (total === 0) {
        pagination.innerHTML = "";
        legalSetText("provisionsPageInfo", "No provisions found");
        return;
    }

    if (totalPages <= 1) {
        pagination.innerHTML = "";

        legalSetText(
            "provisionsPageInfo",
            `Showing 1–${total} of ${total} provisions`
        );

        return;
    }

    const start = (legalProvisionPage - 1) * LEGAL_PAGE_SIZE + 1;
    const end = Math.min(legalProvisionPage * LEGAL_PAGE_SIZE, total);

    legalSetText(
        "provisionsPageInfo",
        `Showing ${start}–${end} of ${total} provisions`
    );

    let html = `
        <li class="page-item ${legalProvisionPage === 1 ? "disabled" : ""}">
            <button type="button"
                class="page-link"
                data-provision-page="${legalProvisionPage - 1}">
                Previous
            </button>
        </li>
    `;

    for (let page = 1; page <= totalPages; page++) {
        html += `
            <li class="page-item ${page === legalProvisionPage ? "active" : ""}">
                <button type="button"
                    class="page-link"
                    data-provision-page="${page}">
                    ${page}
                </button>
            </li>
        `;
    }

    html += `
        <li class="page-item ${legalProvisionPage === totalPages ? "disabled" : ""}">
            <button type="button"
                class="page-link"
                data-provision-page="${legalProvisionPage + 1}">
                Next
            </button>
        </li>
    `;

    pagination.innerHTML = html;
}

/* ============================================================
   LOAD LINKED SECTIONS
   ============================================================ */

async function loadSelectedFIRLegalSections(firId) {
    try {
        const response = await legalAPI(
            `/api/firs/${encodeURIComponent(firId)}/legal-sections`
        );

        const fir = legalFIRRecords.find(
            item => Number(item.id) === Number(firId)
        );

        const records = legalArray(response).map(link => ({
            ...link,
            fir_number: legalGetFIRNumber(fir),
            station_name: legalGetStationName(fir)
        }));

        legalAllLinkedSections = legalAllLinkedSections.filter(
            link => Number(link.fir_id) !== Number(firId)
        );

        legalAllLinkedSections.push(...records);

        legalUpdateOverview();
        legalRenderLinkedSections();
        legalRenderActivityTimeline();
        legalUpdateApprovalJourney();

    } catch (error) {
        legalShowToast(
            `Unable to load linked legal sections: ${error.message}`,
            "danger"
        );
    }
}

async function loadAllLinkedLegalSections() {
    const results = await Promise.allSettled(
        legalFIRRecords.map(async fir => {
            const response = await legalAPI(
                `/api/firs/${encodeURIComponent(fir.id)}/legal-sections`
            );

            return {
                fir,
                records: legalArray(response)
            };
        })
    );

    const collected = [];

    results.forEach(result => {
        if (result.status !== "fulfilled") return;

        const { fir, records } = result.value;

        records.forEach(link => {
            collected.push({
                ...link,
                fir_number: legalGetFIRNumber(fir),
                station_name: legalGetStationName(fir)
            });
        });
    });

    legalAllLinkedSections = collected;

    legalUpdateOverview();
    legalRenderLinkedSections();
    legalRenderActivityTimeline();
    legalRenderReviewHistory();
    legalUpdateApprovalJourney();
}

/* ============================================================
   PENDING APPROVALS
   ============================================================ */

async function loadLegalPendingSections() {
    if (!legalCanReview()) {
        legalPendingSections = [];
        legalRenderPendingApprovals();
        legalRenderApprovalQueue();
        return;
    }

    try {
        const response = await legalAPI("/api/legal-sections/pending");

        legalPendingSections = legalArray(response)
            .filter(item =>
                String(item.review_status).toUpperCase() === "PROPOSED"
            )
            .map(item => {
                const fir = legalFIRRecords.find(
                    record => Number(record.id) === Number(item.fir_id)
                );

                return {
                    ...item,
                    fir_number: item.fir_number || legalGetFIRNumber(fir),
                    station_name: item.station_name || legalGetStationName(fir),
                    legal_provision: item.legal_provision ??
                        legalAllLinkedSections.find(
                            link => Number(link.id) === Number(item.id)
                        )?.legal_provision
                };
            });

        legalRenderPendingApprovals();
        legalRenderApprovalQueue();
        legalUpdateOverview();

    } catch (error) {
        legalPendingSections = [];
        legalRenderPendingApprovals();
        legalRenderApprovalQueue();

        legalShowToast(
            `Unable to load pending approvals: ${error.message}`,
            "danger"
        );
    }
}

/* ============================================================
   OVERVIEW
   ============================================================ */

function legalUpdateOverview() {
    const pending = legalAllLinkedSections.filter(
        link => String(link.review_status).toUpperCase() === "PROPOSED"
    ).length;

    const accepted = legalAllLinkedSections.filter(
        link => String(link.review_status).toUpperCase() === "ACCEPTED"
    ).length;

    const rejected = legalAllLinkedSections.filter(
        link => String(link.review_status).toUpperCase() === "REJECTED"
    ).length;

    legalSetText("statAvailableProvisions", legalProvisions.length);
    legalSetText("statFirSections", legalAllLinkedSections.length);
    legalSetText("statPending", pending);
    legalSetText("statAccepted", accepted);
    legalSetText("statRejected", rejected);

    legalSetText(
        "statInvestigatorFirs",
        legalCurrentRole === "INVESTIGATOR" ? legalFIRRecords.length : "—"
    );

    if (legalCurrentRole === "INVESTIGATOR") {
        legalSetText("statInvestigatorSections", legalAllLinkedSections.length);
    }

    legalSetText(
        "pendingApprovalsCount",
        `${legalPendingSections.length} Pending`
    );
}

/* ============================================================
   ADD LEGAL SECTION
   ============================================================ */

async function handleAddLegalSection(event) {
    event?.preventDefault();

    if (!legalCanAdd()) {
        legalShowToast("You do not have permission to add legal sections.", "danger");
        return;
    }

    if (!legalSelectedFIR) {
        legalShowToast("Please select an FIR first.", "warning");
        return;
    }

    const provisionId = Number(legalElement("provisionSelect")?.value);

    if (!provisionId) {
        legalShowToast("Please select a legal provision.", "warning");
        return;
    }

    const provision = legalMappedProvisions.find(
        item => Number(item.id) === provisionId
    );

    if (!provision) {
        legalShowToast("Selected legal provision is unavailable.", "warning");
        return;
    }

    const duplicate = legalAllLinkedSections.some(link =>
        Number(link.fir_id) === Number(legalSelectedFIR.id) &&
        Number(link.legal_provision_id) === provisionId
    );

    if (duplicate) {
        legalShowToast("This provision is already linked to the selected FIR.", "warning");
        return;
    }

    const button = legalElement("btnAddSection");

    if (button) {
        button.disabled = true;
        button.dataset.originalHtml = button.innerHTML;
        button.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> Adding...`;
    }

    try {
        await legalAPI(
            `/api/firs/${encodeURIComponent(legalSelectedFIR.id)}/legal-sections`,
            {
                method: "POST",
                body: JSON.stringify({
                    legal_provision_id: provisionId,
                    remarks: legalElement("sectionRemarks")?.value?.trim() || null
                })
            }
        );

        const remarks = legalElement("sectionRemarks");
        if (remarks) remarks.value = "";

        legalShowToast(
            legalCurrentRole === "ADMIN"
                ? "Legal section added and accepted."
                : "Legal section proposal submitted successfully.",
            "success"
        );

        await refreshLegalManagementData();

    } catch (error) {
        legalShowToast(`Unable to add legal section: ${error.message}`, "danger");
    } finally {
        if (button) {
            button.disabled = false;
            button.innerHTML = button.dataset.originalHtml ||
                `<i class="bi bi-plus-lg me-1"></i> Add Section`;
        }
    }
}

/* ============================================================
   LINKED SECTIONS TABLE
   ============================================================ */

function legalGetVisibleLinkedSections() {
    let records = [...legalAllLinkedSections];

    if (legalSelectedFIR) {
        records = records.filter(
            link => Number(link.fir_id) === Number(legalSelectedFIR.id)
        );
    }

    if (legalState.linkedStatus !== "ALL") {
        records = records.filter(
            link => String(link.review_status).toUpperCase() === legalState.linkedStatus
        );
    }

    return records.sort(
        (a, b) => new Date(b.created_at || 0) - new Date(a.created_at || 0)
    );
}

function legalRenderLinkedSections() {
    const tbody = legalElement("legalSectionsTable");
    if (!tbody) return;

    const records = legalGetVisibleLinkedSections();

    legalSetText("linkedCount", `${records.length} Sections`);

    if (!records.length) {
        tbody.innerHTML = `
            <tr>
                <td colspan="7">
                    ${legalEmptyState(
                        "bi-file-earmark-text",
                        "No linked legal sections",
                        "No legal sections match the current FIR and filters."
                    )}
                </td>
            </tr>
        `;
        return;
    }

    tbody.innerHTML = records.map(link => {
        const provision = legalGetProvision(link);
        const status = String(link.review_status ?? "PROPOSED").toUpperCase();

        const reviewer = legalGetReviewerName(link);
        const proposer = legalGetProposerName(link);

        const reviewInfo = status === "PROPOSED"
            ? "Awaiting authorized review"
            : `${legalEscape(reviewer)}<br>
               <span class="small-muted">${legalEscape(legalFormatDate(link.reviewed_at))}</span>`;

        return `
            <tr>
                <td>
                    <strong>${legalEscape(link.fir_number || `FIR #${link.fir_id}`)}</strong>
                    <div class="small-muted">${legalEscape(link.station_name || "")}</div>
                </td>

                <td>
                    <strong>${legalEscape(provision?.act_name || "Unknown Act")}</strong>
                    <div class="small-muted">
                        Section ${legalEscape(provision?.section_number || "N/A")}
                    </div>
                </td>

                <td>
                    ${legalEscape(provision?.section_title || "Title not available")}

                    ${
                        link.remarks
                            ? `<div class="small-muted mt-1">Proposal: ${legalEscape(link.remarks)}</div>`
                            : ""
                    }

                    ${
                        link.review_remarks
                            ? `<div class="small-muted mt-1">Review: ${legalEscape(link.review_remarks)}</div>`
                            : ""
                    }
                </td>

                <td>${legalEscape(proposer)}</td>
                <td>${legalStatusBadge(status)}</td>
                <td>${reviewInfo}</td>

                <td>
                    ${
                        status === "PROPOSED" && legalCanReview()
                            ? `<button type="button"
                                class="btn btn-outline-primary btn-sm"
                                data-review-link="${legalEscape(link.id)}">
                                Review
                               </button>`
                            : `<span class="small-muted">${status === "PROPOSED" ? "Pending" : "Completed"}</span>`
                    }
                </td>
            </tr>
        `;
    }).join("");
}

/* ============================================================
   FIND RECORD
   ============================================================ */

function legalFindLink(linkId) {
    const id = Number(linkId);

    if (!Number.isInteger(id) || id <= 0) return null;

    return legalAllLinkedSections.find(
        link => Number(link.id) === id
    ) || legalPendingSections.find(
        link => Number(link.id) === id
    ) || null;
}

/* ============================================================
   OPEN REVIEW MODAL - FIXED
   ============================================================ */

function legalOpenReviewModal(linkId, decision = null) {
    if (!legalCanReview()) {
        legalShowToast("You do not have permission to review legal sections.", "danger");
        return;
    }

    const id = Number(linkId);

    if (!Number.isInteger(id) || id <= 0) {
        legalShowToast("Invalid legal-section record ID.", "danger");
        return;
    }

    const link = legalFindLink(id);

    if (!link) {
        legalShowToast(
            "Legal-section record was not found. Refresh the pending queue and try again.",
            "warning"
        );
        return;
    }

    if (String(link.review_status).toUpperCase() !== "PROPOSED") {
        legalShowToast("This proposal has already been reviewed.", "warning");
        return;
    }

    legalCurrentReviewLink = link;
    legalCurrentReviewDecision = decision;

    // CRITICAL: set both .value and .textContent.
    legalSetReviewLinkId(id);

    const provision = legalGetProvision(link);

    legalSetText(
        "reviewSectionInfo",
        `${link.fir_number || `FIR #${link.fir_id}`} | ${legalGetProvisionTitle(provision)}`
    );

    const remarks = legalElement("reviewRemarks");
    if (remarks) remarks.value = "";

    if (!legalReviewModal) {
        const modalElement = legalElement("reviewModal");

        if (modalElement && window.bootstrap) {
            legalReviewModal = bootstrap.Modal.getOrCreateInstance(modalElement);
        }
    }

    if (!legalReviewModal) {
        legalShowToast("Review modal could not be initialized.", "danger");
        return;
    }

    legalReviewModal.show();
}

/* ============================================================
   SUBMIT ACCEPT / REJECT - FIXED
   ============================================================ */

async function submitLegalReview(status) {
    if (!legalCanReview()) {
        legalShowToast("You do not have permission to review legal sections.", "danger");
        return;
    }

    const normalizedStatus = String(status ?? "").toUpperCase();

    if (!["ACCEPTED", "REJECTED"].includes(normalizedStatus)) {
        legalShowToast("Invalid review decision.", "danger");
        return;
    }

    // Read ID from the form element, dataset, text or current record.
    const linkId = legalGetReviewLinkId();

    if (!linkId) {
        legalShowToast("Invalid legal-section record ID. Please reopen the review.", "danger");
        return;
    }

    const link = legalFindLink(linkId) || legalCurrentReviewLink;

    if (!link || Number(link.id) !== Number(linkId)) {
        legalShowToast("Legal-section record not found. Refresh and try again.", "warning");
        return;
    }

    if (String(link.review_status).toUpperCase() !== "PROPOSED") {
        legalShowToast("This proposal is no longer pending.", "warning");
        legalReviewModal?.hide();
        return;
    }

    const buttonId = normalizedStatus === "ACCEPTED"
        ? "btnAccept"
        : "btnReject";

    const button = legalElement(buttonId);

    const originalHtml = button?.innerHTML;

    if (button) {
        button.disabled = true;
        button.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> Processing...`;
    }

    try {
        const remarks =
            legalElement("reviewRemarks")?.value?.trim() || null;

        const endpoint =
            `/api/firs/${encodeURIComponent(link.fir_id)}` +
            `/legal-sections/${encodeURIComponent(linkId)}/review`;

        await legalAPI(endpoint, {
            method: "PATCH",
            body: JSON.stringify({
                review_status: normalizedStatus,
                remarks: remarks
            })
        });

        legalReviewModal?.hide();

        legalCurrentReviewLink = null;
        legalCurrentReviewDecision = null;

        legalShowToast(
            normalizedStatus === "ACCEPTED"
                ? "Legal section accepted successfully."
                : "Legal section rejected successfully.",
            "success"
        );

        await refreshLegalManagementData();

    } catch (error) {
        legalShowToast(`Unable to submit review: ${error.message}`, "danger");
    } finally {
        if (button) {
            button.disabled = false;
            button.innerHTML = originalHtml ||
                (normalizedStatus === "ACCEPTED" ? "Accept" : "Reject");
        }
    }
}

/* ============================================================
   PENDING APPROVAL CARDS
   ============================================================ */

function legalRenderPendingApprovals() {
    const container = legalElement("pendingApprovalsContainer");
    if (!container) return;

    legalSetText(
        "pendingApprovalsCount",
        `${legalPendingSections.length} Pending`
    );

    if (!legalCanReview()) {
        container.innerHTML = legalEmptyState(
            "bi-lock",
            "Review access restricted",
            "Your role cannot review legal proposals."
        );
        return;
    }

    if (!legalPendingSections.length) {
        container.innerHTML = legalEmptyState(
            "bi-check-circle",
            "No pending approvals",
            "There are currently no pending proposals in your authorized scope."
        );
        return;
    }

    container.innerHTML = legalPendingSections.map(link => {
        const provision = legalGetProvision(link);

        return `
            <article class="approval-card">

                <div class="d-flex justify-content-between align-items-start flex-wrap gap-2">
                    <div>
                        <div class="approval-card-title">
                            ${legalEscape(link.fir_number || `FIR #${link.fir_id}`)}
                        </div>

                        <div class="approval-card-meta">
                            ${legalEscape(link.station_name || "Station not available")}
                            · ${legalEscape(legalFormatDate(link.created_at))}
                        </div>
                    </div>

                    ${legalStatusBadge("PROPOSED")}
                </div>

                <div class="approval-card-description">
                    <strong>${legalEscape(provision?.act_name || "Unknown Act")}</strong>
                    - Section ${legalEscape(provision?.section_number || "N/A")}
                    <br>
                    ${legalEscape(provision?.section_title || "Title not available")}
                </div>

                <div class="review-detail-box">
                    <div>
                        <strong>Proposed By:</strong>
                        ${legalEscape(legalGetProposerName(link))}
                    </div>

                    <div class="mt-1">
                        <strong>Proposal Remarks:</strong>
                        ${legalEscape(link.remarks || "No remarks provided")}
                    </div>
                </div>

                <div class="approval-card-actions">

                    <button type="button"
                        class="btn btn-success btn-sm"
                        data-review-accept="${legalEscape(link.id)}">
                        <i class="bi bi-check-circle me-1"></i> Accept
                    </button>

                    <button type="button"
                        class="btn btn-danger btn-sm"
                        data-review-reject="${legalEscape(link.id)}">
                        <i class="bi bi-x-circle me-1"></i> Reject
                    </button>

                    <button type="button"
                        class="btn btn-outline-secondary btn-sm"
                        data-review-link="${legalEscape(link.id)}">
                        <i class="bi bi-chat-left-text me-1"></i> Review with Remarks
                    </button>

                </div>
            </article>
        `;
    }).join("");
}

/* ============================================================
   APPROVAL WORKLOAD QUEUE
   ============================================================ */

function legalRenderApprovalQueue() {
    const container = legalElement("approvalQueueContainer");
    if (!container) return;

    if (!legalCanReview()) {
        container.innerHTML = legalEmptyState(
            "bi-lock",
            "Restricted",
            "Review queue is available to authorized reviewers."
        );
        return;
    }

    const records = [...legalPendingSections];

    records.sort((a, b) => {
        const first = new Date(a.created_at || 0).getTime();
        const second = new Date(b.created_at || 0).getTime();

        return legalState.queueSort === "NEWEST"
            ? second - first
            : first - second;
    });

    if (!records.length) {
        container.innerHTML = legalEmptyState(
            "bi-list-check",
            "Queue is clear",
            "There are no pending legal proposals."
        );
        return;
    }

    container.innerHTML = records.map(link => {
        const provision = legalGetProvision(link);

        const created = new Date(link.created_at || 0);

        const age = Number.isNaN(created.getTime())
            ? "Age unavailable"
            : `${Math.max(0, Math.floor((Date.now() - created.getTime()) / 86400000))} day(s) pending`;

        return `
            <div class="queue-item">
                <div class="d-flex justify-content-between align-items-start flex-wrap gap-2">
                    <div>
                        <div class="fw-bold">
                            ${legalEscape(link.fir_number || `FIR #${link.fir_id}`)}
                        </div>

                        <div class="small-muted">
                            ${legalEscape(provision?.act_name || "Unknown Act")}
                            - Section ${legalEscape(provision?.section_number || "N/A")}
                        </div>

                        <div class="small-muted">
                            ${legalEscape(link.station_name || "Station not available")}
                        </div>
                    </div>

                    <span class="badge text-bg-warning">${legalEscape(age)}</span>
                </div>

                <div class="d-flex flex-wrap gap-2 mt-3">
                    <button type="button"
                        class="btn btn-success btn-sm"
                        data-review-accept="${legalEscape(link.id)}">
                        Accept
                    </button>

                    <button type="button"
                        class="btn btn-danger btn-sm"
                        data-review-reject="${legalEscape(link.id)}">
                        Reject
                    </button>
                </div>
            </div>
        `;
    }).join("");
}

/* ============================================================
   REVIEW HISTORY
   ============================================================ */

function legalGetReviewedSections() {
    let records = legalAllLinkedSections.filter(link => {
        const status = String(link.review_status).toUpperCase();
        return status === "ACCEPTED" || status === "REJECTED";
    });

    if (legalState.reviewedStatus !== "ALL") {
        records = records.filter(
            link => String(link.review_status).toUpperCase() === legalState.reviewedStatus
        );
    }

    return records.sort(
        (a, b) => new Date(b.reviewed_at || b.created_at || 0) -
                  new Date(a.reviewed_at || a.created_at || 0)
    );
}

function legalRenderReviewHistory() {
    const tbody = legalElement("reviewedLegalSectionsTable");
    if (!tbody) return;

    if (!legalCanReview()) {
        tbody.innerHTML = `<tr><td colspan="7">Review history access restricted.</td></tr>`;
        return;
    }

    const records = legalGetReviewedSections();

    legalSetText("reviewedSectionsCount", `${records.length} Records`);

    if (!records.length) {
        tbody.innerHTML = `
            <tr>
                <td colspan="7">
                    ${legalEmptyState(
                        "bi-journal-check",
                        "No review history",
                        "Accepted and rejected records will appear here."
                    )}
                </td>
            </tr>
        `;
        return;
    }

    tbody.innerHTML = records.map(link => {
        const provision = legalGetProvision(link);
        const status = String(link.review_status).toUpperCase();

        return `
            <tr>
                <td>
                    <strong>${legalEscape(link.fir_number || `FIR #${link.fir_id}`)}</strong>
                    <div class="small-muted">${legalEscape(link.station_name || "")}</div>
                </td>

                <td>
                    ${legalEscape(provision?.act_name || "Unknown Act")}
                    <div class="small-muted">
                        Section ${legalEscape(provision?.section_number || "N/A")}
                    </div>
                </td>

                <td>${legalEscape(legalGetProposerName(link))}</td>

                <td>
                    <span class="history-status ${status.toLowerCase()}">
                        ${legalEscape(status)}
                    </span>
                </td>

                <td>${legalEscape(legalGetReviewerName(link))}</td>

                <td>${legalEscape(link.review_remarks || "No review remarks")}</td>

                <td>${legalEscape(legalFormatDate(link.reviewed_at))}</td>
            </tr>
        `;
    }).join("");
}

/* ============================================================
   ACTIVITY TIMELINE
   ============================================================ */

function legalRenderActivityTimeline() {
    const container = legalElement("legalActivityTimeline");
    if (!container) return;

    const records = [...legalAllLinkedSections].sort(
        (a, b) => new Date(b.reviewed_at || b.created_at || 0) -
                  new Date(a.reviewed_at || a.created_at || 0)
    );

    if (!records.length) {
        container.innerHTML = legalEmptyState(
            "bi-clock-history",
            "No legal activity",
            "No legal-section records are available."
        );
        return;
    }

    container.innerHTML = records.slice(0, 30).map(link => {
        const provision = legalGetProvision(link);
        const status = String(link.review_status).toUpperCase();

        let action;

        if (status === "ACCEPTED") {
            action = link.reviewed_at
                ? "Legal section accepted"
                : "Legal section directly accepted";
        } else if (status === "REJECTED") {
            action = "Legal section rejected";
        } else {
            action = "Legal section proposed";
        }

        const actor = status === "PROPOSED"
            ? legalGetProposerName(link)
            : legalGetReviewerName(link);

        return `
            <div class="timeline-item">
                <div class="timeline-dot"></div>

                <div class="timeline-title">${legalEscape(action)}</div>

                <div class="timeline-meta">
                    FIR: ${legalEscape(link.fir_number || `FIR #${link.fir_id}`)}
                    · ${legalEscape(provision?.act_name || "Unknown Act")}
                    · Section ${legalEscape(provision?.section_number || "N/A")}
                </div>

                <div class="timeline-meta">
                    ${legalEscape(actor)}
                    · ${legalEscape(legalFormatDate(link.reviewed_at || link.created_at))}
                </div>

                ${
                    link.review_remarks
                        ? `<div class="small-muted mt-1">
                            Review remarks: ${legalEscape(link.review_remarks)}
                           </div>`
                        : ""
                }
            </div>
        `;
    }).join("");
}

/* ============================================================
   SANKEY CHART
   Requires ECharts to be loaded in HTML.
   ============================================================ */

function legalUpdateApprovalJourney() {
    const container = legalElement("legalApprovalSankey");
    if (!container) return;

    if (typeof echarts === "undefined") {
        container.innerHTML = legalEmptyState(
            "bi-exclamation-circle",
            "Chart library unavailable",
            "ECharts could not be loaded."
        );
        return;
    }

    if (!legalSankeyChart) {
        legalSankeyChart = echarts.init(container);
    }

    const counts = {
        proposed: 0,
        accepted: 0,
        rejected: 0
    };

    legalAllLinkedSections.forEach(link => {
        const status = String(link.review_status).toUpperCase();

        if (status === "PROPOSED") counts.proposed++;
        if (status === "ACCEPTED") counts.accepted++;
        if (status === "REJECTED") counts.rejected++;
    });

    const total = legalAllLinkedSections.length;

    if (!total) {
        legalSankeyChart.clear();

        legalSankeyChart.setOption({
            title: {
                text: "No legal-section records available",
                left: "center",
                top: "middle",
                textStyle: {
                    fontSize: 13,
                    color: "#718096"
                }
            }
        });

        return;
    }

    const nodes = [
        { name: "Legal Sections", value: total },
        { name: "Proposed", value: counts.proposed },
        { name: "Accepted", value: counts.accepted },
        { name: "Rejected", value: counts.rejected }
    ];

    const links = [];

    if (counts.proposed) {
        links.push({
            source: "Legal Sections",
            target: "Proposed",
            value: counts.proposed
        });
    }

    if (counts.accepted) {
        links.push({
            source: "Legal Sections",
            target: "Accepted",
            value: counts.accepted
        });
    }

    if (counts.rejected) {
        links.push({
            source: "Legal Sections",
            target: "Rejected",
            value: counts.rejected
        });
    }

    legalSankeyChart.setOption({
        tooltip: {
            trigger: "item",
            formatter: params => {
                if (params.dataType === "edge") {
                    return `${legalEscape(params.data.source)}
                        → ${legalEscape(params.data.target)}
                        <br>Records: <strong>${params.data.value}</strong>`;
                }

                return `${legalEscape(params.name)}
                    <br>Records: <strong>${params.value ?? 0}</strong>`;
            }
        },

        series: [{
            type: "sankey",
            left: "4%",
            right: "15%",
            top: "6%",
            bottom: "6%",
            data: nodes,
            links,
            nodeWidth: 24,
            nodeGap: 25,
            layoutIterations: 32,
            emphasis: {
                focus: "adjacency"
            },
            label: {
                color: "#34465e",
                fontSize: 12,
                fontWeight: 600
            },
            lineStyle: {
                color: "gradient",
                curveness: 0.5,
                opacity: 0.4
            }
        }]
    }, true);
}

/* ============================================================
   COMPARISON
   ============================================================ */

function legalRenderComparisonOptions() {
    const select = legalElement("comparisonSectionSelect");
    if (!select) return;

    const previous = [...select.selectedOptions].map(option => option.value);

    const source = legalProvisions.length
        ? legalProvisions
        : legalMappedProvisions;

    select.innerHTML = "";

    source.forEach(provision => {
        const option = document.createElement("option");
        option.value = provision.id;
        option.textContent = legalGetProvisionTitle(provision);
        option.selected = previous.includes(String(provision.id));

        select.appendChild(option);
    });
}

function legalCompareSections() {
    const select = legalElement("comparisonSectionSelect");
    const tbody = legalElement("comparisonResultBody");

    if (!select || !tbody) return;

    const ids = [...select.selectedOptions]
        .map(option => Number(option.value))
        .filter(Boolean);

    if (ids.length < 2) {
        legalShowToast("Select at least two legal provisions to compare.", "warning");
        return;
    }

    const source = new Map();

    [...legalProvisions, ...legalMappedProvisions].forEach(item => {
        source.set(Number(item.id), item);
    });

    const selected = ids.map(id => source.get(id)).filter(Boolean);

    if (selected.length < 2) {
        legalShowToast("Selected legal provisions are unavailable.", "warning");
        return;
    }

    const fields = [
        ["Act Name", "act_name"],
        ["Section Number", "section_number"],
        ["Section Title", "section_title"],
        ["Meaning", "meaning"],
        ["Punishment", "punishment"],
        ["Effective From", "effective_from"],
        ["Effective Until", "effective_until"],
        ["Active", "is_active"]
    ];

    const header = `
        <tr>
            <th>Comparison Field</th>
            ${selected.map((item, index) => `
                <th>
                    Provision ${index + 1}<br>
                    <span class="small-muted">${legalEscape(legalGetProvisionTitle(item))}</span>
                </th>
            `).join("")}
        </tr>
    `;

    const rows = fields.map(([label, key]) => `
        <tr>
            <th>${legalEscape(label)}</th>
            ${selected.map(item => {
                let value = item[key];

                if (key === "is_active") {
                    value = value ? "Active" : "Inactive";
                }

                if (key.startsWith("effective_")) {
                    value = legalFormatDateOnly(value);
                }

                return `<td>${legalEscape(value ?? "Not specified")}</td>`;
            }).join("")}
        </tr>
    `).join("");

    const table = legalElement("comparisonResultTable");

    if (table) {
        const thead = table.querySelector("thead");
        if (thead) thead.innerHTML = header;
    }

    tbody.innerHTML = rows;
}

/* ============================================================
   MANUAL ENTRY
   ============================================================ */

function legalOpenManualModal() {
    if (!legalSelectedFIR) {
        legalShowToast("Select an FIR first.", "warning");
        return;
    }

    if (legalManualModal) {
        legalManualModal.show();
    }
}

/* ============================================================
   FILTERS
   ============================================================ */

function legalApplyProvisionFilters() {
    legalProvisionPage = 1;
    legalRenderProvisionSelect();
    legalRenderRelatedProvisions();
}

function legalApplyLinkedFilter(status) {
    legalState.linkedStatus = status || "ALL";

    const filter = legalElement("linkedStatusFilter");
    if (filter) filter.value = legalState.linkedStatus;

    legalRenderLinkedSections();
}

function legalClearFilters() {
    legalState.linkedStatus = "ALL";

    const filter = legalElement("linkedStatusFilter");
    if (filter) filter.value = "ALL";

    legalRenderLinkedSections();
}

/* ============================================================
   APPROVAL TAB SWITCHING
   ============================================================ */

function legalSwitchApprovalTab(tab) {
    const pending = legalElement("approvalPendingContent");
    const history = legalElement("approvalHistoryContent");

    const pendingButton = legalElement("btnPendingApprovalTab");
    const historyButton = legalElement("btnApprovalHistoryTab");

    pending?.classList.toggle("active", tab === "pending");
    history?.classList.toggle("active", tab === "history");

    pendingButton?.classList.toggle("active", tab === "pending");
    historyButton?.classList.toggle("active", tab === "history");

    if (tab === "history") {
        legalRenderReviewHistory();
    } else {
        legalRenderPendingApprovals();
    }
}

/* ============================================================
   EVENTS
   ============================================================ */

function legalInitializeEvents() {
    legalElement("firSelect")?.addEventListener("change", event => {
        handleLegalFIRSelection(event.target.value);
    });

    legalElement("btnRefresh")?.addEventListener("click", async () => {
        await refreshLegalManagementData();
        legalShowToast("Legal management data refreshed.", "success");
    });

    legalElement("legalSectionForm")?.addEventListener(
        "submit",
        handleAddLegalSection
    );

    legalElement("provisionSearch")?.addEventListener(
        "input",
        legalApplyProvisionFilters
    );

    legalElement("actFilter")?.addEventListener(
        "change",
        legalApplyProvisionFilters
    );

    legalElement("provisionSelect")?.addEventListener("change", event => {
        const id = Number(event.target.value);

        legalSelectedProvision = legalMappedProvisions.find(
            item => Number(item.id) === id
        ) || null;

        legalRenderSelectedProvisionInfo();
    });

    legalElement("provisionsContainer")?.addEventListener("click", event => {
        const button = event.target.closest("[data-select-provision]");
        if (!button) return;

        const id = Number(button.dataset.selectProvision);
        const select = legalElement("provisionSelect");

        if (!select) return;

        select.value = String(id);

        legalSelectedProvision = legalMappedProvisions.find(
            item => Number(item.id) === id
        ) || null;

        legalRenderSelectedProvisionInfo();
    });

    legalElement("provisionsPagination")?.addEventListener("click", event => {
    const button = event.target.closest("[data-provision-page]");

    if (!button || button.closest(".disabled")) return;

    const page = Number(button.dataset.provisionPage);

    const totalPages = Math.ceil(
        legalGetFilteredProvisions().length / LEGAL_PAGE_SIZE
    );

    if (!Number.isInteger(page) || page < 1 || page > totalPages) {
        return;
    }

    legalProvisionPage = page;

    legalRenderRelatedProvisions();
});

    legalElement("linkedStatusFilter")?.addEventListener("change", event => {
        legalApplyLinkedFilter(event.target.value);
    });

    legalElement("btnClearLegalFilters")?.addEventListener(
        "click",
        legalClearFilters
    );

    legalElement("legalSectionsTable")?.addEventListener("click", event => {
        const button = event.target.closest("[data-review-link]");
        if (!button) return;

        legalOpenReviewModal(button.dataset.reviewLink);
    });

    // Pending approval cards: Accept, Reject and Review buttons.
    legalElement("pendingApprovalsContainer")?.addEventListener("click", event => {
        const accept = event.target.closest("[data-review-accept]");
        const reject = event.target.closest("[data-review-reject]");
        const review = event.target.closest("[data-review-link]");

        if (accept) {
            legalOpenReviewModal(accept.dataset.reviewAccept, "ACCEPTED");
        } else if (reject) {
            legalOpenReviewModal(reject.dataset.reviewReject, "REJECTED");
        } else if (review) {
            legalOpenReviewModal(review.dataset.reviewLink);
        }
    });

    legalElement("approvalQueueContainer")?.addEventListener("click", event => {
        const accept = event.target.closest("[data-review-accept]");
        const reject = event.target.closest("[data-review-reject]");

        if (accept) {
            legalOpenReviewModal(accept.dataset.reviewAccept, "ACCEPTED");
        } else if (reject) {
            legalOpenReviewModal(reject.dataset.reviewReject, "REJECTED");
        }
    });

    legalElement("btnAccept")?.addEventListener("click", () => {
        submitLegalReview("ACCEPTED");
    });

    legalElement("btnReject")?.addEventListener("click", () => {
        submitLegalReview("REJECTED");
    });

    legalElement("btnRefreshPending")?.addEventListener("click", async () => {
        await loadLegalPendingSections();
        legalShowToast("Pending approvals refreshed.", "success");
    });

    legalElement("approvalQueueSort")?.addEventListener("change", event => {
        legalState.queueSort = event.target.value;
        legalRenderApprovalQueue();
    });

    legalElement("reviewedStatusFilter")?.addEventListener("change", event => {
        legalState.reviewedStatus = event.target.value;
        legalRenderReviewHistory();
    });

    legalElement("btnCompareSections")?.addEventListener(
        "click",
        legalCompareSections
    );

    legalElement("btnOpenManualSection")?.addEventListener(
        "click",
        legalOpenManualModal
    );

    legalElement("btnPendingApprovalTab")?.addEventListener("click", () => {
        legalSwitchApprovalTab("pending");
    });

    legalElement("btnApprovalHistoryTab")?.addEventListener("click", () => {
        legalSwitchApprovalTab("history");
    });


    window.addEventListener("resize", () => {
        legalSankeyChart?.resize();
    });
}

/* ============================================================
   REFRESH
   ============================================================ */

async function refreshLegalManagementData() {
    if (legalLoading) return;

    legalLoading = true;

    try {
        await loadLegalFIRs();

        await loadAllLegalProvisions();

        await loadAllLinkedLegalSections();

        if (legalCanReview()) {
            await loadLegalPendingSections();
        } else {
            legalPendingSections = [];
            legalRenderPendingApprovals();
            legalRenderApprovalQueue();
        }

        legalUpdateOverview();
        legalRenderLinkedSections();
        legalRenderReviewHistory();
        legalRenderActivityTimeline();
        legalUpdateApprovalJourney();

        if (legalSelectedFIR) {
            const select = legalElement("firSelect");
            if (select) select.value = String(legalSelectedFIR.id);

            await handleLegalFIRSelection(legalSelectedFIR.id);
        }

    } catch (error) {
        legalShowToast(
            `Unable to refresh legal management: ${error.message}`,
            "danger"
        );
    } finally {
        legalLoading = false;
    }
}

/* ============================================================
   INITIALIZATION
   ============================================================ */

async function initializeLegalManagement() {
    legalInitializeUser();

    legalInitializeModals();

    legalInitializeEvents();

    if (!legalCurrentUser || !legalToken) {
        legalShowToast("User session not found. Please login again.", "danger");
        return;
    }

    await refreshLegalManagementData();

    if (legalCanReview()) {
        legalSwitchApprovalTab("pending");
    }
}

/* ============================================================
   START
   ============================================================ */

document.addEventListener("DOMContentLoaded", () => {
    initializeLegalManagement();
});