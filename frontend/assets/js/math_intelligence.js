(() => {
    "use strict";

    // =====================================================
    // CONFIGURATION
    // =====================================================

    const API_URL = "/api/math-intelligence/overview";

    const elements = {
        firs: document.getElementById("totalFirs"),
        links: document.getElementById("totalLinks"),
        tasks: document.getElementById("totalTasks"),
        events: document.getElementById("totalEvents"),
        status: document.getElementById("apiStatus"),
        refresh: document.getElementById("refreshOverview")
    };

    let isLoading = false;
    let initialized = false;

    // =====================================================
    // AUTHENTICATION
    // Compatible with existing app.js / auth.js
    // =====================================================

    function getAuthHeaders() {

        const token =
            sessionStorage.getItem("access_token") ||
            sessionStorage.getItem("token");

        const tokenType =
            sessionStorage.getItem("token_type") || "Bearer";

        if (!token) {
            throw new Error(
                "Authentication token not found. Please log in again."
            );
        }

        return {
            "Authorization": `${tokenType} ${token}`,
            "Accept": "application/json"
        };
    }

    // =====================================================
    // GENERAL HELPERS
    // =====================================================

    function isObject(value) {
        return (
            value !== null &&
            typeof value === "object" &&
            !Array.isArray(value)
        );
    }

    function setMetric(element, value) {

        if (!element) return;

        if (
            value === null ||
            value === undefined ||
            value === ""
        ) {
            element.textContent = "—";
            return;
        }

        const number = Number(value);

        if (!Number.isFinite(number) || number < 0) {
            element.textContent = "—";
            return;
        }

        element.textContent = number.toLocaleString("en-IN");
    }

    function setStatus(message, type = "info") {

        if (!elements.status) return;

        elements.status.textContent = message;

        elements.status.classList.remove(
            "error",
            "success"
        );

        if (type === "error") {
            elements.status.classList.add("error");
        }

        if (type === "success") {
            elements.status.classList.add("success");
        }
    }

    function getErrorMessage(payload, fallback) {

        if (!isObject(payload)) {
            return fallback;
        }

        const detail = payload.detail || payload.message;

        if (typeof detail === "string") {
            return detail;
        }

        if (detail !== undefined) {
            try {
                return JSON.stringify(detail);
            } catch {
                return fallback;
            }
        }

        return fallback;
    }

    // =====================================================
    // BACKEND RESPONSE VALIDATION
    //
    // Expected response:
    //
    // {
    //   "success": true,
    //   "module": "...",
    //   "data": {
    //      "scope": "...",
    //      "total_firs": 0,
    //      "total_tasks": 0,
    //      "total_case_links": 0,
    //      "total_investigation_events": 0,
    //      "permissions": {},
    //      "modules": []
    //   }
    // }
    // =====================================================

    function extractOverview(payload) {

        if (!isObject(payload)) {
            throw new Error(
                "Invalid response received from the analysis service."
            );
        }

        if (payload.success !== true) {
            throw new Error(
                getErrorMessage(
                    payload,
                    "Analysis service returned an unsuccessful response."
                )
            );
        }

        if (!isObject(payload.data)) {
            throw new Error(
                "Overview data is missing from the API response."
            );
        }

        const data = payload.data;

        const metricNames = {
            firs: "total_firs",
            links: "total_case_links",
            tasks: "total_tasks",
            events: "total_investigation_events"
        };

        const metrics = {
            firs: data.total_firs,
            links: data.total_case_links,
            tasks: data.total_tasks,
            events: data.total_investigation_events
        };

        for (const [key, value] of Object.entries(metrics)) {

            const number = Number(value);

            if (
                value === null ||
                value === undefined ||
                value === "" ||
                !Number.isFinite(number) ||
                number < 0
            ) {
                throw new Error(
                    `Invalid or missing API metric: ${metricNames[key]}`
                );
            }

            metrics[key] = number;
        }

        return {
            metrics: metrics,

            scope: data.scope || "unknown",

            permissions: isObject(data.permissions)
                ? data.permissions
                : {},

            modules: Array.isArray(data.modules)
                ? data.modules
                : []
        };
    }

    // =====================================================
    // RENDER OVERVIEW
    // =====================================================

    function renderOverview(metrics) {

        setMetric(elements.firs, metrics.firs);
        setMetric(elements.links, metrics.links);
        setMetric(elements.tasks, metrics.tasks);
        setMetric(elements.events, metrics.events);
    }

    // =====================================================
    // CLEAR OVERVIEW
    // =====================================================

    function clearOverview() {

        setMetric(elements.firs, null);
        setMetric(elements.links, null);
        setMetric(elements.tasks, null);
        setMetric(elements.events, null);
    }

    // =====================================================
    // REFRESH BUTTON STATE
    // =====================================================

    function setRefreshLoading(loading) {

        if (!elements.refresh) return;

        elements.refresh.disabled = loading;

        if (loading) {

            elements.refresh.innerHTML =
                '<i class="bi bi-arrow-repeat"></i> Loading...';

        } else {

            elements.refresh.innerHTML =
                '<i class="bi bi-arrow-clockwise"></i> Refresh Data';
        }
    }

    // =====================================================
    // API REQUEST
    // =====================================================

    async function loadOverview() {

        if (isLoading) return;

        isLoading = true;

        setRefreshLoading(true);

        setStatus(
            "Loading mathematical intelligence overview..."
        );

        try {

            const response = await fetch(API_URL, {
                method: "GET",

                headers: getAuthHeaders(),

                cache: "no-store",

                credentials: "same-origin"
            });

            // ---------------------------------------------
            // AUTHENTICATION ERROR
            // ---------------------------------------------

            if (response.status === 401) {
                throw new Error(
                    "Your session has expired. Please log in again."
                );
            }

            // ---------------------------------------------
            // PERMISSION ERROR
            // ---------------------------------------------

            if (response.status === 403) {
                throw new Error(
                    "Access denied. Your account does not have permission to access the Mathematical Intelligence Lab."
                );
            }

            // ---------------------------------------------
            // RESPONSE CONTENT TYPE
            // ---------------------------------------------

            const contentType =
                response.headers.get("content-type") || "";

            if (!contentType.toLowerCase().includes("application/json")) {

                const responseText = await response.text();

                throw new Error(
                    responseText
                        ? `Unexpected server response: ${responseText.slice(0, 200)}`
                        : `Invalid server response (HTTP ${response.status}).`
                );
            }

            // ---------------------------------------------
            // READ JSON
            // ---------------------------------------------

            let payload;

            try {
                payload = await response.json();
            } catch {
                throw new Error(
                    "The analysis service returned invalid JSON."
                );
            }

            // ---------------------------------------------
            // HTTP ERROR
            // ---------------------------------------------

            if (!response.ok) {

                throw new Error(
                    getErrorMessage(
                        payload,
                        `Unable to load overview (HTTP ${response.status}).`
                    )
                );
            }

            // ---------------------------------------------
            // VALIDATE RESPONSE
            // ---------------------------------------------

            const overview = extractOverview(payload);

            // ---------------------------------------------
            // UPDATE METRICS
            // ---------------------------------------------

            renderOverview(overview.metrics);

            // ---------------------------------------------
            // SUCCESS STATUS
            // ---------------------------------------------

            const scopeLabel = String(overview.scope)
                .replace(/_/g, " ");

            setStatus(
                `Live data loaded successfully. Access scope: ${scopeLabel}. All 4 metrics available.`,
                "success"
            );

            // ---------------------------------------------
            // CONSOLE INFORMATION
            // ---------------------------------------------

            console.info(
                "Mathematical Intelligence Overview Loaded:",
                {
                    scope: overview.scope,
                    metrics: overview.metrics,
                    permissions: overview.permissions,
                    modules: overview.modules
                }
            );

        } catch (error) {

            console.error(
                "Mathematical Intelligence Overview Error:",
                error
            );

            clearOverview();

            setStatus(
                error.message ||
                "Unable to connect to the mathematical intelligence service.",
                "error"
            );

        } finally {

            isLoading = false;

            setRefreshLoading(false);
        }
    }

    // =====================================================
    // INITIALIZATION
    // =====================================================

    function initialize() {

        if (initialized) return;

        initialized = true;

        // Refresh button

        if (elements.refresh) {

            elements.refresh.addEventListener(
                "click",
                loadOverview
            );
        }

        // Initial API request

        loadOverview();
    }

    // =====================================================
    // DOM READY
    // =====================================================

    if (document.readyState === "loading") {

        document.addEventListener(
            "DOMContentLoaded",
            initialize,
            { once: true }
        );

    } else {

        initialize();
    }

})();