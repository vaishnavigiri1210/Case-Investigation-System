
"use strict";

/* =========================================================
   PERSON MANAGEMENT
========================================================= */

const API_BASE = "/api";

const token = sessionStorage.getItem("access_token");
const tokenType = sessionStorage.getItem("token_type") || "bearer";

let persons = [];
let currentPersonPage = 1;
const PERSON_PAGE_SIZE = 10;
let firRecords = [];
let selectedPersonId = null;

let personDetailsModal = null;
let linkPersonModal = null;


/* =========================================================
   AUTHENTICATION
========================================================= */

if (!token) {
    window.location.replace("/");
}


/* =========================================================
   DOM HELPER
========================================================= */

function el(id) {
    return document.getElementById(id);
}


/* =========================================================
   API HELPER
========================================================= */

async function apiRequest(url, options = {}) {

    const response = await fetch(`${API_BASE}${url}`, {
        ...options,
        headers: {
            "Authorization": `${tokenType} ${token}`,
            ...(options.body ? { "Content-Type": "application/json" } : {}),
            ...(options.headers || {})
        }
    });

    if (response.status === 401) {
        sessionStorage.clear();
        window.location.replace("/");
        throw new Error("Session expired. Please login again.");
    }

    const responseText = await response.text();

    let data = null;

    if (responseText) {
        try {
            data = JSON.parse(responseText);
        } catch {
            data = responseText;
        }
    }

    if (!response.ok) {

        let message = "Request failed.";

        if (data && typeof data === "object") {

            if (Array.isArray(data.detail)) {
                message = data.detail
                    .map(item => item.msg || JSON.stringify(item))
                    .join(", ");
            } else {
                message = data.detail || data.message || message;
            }

        } else if (typeof data === "string" && data) {
            message = data;
        }

        throw new Error(message);
    }

    return data;
}


/* =========================================================
   GENERAL HELPERS
========================================================= */

function escapeHTML(value) {

    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[char]);
}


function showMessage(message, type = "success") {

    const container = el("pageMessage");

    if (!container) {
        console.error(message);
        return;
    }

    container.innerHTML = `
        <div class="alert alert-${type} alert-dismissible fade show"
             role="alert">

            ${escapeHTML(message)}

            <button type="button"
                    class="btn-close"
                    data-bs-dismiss="alert"
                    aria-label="Close">
            </button>

        </div>
    `;

    window.scrollTo({
        top: 0,
        behavior: "smooth"
    });
}


function getInitials(name) {

    return String(name || "?")
        .trim()
        .split(/\s+/)
        .slice(0, 2)
        .map(part => part.charAt(0).toUpperCase())
        .join("");
}


function normalizeList(data, preferredKey) {

    if (Array.isArray(data)) {
        return data;
    }

    if (preferredKey && Array.isArray(data?.[preferredKey])) {
        return data[preferredKey];
    }

    if (Array.isArray(data?.items)) {
        return data.items;
    }

    if (Array.isArray(data?.results)) {
        return data.results;
    }

    return [];
}


function getLinkedFirs(person) {

    const links =
        person?.linked_firs ??
        person?.fir_records ??
        person?.firs ??
        [];

    return Array.isArray(links) ? links : [];
}


function setButtonLoading(button, loading, loadingText = "Please wait...") {

    if (!button) return;

    if (loading) {

        if (!button.dataset.originalText) {
            button.dataset.originalText = button.innerHTML;
        }

        button.disabled = true;

        button.innerHTML = `
            <span class="spinner-border spinner-border-sm me-2"></span>
            ${escapeHTML(loadingText)}
        `;

    } else {

        button.disabled = false;

        if (button.dataset.originalText) {
            button.innerHTML = button.dataset.originalText;
            delete button.dataset.originalText;
        }
    }
}


/* =========================================================
   LOAD PERSON DETAILS WITH FIR ASSOCIATIONS

   Important:
   GET /api/persons/ may return person records without
   linked_firs.

   Therefore, fetch each person's detail separately.
========================================================= */

async function loadPersonWithAssociations(person) {

    try {

        const result = await apiRequest(`/persons/${person.id}`);

        const detailPerson = result?.person || result;

        const linkedFirs =
            result?.linked_firs ??
            detailPerson?.linked_firs ??
            detailPerson?.fir_records ??
            detailPerson?.firs ??
            [];

        return {
            ...person,
            ...detailPerson,
            linked_firs: Array.isArray(linkedFirs) ? linkedFirs : []
        };

    } catch (error) {

        console.error(
            `Could not load FIR associations for person ${person.id}:`,
            error
        );

        // Preserve original person data if detail request fails.
        return {
            ...person,
            linked_firs: getLinkedFirs(person)
        };
    }
}


/* =========================================================
   LOAD PERSON RECORDS
========================================================= */

async function loadPersons() {

    const tbody = el("personTableBody");

    if (!tbody) {
        console.error("Person table body not found.");
        return false;
    }

    tbody.innerHTML = `
        <tr>
            <td colspan="5" class="text-center py-4">
                <div class="spinner-border spinner-border-sm text-primary"></div>
                <span class="ms-2">Loading person records...</span>
            </td>
        </tr>
    `;

    try {

        // Step 1: Fetch all persons.
        const data = await apiRequest("/persons/");

        const basicPersons = normalizeList(data, "persons");

        // Step 2: Fetch individual person details and FIR links.
        persons = await Promise.all(
            basicPersons.map(person =>
                loadPersonWithAssociations(person)
            )
        );

        // Step 3: Update table and statistics.
        renderPersons();
        updateStatistics();

        if (data?.user?.full_name && el("userLabel")) {
            el("userLabel").textContent = data.user.full_name;
        }

        console.log("Persons loaded:", persons);

        return true;

    } catch (error) {

        tbody.innerHTML = `
            <tr>
                <td colspan="5" class="text-center text-danger py-4">
                    ${escapeHTML(error.message)}
                </td>
            </tr>
        `;

        showMessage(error.message, "danger");

        return false;
    }
}


/* =========================================================
   RENDER PERSON TABLE
========================================================= */


function renderPersons() {

    const tbody = el("personTableBody");
    const searchInput = el("searchInput");
    const pagination = el("personPagination");

    if (!tbody || !searchInput || !pagination) return;

    const search = searchInput.value.trim().toLowerCase();

    // FILTER PERSONS
    const filtered = persons.filter(person => {

        const searchable = [
            person.full_name,
            person.alias_name,
            person.contact_number,
            person.email,
            person.identification_reference,
            person.address
        ]
            .filter(Boolean)
            .join(" ")
            .toLowerCase();

        return searchable.includes(search);
    });

    // PAGINATION CALCULATION
    const totalRecords = filtered.length;
    const totalPages = Math.ceil(totalRecords / PERSON_PAGE_SIZE);

    if (currentPersonPage > totalPages) {
        currentPersonPage = Math.max(1, totalPages);
    }

    // NO RECORDS
    if (!totalRecords) {

        tbody.innerHTML = `
            <tr>
                <td colspan="5">
                    <div class="empty-state">
                        <i class="bi bi-person-x"></i>
                        <strong>No person records found</strong>
                        <div class="small mt-1">
                            Register a person or change your search.
                        </div>
                    </div>
                </td>
            </tr>
        `;

        if (el("recordCount")) {
            el("recordCount").textContent = "0 records";
        }

        pagination.innerHTML = "";

        return;
    }

    // CURRENT PAGE RECORDS
    const startIndex =
        (currentPersonPage - 1) * PERSON_PAGE_SIZE;

    const endIndex = Math.min(
        startIndex + PERSON_PAGE_SIZE,
        totalRecords
    );

    const pagePersons = filtered.slice(startIndex, endIndex);

    // RENDER TABLE
    tbody.innerHTML = pagePersons.map(person => {

        const linkedFirs = getLinkedFirs(person);

        return `
            <tr>

                <td>
                    <div class="d-flex align-items-center gap-2">

                        <div class="person-avatar">
                            ${escapeHTML(getInitials(person.full_name))}
                        </div>

                        <div>
                            <div class="fw-semibold">
                                ${escapeHTML(person.full_name)}
                            </div>

                            <small class="text-muted">
                                ${
                                    person.alias_name
                                        ? `Alias: ${escapeHTML(person.alias_name)}`
                                        : `Person ID: ${escapeHTML(person.id)}`
                                }
                            </small>
                        </div>

                    </div>
                </td>

                <td>
                    <div>
                        ${escapeHTML(person.contact_number || "—")}
                    </div>

                    <small class="text-muted">
                        ${escapeHTML(person.email || "")}
                    </small>
                </td>

                <td>
                    ${escapeHTML(person.age ?? "—")}
                    /
                    ${escapeHTML(person.gender || "—")}
                </td>

                <td>
                    <span class="role-badge">
                        ${linkedFirs.length} FIR(s)
                    </span>
                </td>

                <td>
                    <div class="d-flex gap-1">

                        <button type="button"
                                class="btn btn-sm btn-outline-warning"
                                data-action="edit"
                                data-id="${Number(person.id)}"
                                title="Edit person">
                            <i class="bi bi-pencil-square"></i>
                        </button>

                        <button type="button"
                                class="btn btn-sm btn-outline-primary"
                                data-action="view"
                                data-id="${Number(person.id)}"
                                title="View details">
                            <i class="bi bi-eye"></i>
                        </button>

                        <button type="button"
                                class="btn btn-sm btn-outline-success"
                                data-action="link"
                                data-id="${Number(person.id)}"
                                title="Associate with FIR">
                            <i class="bi bi-link-45deg"></i>
                        </button>

                    </div>
                </td>

            </tr>
        `;

    }).join("");

    // RECORD COUNT
    if (el("recordCount")) {
        el("recordCount").textContent =
            `Showing ${startIndex + 1}-${endIndex} of ${totalRecords} persons (${persons.length} total)`;
    }

    // SMART PAGINATION
    let paginationHTML = `
        <button type="button"
                class="person-page-btn"
                data-page="${currentPersonPage - 1}"
                ${currentPersonPage === 1 ? "disabled" : ""}>
            Previous
        </button>
    `;

    // FIRST PAGE
    if (currentPersonPage > 2) {

        paginationHTML += `
            <button type="button"
                    class="person-page-btn"
                    data-page="1">
                1
            </button>
        `;

        if (currentPersonPage > 3) {
            paginationHTML += `
                <span class="person-page-dots">...</span>
            `;
        }
    }

    // CURRENT PAGE AND NEIGHBOURS
    const startPage = Math.max(1, currentPersonPage - 1);
    const endPage = Math.min(totalPages, currentPersonPage + 1);

    for (let page = startPage; page <= endPage; page++) {

        paginationHTML += `
            <button type="button"
                    class="person-page-btn ${page === currentPersonPage ? "active" : ""}"
                    data-page="${page}">
                ${page}
            </button>
        `;
    }

    // LAST PAGE
    if (currentPersonPage < totalPages - 1) {

        if (currentPersonPage < totalPages - 2) {
            paginationHTML += `
                <span class="person-page-dots">...</span>
            `;
        }

        paginationHTML += `
            <button type="button"
                    class="person-page-btn"
                    data-page="${totalPages}">
                ${totalPages}
            </button>
        `;
    }

    // NEXT
    paginationHTML += `
        <button type="button"
                class="person-page-btn"
                data-page="${currentPersonPage + 1}"
                ${currentPersonPage === totalPages ? "disabled" : ""}>
            Next
        </button>
    `;

    pagination.innerHTML = paginationHTML;
}



/* =========================================================
   STATISTICS
========================================================= */

function updateStatistics() {

    const linkedCount = persons.filter(person =>
        getLinkedFirs(person).length > 0
    ).length;

    if (el("totalPersons")) {
        el("totalPersons").textContent = persons.length;
    }

    if (el("linkedPersons")) {
        el("linkedPersons").textContent = linkedCount;
    }

    if (el("unlinkedPersons")) {
        el("unlinkedPersons").textContent =
            persons.length - linkedCount;
    }
}


/* =========================================================
   PERSON FORM
========================================================= */

function openPersonForm() {

    resetPersonForm();

    if (el("formTitle")) {
        el("formTitle").textContent = "Register New Person";
    }

    if (el("submitButton")) {
        el("submitButton").innerHTML = `
            <i class="bi bi-check2-circle me-1"></i>
            Save Person
        `;
    }

    if (el("personFormSection")) {

        el("personFormSection").style.display = "block";

        el("personFormSection").scrollIntoView({
            behavior: "smooth",
            block: "start"
        });
    }
}


function closePersonForm() {

    if (el("personFormSection")) {
        el("personFormSection").style.display = "none";
    }

    resetPersonForm();
}


function resetPersonForm() {

    if (el("personForm")) {
        el("personForm").reset();
    }

    if (el("editingPersonId")) {
        el("editingPersonId").value = "";
    }
}


/* =========================================================
   BUILD PERSON PAYLOAD
========================================================= */

function getPersonPayload() {

    const ageValue = el("age")?.value.trim() || "";

    return {

        full_name: el("full_name")?.value.trim() || "",

        alias_name:
            el("alias_name")?.value.trim() || null,

        age:
            ageValue ? Number(ageValue) : null,

        gender:
            el("gender")?.value || null,

        contact_number:
            el("contact_number")?.value.trim() || null,

        email:
            el("email")?.value.trim() || null,

        address:
            el("address")?.value.trim() || null,

        identification_reference:
            el("identification_reference")?.value.trim() || null,

        description:
            el("description")?.value.trim() || null
    };
}


/* =========================================================
   CREATE PERSON
========================================================= */

async function createPerson(payload) {

    return await apiRequest("/persons/", {
        method: "POST",
        body: JSON.stringify(payload)
    });
}


/* =========================================================
   UPDATE PERSON
========================================================= */

async function updatePerson(personId, payload) {

    return await apiRequest(`/persons/${personId}`, {
        method: "PUT",
        body: JSON.stringify(payload)
    });
}


/* =========================================================
   EDIT PERSON
========================================================= */

async function editPerson(personId) {

    try {

        const result = await apiRequest(`/persons/${personId}`);

        const person = result?.person || result;

        if (!person || !person.id) {
            throw new Error("Person record could not be loaded.");
        }

        resetPersonForm();

        if (el("editingPersonId")) {
            el("editingPersonId").value = person.id;
        }

        if (el("full_name")) {
            el("full_name").value = person.full_name || "";
        }

        if (el("alias_name")) {
            el("alias_name").value = person.alias_name || "";
        }

        if (el("age")) {
            el("age").value = person.age ?? "";
        }

        if (el("gender")) {
            el("gender").value = person.gender || "";
        }

        if (el("contact_number")) {
            el("contact_number").value = person.contact_number || "";
        }

        if (el("email")) {
            el("email").value = person.email || "";
        }

        if (el("identification_reference")) {
            el("identification_reference").value =
                person.identification_reference || "";
        }

        if (el("address")) {
            el("address").value = person.address || "";
        }

        if (el("description")) {
            el("description").value = person.description || "";
        }

        if (el("formTitle")) {
            el("formTitle").textContent = "Edit Person Details";
        }

        if (el("submitButton")) {
            el("submitButton").innerHTML = `
                <i class="bi bi-save me-1"></i>
                Update Person
            `;
        }

        if (el("personFormSection")) {

            el("personFormSection").style.display = "block";

            el("personFormSection").scrollIntoView({
                behavior: "smooth",
                block: "start"
            });
        }

    } catch (error) {

        showMessage(error.message, "danger");
    }
}


/* =========================================================
   PERSON FORM SUBMISSION
========================================================= */

async function handlePersonFormSubmit(event) {

    event.preventDefault();

    const button = el("submitButton");

    const payload = getPersonPayload();

    const editingPersonId =
        el("editingPersonId")?.value.trim() || "";

    if (!payload.full_name) {
        showMessage("Full name is required.", "warning");
        return;
    }

    if (
        payload.age !== null &&
        (
            !Number.isInteger(payload.age) ||
            payload.age < 0 ||
            payload.age > 120
        )
    ) {
        showMessage(
            "Please enter a valid age between 0 and 120.",
            "warning"
        );
        return;
    }

    setButtonLoading(button, true, "Saving...");

    try {

        let result;

        if (editingPersonId) {

            result = await updatePerson(
                editingPersonId,
                payload
            );

        } else {

            result = await createPerson(payload);
        }

        const successMessage = result?.message ||
            (
                editingPersonId
                    ? "Person updated successfully."
                    : "Person registered successfully."
            );

        closePersonForm();

        await loadPersons();

        showMessage(successMessage);

    } catch (error) {

        showMessage(error.message, "danger");

    } finally {

        setButtonLoading(button, false);
    }
}


/* =========================================================
   PERSON DETAIL HELPER
========================================================= */

function detailItem(label, value, width = 6) {

    return `
        <div class="col-md-${width}">

            <div class="detail-label">
                ${escapeHTML(label)}
            </div>

            <div class="detail-value">
                ${escapeHTML(value ?? "—") || "—"}
            </div>

        </div>
    `;
}


/* =========================================================
   VIEW PERSON DETAILS
========================================================= */

async function viewPerson(personId) {

    try {

        const result = await apiRequest(`/persons/${personId}`);

        const person = result?.person || result;

        const linkedFirs =
            result?.linked_firs ??
            getLinkedFirs(person);

        selectedPersonId = Number(personId);

        const firHTML = linkedFirs.length

            ? linkedFirs.map(item => {

                const firNumber =
                    item.fir_number ||
                    `FIR ID: ${item.fir_id ?? item.id ?? "—"}`;

                return `
                    <tr>

                        <td>
                            ${escapeHTML(firNumber)}
                        </td>

                        <td>
                            <span class="role-badge">
                                ${escapeHTML(item.person_role || "—")}
                            </span>
                        </td>

                        <td>
                            ${escapeHTML(item.remarks || "—")}
                        </td>

                    </tr>
                `;

            }).join("")

            : `
                <tr>
                    <td colspan="3"
                        class="text-center text-muted py-3">
                        No FIR associations found.
                    </td>
                </tr>
            `;


        const detailsContainer = el("personDetailsContent");

        if (!detailsContainer) {
            throw new Error("Person details area not found.");
        }

        detailsContainer.innerHTML = `

            <div class="d-flex align-items-center gap-3 mb-4">

                <div class="person-avatar"
                     style="width:55px;height:55px;font-size:18px;">

                    ${escapeHTML(getInitials(person.full_name))}

                </div>

                <div>

                    <h5 class="fw-bold mb-1">
                        ${escapeHTML(person.full_name)}
                    </h5>

                    <div class="text-muted small">
                        Person ID: ${escapeHTML(person.id)}
                    </div>

                </div>

            </div>


            <div class="row g-4 mb-4">

                ${detailItem("Full Name", person.full_name)}
                ${detailItem("Alias", person.alias_name)}
                ${detailItem("Age", person.age)}
                ${detailItem("Gender", person.gender)}
                ${detailItem("Contact Number", person.contact_number)}
                ${detailItem("Email", person.email)}

                ${detailItem(
                    "Identification Reference",
                    person.identification_reference
                )}

                ${detailItem("Address", person.address, 12)}
                ${detailItem("Description", person.description, 12)}

            </div>


            <hr>

            <h6 class="fw-bold mb-3">
                Associated FIR Records
            </h6>

            <div class="table-responsive">

                <table class="table table-sm table-bordered">

                    <thead>
                        <tr>
                            <th>FIR Number</th>
                            <th>Person Role</th>
                            <th>Remarks</th>
                        </tr>
                    </thead>

                    <tbody>
                        ${firHTML}
                    </tbody>

                </table>

            </div>

        `;

        if (personDetailsModal) {
            personDetailsModal.show();
        }

    } catch (error) {

        showMessage(error.message, "danger");
    }
}


/* =========================================================
   LOAD FIR OPTIONS
========================================================= */

async function loadFirOptions() {

    const select = el("linkFirId");

    if (!select) {
        throw new Error("FIR selection field not found.");
    }

    select.innerHTML = `
        <option value="">Loading FIR records...</option>
    `;

    const data = await apiRequest("/firs");

    firRecords = normalizeList(data, "firs");

    if (!firRecords.length) {

        select.innerHTML = `
            <option value="">No accessible FIR records found</option>
        `;

        return;
    }

    select.innerHTML = `

        <option value="">Select FIR</option>

        ${firRecords.map(fir => `

            <option value="${Number(fir.id)}">

                ${escapeHTML(fir.fir_number || `FIR-${fir.id}`)}
                —
                ${escapeHTML(fir.title || fir.incident_type || "Untitled")}

            </option>

        `).join("")}

    `;
}


/* =========================================================
   OPEN FIR LINK MODAL
========================================================= */

async function openLinkModal(personId) {

    selectedPersonId = Number(personId);

    if (el("linkPersonForm")) {
        el("linkPersonForm").reset();
    }

    if (el("linkPersonId")) {
        el("linkPersonId").value = selectedPersonId;
    }

    try {

        await loadFirOptions();

        if (personDetailsModal) {
            personDetailsModal.hide();
        }

        if (linkPersonModal) {
            linkPersonModal.show();
        }

    } catch (error) {

        showMessage(error.message, "danger");
    }
}


/* =========================================================
   ASSOCIATE PERSON WITH FIR
========================================================= */

async function handleLinkPersonSubmit(event) {

    event.preventDefault();

    const personId = Number(el("linkPersonId")?.value);

    const firId = Number(el("linkFirId")?.value);

    const personRole = el("personRole")?.value;

    const remarks = el("linkRemarks")?.value.trim() || null;

    if (!personId || !firId || !personRole) {

        showMessage(
            "Please select an FIR and person role.",
            "warning"
        );

        return;
    }

    const button = el("linkSubmitButton");

    setButtonLoading(button, true, "Associating...");

    try {

        // Step 1: Save the association in backend.
        const result = await apiRequest(
            `/persons/firs/${firId}/associate`,
            {
                method: "POST",
                body: JSON.stringify({
                    person_id: personId,
                    person_role: personRole,
                    remarks: remarks
                })
            }
        );

        // Step 2: Close association modal.
        if (linkPersonModal) {
            linkPersonModal.hide();
        }

        // Step 3: Reload person records and their FIR associations.
        const refreshed = await loadPersons();

        if (refreshed) {

            // Verify the selected person's association after reload.
            const updatedPerson = persons.find(
                person => Number(person.id) === personId
            );

            const updatedLinks = getLinkedFirs(updatedPerson);

            console.log("Association API response:", result);
            console.log("Updated person:", updatedPerson);
            console.log("Updated FIR associations:", updatedLinks);

            if (updatedLinks.some(link =>
                Number(link.fir_id ?? link.id) === firId
            )) {

                showMessage(
                    "Person successfully associated with the FIR."
                );

            } else if (updatedLinks.length > 0) {

                showMessage(
                    `Association saved. This person now has ${updatedLinks.length} FIR association(s).`
                );

            } else {

                showMessage(
                    "Association request completed, but the detail API returned no FIR associations. Please verify the backend response.",
                    "warning"
                );
            }

        }

    } catch (error) {

        showMessage(error.message, "danger");

    } finally {

        setButtonLoading(button, false);
    }
}


/* =========================================================
   TABLE ACTIONS
========================================================= */

function handlePersonTableClick(event) {

    const button = event.target.closest("button[data-action]");

    if (!button) return;

    const personId = Number(button.dataset.id);

    if (!personId) return;

    const action = button.dataset.action;

    if (action === "edit") {
        editPerson(personId);
    }

    if (action === "view") {
        viewPerson(personId);
    }

    if (action === "link") {
        openLinkModal(personId);
    }
}


/* =========================================================
   REFRESH
========================================================= */

async function refreshPersons() {

    const refreshed = await loadPersons();

    if (refreshed) {
        showMessage("Person records refreshed.");
    }
}


/* =========================================================
   LOGOUT
========================================================= */

function logout() {

    sessionStorage.clear();

    window.location.replace("/");
}


/* =========================================================
   INITIALIZATION
========================================================= */

document.addEventListener("DOMContentLoaded", async function () {

    console.log("Person Management module initialized.");

    if (window.bootstrap?.Modal) {

        const detailsElement = el("personDetailsModal");
        const linkElement = el("linkPersonModal");

        if (detailsElement) {
            personDetailsModal =
                bootstrap.Modal.getOrCreateInstance(detailsElement);
        }

        if (linkElement) {
            linkPersonModal =
                bootstrap.Modal.getOrCreateInstance(linkElement);
        }

    } else {

        showMessage(
            "Bootstrap JavaScript could not be loaded.",
            "danger"
        );

        return;
    }


    // Person form
    el("personForm")?.addEventListener(
        "submit",
        handlePersonFormSubmit
    );


    // FIR association form
    el("linkPersonForm")?.addEventListener(
        "submit",
        handleLinkPersonSubmit
    );


    // Person table actions
    el("personTableBody")?.addEventListener(
        "click",
        handlePersonTableClick
    );


    // New person
    el("newPersonButton")?.addEventListener(
        "click",
        openPersonForm
    );


    // Cancel form
    el("cancelFormButton")?.addEventListener(
        "click",
        closePersonForm
    );


    // Clear form
    el("clearFormButton")?.addEventListener(
        "click",
        resetPersonForm
    );


    // Refresh
    el("refreshButton")?.addEventListener(
        "click",
        refreshPersons
    );


    // Search
   el("searchInput")?.addEventListener(
    "input",
    function () {
        currentPersonPage = 1;
        renderPersons();
    }
);
    // PERSON PAGINATION
el("personPagination")?.addEventListener(
    "click",
    function (event) {

        const button = event.target.closest("[data-page]");

        if (!button || button.disabled) return;

        const selectedPage = Number(button.dataset.page);

        const search = el("searchInput").value.trim().toLowerCase();

        const filteredCount = persons.filter(person => {

            const searchable = [
                person.full_name,
                person.alias_name,
                person.contact_number,
                person.email,
                person.identification_reference,
                person.address
            ]
                .filter(Boolean)
                .join(" ")
                .toLowerCase();

            return searchable.includes(search);
        }).length;

        const totalPages = Math.ceil(
            filteredCount / PERSON_PAGE_SIZE
        );

        if (
            selectedPage < 1 ||
            selectedPage > totalPages
        ) {
            return;
        }

        currentPersonPage = selectedPage;

        renderPersons();
    }
);

    // Link from person details modal
    el("detailsLinkButton")?.addEventListener(
        "click",
        function () {

            if (selectedPersonId) {
                openLinkModal(selectedPersonId);
            }

        }
    );


    // Logout
    el("logoutButton")?.addEventListener(
        "click",
        logout
    );


    // Initial data
    await loadPersons();

});
