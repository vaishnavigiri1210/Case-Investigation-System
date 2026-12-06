
"use strict";

/* =========================================================
   POLICE CASE SYSTEM
   File: frontend/assets/js/evidence_management.js

   Features:
   1. Normal evidence upload for own-station FIRs
   2. Special FIR evidence upload
   3. Station-wise evidence lookup
   4. Evidence access requests
   5. Chief Officer approval/rejection
   6. Approved shared evidence download
   7. Role-based UI visibility
   8. Unlinked evidence and FIR discovery
   9. Cross-station evidence discovery
   10. My Station Evidence Register with role-based actions

   Backend authorization is still mandatory.
========================================================= */

(() => {
    if (window.__EVIDENCE_MANAGEMENT_INITIALIZED) return;
    window.__EVIDENCE_MANAGEMENT_INITIALIZED = true;

    // =====================================================
    // CONFIGURATION
    // =====================================================

    const API_BASE = window.location.origin;
    const MAX_FILE_SIZE = 20 * 1024 * 1024;

    const ENDPOINTS = {
        profile: "/api/profile/me",
        firs: "/api/firs/",

        evidenceUpload: firId =>
            `/api/evidence/upload/${encodeURIComponent(firId)}`,

        evidenceList: firId =>
            `/api/evidence/fir/${encodeURIComponent(firId)}`,

        unlinkedEvidence: "/api/evidence/unlinked",
        allStationEvidence: "/api/evidence/station-register",

        evidenceCandidates: evidenceId =>
            `/api/evidence-discovery/${encodeURIComponent(evidenceId)}/candidates`,

        crossStationAvailableEvidence:
            "/api/evidence-discovery/available",

        crossStationCandidates: evidenceId =>
            `/api/evidence-discovery/${encodeURIComponent(evidenceId)}/candidates`,

        createCrossStationEvidenceRequest:
            "/api/evidence-discovery/requests",

        evidenceDownload: evidenceId =>
            `/api/evidence/${encodeURIComponent(evidenceId)}/download`,

        evidenceDelete: evidenceId =>
            `/api/evidence/${encodeURIComponent(evidenceId)}`,

        evidenceLookup: firNumber =>
            `/api/evidence/lookup?fir_number=${encodeURIComponent(firNumber)}`,

        specialEvidenceUpload: "/api/evidence/special-upload",

        coordinationRequests: direction =>
            `/api/coordination/requests?request_type=EVIDENCE&direction=${encodeURIComponent(direction)}`,

        createRequest: "/api/coordination/requests",

        decideRequest: requestId =>
            `/api/coordination/requests/${encodeURIComponent(requestId)}/decision`,

        sharedDownload: requestId =>
            `/api/coordination/requests/${encodeURIComponent(requestId)}/evidence-download`
    };

    // =====================================================
    // PAGE ELEMENTS
    // =====================================================

    const page = document.querySelector(".evidence-page");
    const pageMessage = document.getElementById("pageMessage");

    const firSelect = document.getElementById("firId");
    const filterFirSelect = document.getElementById("filterFirId");

    const evidenceForm = document.getElementById("evidenceForm");
    const evidenceTableBody = document.getElementById("evidenceTableBody");
    const uploadButton = document.getElementById("uploadButton");

    const firNumberInput = document.getElementById("firNumber");
    const firTitleInput = document.getElementById("firTitle");

    const previewFirNumber = document.getElementById("previewFirNumber");
    const previewFirTitle = document.getElementById("previewFirTitle");

    const searchEvidenceInput = document.getElementById("searchEvidence");
    const recordsCount = document.getElementById("recordsCount");

    const specialLookupForm = document.getElementById("specialLookupForm");
    const specialFirNumberInput = document.getElementById("specialFirNumber");
    const specialFirMessage = document.getElementById("specialFirMessage");
    const specialFirMatches = document.getElementById("specialFirMatches");
    const specialEvidenceForm = document.getElementById("specialEvidenceForm");

    const lookupForm = document.getElementById("lookupForm");
    const lookupFirNumberInput = document.getElementById("lookupFirNumber");
    const lookupFirDetails = document.getElementById("lookupFirDetails");
    const lookupResults = document.getElementById("lookupResults");

    const sentRequestsList = document.getElementById("sentRequestsList");
    const receivedRequestsList = document.getElementById("receivedRequestsList");
    const sharedEvidenceList = document.getElementById("sharedEvidenceList");

    const unlinkedEvidenceList = document.getElementById("unlinkedEvidenceList");
    const unlinkedEvidenceCount = document.getElementById("unlinkedEvidenceCount");
    const evidenceDiscoveryResults = document.getElementById("evidenceDiscoveryResults");
    const refreshUnlinkedEvidenceButton =
        document.getElementById("refreshUnlinkedEvidence");

    // MY STATION EVIDENCE REGISTER

    const allStationEvidenceTableBody =
        document.getElementById("allStationEvidenceTableBody");

    const allStationEvidenceCount =
        document.getElementById("allStationEvidenceCount");

    const allStationEvidenceSearch =
        document.getElementById("allStationEvidenceSearch");

    const allStationEvidenceStatusFilter =
        document.getElementById("allStationEvidenceStatusFilter");

    const refreshAllStationEvidenceButton =
        document.getElementById("refreshAllStationEvidence");

    // =====================================================
    // APPLICATION STATE
    // =====================================================

    let currentUser = null;
    let currentRole = "";
    let currentStationId = null;

    let allStationEvidenceRecords = [];
    let registeredFirs = [];
    let evidenceRecords = [];
    let unlinkedEvidenceRecords = [];

    let crossStationEvidenceRecords = [];
    let crossStationCandidateRecords = [];
    let selectedCrossStationEvidence = null;

    let specialFirMatchesData = [];
    let lookupResultsData = [];

    // =====================================================
    // AUTHENTICATION
    // =====================================================

    function getToken() {
        return sessionStorage.getItem("access_token");
    }

    function authHeaders(extraHeaders = {}) {
        const token = getToken();

        return {
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
            ...extraHeaders
        };
    }

    function checkAuthentication() {
        if (!getToken()) {
            window.location.href = "/";
            return false;
        }

        return true;
    }

    // =====================================================
    // COMMON UTILITIES
    // =====================================================

    function showMessage(message, type = "info") {
        if (!pageMessage) return;

        pageMessage.className = `alert alert-${type} message-area`;
        pageMessage.textContent = message;
        pageMessage.style.display = "block";

        window.scrollTo({
            top: 0,
            behavior: "smooth"
        });
    }

    function hideMessage() {
        if (pageMessage) {
            pageMessage.style.display = "none";
        }
    }

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        })[character]);
    }

    function getErrorMessage(data, fallback = "Something went wrong.") {
        if (typeof data?.detail === "string") {
            return data.detail;
        }

        if (Array.isArray(data?.detail)) {
            return data.detail
                .map(item => item.msg || "Invalid input")
                .join(", ");
        }

        if (typeof data?.message === "string") {
            return data.message;
        }

        return fallback;
    }

    async function parseResponse(response) {
        return response.json().catch(() => ({}));
    }

    async function apiRequest(url, options = {}) {
        const response = await fetch(`${API_BASE}${url}`, {
            ...options,
            headers: {
                ...authHeaders(),
                ...(options.headers || {})
            }
        });

        const data = await parseResponse(response);

        if (!response.ok) {
            throw new Error(
                getErrorMessage(data, `Request failed (${response.status}).`)
            );
        }

        return data;
    }

    function normalizeList(data) {
        if (Array.isArray(data)) return data;
        if (Array.isArray(data?.items)) return data.items;
        if (Array.isArray(data?.firs)) return data.firs;
        if (Array.isArray(data?.results)) return data.results;
        if (Array.isArray(data?.requests)) return data.requests;
        if (Array.isArray(data?.evidence)) return data.evidence;
        if (Array.isArray(data?.records)) return data.records;

        return [];
    }

    function getFirNumber(fir) {
        return (
            fir?.fir_number ??
            fir?.fir_no ??
            fir?.firNumber ??
            `FIR ID ${fir?.id ?? "-"}`
        );
    }

    function getFirTitle(fir) {
        return (
            fir?.fir_title ??
            fir?.case_title ??
            fir?.title ??
            fir?.subject ??
            fir?.crime_type ??
            "Case title not available"
        );
    }

    function getStationName(item) {
        return (
            item?.station_name ??
            item?.original_station ??
            item?.custodian_station ??
            item?.station ??
            "Station not available"
        );
    }

    function formatDate(value) {
        if (!value) return "-";

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) return "-";

        return date.toLocaleString("en-IN");
    }

    function formatFileSize(bytes) {
        const size = Number(bytes);

        if (!Number.isFinite(size) || size < 0) return "-";
        if (size < 1024) return `${size} B`;
        if (size < 1024 * 1024) return `${(size / 1024).toFixed(2)} KB`;

        return `${(size / (1024 * 1024)).toFixed(2)} MB`;
    }

    function emptyState(message, icon = "bi-inbox") {
        return `
            <div class="empty-state">
                <i class="bi ${icon}"></i>
                ${escapeHTML(message)}
            </div>
        `;
    }

    function showInlineMessage(element, message, type = "info") {
        if (!element) return;

        element.innerHTML = `
            <div class="alert alert-${type} mb-0">
                ${escapeHTML(message)}
            </div>
        `;
    }

    function setButtonLoading(button, loading, loadingText = "Please wait...") {
        if (!button) return;

        if (loading) {
            if (!button.dataset.originalHtml) {
                button.dataset.originalHtml = button.innerHTML;
            }

            button.disabled = true;
            button.innerHTML = `
                <span class="spinner-border spinner-border-sm me-2"></span>
                ${escapeHTML(loadingText)}
            `;
        } else {
            button.disabled = false;

            if (button.dataset.originalHtml) {
                button.innerHTML = button.dataset.originalHtml;
                delete button.dataset.originalHtml;
            }
        }
    }

    function fileIsValid(file) {
        if (!file) {
            showMessage("Please select an evidence file.", "warning");
            return false;
        }

        if (file.size <= 0) {
            showMessage("The selected file is empty.", "warning");
            return false;
        }

        if (file.size > MAX_FILE_SIZE) {
            showMessage("File size must not exceed 20 MB.", "warning");
            return false;
        }

        return true;
    }

    // =====================================================
    // ROLE AND STATION ACCESS
    // =====================================================

    function applyRoleVisibility() {
        document.querySelectorAll("[data-role-access]").forEach(section => {
            const allowedRoles = section.dataset.roleAccess
                .split(",")
                .map(role => role.trim().toUpperCase());

            section.classList.toggle(
                "hidden",
                !allowedRoles.includes(currentRole)
            );
        });

        const receivedSection =
            document.getElementById("receivedRequestsSection");

        const sharedSection =
            document.getElementById("sharedEvidenceSection");

        if (receivedSection) {
            receivedSection.classList.toggle(
                "hidden",
                currentRole !== "STATION_OFFICER"
            );
        }

        if (sharedSection) {
            sharedSection.classList.toggle(
                "hidden",
                currentRole !== "STATION_OFFICER"
            );
        }
    }

    async function loadCurrentProfile() {
        const profile = await apiRequest(ENDPOINTS.profile);

        currentUser = profile;
        currentRole = String(profile.role || "").toUpperCase();
        currentStationId = profile.station_id ?? null;

        if (!currentRole) {
            throw new Error("Your account role could not be identified.");
        }

        if (currentRole === "ADMIN") {
            if (page) {
                page.innerHTML = `
                    <div class="alert alert-danger mt-4">
                        <h4 class="alert-heading">
                            <i class="bi bi-shield-lock-fill me-2"></i>
                            Access Restricted
                        </h4>
                        Evidence Management is not available to administrator accounts.
                    </div>
                `;
            }

            return false;
        }

        if (!["STATION_OFFICER", "INVESTIGATOR"].includes(currentRole)) {
            throw new Error(
                "Your role is not authorized to access Evidence Management."
            );
        }

        if (currentStationId === null || currentStationId === undefined) {
            throw new Error(
                "Your account is not assigned to a police station."
            );
        }

        applyRoleVisibility();

        return true;
    }

    // =====================================================
    // FIR INFORMATION
    // =====================================================

    function resetFirDetails() {
        if (firNumberInput) firNumberInput.value = "";
        if (firTitleInput) firTitleInput.value = "";

        if (previewFirNumber) {
            previewFirNumber.textContent = "Not selected";
        }

        if (previewFirTitle) {
            previewFirTitle.textContent = "Not selected";
        }
    }

    async function loadRegisteredFirs() {
        if (!firSelect || !filterFirSelect) return;

        firSelect.innerHTML =
            `<option value="">Loading registered FIRs...</option>`;

        filterFirSelect.innerHTML =
            `<option value="">Select an FIR</option>`;

        if (uploadButton) uploadButton.disabled = true;

        resetFirDetails();

        const data = await apiRequest(ENDPOINTS.firs);

        registeredFirs = normalizeList(data).filter(fir =>
            fir && fir.id !== undefined && fir.id !== null
        );

        if (registeredFirs.length === 0) {
            firSelect.innerHTML =
                `<option value="">No registered FIRs available</option>`;

            filterFirSelect.innerHTML =
                `<option value="">No FIR records available</option>`;

            showMessage(
                "No FIR records are available for your station.",
                "warning"
            );

            return;
        }

        const options = registeredFirs.map(fir => `
            <option value="${escapeHTML(fir.id)}">
                ${escapeHTML(getFirNumber(fir))} — ${escapeHTML(getFirTitle(fir))}
            </option>
        `).join("");

        firSelect.innerHTML = `
            <option value="">Select a registered FIR</option>
            ${options}
        `;

        filterFirSelect.innerHTML = `
            <option value="">Select an FIR to view evidence</option>
            ${options}
        `;

        if (uploadButton) uploadButton.disabled = false;
    }

    function handleFirSelection() {
        hideMessage();

        const selectedId = firSelect.value;

        if (!selectedId) {
            resetFirDetails();
            return;
        }

        const selectedFir = registeredFirs.find(
            fir => String(fir.id) === String(selectedId)
        );

        if (!selectedFir) {
            resetFirDetails();
            showMessage("Selected FIR could not be found.", "danger");
            return;
        }

        const number = getFirNumber(selectedFir);
        const title = getFirTitle(selectedFir);

        if (firNumberInput) firNumberInput.value = number;
        if (firTitleInput) firTitleInput.value = title;

        if (previewFirNumber) previewFirNumber.textContent = number;
        if (previewFirTitle) previewFirTitle.textContent = title;

        filterFirSelect.value = String(selectedFir.id);

        loadEvidence(selectedFir.id);
    }

    // =====================================================
    // NORMAL EVIDENCE UPLOAD
    // =====================================================

    async function handleNormalEvidenceUpload(event) {
        event.preventDefault();
        hideMessage();

        const firId = firSelect.value;

        const title =
            document.getElementById("evidenceTitle").value.trim();

        const type =
            document.getElementById("evidenceType").value;

        const description =
            document.getElementById("description").value.trim();

        const file =
            document.getElementById("evidenceFile").files[0];

        const selectedFir = registeredFirs.find(
            fir => String(fir.id) === String(firId)
        );

        if (!selectedFir) {
            showMessage(
                "Please select a valid FIR registered at your station.",
                "warning"
            );
            return;
        }

        if (!title || !type) {
            showMessage(
                "Please complete the required evidence fields.",
                "warning"
            );
            return;
        }

        if (!fileIsValid(file)) return;

        const formData = new FormData();

        formData.append("evidence_title", title);
        formData.append("evidence_type", type);
        formData.append("description", description);
        formData.append("file", file);

        setButtonLoading(uploadButton, true, "Uploading evidence...");

        try {
            const response = await fetch(
                `${API_BASE}${ENDPOINTS.evidenceUpload(firId)}`,
                {
                    method: "POST",
                    headers: authHeaders(),
                    body: formData
                }
            );

            const data = await parseResponse(response);

            if (!response.ok) {
                throw new Error(
                    getErrorMessage(data, "Evidence upload failed.")
                );
            }

            const reference = data.reference_number
                ? ` Reference: ${data.reference_number}`
                : "";

            showMessage(
                `Evidence uploaded successfully for FIR ${getFirNumber(selectedFir)}.${reference}`,
                "success"
            );

            document.getElementById("evidenceTitle").value = "";
            document.getElementById("evidenceType").value = "";
            document.getElementById("evidenceFile").value = "";
            document.getElementById("description").value = "";

            filterFirSelect.value = String(firId);

            await Promise.all([
                loadEvidence(firId),
                loadAllStationEvidence()
            ]);

        } catch (error) {
            showMessage(error.message, "danger");
        } finally {
            setButtonLoading(uploadButton, false);
        }
    }

    // =====================================================
    // LOAD OWN-STATION EVIDENCE
    // =====================================================

    async function loadEvidence(firId) {
        if (!evidenceTableBody) return;

        evidenceTableBody.innerHTML = `
            <tr>
                <td colspan="7" class="empty-state">
                    Loading evidence records...
                </td>
            </tr>
        `;

        if (!firId) {
            evidenceRecords = [];
            updateRecordsCount();

            evidenceTableBody.innerHTML = `
                <tr>
                    <td colspan="7" class="empty-state">
                        Select an FIR to view evidence.
                    </td>
                </tr>
            `;

            return;
        }

        try {
            const data = await apiRequest(
                ENDPOINTS.evidenceList(firId)
            );

            evidenceRecords = normalizeList(data);

            renderEvidence();

        } catch (error) {
            evidenceRecords = [];
            updateRecordsCount();

            evidenceTableBody.innerHTML = `
                <tr>
                    <td colspan="7" class="empty-state">
                        ${escapeHTML(error.message)}
                    </td>
                </tr>
            `;
        }
    }

    function updateRecordsCount(count = evidenceRecords.length) {
        if (!recordsCount) return;

        recordsCount.textContent =
            `${count} evidence record${count === 1 ? "" : "s"}`;
    }

    function renderEvidence() {
        if (!evidenceTableBody) return;

        const searchText = (searchEvidenceInput?.value || "")
            .trim()
            .toLowerCase();

        const selectedFir = registeredFirs.find(
            fir => String(fir.id) === String(filterFirSelect?.value)
        );

        const firNumber = selectedFir
            ? getFirNumber(selectedFir)
            : "-";

        const filtered = evidenceRecords.filter(item => {
            const reference =
                String(item.reference_number || "").toLowerCase();

            const title =
                String(item.evidence_title || "").toLowerCase();

            const filename =
                String(item.original_filename || "").toLowerCase();

            const type =
                String(item.evidence_type || "").toLowerCase();

            return (
                reference.includes(searchText) ||
                title.includes(searchText) ||
                filename.includes(searchText) ||
                type.includes(searchText)
            );
        });

        updateRecordsCount(filtered.length);

        if (filtered.length === 0) {
            evidenceTableBody.innerHTML = `
                <tr>
                    <td colspan="7" class="empty-state">
                        <i class="bi bi-search"></i>
                        No evidence records found.
                    </td>
                </tr>
            `;
            return;
        }

        evidenceTableBody.innerHTML = filtered.map(item => {
            const reference =
                item.reference_number || `EVD-${item.id}`;

            const deleteButton = currentRole === "STATION_OFFICER"
                ? `
                    <button
                        type="button"
                        class="action-link text-danger"
                        data-own-delete="${escapeHTML(item.id)}">
                        <i class="bi bi-trash me-1"></i>
                        Delete
                    </button>
                `
                : "";

            return `
                <tr>
                    <td>
                        <span class="evidence-ref">
                            ${escapeHTML(reference)}
                        </span>
                    </td>

                    <td>
                        ${escapeHTML(item.fir_number || firNumber)}
                    </td>

                    <td class="evidence-title-cell">
                        ${escapeHTML(item.evidence_title || "-")}
                    </td>

                    <td>
                        <span class="type-badge">
                            ${escapeHTML(item.evidence_type || "-")}
                        </span>
                    </td>

                    <td>
                        ${escapeHTML(item.original_filename || "-")}
                    </td>

                    <td>
                        ${escapeHTML(formatDate(item.uploaded_at))}
                    </td>

                    <td>
                        <div class="d-flex align-items-center gap-2">

                            <button
                                type="button"
                                class="action-link"
                                data-own-download="${escapeHTML(item.id)}">
                                <i class="bi bi-download me-1"></i>
                                Download
                            </button>

                            ${deleteButton}

                        </div>
                    </td>
                </tr>
            `;
        }).join("");
    }

    // =====================================================
    // FILE DOWNLOAD HELPER
    // =====================================================

    function getFilenameFromResponse(response, fallback) {
        const disposition =
            response.headers.get("Content-Disposition") || "";

        const utfMatch =
            disposition.match(/filename\*=UTF-8''([^;]+)/i);

        if (utfMatch?.[1]) {
            try {
                return decodeURIComponent(utfMatch[1]);
            } catch {
                return fallback;
            }
        }

        const normalMatch =
            disposition.match(/filename="?([^";]+)"?/i);

        return normalMatch?.[1] || fallback;
    }

    async function downloadFile(url, fallbackFilename, button = null) {
        if (button) {
            button.disabled = true;
            button.dataset.originalHtml = button.innerHTML;

            button.innerHTML = `
                <span class="spinner-border spinner-border-sm me-1"></span>
                Downloading
            `;
        }

        try {
            const response = await fetch(`${API_BASE}${url}`, {
                method: "GET",
                headers: authHeaders()
            });

            if (!response.ok) {
                const data = await parseResponse(response);

                throw new Error(
                    getErrorMessage(data, "Unable to download evidence.")
                );
            }

            const blob = await response.blob();

            if (!blob.size) {
                throw new Error(
                    "The server returned an empty evidence file."
                );
            }

            const filename = getFilenameFromResponse(
                response,
                fallbackFilename
            );

            const objectUrl = URL.createObjectURL(blob);
            const link = document.createElement("a");

            link.href = objectUrl;
            link.download = filename;

            document.body.appendChild(link);
            link.click();
            link.remove();

            window.setTimeout(
                () => URL.revokeObjectURL(objectUrl),
                1500
            );

        } catch (error) {
            showMessage(error.message, "danger");
        } finally {
            if (button) {
                button.disabled = false;

                button.innerHTML =
                    button.dataset.originalHtml ||
                    `<i class="bi bi-download me-1"></i>Download`;

                delete button.dataset.originalHtml;
            }
        }
    }

    async function deleteOwnEvidence(evidenceId, button) {
        if (currentRole !== "STATION_OFFICER") {
            showMessage(
                "Only Chief Officer can delete evidence records.",
                "danger"
            );
            return;
        }

        if (!evidenceId) {
            showMessage("Invalid evidence ID.", "danger");
            return;
        }

        const confirmed = window.confirm(
            "Are you sure you want to delete this evidence record?"
        );

        if (!confirmed) return;

        const selectedFirId = filterFirSelect?.value;

        setButtonLoading(button, true, "Deleting...");

        try {
            await apiRequest(
                ENDPOINTS.evidenceDelete(evidenceId),
                { method: "DELETE" }
            );

            showMessage(
                "Evidence record deleted successfully.",
                "success"
            );

            await Promise.all([
                loadEvidence(selectedFirId),
                loadAllStationEvidence()
            ]);

        } catch (error) {
            showMessage(error.message, "danger");
        } finally {
            setButtonLoading(button, false);
        }
    }

    // =====================================================
    // SPECIAL FIR LOOKUP
    // =====================================================

    function normalizeLookupResults(data) {
        if (Array.isArray(data?.items)) return data.items;
        if (Array.isArray(data?.results)) return data.results;
        if (Array.isArray(data)) return data;
        if (data?.fir_id || data?.id) return [data];

        return [];
    }

    async function searchSpecialFir(event) {
        event.preventDefault();

        const firNumber = specialFirNumberInput.value.trim();

        if (!firNumber) {
            showInlineMessage(
                specialFirMessage,
                "Enter the original FIR number.",
                "warning"
            );
            return;
        }

        specialFirMatchesData = [];

        specialFirMatches.innerHTML = emptyState(
            "Searching for the original FIR...",
            "bi-search"
        );

        specialEvidenceForm.style.display = "none";
        specialFirMessage.innerHTML = "";

        const button =
            document.getElementById("specialFirLookupButton");

        setButtonLoading(button, true, "Searching...");

        try {
            const data = await apiRequest(
                ENDPOINTS.evidenceLookup(firNumber)
            );

            specialFirMatchesData = normalizeLookupResults(data);

            if (specialFirMatchesData.length === 0) {
                specialFirMatches.innerHTML = emptyState(
                    "No FIR was found with that exact FIR number.",
                    "bi-file-earmark-x"
                );
                return;
            }

            renderSpecialFirMatches();

        } catch (error) {
            specialFirMatches.innerHTML = emptyState(
                error.message,
                "bi-exclamation-circle"
            );
        } finally {
            setButtonLoading(button, false);
        }
    }

    function renderSpecialFirMatches() {
        if (!specialFirMatchesData.length) return;

        specialFirMatches.innerHTML = `
            <div class="mb-2 fw-bold" style="font-size:12px;color:#52647a;">
                FIR SEARCH RESULTS — SELECT THE CORRECT ORIGINAL FIR
            </div>

            ${specialFirMatchesData.map((fir, index) => {
                const firNumber =
                    fir.fir_number || getFirNumber(fir);

                const title =
                    fir.fir_title || fir.title || getFirTitle(fir);

                const station =
                    fir.original_station ||
                    fir.station_name ||
                    "Station not available";

                return `
                    <div class="station-result">
                        <div class="station-result-header">
                            <div>
                                <div class="station-name">
                                    ${escapeHTML(firNumber)}
                                </div>

                                <div class="result-meta">
                                    Case: ${escapeHTML(title)}
                                </div>

                                <div class="result-meta">
                                    Registered at: ${escapeHTML(station)}
                                </div>
                            </div>

                            <button
                                type="button"
                                class="btn-primary-custom"
                                data-select-special-fir="${index}">
                                Select this FIR
                            </button>
                        </div>
                    </div>
                `;
            }).join("")}
        `;
    }

    function selectSpecialFir(index) {
        const fir = specialFirMatchesData[index];

        if (!fir) return;

        const firId = fir.fir_id ?? fir.id;

        const firNumber =
            fir.fir_number || getFirNumber(fir);

        const title =
            fir.fir_title || fir.title || getFirTitle(fir);

        const station =
            fir.original_station ||
            fir.station_name ||
            "Station not available";

        if (!firId) {
            showInlineMessage(
                specialFirMessage,
                "The selected FIR response does not contain a valid FIR ID.",
                "danger"
            );
            return;
        }

        document.getElementById("specialFirId").value = firId;

        document.getElementById("specialSelectedFir").textContent =
            `${firNumber} — ${title}`;

        document.getElementById("specialOriginalStation").textContent =
            station;

        specialEvidenceForm.style.display = "flex";

        showInlineMessage(
            specialFirMessage,
            "Original FIR selected. You can now upload evidence under your station's custody.",
            "success"
        );

        specialEvidenceForm.scrollIntoView({
            behavior: "smooth",
            block: "center"
        });
    }

    // =====================================================
    // SPECIAL FIR EVIDENCE UPLOAD
    // =====================================================

    async function uploadSpecialEvidence(event) {
        event.preventDefault();

        const firId =
            document.getElementById("specialFirId").value;

        const title =
            document.getElementById("specialEvidenceTitle").value.trim();

        const type =
            document.getElementById("specialEvidenceType").value;

        const description =
            document.getElementById("specialEvidenceDescription").value.trim();

        const file =
            document.getElementById("specialEvidenceFile").files[0];

        const button =
            document.getElementById("specialEvidenceUploadButton");

        if (!firId) {
            showInlineMessage(
                specialFirMessage,
                "Select the original FIR before uploading evidence.",
                "warning"
            );
            return;
        }

        if (!title || !type) {
            showInlineMessage(
                specialFirMessage,
                "Enter the evidence title and select the evidence type.",
                "warning"
            );
            return;
        }

        if (!fileIsValid(file)) return;

        const formData = new FormData();

        formData.append("fir_id", firId);
        formData.append("evidence_title", title);
        formData.append("evidence_type", type);
        formData.append("description", description);
        formData.append("file", file);

        setButtonLoading(
            button,
            true,
            "Uploading special evidence..."
        );

        try {
            const response = await fetch(
                `${API_BASE}${ENDPOINTS.specialEvidenceUpload}`,
                {
                    method: "POST",
                    headers: authHeaders(),
                    body: formData
                }
            );

            const data = await parseResponse(response);

            if (!response.ok) {
                throw new Error(
                    getErrorMessage(
                        data,
                        "Special evidence upload failed."
                    )
                );
            }

            const reference = data.reference_number
                ? ` Evidence Reference: ${data.reference_number}`
                : "";

            showInlineMessage(
                specialFirMessage,
                `Special evidence uploaded successfully.${reference}`,
                "success"
            );

            document.getElementById("specialEvidenceTitle").value = "";
            document.getElementById("specialEvidenceType").value = "";
            document.getElementById("specialEvidenceDescription").value = "";
            document.getElementById("specialEvidenceFile").value = "";

            specialEvidenceForm.style.display = "none";

            await loadAllStationEvidence();

            const lookupNumber =
                lookupFirNumberInput?.value.trim();

            if (lookupNumber) {
                await performCrossStationLookup(null, lookupNumber);
            }

        } catch (error) {
            showInlineMessage(
                specialFirMessage,
                error.message,
                "danger"
            );
        } finally {
            setButtonLoading(button, false);
        }
    }

    function cancelSpecialEvidence() {
        specialEvidenceForm.reset();
        specialEvidenceForm.style.display = "none";

        document.getElementById("specialFirId").value = "";
        document.getElementById("specialSelectedFir").textContent = "-";
        document.getElementById("specialOriginalStation").textContent = "-";

        specialFirMessage.innerHTML = "";
    }

    // =====================================================
    // UNLINKED EVIDENCE & FIR DISCOVERY
    // =====================================================

    async function loadUnlinkedEvidence() {
        if (!unlinkedEvidenceList) return;

        unlinkedEvidenceList.innerHTML = emptyState(
            "Loading unlinked evidence...",
            "bi-hourglass-split"
        );

        if (evidenceDiscoveryResults) {
            evidenceDiscoveryResults.innerHTML = "";
        }

        try {
            const data = await apiRequest(
                ENDPOINTS.unlinkedEvidence
            );

            unlinkedEvidenceRecords = normalizeList(data);

            if (unlinkedEvidenceCount) {
                unlinkedEvidenceCount.textContent =
                    `${unlinkedEvidenceRecords.length} unlinked evidence record${unlinkedEvidenceRecords.length === 1 ? "" : "s"}`;
            }

            if (!unlinkedEvidenceRecords.length) {
                unlinkedEvidenceList.innerHTML = emptyState(
                    "No unlinked evidence is currently held by your station.",
                    "bi-folder2-open"
                );
                return;
            }

            unlinkedEvidenceList.innerHTML =
                unlinkedEvidenceRecords.map(item => `
                    <article
                        class="request-card"
                        data-unlinked-evidence="${escapeHTML(item.id)}">

                        <div class="d-flex justify-content-between align-items-start gap-3 flex-wrap">
                            <div class="flex-grow-1">

                                <h3>
                                    ${escapeHTML(item.evidence_title || "Untitled evidence")}
                                </h3>

                                <p class="mb-1">
                                    <strong>Reference:</strong>
                                    ${escapeHTML(item.reference_number || "-")}
                                </p>

                                <p class="mb-1">
                                    <strong>Evidence ID:</strong>
                                    ${escapeHTML(item.id)}
                                </p>

                                <p class="mb-1">
                                    <strong>Category:</strong>
                                    ${escapeHTML(item.evidence_type || "-")}
                                </p>

                                <p class="mb-1">
                                    <strong>File:</strong>
                                    ${escapeHTML(item.original_filename || "-")}
                                </p>

                                <p class="mb-1">
                                    <strong>Status:</strong>
                                    <span class="status-badge status-pending">
                                        ${escapeHTML(item.link_status || "UNLINKED")}
                                    </span>
                                </p>

                                <p class="mb-1">
                                    <strong>Uploaded:</strong>
                                    ${escapeHTML(formatDate(item.uploaded_at))}
                                </p>

                                <p class="mb-0">
                                    <strong>Description:</strong>
                                    ${escapeHTML(item.description || "-")}
                                </p>

                            </div>

                            <button
                                type="button"
                                class="btn-primary-custom"
                                data-discover-evidence="${escapeHTML(item.id)}">

                                <i class="bi bi-search me-1"></i>
                                Discover Related FIRs

                            </button>
                        </div>
                    </article>
                `).join("");

        } catch (error) {
            unlinkedEvidenceRecords = [];

            if (unlinkedEvidenceCount) {
                unlinkedEvidenceCount.textContent =
                    "Unable to load unlinked evidence";
            }

            unlinkedEvidenceList.innerHTML = emptyState(
                error.message,
                "bi-exclamation-circle"
            );
        }
    }

    async function discoverRelatedFirs(evidenceId, button) {
        if (!evidenceId || !evidenceDiscoveryResults) return;

        setButtonLoading(button, true, "Discovering...");

        evidenceDiscoveryResults.innerHTML = emptyState(
            "Comparing evidence metadata with FIRs registered at other stations...",
            "bi-hourglass-split"
        );

        try {
            const data = await apiRequest(
                ENDPOINTS.evidenceCandidates(evidenceId)
            );

            const candidates = normalizeList(data);

            if (!candidates.length) {
                evidenceDiscoveryResults.innerHTML = `
                    <div class="fir-preview">
                        <div class="fir-preview-heading">
                            DISCOVERY RESULTS
                        </div>

                        ${emptyState(
                            "No candidate FIRs were found from the available metadata.",
                            "bi-search"
                        )}

                        <p class="field-help mb-0">
                            ${escapeHTML(
                                data.warning ||
                                "Try adding a more descriptive evidence title or description."
                            )}
                        </p>
                    </div>
                `;
                return;
            }

            evidenceDiscoveryResults.innerHTML = `
                <div class="fir-preview">

                    <div class="fir-preview-heading">
                        DISCOVERY RESULTS · ${candidates.length} CANDIDATE FIR(S)
                    </div>

                    <p class="field-help">
                        Method: ${escapeHTML(data.method || "Metadata similarity")}
                    </p>

                    <p class="field-help">
                        ${escapeHTML(
                            data.warning ||
                            "Candidate suggestions require human review."
                        )}
                    </p>

                    ${candidates.map(candidate => `
                        <div class="request-card mt-3">

                            <div class="d-flex justify-content-between align-items-start gap-2 flex-wrap">

                                <div>
                                    <h3>
                                        ${escapeHTML(candidate.fir_number || `FIR ID ${candidate.fir_id}`)}
                                        —
                                        ${escapeHTML(candidate.fir_title || "Untitled FIR")}
                                    </h3>

                                    <p class="mb-1">
                                        <strong>Police Station:</strong>
                                        ${escapeHTML(candidate.station_name || "-")}
                                    </p>

                                    <p class="mb-1">
                                        <strong>Incident Type:</strong>
                                        ${escapeHTML(candidate.incident_type || "-")}
                                    </p>

                                    <p class="mb-1">
                                        <strong>Location:</strong>
                                        ${escapeHTML(candidate.incident_location || "-")}
                                    </p>

                                    <p class="mb-0">
                                        <strong>Matched terms:</strong>
                                        ${escapeHTML(
                                            (candidate.matched_terms || []).join(", ") || "-"
                                        )}
                                    </p>
                                </div>

                                <span class="status-badge status-pending">
                                    ${escapeHTML(candidate.candidate_score ?? 0)}% similarity
                                </span>

                            </div>

                            <p class="field-help mt-2 mb-0">
                                This is only a candidate lead. It does not automatically link the evidence to this FIR.
                            </p>

                        </div>
                    `).join("")}

                </div>
            `;

            evidenceDiscoveryResults.scrollIntoView({
                behavior: "smooth",
                block: "nearest"
            });

        } catch (error) {
            evidenceDiscoveryResults.innerHTML = emptyState(
                error.message,
                "bi-exclamation-circle"
            );
        } finally {
            setButtonLoading(button, false);
        }
    }

    // =====================================================
    // CROSS-STATION EVIDENCE LOOKUP
    // =====================================================

    async function performCrossStationLookup(
        event,
        suppliedFirNumber = null
    ) {
        if (event) event.preventDefault();

        const firNumber = (
            suppliedFirNumber ??
            lookupFirNumberInput.value
        ).trim();

        if (!firNumber) {
            lookupResults.innerHTML = emptyState(
                "Enter an exact FIR number.",
                "bi-search"
            );
            return;
        }

        lookupResultsData = [];

        lookupResults.innerHTML = emptyState(
            "Searching evidence records...",
            "bi-hourglass-split"
        );

        lookupFirDetails.classList.add("hidden");

        const button = document.getElementById("lookupButton");

        if (button) {
            setButtonLoading(button, true, "Searching...");
        }

        try {
            const data = await apiRequest(
                ENDPOINTS.evidenceLookup(firNumber)
            );

            lookupResultsData = normalizeLookupResults(data);

            if (lookupResultsData.length === 0) {
                lookupResults.innerHTML = emptyState(
                    "No FIR or evidence records were found for that exact FIR number.",
                    "bi-file-earmark-x"
                );
                return;
            }

            renderCrossStationLookup();

        } catch (error) {
            lookupResults.innerHTML = emptyState(
                error.message,
                "bi-exclamation-circle"
            );
        } finally {
            if (button) {
                setButtonLoading(button, false);
            }
        }
    }

    function renderCrossStationLookup() {
        const firstFir = lookupResultsData[0];

        if (firstFir) {
            lookupFirDetails.classList.remove("hidden");

            document.getElementById("lookupResultFirNumber").textContent =
                firstFir.fir_number || getFirNumber(firstFir);

            document.getElementById("lookupResultStation").textContent =
                firstFir.original_station ||
                firstFir.station_name ||
                "-";

            document.getElementById("lookupResultTitle").textContent =
                firstFir.fir_title ||
                firstFir.title ||
                getFirTitle(firstFir);
        }

        lookupResults.innerHTML = lookupResultsData.map(fir => {
            const firId = fir.fir_id ?? fir.id;

            const firNumber =
                fir.fir_number || getFirNumber(fir);

            const title =
                fir.fir_title || fir.title || getFirTitle(fir);

            const originalStation =
                fir.original_station ||
                fir.station_name ||
                "Unknown station";

            const groups = Array.isArray(fir.custody_groups)
                ? fir.custody_groups
                : [];

            if (groups.length === 0) {
                return `
                    <div class="station-result">

                        <div class="station-name">
                            ${escapeHTML(firNumber)}
                        </div>

                        <div class="result-meta">
                            Original station: ${escapeHTML(originalStation)}
                        </div>

                        <div class="result-meta">
                            No evidence records are currently available for this FIR.
                        </div>

                    </div>
                `;
            }

            return `
                <div class="station-result">

                    <div class="station-result-header">

                        <div>
                            <div class="station-name">
                                FIR ${escapeHTML(firNumber)}
                            </div>

                            <div class="result-meta">
                                ${escapeHTML(title)}
                            </div>

                            <div class="result-meta">
                                Original FIR station: ${escapeHTML(originalStation)}
                            </div>
                        </div>

                    </div>

                    <div class="section-divider"></div>

                    ${groups.map(group => {
                        const stationId =
                            group.station_id ??
                            group.custodian_station_id;

                        const stationName =
                            group.station_name ||
                            getStationName(group);

                        const records = Array.isArray(group.evidence)
                            ? group.evidence
                            : [];

                        const isOwnStation =
                            String(stationId) === String(currentStationId);

                        return `
                            <div class="mb-3">

                                <div class="station-result-header mb-2">

                                    <div>
                                        <div class="station-name">
                                            <i class="bi bi-building me-1"></i>
                                            ${escapeHTML(stationName)}
                                        </div>

                                        <div class="result-meta">
                                            ${records.length} evidence record${records.length === 1 ? "" : "s"}
                                            ${isOwnStation
                                                ? " — Your station's custody"
                                                : " — Other station's custody"}
                                        </div>
                                    </div>

                                </div>

                                ${records.length === 0
                                    ? `
                                        <div class="result-meta">
                                            No evidence records in this group.
                                        </div>
                                    `
                                    : records.map(item => {
                                        const evidenceId =
                                            item.id ?? item.evidence_id;

                                        const reference =
                                            item.reference_number ||
                                            `EVD-${evidenceId}`;

                                        return `
                                            <div class="request-card">

                                                <h3>
                                                    ${escapeHTML(item.evidence_title || "Evidence")}
                                                </h3>

                                                <p>
                                                    <strong>Reference:</strong>
                                                    <span class="evidence-ref">
                                                        ${escapeHTML(reference)}
                                                    </span>
                                                </p>

                                                <p>
                                                    <strong>Type:</strong>
                                                    ${escapeHTML(item.evidence_type || "-")}
                                                </p>

                                                <p>
                                                    <strong>File:</strong>
                                                    ${escapeHTML(item.original_filename || "-")}
                                                </p>

                                                <p>
                                                    <strong>Uploaded:</strong>
                                                    ${escapeHTML(formatDate(item.uploaded_at))}
                                                </p>

                                                <div class="request-actions">

                                                    ${
                                                        isOwnStation
                                                            ? `
                                                                <span class="status-badge">
                                                                    Held by your station
                                                                </span>
                                                            `
                                                            : `
                                                                <button
                                                                    type="button"
                                                                    class="btn-primary-custom"
                                                                    data-request-evidence="${escapeHTML(evidenceId)}"
                                                                    data-request-fir="${escapeHTML(firId)}"
                                                                    data-request-station="${escapeHTML(stationId)}"
                                                                    data-request-reference="${escapeHTML(reference)}">

                                                                    <i class="bi bi-send me-1"></i>
                                                                    Request Evidence Access

                                                                </button>
                                                            `
                                                    }

                                                </div>

                                            </div>
                                        `;
                                    }).join("")
                                }

                            </div>
                        `;
                    }).join("")}

                </div>
            `;
        }).join("");
    }

    // =====================================================
    // CREATE EVIDENCE ACCESS REQUEST
    // =====================================================

    async function createEvidenceRequest(button) {
        const evidenceId = button.dataset.requestEvidence;
        const firId = button.dataset.requestFir;
        const stationId = button.dataset.requestStation;
        const reference = button.dataset.requestReference;

        if (!evidenceId || !firId || !stationId) {
            showMessage(
                "Required evidence request details are missing.",
                "danger"
            );
            return;
        }

        const message = window.prompt(
            `Explain why your station needs access to ${reference}:`,
            "Requesting access for cross-station investigation and case verification."
        );

        if (message === null) return;

        if (!message.trim()) {
            showMessage(
                "A request explanation is required.",
                "warning"
            );
            return;
        }

        button.disabled = true;
        button.textContent = "Sending request...";

        try {
            await apiRequest(ENDPOINTS.createRequest, {
                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({
                    request_type: "EVIDENCE",
                    fir_id: Number(firId),
                    evidence_id: Number(evidenceId),
                    to_station_id: Number(stationId),
                    request_message: message.trim()
                })
            });

            showMessage(
                `Evidence access request submitted for ${reference}.`,
                "success"
            );

            await loadSentRequests();

        } catch (error) {
            showMessage(error.message, "danger");

            button.disabled = false;

            button.innerHTML = `
                <i class="bi bi-send me-1"></i>
                Request Evidence Access
            `;
        }
    }

    // =====================================================
    // LOAD COORDINATION REQUESTS
    // =====================================================

    async function loadRequestList(direction) {
        const data = await apiRequest(
            ENDPOINTS.coordinationRequests(direction)
        );

        return normalizeList(data);
    }

    function requestStatusClass(status) {
        const normalized =
            String(status || "").toLowerCase();

        if (normalized === "approved") return "status-approved";
        if (normalized === "rejected") return "status-rejected";
        if (normalized === "completed") return "status-completed";

        return "status-pending";
    }

    function renderRequestCard(item, mode) {
        const status =
            String(item.status || "PENDING").toUpperCase();

        const evidenceTitle =
            item.evidence_title || "Evidence";

        const firNumber =
            item.fir_number || `FIR ID ${item.fir_id ?? "-"}`;

        const reference =
            item.evidence_reference ||
            item.reference_number ||
            `Evidence ID ${item.evidence_id ?? "-"}`;

        const stationName = mode === "incoming"
            ? (item.from_station || "Requesting station")
            : (item.to_station || "Holding station");

        let actions = "";

        if (mode === "incoming" && status === "PENDING") {
            actions = `
                <div class="request-actions">

                    <button
                        type="button"
                        class="btn-approve"
                        data-decision-request="${escapeHTML(item.id)}"
                        data-decision-value="APPROVE">

                        <i class="bi bi-check-circle me-1"></i>
                        Approve

                    </button>

                    <button
                        type="button"
                        class="btn-reject"
                        data-decision-request="${escapeHTML(item.id)}"
                        data-decision-value="REJECT">

                        <i class="bi bi-x-circle me-1"></i>
                        Reject

                    </button>

                </div>
            `;
        }

        return `
            <div class="request-card">

                <div class="d-flex justify-content-between align-items-start gap-2 flex-wrap">

                    <h3>
                        ${escapeHTML(evidenceTitle)}
                    </h3>

                    <span class="status-badge ${requestStatusClass(status)}">
                        ${escapeHTML(status)}
                    </span>

                </div>

                <p>
                    <strong>FIR:</strong>
                    ${escapeHTML(firNumber)}
                </p>

                <p>
                    <strong>Evidence reference:</strong>
                    ${escapeHTML(reference)}
                </p>

                <p>
                    <strong>${mode === "incoming"
                        ? "Requesting station"
                        : "Evidence holding station"}:</strong>
                    ${escapeHTML(stationName)}
                </p>

                <p>
                    <strong>Requested by:</strong>
                    ${escapeHTML(item.requester_name || "-")}
                </p>

                <p>
                    <strong>Request date:</strong>
                    ${escapeHTML(formatDate(item.created_at))}
                </p>

                <p>
                    <strong>Reason:</strong>
                    ${escapeHTML(item.request_message || "-")}
                </p>

                ${
                    item.decision_message
                        ? `
                            <p>
                                <strong>Decision remarks:</strong>
                                ${escapeHTML(item.decision_message)}
                            </p>
                        `
                        : ""
                }

                ${actions}

            </div>
        `;
    }

    async function loadSentRequests() {
        if (!sentRequestsList) return;

        sentRequestsList.innerHTML = emptyState(
            "Loading sent requests...",
            "bi-hourglass-split"
        );

        try {
            const requests = await loadRequestList("OUTGOING");

            if (requests.length === 0) {
                sentRequestsList.innerHTML = emptyState(
                    "Your station has not submitted any evidence access requests.",
                    "bi-send"
                );
                return;
            }

            sentRequestsList.innerHTML = requests
                .map(item => renderRequestCard(item, "outgoing"))
                .join("");

        } catch (error) {
            sentRequestsList.innerHTML = emptyState(
                error.message,
                "bi-exclamation-circle"
            );
        }
    }

    async function loadReceivedRequests() {
        if (
            currentRole !== "STATION_OFFICER" ||
            !receivedRequestsList
        ) {
            return;
        }

        receivedRequestsList.innerHTML = emptyState(
            "Loading incoming requests...",
            "bi-hourglass-split"
        );

        try {
            const requests = await loadRequestList("INCOMING");

            if (requests.length === 0) {
                receivedRequestsList.innerHTML = emptyState(
                    "No incoming evidence access requests.",
                    "bi-inbox"
                );
                return;
            }

            receivedRequestsList.innerHTML = requests
                .map(item => renderRequestCard(item, "incoming"))
                .join("");

        } catch (error) {
            receivedRequestsList.innerHTML = emptyState(
                error.message,
                "bi-exclamation-circle"
            );
        }
    }

    // =====================================================
    // APPROVE / REJECT EVIDENCE REQUEST
    // CHIEF OFFICER ONLY
    // =====================================================

    async function decideEvidenceRequest(button) {
        if (currentRole !== "STATION_OFFICER") {
            showMessage(
                "Only the holding station's Chief Officer can approve or reject evidence requests.",
                "danger"
            );
            return;
        }

        const requestId = button.dataset.decisionRequest;
        const decision = button.dataset.decisionValue;

        if (
            !requestId ||
            !["APPROVE", "REJECT"].includes(decision)
        ) {
            showMessage("Invalid request decision.", "danger");
            return;
        }

        const promptText = decision === "APPROVE"
            ? "Optional approval remarks:"
            : "Enter the reason for rejecting this request:";

        const decisionMessage = window.prompt(promptText, "");

        if (decisionMessage === null) return;

        if (decision === "REJECT" && !decisionMessage.trim()) {
            showMessage(
                "A rejection reason is required.",
                "warning"
            );
            return;
        }

        button.disabled = true;

        try {
            await apiRequest(
                ENDPOINTS.decideRequest(requestId),
                {
                    method: "POST",

                    headers: {
                        "Content-Type": "application/json"
                    },

                    body: JSON.stringify({
                        decision,
                        decision_message: decisionMessage.trim()
                    })
                }
            );

            showMessage(
                `Evidence request ${decision.toLowerCase()}d successfully.`,
                "success"
            );

            await Promise.all([
                loadReceivedRequests(),
                loadSentRequests(),
                loadSharedEvidence()
            ]);

        } catch (error) {
            showMessage(error.message, "danger");
            button.disabled = false;
        }
    }

    // =====================================================
    // APPROVED SHARED EVIDENCE
    // REQUESTING STATION CHIEF OFFICER ONLY
    // =====================================================

    async function loadSharedEvidence() {
        if (
            currentRole !== "STATION_OFFICER" ||
            !sharedEvidenceList
        ) {
            return;
        }

        sharedEvidenceList.innerHTML = emptyState(
            "Loading approved shared evidence...",
            "bi-hourglass-split"
        );

        try {
            const requests = await loadRequestList("OUTGOING");

            const approved = requests.filter(item =>
                String(item.status).toUpperCase() === "APPROVED" &&
                String(item.request_type).toUpperCase() === "EVIDENCE"
            );

            if (approved.length === 0) {
                sharedEvidenceList.innerHTML = emptyState(
                    "No evidence access requests have been approved for your station.",
                    "bi-shield-lock"
                );
                return;
            }

            sharedEvidenceList.innerHTML = approved.map(item => {
                const reference =
                    item.evidence_reference ||
                    item.reference_number ||
                    `Evidence ID ${item.evidence_id ?? "-"}`;

                return `
                    <div class="request-card">

                        <div class="d-flex justify-content-between align-items-start gap-2 flex-wrap">

                            <h3>
                                ${escapeHTML(item.evidence_title || "Shared evidence")}
                            </h3>

                            <span class="status-badge status-approved">
                                APPROVED
                            </span>

                        </div>

                        <p>
                            <strong>FIR:</strong>
                            ${escapeHTML(item.fir_number || `FIR ID ${item.fir_id ?? "-"}`)}
                        </p>

                        <p>
                            <strong>Evidence reference:</strong>
                            ${escapeHTML(reference)}
                        </p>

                        <p>
                            <strong>Original holding station:</strong>
                            ${escapeHTML(item.to_station || "Holding station")}
                        </p>

                        <p>
                            <strong>Approved date:</strong>
                            ${escapeHTML(formatDate(item.reviewed_at))}
                        </p>

                        <p>
                            <strong>Approval remarks:</strong>
                            ${escapeHTML(item.decision_message || "-")}
                        </p>

                        <div class="request-actions">

                            <button
                                type="button"
                                class="btn-primary-custom"
                                data-shared-download="${escapeHTML(item.id)}"
                                data-shared-filename="${escapeHTML(item.evidence_title || reference)}">

                                <i class="bi bi-download me-1"></i>
                                Download Approved Evidence

                            </button>

                        </div>

                    </div>
                `;
            }).join("");

        } catch (error) {
            sharedEvidenceList.innerHTML = emptyState(
                error.message,
                "bi-exclamation-circle"
            );
        }
    }

    // =====================================================
    // CROSS-STATION EVIDENCE SELECTOR
    // =====================================================

    const discoveryStationSelect =
        document.getElementById("discoveryStationSelect");

    const discoveryEvidenceSelect =
        document.getElementById("discoveryEvidenceSelect");

    const discoveryEvidencePreview =
        document.getElementById("discoveryEvidencePreview");

    const refreshDiscoveryEvidenceButton =
        document.getElementById("refreshDiscoveryEvidence");

    const discoverSelectedEvidenceButton =
        document.getElementById("discoverSelectedEvidence");

    const crossStationDiscoveryMessage =
        document.getElementById("crossStationDiscoveryMessage");

    const crossStationDiscoveryResults =
        document.getElementById("crossStationDiscoveryResults");

    function resetCrossStationEvidenceSelection() {
        if (discoveryEvidenceSelect) {
            discoveryEvidenceSelect.innerHTML = `
                <option value="">
                    Select a police station first
                </option>
            `;

            discoveryEvidenceSelect.disabled = true;
        }

        if (discoveryEvidencePreview) {
            discoveryEvidencePreview.style.display = "none";
            discoveryEvidencePreview.innerHTML = "";
        }

        if (discoverSelectedEvidenceButton) {
            discoverSelectedEvidenceButton.disabled = true;
        }

        selectedCrossStationEvidence = null;
        crossStationCandidateRecords = [];

        if (crossStationDiscoveryResults) {
            crossStationDiscoveryResults.innerHTML = emptyState(
                "Select another station and its evidence to begin discovery.",
                "bi-diagram-3"
            );
        }
    }

    function getCustodianStationId(item) {
        return (
            item.custodian_station_id ??
            item.station_id ??
            null
        );
    }

    function getCustodianStationName(item) {
        return (
            item.custodian_station ??
            item.custodian_station_name ??
            item.station_name ??
            "Police Station"
        );
    }

    function renderDiscoveryStationOptions() {
        if (!discoveryStationSelect) return;

        const stationMap = new Map();

        crossStationEvidenceRecords.forEach(item => {
            const stationId = getCustodianStationId(item);

            if (
                stationId === null ||
                String(stationId) === String(currentStationId)
            ) {
                return;
            }

            if (!stationMap.has(String(stationId))) {
                stationMap.set(String(stationId), {
                    id: stationId,
                    name: getCustodianStationName(item)
                });
            }
        });

        const stations = Array.from(stationMap.values())
            .sort((a, b) => a.name.localeCompare(b.name));

        if (!stations.length) {
            discoveryStationSelect.innerHTML = `
                <option value="">
                    No other station has available evidence
                </option>
            `;

            resetCrossStationEvidenceSelection();
            return;
        }

        discoveryStationSelect.innerHTML = `
            <option value="">Select source police station</option>

            ${stations.map(station => `
                <option value="${escapeHTML(station.id)}">
                    ${escapeHTML(station.name)}
                </option>
            `).join("")}
        `;
    }

    function renderDiscoveryEvidenceOptions(stationId) {
        if (!discoveryEvidenceSelect) return;

        resetCrossStationEvidenceSelection();

        if (!stationId) return;

        const records = crossStationEvidenceRecords.filter(item => {
            return (
                String(getCustodianStationId(item)) === String(stationId) &&
                String(getCustodianStationId(item)) !== String(currentStationId)
            );
        });

        if (!records.length) {
            discoveryEvidenceSelect.innerHTML = `
                <option value="">
                    No eligible unlinked evidence available
                </option>
            `;

            return;
        }

        discoveryEvidenceSelect.disabled = false;

        discoveryEvidenceSelect.innerHTML = `
            <option value="">Select evidence</option>

            ${records.map(item => {
                const reference =
                    item.reference_number || `Evidence ID ${item.id}`;

                const title =
                    item.evidence_title || "Untitled evidence";

                const type =
                    item.evidence_type || "OTHER";

                return `
                    <option value="${escapeHTML(item.id)}">
                        ${escapeHTML(reference)} — ${escapeHTML(title)}
                        (${escapeHTML(type)})
                    </option>
                `;
            }).join("")}
        `;
    }

    function renderSelectedDiscoveryEvidence(evidence) {
        if (!discoveryEvidencePreview || !evidence) return;

        discoveryEvidencePreview.innerHTML = `
            <div class="fir-preview-heading">
                SELECTED CROSS-STATION EVIDENCE
            </div>

            <div class="row g-3">

                <div class="col-md-6">
                    <div class="fir-preview-label">
                        Evidence Reference
                    </div>

                    <div class="fir-preview-value">
                        ${escapeHTML(evidence.reference_number || "-")}
                    </div>
                </div>

                <div class="col-md-6">
                    <div class="fir-preview-label">
                        Evidence Title
                    </div>

                    <div class="fir-preview-value">
                        ${escapeHTML(evidence.evidence_title || "-")}
                    </div>
                </div>

                <div class="col-md-6">
                    <div class="fir-preview-label">
                        Custodian Police Station
                    </div>

                    <div class="fir-preview-value">
                        ${escapeHTML(getCustodianStationName(evidence))}
                    </div>
                </div>

                <div class="col-md-6">
                    <div class="fir-preview-label">
                        Evidence Category
                    </div>

                    <div class="fir-preview-value">
                        ${escapeHTML(evidence.evidence_type || "-")}
                    </div>
                </div>

                <div class="col-md-6">
                    <div class="fir-preview-label">
                        Link Status
                    </div>

                    <div class="fir-preview-value">
                        ${escapeHTML(evidence.link_status || "UNLINKED")}
                    </div>
                </div>

                <div class="col-md-6">
                    <div class="fir-preview-label">
                        Uploaded At
                    </div>

                    <div class="fir-preview-value">
                        ${escapeHTML(formatDate(evidence.uploaded_at))}
                    </div>
                </div>

                <div class="col-12">
                    <div class="fir-preview-label">
                        Description
                    </div>

                    <div class="fir-preview-value">
                        ${escapeHTML(evidence.description || "No description available")}
                    </div>
                </div>

            </div>

            <div class="security-note mt-3">
                <i class="bi bi-shield-lock-fill"></i>

                <span>
                    Only evidence metadata is displayed here.
                    The original evidence file is not accessible
                    through this discovery selection.
                </span>
            </div>
        `;

        discoveryEvidencePreview.style.display = "block";
    }

    async function loadCrossStationAvailableEvidence() {
        if (!discoveryStationSelect || !discoveryEvidenceSelect) {
            return;
        }

        discoveryStationSelect.innerHTML = `
            <option value="">Loading available stations...</option>
        `;

        discoveryEvidenceSelect.innerHTML = `
            <option value="">Select a police station first</option>
        `;

        discoveryEvidenceSelect.disabled = true;

        if (discoverSelectedEvidenceButton) {
            discoverSelectedEvidenceButton.disabled = true;
        }

        if (crossStationDiscoveryMessage) {
            crossStationDiscoveryMessage.innerHTML = "";
        }

        if (discoveryEvidencePreview) {
            discoveryEvidencePreview.style.display = "none";
        }

        try {
            const data = await apiRequest(
                ENDPOINTS.crossStationAvailableEvidence
            );

            crossStationEvidenceRecords = normalizeList(data).filter(item => {
                return (
                    item &&
                    item.id !== undefined &&
                    item.id !== null &&
                    getCustodianStationId(item) !== null &&
                    String(getCustodianStationId(item)) !== String(currentStationId)
                );
            });

            renderDiscoveryStationOptions();

            if (!crossStationEvidenceRecords.length) {
                showInlineMessage(
                    crossStationDiscoveryMessage,
                    "No eligible unlinked evidence is currently available from other police stations.",
                    "info"
                );
            } else {
                showInlineMessage(
                    crossStationDiscoveryMessage,
                    `${crossStationEvidenceRecords.length} cross-station evidence record(s) available for metadata discovery.`,
                    "success"
                );
            }

        } catch (error) {
            crossStationEvidenceRecords = [];

            discoveryStationSelect.innerHTML = `
                <option value="">Unable to load stations</option>
            `;

            resetCrossStationEvidenceSelection();

            showInlineMessage(
                crossStationDiscoveryMessage,
                error.message,
                "danger"
            );
        }
    }

    function handleDiscoveryStationChange() {
        const stationId = discoveryStationSelect?.value;

        renderDiscoveryEvidenceOptions(stationId);

        if (crossStationDiscoveryMessage) {
            crossStationDiscoveryMessage.innerHTML = "";
        }
    }

    function handleDiscoveryEvidenceChange() {
        const evidenceId = discoveryEvidenceSelect?.value;

        selectedCrossStationEvidence =
            crossStationEvidenceRecords.find(item =>
                String(item.id) === String(evidenceId)
            ) || null;

        if (!selectedCrossStationEvidence) {
            if (discoveryEvidencePreview) {
                discoveryEvidencePreview.style.display = "none";
            }

            if (discoverSelectedEvidenceButton) {
                discoverSelectedEvidenceButton.disabled = true;
            }

            return;
        }

        renderSelectedDiscoveryEvidence(
            selectedCrossStationEvidence
        );

        if (discoverSelectedEvidenceButton) {
            discoverSelectedEvidenceButton.disabled = false;
        }

        if (crossStationDiscoveryResults) {
            crossStationDiscoveryResults.innerHTML = emptyState(
                "Click Discover Related FIRs to compare this evidence with FIRs registered at your station.",
                "bi-search"
            );
        }
    }

    // =====================================================
    // DISCOVER FIRs USING ANOTHER STATION'S EVIDENCE
    // =====================================================

    async function discoverSelectedCrossStationEvidence() {
        if (!selectedCrossStationEvidence) {
            showInlineMessage(
                crossStationDiscoveryMessage,
                "Please select evidence from another police station.",
                "warning"
            );

            return;
        }

        const evidenceId = selectedCrossStationEvidence.id;

        setButtonLoading(
            discoverSelectedEvidenceButton,
            true,
            "Discovering related FIRs..."
        );

        if (crossStationDiscoveryResults) {
            crossStationDiscoveryResults.innerHTML = emptyState(
                "Comparing evidence metadata with FIRs registered at your station...",
                "bi-hourglass-split"
            );
        }

        try {
            const data = await apiRequest(
                ENDPOINTS.crossStationCandidates(evidenceId)
            );

            const allCandidates = normalizeList(data);

            const candidates = allCandidates.filter(candidate => {
                return (
                    String(candidate.station_id) === String(currentStationId)
                );
            });

            crossStationCandidateRecords = candidates;

            if (!candidates.length) {
                crossStationDiscoveryResults.innerHTML = `
                    <div class="fir-preview">

                        <div class="fir-preview-heading">
                            CROSS-STATION DISCOVERY RESULTS
                        </div>

                        ${emptyState(
                            "No matching candidate FIR was found at your station.",
                            "bi-search"
                        )}

                        <p class="field-help mb-0">
                            ${escapeHTML(
                                data.warning ||
                                "Try adding more descriptive metadata to the evidence."
                            )}
                        </p>

                    </div>
                `;

                return;
            }

            crossStationDiscoveryResults.innerHTML = `
                <div class="fir-preview">

                    <div class="fir-preview-heading">
                        DISCOVERY RESULTS · ${candidates.length} CANDIDATE FIR(S)
                    </div>

                    <p class="field-help">
                        Method:
                        ${escapeHTML(data.method || "Metadata similarity")}
                    </p>

                    <p class="field-help">
                        ${escapeHTML(
                            data.warning ||
                            "Candidate suggestions require human verification."
                        )}
                    </p>

                    ${candidates.map((candidate, index) => `
                        <div class="discovery-result-card">

                            <div class="d-flex justify-content-between align-items-start gap-3 flex-wrap">

                                <div class="flex-grow-1">

                                    <h3>
                                        ${escapeHTML(
                                            candidate.fir_number ||
                                            `FIR ID ${candidate.fir_id}`
                                        )}
                                        —
                                        ${escapeHTML(candidate.fir_title || "Untitled FIR")}
                                    </h3>

                                    <div class="discovery-match-details">

                                        <div>
                                            <strong>Police Station:</strong>
                                            ${escapeHTML(candidate.station_name || "-")}
                                        </div>

                                        <div>
                                            <strong>Incident Type:</strong>
                                            ${escapeHTML(candidate.incident_type || "-")}
                                        </div>

                                        <div>
                                            <strong>Location:</strong>
                                            ${escapeHTML(candidate.incident_location || "-")}
                                        </div>

                                        <div>
                                            <strong>Matched Terms:</strong>
                                            ${escapeHTML(
                                                (candidate.matched_terms || []).join(", ") || "-"
                                            )}
                                        </div>

                                    </div>

                                </div>

                                <span class="discovery-score">
                                    ${escapeHTML(candidate.candidate_score ?? 0)}% similarity
                                </span>

                            </div>

                            <div class="mt-3">

                                <button
                                    type="button"
                                    class="btn-primary-custom"
                                    data-cross-evidence-request="${index}">

                                    <i class="bi bi-send me-2"></i>
                                    Request Evidence Access

                                </button>

                            </div>

                            <p class="field-help mt-2 mb-0">
                                This is a preliminary candidate only.
                                It does not automatically link the evidence to this FIR.
                            </p>

                        </div>
                    `).join("")}

                </div>
            `;

            crossStationDiscoveryResults.scrollIntoView({
                behavior: "smooth",
                block: "nearest"
            });

        } catch (error) {
            crossStationDiscoveryResults.innerHTML = emptyState(
                error.message,
                "bi-exclamation-circle"
            );
        } finally {
            setButtonLoading(
                discoverSelectedEvidenceButton,
                false
            );

            if (!selectedCrossStationEvidence &&
                discoverSelectedEvidenceButton) {
                discoverSelectedEvidenceButton.disabled = true;
            }
        }
    }

    // =====================================================
    // REQUEST EVIDENCE ACCESS FOR SELECTED CANDIDATE FIR
    // =====================================================

    async function requestSelectedCrossStationEvidence(button) {
        const index =
            Number(button.dataset.crossEvidenceRequest);

        const candidate =
            crossStationCandidateRecords[index];

        const evidence =
            selectedCrossStationEvidence;

        if (!candidate || !evidence) {
            showInlineMessage(
                crossStationDiscoveryMessage,
                "Evidence or candidate FIR information is missing. Please run discovery again.",
                "danger"
            );

            return;
        }

        const message = window.prompt(
            `Explain why your station needs access to evidence ${evidence.reference_number || evidence.id}:`,
            "Requesting access for cross-station investigation and verification of the candidate FIR."
        );

        if (message === null) return;

        if (!message.trim()) {
            showInlineMessage(
                crossStationDiscoveryMessage,
                "A request explanation is required.",
                "warning"
            );

            return;
        }

        button.disabled = true;
        button.textContent = "Submitting request...";

        try {
            await apiRequest(
                ENDPOINTS.createCrossStationEvidenceRequest,
                {
                    method: "POST",

                    headers: {
                        "Content-Type": "application/json"
                    },

                    body: JSON.stringify({
                        evidence_id: Number(evidence.id),
                        candidate_fir_id: Number(candidate.fir_id),
                        request_message: message.trim()
                    })
                }
            );

            showInlineMessage(
                crossStationDiscoveryMessage,
                "Evidence access request submitted successfully. It is now awaiting approval from the custodian station's Chief Officer.",
                "success"
            );

            button.textContent = "Request Submitted";

            await loadSentRequests();

        } catch (error) {
            showInlineMessage(
                crossStationDiscoveryMessage,
                error.message,
                "danger"
            );

            button.disabled = false;

            button.innerHTML = `
                <i class="bi bi-send me-2"></i>
                Request Evidence Access
            `;
        }
    }

    // =====================================================
    // MY STATION EVIDENCE REGISTER
    // =====================================================

    async function loadAllStationEvidence() {
        if (!allStationEvidenceTableBody) return;

        allStationEvidenceTableBody.innerHTML = `
            <tr>
                <td colspan="9" class="empty-state">
                    Loading your station's evidence records...
                </td>
            </tr>
        `;

        try {
            const data = await apiRequest(
                ENDPOINTS.allStationEvidence
            );

            allStationEvidenceRecords = normalizeList(data);

            renderAllStationEvidence();

        } catch (error) {
            allStationEvidenceRecords = [];

            if (allStationEvidenceCount) {
                allStationEvidenceCount.textContent =
                    "Unable to load evidence records";
            }

            allStationEvidenceTableBody.innerHTML = `
                <tr>
                    <td colspan="9" class="empty-state">
                        ${escapeHTML(error.message)}
                    </td>
                </tr>
            `;
        }
    }

    // =====================================================
    // RENDER MY STATION EVIDENCE REGISTER
    // =====================================================

    function renderAllStationEvidence() {
        if (!allStationEvidenceTableBody) return;

        const searchText =
            (allStationEvidenceSearch?.value || "")
                .trim()
                .toLowerCase();

        const selectedStatus =
            allStationEvidenceStatusFilter?.value || "";

        const filteredRecords = allStationEvidenceRecords.filter(item => {
            const searchableText = [
                item.reference_number,
                item.evidence_title,
                item.evidence_type,
                item.original_filename,
                item.station_name,
                item.fir_number,
                item.fir_title,
                item.link_status
            ].join(" ").toLowerCase();

            const matchesSearch =
                searchableText.includes(searchText);

            const matchesStatus =
                !selectedStatus ||
                String(item.link_status || "").toUpperCase() ===
                    selectedStatus.toUpperCase();

            return matchesSearch && matchesStatus;
        });

        if (allStationEvidenceCount) {
            allStationEvidenceCount.textContent =
                `${filteredRecords.length} of ${allStationEvidenceRecords.length} evidence records`;
        }

        if (filteredRecords.length === 0) {
            allStationEvidenceTableBody.innerHTML = `
                <tr>
                    <td colspan="9" class="empty-state">
                        <i class="bi bi-folder2-open"></i>
                        No evidence records found.
                    </td>
                </tr>
            `;

            return;
        }

        allStationEvidenceTableBody.innerHTML =
            filteredRecords.map(item => {
                const evidenceId = item.id;

                const reference =
                    item.reference_number || `EVD-${evidenceId}`;

                const firNumber =
                    item.fir_number || "Not linked";

                const status =
                    String(item.link_status || "UNKNOWN").toUpperCase();

                const downloadButton = `
                    <button
                        type="button"
                        class="action-link"
                        data-station-download="${escapeHTML(evidenceId)}"
                        data-station-filename="${escapeHTML(item.original_filename || reference)}">

                        <i class="bi bi-download me-1"></i>
                        Download

                    </button>
                `;

                const deleteButton =
                    currentRole === "STATION_OFFICER"
                        ? `
                            <button
                                type="button"
                                class="action-link text-danger"
                                data-station-delete="${escapeHTML(evidenceId)}">

                                <i class="bi bi-trash me-1"></i>
                                Delete

                            </button>
                        `
                        : "";

                return `
                    <tr>

                        <td>
                            <span class="evidence-ref">
                                ${escapeHTML(reference)}
                            </span>
                        </td>

                        <td>
                            <strong>
                                ${escapeHTML(item.station_name || getStationName(item))}
                            </strong>
                        </td>

                        <td>
                            ${escapeHTML(firNumber)}
                        </td>

                        <td class="evidence-title-cell">
                            ${escapeHTML(item.evidence_title || "-")}
                        </td>

                        <td>
                            <span class="type-badge">
                                ${escapeHTML(item.evidence_type || "-")}
                            </span>
                        </td>

                        <td>
                            ${escapeHTML(item.original_filename || "-")}
                        </td>

                        <td>
                            <span class="status-badge">
                                ${escapeHTML(status)}
                            </span>
                        </td>

                        <td>
                            ${escapeHTML(formatDate(item.uploaded_at))}
                        </td>

                        <td>
                            <div class="d-flex align-items-center gap-2 flex-wrap">
                                ${downloadButton}
                                ${deleteButton}
                            </div>
                        </td>

                    </tr>
                `;
            }).join("");
    }

    // =====================================================
    // MY STATION EVIDENCE REGISTER ACTIONS
    // =====================================================

    async function deleteStationRegisterEvidence(evidenceId, button) {
        if (currentRole !== "STATION_OFFICER") {
            showMessage(
                "Only Chief Officer can delete evidence records.",
                "danger"
            );
            return;
        }

        if (!evidenceId) {
            showMessage("Invalid evidence ID.", "danger");
            return;
        }

        const confirmed = window.confirm(
            "Are you sure you want to delete this evidence record?"
        );

        if (!confirmed) return;

        setButtonLoading(button, true, "Deleting...");

        try {
            await apiRequest(
                ENDPOINTS.evidenceDelete(evidenceId),
                { method: "DELETE" }
            );

            showMessage(
                "Evidence record deleted successfully.",
                "success"
            );

            await loadAllStationEvidence();

            const selectedFirId = filterFirSelect?.value;

            if (selectedFirId) {
                await loadEvidence(selectedFirId);
            }

        } catch (error) {
            showMessage(error.message, "danger");
        } finally {
            setButtonLoading(button, false);
        }
    }

    // =====================================================
    // EVENT LISTENERS
    // =====================================================

    if (firSelect) {
        firSelect.addEventListener(
            "change",
            handleFirSelection
        );
    }

    if (evidenceForm) {
        evidenceForm.addEventListener(
            "submit",
            handleNormalEvidenceUpload
        );
    }

    if (filterFirSelect) {
        filterFirSelect.addEventListener("change", function () {
            loadEvidence(this.value);
        });
    }

    if (searchEvidenceInput) {
        searchEvidenceInput.addEventListener(
            "input",
            renderEvidence
        );
    }

    // FIR-WISE EVIDENCE DOWNLOAD AND DELETE

    if (evidenceTableBody) {
        evidenceTableBody.addEventListener("click", function (event) {
            const downloadButton = event.target.closest(
                "[data-own-download]"
            );

            const deleteButton = event.target.closest(
                "[data-own-delete]"
            );

            if (downloadButton) {
                const evidenceId =
                    downloadButton.dataset.ownDownload;

                downloadFile(
                    ENDPOINTS.evidenceDownload(evidenceId),
                    `evidence_${evidenceId}`,
                    downloadButton
                );

                return;
            }

            if (deleteButton) {
                if (currentRole !== "STATION_OFFICER") {
                    showMessage(
                        "Only Chief Officer can delete evidence.",
                        "danger"
                    );
                    return;
                }

                const evidenceId =
                    deleteButton.dataset.ownDelete;

                deleteOwnEvidence(
                    evidenceId,
                    deleteButton
                );
            }
        });
    }

    // REFRESH FIR EVIDENCE

    const refreshEvidenceButton =
        document.getElementById("refreshEvidence");

    if (refreshEvidenceButton) {
        refreshEvidenceButton.addEventListener(
            "click",
            async function () {
                hideMessage();

                const selectedFirId = firSelect.value;
                const selectedFilterId = filterFirSelect.value;

                try {
                    await loadRegisteredFirs();

                    if (
                        selectedFirId &&
                        registeredFirs.some(
                            fir => String(fir.id) === String(selectedFirId)
                        )
                    ) {
                        firSelect.value = selectedFirId;
                        handleFirSelection();
                    }

                    if (
                        selectedFilterId &&
                        registeredFirs.some(
                            fir => String(fir.id) === String(selectedFilterId)
                        )
                    ) {
                        filterFirSelect.value = selectedFilterId;

                        if (selectedFilterId !== selectedFirId) {
                            await loadEvidence(selectedFilterId);
                        }
                    }

                } catch (error) {
                    showMessage(error.message, "danger");
                }
            }
        );
    }

    // SPECIAL FIR LOOKUP

    if (specialLookupForm) {
        specialLookupForm.addEventListener(
            "submit",
            searchSpecialFir
        );
    }

    if (specialFirMatches) {
        specialFirMatches.addEventListener("click", function (event) {
            const button = event.target.closest(
                "[data-select-special-fir]"
            );

            if (!button) return;

            selectSpecialFir(
                Number(button.dataset.selectSpecialFir)
            );
        });
    }

    if (specialEvidenceForm) {
        specialEvidenceForm.addEventListener(
            "submit",
            uploadSpecialEvidence
        );
    }

    const cancelSpecialButton =
        document.getElementById("cancelSpecialEvidence");

    if (cancelSpecialButton) {
        cancelSpecialButton.addEventListener(
            "click",
            cancelSpecialEvidence
        );
    }

    // CROSS-STATION FIR LOOKUP

    if (lookupForm) {
        lookupForm.addEventListener(
            "submit",
            performCrossStationLookup
        );
    }

    if (lookupResults) {
        lookupResults.addEventListener("click", function (event) {
            const button = event.target.closest(
                "[data-request-evidence]"
            );

            if (!button) return;

            createEvidenceRequest(button);
        });
    }

    // REQUEST LIST REFRESH

    const refreshSentButton =
        document.getElementById("refreshSentRequests");

    if (refreshSentButton) {
        refreshSentButton.addEventListener(
            "click",
            loadSentRequests
        );
    }

    const refreshReceivedButton =
        document.getElementById("refreshReceivedRequests");

    if (refreshReceivedButton) {
        refreshReceivedButton.addEventListener(
            "click",
            loadReceivedRequests
        );
    }

    // INCOMING REQUEST APPROVAL / REJECTION

    if (receivedRequestsList) {
        receivedRequestsList.addEventListener("click", function (event) {
            const button = event.target.closest(
                "[data-decision-request]"
            );

            if (!button) return;

            decideEvidenceRequest(button);
        });
    }

    // UNLINKED EVIDENCE

    if (refreshUnlinkedEvidenceButton) {
        refreshUnlinkedEvidenceButton.addEventListener(
            "click",
            loadUnlinkedEvidence
        );
    }

    if (unlinkedEvidenceList) {
        unlinkedEvidenceList.addEventListener("click", function (event) {
            const button = event.target.closest(
                "[data-discover-evidence]"
            );

            if (!button) return;

            discoverRelatedFirs(
                button.dataset.discoverEvidence,
                button
            );
        });
    }

    // APPROVED SHARED EVIDENCE DOWNLOAD

    if (sharedEvidenceList) {
        sharedEvidenceList.addEventListener("click", function (event) {
            const button = event.target.closest(
                "[data-shared-download]"
            );

            if (!button) return;

            if (currentRole !== "STATION_OFFICER") {
                showMessage(
                    "Only the requesting station's Chief Officer can download shared evidence.",
                    "danger"
                );
                return;
            }

            const requestId =
                button.dataset.sharedDownload;

            const filename =
                button.dataset.sharedFilename ||
                `shared_evidence_${requestId}`;

            downloadFile(
                ENDPOINTS.sharedDownload(requestId),
                filename,
                button
            );
        });
    }

    // CROSS-STATION EVIDENCE SELECTOR

    if (discoveryStationSelect) {
        discoveryStationSelect.addEventListener(
            "change",
            handleDiscoveryStationChange
        );
    }

    if (discoveryEvidenceSelect) {
        discoveryEvidenceSelect.addEventListener(
            "change",
            handleDiscoveryEvidenceChange
        );
    }

    if (refreshDiscoveryEvidenceButton) {
        refreshDiscoveryEvidenceButton.addEventListener(
            "click",
            loadCrossStationAvailableEvidence
        );
    }

    if (discoverSelectedEvidenceButton) {
        discoverSelectedEvidenceButton.addEventListener(
            "click",
            discoverSelectedCrossStationEvidence
        );
    }

    if (crossStationDiscoveryResults) {
        crossStationDiscoveryResults.addEventListener(
            "click",
            function (event) {
                const button = event.target.closest(
                    "[data-cross-evidence-request]"
                );

                if (!button) return;

                requestSelectedCrossStationEvidence(button);
            }
        );
    }

    // MY STATION EVIDENCE REGISTER FILTERS

    if (allStationEvidenceSearch) {
        allStationEvidenceSearch.addEventListener(
            "input",
            renderAllStationEvidence
        );
    }

    if (allStationEvidenceStatusFilter) {
        allStationEvidenceStatusFilter.addEventListener(
            "change",
            renderAllStationEvidence
        );
    }

    if (refreshAllStationEvidenceButton) {
        refreshAllStationEvidenceButton.addEventListener(
            "click",
            loadAllStationEvidence
        );
    }

    // MY STATION EVIDENCE REGISTER DOWNLOAD / DELETE

    if (allStationEvidenceTableBody) {
        allStationEvidenceTableBody.addEventListener(
            "click",
            function (event) {
                const downloadButton = event.target.closest(
                    "[data-station-download]"
                );

                const deleteButton = event.target.closest(
                    "[data-station-delete]"
                );

                if (downloadButton) {
                    const evidenceId =
                        downloadButton.dataset.stationDownload;

                    const filename =
                        downloadButton.dataset.stationFilename ||
                        `evidence_${evidenceId}`;

                    downloadFile(
                        ENDPOINTS.evidenceDownload(evidenceId),
                        filename,
                        downloadButton
                    );

                    return;
                }

                if (deleteButton) {
                    if (currentRole !== "STATION_OFFICER") {
                        showMessage(
                            "Only Chief Officer can delete evidence records.",
                            "danger"
                        );
                        return;
                    }

                    deleteStationRegisterEvidence(
                        deleteButton.dataset.stationDelete,
                        deleteButton
                    );
                }
            }
        );
    }

    // =====================================================
    // INITIALIZE
    // =====================================================

    async function initializeEvidencePage() {
        if (!checkAuthentication()) return;

        try {
            const allowed = await loadCurrentProfile();

            if (!allowed) return;

            await loadRegisteredFirs();
            await loadUnlinkedEvidence();
            await loadAllStationEvidence();
            await loadCrossStationAvailableEvidence();

            await Promise.all([
                loadSentRequests(),

                currentRole === "STATION_OFFICER"
                    ? loadReceivedRequests()
                    : Promise.resolve(),

                currentRole === "STATION_OFFICER"
                    ? loadSharedEvidence()
                    : Promise.resolve()
            ]);

        } catch (error) {
            showMessage(error.message, "danger");
        }
    }

    if (document.readyState === "loading") {
        document.addEventListener(
            "DOMContentLoaded",
            initializeEvidencePage
        );
    } else {
        initializeEvidencePage();
    }

})();
