
document.addEventListener("DOMContentLoaded", () => {

    const API = "/api/crime-patterns/overview";
    const token = sessionStorage.getItem("access_token");

    const $ = id => document.getElementById(id);

    let categoryChart = null;
    let monthlyRegistrationChart = null;

    // =====================================================
    // HTML ESCAPING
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

    // =====================================================
    // API REQUEST
    // =====================================================

    async function getJSON(url) {

        if (!token) {
            window.location.replace("/");
            throw new Error("Please login again.");
        }

        const response = await fetch(url, {
            headers: {
                Authorization: `Bearer ${token}`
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
                data.detail || "Unable to load crime pattern data."
            );
        }

        return data;
    }

    // =====================================================
    // ROLE NORMALIZATION
    // =====================================================

    function normalizeRole(role) {

        const normalized = String(role || "")
            .toUpperCase()
            .trim();

        // Both backend role names represent Chief Officer access.
        if (normalized === "STATION_OFFICER") {
            return "CHIEF_OFFICER";
        }

        return normalized;
    }

    // =====================================================
    // ROLE-BASED PANEL VISIBILITY
    // =====================================================

    function applyRoleVisibility(role) {

        const normalizedRole = normalizeRole(role);

        const officerPanel = $("officerAnalysisPanel");
        const stationPanel = $("stationComparisonPanel");
        const investigatorTrendPanel = $("investigatorTrendPanel");

        const isAdmin = normalizedRole === "ADMIN";
        const isChief = normalizedRole === "CHIEF_OFFICER";
        const isInvestigator = normalizedRole === "INVESTIGATOR";

        // Admin and Chief Officer can see officer analysis.
        if (officerPanel) {
            officerPanel.hidden = isInvestigator;
        }

        // Only Admin can see station comparison.
        if (stationPanel) {
            stationPanel.hidden = !isAdmin;
        }

        // Investigator sees monthly line chart.
        if (investigatorTrendPanel) {
            investigatorTrendPanel.hidden = !isInvestigator;
        }

        // The additional station KPI is not required.
        const stationRegisteredCard = $("stationRegisteredCard");

        if (stationRegisteredCard) {
            stationRegisteredCard.hidden = true;
        }

        return {
            isAdmin,
            isChief,
            isInvestigator
        };
    }

    // =====================================================
    // BAR CHARTS
    // =====================================================

    function renderBars(
        id,
        items,
        labelKey,
        countKey,
        limit = 12
    ) {

        const container = $(id);
        if (!container) return;

        const rows = (Array.isArray(items) ? items : [])
            .slice(0, limit);

        if (!rows.length) {
            container.innerHTML =
                `<p class="pattern-empty">No records available.</p>`;
            return;
        }

        const max = Math.max(
            1,
            ...rows.map(item => Number(item[countKey] || 0))
        );

        container.innerHTML = rows.map(item => {

            const count = Number(item[countKey] || 0);
            const width = Math.max(2, count / max * 100);

            return `
                <div class="pattern-bars">
                    <div>
                        <span>${escapeHTML(item[labelKey])}</span>
                        <strong>${count}</strong>
                    </div>

                    <div class="pattern-track">
                        <span style="width:${width}%"></span>
                    </div>
                </div>
            `;

        }).join("");
    }

    // =====================================================
    // CATEGORY DOUGHNUT CHART
    // =====================================================

    function renderCategoryPie(items) {

        const canvas = $("categoryPieChart");

        // Support both HTML versions.
        const emptyMessage =
            $("categoryChartEmpty") || $("categoryPieEmpty");

        if (!canvas) return;

        if (!window.Chart) {
            canvas.hidden = true;

            if (emptyMessage) {
                emptyMessage.hidden = false;
                emptyMessage.textContent =
                    "Chart.js could not be loaded.";
            }

            return;
        }

        const rows = (Array.isArray(items) ? items : [])
            .filter(item => Number(item.count) > 0);

        if (categoryChart) {
            categoryChart.destroy();
            categoryChart = null;
        }

        if (!rows.length) {

            canvas.hidden = true;

            if (emptyMessage) {
                emptyMessage.hidden = false;
            }

            return;
        }

        canvas.hidden = false;

        if (emptyMessage) {
            emptyMessage.hidden = true;
        }

        categoryChart = new Chart(canvas, {

            type: "doughnut",

            data: {

                labels: rows.map(item => item.category),

                datasets: [{
                    data: rows.map(item => Number(item.count)),
                    borderWidth: 2,
                    hoverOffset: 8
                }]

            },

            options: {

                responsive: true,
                maintainAspectRatio: false,

                plugins: {

                    legend: {
                        position: "bottom"
                    },

                    tooltip: {

                        callbacks: {

                            label: context =>
                                `${context.label}: ${context.parsed} FIRs`

                        }

                    }

                },

                cutout: "58%"

            }

        });
    }

    // =====================================================
    // INVESTIGATOR MONTHLY REGISTRATION LINE CHART
    // Uses monthly_registration_trend from backend.
    // =====================================================

    function renderMonthlyRegistrationChart(items) {

        const canvas = $("monthlyRegistrationChart");

        // Support both HTML versions.
        const emptyMessage =
            $("investigatorTrendEmpty") || $("monthlyTrendEmpty");

        if (!canvas) return;

        if (!window.Chart) {

            canvas.hidden = true;

            if (emptyMessage) {
                emptyMessage.hidden = false;
                emptyMessage.textContent =
                    "Chart.js could not be loaded.";
            }

            return;
        }

        const rows = (Array.isArray(items) ? items : [])
            .filter(item => item.period || item.month_label || item.month || item.label)
            .sort((a, b) =>
                String(a.period || a.month || a.month_label || a.label)
                    .localeCompare(
                        String(b.period || b.month || b.month_label || b.label)
                    )
            );

        if (monthlyRegistrationChart) {
            monthlyRegistrationChart.destroy();
            monthlyRegistrationChart = null;
        }

        if (!rows.length) {

            canvas.hidden = true;

            if (emptyMessage) {
                emptyMessage.hidden = false;
            }

            return;
        }

        canvas.hidden = false;

        if (emptyMessage) {
            emptyMessage.hidden = true;
        }

        const labels = rows.map(item =>
            item.period || item.month_label || item.month || item.label
        );

        const values = rows.map(item =>
            Number(item.count ?? item.total ?? 0)
        );

        monthlyRegistrationChart = new Chart(canvas, {

            type: "line",

            data: {

                labels,

                datasets: [{

                    label: "Assigned FIR Registrations",

                    data: values,

                    borderColor: "#2563eb",

                    backgroundColor: "rgba(37, 99, 235, 0.12)",

                    borderWidth: 3,

                    tension: 0.35,

                    fill: true,

                    pointRadius: 4,

                    pointHoverRadius: 6

                }]

            },

            options: {

                responsive: true,

                maintainAspectRatio: false,

                interaction: {
                    intersect: false,
                    mode: "index"
                },

                plugins: {

                    legend: {
                        display: true,
                        position: "bottom"
                    },

                    tooltip: {

                        callbacks: {

                            label: context =>
                                `${context.parsed.y} FIRs`

                        }

                    }

                },

                scales: {

                    y: {

                        beginAtZero: true,

                        ticks: {
                            precision: 0
                        },

                        title: {
                            display: true,
                            text: "Number of FIRs"
                        }

                    },

                    x: {

                        title: {
                            display: true,
                            text: "Registration Month"
                        }

                    }

                }

            }

        });
    }

    // =====================================================
    // HOTSPOTS
    // =====================================================

    function renderHotspots(items) {

        const container = $("hotspotRows");
        if (!container) return;

        if (!Array.isArray(items) || !items.length) {

            container.innerHTML = `
                <tr>
                    <td colspan="5">No coordinate clusters available.</td>
                </tr>
            `;

            return;
        }

        container.innerHTML = items.map(item => {

            const latitude = Number(item.latitude);
            const longitude = Number(item.longitude);

            return `
                <tr>
                    <td>${escapeHTML(item.label || "Unknown")}</td>

                    <td>
                        ${Number.isFinite(latitude)
                            ? latitude.toFixed(4)
                            : "—"}
                    </td>

                    <td>
                        ${Number.isFinite(longitude)
                            ? longitude.toFixed(4)
                            : "—"}
                    </td>

                    <td>
                        <strong>${Number(item.fir_count || 0)}</strong>
                    </td>

                    <td>${(item.station_ids || []).length}</td>
                </tr>
            `;

        }).join("");
    }

    // =====================================================
    // STATION COMPARISON
    // ADMIN ONLY
    // =====================================================

    function renderStations(items) {

        const container = $("stationRows");
        if (!container) return;

        if (!Array.isArray(items) || !items.length) {

            container.innerHTML = `
                <tr>
                    <td colspan="8">No station data available.</td>
                </tr>
            `;

            return;
        }

        container.innerHTML = items.map(item => `

            <tr>

                <td>
                    <strong>${escapeHTML(item.station_name)}</strong>
                </td>

                <td>${escapeHTML(item.district || "—")}</td>

                <td>${Number(item.total_firs || 0)}</td>

                <td>${Number(item.registered || 0)}</td>

                <td>${Number(item.under_investigation || 0)}</td>

                <td>${Number(item.pending || 0)}</td>

                <td>${Number(item.solved || 0)}</td>

                <td>${Number(item.closed || 0)}</td>

            </tr>

        `).join("");
    }

    // =====================================================
    // MAIN DATA LOADER
    // =====================================================

    async function load() {

        const errorBox = $("patternError");
        const refreshButton = $("refreshButton");

        if (errorBox) {
            errorBox.hidden = true;
            errorBox.textContent = "";
        }

        if (refreshButton) {
            refreshButton.disabled = true;
        }

        try {

            const days = $("periodSelect")?.value || 365;

            const data = await getJSON(
                `${API}?days=${encodeURIComponent(days)}`
            );

            const role = normalizeRole(data.role);

            // =================================================
            // ROLE VISIBILITY
            // =================================================

            const roleSettings = applyRoleVisibility(role);

            // =================================================
            // KPI CARDS
            // =================================================

            // All-time role-visible FIR count.
            // total_records is selected-period count and must not
            // be used for this KPI.

            const totalRecords = $("totalRecords");

            if (totalRecords) {
                totalRecords.textContent =
                    Number(data.total_firs ?? 0).toLocaleString("en-IN");
            }

            const crimeTypes = $("crimeTypes");

            if (crimeTypes) {
                crimeTypes.textContent =
                    (data.crime_categories || []).length;
            }

            const missingGps = $("missingGps");

            if (missingGps) {
                missingGps.textContent = Number(
                    data.spatial_analysis?.records_without_coordinates ?? 0
                ).toLocaleString("en-IN");
            }

            // =================================================
            // CATEGORY DISTRIBUTION
            // =================================================

            renderCategoryPie(data.crime_categories);

            // =================================================
            // INVESTIGATOR MONTHLY LINE CHART
            // =================================================

            if (roleSettings.isInvestigator) {

                renderMonthlyRegistrationChart(
                    data.monthly_registration_trend
                );

            } else if (monthlyRegistrationChart) {

                monthlyRegistrationChart.destroy();
                monthlyRegistrationChart = null;

            }

            // =================================================
            // OFFICER-WISE ANALYSIS
            //
            // ADMIN:
            // Chief Officers and their registration counts.
            //
            // CHIEF:
            // Investigators of own station and assigned FIRs.
            //
            // INVESTIGATOR:
            // Hidden.
            // =================================================

            if (roleSettings.isAdmin || roleSettings.isChief) {

                renderBars(
                    "officerBars",
                    data.officer_fir_registration,
                    "officer_name",
                    "fir_count",
                    50
                );

            }

            // =================================================
            // INCIDENT DISTRIBUTION
            // =================================================

            renderBars(
                "incidentBars",
                data.incident_types,
                "type",
                "count"
            );

            // =================================================
            // MONTHLY REGISTRATION BAR ANALYSIS
            // =================================================

            renderBars(
                "monthlyBars",
                data.monthly_registration_trend,
                "period",
                "count",
                18
            );

            // =================================================
            // WEEKDAY
            // =================================================

            renderBars(
                "weekdayBars",
                data.temporal_analysis?.weekday,
                "day",
                "count",
                7
            );

            // =================================================
            // HOURLY
            // =================================================

            renderBars(
                "hourlyBars",
                data.temporal_analysis?.hourly,
                "hour",
                "count",
                24
            );

            // =================================================
            // LOCATION
            // =================================================

            renderBars(
                "locationBars",
                data.spatial_analysis?.location_frequency,
                "location",
                "count"
            );

            // =================================================
            // MODUS OPERANDI
            // =================================================

            renderBars(
                "modusBars",
                data.modus_operandi_patterns,
                "keyword",
                "frequency"
            );

            // =================================================
            // HOTSPOTS
            // =================================================

            renderHotspots(
                data.spatial_analysis?.coordinate_hotspots
            );

            // =================================================
            // STATION COMPARISON
            // ADMIN ONLY
            // =================================================

            if (roleSettings.isAdmin) {
                renderStations(data.station_comparison);
            }

            // =================================================
            // UPDATED TIME
            // =================================================

            const updatedAt = $("updatedAt");

            if (updatedAt) {
                updatedAt.textContent =
                    `Updated ${new Date().toLocaleString("en-IN")}`;
            }

        } catch (error) {

            if (errorBox) {
                errorBox.hidden = false;
                errorBox.textContent = error.message;
            }

            console.error("Crime Pattern Analysis Error:", error);

        } finally {

            if (refreshButton) {
                refreshButton.disabled = false;
            }

        }
    }

    // =====================================================
    // EVENTS
    // =====================================================

    $("refreshButton")?.addEventListener("click", load);

    $("periodSelect")?.addEventListener("change", load);

    $("logoutButton")?.addEventListener("click", () => {

        sessionStorage.clear();
        window.location.replace("/");

    });

    // =====================================================
    // INITIAL LOAD
    // =====================================================

    load();

});
