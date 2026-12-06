document.addEventListener("DOMContentLoaded", () => {

    const token = sessionStorage.getItem("access_token");
    const tokenType = sessionStorage.getItem("token_type") || "bearer";

    const container = document.getElementById("stationContainer");
    const message = document.getElementById("pageMessage");

    if (!token) {
        window.location.replace("/");
        return;
    }

    const headers = {
        "Authorization": `${tokenType} ${token}`
    };

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, char => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        })[char]);
    }

    function initials(name) {
        return String(name || "Officer")
            .trim()
            .split(/\s+/)
            .slice(0, 2)
            .map(part => part[0]?.toUpperCase() || "")
            .join("");
    }

    function profileMarkup(person, officerId = null) {

        const image = person.profile_image
            ? `<img src="${escapeHTML(person.profile_image)}" alt="Officer photo">`
            : `<div class="avatar">${escapeHTML(initials(person.full_name))}</div>`;

        const upload = officerId
            ? `
                <label class="upload-photo">
                    Update profile photo
                    <input
                        type="file"
                        accept="image/jpeg,image/png,image/webp"
                        data-photo-id="${officerId}"
                    >
                </label>
            `
            : "";

        return `
            <div class="profile">
                ${image}
                <div>
                    <h3>${escapeHTML(person.full_name)}</h3>
                    <p>${escapeHTML(person.email || "")}</p>
                    <p>Badge: ${escapeHTML(person.badge_number || "Not assigned")}</p>
                    <span class="status ${person.is_active ? "active" : "inactive"}">
                        ${person.is_active ? "ACTIVE" : "INACTIVE"}
                    </span>
                </div>
            </div>
            ${upload}
        `;
    }

    function reportMarkup(report = {}) {

        return `
            <div class="report-grid">

                <div class="report-item">
                    <strong>${report.total_cases || 0}</strong>
                    <span>Total Assigned Cases</span>
                </div>

                <div class="report-item">
                    <strong>${report.solved_cases || 0}</strong>
                    <span>Solved Cases</span>
                </div>

                <div class="report-item">
                    <strong>${report.pending_cases || 0}</strong>
                    <span>Pending Cases</span>
                </div>

                <div class="report-item">
                    <strong>${report.under_investigation_cases || 0}</strong>
                    <span>Under Investigation</span>
                </div>

            </div>
        `;
    }

    async function api(url, options = {}) {

        const response = await fetch(url, {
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
            throw new Error(data.detail || "Unable to complete request.");
        }

        return data;
    }

    function renderDirectory(data) {

        document.getElementById("totalStations").textContent =
            data.summary.total_stations;

        document.getElementById("totalChiefs").textContent =
            data.summary.total_chief_officers;

        document.getElementById("totalInvestigators").textContent =
            data.summary.total_investigators;

        document.getElementById("totalCases").textContent =
            data.summary.investigator_assigned_cases;

        if (!data.stations.length) {
            container.innerHTML = `
                <div class="message">No police stations found.</div>
            `;
            return;
        }

        container.innerHTML = data.stations.map(station => {

            const chiefsHTML = station.chief_officers.length
                ? station.chief_officers.map(chief => {

                    const investigatorsHTML = chief.investigators.length
                        ? chief.investigators.map(officer => `
                            <article class="officer-card">
                                ${profileMarkup(officer, officer.id)}
                                ${reportMarkup(officer.report)}
                            </article>
                        `).join("")
                        : `<p>No investigators available.</p>`;

                    return `
                        <article class="chief-card">

                            ${profileMarkup(chief, chief.id)}

                            <h4 class="section-title">
                                Investigators (${chief.investigator_count})
                            </h4>

                            <div class="officer-grid">
                                ${investigatorsHTML}
                            </div>

                        </article>
                    `;

                }).join("")
                : `<p>No Chief Officer account found.</p>`;

            return `
                <section class="station-card">

                    <div class="station-header">

                        <div>
                            <h2>${escapeHTML(station.station_name)}</h2>

                            <p class="station-meta">
                                ${escapeHTML(station.station_code)}
                                · ${escapeHTML(station.district)}
                                · ${escapeHTML(station.state)}
                            </p>

                            <p class="station-meta">
                                ${escapeHTML(station.address || "")}
                            </p>
                        </div>

                        <div>
                            <span class="status ${station.is_active ? "active" : "inactive"}">
                                ${station.is_active ? "ACTIVE" : "INACTIVE"}
                            </span>

                            <p>${station.chief_officer_count} Chief Officer(s)</p>
                            <p>${station.total_firs} Total FIRs</p>
                            <p>${station.solved_firs} Solved FIRs</p>
                        </div>

                    </div>

                    <h3 class="section-title">Chief Officers and their Teams</h3>

                    <div class="chief-grid">
                        ${chiefsHTML}
                    </div>

                </section>
            `;

        }).join("");
    }

    async function loadDirectory() {

        message.style.display = "block";
        message.textContent = "Loading personnel information...";

        try {

            const data = await api("/api/organization/directory");

            renderDirectory(data);

            message.style.display = "none";

        } catch (error) {

            message.textContent = error.message;
            message.style.display = "block";

        }
    }

    container.addEventListener("change", async event => {

        const input = event.target.closest("input[data-photo-id]");

        if (!input || !input.files.length) return;

        const officerId = input.dataset.photoId;
        const file = input.files[0];

        if (file.size > 5 * 1024 * 1024) {
            alert("Image must be smaller than 5 MB.");
            input.value = "";
            return;
        }

        const formData = new FormData();
        formData.append("photo", file);

        try {

            const response = await fetch(
                `/api/organization/officers/${officerId}/photo`,
                {
                    method: "POST",
                    headers: {
                        "Authorization": `${tokenType} ${token}`
                    },
                    body: formData
                }
            );

            const result = await response.json();

            if (!response.ok) {
                throw new Error(result.detail || "Photo upload failed.");
            }

            alert("Officer photo updated successfully.");

            await loadDirectory();

        } catch (error) {

            alert(error.message);

        }
    });

    document.getElementById("refreshButton").addEventListener(
        "click",
        loadDirectory
    );

    document.getElementById("backButton").addEventListener(
        "click",
        () => {
            window.location.href = "/pages/dashboard.html";
        }
    );

    loadDirectory();

});