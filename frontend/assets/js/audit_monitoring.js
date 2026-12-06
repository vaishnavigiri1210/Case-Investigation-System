
document.addEventListener("DOMContentLoaded", () => {

    const API_AUDIT = "/api/audit";
    const API_NOTIFICATIONS = "/api/notifications";

    const token = sessionStorage.getItem("access_token");

    const $ = (id) => document.getElementById(id);

    const PAGE_SIZE = 50;

    let currentOffset = 0;
    let currentTotal = 0;


    // =====================================================
    // AUTHENTICATION
    // =====================================================

    if (!token) {
        window.location.replace("/");
        return;
    }

    function authHeaders() {
        return {
            "Authorization": `Bearer ${token}`,
            "Content-Type": "application/json",
        };
    }


    async function apiRequest(url, options = {}) {

        const response = await fetch(url, {
            ...options,
            headers: {
                ...authHeaders(),
                ...(options.headers || {}),
            },
        });

        const data = await response.json().catch(() => ({}));

        if (response.status === 401) {
            sessionStorage.clear();
            window.location.replace("/");
            throw new Error("Session expired. Please login again.");
        }

        if (response.status === 403) {
            throw new Error(
                data.detail || "You are not authorized to access this data."
            );
        }

        if (!response.ok) {
            throw new Error(
                data.detail || "Unable to complete the request."
            );
        }

        return data;
    }


    // =====================================================
    // GENERAL HELPERS
    // =====================================================

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, char => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;",
        })[char]);
    }


    function formatNumber(value) {
        return Number(value || 0).toLocaleString("en-IN");
    }


    function formatDate(value) {

        if (!value) return "N/A";

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return "N/A";
        }

        return date.toLocaleString("en-IN", {
            day: "2-digit",
            month: "short",
            year: "numeric",
            hour: "2-digit",
            minute: "2-digit",
        });
    }


    function showMessage(message, type = "danger") {

        $("pageMessage").innerHTML = `
            <div class="alert alert-${type} alert-dismissible fade show">
                ${escapeHTML(message)}
                <button type="button"
                        class="btn-close"
                        data-bs-dismiss="alert">
                </button>
            </div>
        `;

        window.scrollTo({
            top: document.body.scrollHeight,
            behavior: "smooth",
        });
    }


    function actionBadge(action) {

        const value = String(action || "").toUpperCase();

        if (
            value.includes("FAILED") ||
            value.includes("LOCKED") ||
            value.includes("BLOCKED")
        ) {
            return `<span class="badge-soft badge-danger-soft">
                ${escapeHTML(value)}
            </span>`;
        }

        if (
            value.includes("SUCCESS") ||
            value.includes("APPROVED")
        ) {
            return `<span class="badge-soft badge-success-soft">
                ${escapeHTML(value)}
            </span>`;
        }

        return `<span class="badge-soft">
            ${escapeHTML(value || "UNKNOWN")}
        </span>`;
    }


    // =====================================================
    // SUMMARY
    // =====================================================

    async function loadSummary() {

        const data = await apiRequest(
            `${API_AUDIT}/summary`
        );

        $("totalEvents").textContent =
            formatNumber(data.total_events);

        $("todayEvents").textContent =
            formatNumber(data.today_events);

        $("failedLogins").textContent =
            formatNumber(data.failed_login_events);

        $("successfulLogins").textContent =
            formatNumber(data.successful_login_events);

        renderRecentActivity(data.recent_activity || []);
    }


    // =====================================================
    // AUDIT LOGS
    // =====================================================

    function buildAuditURL() {

        const params = new URLSearchParams();

        params.set("limit", PAGE_SIZE);
        params.set("offset", currentOffset);

        const action = $("actionFilter").value.trim();
        const entity = $("entityFilter").value.trim();
        const dateFrom = $("dateFrom").value;
        const dateTo = $("dateTo").value;

        if (action) params.set("action", action);
        if (entity) params.set("entity_type", entity);
        if (dateFrom) params.set("date_from", dateFrom);
        if (dateTo) params.set("date_to", dateTo);

        return `${API_AUDIT}/logs?${params.toString()}`;
    }


    async function loadAuditLogs() {

        $("auditTableBody").innerHTML = `
            <tr>
                <td colspan="7" class="empty-state">
                    Loading audit records...
                </td>
            </tr>
        `;

        const data = await apiRequest(buildAuditURL());

        currentTotal = Number(data.total || 0);

        $("auditRecordCount").textContent =
            `${formatNumber(currentTotal)} Records`;

        const items = data.items || [];

        if (!items.length) {

            $("auditTableBody").innerHTML = `
                <tr>
                    <td colspan="7" class="empty-state">
                        No audit records found for the selected filters.
                    </td>
                </tr>
            `;

        } else {

            $("auditTableBody").innerHTML = items.map(item => {

                const entity = item.entity_type
                    ? `${item.entity_type}${item.entity_id ? ` #${item.entity_id}` : ""}`
                    : "—";

                return `
                    <tr>
                        <td>#${escapeHTML(item.id)}</td>

                        <td>
                            <strong>${escapeHTML(item.user_name)}</strong>
                            <div class="text-secondary small">
                                ${escapeHTML(item.user_role || "System")}
                            </div>
                        </td>

                        <td>${actionBadge(item.action)}</td>

                        <td>${escapeHTML(entity)}</td>

                        <td style="min-width:180px">
                            ${escapeHTML(item.description || "—")}
                        </td>

                        <td>${escapeHTML(item.ip_address || "—")}</td>

                        <td style="white-space:nowrap">
                            ${escapeHTML(formatDate(item.created_at))}
                        </td>
                    </tr>
                `;
            }).join("");
        }

        const start = currentTotal === 0
            ? 0
            : currentOffset + 1;

        const end = Math.min(
            currentOffset + items.length,
            currentTotal
        );

        $("paginationInfo").textContent =
            `Showing ${start}–${end} of ${formatNumber(currentTotal)}`;

        $("previousPage").disabled = currentOffset <= 0;

        $("nextPage").disabled =
            currentOffset + PAGE_SIZE >= currentTotal;
    }


    // =====================================================
    // RECENT ACTIVITY
    // =====================================================

    function renderRecentActivity(items) {

        if (!items.length) {
            $("recentActivity").innerHTML = `
                <div class="empty-state">
                    No recent activity available.
                </div>
            `;
            return;
        }

        $("recentActivity").innerHTML = items.map(item => {

            const isSecurityEvent = [
                "LOGIN_FAILED",
                "LOGIN_LOCKED",
                "LOGIN_BLOCKED",
            ].includes(item.action);

            const icon = isSecurityEvent
                ? "bi-shield-exclamation"
                : "bi-activity";

            return `
                <div class="activity-item">

                    <div class="activity-icon">
                        <i class="bi ${icon}"></i>
                    </div>

                    <div class="flex-grow-1">
                        <strong>
                            ${escapeHTML(item.action)}
                            — ${escapeHTML(item.user_name)}
                        </strong>

                        <small>
                            ${escapeHTML(item.description || "Activity recorded")}
                        </small>

                        <div>
                            <small>
                                ${escapeHTML(formatDate(item.created_at))}
                            </small>
                        </div>
                    </div>

                </div>
            `;
        }).join("");
    }


    // =====================================================
    // NOTIFICATIONS
    // =====================================================

    async function loadUnreadCount() {

        const data = await apiRequest(
            `${API_NOTIFICATIONS}/unread-count`
        );

        const count = Number(data.unread_count || 0);

        $("unreadBadge").textContent =
            `${formatNumber(count)} Unread`;
    }


    async function loadNotifications() {

        const data = await apiRequest(
            `${API_NOTIFICATIONS}?limit=50&offset=0`
        );

        const items = data.items || [];

        if (!items.length) {

            $("notificationList").innerHTML = `
                <div class="empty-state">
                    No notifications available.
                </div>
            `;

            return;
        }

        $("notificationList").innerHTML = items.map(item => {

            const unreadClass = item.is_read ? "" : "unread";

            const priority = String(
                item.priority || "NORMAL"
            ).toUpperCase();

            return `
                <div class="notification-item ${unreadClass}">

                    <div class="d-flex justify-content-between gap-2">

                        <h6>
                            ${escapeHTML(item.title)}
                        </h6>

                        <span class="badge-soft">
                            ${escapeHTML(priority)}
                        </span>

                    </div>

                    <p>
                        ${escapeHTML(item.message)}
                    </p>

                    <div class="d-flex justify-content-between align-items-center">

                        <small>
                            ${escapeHTML(formatDate(item.created_at))}
                        </small>

                        ${
                            item.is_read
                            ? `<span class="text-secondary small">
                                <i class="bi bi-check2-all"></i> Read
                              </span>`
                            : `<button
                                class="btn btn-sm btn-outline-primary mark-read-button"
                                data-id="${escapeHTML(item.id)}">
                                Mark as read
                              </button>`
                        }

                    </div>

                </div>
            `;
        }).join("");
    }


    async function markNotificationRead(notificationId) {

        await apiRequest(
            `${API_NOTIFICATIONS}/${notificationId}/read`,
            {
                method: "PATCH",
            }
        );

        await Promise.all([
            loadNotifications(),
            loadUnreadCount(),
        ]);
    }


    async function markAllNotificationsRead() {

        const button = $("markAllReadButton");

        button.disabled = true;

        try {

            const result = await apiRequest(
                `${API_NOTIFICATIONS}/read-all`,
                {
                    method: "PATCH",
                }
            );

            await Promise.all([
                loadNotifications(),
                loadUnreadCount(),
            ]);

            showMessage(
                `${result.updated_count || 0} notification(s) marked as read.`,
                "success"
            );

        } finally {
            button.disabled = false;
        }
    }


    // =====================================================
    // PAGE REFRESH
    // =====================================================

    async function loadAll() {

        $("refreshButton").disabled = true;

        try {

            await Promise.all([
                loadSummary(),
                loadAuditLogs(),
                loadNotifications(),
                loadUnreadCount(),
            ]);

        } catch (error) {

            showMessage(error.message);

        } finally {

            $("refreshButton").disabled = false;
        }
    }


    // =====================================================
    // EVENT LISTENERS
    // =====================================================

    $("refreshButton").addEventListener(
        "click",
        loadAll
    );


    $("searchButton").addEventListener(
        "click",
        async () => {

            if (
                $("dateFrom").value &&
                $("dateTo").value &&
                $("dateFrom").value > $("dateTo").value
            ) {
                showMessage(
                    "From Date cannot be later than To Date."
                );
                return;
            }

            currentOffset = 0;

            try {
                await loadAuditLogs();
            } catch (error) {
                showMessage(error.message);
            }
        }
    );


    $("clearFilters").addEventListener(
        "click",
        async () => {

            $("actionFilter").value = "";
            $("entityFilter").value = "";
            $("dateFrom").value = "";
            $("dateTo").value = "";

            currentOffset = 0;

            try {
                await loadAuditLogs();
            } catch (error) {
                showMessage(error.message);
            }
        }
    );


    $("previousPage").addEventListener(
        "click",
        async () => {

            currentOffset = Math.max(
                0,
                currentOffset - PAGE_SIZE
            );

            try {
                await loadAuditLogs();
            } catch (error) {
                showMessage(error.message);
            }
        }
    );


    $("nextPage").addEventListener(
        "click",
        async () => {

            if (currentOffset + PAGE_SIZE >= currentTotal) {
                return;
            }

            currentOffset += PAGE_SIZE;

            try {
                await loadAuditLogs();
            } catch (error) {
                showMessage(error.message);
            }
        }
    );


    $("notificationList").addEventListener(
        "click",
        async (event) => {

            const button = event.target.closest(
                ".mark-read-button"
            );

            if (!button) return;

            button.disabled = true;

            try {

                await markNotificationRead(
                    button.dataset.id
                );

            } catch (error) {

                showMessage(error.message);
                button.disabled = false;
            }
        }
    );


    $("markAllReadButton").addEventListener(
        "click",
        async () => {

            try {
                await markAllNotificationsRead();
            } catch (error) {
                showMessage(error.message);
            }
        }
    );


    $("logoutButton").addEventListener(
        "click",
        () => {
            sessionStorage.clear();
            window.location.replace("/");
        }
    );


    // =====================================================
    // INITIAL LOAD
    // =====================================================

    loadAll();

});
