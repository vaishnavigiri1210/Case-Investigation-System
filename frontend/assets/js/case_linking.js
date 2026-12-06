
"use strict";

// =====================================================
// CASE LINKING & REVIEW
// =====================================================

const API_BASE = window.location.origin;

const firSelect = document.getElementById("firSelect");
const generateBtn = document.getElementById("generateBtn");
const refreshBtn = document.getElementById("refreshBtn");
const statusFilter = document.getElementById("statusFilter");
const linksContainer = document.getElementById("linksContainer");
const alertArea = document.getElementById("alertArea");

let allLinks = [];
let firRecords = [];

const reviewModal = new bootstrap.Modal(
    document.getElementById("reviewModal")
);

const historyModal = new bootstrap.Modal(
    document.getElementById("historyModal")
);


// =====================================================
// AUTHENTICATION
// =====================================================

function getAuthHeaders() {
    const token = sessionStorage.getItem("access_token");
    const tokenType = sessionStorage.getItem("token_type") || "Bearer";

    if (!token) {
        showAlert("Session expired. Please login again.", "warning");
        throw new Error("Authentication token not found.");
    }

    return {
        "Authorization": `${tokenType} ${token}`,
        "Content-Type": "application/json"
    };
}


// =====================================================
// COMMON HELPERS
// =====================================================

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[char]);
}

function showAlert(message, type = "success") {
    alertArea.innerHTML = `
        <div class="alert alert-${escapeHTML(type)} alert-dismissible fade show"
             role="alert">
            ${escapeHTML(message)}
            <button type="button" class="btn-close"
                    data-bs-dismiss="alert"></button>
        </div>
    `;

    window.scrollTo({ top: 0, behavior: "smooth" });
}

async function apiRequest(url, options = {}) {
    const headers = {
        ...getAuthHeaders(),
        ...(options.headers || {})
    };

    const response = await fetch(`${API_BASE}${url}`, {
        ...options,
        headers
    });

    const responseText = await response.text();

    let data = null;

    if (responseText) {
        try {
            data = JSON.parse(responseText);
        } catch {
            data = responseText;
        }
    }

    if (!response.ok) {
        const detail = data?.detail || data?.message || `Request failed (${response.status})`;
        throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
    }

    return data;
}

function getArray(data) {
    if (Array.isArray(data)) return data;

    if (Array.isArray(data?.items)) return data.items;
    if (Array.isArray(data?.firs)) return data.firs;
    if (Array.isArray(data?.results)) return data.results;

    return [];
}

function formatDate(value) {
    if (!value) return "Not available";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return String(value);
    }

    return date.toLocaleString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit"
    });
}

function formatScore(value) {
    if (value === null || value === undefined || value === "") {
        return "Not available";
    }

    const number = Number(value);

    if (!Number.isFinite(number)) {
        return escapeHTML(value);
    }

    const percentage = Math.abs(number) <= 1
        ? number * 100
        : number;

    return `${percentage.toFixed(2)}%`;
}

function getStatusLabel(status) {
    const labels = {
        PENDING: "Pending",
        ACCEPTED: "Accepted",
        REJECTED: "Rejected",
        NEEDS_MORE_INFORMATION: "Need More Information"
    };

    return labels[status] || status || "Unknown";
}

function getStatusBadge(status) {
    const safeStatus = escapeHTML(status || "PENDING");

    return `
        <span class="status status-${safeStatus}">
            ${escapeHTML(getStatusLabel(status))}
        </span>
    `;
}

function getFirLabel(firId) {
    const fir = firRecords.find(item => Number(item.id) === Number(firId));

    if (!fir) {
        return `FIR ID ${firId}`;
    }

    const number =
        fir.fir_number ||
        fir.fir_no ||
        fir.firNumber ||
        `FIR ID ${fir.id}`;

    const title =
        fir.case_title ||
        fir.title ||
        fir.fir_title ||
        fir.subject ||
        fir.crime_type ||
        "";

    return title
        ? `${number} - ${title}`
        : number;
}

function normalizeInfo(value) {
    if (value === null || value === undefined || value === "") {
        return [];
    }

    if (Array.isArray(value)) {
        return value.map(item => {
            if (typeof item === "object" && item !== null) {
                return JSON.stringify(item);
            }
            return String(item);
        });
    }

    if (typeof value === "object") {
        return Object.entries(value).map(([key, val]) => {
            return `${key}: ${typeof val === "object" ? JSON.stringify(val) : val}`;
        });
    }

    return [String(value)];
}

function renderInfoList(value, emptyMessage) {
    const items = normalizeInfo(value);

    if (!items.length) {
        return `<div class="text-muted small">${escapeHTML(emptyMessage)}</div>`;
    }

    return `
        <ul class="info-list">
            ${items.map(item => `<li>${escapeHTML(item)}</li>`).join("")}
        </ul>
    `;
}


// =====================================================
// LOAD REGISTERED FIRs
// =====================================================

async function loadFIRs() {
    firSelect.innerHTML = `<option value="">Loading FIR records...</option>`;

    try {
        const data = await apiRequest("/api/firs/");
        firRecords = getArray(data);

        if (!firRecords.length) {
            firSelect.innerHTML = `<option value="">No FIR records found</option>`;
            return;
        }

        firSelect.innerHTML = `
            <option value="">Select a FIR</option>
            ${firRecords.map(fir => `
                <option value="${escapeHTML(fir.id)}">
                    ${escapeHTML(getFirLabel(fir.id))}
                </option>
            `).join("")}
        `;

    } catch (error) {
        firSelect.innerHTML = `<option value="">Unable to load FIR records</option>`;
        showAlert(error.message, "danger");
    }
}


// =====================================================
// GENERATE CANDIDATE LINKS
// =====================================================

async function generateCandidates() {
    const firId = firSelect.value;

    if (!firId) {
        showAlert("Please select a FIR first.", "warning");
        return;
    }

    generateBtn.disabled = true;
    generateBtn.innerHTML = `
        <span class="spinner-border spinner-border-sm me-2"></span>
        Generating...
    `;

    try {
        const data = await apiRequest(
            `/api/linking/generate/${encodeURIComponent(firId)}`,
            { method: "POST" }
        );

        const generatedCount = Array.isArray(data)
            ? data.length
            : Array.isArray(data?.results)
                ? data.results.length
                : null;

        await loadLinks();

        const message = data?.message ||
            (generatedCount !== null
                ? `${generatedCount} candidate result(s) generated.`
                : "Candidate generation completed.");

        showAlert(message, "success");

    } catch (error) {
        showAlert(`Candidate generation failed: ${error.message}`, "danger");
    } finally {
        generateBtn.disabled = false;
        generateBtn.innerHTML = `
            <i class="bi bi-stars me-1"></i> Generate Candidates
        `;
    }
}


// =====================================================
// LOAD CASE LINKS
// =====================================================

async function loadLinks() {
    linksContainer.innerHTML = `
        <div class="empty-state">
            <i class="bi bi-arrow-repeat"></i>
            Loading candidate links...
        </div>
    `;

    try {
        const selectedStatus = statusFilter.value;

        let url = "/api/linking/links";

        if (selectedStatus) {
            url += `?review_status=${encodeURIComponent(selectedStatus)}`;
        }

        const data = await apiRequest(url);

        allLinks = getArray(data);

        renderLinks(allLinks);
        updateStatistics(allLinks);

    } catch (error) {
        linksContainer.innerHTML = `
            <div class="empty-state">
                <i class="bi bi-exclamation-circle"></i>
                Unable to load candidate links.
            </div>
        `;

        showAlert(error.message, "danger");
    }
}


// =====================================================
// DASHBOARD STATISTICS
// =====================================================

function updateStatistics(links) {
    document.getElementById("totalLinks").textContent = links.length;

    document.getElementById("pendingLinks").textContent =
        links.filter(link => link.review_status === "PENDING").length;

    document.getElementById("acceptedLinks").textContent =
        links.filter(link => link.review_status === "ACCEPTED").length;

    document.getElementById("rejectedLinks").textContent =
        links.filter(link => link.review_status === "REJECTED").length;
}


// =====================================================
// RENDER CANDIDATE LINKS
// =====================================================

function renderLinks(links) {
    if (!links.length) {
        linksContainer.innerHTML = `
            <div class="empty-state">
                <i class="bi bi-diagram-3"></i>
                <strong>No candidate links found.</strong>
                <div class="mt-2">
                    Select a FIR above and generate candidate links.
                </div>
            </div>
        `;
        return;
    }

    linksContainer.innerHTML = links.map(link => {
        const id = Number(link.id);

        return `
            <article class="link-card">

                <div class="d-flex flex-wrap justify-content-between align-items-start gap-2">
                    <div>
                        <div class="fir-heading">
                            <i class="bi bi-file-earmark-text me-1"></i>
                            Candidate Link #${escapeHTML(link.id)}
                        </div>

                        <div class="fir-meta">
                            Created: ${escapeHTML(formatDate(link.created_at))}
                        </div>
                    </div>

                    <div>
                        ${getStatusBadge(link.review_status)}
                    </div>
                </div>

                <div class="row g-3 mt-2">
                    <div class="col-md-6">
                        <div class="p-3 rounded-3 bg-light h-100">
                            <div class="fir-meta mb-1">FIRST FIR</div>
                            <div class="fir-heading">
                                ${escapeHTML(getFirLabel(link.fir_id_1))}
                            </div>
                            <div class="fir-meta">FIR ID: ${escapeHTML(link.fir_id_1)}</div>
                        </div>
                    </div>

                    <div class="col-md-6">
                        <div class="p-3 rounded-3 bg-light h-100">
                            <div class="fir-meta mb-1">SECOND FIR</div>
                            <div class="fir-heading">
                                ${escapeHTML(getFirLabel(link.fir_id_2))}
                            </div>
                            <div class="fir-meta">FIR ID: ${escapeHTML(link.fir_id_2)}</div>
                        </div>
                    </div>
                </div>

                <div class="row g-3 mt-1">
                    <div class="col-6 col-lg-4">
                        <div class="score-box">
                            <div class="score-label">Math Score</div>
                            <div class="score-value">${formatScore(link.math_score)}</div>
                            <div class="fir-meta">Deterministic similarity</div>
                        </div>
                    </div>

                    <div class="col-6 col-lg-4">
                        <div class="score-box">
                            <div class="score-label">ML Score</div>
                            <div class="score-value">${formatScore(link.ml_score)}</div>
                            <div class="fir-meta">Model prediction</div>
                        </div>
                    </div>

                    <div class="col-12 col-lg-4">
                        <div class="score-box">
                            <div class="score-label">Final Review Score</div>
                            <div class="score-value">${formatScore(link.final_review_score)}</div>
                            <div class="fir-meta">If calculated by backend</div>
                        </div>
                    </div>
                </div>

                <div class="mt-3">
                    <div class="section-heading text-success">
                        <i class="bi bi-check-circle me-1"></i> COMMON / MATCHED INFORMATION
                    </div>
                    ${renderInfoList(link.matched_attributes, "No common information returned.")}

                    <div class="section-heading text-danger">
                        <i class="bi bi-x-circle me-1"></i> DIFFERENT INFORMATION
                    </div>
                    ${renderInfoList(link.different_attributes, "No different information returned.")}

                    <div class="section-heading text-warning-emphasis">
                        <i class="bi bi-question-circle me-1"></i> MISSING INFORMATION
                    </div>
                    ${renderInfoList(link.missing_attributes, "No missing information returned.")}
                </div>

                ${link.explanation ? `
                    <div class="mt-3 p-3 rounded-3 bg-light">
                        <div class="section-heading mt-0">COMPARISON EXPLANATION</div>
                        <div class="small text-secondary">
                            ${escapeHTML(link.explanation)}
                        </div>
                    </div>
                ` : ""}

                <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mt-3 pt-3 border-top">
                    <div class="fir-meta">
                        Model: ${escapeHTML(link.ml_model_version || "Not specified")}
                    </div>

                    <div class="d-flex flex-wrap gap-2">
                        <button class="btn btn-outline-secondary btn-review"
                                type="button"
                                onclick="openHistory(${id})">
                            <i class="bi bi-clock-history me-1"></i> History
                        </button>

                        <button class="btn btn-primary btn-review"
                                type="button"
                                onclick="openReview(${id})">
                            <i class="bi bi-clipboard-check me-1"></i> Review Link
                        </button>
                    </div>
                </div>

                ${link.review_remarks ? `
                    <div class="fir-meta mt-2">
                        Latest remarks: ${escapeHTML(link.review_remarks)}
                    </div>
                ` : ""}

            </article>
        `;
    }).join("");
}


// =====================================================
// OPEN REVIEW MODAL
// =====================================================

function openReview(linkId) {
    const link = allLinks.find(item => Number(item.id) === Number(linkId));

    if (!link) {
        showAlert("Candidate link not found. Refresh the list.", "warning");
        return;
    }

    document.getElementById("reviewLinkId").value = linkId;
    document.getElementById("reviewStatus").value =
        link.review_status === "PENDING"
            ? "ACCEPTED"
            : link.review_status;

    document.getElementById("reviewRemarks").value = "";

    reviewModal.show();
}


// =====================================================
// SUBMIT OFFICER REVIEW
// =====================================================

async function submitReview() {
    const linkId = document.getElementById("reviewLinkId").value;
    const reviewStatus = document.getElementById("reviewStatus").value;
    const reviewRemarks = document.getElementById("reviewRemarks").value.trim();

    if (!linkId) {
        showAlert("Invalid candidate link.", "danger");
        return;
    }

    if (!reviewRemarks) {
        showAlert("Please enter review remarks.", "warning");
        return;
    }

    const submitButton = document.getElementById("submitReviewBtn");

    submitButton.disabled = true;
    submitButton.textContent = "Saving...";

    try {
        await apiRequest(
            `/api/linking/links/${encodeURIComponent(linkId)}/review`,
            {
                method: "PATCH",
                body: JSON.stringify({
                    review_status: reviewStatus,
                    review_remarks: reviewRemarks
                })
            }
        );

        reviewModal.hide();

        showAlert("Review decision saved successfully.", "success");

        await loadLinks();

    } catch (error) {
        showAlert(`Unable to save review: ${error.message}`, "danger");
    } finally {
        submitButton.disabled = false;
        submitButton.textContent = "Save Review";
    }
}


// =====================================================
// REVIEW HISTORY
// =====================================================

async function openHistory(linkId) {
    const historyContent = document.getElementById("historyContent");

    historyContent.innerHTML = `
        <div class="empty-state">
            <i class="bi bi-arrow-repeat"></i>
            Loading review history...
        </div>
    `;

    historyModal.show();

    try {
        const data = await apiRequest(
            `/api/linking/links/${encodeURIComponent(linkId)}/history`
        );

        const historyItems = getArray(data);

        if (!historyItems.length) {
            historyContent.innerHTML = `
                <div class="empty-state">
                    <i class="bi bi-clock-history"></i>
                    No review history available for this candidate link.
                </div>
            `;
            return;
        }

        historyContent.innerHTML = `
            <div class="mb-3 small text-muted">
                Candidate Link #${escapeHTML(linkId)}
            </div>

            ${historyItems.map(item => {
                const officer = item.reviewed_by_name ||
                    (item.reviewed_by
                        ? `Officer ID #${item.reviewed_by}`
                        : "Officer information unavailable");

                return `
                    <div class="history-item">
                        <div class="history-title">
                            ${escapeHTML(getStatusLabel(item.new_status))}
                        </div>

                        <div class="history-meta">
                            Previous status:
                            ${escapeHTML(getStatusLabel(item.previous_status || "Not available"))}
                        </div>

                        <div class="history-meta">
                            Reviewed by: ${escapeHTML(officer)}
                        </div>

                        <div class="history-meta">
                            Date: ${escapeHTML(formatDate(item.reviewed_at))}
                        </div>

                        ${item.review_remarks ? `
                            <div class="mt-2 text-secondary">
                                Remarks: ${escapeHTML(item.review_remarks)}
                            </div>
                        ` : ""}
                    </div>
                `;
            }).join("")}
        `;

    } catch (error) {
        historyContent.innerHTML = `
            <div class="alert alert-danger small">
                Unable to load review history: ${escapeHTML(error.message)}
            </div>
        `;
    }
}


// =====================================================
// EVENT LISTENERS
// =====================================================

generateBtn.addEventListener("click", generateCandidates);

refreshBtn.addEventListener("click", loadLinks);

statusFilter.addEventListener("change", loadLinks);

document.getElementById("submitReviewBtn")
    .addEventListener("click", submitReview);


// =====================================================
// INITIALIZE PAGE
// =====================================================

async function initializePage() {
    await loadFIRs();
    await loadLinks();
}

initializePage();
