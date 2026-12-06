
(() => {
    "use strict";

    // =====================================================
    // CONFIGURATION
    // =====================================================

    const API_URL = "/api/math-intelligence/crime-information";

    const elements = {
        status: document.getElementById("analysisStatus"),
        refresh: document.getElementById("refreshAnalysis"),
        back: document.getElementById("backToLab"),

        analysedFirs: document.getElementById("analysedFirs"),
        featureCount: document.getElementById("featureCount"),

        highestInformationGain:
            document.getElementById("highestInformationGain"),

        highestInformationGainFeature:
            document.getElementById("highestInformationGainFeature"),

        highestMutualInformation:
            document.getElementById("highestMutualInformation"),

        highestMutualInformationFeature:
            document.getElementById("highestMutualInformationFeature"),

        averageEntropy: document.getElementById("averageEntropy"),
        averageInformationGain:
            document.getElementById("averageInformationGain"),

        averageMutualInformation:
            document.getElementById("averageMutualInformation"),

        target: document.getElementById("analysisTarget"),
        method: document.getElementById("analysisMethod"),
        resultStatus: document.getElementById("analysisResultStatus"),
        message: document.getElementById("analysisMessage"),

        featureTable: document.getElementById("featureTableBody"),

        gainCanvas: document.getElementById("informationGainChart"),
        entropyCanvas: document.getElementById("entropyChart"),

        gainEmpty: document.getElementById("featureChartEmpty"),
        entropyEmpty: document.getElementById("entropyChartEmpty")
    };

    let isLoading = false;
    let initialized = false;

    let gainChart = null;
    let entropyChart = null;

    // =====================================================
    // AUTHENTICATION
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
    // HELPERS
    // =====================================================

    function isObject(value) {
        return (
            value !== null &&
            typeof value === "object" &&
            !Array.isArray(value)
        );
    }

    function isValidNumber(value) {
        return (
            value !== null &&
            value !== undefined &&
            value !== "" &&
            Number.isFinite(Number(value))
        );
    }

    function numericValue(value) {
        return isValidNumber(value) ? Number(value) : null;
    }

    function formatNumber(value, digits = 4) {

        const number = numericValue(value);

        if (number === null) {
            return "—";
        }

        return number.toLocaleString("en-IN", {
            minimumFractionDigits: 0,
            maximumFractionDigits: digits
        });
    }

    function formatInteger(value) {

        const number = numericValue(value);

        if (number === null) {
            return "—";
        }

        return number.toLocaleString("en-IN", {
            maximumFractionDigits: 0
        });
    }

    function setText(element, value) {

        if (!element) return;

        if (
            value === null ||
            value === undefined ||
            value === ""
        ) {
            element.textContent = "—";
            return;
        }

        element.textContent = String(value);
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

    function escapeHTML(value) {

        return String(value ?? "").replace(
            /[&<>"']/g,
            character => ({
                "&": "&amp;",
                "<": "&lt;",
                ">": "&gt;",
                '"': "&quot;",
                "'": "&#039;"
            })[character]
        );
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
    // RESPONSE VALIDATION
    //
    // GET /api/math-intelligence/crime-information
    //
    // {
    //   "success": true,
    //   "module": "...",
    //   "data": {
    //      "status": "success",
    //      "message": "...",
    //      "total_records": 100,
    //      "target": "FIR status",
    //      "method": "...",
    //      "features": [
    //          {
    //              "feature": "...",
    //              "records": 100,
    //              "entropy": 1.2,
    //              "information_gain": 0.4,
    //              "mutual_information": 0.4,
    //              "status": "..."
    //          }
    //      ]
    //   }
    // }
    // =====================================================

    function extractAnalysis(payload) {

        if (!isObject(payload)) {
            throw new Error(
                "Invalid response received from analysis service."
            );
        }

        if (payload.success !== true) {
            throw new Error(
                getErrorMessage(
                    payload,
                    "The analysis service returned an unsuccessful response."
                )
            );
        }

        if (!isObject(payload.data)) {
            throw new Error(
                "Crime information data is missing from the API response."
            );
        }

        const data = payload.data;

        const totalRecords = numericValue(data.total_records);

        if (totalRecords === null || totalRecords < 0) {
            throw new Error(
                "Invalid total_records value returned by the API."
            );
        }

        if (!Array.isArray(data.features)) {
            throw new Error(
                "The API response does not contain a valid features array."
            );
        }

        const features = data.features.map(feature => {

            if (!isObject(feature)) {
                return null;
            }

            return {
                feature: String(feature.feature ?? "Unknown feature"),
                records: numericValue(feature.records),
                entropy: numericValue(feature.entropy),
                informationGain:
                    numericValue(feature.information_gain),
                mutualInformation:
                    numericValue(feature.mutual_information),
                status: String(feature.status ?? "Not specified")
            };

        }).filter(Boolean);

        return {
            status: String(data.status ?? "unknown"),
            message: data.message ?? "",
            totalRecords,
            target: data.target ?? "Not specified",
            method: data.method ?? "Not specified",
            features
        };
    }

    // =====================================================
    // STATISTICS
    // =====================================================

    function getAverage(features, key) {

        const values = features
            .map(feature => feature[key])
            .filter(value => value !== null);

        if (!values.length) {
            return null;
        }

        return values.reduce((sum, value) => sum + value, 0)
            / values.length;
    }

    function getHighestFeature(features, key) {

        const validFeatures = features.filter(
            feature => feature[key] !== null
        );

        if (!validFeatures.length) {
            return null;
        }

        return validFeatures.reduce((highest, current) => {

            if (!highest || current[key] > highest[key]) {
                return current;
            }

            return highest;

        }, null);
    }

    function renderStatistics(analysis) {

        const features = analysis.features;

        setText(
            elements.analysedFirs,
            formatInteger(analysis.totalRecords)
        );

        setText(
            elements.featureCount,
            formatInteger(features.length)
        );

        const highestGain = getHighestFeature(
            features,
            "informationGain"
        );

        const highestMutual = getHighestFeature(
            features,
            "mutualInformation"
        );

        setText(
            elements.highestInformationGain,
            highestGain
                ? formatNumber(highestGain.informationGain)
                : "—"
        );

        setText(
            elements.highestInformationGainFeature,
            highestGain
                ? highestGain.feature
                : "No information gain value available"
        );

        setText(
            elements.highestMutualInformation,
            highestMutual
                ? formatNumber(highestMutual.mutualInformation)
                : "—"
        );

        setText(
            elements.highestMutualInformationFeature,
            highestMutual
                ? highestMutual.feature
                : "No mutual information value available"
        );

        setText(
            elements.averageEntropy,
            formatNumber(getAverage(features, "entropy"))
        );

        setText(
            elements.averageInformationGain,
            formatNumber(getAverage(features, "informationGain"))
        );

        setText(
            elements.averageMutualInformation,
            formatNumber(getAverage(features, "mutualInformation"))
        );
    }

    // =====================================================
    // ANALYSIS CONFIGURATION
    // =====================================================

    function renderConfiguration(analysis) {

        setText(elements.target, analysis.target);

        setText(elements.method, analysis.method);

        setText(elements.resultStatus, analysis.status);

        setText(
            elements.message,
            analysis.message || "No additional message returned."
        );
    }

    // =====================================================
    // FEATURE TABLE
    // =====================================================

    function renderFeatureTable(features) {

        if (!elements.featureTable) return;

        if (!features.length) {

            elements.featureTable.innerHTML = `
                <tr>
                    <td colspan="7" class="cit-empty">
                        No feature analysis records are available.
                    </td>
                </tr>
            `;

            return;
        }

        const sortedFeatures = [...features].sort((a, b) => {

            const aValue = a.informationGain ?? -Infinity;
            const bValue = b.informationGain ?? -Infinity;

            return bValue - aValue;
        });

        elements.featureTable.innerHTML = sortedFeatures.map(
            (feature, index) => {

                return `
                    <tr>
                        <td class="number">${index + 1}</td>

                        <td>
                            <strong>${escapeHTML(feature.feature)}</strong>
                        </td>

                        <td class="number">
                            ${formatInteger(feature.records)}
                        </td>

                        <td class="number">
                            ${formatNumber(feature.entropy)}
                        </td>

                        <td class="number">
                            ${formatNumber(feature.informationGain)}
                        </td>

                        <td class="number">
                            ${formatNumber(feature.mutualInformation)}
                        </td>

                        <td>
                            ${escapeHTML(feature.status)}
                        </td>
                    </tr>
                `;
            }
        ).join("");
    }

    // =====================================================
    // CHART HELPERS
    // =====================================================

    function destroyCharts() {

        if (gainChart) {
            gainChart.destroy();
            gainChart = null;
        }

        if (entropyChart) {
            entropyChart.destroy();
            entropyChart = null;
        }
    }

    function getChartFeatures(features, key) {

        return features.filter(
            feature => feature[key] !== null
        );
    }

    function renderInformationGainChart(features) {

        if (!elements.gainCanvas) return;

        const chartFeatures = getChartFeatures(
            features,
            "informationGain"
        );

        if (
            typeof Chart === "undefined" ||
            !chartFeatures.length
        ) {

            elements.gainCanvas.hidden = true;

            if (elements.gainEmpty) {
                elements.gainEmpty.hidden = false;
            }

            return;
        }

        elements.gainCanvas.hidden = false;

        if (elements.gainEmpty) {
            elements.gainEmpty.hidden = true;
        }

        const sorted = [...chartFeatures].sort(
            (a, b) => b.informationGain - a.informationGain
        );

        gainChart = new Chart(elements.gainCanvas, {

            type: "bar",

            data: {
                labels: sorted.map(item => item.feature),

                datasets: [{
                    label: "Information Gain",

                    data: sorted.map(
                        item => item.informationGain
                    ),

                    backgroundColor: "rgba(37, 99, 235, 0.75)",

                    borderColor: "#2563eb",

                    borderWidth: 1,

                    borderRadius: 5
                }]
            },

            options: {
                responsive: true,
                maintainAspectRatio: false,

                indexAxis: "y",

                plugins: {
                    legend: {
                        display: false
                    },

                    tooltip: {
                        callbacks: {
                            label: context =>
                                `Information Gain: ${formatNumber(context.raw)} bits`
                        }
                    }
                },

                scales: {
                    x: {
                        beginAtZero: true,

                        title: {
                            display: true,
                            text: "Information Gain (bits)"
                        }
                    },

                    y: {
                        ticks: {
                            autoSkip: false
                        }
                    }
                }
            }
        });
    }

    function renderEntropyChart(features) {

        if (!elements.entropyCanvas) return;

        const chartFeatures = getChartFeatures(
            features,
            "entropy"
        );

        if (
            typeof Chart === "undefined" ||
            !chartFeatures.length
        ) {

            elements.entropyCanvas.hidden = true;

            if (elements.entropyEmpty) {
                elements.entropyEmpty.hidden = false;
            }

            return;
        }

        elements.entropyCanvas.hidden = false;

        if (elements.entropyEmpty) {
            elements.entropyEmpty.hidden = true;
        }

        const sorted = [...chartFeatures].sort(
            (a, b) => b.entropy - a.entropy
        );

        entropyChart = new Chart(elements.entropyCanvas, {

            type: "bar",

            data: {
                labels: sorted.map(item => item.feature),

                datasets: [{
                    label: "Entropy",

                    data: sorted.map(item => item.entropy),

                    backgroundColor: "rgba(14, 165, 233, 0.72)",

                    borderColor: "#0284c7",

                    borderWidth: 1,

                    borderRadius: 5
                }]
            },

            options: {
                responsive: true,
                maintainAspectRatio: false,

                indexAxis: "y",

                plugins: {
                    legend: {
                        display: false
                    },

                    tooltip: {
                        callbacks: {
                            label: context =>
                                `Entropy: ${formatNumber(context.raw)} bits`
                        }
                    }
                },

                scales: {
                    x: {
                        beginAtZero: true,

                        title: {
                            display: true,
                            text: "Entropy (bits)"
                        }
                    },

                    y: {
                        ticks: {
                            autoSkip: false
                        }
                    }
                }
            }
        });
    }

    function renderCharts(features) {

        destroyCharts();

        renderInformationGainChart(features);

        renderEntropyChart(features);
    }

    // =====================================================
    // RENDER COMPLETE ANALYSIS
    // =====================================================

    function renderAnalysis(analysis) {

        renderStatistics(analysis);

        renderConfiguration(analysis);

        renderFeatureTable(analysis.features);

        renderCharts(analysis.features);
    }

    // =====================================================
    // CLEAR PAGE
    // =====================================================

    function clearAnalysis() {

        const metricElements = [
            elements.analysedFirs,
            elements.featureCount,
            elements.highestInformationGain,
            elements.highestInformationGainFeature,
            elements.highestMutualInformation,
            elements.highestMutualInformationFeature,
            elements.averageEntropy,
            elements.averageInformationGain,
            elements.averageMutualInformation,
            elements.target,
            elements.method,
            elements.resultStatus,
            elements.message
        ];

        metricElements.forEach(element => {
            setText(element, "—");
        });

        if (elements.featureTable) {
            elements.featureTable.innerHTML = `
                <tr>
                    <td colspan="7" class="cit-empty">
                        Analysis data could not be loaded.
                    </td>
                </tr>
            `;
        }

        destroyCharts();

        if (elements.gainCanvas) {
            elements.gainCanvas.hidden = false;
        }

        if (elements.entropyCanvas) {
            elements.entropyCanvas.hidden = false;
        }

        if (elements.gainEmpty) {
            elements.gainEmpty.hidden = true;
        }

        if (elements.entropyEmpty) {
            elements.entropyEmpty.hidden = true;
        }
    }

    // =====================================================
    // BUTTON STATE
    // =====================================================

    function setLoading(loading) {

        if (!elements.refresh) return;

        elements.refresh.disabled = loading;

        elements.refresh.innerHTML = loading
            ? '<i class="bi bi-arrow-repeat"></i> Analysing...'
            : '<i class="bi bi-arrow-clockwise"></i> Run Analysis';
    }

    // =====================================================
    // API REQUEST
    // =====================================================

    async function loadAnalysis() {

        if (isLoading) return;

        isLoading = true;

        setLoading(true);

        setStatus(
            "Fetching FIR records and calculating information measures..."
        );

        try {

            const response = await fetch(API_URL, {

                method: "GET",

                headers: getAuthHeaders(),

                cache: "no-store",

                credentials: "same-origin"
            });

            // ---------------------------------------------
            // AUTHENTICATION
            // ---------------------------------------------

            if (response.status === 401) {

                throw new Error(
                    "Your session has expired. Please log in again."
                );
            }

            // ---------------------------------------------
            // AUTHORIZATION
            // ---------------------------------------------

            if (response.status === 403) {

                throw new Error(
                    "Access denied. You do not have permission to run this analysis."
                );
            }

            // ---------------------------------------------
            // RESPONSE
            // ---------------------------------------------

            const contentType =
                response.headers.get("content-type") || "";

            if (!contentType.toLowerCase().includes("application/json")) {

                const text = await response.text();

                throw new Error(
                    text
                        ? `Unexpected server response: ${text.slice(0, 200)}`
                        : `Invalid response from server (HTTP ${response.status}).`
                );
            }

            const payload = await response.json();

            if (!response.ok) {

                throw new Error(
                    getErrorMessage(
                        payload,
                        `Analysis request failed (HTTP ${response.status}).`
                    )
                );
            }

            // ---------------------------------------------
            // RESPONSE VALIDATION
            // ---------------------------------------------

            const analysis = extractAnalysis(payload);

            // ---------------------------------------------
            // INSUFFICIENT DATA
            // ---------------------------------------------

            if (
                analysis.status.toLowerCase() === "insufficient_data" ||
                analysis.features.length === 0
            ) {

                clearAnalysis();

                setText(
                    elements.analysedFirs,
                    formatInteger(analysis.totalRecords)
                );

                setText(elements.target, analysis.target);

                setText(elements.method, analysis.method);

                setText(elements.resultStatus, analysis.status);

                setText(
                    elements.message,
                    analysis.message || "Insufficient data for analysis."
                );

                setStatus(
                    analysis.message ||
                    "Insufficient FIR data available for information analysis.",
                    "error"
                );

                return;
            }

            // ---------------------------------------------
            // RENDER
            // ---------------------------------------------

            renderAnalysis(analysis);

            // ---------------------------------------------
            // SUCCESS
            // ---------------------------------------------

            setStatus(
                `Analysis completed successfully. ${formatInteger(analysis.totalRecords)} FIR records and ${analysis.features.length} features analysed.`,
                "success"
            );

            console.info(
                "Crime Information Analysis:",
                analysis
            );

        } catch (error) {

            console.error(
                "Crime Information Analysis Error:",
                error
            );

            clearAnalysis();

            setStatus(
                error.message ||
                "Unable to complete crime information analysis.",
                "error"
            );

        } finally {

            isLoading = false;

            setLoading(false);
        }
    }

    // =====================================================
    // INITIALIZATION
    // =====================================================

    function initialize() {

        if (initialized) return;

        initialized = true;

        // Back to Lab

        if (elements.back) {

            elements.back.addEventListener("click", () => {

                window.location.href = "/math_intelligence.html";
            });
        }

        // Run Analysis / Refresh

        if (elements.refresh) {

            elements.refresh.addEventListener(
                "click",
                loadAnalysis
            );
        }

        // Initial API request

        loadAnalysis();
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
