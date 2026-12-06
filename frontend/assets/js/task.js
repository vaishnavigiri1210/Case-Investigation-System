"use strict";

const TASK_API = "/api/tasks";

const taskPageState = {
    role: "",
    stationId: null,
    stations: [],
    firs: [],
    myTasks: [],
    stationTasks: []
};

let completionModalInstance;
let submissionModalInstance;


document.addEventListener("DOMContentLoaded", async () => {

    completionModalInstance = new bootstrap.Modal(
        document.getElementById("completionModal")
    );

    submissionModalInstance = new bootstrap.Modal(
        document.getElementById("submissionModal")
    );

    document.getElementById("refreshTasksBtn")
        ?.addEventListener("click", loadTaskPage);

    document.getElementById("createTaskForm")
        ?.addEventListener("submit", createTask);

    document.getElementById("completionForm")
        ?.addEventListener("submit", submitCompletion);

    document.getElementById("taskStation")
        ?.addEventListener("change", loadStationOptions);

    document.getElementById("myTasksContainer")
        ?.addEventListener("click", handleTaskAction);

    document.getElementById("stationTasksContainer")
        ?.addEventListener("click", handleTaskAction);

    await initializeTaskPage();
});


/* =========================================================
   AUTHENTICATION AND API
========================================================= */

function taskAuthHeaders(json = false) {

    const token =
        sessionStorage.getItem("access_token") ||
        sessionStorage.getItem("token");

    const tokenType =
        sessionStorage.getItem("token_type") || "Bearer";

    if (!token) {
        throw new Error("Session expired. Please log in again.");
    }

    const headers = {
        Authorization: `${tokenType} ${token}`,
        Accept: "application/json"
    };

    if (json) {
        headers["Content-Type"] = "application/json";
    }

    return headers;
}


async function taskApi(url, options = {}) {

    const response = await fetch(url, {
        credentials: "same-origin",
        ...options
    });

    const contentType =
        response.headers.get("content-type") || "";

    let payload = {};

    if (contentType.includes("application/json")) {
        payload = await response.json();
    } else {
        const message = await response.text();

        if (!response.ok) {
            throw new Error(message || `Request failed (${response.status}).`);
        }

        throw new Error("The server returned an invalid response.");
    }

    if (!response.ok) {
        throw new Error(
            payload.detail ||
            payload.message ||
            `Request failed (${response.status}).`
        );
    }

    if (payload.success === false) {
        throw new Error(
            payload.detail ||
            payload.message ||
            "The operation could not be completed."
        );
    }

    return payload.data ?? payload;
}


/* =========================================================
   INITIALIZATION
========================================================= */

async function initializeTaskPage() {

    try {

        await loadCurrentUser();
        applyTaskPermissions();

        if (canManageTasks()) {
            await loadTaskOptions();
        }

        await loadTaskPage();

    } catch (error) {

        showTaskAlert(error.message, "danger");

        document.getElementById("myTasksContainer").innerHTML = `
            <div class="task-card text-danger">
                Unable to load tasks. ${escapeTask(error.message)}
            </div>
        `;
    }
}


async function loadCurrentUser() {

    try {

        const profile = await taskApi(
            "/api/profile/me",
            {
                method: "GET",
                headers: taskAuthHeaders()
            }
        );

        const user = profile.user || profile;

        taskPageState.role = String(
            user.role?.value || user.role || ""
        ).toUpperCase();

        taskPageState.stationId =
            user.station_id ?? null;

    } catch (error) {

        // Fallback only for UI display.
        // The backend remains the permission authority.
        taskPageState.role = String(
            sessionStorage.getItem("user_role") ||
            sessionStorage.getItem("role") ||
            ""
        ).toUpperCase();

        const storedStation =
            sessionStorage.getItem("station_id");

        taskPageState.stationId =
            storedStation ? Number(storedStation) : null;
    }
}


function canManageTasks() {

    return [
        "ADMIN",
        "STATION_OFFICER",
        "CHIEF_OFFICER"
    ].includes(taskPageState.role);
}


function applyTaskPermissions() {

    const manager = canManageTasks();

    document.getElementById("taskCreateSection")
        ?.classList.toggle("d-none", !manager);

    document.getElementById("stationTasksSection")
        ?.classList.toggle("d-none", !manager);

    // Admin has no personal My Tasks section.
    document.getElementById("myTasksSection")
        ?.classList.toggle(
            "d-none",
            taskPageState.role === "ADMIN"
        );
}


/* =========================================================
   TASK OPTIONS: STATIONS AND FIRs
========================================================= */

async function loadTaskOptions() {

    const data = await taskApi(
        `${TASK_API}/options`,
        {
            method: "GET",
            headers: taskAuthHeaders()
        }
    );

    taskPageState.stations = data.stations || [];

    const stationSelect =
        document.getElementById("taskStation");

    if (taskPageState.role === "ADMIN") {

        document.getElementById("stationField")
            ?.classList.remove("d-none");

        stationSelect.innerHTML = `
            <option value="">Select station</option>
            ${taskPageState.stations.map(station => `
                <option value="${station.id}">
                    ${escapeTask(station.station_name)}
                    (${escapeTask(station.station_code)})
                </option>
            `).join("")}
        `;

        if (data.selected_station_id) {
            stationSelect.value = data.selected_station_id;
            await loadStationOptions();
        }

    } else {

        taskPageState.stationId =
            data.selected_station_id || taskPageState.stationId;

        if (taskPageState.stationId) {
            await loadStationOptions();
        }
    }
}


async function loadStationOptions() {

    const stationSelect =
        document.getElementById("taskStation");

    let stationId;

    if (taskPageState.role === "ADMIN") {
        stationId = Number(stationSelect?.value);
    } else {
        stationId = Number(taskPageState.stationId);
    }

    const firSelect =
        document.getElementById("taskFir");

    firSelect.innerHTML = `
        <option value="">General Task — No FIR</option>
    `;

    if (!stationId) return;

    const data = await taskApi(
        `${TASK_API}/options?station_id=${stationId}`,
        {
            method: "GET",
            headers: taskAuthHeaders()
        }
    );

    taskPageState.firs = data.firs || [];

    firSelect.innerHTML = `
        <option value="">General Task — No FIR</option>

        ${taskPageState.firs.map(fir => `
            <option value="${fir.id}">
                ${escapeTask(fir.fir_number)}
                — ${escapeTask(fir.title || "Untitled FIR")}
            </option>
        `).join("")}
    `;
}


/* =========================================================
   LOAD TASKS
========================================================= */

async function loadTaskPage() {

    try {

        if (taskPageState.role !== "ADMIN") {

            const myData = await taskApi(
                `${TASK_API}/my`,
                {
                    method: "GET",
                    headers: taskAuthHeaders()
                }
            );

            taskPageState.myTasks =
                myData.items || myData.tasks || [];

            renderMyTasks();
        }

        if (canManageTasks()) {

            const stationData = await taskApi(
                TASK_API,
                {
                    method: "GET",
                    headers: taskAuthHeaders()
                }
            );

            taskPageState.stationTasks =
                stationData.items || stationData.tasks || [];

            renderStationTasks();
        }

    } catch (error) {

        showTaskAlert(error.message, "danger");
    }
}


/* =========================================================
   CREATE TASK
========================================================= */

async function createTask(event) {

    event.preventDefault();

    if (!canManageTasks()) {
        showTaskAlert(
            "You are not authorized to create tasks.",
            "danger"
        );
        return;
    }

    const title =
        document.getElementById("taskTitle").value.trim();

    const description =
        document.getElementById("taskDescription").value.trim();

    const priority =
        document.getElementById("taskPriority").value;

    const firValue =
        document.getElementById("taskFir").value;

    const skill =
        document.getElementById("taskSkill").value.trim();

    const deadline =
        document.getElementById("taskDeadline").value;

    const stationId =
        taskPageState.role === "ADMIN"
            ? Number(document.getElementById("taskStation").value)
            : Number(taskPageState.stationId);

    if (!title || !stationId) {
        showTaskAlert(
            "Task title and police station are required.",
            "warning"
        );
        return;
    }

    const payload = {
        task_title: title,
        task_description: description || null,
        task_category: "GENERAL",
        assigned_station_id: stationId,
        assigned_to: null,
        related_fir_id: firValue ? Number(firValue) : null,
        related_case_link_id: null,
        priority: priority,
        due_date: deadline || null,
        required_skill: skill || null
    };

    const button =
        document.getElementById("createTaskBtn");

    button.disabled = true;
    button.textContent = "Creating...";

    try {

        await taskApi(
            TASK_API,
            {
                method: "POST",
                headers: taskAuthHeaders(true),
                body: JSON.stringify(payload)
            }
        );

        document.getElementById("createTaskForm").reset();

        await loadTaskOptions();
        await loadTaskPage();

        showTaskAlert(
            "Task created successfully. It is unassigned and ready for allocation recommendations.",
            "success"
        );

    } catch (error) {

        showTaskAlert(error.message, "danger");

    } finally {

        button.disabled = false;
        button.innerHTML = `
            <i class="bi bi-plus-lg me-1"></i>
            Create Unassigned Task
        `;
    }
}


/* =========================================================
   RENDER TASK CARDS
========================================================= */

function renderMyTasks() {

    const container =
        document.getElementById("myTasksContainer");

    if (!container) return;

    const tasks = taskPageState.myTasks;

    if (!tasks.length) {

        container.innerHTML = `
            <div class="task-card text-secondary">
                No tasks have been explicitly assigned to your account.
            </div>
        `;

        return;
    }

    container.innerHTML = tasks.map(task => {

        const status = String(task.status || "").toUpperCase();

        let actions = "";

        if (taskPageState.role === "INVESTIGATOR") {

            if (status === "ASSIGNED" || status === "ON_HOLD") {
                actions += `
                    <button class="btn btn-sm btn-primary"
                            data-task-action="start"
                            data-task-id="${task.id}">
                        ${status === "ON_HOLD" ? "Resume Task" : "Start Task"}
                    </button>
                `;
            }

            if (status === "IN_PROGRESS") {
                actions += `
                    <button class="btn btn-sm btn-outline-warning"
                            data-task-action="hold"
                            data-task-id="${task.id}">
                        Put On Hold
                    </button>
                `;
            }

            if (["ASSIGNED", "IN_PROGRESS", "ON_HOLD"].includes(status)) {
                actions += `
                    <button class="btn btn-sm btn-success"
                            data-task-action="complete"
                            data-task-id="${task.id}">
                        <i class="bi bi-check-circle me-1"></i>
                        Complete Task
                    </button>
                `;
            }
        }

        return taskCardHTML(task, actions);

    }).join("");
}


function renderStationTasks() {

    const container =
        document.getElementById("stationTasksContainer");

    if (!container) return;

    const tasks = taskPageState.stationTasks;

    if (!tasks.length) {

        container.innerHTML = `
            <div class="task-card text-secondary">
                No station tasks were returned by the API.
            </div>
        `;

        return;
    }

    container.innerHTML = tasks.map(task => {

        const status = String(task.status || "").toUpperCase();

        let actions = `
            <button class="btn btn-sm btn-outline-primary"
                    data-task-action="submissions"
                    data-task-id="${task.id}">
                <i class="bi bi-folder2-open me-1"></i>
                View Submissions & Documents
            </button>
        `;

        return taskCardHTML(task, actions);

    }).join("");
}


function taskCardHTML(task, actions) {

    const dueDate = task.due_date
        ? new Date(task.due_date).toLocaleString("en-IN")
        : "No deadline";

    const assigned = task.assigned_to
        ? `User ID ${task.assigned_to}`
        : "Not assigned";

    return `
        <article class="task-card">

            <div class="d-flex justify-content-between align-items-start gap-3 flex-wrap">

                <div>
                    <h3 class="h6 fw-bold mb-1">
                        ${escapeTask(task.task_title)}
                    </h3>

                    <div class="task-muted">
                        Task #${escapeTask(task.id)}
                        · FIR ID: ${escapeTask(task.related_fir_id || "General Task")}
                    </div>
                </div>

                <span class="task-status">
                    ${escapeTask(task.status)}
                </span>

            </div>

            <p class="mt-3 mb-2">
                ${escapeTask(task.task_description || "No description provided.")}
            </p>

            <div class="row g-2 task-muted mb-3">

                <div class="col-sm-4">
                    <strong>Priority:</strong>
                    ${escapeTask(task.priority)}
                </div>

                <div class="col-sm-4">
                    <strong>Assigned:</strong>
                    ${escapeTask(assigned)}
                </div>

                <div class="col-sm-4">
                    <strong>Deadline:</strong>
                    ${escapeTask(dueDate)}
                </div>

            </div>

            <div class="task-actions">
                ${actions}
            </div>

        </article>
    `;
}


/* =========================================================
   TASK ACTIONS
========================================================= */

async function handleTaskAction(event) {

    const button = event.target.closest("[data-task-action]");

    if (!button) return;

    const taskId = Number(button.dataset.taskId);
    const action = button.dataset.taskAction;

    if (!taskId) return;

    if (action === "start") {
        await updateTaskStatus(taskId, "IN_PROGRESS");
    }

    if (action === "hold") {
        await updateTaskStatus(taskId, "ON_HOLD");
    }

    if (action === "complete") {
        openCompletionModal(taskId);
    }

    if (action === "submissions") {
        await showTaskSubmissions(taskId);
    }
}


async function updateTaskStatus(taskId, status) {

    try {

        await taskApi(
            `${TASK_API}/${taskId}/status`,
            {
                method: "PATCH",
                headers: taskAuthHeaders(true),
                body: JSON.stringify({
                    status: status
                })
            }
        );

        showTaskAlert(
            `Task status updated to ${status}.`,
            "success"
        );

        await loadTaskPage();

    } catch (error) {

        showTaskAlert(error.message, "danger");
    }
}


/* =========================================================
   COMPLETION MODAL
========================================================= */

function openCompletionModal(taskId) {

    document.getElementById("completionTaskId").value = taskId;

    document.getElementById("completionForm").reset();

    document.getElementById("completionError").textContent = "";

    completionModalInstance.show();
}


async function submitCompletion(event) {

    event.preventDefault();

    const taskId = Number(
        document.getElementById("completionTaskId").value
    );

    const remarks =
        document.getElementById("completionRemarks").value.trim();

    const records =
        document.getElementById("recordsDetails").value.trim();

    const files =
        document.getElementById("completionFiles").files;

    const errorBox =
        document.getElementById("completionError");

    errorBox.textContent = "";

    if (!remarks) {
        errorBox.textContent =
            "Completion remarks are required.";
        return;
    }

    if (files.length > 5) {
        errorBox.textContent =
            "You can upload a maximum of 5 files.";
        return;
    }

    for (const file of files) {

        if (file.size > 10 * 1024 * 1024) {
            errorBox.textContent =
                `${file.name} exceeds the 10 MB file size limit.`;
            return;
        }
    }

    const formData = new FormData();

    formData.append("completion_remarks", remarks);
    formData.append("records_details", records);

    for (const file of files) {
        formData.append("files", file);
    }

    const button =
        document.getElementById("submitCompletionBtn");

    button.disabled = true;
    button.textContent = "Submitting...";

    try {

        await taskApi(
            `${TASK_API}/${taskId}/submit-completion`,
            {
                method: "POST",
                headers: taskAuthHeaders(),
                body: formData
            }
        );

        completionModalInstance.hide();

        showTaskAlert(
            "Completion submitted successfully. The Chief Officer can now review your remarks and documents.",
            "success"
        );

        await loadTaskPage();

    } catch (error) {

        errorBox.textContent = error.message;

    } finally {

        button.disabled = false;
        button.innerHTML = `
            <i class="bi bi-check-circle me-1"></i>
            Submit Completion
        `;
    }
}


/* =========================================================
   CHIEF / ADMIN SUBMISSION REVIEW
========================================================= */

async function showTaskSubmissions(taskId) {

    const container =
        document.getElementById("submissionContent");

    container.innerHTML = `
        <div class="text-secondary">
            Loading submissions...
        </div>
    `;

    submissionModalInstance.show();

    try {

        const data = await taskApi(
            `${TASK_API}/${taskId}/submissions`,
            {
                method: "GET",
                headers: taskAuthHeaders()
            }
        );

        const submissions = data.submissions || [];

        if (!submissions.length) {

            container.innerHTML = `
                <div class="alert alert-light border">
                    No completion submission has been received for this task.
                </div>
            `;

            return;
        }

        container.innerHTML = submissions.map(submission => {

            const attachments = submission.attachments || [];

            return `
                <section class="border rounded p-3 mb-3">

                    <div class="d-flex justify-content-between flex-wrap gap-2">
                        <strong>
                            Submission #${escapeTask(submission.id)}
                        </strong>

                        <span class="small text-secondary">
                            ${escapeTask(
                                submission.submitted_at
                                    ? new Date(submission.submitted_at).toLocaleString("en-IN")
                                    : "Date unavailable"
                            )}
                        </span>
                    </div>

                    <hr>

                    <h6>Completion Remarks</h6>

                    <p class="text-break">
                        ${escapeTask(submission.completion_remarks)}
                    </p>

                    <h6 class="mt-3">
                        Records / Findings
                    </h6>

                    <p class="text-break">
                        ${escapeTask(
                            submission.records_details || "No additional records details submitted."
                        )}
                    </p>

                    <h6 class="mt-3">
                        Uploaded Documents (${attachments.length})
                    </h6>

                    <div class="task-file-list">
                        ${
                            attachments.length
                                ? attachments.map(file => `
                                    <div class="d-flex justify-content-between align-items-center gap-2 border rounded p-2 mb-2 flex-wrap">

                                        <div>
                                            <i class="bi bi-file-earmark-text me-2"></i>
                                            ${escapeTask(file.original_filename)}

                                            <div class="small text-secondary">
                                                ${(Number(file.file_size) / 1024).toFixed(1)} KB
                                            </div>
                                        </div>

                                        <button type="button"
                                                class="btn btn-sm btn-outline-primary"
                                                data-download-task="${taskId}"
                                                data-download-attachment="${file.id}">
                                            <i class="bi bi-download me-1"></i>
                                            Download
                                        </button>

                                    </div>
                                `).join("")
                                : `<div class="text-secondary small">No documents uploaded.</div>`
                        }
                    </div>

                </section>
            `;
        }).join("");

    } catch (error) {

        container.innerHTML = `
            <div class="alert alert-danger">
                ${escapeTask(error.message)}
            </div>
        `;
    }
}


/* =========================================================
   SECURE DOCUMENT DOWNLOAD
========================================================= */

document.addEventListener("click", async event => {

    const button = event.target.closest("[data-download-attachment]");

    if (!button) return;

    const taskId = Number(button.dataset.downloadTask);
    const attachmentId = Number(button.dataset.downloadAttachment);

    try {

        const response = await fetch(
            `${TASK_API}/${taskId}/attachments/${attachmentId}/download`,
            {
                method: "GET",
                headers: taskAuthHeaders(),
                credentials: "same-origin"
            }
        );

        if (!response.ok) {
            throw new Error("Unable to download this document.");
        }

        const blob = await response.blob();

        const disposition =
            response.headers.get("content-disposition") || "";

        const match = disposition.match(/filename="?([^"]+)"?/i);

        const filename = match
            ? match[1]
            : `task-document-${attachmentId}`;

        const objectUrl = URL.createObjectURL(blob);

        const anchor = document.createElement("a");

        anchor.href = objectUrl;
        anchor.download = filename;

        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();

        URL.revokeObjectURL(objectUrl);

    } catch (error) {

        showTaskAlert(error.message, "danger");
    }
});


/* =========================================================
   ALERTS AND HELPERS
========================================================= */

function showTaskAlert(message, type = "info") {

    const area = document.getElementById("taskAlert");

    if (!area) return;

    area.innerHTML = `
        <div class="alert alert-${type} alert-dismissible fade show"
             role="alert">

            ${escapeTask(message)}

            <button type="button"
                    class="btn-close"
                    data-bs-dismiss="alert">
            </button>

        </div>
    `;
}


function escapeTask(value) {

    return String(value ?? "").replace(
        /[&<>"']/g,
        character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[character]
    );
}

///nantar keleli file ahe hi form sathi task chya 
