
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const API_BASE = "/api/notifications";
    const token = sessionStorage.getItem("access_token");
    const tokenType = sessionStorage.getItem("token_type") || "bearer";

    if (!token) {
        window.location.replace("/");
        return;
    }

    const PAGE_SIZE = 30;
    const MAX_FILES = 5;
    const MAX_FILE_SIZE = 10 * 1024 * 1024;

    const state = {
        all: { offset: 0, total: 0 },
        received: { offset: 0, total: 0 },
        sent: { offset: 0, total: 0 },
        trash: { offset: 0, total: 0 },
        activeTab: "all",
        conversationId: null,
        recipientOptions: {
            stations: [],
            users: []
        }
    };

    const $ = (id) => document.getElementById(id);

    // =====================================================
    // HELPERS
    // =====================================================

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, (char) => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        })[char]);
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

    function showAlert(message, type = "success") {
        const alert = $("pageAlert");

        if (!alert) return;

        alert.textContent = message;
        alert.className = `nc-alert show ${type}`;

        window.clearTimeout(showAlert.timer);

        showAlert.timer = window.setTimeout(() => {
            alert.className = "nc-alert";
        }, 4500);
    }

    async function apiRequest(url, options = {}) {
        const headers = new Headers(options.headers || {});

        headers.set("Authorization", `${tokenType} ${token}`);

        if (
            !(options.body instanceof FormData) &&
            options.body !== undefined
        ) {
            headers.set("Content-Type", "application/json");
        }

        const response = await fetch(url, {
            ...options,
            headers
        });

        if (response.status === 401) {
            sessionStorage.removeItem("access_token");
            sessionStorage.removeItem("token_type");

            window.location.replace("/");

            throw new Error("Session expired. Please login again.");
        }

        const contentType = response.headers.get("content-type") || "";

        let result = null;

        if (contentType.includes("application/json")) {
            result = await response.json();
        } else if (!response.ok) {
            result = {
                detail: await response.text()
            };
        }

        if (!response.ok) {
            throw new Error(
                result?.detail ||
                result?.message ||
                `Request failed (${response.status})`
            );
        }

        return result;
    }

    function setLoading(containerId, message = "Loading notifications...") {
        const container = $(containerId);

        if (!container) return;

        container.innerHTML = `
            <div class="nc-empty">
                <strong>${escapeHTML(message)}</strong>
                Please wait.
            </div>
        `;
    }

    function priorityTag(priority) {
        const value = String(priority || "NORMAL").toUpperCase();

        const className = ["LOW", "HIGH", "URGENT"].includes(value)
            ? value.toLowerCase()
            : "";

        return `
            <span class="nc-tag ${className}">
                ${escapeHTML(value)}
            </span>
        `;
    }

    function directionTag(direction) {
        const sent = direction === "SENT";

        return `
            <span class="nc-tag ${sent ? "sent" : "received"}">
                ${sent ? "SENT" : "RECEIVED"}
            </span>
        `;
    }

    function validateFiles(files) {
        if (files.length > MAX_FILES) {
            showAlert(`Maximum ${MAX_FILES} attachments are allowed.`, "error");
            return false;
        }

        for (const file of files) {
            if (file.size > MAX_FILE_SIZE) {
                showAlert(
                    `${file.name} exceeds the 10 MB limit.`,
                    "error"
                );

                return false;
            }
        }

        return true;
    }

    // =====================================================
    // ATTACHMENTS
    // =====================================================

    function renderAttachments(attachments) {
        if (!Array.isArray(attachments) || !attachments.length) {
            return "";
        }

        return `
            <div class="nc-attachments">
                ${attachments.map(file => `
                    <button
                        class="nc-attachment"
                        type="button"
                        data-download-id="${Number(file.id)}">

                        ↓ ${escapeHTML(file.original_filename)}

                    </button>
                `).join("")}
            </div>
        `;
    }

    function renderChatAttachments(attachments) {
        if (!Array.isArray(attachments) || !attachments.length) {
            return "";
        }

        return `
            <div class="nc-chat-attachments">
                ${attachments.map(file => `
                    <button
                        class="nc-chat-attachment"
                        type="button"
                        data-download-id="${Number(file.id)}">

                        <span>↓</span>
                        ${escapeHTML(file.original_filename)}

                    </button>
                `).join("")}
            </div>
        `;
    }

    // =====================================================
    // NOTIFICATION CARD
    // =====================================================

    function renderNotification(item) {
        const sent = item.direction === "SENT";
        const isTrash = state.activeTab === "trash";

        const person = sent
            ? (item.recipient_name || "Recipient")
            : (item.sender_name || "System");

        const role = sent
            ? item.recipient_role
            : item.sender_role;

        const station = sent
            ? item.recipient_station
            : item.sender_station;

        const isUnread = !sent && Number(item.is_read) === 0;

        const readLabel = sent
            ? (
                Number(item.is_read) === 1
                    ? `Read by recipient · ${formatDate(item.read_at)}`
                    : "Not read yet"
            )
            : (
                Number(item.is_read) === 1
                    ? "Read"
                    : "Unread"
            );

        const replyCount = Number(item.reply_count || 0);
        const unreadReplies = Number(item.unread_reply_count || 0);

        const cardClass = [
            "nc-item",
            isUnread && !isTrash ? "unread" : "",
            isTrash ? "deleted" : ""
        ].filter(Boolean).join(" ");

        const actions = isTrash
            ? `
                <button
                    class="nc-small-btn restore"
                    type="button"
                    data-restore-id="${Number(item.id)}">

                    Restore

                </button>
            `
            : `
                ${!sent && isUnread ? `
                    <button
                        class="nc-small-btn"
                        type="button"
                        data-mark-read="${Number(item.id)}">

                        Mark as Read

                    </button>
                ` : ""}

                <button
                    class="nc-small-btn danger"
                    type="button"
                    data-delete-id="${Number(item.id)}">

                    Delete

                </button>
            `;

        return `
            <article class="${cardClass}">

                <div class="nc-avatar">
                    ${escapeHTML((person.trim()[0] || "?").toUpperCase())}
                </div>

                <div>

                    <div class="nc-item-top">

                        <div>

                            <h3 class="nc-item-title">
                                ${escapeHTML(item.title)}
                            </h3>

                            <div class="nc-item-meta">

                                ${sent ? "To" : "From"}:

                                <strong>
                                    ${escapeHTML(person)}
                                </strong>

                                ${role ? ` · ${escapeHTML(role)}` : ""}

                                ${station ? ` · ${escapeHTML(station)}` : ""}

                                <br>

                                ${formatDate(item.created_at)}

                            </div>

                        </div>

                        <div class="nc-tags">

                            ${directionTag(item.direction)}

                            ${priorityTag(item.priority)}

                            ${!isTrash ? `
                                <span class="nc-tag">
                                    ${escapeHTML(readLabel)}
                                </span>
                            ` : `
                                <span class="nc-tag">
                                    Deleted
                                </span>
                            `}

                        </div>

                    </div>

                    <p class="nc-item-message">
                        ${escapeHTML(item.message)}
                    </p>

                    ${renderAttachments(item.attachments)}

                    <div class="nc-item-actions">

                        <button
                            class="nc-small-btn"
                            type="button"
                            data-conversation-id="${Number(item.id)}">

                            Open Conversation

                            ${replyCount ? `(${replyCount} replies)` : ""}

                            ${unreadReplies ? ` · ${unreadReplies} new` : ""}

                        </button>

                        ${actions}

                    </div>

                </div>

            </article>
        `;
    }

    // =====================================================
    // LOAD NOTIFICATION LIST
    // =====================================================

    async function loadList(tab) {
        const configs = {
            all: {
                box: "ALL",
                list: "allList",
                status: $("allStatus")?.value || "ALL",
                priority: $("allPriority")?.value || ""
            },

            received: {
                box: "RECEIVED",
                list: "receivedList",
                status: $("receivedStatus")?.value || "ALL",
                priority: $("receivedPriority")?.value || ""
            },

            sent: {
                box: "SENT",
                list: "sentList",
                status: "ALL",
                priority: $("sentPriority")?.value || ""
            },

            trash: {
                box: "TRASH",
                list: "trashList",
                status: "ALL",
                priority: ""
            }
        };

        const config = configs[tab];

        if (!config) return;

        const current = state[tab];

        if (!current) return;

        setLoading(config.list);

        const params = new URLSearchParams({
            box: config.box,
            status: config.status,
            limit: String(PAGE_SIZE),
            offset: String(current.offset)
        });

        if (config.priority) {
            params.set("priority", config.priority);
        }

        try {
            const data = await apiRequest(
                `${API_BASE}?${params.toString()}`
            );

            current.total = Number(data.total || 0);

            const items = Array.isArray(data.items)
                ? data.items
                : [];

            $(config.list).innerHTML = items.length
                ? items.map(renderNotification).join("")
                : `
                    <div class="nc-empty">
                        <strong>No notifications found</strong>
                        There are no notifications matching this filter.
                    </div>
                `;

            const start = current.total === 0
                ? 0
                : current.offset + 1;

            const end = Math.min(
                current.offset + items.length,
                current.total
            );

            const pageInfo = $(`${tab}PageInfo`);
            const previous = $(`${tab}Prev`);
            const next = $(`${tab}Next`);

            if (pageInfo) {
                pageInfo.textContent =
                    `Showing ${start}–${end} of ${current.total}`;
            }

            if (previous) {
                previous.disabled = current.offset <= 0;
            }

            if (next) {
                next.disabled =
                    current.offset + PAGE_SIZE >= current.total;
            }

        } catch (error) {
            $(config.list).innerHTML = `
                <div class="nc-empty">
                    <strong>Unable to load notifications</strong>
                    ${escapeHTML(error.message)}
                </div>
            `;

            showAlert(error.message, "error");
        }
    }

    // =====================================================
    // STATISTICS
    // =====================================================

    async function loadStats() {
        try {
            const [all, received, sent, unread] = await Promise.all([
                apiRequest(`${API_BASE}?box=ALL&limit=1&offset=0`),

                apiRequest(`${API_BASE}?box=RECEIVED&limit=1&offset=0`),

                apiRequest(`${API_BASE}?box=SENT&limit=1&offset=0`),

                apiRequest(`${API_BASE}/unread-count`)
            ]);

            $("statAll").textContent = Number(all.total || 0);

            $("statReceived").textContent =
                Number(received.total || 0);

            $("statSent").textContent =
                Number(sent.total || 0);

            $("statUnread").textContent =
                Number(unread.unread_count || 0);

        } catch (error) {
            console.error("Notification stats error:", error);
        }
    }

    async function refreshCurrent() {
        const tab = state.activeTab === "compose"
            ? "all"
            : state.activeTab;

        await Promise.all([
            loadStats(),
            loadList(tab)
        ]);
    }

    // =====================================================
    // TAB SWITCHING
    // =====================================================

    function switchTab(tab) {
        if (!["all", "received", "sent", "trash", "compose"].includes(tab)) {
            return;
        }

        state.activeTab = tab;

        document.querySelectorAll(".nc-tab").forEach(button => {
            button.classList.toggle(
                "active",
                button.dataset.tab === tab
            );
        });

        document.querySelectorAll(".nc-panel").forEach(panel => {
            panel.classList.toggle(
                "active",
                panel.id === `panel-${tab}`
            );
        });

        if (tab !== "compose") {
            loadList(tab);
        }
    }

    // =====================================================
    // RECIPIENT OPTIONS
    // =====================================================

    async function loadRecipientOptions() {
        try {
            const data = await apiRequest(
                `${API_BASE}/recipient-options`
            );

            state.recipientOptions = data;

            $("stationSelect").innerHTML =
                `<option value="">Select station</option>` +
                (data.stations || []).map(station => `
                    <option value="${Number(station.id)}">
                        ${escapeHTML(station.station_name)}
                        ${station.station_code
                            ? ` (${escapeHTML(station.station_code)})`
                            : ""}
                    </option>
                `).join("");

            $("userSelect").innerHTML =
                `<option value="">Select user</option>` +
                (data.users || []).map(user => `
                    <option value="${Number(user.id)}">
                        ${escapeHTML(user.full_name)}
                        · ${escapeHTML(user.role)}
                        ${user.station_name
                            ? ` · ${escapeHTML(user.station_name)}`
                            : ""}
                    </option>
                `).join("");

        } catch (error) {
            showAlert(
                `Recipient list could not be loaded: ${error.message}`,
                "error"
            );
        }
    }

    function updateRecipientFields() {
        const type = $("recipientType").value;

        $("userField").hidden = type !== "USER";
        $("stationField").hidden = type !== "STATION";
        $("roleField").hidden = type !== "ROLE";

        $("userSelect").required = type === "USER";
        $("stationSelect").required = type === "STATION";
        $("roleSelect").required = type === "ROLE";
    }

    // =====================================================
    // SEND NOTIFICATION
    // =====================================================

    async function sendNotification(event) {
        event.preventDefault();

        const form = $("sendForm");
        const files = Array.from($("notificationFiles").files);

        if (!validateFiles(files)) {
            return;
        }

        const formData = new FormData();

        formData.append(
            "recipient_type",
            $("recipientType").value
        );

        formData.append(
            "title",
            $("notificationTitle").value.trim()
        );

        formData.append(
            "message",
            $("notificationMessage").value.trim()
        );

        formData.append(
            "priority",
            $("prioritySelect").value
        );

        if ($("recipientType").value === "USER") {
            formData.append(
                "recipient_user_id",
                $("userSelect").value
            );
        }

        if ($("recipientType").value === "STATION") {
            formData.append(
                "station_id",
                $("stationSelect").value
            );
        }

        if ($("recipientType").value === "ROLE") {
            formData.append(
                "role_target",
                $("roleSelect").value
            );
        }

        files.forEach(file => {
            formData.append("attachments", file);
        });

        const button = $("sendBtn");

        button.disabled = true;
        button.textContent = "Sending...";

        try {
            const result = await apiRequest(
                `${API_BASE}/send`,
                {
                    method: "POST",
                    body: formData
                }
            );

            showAlert(
                `${result.message} Delivered to ${result.recipient_count} recipient(s).`,
                "success"
            );

            form.reset();

            $("selectedFiles").textContent = "";

            updateRecipientFields();

            state.all.offset = 0;
            state.sent.offset = 0;

            await Promise.all([
                loadStats(),
                loadList("sent")
            ]);

            switchTab("sent");

        } catch (error) {
            showAlert(error.message, "error");

        } finally {
            button.disabled = false;
            button.textContent = "Send Notification";
        }
    }

    // =====================================================
    // MARK AS READ
    // =====================================================

    async function markAsRead(notificationId) {
        try {
            await apiRequest(
                `${API_BASE}/${notificationId}/read`,
                {
                    method: "PATCH"
                }
            );

            showAlert("Notification marked as read.");

            await Promise.all([
                loadStats(),
                loadList(state.activeTab)
            ]);

        } catch (error) {
            showAlert(error.message, "error");
        }
    }

    async function markAllRead() {
        try {
            await apiRequest(
                `${API_BASE}/read-all`,
                {
                    method: "PATCH"
                }
            );

            showAlert(
                "All received notifications marked as read."
            );

            await Promise.all([
                loadStats(),
                loadList("all"),
                loadList("received")
            ]);

        } catch (error) {
            showAlert(error.message, "error");
        }
    }

    // =====================================================
    // DELETE NOTIFICATION - SOFT DELETE
    // =====================================================

    async function deleteNotification(notificationId) {
        const confirmed = window.confirm(
            "Move this notification to Deleted? You can restore it later."
        );

        if (!confirmed) return;

        try {
            await apiRequest(
                `${API_BASE}/${notificationId}`,
                {
                    method: "DELETE"
                }
            );

            showAlert(
                "Notification moved to Deleted successfully."
            );

            await Promise.all([
                loadStats(),
                loadList(state.activeTab)
            ]);

        } catch (error) {
            showAlert(error.message, "error");
        }
    }

    // =====================================================
    // RESTORE NOTIFICATION
    // =====================================================

    async function restoreNotification(notificationId) {
        try {
            await apiRequest(
                `${API_BASE}/${notificationId}/restore`,
                {
                    method: "PATCH"
                }
            );

            showAlert(
                "Notification restored successfully."
            );

            state.trash.offset = 0;

            await Promise.all([
                loadStats(),
                loadList("trash")
            ]);

        } catch (error) {
            showAlert(error.message, "error");
        }
    }

    // =====================================================
    // DOWNLOAD ATTACHMENT
    // =====================================================

    async function downloadAttachment(attachmentId) {
        try {
            const response = await fetch(
                `${API_BASE}/attachments/${attachmentId}/download`,
                {
                    headers: {
                        Authorization: `${tokenType} ${token}`
                    }
                }
            );

            if (response.status === 401) {
                sessionStorage.removeItem("access_token");
                sessionStorage.removeItem("token_type");

                window.location.replace("/");
                return;
            }

            if (!response.ok) {
                let message = "Unable to download attachment.";

                try {
                    const data = await response.json();
                    message = data.detail || message;
                } catch (_) {
                    // Keep default message.
                }

                throw new Error(message);
            }

            const blob = await response.blob();

            const disposition =
                response.headers.get("content-disposition") || "";

            const match = disposition.match(
                /filename\*?=(?:UTF-8''|")?([^";]+)/i
            );

            const filename = match
                ? decodeURIComponent(match[1].replace(/"/g, ""))
                : `attachment-${attachmentId}`;

            const url = URL.createObjectURL(blob);

            const link = document.createElement("a");

            link.href = url;
            link.download = filename;

            document.body.appendChild(link);

            link.click();
            link.remove();

            window.setTimeout(() => {
                URL.revokeObjectURL(url);
            }, 1000);

        } catch (error) {
            showAlert(error.message, "error");
        }
    }

    // =====================================================
    // CONVERSATION MESSAGE
    // =====================================================

    function renderConversationMessage(message, currentUserId) {
        const mine =
            Number(message.sender_user_id) === Number(currentUserId);

        return `
            <div class="nc-chat-message ${mine ? "mine" : ""}">

                <div class="nc-chat-sender">

                    ${escapeHTML(
                        message.sender_name || (mine ? "You" : "User")
                    )}

                    ${message.sender_role
                        ? ` · ${escapeHTML(message.sender_role)}`
                        : ""}

                </div>

                ${message.message
                    ? `
                        <div class="nc-chat-text">
                            ${escapeHTML(message.message)}
                        </div>
                    `
                    : ""}

                ${renderChatAttachments(message.attachments)}

                <div class="nc-chat-time">

                    ${formatDate(message.created_at)}

                    ${mine
                        ? ""
                        : (
                            Number(message.is_read) === 1
                                ? " · Read"
                                : " · New"
                        )}

                </div>

            </div>
        `;
    }

    // =====================================================
    // OPEN CONVERSATION
    // =====================================================

    async function openConversation(notificationId) {
        state.conversationId = notificationId;

        $("conversationMessages").innerHTML = `
            <div class="nc-empty">
                <strong>Loading conversation...</strong>
                Please wait.
            </div>
        `;

        $("conversationModal").classList.add("show");

        try {
            const data = await apiRequest(
                `${API_BASE}/${notificationId}/conversation`
            );

            const root = data.notification;

            window.currentUserId = Number(data.current_user_id);

            const replies = Array.isArray(data.replies)
                ? data.replies
                : [];

            if (!root) {
                throw new Error("Notification details not found.");
            }

            $("conversationTitle").textContent =
                root.title || "Conversation";

            $("conversationSubtitle").textContent =
                `Original notification · ${formatDate(root.created_at)}`;

            const originalMessage = `
                <div class="nc-chat-message">

                    <div class="nc-chat-sender">
                        Original Notification
                    </div>

                    <div class="nc-chat-text">
                        ${escapeHTML(root.message)}
                    </div>

                    ${renderChatAttachments(root.attachments)}

                    <div class="nc-chat-time">
                        ${formatDate(root.created_at)}
                    </div>

                </div>
            `;

            const replyHTML = replies.map(reply =>
                renderConversationMessage(
                    reply,
                    window.currentUserId
                )
            ).join("");

            $("conversationMessages").innerHTML =
                originalMessage +
                (replyHTML || `
                    <div class="nc-empty">
                        <strong>No replies yet</strong>
                        Start the conversation by sending a reply.
                    </div>
                `);

            $("conversationMessages").scrollTop =
                $("conversationMessages").scrollHeight;

            await Promise.all([
                loadStats(),
                loadList(
                    state.activeTab === "compose"
                        ? "all"
                        : state.activeTab
                )
            ]);

        } catch (error) {
            console.error("Open conversation error:", error);

            $("conversationMessages").innerHTML = `
                <div class="nc-empty">
                    <strong>Unable to open conversation</strong>
                    ${escapeHTML(error.message)}
                </div>
            `;

            showAlert(error.message, "error");
        }
    }

    // =====================================================
    // REPLY ATTACHMENT PREVIEW
    // =====================================================

    function updateReplyFiles() {
        const files = Array.from($("replyFiles").files);

        $("replySelectedFiles").textContent = files.length
            ? files.map(file =>
                `${file.name} (${(file.size / 1024 / 1024).toFixed(2)} MB)`
            ).join(" · ")
            : "";
    }

    // =====================================================
    // SEND REPLY WITH ATTACHMENTS
    // =====================================================

    async function sendReply(event) {
        event.preventDefault();

        if (!state.conversationId) return;

        const message = $("replyMessage").value.trim();

        const files = Array.from(
            $("replyFiles").files
        );

        if (!message && files.length === 0) {
            showAlert(
                "Enter a reply message or select an attachment.",
                "error"
            );

            return;
        }

        if (!validateFiles(files)) {
            return;
        }

        const button = $("replyBtn");

        button.disabled = true;
        button.textContent = "Sending...";

        const formData = new FormData();

        formData.append("message", message);

        files.forEach(file => {
            formData.append("attachments", file);
        });

        try {
            await apiRequest(
                `${API_BASE}/${state.conversationId}/reply`,
                {
                    method: "POST",
                    body: formData
                }
            );

            $("replyMessage").value = "";
            $("replyFiles").value = "";
            $("replySelectedFiles").textContent = "";

            await openConversation(state.conversationId);

            showAlert("Reply sent successfully.");

        } catch (error) {
            showAlert(error.message, "error");

        } finally {
            button.disabled = false;
            button.textContent = "Send Reply";
        }
    }

    // =====================================================
    // CLOSE CONVERSATION
    // =====================================================

    function closeConversation() {
        $("conversationModal").classList.remove("show");

        state.conversationId = null;

        $("replyMessage").value = "";
        $("replyFiles").value = "";
        $("replySelectedFiles").textContent = "";
    }

    // =====================================================
    // TAB EVENTS
    // =====================================================

    document.querySelectorAll(".nc-tab").forEach(button => {
        button.addEventListener("click", () => {
            switchTab(button.dataset.tab);
        });
    });

    // =====================================================
    // FILTER EVENTS
    // =====================================================

    ["allStatus", "allPriority"].forEach(id => {
        $(id).addEventListener("change", () => {
            state.all.offset = 0;
            loadList("all");
        });
    });

    ["receivedStatus", "receivedPriority"].forEach(id => {
        $(id).addEventListener("change", () => {
            state.received.offset = 0;
            loadList("received");
        });
    });

    $("sentPriority").addEventListener("change", () => {
        state.sent.offset = 0;
        loadList("sent");
    });

    // =====================================================
    // PAGINATION
    // =====================================================

    ["all", "received", "sent", "trash"].forEach(tab => {
        const previous = $(`${tab}Prev`);
        const next = $(`${tab}Next`);

        if (previous) {
            previous.addEventListener("click", () => {
                state[tab].offset = Math.max(
                    0,
                    state[tab].offset - PAGE_SIZE
                );

                loadList(tab);
            });
        }

        if (next) {
            next.addEventListener("click", () => {
                if (
                    state[tab].offset + PAGE_SIZE <
                    state[tab].total
                ) {
                    state[tab].offset += PAGE_SIZE;
                    loadList(tab);
                }
            });
        }
    });

    // =====================================================
    // LIST ACTIONS
    // =====================================================

    document.addEventListener("click", event => {

        const readButton = event.target.closest("[data-mark-read]");

        if (readButton) {
            markAsRead(
                Number(readButton.dataset.markRead)
            );

            return;
        }

        const deleteButton = event.target.closest("[data-delete-id]");

        if (deleteButton) {
            deleteNotification(
                Number(deleteButton.dataset.deleteId)
            );

            return;
        }

        const restoreButton = event.target.closest("[data-restore-id]");

        if (restoreButton) {
            restoreNotification(
                Number(restoreButton.dataset.restoreId)
            );

            return;
        }

        const conversationButton =
            event.target.closest("[data-conversation-id]");

        if (conversationButton) {
            openConversation(
                Number(conversationButton.dataset.conversationId)
            );

            return;
        }

        const downloadButton =
            event.target.closest("[data-download-id]");

        if (downloadButton) {
            downloadAttachment(
                Number(downloadButton.dataset.downloadId)
            );
        }
    });

    // =====================================================
    // COMPOSE EVENTS
    // =====================================================

    $("recipientType").addEventListener(
        "change",
        updateRecipientFields
    );

    $("sendForm").addEventListener(
        "submit",
        sendNotification
    );

    $("sendForm").addEventListener("reset", () => {
        window.setTimeout(() => {
            updateRecipientFields();

            $("selectedFiles").textContent = "";
        }, 0);
    });

    $("notificationFiles").addEventListener("change", () => {
        const files = Array.from(
            $("notificationFiles").files
        );

        $("selectedFiles").textContent = files.length
            ? files.map(file =>
                `${file.name} (${(file.size / 1024 / 1024).toFixed(2)} MB)`
            ).join(" · ")
            : "";
    });

    // =====================================================
    // MARK ALL AS READ
    // =====================================================

    $("allMarkRead").addEventListener(
        "click",
        markAllRead
    );

    $("receivedMarkRead").addEventListener(
        "click",
        markAllRead
    );

    // =====================================================
    // REFRESH
    // =====================================================

    $("refreshBtn").addEventListener("click", async () => {
        await refreshCurrent();

        showAlert("Notification Center refreshed.");
    });

    // Deleted tab refresh button
    if ($("trashRefresh")) {
        $("trashRefresh").addEventListener("click", async () => {
            state.trash.offset = 0;

            await loadList("trash");

            showAlert("Deleted notifications refreshed.");
        });
    }

    // =====================================================
    // CONVERSATION EVENTS
    // =====================================================

    $("closeConversation").addEventListener(
        "click",
        closeConversation
    );

    $("conversationModal").addEventListener("click", event => {
        if (event.target === $("conversationModal")) {
            closeConversation();
        }
    });

    $("replyForm").addEventListener(
        "submit",
        sendReply
    );

    if ($("replyFiles")) {
        $("replyFiles").addEventListener(
            "change",
            updateReplyFiles
        );
    }

    // =====================================================
    // INITIAL PAGE LOAD
    // =====================================================

    updateRecipientFields();

    loadRecipientOptions();

    loadStats();

    loadList("all");

});
