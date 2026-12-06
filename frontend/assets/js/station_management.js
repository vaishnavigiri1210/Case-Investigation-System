
document.addEventListener("DOMContentLoaded", () => {
    const API = "/api/stations";
    const token = sessionStorage.getItem("access_token");

    const body = document.getElementById("stationTableBody");
    const modal = document.getElementById("stationModal");
    const form = document.getElementById("stationForm");
    const message = document.getElementById("stationMessage");

    let stations = [];

    document.getElementById("todayDate").textContent =
        new Date().toLocaleDateString("en-IN", {
            weekday: "long",
            year: "numeric",
            month: "long",
            day: "numeric"
        });

    function headers(json = false) {
        const h = { Authorization: `Bearer ${token}` };
        if (json) h["Content-Type"] = "application/json";
        return h;
    }

    async function request(url, options = {}) {
        if (!token) {
            window.location.replace("/");
            throw new Error("Session expired. Please login again.");
        }

        const response = await fetch(url, options);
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

    function showMessage(text, type = "success") {
        message.textContent = text;
        message.className = `station-message show ${type}`;

        window.setTimeout(() => {
            message.className = "station-message";
        }, 4500);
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

    async function loadSummary() {
        const data = await request(`${API}/summary`, {
            headers: headers()
        });

        document.getElementById("totalStations").textContent =
            data.total_stations ?? 0;

        document.getElementById("activeStations").textContent =
            data.active_stations ?? 0;

        document.getElementById("inactiveStations").textContent =
            data.inactive_stations ?? 0;

        document.getElementById("totalFirs").textContent =
            data.total_firs ?? 0;
    }

    async function loadStations() {
        body.innerHTML =
            `<tr><td colspan="7" class="station-empty">Loading stations...</td></tr>`;

        try {
            const params = new URLSearchParams();

            const search = document.getElementById("stationSearch").value.trim();
            const district = document.getElementById("districtSearch").value.trim();

            if (search) params.set("search", search);
            if (district) params.set("district", district);

            const data = await request(`${API}?${params.toString()}`, {
                headers: headers()
            });

            stations = data.items || [];
            renderStations(stations);

        } catch (error) {
            body.innerHTML =
                `<tr><td colspan="7" class="station-empty">${escapeHTML(error.message)}</td></tr>`;
        }
    }

    function renderStations(items) {
        if (!items.length) {
            body.innerHTML =
                `<tr><td colspan="7" class="station-empty">No police stations found.</td></tr>`;
            return;
        }

        body.innerHTML = items.map(station => `
            <tr>
                <td><strong>${escapeHTML(station.station_code)}</strong></td>
                <td>${escapeHTML(station.station_name)}</td>
                <td>${escapeHTML(station.district)}, ${escapeHTML(station.state)}</td>
                <td>${station.officer_count ?? 0}</td>
                <td>${station.fir_count ?? 0}</td>
                <td>
                    <span class="station-status ${station.is_active ? "active" : "inactive"}">
                        ${station.is_active ? "ACTIVE" : "INACTIVE"}
                    </span>
                </td>
                <td>
                    <div class="station-actions">
                        <button class="station-btn secondary"
                            data-action="edit" data-id="${station.id}">Edit</button>
                        <button class="station-btn ${station.is_active ? "danger" : ""}"
                            data-action="toggle" data-id="${station.id}">
                            ${station.is_active ? "Deactivate" : "Activate"}
                        </button>
                    </div>
                </td>
            </tr>
        `).join("");
    }

    function openModal(station = null) {
        form.reset();

        document.getElementById("stationId").value = station?.id ?? "";
        document.getElementById("stationCode").value = station?.station_code ?? "";
        document.getElementById("stationName").value = station?.station_name ?? "";
        document.getElementById("stationDistrict").value = station?.district ?? "";
        document.getElementById("stationState").value =
            station?.state ?? "Maharashtra";
        document.getElementById("stationPhone").value =
            station?.contact_number ?? "";
        document.getElementById("stationEmail").value =
            station?.email ?? "";
        document.getElementById("stationAddress").value =
            station?.address ?? "";

        document.getElementById("modalTitle").textContent =
            station ? "Update Police Station" : "Add Police Station";

        document.getElementById("saveStation").textContent =
            station ? "Update Station" : "Save Station";

        modal.classList.add("open");
    }

    function closeModal() {
        modal.classList.remove("open");
    }

    document.getElementById("addStationButton").addEventListener(
        "click", () => openModal()
    );

    document.getElementById("closeModal").addEventListener(
        "click", closeModal
    );

    document.getElementById("cancelStation").addEventListener(
        "click", closeModal
    );

    modal.addEventListener("click", event => {
        if (event.target === modal) closeModal();
    });

    form.addEventListener("submit", async event => {
        event.preventDefault();

        const id = document.getElementById("stationId").value;

        const payload = {
            station_code: document.getElementById("stationCode").value.trim(),
            station_name: document.getElementById("stationName").value.trim(),
            district: document.getElementById("stationDistrict").value.trim(),
            state: document.getElementById("stationState").value.trim(),
            contact_number: document.getElementById("stationPhone").value.trim() || null,
            email: document.getElementById("stationEmail").value.trim() || null,
            address: document.getElementById("stationAddress").value.trim() || null
        };

        const saveButton = document.getElementById("saveStation");
        saveButton.disabled = true;
        saveButton.textContent = "Saving...";

        try {
            const url = id ? `${API}/${id}` : API;
            const method = id ? "PUT" : "POST";

            const result = await request(url, {
                method,
                headers: headers(true),
                body: JSON.stringify(payload)
            });

            closeModal();
            showMessage(result.message || "Station saved successfully.");
            await Promise.all([loadSummary(), loadStations()]);

        } catch (error) {
            showMessage(error.message, "error");
        } finally {
            saveButton.disabled = false;
            saveButton.textContent = id ? "Update Station" : "Save Station";
        }
    });

    body.addEventListener("click", async event => {
        const button = event.target.closest("button[data-action]");
        if (!button) return;

        const id = Number(button.dataset.id);
        const action = button.dataset.action;
        const station = stations.find(item => item.id === id);

        if (!station) return;

        if (action === "edit") {
            openModal(station);
            return;
        }

        if (action === "toggle") {
            const nextStatus = !station.is_active;

            const confirmed = window.confirm(
                `${nextStatus ? "Activate" : "Deactivate"} ${station.station_name}?`
            );

            if (!confirmed) return;

            try {
                const result = await request(`${API}/${id}/status`, {
                    method: "PATCH",
                    headers: headers(true),
                    body: JSON.stringify({ is_active: nextStatus })
                });

                showMessage(result.message);
                await Promise.all([loadSummary(), loadStations()]);

            } catch (error) {
                showMessage(error.message, "error");
            }
        }
    });

    document.getElementById("refreshStations").addEventListener(
        "click",
        async () => {
            await Promise.all([loadSummary(), loadStations()]);
        }
    );

    let searchTimer;

    document.getElementById("stationSearch").addEventListener("input", () => {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(loadStations, 350);
    });

    document.getElementById("districtSearch").addEventListener("input", () => {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(loadStations, 350);
    });

    document.getElementById("logoutButton").addEventListener("click", () => {
        sessionStorage.clear();
        window.location.replace("/");
    });

    async function initialize() {
        try {
            await Promise.all([loadSummary(), loadStations()]);
        } catch (error) {
            showMessage(error.message, "error");
        }
    }

    initialize();
});
