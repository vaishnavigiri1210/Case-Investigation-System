
"use strict";

/* ============================================================
   MULTI-CRITERIA DECISION ANALYSIS
   File: frontend/assets/js/mcda.js

   Existing backend:
   GET  /api/math-intelligence/overview
   POST /api/math-intelligence/mcda/ahp
   POST /api/math-intelligence/mcda/topsis

   AHP request:
   {
       criteria: string[],
       comparison_matrix: number[][]
   }

   TOPSIS request:
   {
       alternatives: string[],
       criteria: string[],
       decision_matrix: number[][],
       weights: number[],
       criteria_types: string[]
   }

   Backend remains authoritative for permissions and calculations.
============================================================ */

const MCDA_BASE_URL = "/api/math-intelligence";

let mcdaCanChangeCriteria = null;
let mcdaActiveRequests = 0;
let mcdaLastAHPResponse = null;
let mcdaLastTOPSISResponse = null;


/* ============================================================
   DOM HELPERS
============================================================ */

function mcdaElement(id) {
    return document.getElementById(id);
}

function mcdaEscapeHTML(value) {
    return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

function mcdaIsObject(value) {
    return value !== null &&
        typeof value === "object" &&
        !Array.isArray(value);
}

function mcdaIsFiniteNumber(value) {
    return typeof value === "number" &&
        Number.isFinite(value);
}

function mcdaSetHidden(id, hidden) {
    const element = mcdaElement(id);

    if (element) {
        element.hidden = hidden;
    }
}

function mcdaPrettyJSON(value) {
    try {
        return JSON.stringify(value, null, 2);
    } catch {
        return String(value);
    }
}


/* ============================================================
   AUTHENTICATION
============================================================ */

function mcdaGetToken() {
    return sessionStorage.getItem("access_token") ||
        sessionStorage.getItem("token");
}

function mcdaGetTokenType() {
    return sessionStorage.getItem("token_type") || "Bearer";
}

function mcdaGetHeaders(includeContentType = false) {
    const headers = {
        "Accept": "application/json"
    };

    const token = mcdaGetToken();

    if (token) {
        headers.Authorization =
            `${mcdaGetTokenType()} ${token}`;
    }

    if (includeContentType) {
        headers["Content-Type"] = "application/json";
    }

    return headers;
}


/* ============================================================
   ALERTS
============================================================ */

function mcdaShowAlert(message, type = "info") {
    const alert = mcdaElement("mcdaAlert");

    if (!alert) {
        return;
    }

    alert.className = `mcda-alert ${type}`;
    alert.textContent = message;
    alert.hidden = false;
}

function mcdaClearAlert() {
    const alert = mcdaElement("mcdaAlert");

    if (alert) {
        alert.textContent = "";
        alert.hidden = true;
    }
}


/* ============================================================
   API REQUEST
============================================================ */

async function mcdaRequest(url, options = {}) {
    const method = String(options.method || "GET").toUpperCase();

    const response = await fetch(url, {
        ...options,
        credentials: "same-origin",
        headers: {
            ...mcdaGetHeaders(method !== "GET"),
            ...(options.headers || {})
        }
    });

    let responseData;

    try {
        responseData = await response.json();
    } catch {
        throw new Error(
            `The server returned an invalid response (HTTP ${response.status}).`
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
                : mcdaPrettyJSON(detail)
        );

        error.status = response.status;
        error.responseData = responseData;

        throw error;
    }

    if (
        mcdaIsObject(responseData) &&
        responseData.success === false
    ) {
        throw new Error(
            responseData.message ||
            responseData.detail ||
            "The server could not complete the calculation."
        );
    }

    return responseData;
}


/* ============================================================
   RESPONSE HELPERS

   The router may return:
   {
       success: true,
       module: "...",
       data: {
           criteria: [...],
           result: {...}
       }
   }

   Keep the complete response for the raw-result display.
============================================================ */

function mcdaGetData(response) {
    if (
        mcdaIsObject(response) &&
        Object.prototype.hasOwnProperty.call(response, "data")
    ) {
        return response.data;
    }

    return response;
}

function mcdaGetCalculationResult(response) {
    const data = mcdaGetData(response);

    if (
        mcdaIsObject(data) &&
        Object.prototype.hasOwnProperty.call(data, "result")
    ) {
        return data.result;
    }

    return data;
}


/* ============================================================
   PERMISSIONS
============================================================ */

function mcdaGetPermissionObject(data) {
    if (!mcdaIsObject(data)) {
        return null;
    }

    if (mcdaIsObject(data.permissions)) {
        return data.permissions;
    }

    if (mcdaIsObject(data.permission)) {
        return data.permission;
    }

    return null;
}

function mcdaApplyPermissionUI() {
    const label = mcdaElement("permissionLabel");

    const ahpButton = mcdaElement("runAHP");
    const topsisButton = mcdaElement("runTOPSIS");

    const blocked = mcdaCanChangeCriteria === false;

    if (label) {
        if (mcdaCanChangeCriteria === true) {
            label.innerHTML =
                '<i class="bi bi-shield-check"></i> Calculation permitted';
        } else if (mcdaCanChangeCriteria === false) {
            label.innerHTML =
                '<i class="bi bi-shield-lock"></i> Criteria permission required';
        } else {
            label.innerHTML =
                '<i class="bi bi-shield-check"></i> Permission verified by server';
        }
    }

    if (ahpButton) {
        ahpButton.disabled = blocked || mcdaActiveRequests > 0;
    }

    if (topsisButton) {
        topsisButton.disabled = blocked || mcdaActiveRequests > 0;
    }
}

function mcdaUpdatePermissionFromOverview(data) {
    const permissions = mcdaGetPermissionObject(data);

    if (!permissions) {
        return;
    }

    const value =
        permissions.can_change_criteria ??
        permissions.can_run_analysis ??
        permissions.can_run ??
        permissions.can_analyze;

    if (typeof value === "boolean") {
        mcdaCanChangeCriteria = value;
        mcdaApplyPermissionUI();
    }
}

async function mcdaLoadPermissions() {
    try {
        const response = await mcdaRequest(
            `${MCDA_BASE_URL}/overview`,
            { method: "GET" }
        );

        const data = mcdaGetData(response);

        mcdaUpdatePermissionFromOverview(data);

    } catch (error) {
        console.warn(
            "MCDA permission overview could not be loaded:",
            error
        );

        // Do not invent permission values.
        // The backend endpoints remain authoritative.
        mcdaCanChangeCriteria = null;
        mcdaApplyPermissionUI();

        if (error.status === 401) {
            mcdaShowAlert(
                "Your session may have expired. Please log in again.",
                "error"
            );
        }
    }
}


/* ============================================================
   REQUEST / LOADING STATE
============================================================ */

function mcdaStartRequest(buttonId, loadingText) {
    mcdaActiveRequests++;

    const button = mcdaElement(buttonId);

    if (button) {
        button.dataset.originalText = button.innerHTML;
        button.innerHTML = `
            <span class="spinner-border spinner-border-sm"
                  aria-hidden="true"></span>
            ${mcdaEscapeHTML(loadingText)}
        `;
        button.disabled = true;
    }

    const content = document.querySelector(".mcda-content");

    if (content) {
        content.classList.add("mcda-loading");
    }

    mcdaApplyPermissionUI();
}

function mcdaEndRequest(buttonId) {
    mcdaActiveRequests = Math.max(0, mcdaActiveRequests - 1);

    const button = mcdaElement(buttonId);

    if (button && button.dataset.originalText) {
        button.innerHTML = button.dataset.originalText;
        delete button.dataset.originalText;
    }

    const content = document.querySelector(".mcda-content");

    if (content && mcdaActiveRequests === 0) {
        content.classList.remove("mcda-loading");
    }

    mcdaApplyPermissionUI();
}


/* ============================================================
   JSON INPUT PARSING
============================================================ */

function mcdaParseJSON(elementId, label) {
    const element = mcdaElement(elementId);

    if (!element) {
        throw new Error(`${label} input was not found.`);
    }

    const rawValue = element.value.trim();

    if (!rawValue) {
        throw new Error(`${label} cannot be empty.`);
    }

    try {
        return JSON.parse(rawValue);
    } catch (error) {
        throw new Error(
            `${label} contains invalid JSON. Check commas, brackets and quotation marks.`
        );
    }
}


/* ============================================================
   COMMON VALIDATION
============================================================ */

function mcdaValidateStringArray(values, label) {
    if (!Array.isArray(values) || values.length === 0) {
        throw new Error(`${label} must be a non-empty JSON array.`);
    }

    if (
        !values.every(value =>
            typeof value === "string" &&
            value.trim().length > 0
        )
    ) {
        throw new Error(
            `${label} must contain only non-empty strings.`
        );
    }

    const normalized = values.map(value => value.trim());

    const unique = new Set(
        normalized.map(value => value.toLowerCase())
    );

    if (unique.size !== normalized.length) {
        throw new Error(
            `${label} must not contain duplicate names.`
        );
    }

    return normalized;
}

function mcdaValidateNumericMatrix(matrix, rows, columns, label) {
    if (!Array.isArray(matrix)) {
        throw new Error(`${label} must be a 2D JSON array.`);
    }

    if (matrix.length !== rows) {
        throw new Error(
            `${label} must contain exactly ${rows} rows.`
        );
    }

    matrix.forEach((row, rowIndex) => {
        if (!Array.isArray(row)) {
            throw new Error(
                `${label}, row ${rowIndex + 1}, must be an array.`
            );
        }

        if (row.length !== columns) {
            throw new Error(
                `${label}, row ${rowIndex + 1}, must contain exactly ${columns} values.`
            );
        }

        row.forEach((value, columnIndex) => {
            if (
                typeof value !== "number" ||
                !Number.isFinite(value)
            ) {
                throw new Error(
                    `${label}, row ${rowIndex + 1}, column ${columnIndex + 1}, must be a valid number.`
                );
            }
        });
    });

    return matrix;
}


/* ============================================================
   AHP VALIDATION
============================================================ */

function mcdaBuildAHPRequest() {
    const criteria = mcdaValidateStringArray(
        mcdaParseJSON("ahpCriteria", "AHP criteria"),
        "AHP criteria"
    );

    const matrix = mcdaParseJSON(
        "ahpMatrix",
        "AHP comparison matrix"
    );

    const count = criteria.length;

    mcdaValidateNumericMatrix(
        matrix,
        count,
        count,
        "AHP comparison matrix"
    );

    matrix.forEach((row, i) => {
        if (row[i] <= 0) {
            throw new Error(
                `AHP matrix diagonal value ${i + 1} must be positive.`
            );
        }

        if (Math.abs(row[i] - 1) > 0.000001) {
            throw new Error(
                `AHP matrix diagonal values must equal 1. Check row ${i + 1}.`
            );
        }

        row.forEach((value, j) => {
            if (value <= 0) {
                throw new Error(
                    "AHP comparison values must all be greater than zero."
                );
            }

            if (i !== j) {
                const reciprocal = matrix[j][i];

                if (
                    Math.abs(value * reciprocal - 1) > 0.02
                ) {
                    throw new Error(
                        `AHP matrix is not reciprocal at row ${i + 1}, column ${j + 1}. The opposite comparison should be approximately ${1 / value}.`
                    );
                }
            }
        });
    });

    return {
        criteria,
        comparison_matrix: matrix
    };
}


/* ============================================================
   TOPSIS VALIDATION
============================================================ */

function mcdaBuildTOPSISRequest() {
    const alternatives = mcdaValidateStringArray(
        mcdaParseJSON(
            "topsisAlternatives",
            "TOPSIS alternatives"
        ),
        "TOPSIS alternatives"
    );

    const criteria = mcdaValidateStringArray(
        mcdaParseJSON(
            "topsisCriteria",
            "TOPSIS criteria"
        ),
        "TOPSIS criteria"
    );

    const decisionMatrix = mcdaParseJSON(
        "topsisMatrix",
        "TOPSIS decision matrix"
    );

    const weights = mcdaParseJSON(
        "topsisWeights",
        "TOPSIS weights"
    );

    const criteriaTypes = mcdaParseJSON(
        "topsisTypes",
        "TOPSIS criterion types"
    );

    mcdaValidateNumericMatrix(
        decisionMatrix,
        alternatives.length,
        criteria.length,
        "TOPSIS decision matrix"
    );

    if (
        !Array.isArray(weights) ||
        weights.length !== criteria.length
    ) {
        throw new Error(
            `TOPSIS weights must contain exactly ${criteria.length} values.`
        );
    }

    if (
        !weights.every(weight =>
            typeof weight === "number" &&
            Number.isFinite(weight) &&
            weight > 0
        )
    ) {
        throw new Error(
            "Every TOPSIS weight must be a positive finite number."
        );
    }

    if (
        !Array.isArray(criteriaTypes) ||
        criteriaTypes.length !== criteria.length
    ) {
        throw new Error(
            `TOPSIS criterion types must contain exactly ${criteria.length} values.`
        );
    }

    const normalizedTypes = criteriaTypes.map(type =>
        typeof type === "string"
            ? type.trim().toLowerCase()
            : ""
    );

    if (
        !normalizedTypes.every(type =>
            type === "benefit" || type === "cost"
        )
    ) {
        throw new Error(
            'Criterion types must be either "benefit" or "cost".'
        );
    }

    const totalWeight = weights.reduce(
        (sum, weight) => sum + weight,
        0
    );

    if (totalWeight <= 0) {
        throw new Error(
            "The sum of TOPSIS weights must be greater than zero."
        );
    }

    return {
        alternatives,
        criteria,
        decision_matrix: decisionMatrix,
        weights,
        criteria_types: normalizedTypes
    };
}


/* ============================================================
   RESULT DISPLAY HELPERS
============================================================ */

function mcdaHumanizeKey(key) {
    return String(key)
        .replaceAll("_", " ")
        .replaceAll("-", " ")
        .replace(/\b\w/g, character => character.toUpperCase());
}

function mcdaFormatValue(value) {
    if (value === null || value === undefined) {
        return "—";
    }

    if (typeof value === "number") {
        return Number.isFinite(value)
            ? value.toLocaleString(undefined, {
                maximumFractionDigits: 6
            })
            : String(value);
    }

    if (typeof value === "boolean") {
        return value ? "Yes" : "No";
    }

    if (typeof value === "string") {
        return value;
    }

    if (Array.isArray(value)) {
        return value.map(item => {
            if (mcdaIsObject(item) || Array.isArray(item)) {
                return mcdaPrettyJSON(item);
            }

            return String(item);
        }).join(", ");
    }

    return mcdaPrettyJSON(value);
}


/* ============================================================
   GENERIC RESULT TABLE

   Renders arrays of objects or arrays of values without
   assuming a particular service output schema.
============================================================ */

function mcdaRenderArrayTable(array) {
    if (!Array.isArray(array) || array.length === 0) {
        return "";
    }

    const first = array[0];

    if (mcdaIsObject(first)) {
        const columns = [
            ...new Set(
                array.flatMap(item =>
                    mcdaIsObject(item)
                        ? Object.keys(item)
                        : []
                )
            )
        ];

        if (!columns.length) {
            return "";
        }

        const header = columns.map(column => `
            <th>${mcdaEscapeHTML(mcdaHumanizeKey(column))}</th>
        `).join("");

        const rows = array.map(item => `
            <tr>
                ${columns.map(column => `
                    <td>${mcdaEscapeHTML(
                        mcdaFormatValue(item?.[column])
                    )}</td>
                `).join("")}
            </tr>
        `).join("");

        return `
            <div class="table-responsive">
                <table class="table table-bordered table-hover align-middle">
                    <thead>
                        <tr>${header}</tr>
                    </thead>
                    <tbody>${rows}</tbody>
                </table>
            </div>
        `;
    }

    if (Array.isArray(first)) {
        const rows = array.map(row => `
            <tr>
                ${row.map(value => `
                    <td>${mcdaEscapeHTML(mcdaFormatValue(value))}</td>
                `).join("")}
            </tr>
        `).join("");

        return `
            <div class="table-responsive">
                <table class="table table-bordered table-hover align-middle">
                    <tbody>${rows}</tbody>
                </table>
            </div>
        `;
    }

    return `
        <div class="table-responsive">
            <table class="table table-bordered table-hover align-middle">
                <tbody>
                    ${array.map((value, index) => `
                        <tr>
                            <th>${index + 1}</th>
                            <td>${mcdaEscapeHTML(mcdaFormatValue(value))}</td>
                        </tr>
                    `).join("")}
                </tbody>
            </table>
        </div>
    `;
}


/* ============================================================
   GENERIC OBJECT RESULT DISPLAY
============================================================ */

function mcdaRenderObjectSummary(result) {
    if (!mcdaIsObject(result)) {
        if (Array.isArray(result)) {
            return mcdaRenderArrayTable(result);
        }

        return `
            <p class="small mb-0">
                ${mcdaEscapeHTML(mcdaFormatValue(result))}
            </p>
        `;
    }

    let html = "";

    for (const [key, value] of Object.entries(result)) {
        if (Array.isArray(value)) {
            const table = mcdaRenderArrayTable(value);

            if (table) {
                html += `
                    <div class="mt-3">
                        <strong class="small">
                            ${mcdaEscapeHTML(mcdaHumanizeKey(key))}
                        </strong>
                        ${table}
                    </div>
                `;
                continue;
            }
        }

        if (mcdaIsObject(value)) {
            html += `
                <div class="mt-3">
                    <strong class="small">
                        ${mcdaEscapeHTML(mcdaHumanizeKey(key))}
                    </strong>
                    <pre>${mcdaEscapeHTML(mcdaPrettyJSON(value))}</pre>
                </div>
            `;
            continue;
        }

        html += `
            <div class="d-flex justify-content-between align-items-start
                        gap-3 py-2 border-bottom">

                <span class="small text-secondary">
                    ${mcdaEscapeHTML(mcdaHumanizeKey(key))}
                </span>

                <strong class="small text-end">
                    ${mcdaEscapeHTML(mcdaFormatValue(value))}
                </strong>

            </div>
        `;
    }

    return html || `
        <p class="small text-secondary mb-0">
            No structured result fields were returned.
        </p>
    `;
}


/* ============================================================
   DISPLAY CALCULATION RESULT
============================================================ */

function mcdaDisplayResult(type, response) {
    const isAHP = type === "ahp";

    const resultContainer = mcdaElement(
        isAHP ? "ahpResult" : "topsisResult"
    );

    const output = mcdaElement(
        isAHP ? "ahpOutput" : "topsisOutput"
    );

    const structured = mcdaElement(
        isAHP
            ? "ahpStructuredResult"
            : "topsisStructuredResult"
    );

    if (!resultContainer || !output || !structured) {
        return;
    }

    const result = mcdaGetCalculationResult(response);

    output.textContent = mcdaPrettyJSON(response);

    structured.innerHTML = mcdaRenderObjectSummary(result);

    resultContainer.hidden = false;

    if (isAHP) {
        mcdaLastAHPResponse = response;
    } else {
        mcdaLastTOPSISResponse = response;
    }
}


/* ============================================================
   AHP CALCULATION
============================================================ */

async function mcdaRunAHP() {
    mcdaClearAlert();

    let payload;

    try {
        payload = mcdaBuildAHPRequest();
    } catch (error) {
        mcdaShowAlert(error.message, "error");
        return;
    }

    const buttonId = "runAHP";

    mcdaStartRequest(
        buttonId,
        "Calculating AHP..."
    );

    try {
        const response = await mcdaRequest(
            `${MCDA_BASE_URL}/mcda/ahp`,
            {
                method: "POST",
                body: JSON.stringify(payload)
            }
        );

        mcdaDisplayResult("ahp", response);

        mcdaShowAlert(
            "AHP criterion-weight calculation completed successfully.",
            "success"
        );

    } catch (error) {
        console.error("AHP calculation error:", error);

        mcdaHandleAPIError(
            error,
            "Unable to calculate AHP weights."
        );

    } finally {
        mcdaEndRequest(buttonId);
    }
}


/* ============================================================
   TOPSIS CALCULATION
============================================================ */

async function mcdaRunTOPSIS() {
    mcdaClearAlert();

    let payload;

    try {
        payload = mcdaBuildTOPSISRequest();
    } catch (error) {
        mcdaShowAlert(error.message, "error");
        return;
    }

    const buttonId = "runTOPSIS";

    mcdaStartRequest(
        buttonId,
        "Calculating TOPSIS..."
    );

    try {
        const response = await mcdaRequest(
            `${MCDA_BASE_URL}/mcda/topsis`,
            {
                method: "POST",
                body: JSON.stringify(payload)
            }
        );

        mcdaDisplayResult("topsis", response);

        mcdaShowAlert(
            "TOPSIS alternative-ranking calculation completed successfully.",
            "success"
        );

    } catch (error) {
        console.error("TOPSIS calculation error:", error);

        mcdaHandleAPIError(
            error,
            "Unable to calculate TOPSIS ranking."
        );

    } finally {
        mcdaEndRequest(buttonId);
    }
}


/* ============================================================
   API ERROR HANDLING
============================================================ */

function mcdaHandleAPIError(error, fallbackMessage) {
    if (error.status === 401) {
        mcdaShowAlert(
            "Authentication required. Please log in again.",
            "error"
        );
        return;
    }

    if (error.status === 403) {
        mcdaCanChangeCriteria = false;
        mcdaApplyPermissionUI();

        mcdaShowAlert(
            "Permission denied. Your role is not authorized to perform this MCDA calculation.",
            "error"
        );
        return;
    }

    if (error.status === 404) {
        mcdaShowAlert(
            "MCDA endpoint not found. Verify that the math-intelligence router is registered in the backend.",
            "error"
        );
        return;
    }

    if (error.status === 422) {
        mcdaShowAlert(
            error.message ||
            "The backend rejected the input. Verify the criteria, matrix dimensions and numeric values.",
            "error"
        );
        return;
    }

    if (error.status === 501) {
        mcdaShowAlert(
            "This MCDA operation is not implemented by the backend.",
            "error"
        );
        return;
    }

    mcdaShowAlert(
        error.message || fallbackMessage,
        "error"
    );
}


/* ============================================================
   RESET AHP EXAMPLE
============================================================ */

function mcdaResetAHP() {
    mcdaElement("ahpCriteria").value = `[
  "Person Match",
  "Vehicle Match",
  "Evidence Match"
]`;

    mcdaElement("ahpMatrix").value = `[
  [1, 3, 5],
  [0.333333, 1, 2],
  [0.2, 0.5, 1]
]`;

    mcdaSetHidden("ahpResult", true);
    mcdaLastAHPResponse = null;

    mcdaClearAlert();

    mcdaShowAlert(
        "AHP example values have been restored.",
        "info"
    );
}


/* ============================================================
   RESET TOPSIS EXAMPLE
============================================================ */

function mcdaResetTOPSIS() {
    mcdaElement("topsisAlternatives").value = `[
  "Case A",
  "Case B",
  "Case C"
]`;

    mcdaElement("topsisCriteria").value = `[
  "Person Match",
  "Vehicle Match",
  "Evidence Match"
]`;

    mcdaElement("topsisMatrix").value = `[
  [0.8, 0.7, 0.9],
  [0.6, 0.9, 0.7],
  [0.9, 0.6, 0.8]
]`;

    mcdaElement("topsisWeights").value = `[
  0.5,
  0.3,
  0.2
]`;

    mcdaElement("topsisTypes").value = `[
  "benefit",
  "benefit",
  "benefit"
]`;

    mcdaSetHidden("topsisResult", true);
    mcdaLastTOPSISResponse = null;

    mcdaClearAlert();

    mcdaShowAlert(
        "TOPSIS example values have been restored.",
        "info"
    );
}


/* ============================================================
   COPY RESULTS
============================================================ */

async function mcdaCopyResult(type) {
    const response = type === "ahp"
        ? mcdaLastAHPResponse
        : mcdaLastTOPSISResponse;

    if (!response) {
        mcdaShowAlert(
            "There is no calculation result to copy.",
            "info"
        );
        return;
    }

    const text = mcdaPrettyJSON(response);

    try {
        await navigator.clipboard.writeText(text);

        mcdaShowAlert(
            `${type.toUpperCase()} result copied to clipboard.`,
            "success"
        );

    } catch (error) {
        console.error("Clipboard error:", error);

        mcdaShowAlert(
            "Clipboard access is unavailable in this browser. Use the complete backend response section to copy the result manually.",
            "error"
        );
    }
}


/* ============================================================
   EVENT BINDING
============================================================ */

function mcdaBindEvents() {
    mcdaElement("runAHP")?.addEventListener(
        "click",
        mcdaRunAHP
    );

    mcdaElement("runTOPSIS")?.addEventListener(
        "click",
        mcdaRunTOPSIS
    );

    mcdaElement("resetAHP")?.addEventListener(
        "click",
        mcdaResetAHP
    );

    mcdaElement("resetTOPSIS")?.addEventListener(
        "click",
        mcdaResetTOPSIS
    );

    mcdaElement("refreshPermissionBtn")?.addEventListener(
        "click",
        async function () {
            mcdaClearAlert();
            await mcdaLoadPermissions();

            mcdaShowAlert(
                "Permission information refreshed. The backend will verify access when a calculation is submitted.",
                "info"
            );
        }
    );

    mcdaElement("copyAHPResult")?.addEventListener(
        "click",
        () => mcdaCopyResult("ahp")
    );

    mcdaElement("copyTOPSISResult")?.addEventListener(
        "click",
        () => mcdaCopyResult("topsis")
    );
}


/* ============================================================
   INITIALIZATION
============================================================ */

document.addEventListener("DOMContentLoaded", function () {
    mcdaBindEvents();
    mcdaApplyPermissionUI();
    mcdaLoadPermissions();
});
