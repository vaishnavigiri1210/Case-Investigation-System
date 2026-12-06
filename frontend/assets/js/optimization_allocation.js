
"use strict";

/*
 * INVESTIGATION TASK ALLOCATION
 *
 * ADMIN:
 *   Global workload, allocation activity, criteria and optimizer.
 *
 * STATION_OFFICER / CHIEF_OFFICER:
 *   Own-station task creation, workload and assignment activity.
 *
 * INVESTIGATOR:
 *   Own assigned tasks and completion submission.
 */

const OA_API = "/api/math-intelligence";

const OA_ENDPOINTS = {
    taskOptions: "/api/tasks/options",
    tasks: "/api/tasks",
    myTasks: "/api/tasks/my",
    overview: `${OA_API}/optimization`,
    workload: `${OA_API}/resource-allocation`,
    runOptimizer: "/api/allocation-optimizer/run",
    submitCompletion: id => `/api/tasks/${id}/submit-completion`
};

const OA_DEFAULT_CRITERIA = {
    max_tasks_per_investigator: 10,
    priority_weight: 60,
    deadline_weight: 40,
    allocation_strategy: "balanced"
};

const OA_ALLOWED_EXTENSIONS = [
    "pdf", "doc", "docx", "jpg", "jpeg", "png"
];

const OA_MAX_FILE_SIZE = 10 * 1024 * 1024;
const OA_MAX_FILES = 5;

const oaState = {
    profile: {},
    role: "",
    userId: null,
    stationId: null,
    stationName: "",

    tasks: [],
    workload: [],
    stations: [],
    firs: [],
    caseLinks: [],

    criteria: { ...OA_DEFAULT_CRITERIA },

    isAdmin: false,
    isChief: false,
    isInvestigator: false,

    loading: false,
    creatingTask: false,
    submittingCompletion: false
};


/* =========================================================
   INITIALIZATION
========================================================= */

document.addEventListener("DOMContentLoaded", initializeOptimizationPage);

async function initializeOptimizationPage() {
    bindOptimizationEvents();
    readSavedCriteria();
    readCurrentProfile();

    await loadProfileFromAPI();

    readCurrentProfile();
    applyRoleVisibility();
    applyCriteriaToForm();

    if (!oaState.role) {
        showAlert(
            "Unable to identify your account role. Please log in again.",
            "danger"
        );
        return;
    }

    await loadOptimizationDashboard();

    if (oaState.isChief) {
        await loadInitialTaskOptions();
    }
}


/* =========================================================
   PROFILE AND ROLE
========================================================= */

function readCurrentProfile() {
    const candidates = [
        window.currentUser,
        window.current_user,
        window.user,
        window.loggedInUser,
        window.authUser
    ];

    for (const item of candidates) {
        if (item && typeof item === "object") {
            oaState.profile = {
                ...oaState.profile,
                ...item
            };
        }
    }

    const keys = [
        "officer",
        "user",
        "current_user",
        "currentUser",
        "user_data",
        "profile",
        "auth_user"
    ];

    for (const key of keys) {
        const raw =
            sessionStorage.getItem(key) ||
            localStorage.getItem(key);

        if (!raw) continue;

        try {
            const parsed = JSON.parse(raw);

            if (parsed && typeof parsed === "object") {
                oaState.profile = {
                    ...oaState.profile,
                    ...(parsed.user || parsed.data || parsed)
                };
            }
        } catch (error) {
            console.warn("Unable to read saved profile:", error);
        }
    }

    const profile = oaState.profile;

    oaState.role = normalizeRole(firstValue(
        profile.role,
        profile.role_name,
        profile.user_role,
        profile.designation
    ));

    oaState.userId = firstValue(
        profile.id,
        profile.user_id,
        profile.officer_id
    );

    oaState.stationId = firstValue(
        profile.station_id,
        profile.police_station_id,
        profile.station?.id
    );

    oaState.stationName = firstValue(
        profile.station_name,
        profile.station?.station_name,
        profile.station?.name
    ) || "";

    oaState.isAdmin = oaState.role === "ADMIN";

    oaState.isChief = [
        "STATION_OFFICER",
        "CHIEF_OFFICER"
    ].includes(oaState.role);

    oaState.isInvestigator = oaState.role === "INVESTIGATOR";
}


async function loadProfileFromAPI() {
    try {
        const response = await oaRequest("/api/profile/me");
        const profile = asObject(unwrapResponse(response));

        oaState.profile = {
            ...oaState.profile,
            ...(profile.user || profile)
        };
    } catch (error) {
        console.warn("Profile API:", errorMessage(error));
    }
}


function normalizeRole(value) {
    return String(value || "")
        .trim()
        .toUpperCase()
        .replaceAll("-", "_")
        .replaceAll(" ", "_");
}


function applyRoleVisibility() {
    const admin = oaState.isAdmin;
    const chief = oaState.isChief;
    const investigator = oaState.isInvestigator;

    document.querySelectorAll("[data-admin-only]").forEach(element => {
        element.hidden = !admin;
    });

    document.querySelectorAll("[data-chief-only]").forEach(element => {
        element.hidden = !chief;
    });

    document.querySelectorAll("[data-investigator-only]").forEach(element => {
        element.hidden = !investigator;
    });

    document.querySelectorAll("[data-admin-or-chief]").forEach(element => {
        element.hidden = !(admin || chief);
    });

    const runButton = document.getElementById("runAnalysisBtn");
    if (runButton) runButton.hidden = !admin;

    const criteriaSection = document.getElementById("criteriaSection");
    if (criteriaSection) criteriaSection.hidden = !admin;

    const createSection = document.getElementById("taskCreationSection");
    if (createSection) createSection.hidden = !chief;

    const investigatorSection =
        document.getElementById("investigatorTasksSection");

    if (investigatorSection) {
        investigatorSection.hidden = !investigator;
    }
}


/* =========================================================
   AUTHENTICATION AND API
========================================================= */

function getToken() {
    return (
        sessionStorage.getItem("access_token") ||
        localStorage.getItem("access_token") ||
        sessionStorage.getItem("token") ||
        localStorage.getItem("token")
    );
}


function getTokenType() {
    return (
        sessionStorage.getItem("token_type") ||
        localStorage.getItem("token_type") ||
        "Bearer"
    );
}


async function oaRequest(url, options = {}) {
    const requestOptions = { ...options };
    const body = requestOptions.body;

    const isFormData = body instanceof FormData;

    const isJSONBody =
        body !== undefined &&
        body !== null &&
        !isFormData &&
        typeof body !== "string";

    const headers = {
        Accept: "application/json",
        ...(requestOptions.headers || {})
    };

    const token = getToken();

    if (token) {
        headers.Authorization = `${getTokenType()} ${token}`;
    }

    if (isJSONBody) {
        headers["Content-Type"] = "application/json";
        requestOptions.body = JSON.stringify(body);
    }

    // Browser must generate the multipart boundary.
    if (isFormData) {
        delete headers["Content-Type"];
        delete headers["content-type"];
    }

    const response = await fetch(url, {
        credentials: "same-origin",
        ...requestOptions,
        headers
    });

    if (response.status === 401) {
        throw new Error(
            "Your session has expired. Please log in again."
        );
    }

    if (response.status === 403) {
        throw new Error(
            "You are not authorized to perform this operation."
        );
    }

    const contentType = response.headers.get("content-type") || "";

    if (!contentType.includes("application/json")) {
        const message = await response.text();

        throw new Error(
            message || `Invalid server response (${response.status}).`
        );
    }

    const payload = await response.json();

    if (!response.ok || payload?.success === false) {
        const detail =
            payload?.detail ||
            payload?.message ||
            "Request failed.";

        throw new Error(
            typeof detail === "string"
                ? detail
                : JSON.stringify(detail)
        );
    }

    return payload;
}


function unwrapResponse(payload) {
    if (
        payload &&
        typeof payload === "object" &&
        !Array.isArray(payload) &&
        payload.data !== undefined &&
        payload.data !== null
    ) {
        return payload.data;
    }

    return payload;
}


/* =========================================================
   EVENT BINDINGS
========================================================= */

function bindOptimizationEvents() {
    document.getElementById("refreshBtn")
        ?.addEventListener("click", loadOptimizationDashboard);

    document.getElementById("runAnalysisBtn")
        ?.addEventListener("click", generateRecommendations);

    document.getElementById("taskCreationForm")
        ?.addEventListener("submit", createNewTask);

    document.getElementById("taskStation")
        ?.addEventListener("change", loadTaskOptionsForSelectedStation);

    document.getElementById("taskCategory")
        ?.addEventListener("change", handleTaskCategoryChange);

    document.getElementById("saveCriteriaBtn")
        ?.addEventListener("click", applyCriteria);

    document.getElementById("resetCriteriaBtn")
        ?.addEventListener("click", resetCriteria);

    document.getElementById("resetTaskFormBtn")
        ?.addEventListener("click", () => {
            setTimeout(() => {
                handleTaskCategoryChange();

                if (oaState.isChief) {
                    loadTaskOptionsForSelectedStation();
                }
            }, 0);
        });

    // One completion button handler.
    document.addEventListener("click", event => {
        const button = event.target.closest(
            "[data-action='complete-task']"
        );

        if (!button) return;

        const taskId = button.dataset.taskId;

        if (taskId) {
            openCompletionModal(taskId);
        }
    });

    // One completion form handler.
    document.addEventListener("submit", event => {
        if (event.target.id === "oaCompletionForm") {
            submitTaskCompletion(event);
        }
    });

    document.addEventListener("keydown", event => {
        if (event.key === "Escape") {
            closeCompletionModal();
        }
    });
}


/* =========================================================
   LOAD DASHBOARD
========================================================= */

async function loadOptimizationDashboard() {
    if (oaState.loading) return;

    oaState.loading = true;
    setLoading(true);
    clearAlert();

    try {
        const taskURL = oaState.isInvestigator
            ? `${OA_ENDPOINTS.myTasks}?skip=0&limit=500`
            : `${OA_ENDPOINTS.tasks}?skip=0&limit=500`;

        const requests = [
            oaRequest(taskURL)
        ];

        if (!oaState.isInvestigator) {
            requests.push(
                oaRequest(OA_ENDPOINTS.overview),
                oaRequest(OA_ENDPOINTS.workload)
            );
        }

        const results = await Promise.allSettled(requests);
        const errors = [];

        if (results[0].status === "fulfilled") {
            normalizeTasks(unwrapResponse(results[0].value));
        } else {
            oaState.tasks = [];
            errors.push(
                "Tasks: " + errorMessage(results[0].reason)
            );
        }

        if (!oaState.isInvestigator) {
            if (results[1]?.status === "fulfilled") {
                normalizeOverview(unwrapResponse(results[1].value));
            } else {
                errors.push(
                    "Overview: " + errorMessage(results[1]?.reason)
                );
            }

            if (results[2]?.status === "fulfilled") {
                normalizeWorkload(unwrapResponse(results[2].value));
            } else {
                oaState.workload = [];
                errors.push(
                    "Workload: " + errorMessage(results[2]?.reason)
                );
            }
        } else {
            oaState.workload = [];
        }

        applyRoleDataScope();
        renderDashboard();

        if (errors.length) {
            showAlert(errors.join(" | "), "warning");
        }

    } catch (error) {
        console.error("Dashboard loading error:", error);
        showAlert(errorMessage(error), "danger");
    } finally {
        oaState.loading = false;
        setLoading(false);
    }
}


function applyRoleDataScope() {
    // Admin is allowed to see the global dataset.
    if (oaState.isAdmin) return;

    // Chief Officer: restrict displayed records to own station.
    if (oaState.isChief) {
        oaState.workload = oaState.workload.filter(row => {
            const rowStationId = getStationId(row);

            if (
                rowStationId !== null &&
                oaState.stationId !== null
            ) {
                return Number(rowStationId) ===
                    Number(oaState.stationId);
            }

            const rowStationName = getStationName(row);

            return Boolean(
                rowStationName &&
                oaState.stationName &&
                rowStationName.toLowerCase() ===
                    oaState.stationName.toLowerCase()
            );
        });

        oaState.tasks = oaState.tasks.filter(task => {
            const taskStationId = getStationId(task);

            if (
                taskStationId !== null &&
                oaState.stationId !== null
            ) {
                return Number(taskStationId) ===
                    Number(oaState.stationId);
            }

            const taskStationName = getStationName(task);

            return Boolean(
                taskStationName &&
                oaState.stationName &&
                taskStationName.toLowerCase() ===
                    oaState.stationName.toLowerCase()
            );
        });
    }

    /*
     * Investigator data comes from /api/tasks/my.
     * The backend MUST return only tasks assigned to the logged-in
     * investigator. If assignment IDs are present, verify them here too.
     */
    if (oaState.isInvestigator) {
        oaState.tasks = oaState.tasks.filter(task => {
            const assignedId = firstValue(
                task.assigned_to,
                task.assigned_investigator?.id,
                task.assigned_investigator?.user_id,
                task.assigned_user?.id,
                task.assigned_user?.user_id
            );

            // Trust the already-scoped /my endpoint if the API omits
            // assignment identity fields.
            if (assignedId === null || oaState.userId === null) {
                return true;
            }

            return Number(assignedId) === Number(oaState.userId);
        });
    }
}


/* =========================================================
   NORMALIZE API RESPONSES
========================================================= */

function normalizeOverview(data) {
    data = asObject(data);

    const criteria = firstObject(
        data.criteria,
        data.current_criteria
    );

    if (Object.keys(criteria).length) {
        oaState.criteria = {
            ...oaState.criteria,
            ...criteria
        };

        applyCriteriaToForm();
    }

    const workload = findArray(data, [
        "workload",
        "investigator_workload",
        "investigator_workloads",
        "workload_summary",
        "investigators"
    ]);

    if (workload) {
        oaState.workload = workload;
    }
}


function normalizeWorkload(data) {
    if (Array.isArray(data)) {
        oaState.workload = data;
        return;
    }

    data = asObject(data);

    oaState.workload = findArray(data, [
        "workload",
        "investigator_workload",
        "investigator_workloads",
        "workload_summary",
        "investigators",
        "resource_utilization",
        "items",
        "results"
    ]) || [];
}


function normalizeTasks(data) {
    if (Array.isArray(data)) {
        oaState.tasks = data;
        return;
    }

    data = asObject(data);

    oaState.tasks = findArray(data, [
        "items",
        "tasks",
        "records",
        "results"
    ]) || [];
}


function renderDashboard() {
    renderKPIs();

    if (oaState.isAdmin || oaState.isChief) {
        renderWorkload();
        renderUnassignedTasks();
        renderCompletedTasks();
        renderRecentAssignmentActivity();
    }

    if (oaState.isInvestigator) {
        renderInvestigatorTasks();
    }
}


/* =========================================================
   KPI CALCULATIONS
========================================================= */

function normalizeStatus(value) {
    return String(value || "")
        .trim()
        .toUpperCase()
        .replaceAll("-", "_")
        .replaceAll(" ", "_");
}


function isFinishedTask(task) {
    return [
        "COMPLETED",
        "CANCELLED"
    ].includes(normalizeStatus(task.status));
}


function isActiveTask(task) {
    return !isFinishedTask(task);
}


function isAssignedTask(task) {
    const assignedUser =
        task.assigned_investigator ||
        task.assigned_user;

    return (
        task.assigned_to !== null &&
        task.assigned_to !== undefined &&
        task.assigned_to !== ""
    ) || Boolean(
        assignedUser &&
        (assignedUser.id || assignedUser.user_id)
    );
}


function renderKPIs() {
    const unassigned = oaState.tasks.filter(task =>
        !isAssignedTask(task) && isActiveTask(task)
    );

    const activeAssigned = oaState.tasks.filter(task =>
        isAssignedTask(task) && isActiveTask(task)
    );

    setText("pendingTasks", formatNumber(unassigned.length));
    setText("unassignedCount", `${unassigned.length} task(s)`);
    setText("activeAssignedTasks", formatNumber(activeAssigned.length));
    setText("totalInvestigators", formatNumber(oaState.workload.length));
}


/* =========================================================
   INVESTIGATOR WORKLOAD
========================================================= */

function renderWorkload() {
    const tbody = document.getElementById("workloadTableBody");
    if (!tbody) return;

    const rows = oaState.workload;

    setText(
        "workloadCount",
        `${rows.length} investigator${rows.length === 1 ? "" : "s"}`
    );

    if (!rows.length) {
        tbody.innerHTML = `
            <tr>
                <td colspan="7" class="text-center text-secondary py-4">
                    No investigator workload records were returned by the server.
                </td>
            </tr>`;
        return;
    }

    tbody.innerHTML = rows.map(row => {
        const id = firstValue(
            row.investigator_id,
            row.user_id,
            row.officer_id,
            row.id
        );

        const name = firstValue(
            row.investigator_name,
            row.full_name,
            row.name,
            row.user_name
        ) || `Investigator #${id ?? "—"}`;

        const station = getStationName(row) || "—";

        const total = getTotalTasks(row);
        const active = getActiveTasks(row);
        const completed = getCompletedTasks(row);
        const high = getHighPriorityTasks(row);
        const resourceCapacity = getCapacity(row);

        const workloadTarget = readNumber(
            row.workload_target,
            row.max_tasks_per_investigator,
            oaState.criteria.max_tasks_per_investigator
        ) || 10;

        const percentage = workloadTarget > 0
            ? (active / workloadTarget) * 100
            : 0;

        const capacityHTML = `
            <div class="oa-capacity-number">
                ${resourceCapacity === null
                    ? "—"
                    : formatNumber(resourceCapacity)}
            </div>

            <div class="oa-progress">
                <div style="width:${Math.min(100, percentage).toFixed(1)}%"></div>
            </div>

            <div class="oa-muted mt-1">
                ${percentage.toFixed(1)}% · ${active}/${workloadTarget}
            </div>
        `;

        return `
            <tr>
                <td>
                    <strong>${escapeHTML(name)}</strong>
                    <div class="oa-muted">
                        ID: ${escapeHTML(id ?? "—")}
                    </div>
                </td>

                <td>${escapeHTML(station)}</td>
                <td>${formatNumber(total)}</td>
                <td>${formatNumber(active)}</td>
                <td>${formatNumber(completed)}</td>
                <td>${formatNumber(high)}</td>
                <td>${capacityHTML}</td>
            </tr>`;
    }).join("");
}


function getTotalTasks(row) {
    const value = readNumber(
        row.total_tasks,
        row.total_task_count,
        row.total_count,
        row.assigned_tasks_count,
        row.task_count,
        row.total_assigned_tasks
    );

    if (value !== null) return value;

    const taskList = getTaskArray(row);

    if (taskList) return taskList.length;

    return getActiveTasks(row) + getCompletedTasks(row);
}


function getActiveTasks(row) {
    const value = readNumber(
        row.active_tasks,
        row.active_task_count,
        row.pending_tasks,
        row.in_progress_tasks,
        row.open_tasks,
        row.current_tasks
    );

    if (value !== null) return value;

    const taskList = getTaskArray(row);

    return taskList
        ? taskList.filter(isActiveTask).length
        : 0;
}


function getCompletedTasks(row) {
    const value = readNumber(
        row.completed_tasks,
        row.tasks_completed,
        row.completed_count,
        row.completed_task_count
    );

    if (value !== null) return value;

    const taskList = getTaskArray(row);

    return taskList
        ? taskList.filter(task =>
            normalizeStatus(task.status) === "COMPLETED"
        ).length
        : 0;
}


function getHighPriorityTasks(row) {
    const value = readNumber(
        row.high_priority_tasks,
        row.urgent_tasks,
        row.high_priority_count
    );

    if (value !== null) return value;

    const taskList = getTaskArray(row);

    return taskList
        ? taskList.filter(task =>
            ["HIGH", "URGENT"].includes(
                normalizeStatus(task.priority)
            )
        ).length
        : 0;
}


function getCapacity(row) {
    return readNumber(
        row.capacity,
        row.resource_capacity,
        row.task_capacity,
        row.max_tasks
    );
}


function getTaskArray(row) {
    for (const key of [
        "tasks",
        "assigned_task_list",
        "task_details",
        "active_task_list"
    ]) {
        if (Array.isArray(row[key])) {
            return row[key];
        }
    }

    return null;
}


/* =========================================================
   UNASSIGNED TASKS
========================================================= */

function renderUnassignedTasks() {
    const tbody = document.getElementById("unassignedTasksBody");
    if (!tbody) return;

    const rows = oaState.tasks.filter(task =>
        !isAssignedTask(task) && isActiveTask(task)
    );

    setText("unassignedCount", `${rows.length} task(s)`);

    if (!rows.length) {
        tbody.innerHTML = `
            <tr>
                <td colspan="6" class="text-center text-secondary py-4">
                    No unassigned tasks are available.
                </td>
            </tr>`;
        return;
    }

    tbody.innerHTML = rows.map(task => {
        const fir = asObject(task.related_fir);

        const firNumber = firstValue(
            task.fir_number,
            fir.fir_number,
            task.related_fir_id
                ? `FIR ID ${task.related_fir_id}`
                : "General Task"
        );

        return `
            <tr>
                <td>
                    <strong>
                        ${escapeHTML(task.task_title || "Untitled Task")}
                    </strong>
                    <div class="oa-muted">
                        Task #${escapeHTML(task.id)}
                    </div>
                </td>

                <td>${escapeHTML(firNumber)}</td>
                <td>${escapeHTML(getStationName(task) || "—")}</td>
                <td>${priorityBadge(task.priority)}</td>
                <td>${formatDate(task.due_date)}</td>
                <td>${statusBadge(task.status || "UNASSIGNED")}</td>
            </tr>`;
    }).join("");
}


/* =========================================================
   COMPLETED TASKS — ADMIN AND CHIEF
========================================================= */

function renderCompletedTasks() {
    const container = document.getElementById(
        "completedTasksContainer"
    );

    if (!container) return;

    const completedTasks = oaState.tasks
        .filter(task =>
            normalizeStatus(task.status) === "COMPLETED"
        )
        .sort((a, b) => {
            const dateA = new Date(
                a.completed_at || a.updated_at || 0
            ).getTime();

            const dateB = new Date(
                b.completed_at || b.updated_at || 0
            ).getTime();

            return dateB - dateA;
        });

    setText("completedTasksCount", completedTasks.length);

    if (!completedTasks.length) {
        container.innerHTML = `
            <div class="oa-empty">
                No completed tasks available.
            </div>`;
        return;
    }

    container.innerHTML = completedTasks.map(task => {
        const investigator = asObject(
            task.assigned_investigator ||
            task.assigned_user ||
            task.investigator
        );

        const investigatorName = firstValue(
            investigator.full_name,
            investigator.name,
            task.investigator_name,
            task.assigned_to_name
        ) || (
            task.assigned_to
                ? `Investigator #${task.assigned_to}`
                : "Investigator details unavailable"
        );

        const completedAt = firstValue(
            task.completed_at,
            task.completion_date,
            task.submitted_at
        );

        const remarks = firstValue(
            task.completion_remarks,
            task.remarks
        );

        return `
            <article class="oa-activity-card mb-3">
                <div class="oa-activity-main">
                    <div>
                        <div class="oa-task-title">
                            ${escapeHTML(
                                task.task_title || "Investigation Task"
                            )}
                        </div>

                        <div class="oa-task-meta">
                            <span>Task #${escapeHTML(task.id)}</span>
                            <span>${escapeHTML(getStationName(task) || "—")}</span>
                            <span>Completed By: ${escapeHTML(investigatorName)}</span>
                            <span>
                                Completed On:
                                ${escapeHTML(
                                    completedAt
                                        ? formatDate(completedAt)
                                        : "—"
                                )}
                            </span>
                        </div>
                    </div>

                    <div class="oa-activity-status">
                        ${priorityBadge(task.priority)}
                        ${statusBadge("COMPLETED")}
                    </div>
                </div>

                <div class="mt-3 p-3 rounded"
                     style="background:rgba(25,135,84,.08);">
                    <strong class="text-success">
                        Completion Remarks
                    </strong>

                    <div class="mt-1">
                        ${escapeHTML(
                            remarks || "No completion remarks provided."
                        )}
                    </div>
                </div>
            </article>`;
    }).join("");
}


/* =========================================================
   RECENT ASSIGNMENT ACTIVITY
========================================================= */

function renderRecentAssignmentActivity() {
    const container = document.getElementById(
        "recommendationsContainer"
    );

    if (!container) return;

    const rows = oaState.tasks
        .filter(task => {
            const status = normalizeStatus(task.status);

            if (status === "CANCELLED") return false;

            return isAssignedTask(task) || isActiveTask(task);
        })
        .sort((a, b) => {
            const dateA = new Date(
                a.completed_at ||
                a.updated_at ||
                a.assigned_at ||
                a.created_at ||
                0
            ).getTime();

            const dateB = new Date(
                b.completed_at ||
                b.updated_at ||
                b.assigned_at ||
                b.created_at ||
                0
            ).getTime();

            return dateB - dateA;
        });

    setText("allocationStatus", `${rows.length} task record(s)`);

    if (!rows.length) {
        container.innerHTML = `
            <div class="oa-empty">
                No assignment activity is available yet.
            </div>`;
        return;
    }

    container.innerHTML = rows.map(task => {
        const status = normalizeStatus(task.status);
        const completed = status === "COMPLETED";
        const assigned = isAssignedTask(task);

        const investigator = asObject(
            task.assigned_investigator ||
            task.assigned_user ||
            task.investigator
        );

        const investigatorName = firstValue(
            investigator.full_name,
            investigator.name,
            investigator.username,
            task.investigator_name,
            task.assigned_investigator_name,
            task.assigned_to_name
        );

        const assignedLabel = assigned
            ? (investigatorName || "Assigned investigator")
            : "Awaiting eligible investigator";

        const assignmentDate = firstValue(
            task.assigned_at,
            task.created_at,
            task.updated_at
        );

        const completedAt = firstValue(
            task.completed_at,
            task.completion_date,
            task.submitted_at
        );

        const completionRemarks = firstValue(
            task.completion_remarks,
            task.remarks
        );

        const stationName =
            getStationName(task) || "Station details unavailable";

        return `
            <article class="oa-activity-card">
                <div class="oa-activity-main">
                    <div>
                        <div class="oa-task-title">
                            ${escapeHTML(
                                task.task_title || "Untitled Task"
                            )}
                        </div>

                        <div class="oa-task-meta">
                            <span>Task #${escapeHTML(task.id)}</span>
                            <span>${escapeHTML(stationName)}</span>
                            <span>
                                ${escapeHTML(
                                    task.required_skill || "Skill not specified"
                                )}
                            </span>
                            <span>${escapeHTML(assignedLabel)}</span>
                            <span>
                                Created / Assigned:
                                ${formatDate(assignmentDate)}
                            </span>
                        </div>
                    </div>

                    <div class="oa-activity-status">
                        ${priorityBadge(task.priority)}
                        ${statusBadge(task.status || "UNASSIGNED")}
                    </div>
                </div>

                ${
                    completed
                        ? `
                            <div class="mt-3 p-3 rounded"
                                 style="background:rgba(25,135,84,.08);">
                                <div class="fw-semibold text-success mb-2">
                                    <i class="bi bi-check-circle-fill me-1"></i>
                                    Task Completed
                                </div>

                                <div class="small mb-2">
                                    <strong>Completed By:</strong>
                                    ${escapeHTML(assignedLabel)}
                                </div>

                                <div class="small mb-2">
                                    <strong>Completion Date:</strong>
                                    ${escapeHTML(
                                        completedAt
                                            ? formatDate(completedAt)
                                            : "Not provided by server"
                                    )}
                                </div>

                                <div class="small">
                                    <strong>Completion Remarks:</strong>
                                    <div class="mt-1">
                                        ${escapeHTML(
                                            completionRemarks ||
                                            "No completion remarks provided."
                                        )}
                                    </div>
                                </div>
                            </div>`
                        : ""
                }
            </article>`;
    }).join("");
}


/* =========================================================
   INVESTIGATOR TASKS
========================================================= */

function renderInvestigatorTasks() {
    const container = document.getElementById(
        "investigatorTasksContainer"
    );

    if (!container) return;

    const rows = oaState.tasks;

    if (!rows.length) {
        container.innerHTML = `
            <div class="oa-empty">
                <i class="bi bi-clipboard2-check"></i>
                No tasks are currently assigned to you.
            </div>`;
        return;
    }

    container.innerHTML = rows.map(task => {
        const status = normalizeStatus(task.status);
        const completed = status === "COMPLETED";
        const cancelled = status === "CANCELLED";
        const canComplete = !completed && !cancelled;

        const completedAt = firstValue(
            task.completed_at,
            task.completion_date,
            task.submitted_at
        );

        const completionRemarks = firstValue(
            task.completion_remarks,
            task.remarks
        );

        const doneButton = canComplete
            ? `
                <button type="button"
                        class="btn btn-success btn-sm oa-done-btn"
                        data-action="complete-task"
                        data-task-id="${escapeHTML(task.id)}">
                    <i class="bi bi-check2-circle me-1"></i>
                    Done
                </button>`
            : "";

        return `
            <article class="oa-task-card">
                <div class="d-flex justify-content-between align-items-start flex-wrap gap-2">
                    <div>
                        <div class="oa-muted">
                            TASK #${escapeHTML(task.id)}
                        </div>

                        <div class="oa-task-title">
                            ${escapeHTML(
                                task.task_title || "Investigation Task"
                            )}
                        </div>
                    </div>

                    ${statusBadge(task.status)}
                </div>

                <p class="oa-task-description">
                    ${escapeHTML(
                        task.task_description || "No description provided."
                    )}
                </p>

                <div class="oa-task-meta">
                    <span>
                        Priority: ${escapeHTML(task.priority || "—")}
                    </span>

                    <span>Deadline: ${formatDate(task.due_date)}</span>

                    <span>
                        Required Skill:
                        ${escapeHTML(task.required_skill || "—")}
                    </span>

                    <span>
                        Station:
                        ${escapeHTML(getStationName(task) || "—")}
                    </span>
                </div>

                ${
                    completed
                        ? `
                            <div class="mt-3 p-3 rounded"
                                 style="background:rgba(25,135,84,.08);">
                                <div class="fw-semibold text-success mb-2">
                                    <i class="bi bi-check-circle-fill me-1"></i>
                                    Task Completed Successfully
                                </div>

                                <div class="small mb-2">
                                    <strong>Completed On:</strong>
                                    ${escapeHTML(
                                        completedAt
                                            ? formatDate(completedAt)
                                            : "Not provided by server"
                                    )}
                                </div>

                                <div class="small">
                                    <strong>Completion Remarks:</strong>
                                    <div class="mt-1">
                                        ${escapeHTML(
                                            completionRemarks ||
                                            "No completion remarks provided."
                                        )}
                                    </div>
                                </div>
                            </div>`
                        : ""
                }

                <div class="oa-task-card-footer">
                    <span class="oa-muted">
                        ${
                            completed
                                ? "Completion submitted"
                                : cancelled
                                    ? "Task cancelled"
                                    : "Assigned to you"
                        }
                    </span>

                    ${doneButton}
                </div>
            </article>`;
    }).join("");
}


/* =========================================================
   CHIEF OFFICER: TASK OPTIONS
========================================================= */

async function loadInitialTaskOptions() {
    if (!oaState.isChief) return;

    try {
        const raw = await oaRequest(OA_ENDPOINTS.taskOptions);
        const data = asObject(unwrapResponse(raw));

        oaState.stations = asArray(data.stations);

        const stationSelect = document.getElementById("taskStation");
        if (!stationSelect) return;

        populateSelect(
            stationSelect,
            oaState.stations,
            "Select station",
            station => ({
                value: station.id,
                label: [
                    station.station_code,
                    station.station_name,
                    station.district
                ].filter(Boolean).join(" — ")
            })
        );

        const selectedStationId = firstValue(
            data.selected_station_id,
            oaState.stationId
        );

        // Chief must not create tasks for another station.
        stationSelect.disabled = true;

        if (selectedStationId !== null) {
            stationSelect.value = String(selectedStationId);
        }

        if (stationSelect.value) {
            await loadTaskOptionsForSelectedStation();
        } else {
            clearDependentTaskOptions();

            showAlert(
                "Your station is not available in task options.",
                "warning"
            );
        }

    } catch (error) {
        showAlert(
            "Unable to load task options: " + errorMessage(error),
            "danger"
        );
    }
}


async function loadTaskOptionsForSelectedStation() {
    if (!oaState.isChief) return;

    const stationId =
        document.getElementById("taskStation")?.value;

    if (!stationId) {
        clearDependentTaskOptions();
        return;
    }

    try {
        const raw = await oaRequest(
            `${OA_ENDPOINTS.taskOptions}?station_id=${encodeURIComponent(stationId)}`
        );

        const data = asObject(unwrapResponse(raw));

        oaState.firs = asArray(data.firs);
        oaState.caseLinks = asArray(data.case_links);

        populateSelect(
            document.getElementById("requiredSkill"),
            asArray(data.required_skills),
            "Select required skill",
            skill => ({
                value: typeof skill === "string" ? skill : skill.name,
                label: typeof skill === "string" ? skill : skill.name
            })
        );

        populateSelect(
            document.getElementById("relatedFir"),
            oaState.firs,
            "General Task — No FIR linked",
            fir => ({
                value: fir.id,
                label: `${fir.fir_number || `FIR #${fir.id}`} — ${fir.title || "Untitled FIR"}`
            })
        );

        populateSelect(
            document.getElementById("relatedCaseLink"),
            oaState.caseLinks,
            "No case link",
            link => ({
                value: link.id,
                label: link.label || `Case Link #${link.id}`
            })
        );

        handleTaskCategoryChange();

    } catch (error) {
        clearDependentTaskOptions();

        showAlert(
            "Unable to load station task options: " + errorMessage(error),
            "danger"
        );
    }
}


function clearDependentTaskOptions() {
    populateSelect(
        document.getElementById("relatedFir"),
        [],
        "General Task — No FIR linked"
    );

    populateSelect(
        document.getElementById("relatedCaseLink"),
        [],
        "No case link"
    );

    populateSelect(
        document.getElementById("requiredSkill"),
        [],
        "Select required skill"
    );

    oaState.firs = [];
    oaState.caseLinks = [];
}


function handleTaskCategoryChange() {
    const category =
        document.getElementById("taskCategory")?.value || "GENERAL";

    const field = document.getElementById("caseLinkField");
    const caseLink = document.getElementById("relatedCaseLink");

    const showCaseLink =
        category === "CROSS_STATION_COORDINATION";

    if (field) {
        field.hidden = !showCaseLink;
    }

    if (!showCaseLink && caseLink) {
        caseLink.value = "";
    }
}


/* =========================================================
   CREATE TASK — CHIEF OFFICER ONLY
========================================================= */

async function createNewTask(event) {
    event.preventDefault();

    if (!oaState.isChief || oaState.creatingTask) {
        showAlert(
            "Only the Chief Officer can create investigation tasks.",
            "danger"
        );
        return;
    }

    const title =
        document.getElementById("taskTitle")?.value.trim();

    const stationId = Number(
        document.getElementById("taskStation")?.value
    );

    const category =
        document.getElementById("taskCategory")?.value || "GENERAL";

    const firValue =
        document.getElementById("relatedFir")?.value;

    const caseLinkValue =
        document.getElementById("relatedCaseLink")?.value;

    const priority =
        document.getElementById("taskPriority")?.value || "MEDIUM";

    const dueDateValue =
        document.getElementById("taskDueDate")?.value;

    const description =
        document.getElementById("taskDescription")?.value.trim() || null;

    const requiredSkill =
        document.getElementById("requiredSkill")?.value.trim();

    const estimated = optionalNumber("estimatedDuration");
    const minimum = optionalNumber("minDuration");
    const maximum = optionalNumber("maxDuration");

    if (!title || title.length < 3) {
        showAlert(
            "Enter a task title with at least 3 characters.",
            "warning"
        );
        return;
    }

    if (!Number.isInteger(stationId) || stationId <= 0) {
        showAlert("Select a valid police station.", "warning");
        return;
    }

    if (
        oaState.stationId !== null &&
        Number(stationId) !== Number(oaState.stationId)
    ) {
        showAlert(
            "You can create tasks only for your own station.",
            "danger"
        );
        return;
    }

    if (!requiredSkill) {
        showAlert(
            "Select the exact required investigator skill.",
            "warning"
        );
        return;
    }

    if (
        [estimated, minimum, maximum].some(
            value => value !== null && value <= 0
        )
    ) {
        showAlert(
            "Duration values must be greater than zero.",
            "warning"
        );
        return;
    }

    if (minimum !== null && maximum !== null && minimum > maximum) {
        showAlert(
            "Minimum duration cannot exceed maximum duration.",
            "warning"
        );
        return;
    }

    if (estimated !== null && minimum !== null && estimated < minimum) {
        showAlert(
            "Estimated duration cannot be below minimum duration.",
            "warning"
        );
        return;
    }

    if (estimated !== null && maximum !== null && estimated > maximum) {
        showAlert(
            "Estimated duration cannot exceed maximum duration.",
            "warning"
        );
        return;
    }

    if (
        category === "CROSS_STATION_COORDINATION" &&
        !caseLinkValue
    ) {
        showAlert(
            "Select a related case link for cross-station coordination.",
            "warning"
        );
        return;
    }

    let dueDateISO = null;

    if (dueDateValue) {
        const parsedDate = new Date(dueDateValue);

        if (
            Number.isNaN(parsedDate.getTime()) ||
            parsedDate <= new Date()
        ) {
            showAlert(
                "Enter a valid future task deadline.",
                "warning"
            );
            return;
        }

        dueDateISO = parsedDate.toISOString();
    }

    const payload = {
        task_title: title,
        task_description: description,
        task_category: category,
        related_fir_id: firValue ? Number(firValue) : null,
        related_case_link_id: caseLinkValue
            ? Number(caseLinkValue)
            : null,
        assigned_station_id: stationId,
        priority,
        due_date: dueDateISO,
        estimated_duration_days: estimated,
        min_duration_days: minimum,
        max_duration_days: maximum,
        required_skill: requiredSkill
    };

    oaState.creatingTask = true;
    setTaskFormLoading(true);
    clearAlert();

    try {
        const raw = await oaRequest(OA_ENDPOINTS.tasks, {
            method: "POST",
            body: payload
        });

        const response = asObject(unwrapResponse(raw));
        const task = asObject(
            response.task || response.item || response
        );

        const investigator = asObject(
            response.assigned_investigator ||
            task.assigned_investigator ||
            task.assigned_user
        );

        const assignedTo = firstValue(
            task.assigned_to,
            response.assigned_to,
            investigator.id,
            investigator.user_id
        );

        const status = normalizeStatus(
            firstValue(task.status, response.status)
        );

        if (
            assignedTo !== null &&
            ["ASSIGNED", "IN_PROGRESS"].includes(status)
        ) {
            const name = firstValue(
                investigator.full_name,
                investigator.name
            ) || `Investigator #${assignedTo}`;

            showAlert(
                `Task #${task.id || response.task_id} created and assigned to ${name}.`,
                "success"
            );
        } else {
            showAlert(
                `Task #${task.id || response.task_id} created. No eligible investigator was available, so the task remains unassigned.`,
                "warning"
            );
        }

        const stationSelect =
            document.getElementById("taskStation");

        const selectedStation = stationSelect?.value;

        document.getElementById("taskCreationForm")?.reset();

        // Keep the Chief's station selected after form reset.
        if (stationSelect && selectedStation) {
            stationSelect.value = selectedStation;
        }

        handleTaskCategoryChange();

        await loadOptimizationDashboard();
        await loadTaskOptionsForSelectedStation();

    } catch (error) {
        console.error("Task creation failed:", error);

        showAlert(
            "Task creation failed: " + errorMessage(error),
            "danger"
        );
    } finally {
        oaState.creatingTask = false;
        setTaskFormLoading(false);
    }
}


function optionalNumber(id) {
    const value = document.getElementById(id)?.value;

    if (value === "" || value === null || value === undefined) {
        return null;
    }

    const number = Number(value);

    return Number.isFinite(number) ? number : null;
}


function setTaskFormLoading(loading) {
    const button = document.getElementById("createTaskBtn");
    if (!button) return;

    button.disabled = loading || !oaState.isChief;

    button.innerHTML = loading
        ? `<span class="spinner-border spinner-border-sm me-1"></span> Creating and Assigning...`
        : `<i class="bi bi-lightning-charge-fill me-1"></i>Create & Auto-Allocate Task`;
}


/* =========================================================
   COMPLETION MODAL — INVESTIGATOR ONLY
========================================================= */

function ensureCompletionModal() {
    let modal = document.getElementById("oaCompletionModal");

    if (modal) return modal;

    modal = document.createElement("div");
    modal.id = "oaCompletionModal";
    modal.className = "oa-modal";
    modal.setAttribute("aria-hidden", "true");

    modal.innerHTML = `
        <div class="oa-modal-backdrop" data-close-completion></div>

        <div class="oa-modal-dialog" role="dialog"
             aria-modal="true" aria-labelledby="oaCompletionTitle">

            <div class="oa-modal-header">
                <div>
                    <span class="oa-modal-eyebrow">TASK SUBMISSION</span>
                    <h3 id="oaCompletionTitle">
                        Complete Investigation Task
                    </h3>
                    <p>
                        Enter the work completed and submit your records.
                    </p>
                </div>

                <button type="button"
                        class="oa-modal-close"
                        data-close-completion
                        aria-label="Close">
                    &times;
                </button>
            </div>

            <form id="oaCompletionForm">
                <input type="hidden" id="oaCompletionTaskId">

                <div class="oa-modal-body">
                    <div class="oa-form-group">
                        <label for="oaCompletionRemarks">
                            Completion Remarks
                            <span class="oa-required">*</span>
                        </label>

                        <textarea id="oaCompletionRemarks"
                                  rows="4"
                                  required
                                  minlength="3"
                                  maxlength="5000"
                                  placeholder="Describe the investigation work completed..."></textarea>
                    </div>

                    <div class="oa-form-group">
                        <label for="oaRecordsDetails">
                            Records / Evidence Details
                        </label>

                        <textarea id="oaRecordsDetails"
                                  rows="3"
                                  maxlength="5000"
                                  placeholder="Mention records checked, findings, evidence references or observations..."></textarea>
                    </div>

                    <div class="oa-form-group">
                        <label for="oaCompletionFiles">
                            Attach Documents (Optional)
                        </label>

                        <input type="file"
                               id="oaCompletionFiles"
                               multiple
                               accept=".pdf,.doc,.docx,.jpg,.jpeg,.png">

                        <small>
                            Maximum 5 files. Each file must be 10 MB or smaller.
                            Allowed formats: PDF, DOC, DOCX, JPG and PNG.
                        </small>
                    </div>

                    <div id="oaCompletionError"
                         class="oa-completion-error"
                         role="alert"></div>
                </div>

                <div class="oa-modal-footer">
                    <button type="button"
                            class="oa-btn oa-btn-light"
                            data-close-completion>
                        Cancel
                    </button>

                    <button type="submit"
                            id="oaSubmitCompletionBtn"
                            class="oa-btn oa-btn-success">
                        <i class="bi bi-check-circle me-1"></i>
                        Submit Completion
                    </button>
                </div>
            </form>
        </div>
    `;

    document.body.appendChild(modal);

    modal.querySelectorAll("[data-close-completion]").forEach(button => {
        button.addEventListener("click", closeCompletionModal);
    });

    return modal;
}


function openCompletionModal(taskId) {
    if (!oaState.isInvestigator) {
        showAlert(
            "Only an Investigator can submit task completion.",
            "danger"
        );
        return;
    }

    const task = oaState.tasks.find(
        item => Number(item.id) === Number(taskId)
    );

    if (!task) {
        showAlert(
            "Task not found in your assigned task list.",
            "warning"
        );
        return;
    }

    const assignedId = firstValue(
        task.assigned_to,
        task.assigned_investigator?.id,
        task.assigned_investigator?.user_id,
        task.assigned_user?.id,
        task.assigned_user?.user_id
    );

    if (
        assignedId !== null &&
        oaState.userId !== null &&
        Number(assignedId) !== Number(oaState.userId)
    ) {
        showAlert(
            "You can submit completion only for your own assigned task.",
            "danger"
        );
        return;
    }

    if (!isActiveTask(task)) {
        showAlert(
            "This task is already completed or cancelled.",
            "warning"
        );
        return;
    }

    const modal = ensureCompletionModal();

    modal.querySelector("#oaCompletionTaskId").value = taskId;
    modal.querySelector("#oaCompletionRemarks").value = "";
    modal.querySelector("#oaRecordsDetails").value = "";
    modal.querySelector("#oaCompletionFiles").value = "";
    modal.querySelector("#oaCompletionError").textContent = "";

    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");

    document.body.classList.add("oa-modal-open");

    modal.querySelector("#oaCompletionRemarks")?.focus();
}


function closeCompletionModal() {
    const modal = document.getElementById("oaCompletionModal");

    if (!modal || oaState.submittingCompletion) return;

    modal.classList.remove("is-open");
    modal.setAttribute("aria-hidden", "true");

    document.body.classList.remove("oa-modal-open");
}


function validateCompletionFiles(files) {
    if (files.length > OA_MAX_FILES) {
        return "You can upload a maximum of 5 files.";
    }

    for (const file of files) {
        if (file.size > OA_MAX_FILE_SIZE) {
            return `${file.name} exceeds the 10 MB file limit.`;
        }

        const extension = file.name
            .split(".")
            .pop()
            .toLowerCase();

        if (!OA_ALLOWED_EXTENSIONS.includes(extension)) {
            return `${file.name} has an unsupported file format.`;
        }
    }

    return null;
}


async function submitTaskCompletion(event) {
    event.preventDefault();

    if (!oaState.isInvestigator || oaState.submittingCompletion) {
        return;
    }

    const modal = document.getElementById("oaCompletionModal");
    if (!modal) return;

    const taskId =
        modal.querySelector("#oaCompletionTaskId")?.value;

    const remarks =
        modal.querySelector("#oaCompletionRemarks")?.value.trim();

    const records =
        modal.querySelector("#oaRecordsDetails")?.value.trim() || "";

    const fileInput =
        modal.querySelector("#oaCompletionFiles");

    const errorArea =
        modal.querySelector("#oaCompletionError");

    const submitButton =
        modal.querySelector("#oaSubmitCompletionBtn");

    if (!taskId) {
        errorArea.textContent = "Task ID is missing.";
        return;
    }

    if (!remarks || remarks.length < 3) {
        errorArea.textContent =
            "Please enter meaningful completion remarks.";
        return;
    }

    const files = Array.from(fileInput?.files || []);
    const fileError = validateCompletionFiles(files);

    if (fileError) {
        errorArea.textContent = fileError;
        return;
    }

    const formData = new FormData();

    formData.append("completion_remarks", remarks);
    formData.append("records_details", records);

    files.forEach(file => {
        formData.append("files", file);
    });

    oaState.submittingCompletion = true;

    submitButton.disabled = true;

    submitButton.innerHTML = `
        <span class="spinner-border spinner-border-sm me-1"></span>
        Submitting...
    `;

    errorArea.textContent = "";

    try {
        const response = await oaRequest(
            OA_ENDPOINTS.submitCompletion(taskId),
            {
                method: "POST",
                body: formData
            }
        );

        const result = asObject(unwrapResponse(response));

        const returnedTask = asObject(
            result.task || result.item
        );

        if (
            returnedTask.status &&
            normalizeStatus(returnedTask.status) !== "COMPLETED"
        ) {
            throw new Error(
                "The server did not confirm task completion."
            );
        }

        modal.classList.remove("is-open");
        modal.setAttribute("aria-hidden", "true");

        document.body.classList.remove("oa-modal-open");

        showAlert(
            result.message ||
            "Task completion submitted successfully.",
            "success"
        );

        await loadOptimizationDashboard();

    } catch (error) {
        console.error("Task completion failed:", error);
        errorArea.textContent = errorMessage(error);
    } finally {
        oaState.submittingCompletion = false;

        submitButton.disabled = false;

        submitButton.innerHTML = `
            <i class="bi bi-check-circle me-1"></i>
            Submit Completion
        `;
    }
}


/* =========================================================
   ADMIN: OPTIMIZATION CRITERIA
========================================================= */

function readSavedCriteria() {
    try {
        const saved = JSON.parse(
            localStorage.getItem("oa_optimization_criteria") || "{}"
        );

        oaState.criteria = {
            ...OA_DEFAULT_CRITERIA,
            ...saved
        };
    } catch {
        oaState.criteria = { ...OA_DEFAULT_CRITERIA };
    }
}


function applyCriteriaToForm() {
    setValue(
        "priorityWeight",
        oaState.criteria.priority_weight
    );

    setValue(
        "deadlineWeight",
        oaState.criteria.deadline_weight
    );

    setValue(
        "allocationMode",
        oaState.criteria.allocation_strategy
    );
}


function getCriteriaFromForm() {
    return {
        ...oaState.criteria,
        max_tasks_per_investigator: 10,
        priority_weight: Number(
            document.getElementById("priorityWeight")?.value
        ),
        deadline_weight: Number(
            document.getElementById("deadlineWeight")?.value
        ),
        allocation_strategy:
            document.getElementById("allocationMode")?.value ||
            "balanced"
    };
}


function validateCriteria() {
    const criteria = getCriteriaFromForm();

    if (
        !Number.isFinite(criteria.priority_weight) ||
        criteria.priority_weight < 0 ||
        criteria.priority_weight > 100
    ) {
        return {
            valid: false,
            message: "Priority weight must be between 0 and 100."
        };
    }

    if (
        !Number.isFinite(criteria.deadline_weight) ||
        criteria.deadline_weight < 0 ||
        criteria.deadline_weight > 100
    ) {
        return {
            valid: false,
            message: "Deadline weight must be between 0 and 100."
        };
    }

    if (
        criteria.priority_weight +
        criteria.deadline_weight <= 0
    ) {
        return {
            valid: false,
            message: "At least one weight must be greater than zero."
        };
    }

    if (
        !["balanced", "priority", "deadline"].includes(
            criteria.allocation_strategy
        )
    ) {
        return {
            valid: false,
            message: "Select a valid allocation strategy."
        };
    }

    return {
        valid: true,
        criteria
    };
}


function applyCriteria() {
    if (!oaState.isAdmin) {
        showAlert(
            "Only Admin can modify optimization criteria.",
            "danger"
        );
        return;
    }

    const validation = validateCriteria();

    if (!validation.valid) {
        showAlert(validation.message, "warning");
        return;
    }

    oaState.criteria = validation.criteria;

    localStorage.setItem(
        "oa_optimization_criteria",
        JSON.stringify(oaState.criteria)
    );

    showAlert(
        "Optimization criteria saved in this browser.",
        "success"
    );
}


function resetCriteria() {
    if (!oaState.isAdmin) {
        showAlert(
            "Only Admin can reset optimization criteria.",
            "danger"
        );
        return;
    }

    oaState.criteria = { ...OA_DEFAULT_CRITERIA };

    localStorage.setItem(
        "oa_optimization_criteria",
        JSON.stringify(oaState.criteria)
    );

    applyCriteriaToForm();

    showAlert("Criteria reset to defaults.", "info");
}


/* =========================================================
   ADMIN: RUN OPTIMIZER
========================================================= */

async function generateRecommendations() {
    if (!oaState.isAdmin) {
        showAlert(
            "Only Admin can run global automatic allocation.",
            "danger"
        );
        return;
    }

    if (oaState.loading) return;

    const validation = validateCriteria();

    if (!validation.valid) {
        showAlert(validation.message, "warning");
        return;
    }

    oaState.criteria = validation.criteria;
    oaState.loading = true;

    setLoading(true);
    clearAlert();

    try {
        await oaRequest(OA_ENDPOINTS.runOptimizer, {
            method: "POST",
            body: oaState.criteria
        });

        showAlert(
            "Automatic allocation completed successfully.",
            "success"
        );

        await loadOptimizationDashboard();

    } catch (error) {
        console.error("Optimizer error:", error);

        showAlert(
            "Automatic allocation failed: " + errorMessage(error),
            "danger"
        );
    } finally {
        oaState.loading = false;
        setLoading(false);
    }
}


/* =========================================================
   SELECT AND RESPONSE HELPERS
========================================================= */

function populateSelect(select, rows, placeholder, mapper) {
    if (!select) return;

    const previousValue = select.value;

    select.innerHTML = "";

    const firstOption = document.createElement("option");
    firstOption.value = "";
    firstOption.textContent = placeholder;

    select.appendChild(firstOption);

    (rows || []).forEach(row => {
        const mapped = mapper
            ? mapper(row)
            : {
                value: row.id,
                label: row.name || row.title || `#${row.id}`
            };

        if (
            mapped.value === undefined ||
            mapped.value === null
        ) {
            return;
        }

        const option = document.createElement("option");

        option.value = String(mapped.value);
        option.textContent = String(
            mapped.label ?? mapped.value
        );

        select.appendChild(option);
    });

    if (
        [...select.options].some(
            option => option.value === previousValue
        )
    ) {
        select.value = previousValue;
    }
}


function asObject(value) {
    return value &&
        typeof value === "object" &&
        !Array.isArray(value)
        ? value
        : {};
}


function asArray(value) {
    return Array.isArray(value) ? value : [];
}


function firstObject(...values) {
    return values.find(value =>
        value &&
        typeof value === "object" &&
        !Array.isArray(value)
    ) || {};
}


function findArray(source, keys) {
    if (Array.isArray(source)) return source;

    if (!source || typeof source !== "object") {
        return null;
    }

    for (const key of keys) {
        if (Array.isArray(source[key])) {
            return source[key];
        }
    }

    for (const key of [
        "data",
        "result",
        "summary",
        "resource_allocation",
        "allocation",
        "payload"
    ]) {
        const nested = source[key];

        if (nested && typeof nested === "object") {
            const found = findArray(nested, keys);

            if (found) return found;
        }
    }

    return null;
}


function firstValue(...values) {
    for (const value of values) {
        if (
            value !== undefined &&
            value !== null &&
            value !== ""
        ) {
            return value;
        }
    }

    return null;
}


function readNumber(...values) {
    for (const value of values) {
        if (
            value === undefined ||
            value === null ||
            value === ""
        ) {
            continue;
        }

        const number = Number(value);

        if (Number.isFinite(number)) {
            return number;
        }
    }

    return null;
}


function getStationId(item) {
    return firstValue(
        item.station_id,
        item.assigned_station_id,
        item.user_station_id,
        item.station?.id,
        item.assigned_station?.id
    );
}


function getStationName(item) {
    return firstValue(
        item.station_name,
        item.assigned_station_name,
        item.station?.station_name,
        item.station?.name,
        item.assigned_station?.station_name,
        item.assigned_station?.name
    );
}


/* =========================================================
   FORMATTING
========================================================= */

function formatNumber(value) {
    const number = Number(value);

    return Number.isFinite(number)
        ? number.toLocaleString("en-IN")
        : "—";
}


function formatDate(value) {
    if (!value) return "—";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return "—";
    }

    return date.toLocaleString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit"
    });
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


function priorityBadge(priority) {
    const value = normalizeStatus(priority);

    const classes = {
        LOW: "oa-priority-low",
        MEDIUM: "oa-priority-medium",
        HIGH: "oa-priority-high",
        URGENT: "oa-priority-urgent"
    };

    return `
        <span class="oa-priority ${classes[value] || ""}">
            ${escapeHTML(value || "—")}
        </span>`;
}


function statusBadge(status) {
    const value = normalizeStatus(status);

    const classes = {
        ASSIGNED: "oa-status-assigned",
        IN_PROGRESS: "oa-status-progress",
        ON_HOLD: "oa-status-hold",
        COMPLETED: "oa-status-completed",
        CANCELLED: "oa-status-cancelled",
        PENDING: "oa-status-pending",
        UNASSIGNED: "oa-status-pending"
    };

    return `
        <span class="oa-status ${classes[value] || ""}">
            ${escapeHTML(value || "UNKNOWN")}
        </span>`;
}


/* =========================================================
   DOM HELPERS
========================================================= */

function setText(id, value) {
    const element = document.getElementById(id);

    if (element) {
        element.textContent = String(value ?? "");
    }
}


function setValue(id, value) {
    const element = document.getElementById(id);

    if (
        element &&
        value !== undefined &&
        value !== null
    ) {
        element.value = String(value);
    }
}


function setLoading(loading) {
    const refreshButton =
        document.getElementById("refreshBtn");

    const runButton =
        document.getElementById("runAnalysisBtn");

    if (refreshButton) {
        refreshButton.disabled = loading;

        refreshButton.innerHTML = loading
            ? `<span class="spinner-border spinner-border-sm me-1"></span>Loading...`
            : `<i class="bi bi-arrow-clockwise me-1"></i>Refresh`;
    }

    if (runButton) {
        runButton.disabled = loading || !oaState.isAdmin;
    }
}


function showAlert(message, type = "info") {
    const area = document.getElementById("alertArea");
    if (!area) return;

    const allowed = [
        "success",
        "danger",
        "warning",
        "info"
    ];

    const safeType = allowed.includes(type)
        ? type
        : "info";

    area.innerHTML = `
        <div class="alert alert-${safeType} alert-dismissible fade show"
             role="alert">
            ${escapeHTML(message)}

            <button type="button"
                    class="btn-close"
                    data-bs-dismiss="alert"
                    aria-label="Close">
            </button>
        </div>`;
}


function clearAlert() {
    const area = document.getElementById("alertArea");

    if (area) {
        area.innerHTML = "";
    }
}


function errorMessage(error) {
    return error instanceof Error
        ? error.message
        : String(error || "An unexpected error occurred.");
}
