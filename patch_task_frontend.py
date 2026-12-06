
from pathlib import Path

ROOT = Path(__file__).resolve().parent

APP_PATH = ROOT / "frontend" / "assets" / "js" / "app.js"
TASKS_PATH = ROOT / "frontend" / "assets" / "js" / "tasks.js"
HTML_PATH = ROOT / "frontend" / "coordination.html"


def replace_exact(path, old, new, expected=1):
    content = path.read_text(encoding="utf-8")
    count = content.count(old)

    if count != expected:
        raise RuntimeError(
            f"{path}: expected {expected} occurrence(s), found {count}. "
            "No further changes were made."
        )

    backup = path.with_suffix(path.suffix + ".bak")
    backup.write_text(content, encoding="utf-8")

    path.write_text(content.replace(old, new), encoding="utf-8")


# 1. Add Task Coordination to Chief Officer and Investigator menus.
replace_exact(
    APP_PATH,
    '                    ["Person Management", "person_management.html", "♙"],',
    '                    ["Task Coordination", "coordination.html", "☷"],\n'
    '                    ["Person Management", "person_management.html", "♙"],',
    expected=2,
)


# 2. Allow Chief Officer and Investigator to access coordination.html.
replace_exact(
    APP_PATH,
    '        STATION_OFFICER: [\n'
    '            "dashboard.html",\n'
    '            "fir_management.html",',
    '        STATION_OFFICER: [\n'
    '            "dashboard.html",\n'
    '            "fir_management.html",\n'
    '            "coordination.html",',
)

replace_exact(
    APP_PATH,
    '        INVESTIGATOR: [\n'
    '            "dashboard.html",\n'
    '            "fir_management.html",',
    '        INVESTIGATOR: [\n'
    '            "dashboard.html",\n'
    '            "fir_management.html",\n'
    '            "coordination.html",',
)


# 3. Normalize Chief Officer role for frontend permissions.
replace_exact(
    TASKS_PATH,
    '    const userRole = currentUser.role || "";\n'
    '    const userId = Number(currentUser.id || 0);\n\n'
    '    const canManageTasks = [\n'
    '        "ADMIN",\n'
    '        "STATION_OFFICER"\n'
    '    ].includes(userRole);',
    '    const rawUserRole = String(currentUser.role || "").toUpperCase();\n'
    '    const userRole = rawUserRole === "CHIEF_OFFICER"\n'
    '        ? "STATION_OFFICER"\n'
    '        : rawUserRole;\n'
    '    const userId = Number(currentUser.id || 0);\n\n'
    '    const canManageTasks = [\n'
    '        "ADMIN",\n'
    '        "STATION_OFFICER"\n'
    '    ].includes(userRole);',
)


# 4. Handle direct and wrapped task API responses.
replace_exact(
    TASKS_PATH,
    '            allTasks = Array.isArray(data.items)\n'
    '                ? data.items\n'
    '                : [];',
    '            const taskPayload = (\n'
    '                data && data.data && typeof data.data === "object"\n'
    '                    ? data.data\n'
    '                    : data\n'
    '            );\n\n'
    '            allTasks = Array.isArray(taskPayload.items)\n'
    '                ? taskPayload.items\n'
    '                : Array.isArray(taskPayload.tasks)\n'
    '                    ? taskPayload.tasks\n'
    '                    : [];',
)


# 5. Give the task-list heading an ID.
replace_exact(
    HTML_PATH,
    '                        <div class="section-heading">\n'
    '                            <i class="bi bi-clipboard-check me-2 text-primary"></i>\n'
    '                            Investigation Tasks',
    '                        <div class="section-heading" id="taskListHeading">\n'
    '                            <i class="bi bi-clipboard-check me-2 text-primary"></i>\n'
    '                            Investigation Tasks',
)


# 6. Display My Assigned Tasks for investigators.
replace_exact(
    TASKS_PATH,
    '        $("userAvatar").textContent =\n'
    '            name.trim().charAt(0).toUpperCase() || "U";\n\n'
    '        if (!canManageTasks) {',
    '        $("userAvatar").textContent =\n'
    '            name.trim().charAt(0).toUpperCase() || "U";\n\n'
    '        const taskHeading = $("taskListHeading");\n'
    '        if (taskHeading) {\n'
    '            taskHeading.textContent = userRole === "INVESTIGATOR"\n'
    '                ? "My Assigned Tasks"\n'
    '                : "Investigation Tasks";\n'
    '        }\n\n'
    '        if (!canManageTasks) {',
)


# 7. Explain automatic task visibility.
replace_exact(
    HTML_PATH,
    '                            Review task ownership, deadlines, priorities and progress.',
    '                            Automatically allocated tasks appear here after the optimizer saves the assignment. Review ownership, deadlines, priority and progress.',
)


# 8. Show a suitable empty state for each role.
replace_exact(
    TASKS_PATH,
    '        if (!tasks.length) {\n\n'
    '            tbody.innerHTML = `\n'
    '                <tr>\n'
    '                    <td colspan="7">\n'
    '                        <div class="empty-state">\n'
    '                            <i class="bi bi-clipboard2-x"></i>\n'
    '                            <h6>No tasks found</h6>\n'
    '                            <p>Try changing the filters or create a new task.</p>\n'
    '                        </div>\n'
    '                    </td>\n'
    '                </tr>\n'
    '            `;\n\n'
    '            $("taskCountLabel").textContent =\n'
    '                "Showing 0 tasks";\n\n'
    '            return;\n'
    '        }',
    '        if (!tasks.length) {\n\n'
    '            const emptyTitle = userRole === "INVESTIGATOR"\n'
    '                ? "No tasks assigned yet"\n'
    '                : "No tasks found";\n'
    '            const emptyDescription = userRole === "INVESTIGATOR"\n'
    '                ? "New tasks will appear here automatically after the optimizer assigns them to your account."\n'
    '                : canManageTasks\n'
    '                    ? "Try changing the filters or create a new task."\n'
    '                    : "Try changing the filters.";\n\n'
    '            tbody.innerHTML = `\n'
    '                <tr>\n'
    '                    <td colspan="7">\n'
    '                        <div class="empty-state">\n'
    '                            <i class="bi bi-clipboard2-x"></i>\n'
    '                            <h6>${escapeHTML(emptyTitle)}</h6>\n'
    '                            <p>${escapeHTML(emptyDescription)}</p>\n'
    '                        </div>\n'
    '                    </td>\n'
    '                </tr>\n'
    '            `;\n\n'
    '            $("taskCountLabel").textContent =\n'
    '                "Showing 0 tasks";\n\n'
    '            return;\n'
    '        }',
)


# 9. Display the logged-in investigator's name.
replace_exact(
    TASKS_PATH,
    '    function getInvestigatorName(investigatorId) {\n\n'
    '        const investigator =',
    '    function getInvestigatorName(investigatorId) {\n\n'
    '        if (Number(investigatorId) === userId) {\n'
    '            return currentUser.full_name || currentUser.username || "My Account";\n'
    '        }\n\n'
    '        const investigator =',
)


# 10. Refresh tasks when the user returns to the page.
replace_exact(
    TASKS_PATH,
    '    $("refreshTasksButton").addEventListener(\n'
    '        "click",\n'
    '        loadTasks\n'
    '    );',
    '    $("refreshTasksButton").addEventListener(\n'
    '        "click",\n'
    '        loadTasks\n'
    '    );\n\n'
    '    window.addEventListener("focus", () => {\n'
    '        if (document.visibilityState === "visible") {\n'
    '            loadTasks();\n'
    '        }\n'
    '    });',
)


print("\nTask frontend patch applied successfully.")
print("\nUpdated files:")
print("1. frontend/assets/js/app.js")
print("2. frontend/assets/js/tasks.js")
print("3. frontend/coordination.html")
print("\nOriginal files backed up as *.bak")
