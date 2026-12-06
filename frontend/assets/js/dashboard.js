
document.addEventListener("DOMContentLoaded", () => {

    "use strict";

    const API_BASE_URL = window.location.origin;

    const token = sessionStorage.getItem("access_token");
    const tokenType = sessionStorage.getItem("token_type") || "bearer";

    if (!token) {
        window.location.replace("/");
        return;
    }

    const statsGrid = document.getElementById("statsGrid");
    const recentFirsBody = document.getElementById("recentFirsBody");
    const dashboardError = document.getElementById("dashboardError");


    // =====================================================
    // ROLE CONFIGURATION
    // =====================================================

    const roleConfig = {

        ADMIN: {

            title: "Police Command Centre",

            description:
                "District-wide police administration and investigation monitoring.",

            theme: "theme-admin",

            color: "Admin",

            permissions: [
                "stations",
                "officers",
                "accounts",
                "personnel",
                "audit",
                "firs",
                "persons",
                "evidence",
                "linking",
                "graph",
                "tasks",
                "legal",
                "court",
                "crime_patterns",
                "mathematics",
                "intelligence",
                "cross_station",
                "notifications"
            ],

            cards: [

                ["Total Police Stations", "total_stations", "Stations", "station"],
                ["Active Police Stations", "active_stations", "Operational", "success"],
                ["Chief Officers", "chief_officers", "Station heads", "officer"],
                ["Active Police Officers", "active_officers", "Investigating officers", "officer"],
                ["Total FIRs", "total_firs", "District-wide records", "fir"],
                ["Pending Cases", "pending", "Awaiting investigation", "warning"],
                ["Under Investigation", "under_investigation", "Active investigations", "primary"],
                ["Solved Cases", "solved", "Solved records", "success"],
                ["Total Persons", "total_persons", "Unique linked profiles", "person"],
                ["Overdue Tasks", "overdue_tasks", "Requires attention", "danger"],
                ["Unread Notifications", "unread_notifications", "Requires attention", "warning"]

            ],

            actions: [
                "firs",
                "graph",
                "investigation_chain",
                "investigation_timeline"
            ],

            showStationBreakdown: true
        },


        STATION_OFFICER: {

            title: "Station Command Dashboard",

            description:
                "Monitor your station's FIRs, officers and investigation workload.",

            theme: "theme-chief",

            color: "Chief Officer",

            permissions: [
                "firs",
                "persons",
                "evidence",
                "linking",
                "graph",
                "tasks",
                "legal",
                "court",
                "crime_patterns",
                "mathematics",
                "intelligence",
                "cross_station",
                "officers",
                "accounts",
                "notifications",
                "investigation_chain",
                "investigation_timeline"
            ],

            cards: [

                ["Total FIRs", "total_firs", "Station FIR records", "fir"],
                ["Active Officers", "active_officers", "Active investigators", "officer"],
                ["Inactive Officers", "inactive_officers", "Inactive accounts", "warning"],
                ["Pending Cases", "pending", "Awaiting investigation", "warning"],
                ["Under Investigation", "under_investigation", "Active cases", "primary"],
                ["Solved Cases", "solved", "Solved records", "success"],
                ["Total Persons", "total_persons", "Linked person profiles", "person"],
                ["Total Tasks", "total_tasks", "Station tasks", "task"],
                ["Overdue Tasks", "overdue_tasks", "Requires attention", "danger"],
                ["Case Links", "case_links", "Related FIR suggestions", "link"],
                ["Unread Notifications", "unread_notifications", "Requires attention", "warning"]

            ],

            actions: [
                "firs",
                "graph",
                "tasks",
                "investigation_chain",
                "investigation_timeline"
            ],

            showStationBreakdown: true
        },


        INVESTIGATOR: {

            title: "My Investigation Desk",

            description:
                "Your assigned investigation work and case progress.",

            theme: "theme-investigator",

            color: "Police Officer",

            permissions: [
                "firs",
                "persons",
                "evidence",
                "linking",
                "graph",
                "tasks",
                "legal",
                "court",
                "notifications",
                "investigation_chain",
                "investigation_timeline"
            ],

            cards: [

                ["Assigned FIRs", "total_firs", "FIRs assigned to you", "fir"],
                ["Active Investigations", "under_investigation", "Currently investigating", "primary"],
                ["Pending Cases", "pending", "Awaiting action", "warning"],
                ["Solved Cases", "solved", "Solved records", "success"],
                ["My Tasks", "total_tasks", "Investigation tasks assigned to you", "task"],
                ["Created Tasks", "created", "Tasks awaiting assignment", "warning"],
                ["Assigned Tasks", "assigned", "Tasks assigned to you", "warning"],
                ["In Progress Tasks", "in_progress", "Currently working", "primary"],
                ["Completed Tasks", "completed", "Completed work", "success"],
                ["Overdue Tasks", "overdue_tasks", "Requires attention", "danger"],
                ["Related Case Links", "case_links", "Related FIR suggestions", "link"],
                ["Unread Notifications", "unread_notifications", "Requires attention", "warning"]

            ],

            actions: [
                "firs",
                "graph",
                "tasks",
                "investigation_chain",
                "investigation_timeline"
            ],

            showStationBreakdown: false
        }

    };


    // CHIEF OFFICER COMPATIBILITY

    roleConfig.CHIEF_OFFICER = roleConfig.STATION_OFFICER;


    // =====================================================
    // AVAILABLE MODULES
    // =====================================================

    const moduleConfig = {

        firs: {
            name: "FIR Management",
            description: "View authorized FIR records",
            url: "/pages/fir_management.html",
            icon: "▤"
        },

        persons: {
            name: "Person Management",
            description: "Manage authorized person records",
            url: "/pages/person_management.html",
            icon: "♙"
        },

        evidence: {
            name: "Evidence Management",
            description: "Manage investigation evidence",
            url: "/pages/evidence_management.html",
            icon: "▣"
        },

        linking: {
            name: "Case Linking",
            description: "Review related FIR suggestions",
            url: "/pages/case_linking.html",
            icon: "⇄"
        },

        graph: {
            name: "Graph Analysis",
            description: "Explore case relationships",
            url: "/pages/graph_analysis.html",
            icon: "⌘"
        },

        tasks: {
            name: "Investigation Tasks",
            description: "Monitor investigation workload",
            url: "/pages/coordination.html",
            icon: "☷"
        },

        stations: {
            name: "Police Station Management",
            description: "Create and manage police stations",
            url: "/pages/station_management.html",
            icon: "⌂"
        },

        officers: {
            name: "Officer Management",
            description: "Manage authorized police officers",
            url: "/pages/officer_management.html",
            icon: "♟"
        },

        accounts: {
            name: "Account Management",
            description: "Register authorized personnel accounts",
            url: "/pages/account_management.html",
            icon: "＋"
        },

        personnel: {
            name: "Personnel Directory",
            description: "View authorized personnel details",
            url: "/pages/personnel_directory.html",
            icon: "☷"
        },

        audit: {
            name: "Audit Monitoring",
            description: "Monitor system activities and audit records",
            url: "/pages/audit_monitoring.html",
            icon: "▧"
        },

        legal: {
            name: "Legal Management",
            description: "Manage legal case information",
            url: "/pages/legal_management.html",
            icon: "§"
        },

        court: {
            name: "Court Tracking",
            description: "Track court proceedings and hearings",
            url: "/pages/court_tracking.html",
            icon: "⚖"
        },

        crime_patterns: {
            name: "Crime Pattern Analysis",
            description: "Analyze crime patterns and trends",
            url: "/pages/crime_patterns.html",
            icon: "◉"
        },

        mathematics: {
            name: "Discrete Mathematics Engine",
            description: "Explore mathematical investigation algorithms",
            url: "/pages/advanced_mathematics.html",
            icon: "∑"
        },

        intelligence: {
            name: "Intelligence Dashboard",
            description: "View investigation intelligence",
            url: "/pages/intelligence_dashboard.html",
            icon: "▥"
        },

        investigation_chain: {
            name: "Investigation Chain Builder",
            description: "Automatically identify and review connected FIR relationships",
            url: "/pages/investigation_chain_builder.html",
            icon: "⌘"
        },

        investigation_timeline: {
            name: "Investigation Timeline",
            description: "View chronological FIR investigation events",
            url: "/pages/investigation_timeline.html",
            icon: "◷"
        },

        cross_station: {
            name: "Cross-Station Coordination",
            description: "Coordinate investigations across stations",
            url: "/pages/cross_station_coordination.html",
            icon: "⌁"
        },

        notifications: {
            name: "Notifications",
            description: "View your notifications",
            url: "/pages/notification_center.html",
            icon: "♢"
        }

    };


    // =====================================================
    // UTILITY FUNCTIONS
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


    function formatNumber(value) {

        const number = Number(value);

        return Number.isFinite(number)
            ? number.toLocaleString("en-IN")
            : "0";

    }


    function setText(id, value) {

        const element = document.getElementById(id);

        if (element) {
            element.textContent = value ?? "";
        }

    }


    function showError(message) {

        if (!dashboardError) {
            console.error("Dashboard:", message);
            return;
        }

        dashboardError.textContent = message;
        dashboardError.hidden = false;

    }


    function hideError() {

        if (!dashboardError) {
            return;
        }

        dashboardError.textContent = "";
        dashboardError.hidden = true;

    }


    async function readResponse(response) {

        const contentType = response.headers.get("content-type") || "";

        if (!contentType.includes("application/json")) {

            const responseText = await response.text();

            throw new Error(
                responseText || "The server returned an invalid response."
            );

        }

        return response.json();

    }


    function handleUnauthorized() {

        sessionStorage.clear();
        window.location.replace("/");

    }


    function normalizeRole(role) {

        const normalized = String(role || "")
            .trim()
            .toUpperCase();

        return normalized === "CHIEF_OFFICER"
            ? "CHIEF_OFFICER"
            : normalized;

    }


    // =====================================================
    // USER PROFILE AND THEME
    // =====================================================

    function renderUser(user, config) {

        const fullName = user.full_name || "Police User";

        document.body.classList.remove(
            "theme-admin",
            "theme-chief",
            "theme-investigator"
        );

        document.body.classList.add(config.theme);

        setText("welcomeTitle", `Welcome, ${fullName}`);

        setText("welcomeDescription", config.description);

        setText("topbarTitle", config.title);

        setText("rolePill", config.color.toUpperCase());

        setText("sidebarName", fullName);

        setText("sidebarRole", config.color);


        const avatarElement = document.getElementById("sidebarAvatar");

        if (avatarElement && avatarElement.tagName !== "IMG") {

            avatarElement.textContent =
                fullName.charAt(0).toUpperCase();

        }


        setText(
            "welcomeEyebrow",
            user.station_name
                ? user.station_name.toUpperCase()
                : "DISTRICT ADMINISTRATION"
        );


        setText(
            "welcomeDate",
            new Date().toLocaleDateString("en-IN", {
                weekday: "long",
                day: "numeric",
                month: "long",
                year: "numeric"
            })
        );

    }


    // =====================================================
    // ROLE-BASED SIDEBAR PERMISSIONS
    // =====================================================

    function applySidebarPermissions(config) {

        const allowedModules = new Set(config.permissions);

        const sidebarLinks = document.querySelectorAll(
            ".sidebar-nav [data-permission]"
        );

        sidebarLinks.forEach(link => {

            const permission = link.dataset.permission;

            link.style.display = allowedModules.has(permission)
                ? ""
                : "none";

        });


        const adminHeading = document.querySelector(".admin-heading");

        if (adminHeading) {

            const canManageAdministration =
                allowedModules.has("stations") ||
                allowedModules.has("officers") ||
                allowedModules.has("accounts");

            adminHeading.style.display =
                canManageAdministration ? "" : "none";

        }

    }


    // =====================================================
    // DASHBOARD STATISTICS
    // =====================================================

    function renderCards(overview, tasks, links, config) {

        if (!statsGrid) {
            console.error("Dashboard statsGrid element not found.");
            return;
        }

        overview = overview || {};
        tasks = tasks || {};
        links = links || {};

        const data = {

            ...overview,

            created: tasks.created ?? 0,
            assigned: tasks.assigned ?? 0,
            in_progress: tasks.in_progress ?? 0,
            completed: tasks.completed ?? 0,

            case_links: links.total ?? overview.total_case_links ?? 0

        };


        statsGrid.innerHTML = config.cards.map((card, index) => {

            const [label, key, description, type] = card;

            return `

                <article class="stat-card card-${escapeHTML(type)}">

                    <div class="stat-card-top">

                        <span>${escapeHTML(label)}</span>

                        <span class="stat-icon">
                            ${index + 1}
                        </span>

                    </div>

                    <strong class="stat-value">
                        ${formatNumber(data[key])}
                    </strong>

                    <small>
                        ${escapeHTML(description)}
                    </small>

                </article>

            `;

        }).join("");

    }


    // =====================================================
    // ROLE-BASED QUICK ACTIONS
    // =====================================================

    function renderActions(config) {

        const container = document.getElementById("quickActions");

        if (!container) {
            console.warn("Quick actions container not found.");
            return;
        }

        container.innerHTML = config.actions.map(key => {

            const item = moduleConfig[key];

            if (!item) {
                return "";
            }

            return `

                <a href="${item.url}" class="action-card">

                    <span class="action-icon">
                        ${item.icon}
                    </span>

                    <strong>
                        ${escapeHTML(item.name)}
                    </strong>

                    <small>
                        ${escapeHTML(item.description)}
                    </small>

                </a>

            `;

        }).join("");

    }


    // =====================================================
    // RECENT FIR RECORDS
    // =====================================================

    function renderRecentFirs(records) {

        if (!recentFirsBody) {
            console.warn("Recent FIR table body not found.");
            return;
        }

        if (!Array.isArray(records) || records.length === 0) {

            recentFirsBody.innerHTML = `

                <tr>
                    <td colspan="5" class="empty-state">
                        No FIR records available in your authorized scope.
                    </td>
                </tr>

            `;

            return;
        }


        recentFirsBody.innerHTML = records.slice(0, 5).map(fir => {

            const status = String(fir.status || "UNKNOWN");

            return `

                <tr>

                    <td>
                        ${escapeHTML(fir.fir_number)}
                    </td>

                    <td>
                        ${escapeHTML(fir.title)}
                    </td>

                    <td>
                        ${escapeHTML(fir.station_name)}
                    </td>

                    <td>

                        <span class="table-badge">
                            ${escapeHTML(fir.priority)}
                        </span>

                    </td>

                    <td>

                        <span class="status-badge status-${escapeHTML(status.toLowerCase())}">

                            ${escapeHTML(
                                status.replace(/_/g, " ")
                            )}

                        </span>

                    </td>

                </tr>

            `;

        }).join("");

    }


    // =====================================================
    // STATION-WISE FIR BREAKDOWN
    // =====================================================

    function configureStationBreakdown(config) {

        const section = document.getElementById(
            "stationBreakdownSection"
        );

        const tableBody = document.getElementById(
            "stationBreakdownBody"
        );

        if (!section) {
            return;
        }

        if (config.showStationBreakdown) {

            section.hidden = false;
            section.style.display = "";

        } else {

            section.hidden = true;
            section.style.display = "none";

            if (tableBody) {
                tableBody.innerHTML = "";
            }

        }

    }


    async function loadStationBreakdown() {

        const tableBody = document.getElementById(
            "stationBreakdownBody"
        );

        if (!tableBody) {
            return;
        }

        try {

            const response = await fetch(
                `${API_BASE_URL}/api/dashboard/station-breakdown`,
                {
                    method: "GET",
                    headers: {
                        "Authorization": `${tokenType} ${token}`,
                        "Accept": "application/json"
                    }
                }
            );


            if (response.status === 401) {
                handleUnauthorized();
                return;
            }


            const data = await readResponse(response);


            if (!response.ok) {

                throw new Error(
                    typeof data.detail === "string"
                        ? data.detail
                        : "Unable to load station statistics."
                );

            }


            if (!Array.isArray(data.items) || data.items.length === 0) {

                tableBody.innerHTML = `

                    <tr>
                        <td colspan="5">
                            No station records available.
                        </td>
                    </tr>

                `;

                return;

            }


            tableBody.innerHTML = data.items.map(station => `

                <tr>

                    <td>
                        ${escapeHTML(station.station_code)}
                    </td>

                    <td>
                        ${escapeHTML(station.station_name)}
                    </td>

                    <td>
                        ${escapeHTML(station.district)}
                    </td>

                    <td>
                        <strong>
                            ${formatNumber(station.total_firs)}
                        </strong>
                    </td>

                    <td>

                        <span class="${station.is_active
                            ? "status-active"
                            : "status-inactive"}">

                            ${station.is_active ? "Active" : "Inactive"}

                        </span>

                    </td>

                </tr>

            `).join("");

        } catch (error) {

            console.error("Station Breakdown Error:", error);

            tableBody.innerHTML = `

                <tr>
                    <td colspan="5">
                        ${escapeHTML(error.message)}
                    </td>
                </tr>

            `;

        }

    }


    // =====================================================
    // LOAD DASHBOARD
    // =====================================================

    async function loadDashboard() {

        hideError();

        if (statsGrid) {

            statsGrid.innerHTML = `

                <div class="loading-card">
                    Loading dashboard...
                </div>

            `;

        }


        try {

            const response = await fetch(
                `${API_BASE_URL}/api/dashboard/stats`,
                {
                    method: "GET",
                    headers: {
                        "Authorization": `${tokenType} ${token}`,
                        "Accept": "application/json"
                    }
                }
            );


            if (response.status === 401) {
                handleUnauthorized();
                return;
            }


            const data = await readResponse(response);


            if (!response.ok) {

                throw new Error(
                    typeof data.detail === "string"
                        ? data.detail
                        : "Unable to load dashboard."
                );

            }


            if (
                data.status !== "success" ||
                !data.user ||
                !data.overview ||
                !data.tasks ||
                !data.case_links
            ) {

                throw new Error(
                    "Invalid dashboard response. Required dashboard data is missing."
                );

            }


            // IDENTIFY USER ROLE

            const role = normalizeRole(data.user.role);

            const config = roleConfig[role];


            if (!config) {

                throw new Error(
                    `Unsupported user role: ${role || "UNKNOWN"}`
                );

            }


            // RENDER USER PROFILE AND THEME

            renderUser(data.user, config);


            // APPLY SIDEBAR PERMISSIONS

            applySidebarPermissions(config);


            // RENDER DASHBOARD STATISTICS

            renderCards(
                data.overview,
                data.tasks,
                data.case_links,
                config
            );


            // RENDER QUICK ACTIONS

            renderActions(config);


            // RENDER RECENT FIR RECORDS

            renderRecentFirs(data.recent_firs);


            // STATION-WISE FIR BREAKDOWN

            configureStationBreakdown(config);

            if (config.showStationBreakdown) {
                await loadStationBreakdown();
            }


            // LAST UPDATED

            const lastUpdatedElement = document.getElementById(
                "lastUpdated"
            );

            if (lastUpdatedElement) {

                const generatedAt = data.generated_at
                    ? new Date(data.generated_at)
                    : new Date();

                setText(
                    "lastUpdated",
                    "Updated: " + generatedAt.toLocaleTimeString("en-IN")
                );

            }

        } catch (error) {

            console.error("Dashboard Error:", error);

            showError(error.message);

            if (statsGrid) {

                statsGrid.innerHTML = `

                    <div class="loading-card">
                        Dashboard data could not be loaded.
                    </div>

                `;

            }

        }

    }


    // =====================================================
    // REFRESH BUTTON
    // =====================================================

    const refreshButton = document.getElementById("refreshButton");

    if (refreshButton) {

        refreshButton.addEventListener(
            "click",
            loadDashboard
        );

    }


    // =====================================================
    // LOGOUT
    // =====================================================

    const logoutButton = document.getElementById("logoutButton");

    if (logoutButton) {

        logoutButton.addEventListener("click", () => {

            sessionStorage.clear();

            window.location.replace("/");

        });

    }


    // =====================================================
    // INITIALIZE DASHBOARD
    // =====================================================

    loadDashboard();

});
