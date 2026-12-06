
document.addEventListener("DOMContentLoaded", () => {

    "use strict";

    // =====================================================
    // CONFIGURATION
    // =====================================================

    const API_BASE_URL = window.location.origin;

    const token = sessionStorage.getItem("access_token");

    let currentUser = {};

    try {
        currentUser = JSON.parse(
            sessionStorage.getItem("current_user") || "{}"
        );
    } catch {
        currentUser = {};
    }

    if (!token) {
        window.location.href = "/";
        return;
    }

    const userRole = currentUser.role || "";
    const userId = Number(currentUser.id || 0);

    const canManageTasks = [
        "ADMIN",
        "STATION_OFFICER"
    ].includes(userRole);

    let allTasks = [];
    let taskOptions = {
        stations: [],
        investigators: [],
        firs: [],
        case_links: []
    };

    let taskModal = null;

    const $ = (id) => document.getElementById(id);


    // =====================================================
    // AUTHENTICATED API REQUEST
    // =====================================================

    async function apiRequest(url, options = {}) {

        const requestOptions = {
            ...options,

            headers: {
                "Authorization": `Bearer ${token}`,
                ...(options.headers || {})
            }
        };

        if (
            options.body &&
            typeof options.body === "string"
        ) {
            requestOptions.headers["Content-Type"] =
                "application/json";
        }

        const response = await fetch(
            `${API_BASE_URL}${url}`,
            requestOptions
        );

        const data = await response.json().catch(() => ({}));

        if (response.status === 401) {
            sessionStorage.clear();
            window.location.href = "/";
            throw new Error("Session expired. Please login again.");
        }

        if (!response.ok) {

            let message = "Something went wrong.";

            if (typeof data.detail === "string") {
                message = data.detail;
            } else if (Array.isArray(data.detail)) {
                message = data.detail
                    .map(item => item.msg || "Validation error")
                    .join(", ");
            }

            throw new Error(message);
        }

        return data;
    }


    // =====================================================
    // MESSAGE HANDLING
    // =====================================================

    function showMessage(message, type = "success", target = "pageMessage") {

        const element = $(target);

        if (!element) return;

        element.textContent = message;
        element.className = `message-area show alert alert-${type}`;

        if (target === "pageMessage") {
            window.scrollTo({
                top: 0,
                behavior: "smooth"
            });
        }
    }


    function hideMessage(target = "pageMessage") {

        const element = $(target);

        if (!element) return;

        element.textContent = "";
        element.className = "message-area";
    }


    // =====================================================
    // GENERAL HELPERS
    // =====================================================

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


    function toDateTimeLocal(value) {

        if (!value) return "";

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return "";
        }

        const pad = number =>
            String(number).padStart(2, "0");

        return (
            `${date.getFullYear()}-` +
            `${pad(date.getMonth() + 1)}-` +
            `${pad(date.getDate())}T` +
            `${pad(date.getHours())}:` +
            `${pad(date.getMinutes())}`
        );
    }


    function localDateTimeToISO(value) {

        if (!value) return null;

        // Backend stores DateTime values.
        // Convert browser local time to ISO timestamp.
        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return null;
        }

        return date.toISOString();
    }


    function getStatusLabel(status) {

        const labels = {
            CREATED: "Created",
            ASSIGNED: "Assigned",
            IN_PROGRESS: "In Progress",
            COMPLETED: "Completed",
            ON_HOLD: "On Hold",
            CANCELLED: "Cancelled"
        };

        return labels[status] || status || "Unknown";
    }


    function getPriorityLabel(priority) {

        const labels = {
            LOW: "Low",
            MEDIUM: "Medium",
            HIGH: "High",
            URGENT: "Urgent"
        };

        return labels[priority] || priority || "Unknown";
    }


    function getStatusBadge(status) {

        const className = String(status || "")
            .toLowerCase();

        return `
            <span class="status-badge status-${escapeHTML(className)}">
                ${escapeHTML(getStatusLabel(status))}
            </span>
        `;
    }


    function getPriorityBadge(priority) {

        const className = String(priority || "")
            .toLowerCase();

        return `
            <span class="priority-badge priority-${escapeHTML(className)}">
                ${escapeHTML(getPriorityLabel(priority))}
            </span>
        `;
    }


    function isOverdue(task) {

        if (!task.due_date) return false;

        if (
            task.status === "COMPLETED" ||
            task.status === "CANCELLED"
        ) {
            return false;
        }

        return new Date(task.due_date).getTime() < Date.now();
    }


    // =====================================================
    // USER INFORMATION
    // =====================================================

    function renderUserInformation() {

        const name =
            currentUser.full_name ||
            currentUser.username ||
            currentUser.email ||
            "User";

        $("userName").textContent = name;

        $("userRole").textContent =
            String(userRole).replaceAll("_", " ");

        $("userAvatar").textContent =
            name.trim().charAt(0).toUpperCase() || "U";

        if (!canManageTasks) {
            $("openCreateTaskButton").style.display = "none";
            $("createTaskSection").style.display = "none";
        }
    }


    // =====================================================
    // LOAD TASK OPTIONS
    // =====================================================

    async function loadTaskOptions(stationId = null) {

        const stationSelect = $("taskStation");

        if (stationSelect) {
            stationSelect.disabled = true;
        }

        try {

            let url = "/api/tasks/options";

            if (stationId) {
                url += `?station_id=${encodeURIComponent(stationId)}`;
            }

            const data = await apiRequest(url);

            taskOptions = data;

            renderStationOptions(data.stations || []);

            renderInvestigatorOptions(
                data.investigators || []
            );

            renderFIROptions(
                data.firs || []
            );

            renderCaseLinkOptions(
                data.case_links || []
            );

            if (
                data.selected_station_id &&
                stationSelect
            ) {
                stationSelect.value =
                    String(data.selected_station_id);
            }

        } catch (error) {

            console.error("Task options error:", error);

            showMessage(
                error.message,
                "danger"
            );

        } finally {

            if (stationSelect) {
                stationSelect.disabled = false;
            }
        }
    }


    // =====================================================
    // STATION DROPDOWN
    // =====================================================

    function renderStationOptions(stations) {

        const select = $("taskStation");

        if (!select) return;

        const previousValue = select.value;

        select.innerHTML = `
            <option value="">Select police station</option>
        `;

        stations.forEach(station => {

            const option = document.createElement("option");

            option.value = station.id;

            option.textContent =
                `${station.station_name} (${station.station_code}) - ${station.district}`;

            select.appendChild(option);
        });

        if (
            previousValue &&
            stations.some(
                station => String(station.id) === previousValue
            )
        ) {
            select.value = previousValue;
        }
    }


    // =====================================================
    // INVESTIGATOR DROPDOWN
    // =====================================================

    function renderInvestigatorOptions(investigators) {

        const select = $("taskInvestigator");

        if (!select) return;

        select.innerHTML = `
            <option value="">Select investigator (optional)</option>
        `;

        if (!investigators.length) {

            select.innerHTML = `
                <option value="">No active investigators available</option>
            `;

            return;
        }

        investigators.forEach(investigator => {

            const option = document.createElement("option");

            option.value = investigator.id;

            const badge = investigator.badge_number
                ? ` | Badge: ${investigator.badge_number}`
                : "";

            option.textContent =
                `${investigator.full_name}${badge}`;

            select.appendChild(option);
        });
    }


    // =====================================================
    // FIR DROPDOWN
    // =====================================================

    function renderFIROptions(firs) {

        const select = $("taskFIR");

        if (!select) return;

        select.innerHTML = `
            <option value="">No FIR selected</option>
        `;

        firs.forEach(fir => {

            const option = document.createElement("option");

            option.value = fir.id;

            option.textContent =
                `${fir.fir_number} - ${fir.title}`;

            select.appendChild(option);
        });
    }


    // =====================================================
    // CASE LINK DROPDOWN
    // =====================================================

    function renderCaseLinkOptions(caseLinks) {

        const select = $("taskCaseLink");

        if (!select) return;

        select.innerHTML = `
            <option value="">No case link selected</option>
        `;

        caseLinks.forEach(link => {

            const option = document.createElement("option");

            option.value = link.id;
            option.textContent = link.label;

            select.appendChild(option);
        });
    }


    // =====================================================
    // CREATE TASK
    // =====================================================

    async function createTask(event) {

        event.preventDefault();

        hideMessage();

        if (!canManageTasks) {
            showMessage(
                "You do not have permission to create tasks.",
                "danger"
            );
            return;
        }

        const title = $("taskTitle").value.trim();

        const stationId = Number(
            $("taskStation").value
        );

        const investigatorId =
            $("taskInvestigator").value
                ? Number($("taskInvestigator").value)
                : null;

        const firId =
            $("taskFIR").value
                ? Number($("taskFIR").value)
                : null;

        const caseLinkId =
            $("taskCaseLink").value
                ? Number($("taskCaseLink").value)
                : null;

        if (title.length < 3) {
            showMessage(
                "Task title must contain at least 3 characters.",
                "warning"
            );
            return;
        }

        if (!stationId) {
            showMessage(
                "Please select a police station.",
                "warning"
            );
            return;
        }

        const dueDateValue = $("taskDueDate").value;

        const payload = {
            task_title: title,

            task_description:
                $("taskDescription").value.trim() || null,

            assigned_station_id: stationId,

            assigned_to: investigatorId,

            related_fir_id: firId,

            related_case_link_id: caseLinkId,

            priority: $("taskPriority").value,

            due_date: dueDateValue
                ? localDateTimeToISO(dueDateValue)
                : null
        };

        const submitButton = $("createTaskSubmitButton");

        submitButton.disabled = true;

        submitButton.innerHTML = `
            <span class="spinner-border spinner-border-sm me-1"></span>
            Creating...
        `;

        try {

            await apiRequest("/api/tasks", {
                method: "POST",
                body: JSON.stringify(payload)
            });

            $("createTaskForm").reset();

            $("taskPriority").value = "MEDIUM";

            await loadTasks();

            showMessage(
                "Task created successfully.",
                "success"
            );

        } catch (error) {

            console.error("Create task error:", error);

            showMessage(
                error.message,
                "danger"
            );

        } finally {

            submitButton.disabled = false;

            submitButton.innerHTML = `
                <i class="bi bi-check2-circle me-1"></i>
                Create Task
            `;
        }
    }


    // =====================================================
    // LOAD TASKS
    // =====================================================

    async function loadTasks() {

        const tbody = $("tasksTableBody");

        tbody.innerHTML = `
            <tr>
                <td colspan="7">
                    <div class="loading-overlay">
                        <div class="spinner-border spinner-border-sm me-2"></div>
                        Loading tasks...
                    </div>
                </td>
            </tr>
        `;

        try {

            const data = await apiRequest(
                "/api/tasks?skip=0&limit=500"
            );

            allTasks = Array.isArray(data.items)
                ? data.items
                : [];

            renderTaskStatistics();

            applyTaskFilters();

        } catch (error) {

            console.error("Load tasks error:", error);

            tbody.innerHTML = `
                <tr>
                    <td colspan="7">
                        <div class="empty-state">
                            <i class="bi bi-exclamation-circle"></i>
                            <h6>Unable to load tasks</h6>
                            <p>${escapeHTML(error.message)}</p>
                        </div>
                    </td>
                </tr>
            `;

            showMessage(
                error.message,
                "danger"
            );
        }
    }


    // =====================================================
    // TASK STATISTICS
    // =====================================================

    function renderTaskStatistics() {

        const total = allTasks.length;

        const inProgress = allTasks.filter(
            task => task.status === "IN_PROGRESS"
        ).length;

        const completed = allTasks.filter(
            task => task.status === "COMPLETED"
        ).length;

        const overdue = allTasks.filter(
            task => isOverdue(task)
        ).length;

        $("totalTasks").textContent = total;

        $("inProgressTasks").textContent = inProgress;

        $("completedTasks").textContent = completed;

        $("overdueTasks").textContent = overdue;
    }


    // =====================================================
    // FILTER TASKS
    // =====================================================

    function applyTaskFilters() {

        const searchValue =
            $("searchTasks").value.trim().toLowerCase();

        const statusValue = $("filterStatus").value;

        const priorityValue = $("filterPriority").value;

        const deadlineValue = $("filterDeadline").value;

        let filteredTasks = [...allTasks];

        if (searchValue) {

            filteredTasks = filteredTasks.filter(task => {

                const title =
                    String(task.task_title || "").toLowerCase();

                const description =
                    String(task.task_description || "").toLowerCase();

                return (
                    title.includes(searchValue) ||
                    description.includes(searchValue)
                );
            });
        }

        if (statusValue) {

            filteredTasks = filteredTasks.filter(
                task => task.status === statusValue
            );
        }

        if (priorityValue) {

            filteredTasks = filteredTasks.filter(
                task => task.priority === priorityValue
            );
        }

        if (deadlineValue === "OVERDUE") {

            filteredTasks = filteredTasks.filter(
                task => isOverdue(task)
            );

        } else if (deadlineValue === "UPCOMING") {

            filteredTasks = filteredTasks.filter(task => {

                if (!task.due_date) return false;

                if (
                    task.status === "COMPLETED" ||
                    task.status === "CANCELLED"
                ) {
                    return false;
                }

                return new Date(task.due_date).getTime() >= Date.now();
            });

        } else if (deadlineValue === "NO_DEADLINE") {

            filteredTasks = filteredTasks.filter(
                task => !task.due_date
            );
        }

        renderTaskTable(filteredTasks);
    }


    // =====================================================
    // RENDER TASK TABLE
    // =====================================================

    function renderTaskTable(tasks) {

        const tbody = $("tasksTableBody");

        if (!tasks.length) {

            tbody.innerHTML = `
                <tr>
                    <td colspan="7">
                        <div class="empty-state">
                            <i class="bi bi-clipboard2-x"></i>
                            <h6>No tasks found</h6>
                            <p>Try changing the filters or create a new task.</p>
                        </div>
                    </td>
                </tr>
            `;

            $("taskCountLabel").textContent =
                "Showing 0 tasks";

            return;
        }

        tbody.innerHTML = tasks.map(task => {

            const overdue = isOverdue(task);

            const investigator = task.assigned_to
                ? getInvestigatorName(task.assigned_to)
                : "Not assigned";

            const station = getStationName(
                task.assigned_station_id
            );

            const deadlineHTML = overdue
                ? `<span class="text-danger fw-bold">${escapeHTML(formatDate(task.due_date))}</span>
                   <div class="text-danger" style="font-size:9px;">Overdue</div>`
                : escapeHTML(formatDate(task.due_date));

            return `
                <tr>

                    <td>
                        <div class="task-title-cell">
                            ${escapeHTML(task.task_title)}
                        </div>

                        <div class="task-subtext">
                            TASK-${escapeHTML(task.id)}
                            · ${escapeHTML(station)}
                        </div>
                    </td>

                    <td>
                        <div class="fw-semibold">
                            ${escapeHTML(investigator)}
                        </div>
                    </td>

                    <td>
                        ${getPriorityBadge(task.priority)}
                    </td>

                    <td>
                        ${getStatusBadge(task.status)}
                    </td>

                    <td>
                        ${deadlineHTML}
                    </td>

                    <td>
                        ${escapeHTML(formatDate(task.created_at))}
                    </td>

                    <td class="text-end">
                        <button
                            class="action-btn"
                            type="button"
                            title="View / Update Task"
                            data-task-action="view"
                            data-task-id="${task.id}"
                        >
                            <i class="bi bi-eye"></i>
                        </button>
                    </td>

                </tr>
            `;

        }).join("");

        $("taskCountLabel").textContent =
            `Showing ${tasks.length} of ${allTasks.length} tasks`;
    }


    function getInvestigatorName(investigatorId) {

        const investigator =
            (taskOptions.investigators || []).find(
                item => Number(item.id) === Number(investigatorId)
            );

        if (investigator) {
            return investigator.full_name;
        }

        return `Investigator #${investigatorId}`;
    }


    function getStationName(stationId) {

        const station =
            (taskOptions.stations || []).find(
                item => Number(item.id) === Number(stationId)
            );

        if (station) {
            return station.station_name;
        }

        return `Station #${stationId}`;
    }


    // =====================================================
    // OPEN TASK DETAILS
    // =====================================================

    async function openTaskDetails(taskId) {

        hideMessage("modalMessage");

        try {

            const task = await apiRequest(
                `/api/tasks/${taskId}`
            );

            $("modalTaskId").value = task.id;

            $("modalTaskReference").textContent =
                `TASK-${task.id} | ${getStationName(task.assigned_station_id)}`;

            $("modalTaskTitle").value =
                task.task_title || "";

            $("modalTaskDescription").value =
                task.task_description || "";

            $("modalTaskPriority").value =
                task.priority || "MEDIUM";

            $("modalTaskDueDate").value =
                toDateTimeLocal(task.due_date);

            $("modalTaskStatus").value =
                task.status || "CREATED";

            $("modalTaskRemarks").value =
                task.completion_remarks || "";

            configureModalPermissions(task);

            taskModal.show();

        } catch (error) {

            showMessage(
                error.message,
                "danger"
            );
        }
    }


    // =====================================================
    // MODAL PERMISSIONS
    // =====================================================

    function configureModalPermissions(task) {

        const isAssignedInvestigator =
            userRole === "INVESTIGATOR" &&
            Number(task.assigned_to) === userId;

        const canEditDetails = canManageTasks;

        const canUpdateStatus =
            canManageTasks || isAssignedInvestigator;

        $("modalTaskTitle").disabled = !canEditDetails;

        $("modalTaskDescription").disabled = !canEditDetails;

        $("modalTaskPriority").disabled = !canEditDetails;

        $("modalTaskDueDate").disabled = !canEditDetails;

        $("modalTaskStatus").disabled = !canUpdateStatus;

        $("modalTaskRemarks").disabled = !canUpdateStatus;

        $("saveTaskChangesButton").style.display =
            (canEditDetails || canUpdateStatus)
                ? "inline-block"
                : "none";

        if (!canEditDetails && !isAssignedInvestigator) {

            showMessage(
                "You can view this task, but you cannot modify it.",
                "info",
                "modalMessage"
            );
        }
    }


    // =====================================================
    // SAVE TASK DETAILS AND STATUS
    // =====================================================

    async function saveTaskChanges() {

        hideMessage("modalMessage");

        const taskId = Number(
            $("modalTaskId").value
        );

        const originalTask = allTasks.find(
            task => Number(task.id) === taskId
        );

        if (!originalTask) {
            showMessage(
                "Task information not found. Refresh the task list.",
                "danger",
                "modalMessage"
            );
            return;
        }

        const isAssignedInvestigator =
            userRole === "INVESTIGATOR" &&
            Number(originalTask.assigned_to) === userId;

        const canEditDetails = canManageTasks;

        const canUpdateStatus =
            canManageTasks || isAssignedInvestigator;

        const newStatus = $("modalTaskStatus").value;

        const oldStatus = originalTask.status;

        const remarks =
            $("modalTaskRemarks").value.trim();

        if (
            newStatus === "COMPLETED" &&
            oldStatus !== "COMPLETED" &&
            !remarks
        ) {
            showMessage(
                "Completion remarks are required before marking a task as completed.",
                "warning",
                "modalMessage"
            );
            return;
        }

        const button = $("saveTaskChangesButton");

        button.disabled = true;

        button.innerHTML = `
            <span class="spinner-border spinner-border-sm me-1"></span>
            Saving...
        `;

        try {

            // ---------------------------------------------
            // 1. UPDATE TASK DETAILS
            // Only ADMIN and STATION_OFFICER can edit details.
            // ---------------------------------------------

            if (canEditDetails) {

                const dueDateValue =
                    $("modalTaskDueDate").value;

                const updatePayload = {
                    task_title:
                        $("modalTaskTitle").value.trim(),

                    task_description:
                        $("modalTaskDescription").value.trim() || null,

                    priority:
                        $("modalTaskPriority").value,

                    due_date: dueDateValue
                        ? localDateTimeToISO(dueDateValue)
                        : null
                };

                if (updatePayload.task_title.length < 3) {
                    throw new Error(
                        "Task title must contain at least 3 characters."
                    );
                }

                await apiRequest(
                    `/api/tasks/${taskId}`,
                    {
                        method: "PUT",
                        body: JSON.stringify(updatePayload)
                    }
                );
            }

            // ---------------------------------------------
            // 2. UPDATE TASK STATUS
            // ---------------------------------------------

            if (
                canUpdateStatus &&
                newStatus !== oldStatus
            ) {

                const statusPayload = {
                    status: newStatus,
                    completion_remarks: remarks || null
                };

                await apiRequest(
                    `/api/tasks/${taskId}/status`,
                    {
                        method: "PATCH",
                        body: JSON.stringify(statusPayload)
                    }
                );

            } else if (
                canUpdateStatus &&
                newStatus === "COMPLETED" &&
                oldStatus === "COMPLETED" &&
                remarks !== (originalTask.completion_remarks || "")
            ) {

                // The status service can be called again to
                // update completion remarks on an already
                // completed task only if the backend permits it.
                // Avoid sending an unnecessary status request.
            }

            taskModal.hide();

            await loadTasks();

            showMessage(
                "Task information updated successfully.",
                "success"
            );

        } catch (error) {

            console.error("Update task error:", error);

            showMessage(
                error.message,
                "danger",
                "modalMessage"
            );

        } finally {

            button.disabled = false;

            button.innerHTML = `
                <i class="bi bi-save me-1"></i>
                Save Changes
            `;
        }
    }


    // =====================================================
    // EVENT LISTENERS
    // =====================================================

    $("createTaskForm").addEventListener(
        "submit",
        createTask
    );


    // Station change loads its investigators, FIRs and links.
    $("taskStation").addEventListener(
        "change",
        async () => {

            const stationId = $("taskStation").value;

            if (!stationId) {

                renderInvestigatorOptions([]);
                renderFIROptions([]);
                renderCaseLinkOptions([]);

                return;
            }

            await loadTaskOptions(stationId);
        }
    );


    $("refreshTasksButton").addEventListener(
        "click",
        loadTasks
    );


    $("searchTasks").addEventListener(
        "input",
        applyTaskFilters
    );


    $("filterStatus").addEventListener(
        "change",
        applyTaskFilters
    );


    $("filterPriority").addEventListener(
        "change",
        applyTaskFilters
    );


    $("filterDeadline").addEventListener(
        "change",
        applyTaskFilters
    );


    $("clearFiltersButton").addEventListener(
        "click",
        () => {

            $("searchTasks").value = "";
            $("filterStatus").value = "";
            $("filterPriority").value = "";
            $("filterDeadline").value = "";

            applyTaskFilters();
        }
    );


    $("tasksTableBody").addEventListener(
        "click",
        event => {

            const button = event.target.closest(
                "[data-task-action='view']"
            );

            if (!button) return;

            const taskId = Number(
                button.dataset.taskId
            );

            if (taskId) {
                openTaskDetails(taskId);
            }
        }
    );


    $("saveTaskChangesButton").addEventListener(
        "click",
        saveTaskChanges
    );


    // Show / hide create task form.
    $("openCreateTaskButton").addEventListener(
        "click",
        () => {

            $("createTaskSection").style.display = "block";

            $("createTaskSection").scrollIntoView({
                behavior: "smooth",
                block: "start"
            });
        }
    );


    $("closeCreateTaskButton").addEventListener(
        "click",
        () => {
            $("createTaskSection").style.display = "none";
        }
    );


    $("resetTaskButton").addEventListener(
        "click",
        () => {
            setTimeout(() => {
                $("taskPriority").value = "MEDIUM";
            }, 0);
        }
    );


    // Logout
    $("logoutButton").addEventListener(
        "click",
        event => {

            event.preventDefault();

            sessionStorage.clear();

            window.location.href = "/";
        }
    );


    // =====================================================
    // INITIALIZATION
    // =====================================================

    async function initializePage() {

        renderUserInformation();

        taskModal = new bootstrap.Modal(
            $("taskDetailsModal")
        );

        await loadTaskOptions();

        await loadTasks();
    }


    initializePage();

});
