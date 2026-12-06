(() => {
    "use strict";

    const API = "/api/coordination";
    const token = sessionStorage.getItem("access_token");

    const $ = (id) => document.getElementById(id);

    let requests = [];

    // -----------------------------------------------------
    // AUTH HEADERS
    // -----------------------------------------------------

    function headers(json = true) {
        const result = {
            Authorization: `Bearer ${token}`
        };

        if (json) {
            result["Content-Type"] = "application/json";
        }

        return result;
    }


    // -----------------------------------------------------
    // HTML ESCAPE
    // -----------------------------------------------------

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, char => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        })[char]);
    }


    // -----------------------------------------------------
    // MESSAGE
    // -----------------------------------------------------

    function showMessage(message, type = "success") {
        const box = $("messageBox");

        box.className = `alert alert-${type} message-box show`;
        box.textContent = message;

        window.scrollTo({
            top: 0,
            behavior: "smooth"
        });
    }


    // -----------------------------------------------------
    // API HELPER
    // -----------------------------------------------------

    async function api(path, options = {}) {
        if (!token) {
            sessionStorage.clear();
            window.location.replace("/");
            throw new Error("Session expired. Please login again.");
        }

        const response = await fetch(`${API}${path}`, {
            ...options,
            headers: {
                ...headers(
                    options.body !== undefined
                ),
                ...(options.headers || {})
            }
        });

        const contentType =
            response.headers.get("content-type") || "";

        let result = {};

        if (contentType.includes("application/json")) {
            result = await response.json();
        }

        if (response.status === 401) {
            sessionStorage.clear();
            window.location.replace("/");
            throw new Error("Session expired. Please login again.");
        }

        if (!response.ok) {
            throw new Error(
                result.detail || "Request failed."
            );
        }

        return result;
    }


    // -----------------------------------------------------
    // LOAD STATIONS
    // -----------------------------------------------------

    async function loadStations() {
        const result = await api("/stations");

        const select = $("destinationStation");

        select.innerHTML = `
            <option value="">Select destination station</option>
        `;

        (result.items || []).forEach(station => {
            const option = document.createElement("option");

            option.value = station.id;

            option.textContent =
                `${station.station_name} (${station.district})`;

            select.appendChild(option);
        });
    }


    // -----------------------------------------------------
    // REQUEST TYPE HANDLING
    // -----------------------------------------------------

    function updateRequestType() {
        const type = $("requestType").value;

        const isEvidence = type === "EVIDENCE";

        $("evidenceWrapper").hidden = !isEvidence;
        $("evidenceId").required = isEvidence;

        if (!isEvidence) {
            $("evidenceId").value = "";
        }
    }


    // -----------------------------------------------------
    // CREATE REQUEST
    // -----------------------------------------------------

    async function submitRequest(event) {
        event.preventDefault();

        const type = $("requestType").value;

        const firId = Number($("firId").value);
        const destinationId = Number(
            $("destinationStation").value
        );

        if (!firId || !destinationId) {
            showMessage(
                "Please enter a valid FIR ID and destination station.",
                "danger"
            );
            return;
        }

        const payload = {
            request_type: type,
            fir_id: firId,
            to_station_id: destinationId,
            request_message: $("requestMessage").value.trim()
        };

        const sourceId = $("sourceStationId").value.trim();

        if (sourceId) {
            payload.from_station_id = Number(sourceId);
        }

        if (type === "EVIDENCE") {
            const evidenceId = Number(
                $("evidenceId").value
            );

            if (!evidenceId) {
                showMessage(
                    "Please enter a valid evidence ID.",
                    "danger"
                );
                return;
            }

            payload.evidence_id = evidenceId;
        }

        const button = $("submitRequest");

        button.disabled = true;
        button.textContent = "Submitting...";

        try {
            const result = await api("/requests", {
                method: "POST",
                body: JSON.stringify(payload)
            });

            $("requestForm").reset();

            updateRequestType();

            showMessage(
                result.message || "Request submitted successfully."
            );

            await loadRequests();

        } catch (error) {
            showMessage(error.message, "danger");

        } finally {
            button.disabled = false;
            button.textContent = "Submit Request";
        }
    }


    // -----------------------------------------------------
    // SUMMARY
    // -----------------------------------------------------

    function updateSummary() {
        $("totalRequests").textContent = requests.length;

        $("pendingRequests").textContent =
            requests.filter(
                item => item.status === "PENDING"
            ).length;

        $("approvedRequests").textContent =
            requests.filter(
                item => item.status === "APPROVED"
            ).length;

        $("rejectedRequests").textContent =
            requests.filter(
                item => item.status === "REJECTED"
            ).length;
    }


    // -----------------------------------------------------
    // REQUEST CARD
    // -----------------------------------------------------

    function requestCard(item) {
        const canReview =
            item.status === "PENDING";

        const canDownload =
            item.request_type === "EVIDENCE"
            && item.status === "APPROVED";

        const audit = (item.audit_history || []).map(log => `
            <div class="audit-box">
                <strong>${escapeHTML(log.action)}</strong>

                <div>
                    ${escapeHTML(log.details || "")}
                </div>

                <div class="muted mt-1">
                    ${escapeHTML(log.performer_name || "Officer")}
                    ·
                    ${escapeHTML(log.created_at || "")}
                </div>
            </div>
        `).join("");

        return `
            <article class="request-card"
                     data-request-id="${item.id}">

                <div class="d-flex justify-content-between
                            align-items-start gap-2">

                    <div>
                        <div class="request-title">
                            ${escapeHTML(item.request_type)}
                            Request #${item.id}
                        </div>

                        <div class="muted mt-1">
                            FIR:
                            ${escapeHTML(item.fir_number || item.fir_id)}
                            -
                            ${escapeHTML(item.fir_title || "")}
                        </div>
                    </div>

                    <span class="status status-${escapeHTML(item.status)}">
                        ${escapeHTML(item.status)}
                    </span>

                </div>


                <div class="row mt-3 g-3">

                    <div class="col-md-6">
                        <div class="muted">From Station</div>
                        <strong>
                            ${escapeHTML(item.from_station || "-")}
                        </strong>
                    </div>

                    <div class="col-md-6">
                        <div class="muted">To Station</div>
                        <strong>
                            ${escapeHTML(item.to_station || "-")}
                        </strong>
                    </div>

                    <div class="col-md-6">
                        <div class="muted">Requested By</div>
                        ${escapeHTML(item.requester_name || "-")}
                    </div>

                    <div class="col-md-6">
                        <div class="muted">Created</div>
                        ${escapeHTML(item.created_at || "-")}
                    </div>

                </div>


                <div class="mt-3">
                    <div class="muted">Request Explanation</div>
                    ${escapeHTML(item.request_message || "-")}
                </div>


                ${
                    item.evidence_id
                    ? `
                        <div class="mt-2 muted">
                            Evidence:
                            ${escapeHTML(
                                item.evidence_title || item.evidence_id
                            )}
                        </div>
                    `
                    : ""
                }


                ${
                    item.decision_message
                    ? `
                        <div class="mt-3">
                            <div class="muted">Decision Remarks</div>
                            ${escapeHTML(item.decision_message)}
                        </div>
                    `
                    : ""
                }


                ${
                    canReview
                    ? `
                        <div class="mt-3">

                            <input
                                class="form-control form-control-sm mb-2"
                                data-decision-message
                                maxlength="2000"
                                placeholder="Approval / rejection remarks"
                            >

                            <div class="d-flex gap-2">

                                <button
                                    class="btn btn-success btn-sm"
                                    data-action="approve">

                                    Approve

                                </button>

                                <button
                                    class="btn btn-outline-danger btn-sm"
                                    data-action="reject">

                                    Reject

                                </button>

                            </div>

                        </div>
                    `
                    : ""
                }


                ${
                    canDownload
                    ? `
                        <button
                            class="btn btn-primary btn-sm mt-3"
                            data-action="download">

                            Download Approved Evidence

                        </button>
                    `
                    : ""
                }


                ${
                    audit
                    ? `
                        <details class="mt-3">

                            <summary class="small fw-bold">
                                Audit History
                            </summary>

                            ${audit}

                        </details>
                    `
                    : ""
                }

            </article>
        `;
    }


    // -----------------------------------------------------
    // LOAD REQUESTS
    // -----------------------------------------------------

    async function loadRequests() {
        const params = new URLSearchParams();

        if ($("statusFilter").value) {
            params.set(
                "status_filter",
                $("statusFilter").value
            );
        }

        if ($("typeFilter").value) {
            params.set(
                "request_type",
                $("typeFilter").value
            );
        }

        params.set(
            "direction",
            $("directionFilter").value
        );

        $("requestList").innerHTML = `
            <div class="empty-state">
                Loading requests...
            </div>
        `;

        try {
            const result = await api(
                `/requests?${params.toString()}`
            );

            requests = result.items || [];

            updateSummary();

            if (!requests.length) {
                $("requestList").innerHTML = `
                    <div class="empty-state">
                        No coordination requests found.
                    </div>
                `;
                return;
            }

            $("requestList").innerHTML =
                requests.map(requestCard).join("");

        } catch (error) {
            $("requestList").innerHTML = `
                <div class="alert alert-danger">
                    ${escapeHTML(error.message)}
                </div>
            `;
        }
    }


    // -----------------------------------------------------
    // APPROVE / REJECT
    // -----------------------------------------------------

    async function decideRequest(
        requestId,
        decision,
        message
    ) {
        const confirmed = window.confirm(
            `Are you sure you want to ${decision.toLowerCase()} this request?`
        );

        if (!confirmed) return;

        try {
            const result = await api(
                `/requests/${requestId}/decision`,
                {
                    method: "POST",
                    body: JSON.stringify({
                        decision,
                        decision_message: message
                    })
                }
            );

            showMessage(
                result.message || "Decision saved successfully."
            );

            await loadRequests();

        } catch (error) {
            showMessage(error.message, "danger");
        }
    }


    // -----------------------------------------------------
    // DOWNLOAD SHARED EVIDENCE
    // -----------------------------------------------------

    async function downloadEvidence(requestId) {
        try {
            const response = await fetch(
                `${API}/requests/${requestId}/evidence-download`,
                {
                    method: "GET",
                    headers: headers(false)
                }
            );

            if (response.status === 401) {
                sessionStorage.clear();
                window.location.replace("/");
                return;
            }

            if (!response.ok) {
                const contentType =
                    response.headers.get("content-type") || "";

                let message = "Evidence download failed.";

                if (contentType.includes("application/json")) {
                    const result = await response.json();
                    message = result.detail || message;
                }

                throw new Error(message);
            }

            const hash = response.headers.get(
                "X-Evidence-SHA256"
            );

            const verified = response.headers.get(
                "X-Integrity-Verified"
            );

            if (verified !== "true" || !hash) {
                throw new Error(
                    "Server did not confirm evidence integrity."
                );
            }

            const blob = await response.blob();

            const url = URL.createObjectURL(blob);

            const anchor = document.createElement("a");

            anchor.href = url;
            anchor.download = `shared-evidence-${requestId}`;

            document.body.appendChild(anchor);
            anchor.click();
            anchor.remove();

            URL.revokeObjectURL(url);

            showMessage(
                `Evidence downloaded. SHA-256 integrity verified: ${hash}`
            );

            await loadRequests();

        } catch (error) {
            showMessage(error.message, "danger");
        }
    }


    // -----------------------------------------------------
    // EVENT LISTENERS
    // -----------------------------------------------------

    $("requestForm").addEventListener(
        "submit",
        submitRequest
    );

    $("requestType").addEventListener(
        "change",
        updateRequestType
    );

    $("refreshButton").addEventListener(
        "click",
        loadRequests
    );

    [
        "statusFilter",
        "typeFilter",
        "directionFilter"
    ].forEach(id => {
        $(id).addEventListener(
            "change",
            loadRequests
        );
    });


    $("requestList").addEventListener(
        "click",
        async event => {
            const button = event.target.closest(
                "[data-action]"
            );

            if (!button) return;

            const card = button.closest(
                "[data-request-id]"
            );

            if (!card) return;

            const requestId = Number(
                card.dataset.requestId
            );

            const action = button.dataset.action;

            if (action === "download") {
                await downloadEvidence(requestId);
                return;
            }

            const message = card.querySelector(
                "[data-decision-message]"
            )?.value.trim() || "";

            if (action === "approve") {
                await decideRequest(
                    requestId,
                    "APPROVE",
                    message
                );
            }

            if (action === "reject") {
                await decideRequest(
                    requestId,
                    "REJECT",
                    message
                );
            }
        }
    );


    // -----------------------------------------------------
    // INITIALIZATION
    // -----------------------------------------------------

    async function initialize() {
        updateRequestType();

        if (!token) {
            window.location.replace("/");
            return;
        }

        try {
            await loadStations();
            await loadRequests();

        } catch (error) {
            showMessage(error.message, "danger");
        }
    }

    initialize();

})();