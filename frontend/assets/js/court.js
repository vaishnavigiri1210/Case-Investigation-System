
"use strict";

/* =========================================================
   COURT TRACKING - FRONTEND
   API: /api/court
   Authentication: sessionStorage access_token
   ========================================================= */

const API_BASE = window.location.origin;
const COURT_API = `${API_BASE}/api/court`;

let courtCases = [];
let selectedCase = null;
let selectedCaseId = null;
let caseHearings = [];
let caseAttendance = [];
let caseDocuments = [];
let caseFirs = [];
let firOptions = [];

const modalInstances = {};

document.addEventListener("DOMContentLoaded", () => {
    initializeCourtPage();
});

async function initializeCourtPage() {
    const token = sessionStorage.getItem("access_token");

    if (!token) {
        window.location.href = "/pages/login.html";
        return;
    }

    initializeModals();
    attachEventListeners();

    await loadCourtDashboard();
    await loadCourtCases();
}

/* -------------------- COMMON HELPERS -------------------- */

function initializeModals() {
    [
        "caseModal",
        "hearingModal",
        "attendanceModal",
        "documentModal",
        "firMappingModal"
    ].forEach(id => {
        const element = document.getElementById(id);
        if (element) {
            modalInstances[id] = new bootstrap.Modal(element);
        }
    });
}

function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, character => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[character]);
}

function formatDate(value) {
    if (!value) return "—";

    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return escapeHtml(value);

    return date.toLocaleDateString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric"
    });
}

function formatDateTime(value) {
    if (!value) return "—";

    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return escapeHtml(value);

    return date.toLocaleString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit"
    });
}

function formatEnum(value) {
    if (!value) return "—";

    return String(value)
        .toLowerCase()
        .split("_")
        .map(word => word.charAt(0).toUpperCase() + word.slice(1))
        .join(" ");
}

function statusClass(value) {
    const status = String(value || "").toUpperCase();

    if (["DISPOSED", "COMPLETED", "PRESENT", "SERVED", "CONVICTED"].includes(status)) {
        return "status-success";
    }

    if (["PENDING_FILING", "SCHEDULED", "ISSUED", "NOT_RECORDED"].includes(status)) {
        return "status-pending";
    }

    if (["UNDER_TRIAL", "FILED", "POSTPONED", "TRANSFERRED"].includes(status)) {
        return "status-active";
    }

    if (["CANCELLED", "ABSENT", "NOT_SERVED", "WITHDRAWN", "CLOSED"].includes(status)) {
        return "status-danger";
    }

    return "status-neutral";
}

function statusBadge(value) {
    return `<span class="status-pill ${statusClass(value)}">${escapeHtml(formatEnum(value))}</span>`;
}

function showAlert(message, type = "success") {
    const container = document.getElementById("pageAlert");
    if (!container) return;

    const alertId = `alert-${Date.now()}`;

    container.innerHTML = `
        <div id="${alertId}" class="alert alert-${escapeHtml(type)} alert-dismissible fade show shadow-sm" role="alert">
            ${escapeHtml(message)}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        </div>
    `;

    window.setTimeout(() => {
        const element = document.getElementById(alertId);
        if (element) bootstrap.Alert.getOrCreateInstance(element).close();
    }, 4500);
}

function setLoading(elementId, message = "Loading...") {
    const element = document.getElementById(elementId);
    if (element) {
        element.innerHTML = `<tr><td colspan="8" class="loading-row">${escapeHtml(message)}</td></tr>`;
    }
}

function normalizeList(response) {
    if (Array.isArray(response)) return response;
    if (Array.isArray(response?.items)) return response.items;
    if (Array.isArray(response?.results)) return response.results;
    if (Array.isArray(response?.data)) return response.data;
    return [];
}

async function apiRequest(path, options = {}) {
    const token = sessionStorage.getItem("access_token");

    if (!token) {
        window.location.href = "/pages/login.html";
        throw new Error("Authentication token is missing.");
    }

    const headers = new Headers(options.headers || {});
    headers.set("Authorization", `Bearer ${token}`);

    if (!(options.body instanceof FormData) && options.body !== undefined) {
        headers.set("Content-Type", "application/json");
    }

    const response = await fetch(`${COURT_API}${path}`, {
        ...options,
        headers
    });

    if (response.status === 401) {
        sessionStorage.removeItem("access_token");
        window.location.href = "/pages/login.html";
        throw new Error("Session expired. Please login again.");
    }

    if (response.status === 204) return null;

    const contentType = response.headers.get("content-type") || "";
    let result;

    if (contentType.includes("application/json")) {
        result = await response.json();
    } else {
        result = await response.text();
    }

    if (!response.ok) {
        let message = "Request failed.";

        if (typeof result === "string" && result) {
            message = result;
        } else if (result?.detail) {
            message = typeof result.detail === "string"
                ? result.detail
                : JSON.stringify(result.detail);
        } else if (result?.message) {
            message = result.message;
        }

        throw new Error(message);
    }

    return result;
}

function getField(object, ...keys) {
    for (const key of keys) {
        if (object && object[key] !== undefined && object[key] !== null) {
            return object[key];
        }
    }
    return null;
}

function setButtonLoading(button, loading, loadingText = "Please wait...") {
    if (!button) return;

    if (loading) {
        button.dataset.originalHtml = button.innerHTML;
        button.disabled = true;
        button.innerHTML = `<span class="spinner-border spinner-border-sm me-2"></span>${escapeHtml(loadingText)}`;
    } else {
        button.disabled = false;
        if (button.dataset.originalHtml) {
            button.innerHTML = button.dataset.originalHtml;
            delete button.dataset.originalHtml;
        }
    }
}

/* -------------------- EVENT LISTENERS -------------------- */

function attachEventListeners() {
    document.getElementById("refreshBtn")?.addEventListener("click", refreshAll);

    document.getElementById("newCaseBtn")?.addEventListener("click", openCreateCaseModal);

    document.getElementById("caseSearch")?.addEventListener("input", renderCourtCases);

    document.getElementById("statusFilter")?.addEventListener("change", renderCourtCases);

    document.getElementById("caseForm")?.addEventListener("submit", saveCourtCase);

    document.getElementById("editCaseBtn")?.addEventListener("click", openEditCaseModal);

    document.getElementById("closeDetailsBtn")?.addEventListener("click", () => {
        document.getElementById("caseDetailsPanel").hidden = true;
        selectedCase = null;
        selectedCaseId = null;
    });

    document.getElementById("addHearingBtn")?.addEventListener("click", openHearingModal);
    document.getElementById("hearingForm")?.addEventListener("submit", saveHearing);

    document.getElementById("addAttendanceBtn")?.addEventListener("click", openAttendanceModal);
    document.getElementById("attendanceForm")?.addEventListener("submit", saveAttendance);

    document.getElementById("uploadDocumentBtn")?.addEventListener("click", openDocumentModal);
    document.getElementById("documentForm")?.addEventListener("submit", uploadCourtDocument);

    document.getElementById("mapFirBtn")?.addEventListener("click", openFirMappingModal);
    document.getElementById("firMappingForm")?.addEventListener("submit", mapSelectedFirs);

    document.getElementById("casesTableBody")?.addEventListener("click", event => {
        const button = event.target.closest("[data-view-case]");
        if (button) {
            loadCaseDetails(Number(button.dataset.viewCase));
        }
    });

    document.getElementById("hearingsTableBody")?.addEventListener("click", handleHearingAction);
    document.getElementById("attendanceTableBody")?.addEventListener("click", handleAttendanceAction);
    document.getElementById("documentsTableBody")?.addEventListener("click", handleDocumentAction);
}

/* -------------------- DASHBOARD -------------------- */

async function loadCourtDashboard() {
    try {
        const data = await apiRequest("/dashboard");

        const total = getField(data, "total_cases", "total", "total_court_cases");
        const pending = getField(data, "pending_cases", "pending", "under_trial_cases");
        const hearings = getField(data, "upcoming_hearings", "upcoming", "scheduled_hearings");
        const disposed = getField(data, "disposed_cases", "disposed");

        document.getElementById("statTotal").textContent = total ?? "0";
        document.getElementById("statPending").textContent = pending ?? "0";
        document.getElementById("statHearings").textContent = hearings ?? "0";
        document.getElementById("statDisposed").textContent = disposed ?? "0";

    } catch (error) {
        console.error("Court dashboard error:", error);
        ["statTotal", "statPending", "statHearings", "statDisposed"].forEach(id => {
            document.getElementById(id).textContent = "—";
        });
    }
}

/* -------------------- COURT CASE LIST -------------------- */

async function loadCourtCases() {
    setLoading("casesTableBody", "Loading court cases...");

    try {
        const response = await apiRequest("/cases");
        courtCases = normalizeList(response);

        renderCourtCases();

        const total = getField(response, "total", "count");
        document.getElementById("caseCount").textContent =
            `${courtCases.length} case record(s)${total !== null ? ` of ${total}` : ""}`;

    } catch (error) {
        console.error("Court cases error:", error);
        document.getElementById("casesTableBody").innerHTML = `
            <tr><td colspan="6" class="text-center text-danger py-4">
                Unable to load court cases: ${escapeHtml(error.message)}
            </td></tr>`;
        document.getElementById("caseCount").textContent = "Could not load records.";
    }
}

function renderCourtCases() {
    const tbody = document.getElementById("casesTableBody");
    if (!tbody) return;

    const search = (document.getElementById("caseSearch")?.value || "").trim().toLowerCase();
    const status = document.getElementById("statusFilter")?.value || "";

    const filtered = courtCases.filter(item => {
        const searchable = [
            item.case_number,
            item.case_title,
            item.court_name,
            item.court_district,
            item.judge_name
        ].join(" ").toLowerCase();

        const matchesSearch = !search || searchable.includes(search);
        const matchesStatus = !status || item.case_status === status;

        return matchesSearch && matchesStatus;
    });

    if (!filtered.length) {
        tbody.innerHTML = `
            <tr><td colspan="6">
                <div class="empty-state">
                    <i class="bi bi-folder2"></i>
                    No court cases found.
                </div>
            </td></tr>`;
        document.getElementById("caseCount").textContent = "0 matching records";
        return;
    }

    tbody.innerHTML = filtered.map(item => `
        <tr>
            <td class="fw-semibold">${escapeHtml(item.case_number || "—")}</td>
            <td>
                <div class="fw-semibold">${escapeHtml(item.case_title || "—")}</div>
                <div class="court-muted">${escapeHtml(item.court_district || "")}</div>
            </td>
            <td>
                <div>${escapeHtml(item.court_name || "—")}</div>
                <div class="court-muted">${escapeHtml(formatEnum(item.court_type))}</div>
            </td>
            <td>${formatDate(item.filing_date)}</td>
            <td>${statusBadge(item.case_status)}</td>
            <td>
                <button class="action-btn" data-view-case="${Number(item.id)}" title="View case">
                    <i class="bi bi-eye"></i> View
                </button>
            </td>
        </tr>
    `).join("");

    document.getElementById("caseCount").textContent =
        `${filtered.length} matching case record(s)`;
}

/* -------------------- CREATE / UPDATE CASE -------------------- */

function resetCaseForm() {
    document.getElementById("caseForm").reset();
    document.getElementById("courtCaseId").value = "";
    document.getElementById("courtState").value = "Maharashtra";
    document.getElementById("caseStatus").value = "PENDING_FILING";
    document.getElementById("finalOutcome").value = "NOT_DECIDED";
    document.getElementById("courtType").value = "OTHER";
}

function openCreateCaseModal() {
    resetCaseForm();
    document.getElementById("caseModalTitle").textContent = "Register Court Case";
    modalInstances.caseModal.show();
}

function openEditCaseModal() {
    if (!selectedCase) return;

    const item = selectedCase;

    document.getElementById("courtCaseId").value = item.id;
    document.getElementById("caseNumber").value = item.case_number || "";
    document.getElementById("caseTitle").value = item.case_title || "";
    document.getElementById("courtName").value = item.court_name || "";
    document.getElementById("courtType").value = item.court_type || "OTHER";
    document.getElementById("courtDistrict").value = item.court_district || "";
    document.getElementById("courtState").value = item.court_state || "Maharashtra";
    document.getElementById("courtroomNumber").value = item.courtroom_number || "";
    document.getElementById("judgeName").value = item.judge_name || "";
    document.getElementById("prosecutorName").value = item.prosecutor_name || "";
    document.getElementById("filingDate").value = (item.filing_date || "").slice(0, 10);
    document.getElementById("judgmentDate").value = (item.judgment_date || "").slice(0, 10);
    document.getElementById("caseStatus").value = item.case_status || "PENDING_FILING";
    document.getElementById("finalOutcome").value = item.final_outcome || "NOT_DECIDED";
    document.getElementById("caseRemarks").value = item.remarks || "";

    document.getElementById("caseModalTitle").textContent = "Update Court Case";
    modalInstances.caseModal.show();
}

async function saveCourtCase(event) {
    event.preventDefault();

    const id = document.getElementById("courtCaseId").value;

    const payload = {
        case_number: document.getElementById("caseNumber").value.trim(),
        case_title: document.getElementById("caseTitle").value.trim(),
        court_name: document.getElementById("courtName").value.trim(),
        court_type: document.getElementById("courtType").value,
        court_district: document.getElementById("courtDistrict").value.trim() || null,
        court_state: document.getElementById("courtState").value.trim() || "Maharashtra",
        courtroom_number: document.getElementById("courtroomNumber").value.trim() || null,
        judge_name: document.getElementById("judgeName").value.trim() || null,
        prosecutor_name: document.getElementById("prosecutorName").value.trim() || null,
        filing_date: document.getElementById("filingDate").value || null,
        judgment_date: document.getElementById("judgmentDate").value || null,
        case_status: document.getElementById("caseStatus").value,
        final_outcome: document.getElementById("finalOutcome").value,
        remarks: document.getElementById("caseRemarks").value.trim() || null
    };

    if (!payload.case_number || !payload.case_title || !payload.court_name) {
        showAlert("Case number, case title and court name are required.", "warning");
        return;
    }

    const button = document.getElementById("saveCaseBtn");
    setButtonLoading(button, true, "Saving...");

    try {
        if (id) {
            await apiRequest(`/cases/${id}`, {
                method: "PUT",
                body: JSON.stringify(payload)
            });
            showAlert("Court case updated successfully.");
        } else {
            await apiRequest("/cases", {
                method: "POST",
                body: JSON.stringify(payload)
            });
            showAlert("Court case registered successfully.");
        }

        modalInstances.caseModal.hide();
        await refreshAll();

        if (id) {
            await loadCaseDetails(Number(id));
        }

    } catch (error) {
        console.error("Save court case error:", error);
        showAlert(error.message, "danger");
    } finally {
        setButtonLoading(button, false);
    }
}

/* -------------------- CASE DETAILS -------------------- */


async function loadCaseDetails(caseId) {
    selectedCaseId = caseId;

    const panel = document.getElementById("caseDetailsPanel");
    panel.hidden = false;

    document.getElementById("selectedCaseSubtitle").textContent =
        "Loading case information...";

    document.getElementById("caseOverview").innerHTML =
        `<div class="loading-row">Loading case details...</div>`;

    panel.scrollIntoView({ behavior: "smooth", block: "start" });

    try {
        const response = await apiRequest(`/cases/${caseId}`);

        // API returns { case: {...}, firs: [...] }
        const payload = response?.item || response?.data || response;

        selectedCase = payload?.case || payload;
        caseFirs = Array.isArray(payload?.firs) ? payload.firs : [];

        if (!selectedCase || !selectedCase.id) {
            throw new Error("Court case details were not returned by the API.");
        }

        renderCaseOverview();
        renderLinkedFirs();

        await Promise.all([
            loadHearings(),
            loadAttendance(),
            loadDocuments(),
            loadTimeline()
        ]);

    } catch (error) {
        console.error("Case details error:", error);

        document.getElementById("caseOverview").innerHTML =
            `<div class="text-danger">${escapeHtml(error.message)}</div>`;

        showAlert(`Unable to load case details: ${error.message}`, "danger");
    }
}



function renderCaseOverview() {
    if (!selectedCase) return;

    const item = selectedCase;

    document.getElementById("selectedCaseSubtitle").textContent =
        `${item.case_number || "Case"} • ${item.court_name || "Court"}`;

    document.getElementById("caseOverview").innerHTML = `
        <div class="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-4">
            <div>
                <div class="court-muted">COURT CASE NUMBER</div>
                <div class="fs-5 fw-bold text-primary">
                    ${escapeHtml(item.case_number || "—")}
                </div>

                <div class="court-muted mt-2">CASE TITLE</div>
                <div class="fs-5 fw-bold">
                    ${escapeHtml(item.case_title || "—")}
                </div>
            </div>

            <div>
                ${statusBadge(item.case_status)}
            </div>
        </div>

        <div class="detail-section">
            <h6><i class="bi bi-file-text me-2"></i>Case Information</h6>

            <div class="row g-3">
                <div class="col-md-4">
                    <div class="detail-label">Case Number</div>
                    <div class="detail-value">${escapeHtml(item.case_number || "—")}</div>
                </div>

                <div class="col-md-8">
                    <div class="detail-label">Case Title</div>
                    <div class="detail-value">${escapeHtml(item.case_title || "—")}</div>
                </div>

                <div class="col-md-4">
                    <div class="detail-label">Case Status</div>
                    <div class="detail-value">${statusBadge(item.case_status)}</div>
                </div>

                <div class="col-md-4">
                    <div class="detail-label">Final Outcome</div>
                    <div class="detail-value">${escapeHtml(formatEnum(item.final_outcome))}</div>
                </div>

                <div class="col-md-4">
                    <div class="detail-label">Court Type</div>
                    <div class="detail-value">${escapeHtml(formatEnum(item.court_type))}</div>
                </div>
            </div>
        </div>

        <div class="detail-section">
            <h6><i class="bi bi-bank me-2"></i>Court Information</h6>

            <div class="row g-3">
                <div class="col-md-6">
                    <div class="detail-label">Court Name</div>
                    <div class="detail-value">${escapeHtml(item.court_name || "—")}</div>
                </div>

                <div class="col-md-3">
                    <div class="detail-label">District</div>
                    <div class="detail-value">${escapeHtml(item.court_district || "—")}</div>
                </div>

                <div class="col-md-3">
                    <div class="detail-label">State</div>
                    <div class="detail-value">${escapeHtml(item.court_state || "—")}</div>
                </div>

                <div class="col-md-4">
                    <div class="detail-label">Courtroom Number</div>
                    <div class="detail-value">${escapeHtml(item.courtroom_number || "—")}</div>
                </div>
            </div>
        </div>

        <div class="detail-section">
            <h6><i class="bi bi-person-badge me-2"></i>Court Officials</h6>

            <div class="row g-3">
                <div class="col-md-6">
                    <div class="detail-label">Presiding Judge</div>
                    <div class="detail-value">${escapeHtml(item.judge_name || "—")}</div>
                </div>

                <div class="col-md-6">
                    <div class="detail-label">Public Prosecutor</div>
                    <div class="detail-value">${escapeHtml(item.prosecutor_name || "—")}</div>
                </div>
            </div>
        </div>

        <div class="detail-section">
            <h6><i class="bi bi-calendar3 me-2"></i>Important Dates</h6>

            <div class="row g-3">
                <div class="col-md-6">
                    <div class="detail-label">Filing Date</div>
                    <div class="detail-value">${formatDate(item.filing_date)}</div>
                </div>

                <div class="col-md-6">
                    <div class="detail-label">Judgment Date</div>
                    <div class="detail-value">${formatDate(item.judgment_date)}</div>
                </div>
            </div>
        </div>

        <div class="detail-section">
            <h6><i class="bi bi-chat-left-text me-2"></i>Remarks</h6>

            <div class="detail-value">
                ${escapeHtml(item.remarks || "No remarks available.")}
            </div>
        </div>
    `;
}


/* -------------------- HEARINGS -------------------- */

async function loadHearings() {
    setLoading("hearingsTableBody", "Loading hearings...");

    try {
        const response = await apiRequest(`/cases/${selectedCaseId}/hearings`);
        caseHearings = normalizeList(response);
        renderHearings();
        populateHearingSelects();
    } catch (error) {
        console.error("Hearings error:", error);
        document.getElementById("hearingsTableBody").innerHTML =
            `<tr><td colspan="7" class="text-danger text-center">${escapeHtml(error.message)}</td></tr>`;
    }
}

function renderHearings() {
    const tbody = document.getElementById("hearingsTableBody");

    if (!caseHearings.length) {
        tbody.innerHTML = `<tr><td colspan="7"><div class="empty-state">
            <i class="bi bi-calendar2-x"></i>No hearings recorded for this case.</div></td></tr>`;
        return;
    }

    tbody.innerHTML = caseHearings.map(item => `
        <tr>
            <td>${escapeHtml(item.hearing_number ?? "—")}</td>
            <td>${formatDate(item.hearing_date)}</td>
            <td>${escapeHtml(item.hearing_time || "—")}</td>
            <td>${escapeHtml(item.hearing_purpose || "—")}</td>
            <td>${statusBadge(item.hearing_status)}</td>
            <td>${formatDate(item.next_hearing_date)}</td>
            <td>
                <button class="action-btn" data-hearing-action="complete"
                        data-id="${Number(item.id)}" title="Mark completed">
                    <i class="bi bi-check2-circle"></i>
                </button>
            </td>
        </tr>
    `).join("");
}

function openHearingModal() {
    if (!selectedCaseId) {
        showAlert("Select a court case first.", "warning");
        return;
    }

    document.getElementById("hearingForm").reset();
    document.getElementById("hearingStatus").value = "SCHEDULED";
    modalInstances.hearingModal.show();
}

async function saveHearing(event) {
    event.preventDefault();

    const payload = {
        hearing_date: document.getElementById("hearingDate").value,
        hearing_time: document.getElementById("hearingTime").value || null,
        hearing_purpose: document.getElementById("hearingPurpose").value.trim(),
        courtroom_number: document.getElementById("hearingCourtroom").value.trim() || null,
        presiding_judge: document.getElementById("hearingJudge").value.trim() || null,
        hearing_status: document.getElementById("hearingStatus").value,
        hearing_outcome: document.getElementById("hearingOutcome").value.trim() || null,
        next_hearing_date: document.getElementById("nextHearingDate").value || null,
        remarks: document.getElementById("hearingRemarks").value.trim() || null
    };

    try {
        await apiRequest(`/cases/${selectedCaseId}/hearings`, {
            method: "POST",
            body: JSON.stringify(payload)
        });

        modalInstances.hearingModal.hide();
        showAlert("Hearing added successfully.");

        await Promise.all([loadHearings(), loadTimeline(), loadCourtDashboard()]);

    } catch (error) {
        console.error("Save hearing error:", error);
        showAlert(error.message, "danger");
    }
}

async function handleHearingAction(event) {
    const button = event.target.closest("[data-hearing-action]");
    if (!button) return;

    const id = Number(button.dataset.id);
    const action = button.dataset.hearingAction;

    if (action !== "complete") return;

    if (!confirm("Mark this hearing as completed?")) return;

    try {
        await apiRequest(`/hearings/${id}`, {
            method: "PUT",
            body: JSON.stringify({ hearing_status: "COMPLETED" })
        });

        showAlert("Hearing status updated.");
        await Promise.all([loadHearings(), loadTimeline(), loadCourtDashboard()]);

    } catch (error) {
        showAlert(error.message, "danger");
    }
}

/* -------------------- ATTENDANCE -------------------- */

async function loadAttendance() {
    setLoading("attendanceTableBody", "Loading attendance...");

    try {
        const response = await apiRequest(`/cases/${selectedCaseId}/attendance`);
        caseAttendance = normalizeList(response);
        renderAttendance();
    } catch (error) {
        console.error("Attendance error:", error);
        document.getElementById("attendanceTableBody").innerHTML =
            `<tr><td colspan="6" class="text-danger text-center">${escapeHtml(error.message)}</td></tr>`;
    }
}

function renderAttendance() {
    const tbody = document.getElementById("attendanceTableBody");

    if (!caseAttendance.length) {
        tbody.innerHTML = `<tr><td colspan="6"><div class="empty-state">
            <i class="bi bi-people"></i>No attendance records found.</div></td></tr>`;
        return;
    }

    tbody.innerHTML = caseAttendance.map(item => `
        <tr>
            <td class="fw-semibold">${escapeHtml(item.participant_name || "—")}</td>
            <td>${escapeHtml(formatEnum(item.participant_type))}</td>
            <td>${escapeHtml(item.hearing_number ?? item.hearing_id ?? "—")}</td>
            <td>${statusBadge(item.attendance_status)}</td>
            <td>${statusBadge(item.summons_status)}</td>
            <td>
                <button class="action-btn" data-attendance-action="update"
                        data-id="${Number(item.id)}" title="Update attendance">
                    <i class="bi bi-pencil"></i>
                </button>
            </td>
        </tr>
    `).join("");
}

function populateHearingSelects() {
    const attendanceSelect = document.getElementById("attendanceHearing");
    const documentSelect = document.getElementById("documentHearing");

    const options = caseHearings.map(item => `
        <option value="${Number(item.id)}">
            Hearing #${escapeHtml(item.hearing_number ?? item.id)}
            - ${formatDate(item.hearing_date)}
        </option>
    `).join("");

    attendanceSelect.innerHTML = options ||
        `<option value="">No hearings available</option>`;

    documentSelect.innerHTML =
        `<option value="">Not linked to a specific hearing</option>${options}`;
}

function openAttendanceModal() {
    if (!selectedCaseId) {
        showAlert("Select a court case first.", "warning");
        return;
    }

    if (!caseHearings.length) {
        showAlert("Add a hearing before recording attendance.", "warning");
        return;
    }

    document.getElementById("attendanceForm").reset();
    populateHearingSelects();
    modalInstances.attendanceModal.show();
}

async function saveAttendance(event) {
    event.preventDefault();

    const payload = {
        hearing_id: Number(document.getElementById("attendanceHearing").value),
        participant_type: document.getElementById("participantType").value,
        participant_name: document.getElementById("participantName").value.trim(),
        attendance_status: document.getElementById("attendanceStatus").value,
        summons_status: document.getElementById("summonsStatus").value,
        remarks: document.getElementById("attendanceRemarks").value.trim() || null
    };

    if (!payload.hearing_id || !payload.participant_name) {
        showAlert("Select a hearing and enter participant name.", "warning");
        return;
    }

    try {
        await apiRequest(`/cases/${selectedCaseId}/attendance`, {
            method: "POST",
            body: JSON.stringify(payload)
        });

        modalInstances.attendanceModal.hide();
        showAlert("Attendance recorded successfully.");

        await Promise.all([loadAttendance(), loadTimeline()]);

    } catch (error) {
        console.error("Save attendance error:", error);
        showAlert(error.message, "danger");
    }
}

async function handleAttendanceAction(event) {
    const button = event.target.closest("[data-attendance-action]");
    if (!button) return;

    const id = Number(button.dataset.id);
    const item = caseAttendance.find(record => Number(record.id) === id);
    if (!item) return;

    const newStatus = prompt(
        "Enter attendance status: PRESENT, ABSENT, EXCUSED, NOT_RECORDED",
        item.attendance_status || "NOT_RECORDED"
    );

    if (!newStatus) return;

    const allowed = ["PRESENT", "ABSENT", "EXCUSED", "NOT_RECORDED"];
    const normalized = newStatus.trim().toUpperCase();

    if (!allowed.includes(normalized)) {
        showAlert("Invalid attendance status.", "warning");
        return;
    }

    try {
        await apiRequest(`/attendance/${id}`, {
            method: "PUT",
            body: JSON.stringify({ attendance_status: normalized })
        });

        showAlert("Attendance updated successfully.");
        await loadAttendance();

    } catch (error) {
        showAlert(error.message, "danger");
    }
}

/* -------------------- DOCUMENTS -------------------- */

async function loadDocuments() {
    setLoading("documentsTableBody", "Loading documents...");

    try {
        const response = await apiRequest(`/cases/${selectedCaseId}/documents`);
        caseDocuments = normalizeList(response);
        renderDocuments();
    } catch (error) {
        console.error("Documents error:", error);
        document.getElementById("documentsTableBody").innerHTML =
            `<tr><td colspan="5" class="text-danger text-center">${escapeHtml(error.message)}</td></tr>`;
    }
}

function renderDocuments() {
    const tbody = document.getElementById("documentsTableBody");

    if (!caseDocuments.length) {
        tbody.innerHTML = `<tr><td colspan="5"><div class="empty-state">
            <i class="bi bi-file-earmark-x"></i>No court documents uploaded.</div></td></tr>`;
        return;
    }

    tbody.innerHTML = caseDocuments.map(item => `
        <tr>
            <td>
                <div class="fw-semibold">${escapeHtml(item.document_title || item.original_filename || "Document")}</div>
                <div class="court-muted">${escapeHtml(item.original_filename || "")}</div>
            </td>
            <td>${escapeHtml(formatEnum(item.document_type))}</td>
            <td>${formatDate(item.document_date)}</td>
            <td>${formatDateTime(item.uploaded_at)}</td>
            <td>
                <button class="action-btn" data-document-action="download"
                        data-id="${Number(item.id)}" title="Download document">
                    <i class="bi bi-download"></i>
                </button>
            </td>
        </tr>
    `).join("");
}

function openDocumentModal() {
    if (!selectedCaseId) {
        showAlert("Select a court case first.", "warning");
        return;
    }

    document.getElementById("documentForm").reset();
    populateHearingSelects();
    modalInstances.documentModal.show();
}

async function uploadCourtDocument(event) {
    event.preventDefault();

    const fileInput = document.getElementById("documentFile");
    const file = fileInput.files[0];

    if (!file) {
        showAlert("Please select a document file.", "warning");
        return;
    }

    const formData = new FormData();

    formData.append("document_title", document.getElementById("documentTitle").value.trim());
    formData.append("document_type", document.getElementById("documentType").value);
    formData.append("file", file);

    const hearingId = document.getElementById("documentHearing").value;
    const documentDate = document.getElementById("documentDate").value;
    const description = document.getElementById("documentDescription").value.trim();

    if (hearingId) formData.append("hearing_id", hearingId);
    if (documentDate) formData.append("document_date", documentDate);
    if (description) formData.append("description", description);

    const button = document.getElementById("uploadDocumentSubmit");
    setButtonLoading(button, true, "Uploading...");

    try {
        await apiRequest(`/cases/${selectedCaseId}/documents`, {
            method: "POST",
            body: formData
        });

        modalInstances.documentModal.hide();
        showAlert("Court document uploaded successfully.");

        await loadDocuments();

    } catch (error) {
        console.error("Document upload error:", error);
        showAlert(error.message, "danger");
    } finally {
        setButtonLoading(button, false);
    }
}

async function handleDocumentAction(event) {
    const button = event.target.closest("[data-document-action]");
    if (!button) return;

    if (button.dataset.documentAction !== "download") return;

    const id = Number(button.dataset.id);

    try {
        const token = sessionStorage.getItem("access_token");

        const response = await fetch(`${COURT_API}/documents/${id}/download`, {
            headers: { Authorization: `Bearer ${token}` }
        });

        if (response.status === 401) {
            sessionStorage.removeItem("access_token");
            window.location.href = "/pages/login.html";
            return;
        }

        if (!response.ok) {
            let message = "Unable to download document.";
            try {
                const data = await response.json();
                message = data.detail || message;
            } catch (_) {}
            throw new Error(message);
        }

        const blob = await response.blob();
        const objectUrl = URL.createObjectURL(blob);

        const link = document.createElement("a");
        link.href = objectUrl;
        link.download = `court_document_${id}`;
        document.body.appendChild(link);
        link.click();
        link.remove();

        URL.revokeObjectURL(objectUrl);

    } catch (error) {
        console.error("Download error:", error);
        showAlert(error.message, "danger");
    }
}

/* -------------------- CASE TIMELINE -------------------- */

async function loadTimeline() {
    const container = document.getElementById("timelineContainer");
    container.innerHTML = `<div class="loading-row">Loading case timeline...</div>`;

    try {
        const response = await apiRequest(`/cases/${selectedCaseId}/timeline`);
        const items = normalizeList(response);

        if (!items.length) {
            container.innerHTML = `<div class="empty-state">
                <i class="bi bi-clock-history"></i>No timeline events available.</div>`;
            return;
        }

        container.innerHTML = `
            <div class="list-group list-group-flush">
                ${items.map(item => {
                    const title = getField(item, "action_type", "event_type", "title") || "Case Activity";
                    const description = getField(item, "description", "remarks", "hearing_purpose") || "";
                    const date = getField(item, "performed_at", "created_at", "hearing_date", "date");

                    return `
                        <div class="list-group-item px-0 py-3">
                            <div class="d-flex gap-3">
                                <div class="text-primary fs-5"><i class="bi bi-circle-fill" style="font-size:9px;"></i></div>
                                <div class="flex-grow-1">
                                    <div class="fw-semibold">${escapeHtml(formatEnum(title))}</div>
                                    <div class="small text-secondary mt-1">${escapeHtml(description)}</div>
                                    <div class="court-muted mt-1">${formatDateTime(date)}</div>
                                </div>
                            </div>
                        </div>
                    `;
                }).join("")}
            </div>
        `;

    } catch (error) {
        console.error("Timeline error:", error);
        container.innerHTML = `<div class="text-danger small">${escapeHtml(error.message)}</div>`;
    }
}

/* -------------------- FIR MAPPING -------------------- */

async function loadFirOptions() {
    const container = document.getElementById("firOptionsContainer");
    container.innerHTML = `<div class="loading-row">Loading FIR records...</div>`;

    try {
        const response = await apiRequest("/fir-options");
        firOptions = normalizeList(response);

        renderFirOptions();

    } catch (error) {
        console.error("FIR options error:", error);
        container.innerHTML = `<div class="text-danger">${escapeHtml(error.message)}</div>`;
    }
}

function renderFirOptions() {
    const container = document.getElementById("firOptionsContainer");

    if (!firOptions.length) {
        container.innerHTML = `<div class="empty-state">
            <i class="bi bi-file-earmark-text"></i>No FIR records available for mapping.</div>`;
        return;
    }

    const alreadyLinked = new Set(
        caseFirs.map(item => Number(item.fir_id ?? item.id))
    );

    container.innerHTML = firOptions.map(item => {
        const firId = Number(item.fir_id ?? item.id);
        const isLinked = alreadyLinked.has(firId);

        return `
            <label class="d-flex align-items-start gap-2 border-bottom py-3">
                <input class="form-check-input mt-1 fir-checkbox"
                       type="checkbox" value="${firId}"
                       ${isLinked ? "checked disabled" : ""}>
                <span class="flex-grow-1">
                    <span class="fw-semibold d-block">${escapeHtml(item.fir_number || `FIR #${firId}`)}</span>
                    <span class="small text-secondary d-block">${escapeHtml(item.title || item.fir_title || "No title")}</span>
                    <span class="court-muted">${escapeHtml(item.station_name || "")} ${item.incident_date ? `• ${formatDate(item.incident_date)}` : ""}</span>
                    ${isLinked ? `<span class="status-pill status-success ms-1">Already linked</span>` : ""}
                </span>
            </label>
        `;
    }).join("");
}


function renderLinkedFirs() {
    const container = document.getElementById("linkedFirContainer");

    if (!caseFirs.length) {
        container.innerHTML = `
            <div class="empty-state">
                <i class="bi bi-link-45deg"></i>
                No FIRs linked to this court case.
            </div>`;
        return;
    }

    container.innerHTML = `
        <div class="table-responsive">
            <table class="table table-hover">
                <thead>
                    <tr>
                        <th>FIR Number</th>
                        <th>FIR Title</th>
                        <th>Incident Date</th>
                        <th>Station</th>
                    </tr>
                </thead>

                <tbody>
                    ${caseFirs.map(fir => `
                        <tr>
                            <td class="fw-semibold">
                                ${escapeHtml(fir.fir_number || `FIR #${fir.id}`)}
                            </td>

                            <td>${escapeHtml(fir.title || "—")}</td>

                            <td>${formatDate(fir.incident_date)}</td>

                            <td>${escapeHtml(fir.station_name || fir.station_id || "—")}</td>
                        </tr>
                    `).join("")}
                </tbody>
            </table>
        </div>
    `;
}

async function loadLinkedFirs() {
    const container = document.getElementById("linkedFirContainer");

    container.innerHTML =
        `<div class="loading-row">Loading linked FIRs...</div>`;

    try {
        const response = await apiRequest(`/cases/${selectedCaseId}`);

        const payload = response?.item || response?.data || response;

        caseFirs = Array.isArray(payload?.firs)
            ? payload.firs
            : [];

        renderLinkedFirs();

    } catch (error) {
        console.error("Linked FIR error:", error);

        container.innerHTML =
            `<div class="text-danger">${escapeHtml(error.message)}</div>`;
    }
}


async function openFirMappingModal() {
    if (!selectedCaseId) {
        showAlert("Select a court case first.", "warning");
        return;
    }

    await Promise.all([loadFirOptions(), loadLinkedFirs()]);
    renderFirOptions();
    modalInstances.firMappingModal.show();
}

async function mapSelectedFirs(event) {
    event.preventDefault();

    const selectedIds = Array.from(
        document.querySelectorAll(".fir-checkbox:checked:not(:disabled)")
    ).map(input => Number(input.value));

    if (!selectedIds.length) {
        showAlert("Select at least one FIR to link.", "warning");
        return;
    }

    try {
        await apiRequest(`/cases/${selectedCaseId}/map-firs`, {
            method: "POST",
            body: JSON.stringify({ fir_ids: selectedIds })
        });

        modalInstances.firMappingModal.hide();
        showAlert("Selected FIRs linked successfully.");

        await Promise.all([loadLinkedFirs(), loadTimeline()]);

    } catch (error) {
        console.error("FIR mapping error:", error);
        showAlert(error.message, "danger");
    }
}

/* -------------------- REFRESH -------------------- */

async function refreshAll() {
    const button = document.getElementById("refreshBtn");
    setButtonLoading(button, true, "Refreshing...");

    try {
        await Promise.all([
            loadCourtDashboard(),
            loadCourtCases()
        ]);

        if (selectedCaseId) {
            await loadCaseDetails(selectedCaseId);
        }

        showAlert("Court Tracking data refreshed.");

    } finally {
        setButtonLoading(button, false);
    }
}
