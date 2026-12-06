
document.addEventListener("DOMContentLoaded", () => {

    const API = window.location.origin;

    const token = sessionStorage.getItem("access_token");
    const tokenType = sessionStorage.getItem("token_type") || "bearer";

    if (!token) {
        window.location.replace("/");
        return;
    }

    const headers = {
        "Authorization": `${tokenType} ${token}`,
        "Content-Type": "application/json",
        "Accept": "application/json"
    };

    const form = document.getElementById("officerForm");
    const tableBody = document.getElementById("officerTableBody");
    const messageBox = document.getElementById("messageBox");

    const roleSelect = document.getElementById("role");
    const stationSelect = document.getElementById("stationId");

    let currentUser = null;
    let editingOfficerId = null;
    let officers = [];

    // =====================================================
    // HELPERS
    // =====================================================

    function normalizeRole(role) {
        return String(role?.value ?? role ?? "").toUpperCase().trim();
    }

    function getAllowedOfficerRole() {
        return currentUser?.role === "ADMIN"
            ? "STATION_OFFICER"
            : "INVESTIGATOR";
    }

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, char => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        })[char]);
    }

    function showMessage(message, type = "success") {
        messageBox.textContent = message;
        messageBox.className = `message ${type}`;

        window.scrollTo({
            top: 0,
            behavior: "smooth"
        });
    }

    function clearMessage() {
        messageBox.textContent = "";
        messageBox.className = "message";
    }

    async function apiRequest(url, options = {}) {

        const response = await fetch(`${API}${url}`, {
            ...options,
            headers: {
                ...headers,
                ...(options.headers || {})
            }
        });

        const data = await response.json().catch(() => ({}));

        if (response.status === 401) {
            sessionStorage.clear();
            window.location.replace("/");
            throw new Error("Session expired.");
        }

        if (!response.ok) {
            throw new Error(
                typeof data.detail === "string"
                    ? data.detail
                    : "Request failed."
            );
        }

        return data;
    }

    // =====================================================
    // CURRENT USER + ROLE RESTRICTIONS
    // =====================================================

    async function loadCurrentUser() {

        currentUser = await apiRequest("/api/auth/me");

        currentUser.role = normalizeRole(currentUser.role);

        if (!["ADMIN", "STATION_OFFICER"].includes(currentUser.role)) {
            throw new Error(
                "You are not authorized to manage officers."
            );
        }

        const roleFilter = document.getElementById("roleFilter");

        if (currentUser.role === "ADMIN") {

            // ADMIN CAN ONLY MANAGE CHIEF OFFICERS.

            roleSelect.querySelector(
                'option[value="INVESTIGATOR"]'
            )?.remove();

            roleSelect.value = "STATION_OFFICER";

            roleFilter.querySelector(
                'option[value="INVESTIGATOR"]'
            )?.remove();

            roleFilter.value = "STATION_OFFICER";

        } else {

            // CHIEF OFFICER CAN ONLY MANAGE INVESTIGATORS.

            document.getElementById("roleContainer").hidden = true;

            document.getElementById("stationContainer").hidden = true;

            roleSelect.value = "INVESTIGATOR";

            roleFilter.querySelector(
                'option[value="STATION_OFFICER"]'
            )?.remove();

            roleFilter.value = "INVESTIGATOR";
        }
    }

    // =====================================================
    // STATION DROPDOWN
    // =====================================================

    async function loadStations() {

        if (currentUser.role !== "ADMIN") {
            return;
        }

        const result = await apiRequest("/api/stations");

        stationSelect.innerHTML =
            '<option value="">Select Police Station</option>';

        (result.items || []).forEach(station => {

            const option = document.createElement("option");

            option.value = station.id;

            option.textContent =
                `${station.station_name} (${station.station_code})`;

            stationSelect.appendChild(option);

        });
    }

    // =====================================================
    // LOAD OFFICERS
    // =====================================================

    async function loadOfficers() {

        tableBody.innerHTML =
            '<tr><td colspan="8">Loading officers...</td></tr>';

        const params = new URLSearchParams();

        const search = document.getElementById("searchInput").value.trim();

        const role = document.getElementById("roleFilter").value;

        const active = document.getElementById("statusFilter").value;

        if (search) {
            params.set("search", search);
        }

        if (role) {
            params.set("role", role);
        }

        if (active !== "") {
            params.set("active", active);
        }

        const result = await apiRequest(
            `/api/officers?${params.toString()}`
        );

        const allowedRole = getAllowedOfficerRole();

        // Additional frontend restriction.
        // Backend also applies the same restriction.

        officers = (Array.isArray(result.items) ? result.items : [])
            .filter(officer =>
                normalizeRole(officer.role) === allowedRole
            );

        document.getElementById("officerCount").textContent =
            `${officers.length} officer(s) found`;

        renderOfficers();
    }

    // =====================================================
    // RENDER OFFICERS TABLE
    // =====================================================

    function renderOfficers() {

        if (!officers.length) {

            tableBody.innerHTML =
                '<tr><td colspan="8">No officers found.</td></tr>';

            return;
        }

        tableBody.innerHTML = officers.map(officer => {

            const statusClass = officer.is_active
                ? "status-active"
                : "status-inactive";

            const statusText = officer.is_active
                ? "Active"
                : "Inactive";

            const roleText =
                normalizeRole(officer.role) === "STATION_OFFICER"
                    ? "Chief Officer"
                    : "Investigator";

            return `
                <tr>

                    <td>${officer.id}</td>

                    <td>${escapeHTML(officer.full_name)}</td>

                    <td>${escapeHTML(officer.email)}</td>

                    <td>${escapeHTML(officer.badge_number || "-")}</td>

                    <td>${roleText}</td>

                    <td>${escapeHTML(officer.station_name || "-")}</td>

                    <td class="${statusClass}">
                        ${statusText}
                    </td>

                    <td>
                        <div class="officer-actions">

                            <button
                                class="secondary-btn"
                                data-action="edit"
                                data-id="${officer.id}">
                                Edit
                            </button>

                            <button
                                class="${officer.is_active ? "danger-btn" : "success-btn"}"
                                data-action="status"
                                data-id="${officer.id}"
                                data-active="${officer.is_active}">
                                ${officer.is_active ? "Deactivate" : "Activate"}
                            </button>

                        </div>
                    </td>

                </tr>
            `;

        }).join("");
    }

    // =====================================================
    // FORM RESET
    // =====================================================

    function resetForm() {

        editingOfficerId = null;

        form.reset();

        document.getElementById("formTitle").textContent =
            "Add New Officer";

        document.getElementById("saveButton").textContent =
            "Save Officer";

        document.getElementById("passwordHelp").textContent =
            "Minimum 8 characters.";

        document.getElementById("password").required = true;

        document.getElementById("cancelEditButton").hidden = true;

        roleSelect.value = getAllowedOfficerRole();
    }

    // =====================================================
    // EDIT OFFICER
    // =====================================================

    function editOfficer(officerId) {

        const officer = officers.find(
            item => Number(item.id) === Number(officerId)
        );

        if (!officer) {
            return;
        }

        editingOfficerId = officer.id;

        document.getElementById("formTitle").textContent =
            `Edit Officer #${officer.id}`;

        document.getElementById("fullName").value =
            officer.full_name || "";

        document.getElementById("email").value =
            officer.email || "";

        document.getElementById("password").value = "";

        document.getElementById("password").required = false;

        document.getElementById("passwordHelp").textContent =
            "Leave blank to keep the existing password.";

        document.getElementById("badgeNumber").value =
            officer.badge_number || "";

        document.getElementById("phoneNumber").value =
            officer.phone_number || "";

        // Role is fixed according to logged-in user's permission.
        roleSelect.value = getAllowedOfficerRole();

        if (currentUser.role === "ADMIN") {
            stationSelect.value = officer.station_id || "";
        }

        document.getElementById("saveButton").textContent =
            "Update Officer";

        document.getElementById("cancelEditButton").hidden = false;

        window.scrollTo({
            top: 0,
            behavior: "smooth"
        });
    }

    // =====================================================
    // SUBMIT FORM
    // =====================================================

    form.addEventListener("submit", async event => {

        event.preventDefault();

        clearMessage();

        const payload = {

            full_name: document.getElementById("fullName").value.trim(),

            email: document.getElementById("email").value.trim(),

            badge_number:
                document.getElementById("badgeNumber").value.trim() || null,

            phone_number:
                document.getElementById("phoneNumber").value.trim() || null

        };

        const password = document.getElementById("password").value;

        if (password) {
            payload.password = password;
        }

        // ADMIN: ONLY CHIEF OFFICER.
        if (currentUser.role === "ADMIN") {

            payload.role = "STATION_OFFICER";

            payload.station_id = Number(stationSelect.value);

            if (!payload.station_id) {

                showMessage(
                    "Please select a police station.",
                    "error"
                );

                return;
            }

        } else {

            // CHIEF OFFICER: ONLY INVESTIGATOR.
            payload.role = "INVESTIGATOR";
        }

        try {

            document.getElementById("saveButton").disabled = true;

            if (editingOfficerId) {

                await apiRequest(
                    `/api/officers/${editingOfficerId}`,
                    {
                        method: "PUT",
                        body: JSON.stringify(payload)
                    }
                );

                showMessage(
                    "Officer details updated successfully."
                );

            } else {

                if (!password || password.length < 8) {

                    throw new Error(
                        "Password must contain at least 8 characters."
                    );
                }

                await apiRequest(
                    "/api/officers",
                    {
                        method: "POST",
                        body: JSON.stringify(payload)
                    }
                );

                showMessage(
                    "Officer account created successfully."
                );
            }

            resetForm();

            await loadOfficers();

        } catch (error) {

            showMessage(error.message, "error");

        } finally {

            document.getElementById("saveButton").disabled = false;

        }
    });

    // =====================================================
    // ACTIVATE / DEACTIVATE
    // =====================================================

    async function changeStatus(officerId, currentlyActive) {

        const action = currentlyActive
            ? "deactivate"
            : "activate";

        if (!confirm(`Are you sure you want to ${action} this officer?`)) {
            return;
        }

        try {

            await apiRequest(
                `/api/officers/${officerId}/status`,
                {
                    method: "PATCH",
                    body: JSON.stringify({
                        is_active: !currentlyActive
                    })
                }
            );

            showMessage(
                `Officer ${action}d successfully.`
            );

            await loadOfficers();

        } catch (error) {

            showMessage(error.message, "error");

        }
    }

    // =====================================================
    // TABLE ACTIONS
    // =====================================================

    tableBody.addEventListener("click", event => {

        const button = event.target.closest("button[data-action]");

        if (!button) {
            return;
        }

        const officerId = Number(button.dataset.id);

        if (button.dataset.action === "edit") {
            editOfficer(officerId);
        }

        if (button.dataset.action === "status") {

            changeStatus(
                officerId,
                button.dataset.active === "true"
            );
        }
    });

    // =====================================================
    // FILTERS AND BUTTONS
    // =====================================================

    document.getElementById("refreshButton").addEventListener(
        "click",
        loadOfficers
    );

    document.getElementById("cancelEditButton").addEventListener(
        "click",
        resetForm
    );

    document.getElementById("backButton").addEventListener(
        "click",
        () => {
            window.location.href = "/pages/dashboard.html";
        }
    );

    let searchTimer;

    document.getElementById("searchInput").addEventListener(
        "input",
        () => {

            clearTimeout(searchTimer);

            searchTimer = setTimeout(
                loadOfficers,
                350
            );
        }
    );

    document.getElementById("roleFilter").addEventListener(
        "change",
        loadOfficers
    );

    document.getElementById("statusFilter").addEventListener(
        "change",
        loadOfficers
    );

    // =====================================================
    // INITIALIZATION
    // =====================================================

    async function initialize() {

        try {

            await loadCurrentUser();

            await loadStations();

            await loadOfficers();

        } catch (error) {

            showMessage(
                error.message,
                "error"
            );

        }
    }

    initialize();

});
