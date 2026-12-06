
"use strict";

/* ============================================================
   MONTE CARLO SIMULATION & RISK ANALYSIS
   File: frontend/assets/js/monte_carlo_simulation.js

   Backend endpoints:
   GET  /api/math-intelligence/monte-carlo
   POST /api/math-intelligence/monte-carlo/run

   The backend is authoritative.
   No dummy data or client-generated simulation results.
============================================================ */

const MC_API = "/api/math-intelligence/monte-carlo";

const MC_DEFAULTS = {
    simulations: 5000,
    additional_tasks: 0,
    average_task_duration_days: 5,
    duration_variation_percent: 30,
    deadline_days: 30,
    scenario: "normal"
};
let mcLastData = null;
let mcCanRunAnalysis = null;
let mcIsRunning = false;


/* ============================================================
   DOM HELPERS
============================================================ */

function mcElement(id) {
    return document.getElementById(id);
}

function mcSetText(id, value) {
    const element = mcElement(id);

    if (element) {
        element.textContent = value;
    }
}

function mcEscapeHTML(value) {
    return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

function mcIsObject(value) {
    return value !== null &&
        typeof value === "object" &&
        !Array.isArray(value);
}

function mcIsNumber(value) {
    return value !== null &&
        value !== undefined &&
        value !== "" &&
        Number.isFinite(Number(value));
}

function mcFormatNumber(value, decimals = 2) {
    if (!mcIsNumber(value)) {
        return "—";
    }

    return Number(value).toLocaleString(undefined, {
        minimumFractionDigits: 0,
        maximumFractionDigits: decimals
    });
}

function mcFormatInteger(value) {
    if (!mcIsNumber(value)) {
        return "—";
    }

    return Math.round(Number(value)).toLocaleString();
}

function mcFormatDays(value) {
    if (!mcIsNumber(value)) {
        return "—";
    }

    return `${mcFormatNumber(value)} days`;
}

function mcFormatPercentage(value) {
    if (!mcIsNumber(value)) {
        return "—";
    }

    let number = Number(value);

    // Probability values may be returned as either 0–1 or 0–100.
    if (number >= 0 && number <= 1) {
        number *= 100;
    }

    return `${mcFormatNumber(number)}%`;
}

function mcFirstDefined(object, keys) {
    if (!mcIsObject(object)) {
        return undefined;
    }

    for (const key of keys) {
        if (
            Object.prototype.hasOwnProperty.call(object, key) &&
            object[key] !== null &&
            object[key] !== undefined
        ) {
            return object[key];
        }
    }

    return undefined;
}


/* ============================================================
   AUTHENTICATION
============================================================ */

function mcGetToken() {
    return sessionStorage.getItem("access_token") ||
        sessionStorage.getItem("token");
}

function mcGetTokenType() {
    return sessionStorage.getItem("token_type") || "Bearer";
}

function mcGetHeaders(includeContentType = false) {
    const token = mcGetToken();
    const headers = {
        "Accept": "application/json"
    };

    if (token) {
        headers["Authorization"] = `${mcGetTokenType()} ${token}`;
    }

    if (includeContentType) {
        headers["Content-Type"] = "application/json";
    }

    return headers;
}


/* ============================================================
   ALERTS
============================================================ */

function mcShowAlert(message, type = "info") {
    const area = mcElement("alertArea");

    if (!area) {
        return;
    }

    const allowedTypes = [
        "success",
        "danger",
        "warning",
        "info"
    ];

    const safeType = allowedTypes.includes(type) ? type : "info";

    area.innerHTML = `
        <div class="alert alert-${safeType} alert-dismissible fade show"
             role="alert">
            ${mcEscapeHTML(message)}
            <button type="button"
                    class="btn-close"
                    data-bs-dismiss="alert"
                    aria-label="Close"></button>
        </div>
    `;
}

function mcClearAlert() {
    const area = mcElement("alertArea");

    if (area) {
        area.innerHTML = "";
    }
}


/* ============================================================
   API RESPONSE HELPERS
============================================================ */

async function mcApiRequest(url, options = {}) {
    const response = await fetch(url, {
        ...options,
        credentials: "same-origin",
        headers: {
            ...mcGetHeaders(
                String(options.method || "GET").toUpperCase() !== "GET"
            ),
            ...(options.headers || {})
        }
    });

    let responseData = null;

    try {
        responseData = await response.json();
    } catch {
        throw new Error(
            `Server returned an invalid response. HTTP ${response.status}.`
        );
    }

    if (!response.ok) {
        const detail =
            responseData?.detail ||
            responseData?.message ||
            responseData?.error ||
            `Request failed with HTTP ${response.status}.`;

        const error = new Error(
            typeof detail === "string"
                ? detail
                : JSON.stringify(detail)
        );

        error.status = response.status;
        error.responseData = responseData;

        throw error;
    }

    if (
        mcIsObject(responseData) &&
        responseData.success === false
    ) {
        throw new Error(
            responseData.message ||
            responseData.detail ||
            "The backend could not complete the request."
        );
    }

    return responseData;
}

function mcUnwrapResponse(response) {
    if (!mcIsObject(response)) {
        return response;
    }

    if (
        Object.prototype.hasOwnProperty.call(response, "data")
    ) {
        return response.data;
    }

    return response;
}


/* ============================================================
   LOADING STATE
============================================================ */

function mcSetLoading(isLoading, buttonId = "runSimulationBtn") {
    mcIsRunning = isLoading;

    const button = mcElement(buttonId);
    const refreshButton = mcElement("refreshBtn");

    const page = document.querySelector(".mc-page");

    if (button) {
        button.disabled = isLoading;

        button.textContent = isLoading
            ? "Running Simulation..."
            : "Run Simulation";
    }

    if (refreshButton) {
        refreshButton.disabled = isLoading;
    }

    if (page) {
        page.classList.toggle("mc-loading", isLoading);
    }

    mcApplyPermissions();
}


/* ============================================================
   PERMISSIONS
============================================================ */

function mcReadPermissions(data) {
    if (!mcIsObject(data)) {
        return null;
    }

    const permissions = data.permissions ||
        data.permission ||
        null;

    if (!mcIsObject(permissions)) {
        return null;
    }

    return permissions;
}

function mcApplyPermissions(data = null) {
    const permissionLabel = mcElement("permissionLabel");
    const runButton = mcElement("runSimulationBtn");

    if (data) {
        const permissions = mcReadPermissions(data);

        if (permissions) {
            const permissionValue = mcFirstDefined(
                permissions,
                ["can_run_analysis", "can_run", "can_analyze"]
            );

            if (typeof permissionValue === "boolean") {
                mcCanRunAnalysis = permissionValue;
            }
        }
    }

    if (permissionLabel) {
        if (mcCanRunAnalysis === true) {
            permissionLabel.textContent = "Analysis permitted";
        } else if (mcCanRunAnalysis === false) {
            permissionLabel.textContent = "Analysis not permitted";
        } else {
            permissionLabel.textContent = "Permission controlled by server";
        }
    }

    if (runButton) {
        runButton.disabled =
            mcIsRunning || mcCanRunAnalysis === false;
    }
}


/* ============================================================
   INPUT VALIDATION
============================================================ */

function mcReadInputs() {
    const simulations = Number(mcElement("iterations")?.value);
    const additionalTasks = Number(mcElement("taskCount")?.value);
    const averageDuration = Number(
        mcElement("averageDurationInput")?.value
    );
    const variation = Number(mcElement("variation")?.value);
    const deadline = Number(mcElement("deadline")?.value);
    const scenario = mcElement("scenario")?.value;

    if (!Number.isInteger(simulations) ||
        simulations < 100 || simulations > 100000) {
        throw new Error(
            "Simulation iterations must be between 100 and 100,000."
        );
    }

    if (!Number.isInteger(additionalTasks) ||
        additionalTasks < 0 || additionalTasks > 10000) {
        throw new Error(
            "Additional tasks must be an integer between 0 and 10,000."
        );
    }

    if (!Number.isFinite(averageDuration) ||
        averageDuration <= 0 || averageDuration > 365) {
        throw new Error(
            "Average task duration must be greater than 0 and at most 365 days."
        );
    }

    if (!Number.isFinite(variation) ||
        variation < 0 || variation > 200) {
        throw new Error(
            "Duration variation must be between 0 and 200."
        );
    }

    if (!Number.isInteger(deadline) ||
        deadline < 1 || deadline > 3650) {
        throw new Error(
            "Deadline must be between 1 and 3,650 days."
        );
    }

    const allowedScenarios = [
        "normal",
        "increased",
        "reduced",
        "high_variation"
    ];

    if (!allowedScenarios.includes(scenario)) {
        throw new Error("Select a valid simulation scenario.");
    }

    return {
        simulations,
        additional_tasks: additionalTasks,
        average_task_duration_days: averageDuration,
        duration_variation_percent: variation,
        deadline_days: deadline,
        scenario
    };
}


/* ============================================================
   RESET PARAMETERS
============================================================ */

function mcResetParameters() {
    mcElement("iterations").value =
        String(MC_DEFAULTS.simulations);

    mcElement("taskCount").value =
        String(MC_DEFAULTS.additional_tasks);

    mcElement("averageDurationInput").value =
        String(MC_DEFAULTS.average_task_duration_days);

    mcElement("variation").value =
        String(MC_DEFAULTS.duration_variation_percent);

    mcElement("deadline").value =
        String(MC_DEFAULTS.deadline_days);

    mcElement("scenario").value =
        MC_DEFAULTS.scenario;

    mcShowAlert("Simulation parameters have been reset.", "info");
}


/* ============================================================
   RESULT RESET
============================================================ */

function mcClearResults() {
    [
        "tasksConsidered",
        "iterationsCompleted",
        "averageDuration",
        "delayRisk",
        "meanDuration",
        "medianDuration",
        "percentile95",
        "onTimeProbability"
    ].forEach(id => mcSetText(id, "—"));

    const distribution = mcElement("distributionChart");
    const risk = mcElement("riskAssessment");
    const explanation = mcElement("simulationExplanation");
    const assumptions = mcElement("simulationAssumptions");

    if (distribution) {
        distribution.innerHTML = `
            <div class="mc-empty">
                No distribution data returned by the backend.
            </div>
        `;
    }

    if (risk) {
        risk.innerHTML = `
            <div class="mc-empty">
                No risk assessment available.
            </div>
        `;
    }

    if (explanation) {
        explanation.textContent = "No simulation results available.";
    }

    if (assumptions) {
        assumptions.textContent =
            "No simulation assumptions returned by the backend.";
    }

    mcRenderScenarioUnavailable();
}


/* ============================================================
   SUMMARY RENDERING
============================================================ */

function mcRenderSummary(data) {
    const summary = data?.summary;

    if (!mcIsObject(summary)) {
        return;
    }

    const taskValue = mcFirstDefined(data, [
        "total_simulated_tasks",
        "active_tasks"
    ]);

    const iterationValue = mcFirstDefined(data, [
        "iterations",
        "simulations"
    ]);

    const meanValue = mcFirstDefined(summary, [
        "mean_days"
    ]);

    const medianValue = mcFirstDefined(summary, [
        "median_days"
    ]);

    const percentileValue = mcFirstDefined(summary, [
        "p95_days"
    ]);

    const onTimeValue = mcFirstDefined(summary, [
        "on_time_probability"
    ]);

    let normalizedOnTimeProbability =
    onTimeValue !== undefined &&
    Number.isFinite(Number(onTimeValue))
        ? Number(onTimeValue)
        : undefined;

// Support both probability formats: 0–1 and 0–100.
if (
    normalizedOnTimeProbability !== undefined &&
    normalizedOnTimeProbability > 1 &&
    normalizedOnTimeProbability <= 100
) {
    normalizedOnTimeProbability /= 100;
}

const delayValue =
    normalizedOnTimeProbability !== undefined
        ? 1 - normalizedOnTimeProbability
        : undefined;

    mcSetText("tasksConsidered", mcFormatInteger(taskValue));
    mcSetText("iterationsCompleted", mcFormatInteger(iterationValue));

    mcSetText(
        "averageDuration",
        meanValue !== undefined ? mcFormatDays(meanValue) : "—"
    );

    mcSetText(
        "meanDuration",
        meanValue !== undefined ? mcFormatDays(meanValue) : "—"
    );

    mcSetText(
        "medianDuration",
        medianValue !== undefined ? mcFormatDays(medianValue) : "—"
    );

    mcSetText(
        "percentile95",
        percentileValue !== undefined
            ? mcFormatDays(percentileValue)
            : "—"
    );

    mcSetText(
        "delayRisk",
        delayValue !== undefined
            ? mcFormatPercentage(delayValue)
            : "—"
    );

    mcSetText(
        "onTimeProbability",
        onTimeValue !== undefined
            ? mcFormatPercentage(onTimeValue)
            : "—"
    );
}


/* ============================================================
   DISTRIBUTION CHART
============================================================ */

function mcGetDistributionArray(distribution) {
    if (Array.isArray(distribution)) {
        return distribution;
    }

    if (!mcIsObject(distribution)) {
        return [];
    }

    const possibleArray = mcFirstDefined(distribution, [
        "bins",
        "distribution",
        "data",
        "frequencies"
    ]);

    return Array.isArray(possibleArray)
        ? possibleArray
        : [];
}

function mcRenderDistribution(distribution) {
    const container = mcElement("distributionChart");

    if (!container) {
        return;
    }

    const bins = mcGetDistributionArray(distribution);

    if (!bins.length) {
        container.innerHTML = `
            <div class="mc-empty">
                The backend did not return distribution bins.
            </div>
        `;
        return;
    }

    const normalized = bins
        .map(item => {
            if (mcIsNumber(item)) {
                return {
                    label: "",
                    value: Number(item),
                    count: Number(item)
                };
            }

            if (!mcIsObject(item)) {
                return null;
            }

            const label = mcFirstDefined(item, [
                "label",
                "interval",
                "range",
                "duration_range",
                "bin"
            ]);

            const value = mcFirstDefined(item, [
                "count",
                "frequency",
                "value",
                "probability",
                "percentage"
            ]);

            return {
                label: label !== undefined
                    ? String(label)
                    : "",
                value: mcIsNumber(value)
                    ? Number(value)
                    : null,
                count: mcIsNumber(value)
                    ? Number(value)
                    : null
            };
        })
        .filter(item =>
            item &&
            item.value !== null &&
            Number.isFinite(item.value)
        );

    if (!normalized.length) {
        container.innerHTML = `
            <div class="mc-empty">
                Distribution data was returned, but its bin format
                could not be displayed.
            </div>
        `;
        return;
    }

    const maxValue = Math.max(
        ...normalized.map(item => item.value),
        1
    );

    const chartHTML = normalized.map((item, index) => {
        const height = Math.max(
            3,
            (item.value / maxValue) * 165
        );

        const label = item.label || `Bin ${index + 1}`;

        return `
            <div class="mc-chart-column"
                 title="${mcEscapeHTML(label)}: ${mcEscapeHTML(item.value)}">

                <div class="mc-chart-count">
                    ${mcEscapeHTML(mcFormatNumber(item.value, 2))}
                </div>

                <div class="mc-chart-bar"
                     style="height:${height}px"
                     aria-label="${mcEscapeHTML(label)}"></div>

                <div class="mc-chart-label">
                    ${mcEscapeHTML(label)}
                </div>

            </div>
        `;
    }).join("");

    container.innerHTML = `
        <div class="mc-chart" role="img"
             aria-label="Backend-returned simulation distribution">
            ${chartHTML}
        </div>
    `;
}


/* ============================================================
   RISK ASSESSMENT
============================================================ */

function mcHumanizeKey(key) {
    return String(key)
        .replaceAll("_", " ")
        .replaceAll("-", " ")
        .replace(/\b\w/g, character => character.toUpperCase());
}

function mcFormatRiskValue(value) {
    if (value === null || value === undefined) {
        return "—";
    }

    if (typeof value === "boolean") {
        return value ? "Yes" : "No";
    }

    if (typeof value === "number") {
        return mcFormatNumber(value);
    }

    if (typeof value === "string") {
        return value;
    }

    if (Array.isArray(value)) {
        return value.map(item => {
            if (mcIsObject(item)) {
                return JSON.stringify(item);
            }

            return String(item);
        }).join(", ");
    }

    if (mcIsObject(value)) {
        return JSON.stringify(value);
    }

    return String(value);
}

function mcRenderRiskAssessment(riskAssessment) {
    const container = mcElement("riskAssessment");

    if (!container) {
        return;
    }

    if (
        !mcIsObject(riskAssessment) &&
        !Array.isArray(riskAssessment)
    ) {
        container.innerHTML = `
            <div class="mc-empty">
                No risk assessment returned by the backend.
            </div>
        `;
        return;
    }

    const entries = Array.isArray(riskAssessment)
        ? riskAssessment.map((value, index) => [
            `Risk ${index + 1}`,
            value
        ])
        : Object.entries(riskAssessment);

    if (!entries.length) {
        container.innerHTML = `
            <div class="mc-empty">
                No risk assessment details available.
            </div>
        `;
        return;
    }

    container.innerHTML = entries.map(([key, value]) => `
        <div class="mc-risk-item">
            <div class="mc-risk-key">
                ${mcEscapeHTML(mcHumanizeKey(key))}
            </div>

            <div class="mc-risk-value">
                ${mcEscapeHTML(mcFormatRiskValue(value))}
            </div>
        </div>
    `).join("");
}


/* ============================================================
   EXPLANATION AND ASSUMPTIONS
============================================================ */

function mcRenderExplanation(data) {
    const explanationElement =
        mcElement("simulationExplanation");

    const assumptionsElement =
        mcElement("simulationAssumptions");

    if (!explanationElement || !assumptionsElement) {
        return;
    }

    const explanation = mcFirstDefined(data, [
        "explanation",
        "notice",
        "message"
    ]);

    const assumptions = data?.assumptions;

    if (explanation !== undefined) {
        explanationElement.textContent =
            typeof explanation === "string"
                ? explanation
                : JSON.stringify(explanation, null, 2);
    } else {
        explanationElement.textContent =
            "The backend returned simulation results. " +
            "Review the summary, distribution and risk assessment " +
            "above together with the assumptions below.";
    }

    if (assumptions !== undefined && assumptions !== null) {
        assumptionsElement.textContent =
            typeof assumptions === "string"
                ? assumptions
                : JSON.stringify(assumptions, null, 2);
    } else {
        assumptionsElement.textContent =
            "The backend did not provide a separate assumptions field.";
    }
}


/* ============================================================
   SCENARIO COMPARISON
============================================================ */

function mcRenderScenarioUnavailable() {
    const body = mcElement("scenarioTableBody");

    if (!body) {
        return;
    }

    body.innerHTML = `
        <tr>
            <td colspan="4" class="text-center text-secondary py-4">
                Scenario comparison is not provided by the backend.
            </td>
        </tr>
    `;
}


/* ============================================================
   COMPLETE RESULT RENDERING
============================================================ */

function mcRenderResults(data) {
    if (!mcIsObject(data)) {
        throw new Error(
            "The backend response does not contain a valid simulation result."
        );
    }

    mcLastData = data;

    mcApplyPermissions(data);
    mcClearResults();

    mcRenderSummary(data);
    mcRenderDistribution(data.distribution);
    mcRenderRiskAssessment(data.risk_assessment);
    mcRenderExplanation(data);

    // Current backend does not return scenario comparison.
    mcRenderScenarioUnavailable();
}


/* ============================================================
   LOAD EXISTING SIMULATION OVERVIEW
============================================================ */

async function mcLoadOverview() {
    mcClearAlert();

    try {
        const response = await mcApiRequest(MC_API, {
            method: "GET"
        });

        const data = mcUnwrapResponse(response);

        if (mcIsObject(data)) {
            mcApplyPermissions(data);

            // Render only if this endpoint actually provides a result.
            if (
                data.summary ||
                data.distribution ||
                data.risk_assessment
            ) {
                mcRenderResults(data);
            } else {
                mcApplyPermissions(data);
            }
        }

    } catch (error) {
        console.error("Monte Carlo overview error:", error);

        if (error.status === 401) {
            mcShowAlert(
                "Authentication required. Please log in again.",
                "warning"
            );
        } else if (error.status === 403) {
            mcCanRunAnalysis = false;
            mcApplyPermissions();

            mcShowAlert(
                "You do not have permission to access this simulation.",
                "danger"
            );
        } else if (error.status === 404) {
            mcShowAlert(
                "Monte Carlo overview endpoint was not found. " +
                "Verify that the existing backend router is registered.",
                "warning"
            );
        } else {
            mcShowAlert(
                error.message || "Unable to load simulation overview.",
                "danger"
            );
        }
    }
}


/* ============================================================
   RUN MONTE CARLO SIMULATION
============================================================ */

async function mcRunSimulation() {
    if (mcIsRunning) {
        return;
    }

    mcClearAlert();

    if (mcCanRunAnalysis === false) {
        mcShowAlert(
            "Your account does not have permission to run this analysis.",
            "danger"
        );
        return;
    }

    let payload;

    try {
        payload = mcReadInputs();
    } catch (error) {
        mcShowAlert(error.message, "warning");
        return;
    }

    mcSetLoading(true);

    try {
        const response = await mcApiRequest(
            `${MC_API}/run`,
            {
                method: "POST",
                body: JSON.stringify(payload)
            }
        );

        const data = mcUnwrapResponse(response);

        if (!mcIsObject(data)) {
            throw new Error(
                "The backend returned an empty or invalid simulation result."
            );
        }

        mcRenderResults(data);

       mcShowAlert(
    "Simulation completed. Important: The current backend uses an exponential task-duration model. Duration variation and scenario selections are accepted for compatibility but are not independently applied by the simulation. Check the assumptions before interpreting results.",
    "info"
);

    } catch (error) {
        console.error("Monte Carlo simulation error:", error);

        if (error.status === 401) {
            mcShowAlert(
                "Your session has expired. Please log in again.",
                "warning"
            );
        } else if (error.status === 403) {
            mcCanRunAnalysis = false;
            mcApplyPermissions();

            mcShowAlert(
                "The server denied permission to run this simulation.",
                "danger"
            );
        } else if (error.status === 422) {
            mcShowAlert(
                error.message ||
                "Invalid simulation parameters. Check the input values.",
                "warning"
            );
        } else if (error.status === 501) {
            mcShowAlert(
                "This simulation operation is not implemented by the backend.",
                "warning"
            );
        } else {
            mcShowAlert(
                error.message ||
                "Unable to execute the Monte Carlo simulation.",
                "danger"
            );
        }

    } finally {
        mcSetLoading(false);
    }
}


/* ============================================================
   EVENT LISTENERS
============================================================ */

function mcBindEvents() {
    const refreshButton = mcElement("refreshBtn");
    const runButton = mcElement("runSimulationBtn");
    const resetButton = mcElement("resetBtn");

    if (refreshButton) {
        refreshButton.addEventListener("click", mcLoadOverview);
    }

    if (runButton) {
        runButton.addEventListener("click", mcRunSimulation);
    }

    if (resetButton) {
        resetButton.addEventListener("click", mcResetParameters);
    }
}


/* ============================================================
   INITIALIZATION
============================================================ */

document.addEventListener("DOMContentLoaded", function () {
    mcBindEvents();
    mcApplyPermissions();
    mcLoadOverview();
});
