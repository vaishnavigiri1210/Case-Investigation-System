"use strict";

const API = "/api/investigation-intelligence";

const firSelect = document.getElementById("firSelect");
const timelineContainer = document.getElementById("timelineContainer");
const typeFilter = document.getElementById("typeFilter");
const eventForm = document.getElementById("eventForm");

let selectedFirId = null;
let timelineItems = [];

function getToken() {
    return (
        sessionStorage.getItem("access_token") ||
        sessionStorage.getItem("token") ||
        localStorage.getItem("access_token") ||
        localStorage.getItem("token")
    );
}

async function api(url, options = {}) {
    const token = getToken();

    if (!token) {
        window.location.href = "/pages/login.html";
        throw new Error("Authentication required.");
    }

    const response = await fetch(url, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            "Authorization": `Bearer ${token}`,
            ...(options.headers || {})
        }
    });

    if (response.status === 401) {
        window.location.href = "/pages/login.html";
        throw new Error("Session expired.");
    }

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(data.detail || "Request failed.");
    }

    return data;
}

function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[char]);
}

function formatDate(value) {
    if (!value) return "Date unavailable";

    const parsed = new Date(value);

    if (Number.isNaN(parsed.getTime())) {
        return escapeHtml(value);
    }

    return parsed.toLocaleString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit"
    });
}

async function loadFirs() {
    const data = await api(`${API}/firs`);

    firSelect.innerHTML = "";

    if (!data.items || !data.items.length) {
        firSelect.innerHTML = `<option value="">No accessible FIRs</option>`;
        return;
    }

    data.items.forEach(fir => {
        const option = document.createElement("option");
        option.value = fir.id;
        option.textContent =
            `${fir.fir_number || "FIR"} — ${fir.title || ""}`;

        firSelect.appendChild(option);
    });

    const queryFir = new URLSearchParams(location.search).get("fir_id");

    if (queryFir && data.items.some(x => String(x.id) === queryFir)) {
        firSelect.value = queryFir;
    }

    selectedFirId = Number(firSelect.value);

    await loadTimeline();
}

async function loadTimeline() {
    if (!selectedFirId) return;

    timelineContainer.innerHTML = `
        <div class="text-center py-4">
            <div class="spinner-border text-primary"></div>
            <p class="muted mt-2">Loading timeline...</p>
        </div>
    `;

    try {
        const data = await api(
            `${API}/timeline/${selectedFirId}`
        );

        timelineItems = data.items || [];
        renderTimeline();

    } catch (error) {
        timelineContainer.innerHTML = `
            <div class="alert alert-danger">
                ${escapeHtml(error.message)}
            </div>
        `;
    }
}

function eventIcon(type) {
    const icons = {
        FIR: "bi-file-earmark-text",
        EVIDENCE: "bi-camera",
        TASK: "bi-list-check",
        OFFICER: "bi-person-badge",
        INVESTIGATION_CHAIN: "bi-diagram-3",
        CUSTOM: "bi-calendar-event"
    };

    return icons[type] || "bi-clock";
}

function renderTimeline() {
    const filter = typeFilter.value;

    const filtered = timelineItems.filter(item =>
        filter === "ALL" || item.event_type === filter
    );

    if (!filtered.length) {
        timelineContainer.innerHTML = `
            <div class="text-center py-5 muted">
                <i class="bi bi-calendar-x fs-2"></i>
                <p class="mt-2">No events available for this filter.</p>
            </div>
        `;
        return;
    }

    timelineContainer.innerHTML = `
        <div class="timeline">
            ${filtered.map(item => `
                <div class="event">
                    <div class="event-card">
                        <div class="d-flex justify-content-between flex-wrap gap-2">
                            <div class="fw-bold">
                                <i class="bi ${eventIcon(item.event_type)} me-2 text-primary"></i>
                                ${escapeHtml(item.title)}
                            </div>

                            <small class="muted">
                                ${formatDate(item.event_date)}
                            </small>
                        </div>

                        <div class="small muted mt-2">
                            ${escapeHtml(item.event_type)}
                        </div>

                        ${
                            item.description
                                ? `<p class="mb-0 mt-2">${escapeHtml(item.description)}</p>`
                                : ""
                        }

                        ${
                            item.source === "CUSTOM"
                                ? `<button
                                    class="btn btn-outline-danger btn-sm mt-3"
                                    onclick="deleteCustomEvent(${Number(item.source_id)})">
                                    <i class="bi bi-trash"></i> Delete event
                                   </button>`
                                : ""
                        }
                    </div>
                </div>
            `).join("")}
        </div>
    `;
}

async function deleteCustomEvent(eventId) {
    if (!confirm("Delete this custom timeline event?")) return;

    try {
        await api(
            `${API}/timeline/events/${eventId}`,
            { method: "DELETE" }
        );

        await loadTimeline();

    } catch (error) {
        alert(error.message);
    }
}

eventForm.addEventListener("submit", async event => {
    event.preventDefault();

    if (!selectedFirId) {
        alert("Select a FIR first.");
        return;
    }

    const title = document.getElementById("eventTitle").value.trim();
    const eventType = document.getElementById("eventType").value;
    const eventDate = document.getElementById("eventDate").value;
    const description =
        document.getElementById("eventDescription").value.trim();

    if (!title || !eventDate) {
        alert("Title and event date are required.");
        return;
    }

    try {
        await api(`${API}/timeline`, {
            method: "POST",
            body: JSON.stringify({
                fir_id: selectedFirId,
                title,
                event_type: eventType,
                event_date: new Date(eventDate).toISOString(),
                description
            })
        });

        eventForm.reset();
        await loadTimeline();

        alert("Timeline event added successfully.");

    } catch (error) {
        alert(error.message);
    }
});

firSelect.addEventListener("change", async () => {
    selectedFirId = Number(firSelect.value);
    await loadTimeline();
});

typeFilter.addEventListener("change", renderTimeline);

window.deleteCustomEvent = deleteCustomEvent;

loadFirs().catch(error => {
    timelineContainer.innerHTML = `
        <div class="alert alert-danger">
            ${escapeHtml(error.message)}
        </div>
    `;
});