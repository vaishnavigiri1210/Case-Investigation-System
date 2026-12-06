
/* ============================================================
   POLICE CASE SYSTEM - UNIVERSAL ROLE-BASED UI SHELL
   File: frontend/assets/js/app.js

   UI only:
   - Preserves existing APIs and business logic.
   - Preserves existing page content and scripts.
   - Role-based navigation and page access.
   - Universal profile synchronization.
   - Compatible with existing dashboard layouts.
============================================================ */

(() => {
    "use strict";

    // Prevent duplicate initialization.
    if (window.__PCS_UNIVERSAL_SHELL_INITIALIZED) {
        return;
    }

    window.__PCS_UNIVERSAL_SHELL_INITIALIZED = true;

    // ============================================================
    // PAGE CONFIGURATION
    // ============================================================

    const PAGE_CONFIG = {
        "dashboard.html": {
            title: "Dashboard",
            section: "OVERVIEW"
        },

        "fir_management.html": {
            title: "FIR Management",
            section: "INVESTIGATION"
        },

        "person_management.html": {
            title: "Person Management",
            section: "INVESTIGATION"
        },

        "evidence_management.html": {
            title: "Evidence Management",
            section: "INVESTIGATION"
        },

        "case_linking.html": {
            title: "Case Linking & Review",
            section: "INVESTIGATION"
        },

        "graph_analysis.html": {
            title: "Graph Analysis",
            section: "INVESTIGATION"
        },
        "math_intelligence.html": {
    title: "Mathematical & Intelligence Lab",
    section: "MATHEMATICS"
},

        "coordination.html": {
            title: "Task Coordination",
            section: "INVESTIGATION"
        },

        "legal_management.html": {
            title: "Legal Management",
            section: "CASE SUPPORT"
        },

        "court_tracking.html": {
            title: "Court Tracking",
            section: "CASE SUPPORT"
        },

        "crime_patterns.html": {
            title: "Crime Pattern Analysis",
            section: "INTELLIGENCE"
        },

"advanced_mathematics.html": {
    title: "Discrete Mathematics Engine",
    section: "MATHEMATICS"
},

"investigation_chain_builder.html": {
    title: "Investigation Chain Builder",
    section: "INVESTIGATION INTELLIGENCE"
},

"investigation_timeline.html": {
    title: "Investigation Timeline",
    section: "INVESTIGATION INTELLIGENCE"
},
        "intelligence_dashboard.html": {
            title: "Intelligence Dashboard",
            section: "INTELLIGENCE"
        },

        "cross_station_coordination.html": {
            title: "Cross-Station Coordination",
            section: "INTELLIGENCE"
        },

        "station_management.html": {
            title: "Police Station Management",
            section: "ADMINISTRATION"
        },

        "officer_management.html": {
            title: "Officer Management",
            section: "ADMINISTRATION"
        },

        "account_management.html": {
            title: "Account Management",
            section: "ADMINISTRATION"
        },

        "personnel_directory.html": {
            title: "Personnel Directory",
            section: "ADMINISTRATION"
        },

        "audit_monitoring.html": {
            title: "Audit & Security Monitoring",
            section: "ADMINISTRATION"
        },

        "notification_center.html": {
            title: "Notification Center",
            section: "MY WORK"
        },

        "profile.html": {
            title: "My Profile",
            section: "MY ACCOUNT"
        }
    };


    // ============================================================
    // ROLE MENUS
    // ============================================================

    const MENUS = {

        ADMIN: [
            {
                section: "OVERVIEW",
                items: [
                    ["Dashboard", "dashboard.html", "▦"],
                    ["FIR Management (View)", "fir_management.html", "▤"],

                    ["Graph Analysis", "graph_analysis.html", "⌘"],
                    ["Mathematical & Intelligence Lab", "math_intelligence.html", "∑"]
                ]
            },
               
            {
                section: "CASE SUPPORT",
                items: [
                    ["Legal Management", "legal_management.html", "§"]
                ]
            },

            {
                section: "INTELLIGENCE",
                items: [
                    ["Crime Pattern Analysis", "crime_patterns.html", "◉"],
//                    ["Investigation Chain Builder", "investigation_chain_builder.html", "⌘"],

// ["Investigation Timeline", "investigation_timeline.html", "◷"],
                    ["Intelligent Dashboard", "intelligence_dashboard.html", "▥"]
                ]
            },

            {
                section: "ADMINISTRATION",
                items: [
                    ["Police Stations", "station_management.html", "⌂"],
                    ["Officer Management", "officer_management.html", "♟"]
                ]
            },

            {
                section: "MY WORK",
                items: [
                    ["Notification Center", "notification_center.html", "♢"],
                    ["Profile", "profile.html", "◉"]
                ]
            }
        ],


        STATION_OFFICER: [
            {
                section: "OVERVIEW",
                items: [
                    ["Dashboard", "dashboard.html", "▦"],
                    ["FIR Management (View)", "fir_management.html", "▤"]
                ]
            },

            {
                section: "INVESTIGATION",
                items: [
                    ["Task Coordination", "coordination.html", "☷"],
                    ["Person Management", "person_management.html", "♙"],
                    ["Evidence Management", "evidence_management.html", "▣"],
                    ["Graph Analysis", "graph_analysis.html", "⌘"]
                    
                ]
            },

            {
                section: "CASE SUPPORT",
                items: [
                    ["Legal Management", "legal_management.html", "§"],
                    ["Court Tracking", "court_tracking.html", "⚖"]
                ]
            },

            {
                section: "INTELLIGENCE",
                items: [
                    ["Cross-Station Coordination", "cross_station_coordination.html", "⌁"],
                    ["Crime Pattern Analysis", "crime_patterns.html", "◉"],
                    ["Mathematical & Intelligence Lab", "math_intelligence.html", "∑"],
                   ["Investigation Chain Builder", "investigation_chain_builder.html", "⌘"],

["Investigation Timeline", "investigation_timeline.html", "◷"],
                    ["Intelligent Dashboard", "intelligence_dashboard.html", "▥"]
                ]
            },

            {
                section: "STATION MANAGEMENT",
                items: [
                    ["Officer Management", "officer_management.html", "♟"]
                ]
            },

            {
                section: "MY WORK",
                items: [
                    ["Notification Center", "notification_center.html", "♢"],
                    ["Profile", "profile.html", "◉"]
                ]
            }
        ],


        INVESTIGATOR: [
            {
                section: "OVERVIEW",
                items: [
                    ["Dashboard", "dashboard.html", "▦"],
                    ["FIR Management", "fir_management.html", "▤"]
                ]
            },

            {
                section: "INVESTIGATION",
                items: [
                    ["Task Coordination", "coordination.html", "☷"],
                    ["Person Management", "person_management.html", "♙"],
                    ["Evidence Management", "evidence_management.html", "▣"],
                    ["Graph Analysis", "graph_analysis.html", "⌘"]
                    
                ]
            },

            {
                section: "CASE SUPPORT",
                items: [
                    ["Legal Management", "legal_management.html", "§"],
                    ["Court Tracking", "court_tracking.html", "⚖"]
                ]
            },

            {
                section: "INTELLIGENCE",
                items: [
                    ["Cross-Station Coordination", "cross_station_coordination.html", "⌁"],
                    ["Crime Pattern Analysis", "crime_patterns.html", "◉"],
                    ["Mathematical & Intelligence Lab", "math_intelligence.html", "∑"],
                    // FIX:
                    // Correct filename used by all roles.
                   ["Investigation Chain Builder", "investigation_chain_builder.html", "⌘"],

["Investigation Timeline", "investigation_timeline.html", "◷"],

                    ["Intelligent Dashboard", "intelligence_dashboard.html", "▥"]
                ]
            },

            {
                section: "MY WORK",
                items: [
                    ["Notification Center", "notification_center.html", "♢"],
                    ["Profile", "profile.html", "◉"]
                ]
            }
        ]
    };


    // ============================================================
    // PAGE ACCESS
    // ============================================================

    
const PAGE_ACCESS = {

    ADMIN: [
        "dashboard.html",
        "fir_management.html",
        "graph_analysis.html",
        "math_intelligence.html",

        // Mathematical & Intelligence Lab modules
        "crime_information.html",
        "explainable_intelligence.html",
        "sequential_patterns.html",
        "optimization_allocation.html",
        "investigation_process.html",
        "monte_carlo_simulation.html",
        "mcda.html",

        "legal_management.html",
        "crime_patterns.html",
        "intelligence_dashboard.html",
        "station_management.html",
        "officer_management.html",
        "notification_center.html",
        "investigation_chain_builder.html",
        "investigation_timeline.html",
        "profile.html"
    ],

    STATION_OFFICER: [
        "dashboard.html",
        "fir_management.html",
        "person_management.html",
        "evidence_management.html",
        "graph_analysis.html",
        "math_intelligence.html",

        // Mathematical & Intelligence Lab modules
        "crime_information.html",
        "explainable_intelligence.html",
        "sequential_patterns.html",
        "optimization_allocation.html",
        "investigation_process.html",
        "monte_carlo_simulation.html",
        "mcda.html",

        "legal_management.html",
        "court_tracking.html",
        "cross_station_coordination.html",
        "officer_management.html",
        "crime_patterns.html",
        "investigation_chain_builder.html",
        "investigation_timeline.html",
        "intelligence_dashboard.html",
        "notification_center.html",
        "profile.html"
    ],

    INVESTIGATOR: [
        "dashboard.html",
        "fir_management.html",
        "person_management.html",
        "evidence_management.html",
        "graph_analysis.html",
        "math_intelligence.html",

        // Mathematical & Intelligence Lab modules
        "crime_information.html",
        "explainable_intelligence.html",
        "sequential_patterns.html",
        "optimization_allocation.html",
        "investigation_process.html",
        "monte_carlo_simulation.html",
        "mcda.html",

        "legal_management.html",
        "court_tracking.html",
        "cross_station_coordination.html",
        "crime_patterns.html",
        "investigation_chain_builder.html",
        "investigation_timeline.html",
        "intelligence_dashboard.html",
        "notification_center.html",
        "profile.html"
    ]
};



    // ============================================================
    // USER INFORMATION
    // ============================================================

    function readUser() {

        try {

            return JSON.parse(
                sessionStorage.getItem("current_user") || "null"
            );

        } catch (_) {

            return null;

        }
    }


    function safeText(value, fallback = "") {

        return typeof value === "string" && value.trim()
            ? value.trim()
            : fallback;
    }


    function escapeHTML(value) {

        return String(value ?? "").replace(/[&<>"']/g, character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[character]);

    }
    function normalizeRole(role) {

    const normalized = String(role || "").toUpperCase();

    if (normalized === "CHIEF_OFFICER") {
        return "STATION_OFFICER";
    }

    return normalized;
}

    function getRoleLabel(role) {

        return ({
            ADMIN: "Administrator",
            STATION_OFFICER: "Chief Officer",
            INVESTIGATOR: "Investigator"
        })[role] || "Authorized User";

    }


    function getPageName() {

        return window.location.pathname.split("/").pop()
            || "dashboard.html";

    }


    function getAllowedPages(role) {

        return new Set(PAGE_ACCESS[role] || []);

    }


    // ============================================================
    // LOGOUT COMPATIBILITY
    // ============================================================

    let earlyLogoutControls = null;


    function prepareEarlyLogoutControls() {

        if (
            getPageName() === "login.html" ||
            earlyLogoutControls
        ) {
            return;
        }

        const token = sessionStorage.getItem("access_token");
        const user = readUser();

        if (!token || !user || !user.role) {
            return;
        }

        const holder = document.createElement("div");

        holder.id = "pcsEarlyLogoutControls";

        holder.style.cssText =
            "position:absolute;width:1px;height:1px;" +
            "overflow:hidden;opacity:0;pointer-events:none;";

        holder.innerHTML = `
            <button type="button" id="logoutButton">
                Logout
            </button>

            <a href="#" id="logoutBtn">
                Logout
            </a>
        `;

        document.body.appendChild(holder);

        earlyLogoutControls = {
            holder: holder,
            button: holder.querySelector("#logoutButton"),
            alias: holder.querySelector("#logoutBtn")
        };

        earlyLogoutControls.button.addEventListener(
            "click",
            performLogout
        );

    }


    function performLogout(event) {

        if (event) {
            event.preventDefault();
        }

        sessionStorage.clear();

        window.location.replace("/");

    }


    // ============================================================
    // REMOVE OLD NAVIGATION
    // ============================================================

    function removeOldNavigation() {

        document.querySelectorAll(
            ".dashboard-sidebar, aside.sidebar"
        ).forEach(element => element.remove());


        document.querySelectorAll("header.topbar").forEach(header => {

            if (header.querySelector("nav")) {
                header.remove();
            }

        });


        document.querySelectorAll(
            ".dashboard-footer, footer.footer"
        ).forEach(element => element.remove());


        document.querySelectorAll("#logoutButton").forEach(element => {

            if (
                !earlyLogoutControls ||
                element !== earlyLogoutControls.button
            ) {
                element.remove();
            }

        });


        document.querySelectorAll("#logoutBtn").forEach(element => {

            if (
                !earlyLogoutControls ||
                element !== earlyLogoutControls.alias
            ) {
                element.remove();
            }

        });

    }


    // ============================================================
    // ROLE-BASED MENU FILTERING
    // ============================================================

    function getFilteredMenu(role) {

        const allowed = getAllowedPages(role);
        const originalMenu = MENUS[role] || [];

        const filteredMenu = originalMenu
            .map(group => ({

                section: group.section,

                items: group.items.filter(item =>
                    allowed.has(item[1])
                )

            }))
            .filter(group => group.items.length > 0);


        // Profile remains available to every authorized role.

        if (allowed.has("profile.html")) {

            let myWork = filteredMenu.find(
                group => group.section === "MY WORK"
            );

            if (!myWork) {

                myWork = {
                    section: "MY WORK",
                    items: []
                };

                filteredMenu.push(myWork);

            }


            const profileExists = myWork.items.some(
                item => item[1] === "profile.html"
            );


            if (!profileExists) {

                myWork.items.push([
                    "Profile",
                    "profile.html",
                    "◉"
                ]);

            }

        }

        return filteredMenu;

    }


    // ============================================================
    // CREATE UNIVERSAL SIDEBAR
    // ============================================================

    function createSidebar(user, role, currentPage) {

        const sidebar = document.createElement("aside");

        sidebar.className = "pcs-sidebar";

        sidebar.setAttribute(
            "aria-label",
            "Main navigation"
        );


        const name = safeText(
            user.full_name,
            "Police User"
        );


        const station = safeText(
            user.station_name,
            role === "ADMIN"
                ? "District Administration"
                : "Police Case System"
        );


        const menu = getFilteredMenu(role);


        const menuHTML = menu.map(group => {

            const links = group.items.map(
                ([label, file, icon]) => {

                    const active = file === currentPage
                        ? " is-active"
                        : "";

                    return `
                        <a
                            class="pcs-nav-link${active}"
                           href="/pages/${file}"
                            ${file === currentPage
                                ? 'aria-current="page"'
                                : ""}
                        >

                            <span class="pcs-nav-icon">
                                ${escapeHTML(icon)}
                            </span>

                            <span class="pcs-nav-label">
                                ${escapeHTML(label)}
                            </span>

                            <span class="pcs-nav-arrow">
                                ›
                            </span>

                        </a>
                    `;

                }
            ).join("");


            return `
                <section class="pcs-nav-group">

                    <div class="pcs-nav-heading">
                        ${escapeHTML(group.section)}
                    </div>

                    ${links}

                </section>
            `;

        }).join("");


        sidebar.innerHTML = `

            <div class="pcs-brand">

                <div class="pcs-brand-mark">
                    PC
                </div>

                <div class="pcs-brand-copy">

                    <strong>
                        POLICE CASE
                    </strong>

                    <span>
                        INVESTIGATION SYSTEM
                    </span>

                </div>

            </div>


            <div class="pcs-user-card">

                <img
                    class="pcs-avatar"
                    id="sidebarAvatar"
                    src="/assets/images/default-avatar.svg"
                    alt="Profile photo"
                    onerror="
                        this.onerror=null;
                        this.src='/assets/images/default-avatar.svg';
                    "
                >

                <div class="pcs-user-meta">

                    <strong id="sidebarName">
                        ${escapeHTML(name)}
                    </strong>

                    <span id="sidebarRole">
                        ${escapeHTML(getRoleLabel(role))}
                    </span>

                    <small>
                        ${escapeHTML(station)}
                    </small>

                </div>

            </div>


            <nav class="pcs-sidebar-nav">

                ${menuHTML}

            </nav>


            <div class="pcs-sidebar-bottom">

                <div class="pcs-secure-note">

                    <span class="pcs-secure-dot"></span>

                    <span>
                        Secure access enabled
                    </span>

                </div>

            </div>

        `;


        // Preserve existing logout controls.

        if (earlyLogoutControls) {

            const button = earlyLogoutControls.button;
            const alias = earlyLogoutControls.alias;

            button.className = "pcs-logout-button";

            button.innerHTML = `
                <span>↪</span>
                Sign out
            `;

            alias.className = "pcs-hidden-logout";

            alias.setAttribute("tabindex", "-1");

            alias.setAttribute("aria-hidden", "true");


            sidebar.querySelector(
                ".pcs-sidebar-bottom"
            ).append(button, alias);


            earlyLogoutControls.holder.remove();


            // Keep original logout alias behavior.
            button.addEventListener("click", performLogout);

            alias.addEventListener("click", performLogout);

        }


        return sidebar;

    }


    // ============================================================
    // CREATE UNIVERSAL TOPBAR
    // ============================================================

    function createTopbar(user, role, pageName) {

        const page = PAGE_CONFIG[pageName] || {

            title:
                document.title.split("|")[0].trim()
                || "Police Case System",

            section: "WORKSPACE"

        };


        const header = document.createElement("header");

        header.className = "pcs-topbar";


        header.innerHTML = `

            <div class="pcs-topbar-left">

                <button
                    type="button"
                    class="pcs-menu-toggle"
                    id="pcsMenuToggle"
                    aria-label="Toggle navigation"
                    aria-expanded="false"
                >
                    ☰
                </button>


                <div>

                    <div class="pcs-breadcrumb">

                        POLICE CASE SYSTEM

                        <span>/</span>

                        ${escapeHTML(page.section)}

                    </div>


                    <h1>
                        ${escapeHTML(page.title)}
                    </h1>

                </div>

            </div>


            <div class="pcs-topbar-user">

                <span class="pcs-online-dot"></span>

                <div>

                    <strong>
                        ${escapeHTML(
                            safeText(user.full_name, "Police User")
                        )}
                    </strong>

                    <small>
                        ${escapeHTML(getRoleLabel(role))}
                    </small>

                </div>


                <span class="pcs-role-pill">
                    ${escapeHTML(role.replaceAll("_", " "))}
                </span>

            </div>

        `;


        return header;

    }


    // ============================================================
    // CREATE UNIVERSAL FOOTER
    // ============================================================

    function createFooter() {

        const footer = document.createElement("footer");

        footer.className = "pcs-footer";


        footer.innerHTML = `

            <span>

                © ${new Date().getFullYear()}

                Police Case Investigation System

            </span>


            <span class="pcs-footer-right">

                Authorized access only

                <i></i>

                <span id="lastUpdated">
                    UI ready
                </span>

            </span>

        `;


        return footer;

    }


    // ============================================================
    // UNIVERSAL PROFILE SYNCHRONIZATION
    // ============================================================

    async function loadUniversalProfile() {

        const token = sessionStorage.getItem("access_token");

        if (!token) {
            return;
        }


        const tokenType =
            sessionStorage.getItem("token_type") || "bearer";


        const headers = {

            Authorization: `${tokenType} ${token}`

        };


        const avatar = document.getElementById(
            "sidebarAvatar"
        );


        if (avatar) {

            avatar.src = "/assets/images/default-avatar.svg";

        }


        try {

            // ----------------------------------------------------
            // FETCH CURRENT USER PROFILE
            // ----------------------------------------------------

            const profileResponse = await fetch(
                "/api/profile/me",
                {
                    method: "GET",
                    headers: headers,
                    cache: "no-store"
                }
            );


            if (!profileResponse.ok) {

                if (profileResponse.status === 401) {

                    sessionStorage.clear();

                    window.location.replace("/");

                }

                return;

            }


            const profile = await profileResponse.json();


            const name = document.getElementById(
                "sidebarName"
            );

            const roleElement = document.getElementById(
                "sidebarRole"
            );

            const station = document.querySelector(
                ".pcs-user-meta small"
            );


            if (name) {

                name.textContent =
                    profile.full_name || "Police User";

            }


            const profileRole = normalizeRole(
    profile.role || readUser()?.role || ""
);


            if (roleElement) {

                roleElement.textContent =
                    getRoleLabel(profileRole);

            }


            if (station) {

                station.textContent =
                    profile.station_name ||
                    (
                        profileRole === "ADMIN"
                            ? "District Administration"
                            : "Police Case System"
                    );

            }


            // ----------------------------------------------------
            // SYNCHRONIZE SESSION USER
            // ----------------------------------------------------

            try {

                const saved = JSON.parse(
                    sessionStorage.getItem("current_user") || "{}"
                );


                sessionStorage.setItem(
                    "current_user",

                    JSON.stringify({

                        ...saved,

                        ...profile

                    })
                );

            } catch (_) {}


            // ----------------------------------------------------
            // FETCH PROFILE PHOTO
            // ----------------------------------------------------

            const photoResponse = await fetch(
                "/api/profile/me/photo",
                {
                    method: "GET",
                    headers: headers,
                    cache: "no-store"
                }
            );


            if (!photoResponse.ok) {
                return;
            }


            const blob = await photoResponse.blob();


            if (
                !blob.size ||
                !blob.type.startsWith("image/")
            ) {
                return;
            }


            const currentAvatar = document.getElementById(
                "sidebarAvatar"
            );


            if (!currentAvatar) {
                return;
            }


            const imageUrl = URL.createObjectURL(blob);


            if (window.__pcsSidebarPhotoUrl) {

                URL.revokeObjectURL(
                    window.__pcsSidebarPhotoUrl
                );

            }


            window.__pcsSidebarPhotoUrl = imageUrl;

            currentAvatar.src = imageUrl;

            currentAvatar.alt = "Profile photo";


        } catch (error) {

            console.warn(
                "Universal profile synchronization failed:",
                error
            );

        }

    }


    // ============================================================
    // ROLE-BASED PAGE ACCESS
    // ============================================================

    function applyRolePageRules(role, pageName) {

        const allowed = getAllowedPages(role);


        if (!allowed.has(pageName)) {

           window.location.replace(
    "/dashboard.html"
);

            return false;

        }


        // Admin and Station Officer can view FIRs,
        // but cannot register or edit them through this UI rule.

        if (
            pageName === "fir_management.html" &&
            role !== "INVESTIGATOR"
        ) {

            document.body.classList.add(
                "pcs-fir-readonly"
            );

        }


        // Filter unauthorized dashboard quick actions.

        document.querySelectorAll(
    "#quickActions a[href^='/pages/']"
).forEach(link => {

            const target = link
                .getAttribute("href")
                .split("/")
                .pop();


            if (!allowed.has(target)) {

                link.remove();

            }

        });


        return true;

    }


    // ============================================================
    // PRESERVE PAGE CONTENT AND ORIGINAL LAYOUT
    // ============================================================

    function collectOriginalContent(content) {

        const originalNodes = Array.from(
            document.body.childNodes
        );


        const trailingScripts = [];


        originalNodes.forEach(node => {

            if (
                node.nodeType === Node.ELEMENT_NODE &&
                node.tagName === "SCRIPT"
            ) {

                trailingScripts.push(node);

                return;

            }


            // Ignore old universal shell if present.
            if (
                node.nodeType === Node.ELEMENT_NODE &&
                (
                    node.classList.contains("pcs-shell") ||
                    node.id === "pcsEarlyLogoutControls"
                )
            ) {

                return;

            }


            content.appendChild(node);

        });


        /*
         * Compatibility:
         *
         * Older pages may use:
         *
         * .dashboard-layout
         *   .dashboard-sidebar
         *   .dashboard-main
         *
         * The old sidebar is removed separately.
         * Flatten the wrapper so old flex/grid styling
         * does not interfere with the new universal shell.
         *
         * Existing inner content and IDs are preserved.
         */

        content.querySelectorAll(
            ".dashboard-layout"
        ).forEach(layout => {

            if (!content.contains(layout)) {
                return;
            }


            const fragment = document.createDocumentFragment();


            while (layout.firstChild) {

                const child = layout.firstChild;


                if (
                    child.nodeType === Node.ELEMENT_NODE &&
                    child.matches(".dashboard-sidebar")
                ) {

                    child.remove();

                    continue;

                }


                if (
                    child.nodeType === Node.ELEMENT_NODE &&
                    child.matches(".dashboard-main")
                ) {

                    while (child.firstChild) {

                        fragment.appendChild(
                            child.firstChild
                        );

                    }

                    child.remove();

                    continue;

                }


                fragment.appendChild(child);

            }


            layout.replaceWith(fragment);

        });


        return trailingScripts;

    }


    // ============================================================
    // INITIALIZE UNIVERSAL LAYOUT
    // ============================================================

    function initializeShell() {

        if (
            document.body.classList.contains("login-page") ||
            getPageName() === "login.html"
        ) {

            return;

        }


        // Prevent repeated DOM wrapping.
        if (document.querySelector(".pcs-shell")) {

            return;

        }


        const token = sessionStorage.getItem(
            "access_token"
        );

        const user = readUser();


        if (!token || !user || !user.role) {

            return;

        }


        const role = normalizeRole(user.role);


        const pageName = getPageName();


        if (!applyRolePageRules(role, pageName)) {

            return;

        }


        const theme = role === "STATION_OFFICER"
            ? "chief"
            : role.toLowerCase();


        document.body.classList.add(
            "pcs-ui",
            `theme-${theme}`
        );


        // Remove old navigation before creating new shell.
        removeOldNavigation();


        // --------------------------------------------------------
        // CREATE SHELL
        // --------------------------------------------------------

        const shell = document.createElement("div");

        shell.className = "pcs-shell";


        const workspace = document.createElement("div");

        workspace.className = "pcs-workspace";


        const content = document.createElement("div");

        content.className = "pcs-content";

        content.id = "pcsContent";


        // Preserve original page nodes and scripts.
        const trailingScripts = collectOriginalContent(
            content
        );


        // --------------------------------------------------------
        // BUILD WORKSPACE
        // --------------------------------------------------------

        workspace.appendChild(
            createTopbar(user, role, pageName)
        );


        workspace.appendChild(content);


        workspace.appendChild(
            createFooter()
        );


        // --------------------------------------------------------
        // BUILD SIDEBAR
        // --------------------------------------------------------

        shell.appendChild(
            createSidebar(user, role, pageName)
        );


        shell.appendChild(workspace);


        document.body.appendChild(shell);


        // --------------------------------------------------------
        // LOAD PROFILE AFTER SIDEBAR EXISTS
        // --------------------------------------------------------

        loadUniversalProfile();


        // --------------------------------------------------------
        // RESTORE ORIGINAL PAGE SCRIPTS
        // --------------------------------------------------------

        trailingScripts.forEach(script => {

            document.body.appendChild(script);

        });


        // --------------------------------------------------------
        // MOBILE SIDEBAR TOGGLE
        // --------------------------------------------------------

        const toggle = document.getElementById(
            "pcsMenuToggle"
        );


        if (toggle) {

            toggle.addEventListener("click", () => {

                const open = document.body.classList.toggle(
                    "pcs-sidebar-open"
                );


                toggle.setAttribute(
                    "aria-expanded",
                    String(open)
                );

            });

        }


        // --------------------------------------------------------
        // CLOSE SIDEBAR ON ESCAPE
        // --------------------------------------------------------

        document.addEventListener("keydown", event => {

            if (event.key === "Escape") {

                document.body.classList.remove(
                    "pcs-sidebar-open"
                );


                if (toggle) {

                    toggle.setAttribute(
                        "aria-expanded",
                        "false"
                    );

                }

            }

        });


        // --------------------------------------------------------
        // CLOSE SIDEBAR AFTER MOBILE NAVIGATION
        // --------------------------------------------------------

        document.querySelectorAll(
            ".pcs-nav-link"
        ).forEach(link => {

            link.addEventListener("click", () => {

                document.body.classList.remove(
                    "pcs-sidebar-open"
                );


                if (toggle) {

                    toggle.setAttribute(
                        "aria-expanded",
                        "false"
                    );

                }

            });

        });


        // --------------------------------------------------------
        // UPDATE FOOTER STATUS
        // --------------------------------------------------------

        const lastUpdated = document.getElementById(
            "lastUpdated"
        );


        if (lastUpdated) {

            lastUpdated.textContent = "System ready";

        }

    }


    // ============================================================
    // START
    // ============================================================

    prepareEarlyLogoutControls();


    if (document.readyState === "loading") {

        document.addEventListener(
            "DOMContentLoaded",
            initializeShell,
            { once: true }
        );

    } else {

        initializeShell();

    }

})();

