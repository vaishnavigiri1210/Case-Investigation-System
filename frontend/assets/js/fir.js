document.addEventListener("DOMContentLoaded", () => {

    // =========================================================
    // 1. CONFIGURATION AND SESSION
    // =========================================================

    const API_BASE_URL = window.location.origin;

    const token = sessionStorage.getItem("access_token");
    const tokenType = sessionStorage.getItem("token_type") || "bearer";

    if (!token) {
        window.location.href = "/";
        return;
    }

    let currentUser = {};
    let firRecords = [];
    let currentPage = 1;

    const FIR_PAGE_SIZE = 10;

    let suspectCounter = 0;

    try {
        currentUser = JSON.parse(
            sessionStorage.getItem("current_user") || "{}"
        );
    } catch {
        currentUser = {};
    }

    const authHeaders = {
        Authorization: `${tokenType} ${token}`,
        Accept: "application/json"
    };


    // =========================================================
    // 2. DOM ELEMENTS
    // =========================================================

    const firForm = document.getElementById("firForm");
    const tableBody = document.getElementById("firTableBody");
    const pageMessage = document.getElementById("pageMessage");

    const submitButton = document.getElementById("submitButton");
    const searchInput = document.getElementById("searchInput");
    const statusFilter = document.getElementById("statusFilter");

    const suspectsContainer =
        document.getElementById("suspectsContainer");

    const addSuspectButton =
        document.getElementById("addSuspectButton");

    const userLabel =
        document.getElementById("userLabel");

    const pagination =
        document.getElementById("firPagination");

    const recordCount =
        document.getElementById("recordCount");


    // =========================================================
    // 3. LEGAL PROVISION ELEMENTS
    // =========================================================

    const crimeCategorySelect =
        document.getElementById("crime_category");

    const reviewLegalButton =
        document.getElementById("reviewLegalButton");

    const legalSelectionSummary =
        document.getElementById("legalSelectionSummary");

    const legalProvisionList =
        document.getElementById("legalProvisionList");

    const legalProvisionLoading =
        document.getElementById("legalProvisionLoading");

    const legalProvisionEmpty =
        document.getElementById("legalProvisionEmpty");

    const legalProvisionSearch =
        document.getElementById("legalProvisionSearch");

    const legalProvisionCrimeName =
        document.getElementById("legalProvisionCrimeName");

    const legalProvisionSelectedCount =
        document.getElementById("legalProvisionSelectedCount");

    const confirmLegalSelectionButton =
        document.getElementById("confirmLegalSelection");

    const legalProvisionModalElement =
        document.getElementById("legalProvisionModal");

    let legalProvisionModal = null;

    let availableLegalProvisions = [];

    let selectedLegalProvisionIds = new Set();

    let pendingLegalProvisionIds = new Set();


    // =========================================================
    // 4. ROLE MANAGEMENT
    // =========================================================

    // =========================================================
// 4. ROLE MANAGEMENT
// =========================================================

function normalizeRole(value) {

    if (value && typeof value === "object") {
        value = value.value || value.name || value.role;
    }

    return String(value || "")
        .trim()
        .toUpperCase()
        .replaceAll("-", "_")
        .replaceAll(" ", "_");
}

let currentRole = normalizeRole(
    currentUser.role ||
    currentUser.role_name ||
    currentUser.user_role
);

// Support both Chief Officer role names.
if (
    currentRole === "STATION_OFFICER" ||
    currentRole === "CHIEF_OFFICER"
) {
    currentRole = "CHIEF_OFFICER";
}

const isAdmin = currentRole === "ADMIN";
const isChiefOfficer = currentRole === "CHIEF_OFFICER";
const isInvestigator = currentRole === "INVESTIGATOR";

const canViewFIR = isAdmin || isChiefOfficer || isInvestigator;
const canRegisterFIR = isInvestigator;
const canEditFIR = isInvestigator;


function getFIRStationName(fir) {

    return (
        fir.station_name ||
        fir.police_station_name ||
        fir.station?.station_name ||
        fir.station?.name ||
        fir.police_station?.station_name ||
        fir.police_station?.name ||
        "Not Available"
    );
}


// Apply role-specific page permissions.
function applyRolePermissions() {

    const formSection =
        document.getElementById("firFormSection");

    const newFirButton =
        document.getElementById("newFirButton");

    const clearFormButton =
        document.getElementById("clearFormButton");

    const registerControls = [
        submitButton,
        addSuspectButton,
        reviewLegalButton,
        confirmLegalSelectionButton
    ];

    if (!canRegisterFIR) {

        // Admin and Chief Officer cannot register or edit FIRs.
        if (formSection) {
            formSection.hidden = true;
        }

        if (newFirButton) {
            newFirButton.hidden = true;
        }

        if (clearFormButton) {
            clearFormButton.hidden = true;
        }

        registerControls.forEach(element => {
            if (element) {
                element.disabled = true;
            }
        });

    } else {

        if (formSection) {
            formSection.hidden = false;
        }

        if (newFirButton) {
            newFirButton.hidden = false;
        }

        if (clearFormButton) {
            clearFormButton.hidden = false;
        }

        registerControls.forEach(element => {
            if (element) {
                element.disabled = false;
            }
        });
    }

    // Show a useful role label if the page contains this element.
    const roleLabel =
        document.getElementById("firRoleLabel");

    if (roleLabel) {

        roleLabel.textContent =
            isAdmin
                ? "Administrator – All Stations"
                : isChiefOfficer
                    ? "Chief Officer – Own Station"
                    : isInvestigator
                        ? "Investigator – Assigned FIRs"
                        : "Unauthorized Role";
    }
}


    // =========================================================
    // 5. ADMIN-ONLY POLICE STATION COLUMN
    // =========================================================

    function updateStationColumn() {

        const table = tableBody?.closest("table");

        const headerRow = table?.querySelector("thead tr");

        if (!headerRow) return;

        const existingHeader = headerRow.querySelector(
            "[data-admin-station-header]"
        );

        if (!isAdmin) {

            existingHeader?.remove();

            return;
        }

        if (!existingHeader) {

            const stationHeader =
                document.createElement("th");

            stationHeader.textContent = "Police Station";

            stationHeader.dataset.adminStationHeader = "true";

            // Insert immediately after Category.
            const categoryHeader = headerRow.children[3];

            if (categoryHeader) {
                categoryHeader.after(stationHeader);
            }
        }
    }


    function getTableColumnCount() {
        return isAdmin ? 9 : 8;
    }


    // =========================================================
    // 6. USER INFORMATION
    // =========================================================

    if (userLabel) {

        userLabel.textContent =
            currentUser.full_name ||
            currentUser.name ||
            currentUser.email ||
            "Signed in";
    }


    // =========================================================
    // 7. COMMON HELPERS
    // =========================================================

    function getValue(id) {

        const element = document.getElementById(id);

        return element
            ? String(element.value ?? "").trim()
            : "";
    }


    function getOptionalText(id) {

        const value = getValue(id);

        return value === "" ? null : value;
    }


    function escapeHTML(value) {

        return String(value ?? "").replace(/[&<>"']/g, character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        })[character]);
    }


    function showMessage(message, type = "success") {

        if (!pageMessage) return;

        pageMessage.textContent = message;

        pageMessage.className = `alert alert-${type}`;

        pageMessage.style.display = "block";

        window.scrollTo({
            top: 0,
            behavior: "smooth"
        });
    }


    function hideMessage() {

        if (!pageMessage) return;

        pageMessage.textContent = "";

        pageMessage.style.display = "none";
    }


    function setLoading(isLoading) {

        if (!submitButton) return;

        submitButton.disabled = isLoading;

        if (isLoading) {

            submitButton.textContent = "Saving...";

        } else {

            submitButton.textContent =
                getValue("editingFirId")
                    ? "Update FIR"
                    : "Register FIR";
        }
    }


    function formatDate(value) {

        if (!value) return "—";

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return value;
        }

        return date.toLocaleDateString("en-IN", {
            day: "2-digit",
            month: "short",
            year: "numeric"
        });
    }


    function formatDateTime(value) {

        if (!value) return "—";

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return value;
        }

        return date.toLocaleString("en-IN", {
            day: "2-digit",
            month: "short",
            year: "numeric",
            hour: "2-digit",
            minute: "2-digit"
        });
    }


    function formatStatus(value) {

        const labels = {
            REGISTERED: "Registered",
            UNDER_INVESTIGATION: "Under Investigation",
            PENDING: "Pending",
            SOLVED: "Solved",
            CLOSED: "Closed"
        };

        return labels[value] || value || "—";
    }


    function formatPriority(value) {

        if (!value) return "—";

        const priority = String(value);

        return priority.charAt(0) +
            priority.slice(1).toLowerCase();
    }


    function formatCategory(value) {

        if (!value) return "—";

        return String(value)
            .replaceAll("_", " ")
            .toLowerCase()
            .replace(/\b\w/g, letter => letter.toUpperCase());
    }


    function showApiError(data, fallback) {

        if (typeof data?.detail === "string") {
            return data.detail;
        }

        if (Array.isArray(data?.detail)) {

            return data.detail.map(item => {

                const field =
                    item.loc?.at(-1) || "Field";

                return `${field}: ${item.msg}`;

            }).join(" | ");
        }

        return fallback;
    }


    // =========================================================
    // 8. API REQUEST HELPER
    // =========================================================

    async function apiRequest(url, options = {}) {

        const response = await fetch(url, {

            ...options,

            headers: {
                ...authHeaders,
                ...(options.headers || {})
            }

        });

        const data = await response.json().catch(() => ({}));

        if (response.status === 401) {

            sessionStorage.removeItem("access_token");
            sessionStorage.removeItem("token_type");
            sessionStorage.removeItem("current_user");
            sessionStorage.removeItem("refresh_token");

            window.location.href = "/";

            throw new Error(
                "Session expired. Please login again."
            );
        }

        if (!response.ok) {

            throw new Error(
                showApiError(
                    data,
                    "Request failed. Please try again."
                )
            );
        }

        return data;
    }


    // =========================================================
    // 9. LOAD CRIME TYPES FROM DATABASE
    // =========================================================

    async function loadCrimeTypes() {

        if (!crimeCategorySelect) return;

        try {

            const result = await apiRequest(
                `${API_BASE_URL}/api/crime-types`,
                {
                    method: "GET"
                }
            );

            const crimeTypes = result.items || [];

            crimeCategorySelect.innerHTML = `
                <option value="">Select crime type</option>
            `;

            crimeTypes.forEach(crime => {

                const option = document.createElement("option");

                option.value = crime.code;

                option.textContent =
                    `${crime.crime_type} (${crime.crime_category})`;

                option.dataset.crimeTypeId = crime.id;

                option.dataset.crimeTypeName =
                    crime.crime_type || "";

                option.dataset.crimeCategory =
                    crime.crime_category || "";

                crimeCategorySelect.appendChild(option);

            });

            const otherOption = document.createElement("option");

            otherOption.value = "OTHER";

            otherOption.textContent = "Other / Not Listed";

            crimeCategorySelect.appendChild(otherOption);

        } catch (error) {

            console.error("Crime Type Loading Error:", error);

            crimeCategorySelect.innerHTML = `
                <option value="">Unable to load crime types</option>
                <option value="OTHER">Other / Not Listed</option>
            `;

            throw error;
        }
    }


    // =========================================================
    // 10. GET SELECTED CRIME TYPE ID
    // =========================================================

    function getSelectedCrimeTypeId() {

        const option =
            crimeCategorySelect?.selectedOptions?.[0];

        const id = option?.dataset?.crimeTypeId;

        return id ? Number(id) : null;
    }


    // =========================================================
    // 11. LEGAL PROVISION SUMMARY
    // =========================================================

    function updateLegalSelectionSummary() {

        const count = selectedLegalProvisionIds.size;

        if (legalSelectionSummary) {

            legalSelectionSummary.textContent =
                count === 0
                    ? "No legal sections selected."
                    : `${count} legal section(s) selected.`;
        }

        if (legalProvisionSelectedCount) {

            legalProvisionSelectedCount.textContent =
                `${pendingLegalProvisionIds.size} sections selected`;
        }
    }


    // =========================================================
    // 12. RENDER LEGAL PROVISION CARDS
    // =========================================================

    function renderLegalProvisions() {

        if (!legalProvisionList) return;

        const searchTerm =
            legalProvisionSearch?.value.trim().toLowerCase() || "";

        const filtered = availableLegalProvisions.filter(item => {

            const searchable = [

                item.act_name,
                item.section_number,
                item.section_title,
                item.meaning,
                item.punishment

            ].join(" ").toLowerCase();

            return searchable.includes(searchTerm);
        });

        legalProvisionList.innerHTML = "";

        if (filtered.length === 0) {

            if (legalProvisionEmpty) {
                legalProvisionEmpty.hidden = false;
            }

            return;
        }

        if (legalProvisionEmpty) {
            legalProvisionEmpty.hidden = true;
        }

        filtered.forEach(item => {

            const id = Number(item.id);

            const checked =
                pendingLegalProvisionIds.has(id);

            const card = document.createElement("div");

            card.className =
                "border rounded-3 p-3 mb-3 bg-white";

            card.innerHTML = `

                <div class="d-flex align-items-start gap-3">

                    <div class="pt-1">

                        <input
                            class="form-check-input"
                            type="checkbox"
                            data-legal-provision-id="${id}"
                            ${checked ? "checked" : ""}
                        >

                    </div>

                    <div class="flex-grow-1">

                        <div class="d-flex justify-content-between flex-wrap gap-2">

                            <div>

                                <div class="fw-bold text-primary">
                                    ${escapeHTML(item.act_name)}
                                </div>

                                <div class="fw-semibold mt-1">
                                    Section ${escapeHTML(item.section_number)}
                                    — ${escapeHTML(item.section_title)}
                                </div>

                            </div>

                            <span class="badge text-bg-light border">
                                ${escapeHTML(item.section_number)}
                            </span>

                        </div>

                        <div class="small text-secondary mt-2">
                            ${escapeHTML(item.meaning)}
                        </div>

                        <div class="small mt-2">

                            <strong>Punishment:</strong>

                            ${escapeHTML(item.punishment || "Not specified")}

                        </div>

                    </div>

                </div>

            `;

            legalProvisionList.appendChild(card);
        });
    }


    // =========================================================
    // 13. LOAD LEGAL PROVISIONS
    // =========================================================

    async function loadLegalProvisions(crimeTypeId) {

        if (!crimeTypeId) {

            availableLegalProvisions = [];

            return [];
        }

        const result = await apiRequest(
            `${API_BASE_URL}/api/crime-types/${crimeTypeId}/legal-provisions`,
            {
                method: "GET"
            }
        );

        availableLegalProvisions = result.items || [];

        return availableLegalProvisions;
    }


    // =========================================================
    // 14. OPEN APPLICABLE LAW POPUP
    // =========================================================

    async function openApplicableLawModal(
        preserveSelection = false
    ) {

        if (!legalProvisionModal) return;

        const crimeTypeId =
            getSelectedCrimeTypeId();

        const selectedOption =
            crimeCategorySelect?.selectedOptions?.[0];

        const crimeName =
            selectedOption?.textContent || "Selected Crime";

        if (legalProvisionCrimeName) {

            legalProvisionCrimeName.textContent =
                `Crime Type: ${crimeName}`;
        }

        if (preserveSelection) {

            pendingLegalProvisionIds =
                new Set(selectedLegalProvisionIds);

        } else {

            pendingLegalProvisionIds = new Set();
        }

        availableLegalProvisions = [];

        if (legalProvisionSearch) {
            legalProvisionSearch.value = "";
        }

        if (legalProvisionLoading) {
            legalProvisionLoading.hidden = false;
        }

        if (legalProvisionEmpty) {
            legalProvisionEmpty.hidden = true;
        }

        if (legalProvisionList) {
            legalProvisionList.innerHTML = "";
        }

        legalProvisionModal.show();

        if (!crimeTypeId) {

            if (legalProvisionLoading) {
                legalProvisionLoading.hidden = true;
            }

            renderLegalProvisions();

            updateLegalSelectionSummary();

            return;
        }

        try {

            await loadLegalProvisions(crimeTypeId);

            // Keep only IDs available for this crime type.
            pendingLegalProvisionIds = new Set(

                [...pendingLegalProvisionIds].filter(id =>

                    availableLegalProvisions.some(
                        item => Number(item.id) === id
                    )
                )
            );

            renderLegalProvisions();

        } catch (error) {

            console.error(
                "Applicable Legal Provisions Error:",
                error
            );

            if (legalProvisionList) {

                legalProvisionList.innerHTML = `
                    <div class="alert alert-danger">
                        ${escapeHTML(error.message)}
                    </div>
                `;
            }

        } finally {

            if (legalProvisionLoading) {
                legalProvisionLoading.hidden = true;
            }

            updateLegalSelectionSummary();
        }
    }


    // =========================================================
    // 15. CRIME CATEGORY CHANGE EVENT
    // =========================================================

    crimeCategorySelect?.addEventListener(
        "change",
        async () => {

            selectedLegalProvisionIds.clear();

            pendingLegalProvisionIds.clear();

            updateLegalSelectionSummary();

            if (!crimeCategorySelect.value) {
                return;
            }

            await openApplicableLawModal(false);
        }
    );


    // =========================================================
    // 16. REOPEN LEGAL PROVISIONS POPUP
    // =========================================================

    reviewLegalButton?.addEventListener(
        "click",
        async () => {

            if (!crimeCategorySelect?.value) {

                showMessage(
                    "Please select a crime category first.",
                    "warning"
                );

                return;
            }

            await openApplicableLawModal(true);
        }
    );


    // =========================================================
    // 17. LEGAL PROVISION CHECKBOX EVENTS
    // =========================================================

    legalProvisionList?.addEventListener(
        "change",
        event => {

            const checkbox = event.target.closest(
                "[data-legal-provision-id]"
            );

            if (!checkbox) return;

            const provisionId = Number(
                checkbox.dataset.legalProvisionId
            );

            if (checkbox.checked) {

                pendingLegalProvisionIds.add(provisionId);

            } else {

                pendingLegalProvisionIds.delete(provisionId);
            }

            updateLegalSelectionSummary();
        }
    );


    // =========================================================
    // 18. LEGAL PROVISION SEARCH
    // =========================================================

    legalProvisionSearch?.addEventListener(
        "input",
        renderLegalProvisions
    );


    // =========================================================
    // 19. CONFIRM LEGAL SECTION SELECTION
    // =========================================================

    confirmLegalSelectionButton?.addEventListener(
        "click",
        () => {

            selectedLegalProvisionIds =
                new Set(pendingLegalProvisionIds);

            updateLegalSelectionSummary();

            legalProvisionModal?.hide();
        }
    );


    // =========================================================
    // 20. AUTOMATIC FIR NUMBER PREVIEW
    // =========================================================
    // =========================================================
// 20. AUTOMATIC FIR NUMBER PREVIEW
// =========================================================

async function loadNextFIRNumber() {

    const firNumberInput =
        document.getElementById("fir_number");

    if (!firNumberInput) return;

    // Only Investigator can register FIRs.
    if (!canRegisterFIR) return;

    if (getValue("editingFirId")) return;

    firNumberInput.readOnly = true;

    firNumberInput.value = "Loading next FIR number...";

    try {

        const result = await apiRequest(
            `${API_BASE_URL}/api/firs/next-number`,
            {
                method: "GET"
            }
        );

        if (getValue("editingFirId")) return;

        firNumberInput.value =
            result.next_fir_number || "";

        firNumberInput.dataset.lastFirNumber =
            result.last_fir_number || "";

    } catch (error) {

        console.error("Next FIR Number Error:", error);

        firNumberInput.value = "";

        firNumberInput.placeholder =
            "Unable to fetch FIR number. Refresh the form.";
    }
}

    // =========================================================
    // 21. PEOPLE FIELDS ENABLE / DISABLE
    // =========================================================

    function setPeopleFieldsDisabled(disabled) {

        const personFieldIds = [

            "complainant_name",
            "complainant_age",
            "complainant_gender",
            "complainant_contact",
            "complainant_address"

        ];

        personFieldIds.forEach(id => {

            const element = document.getElementById(id);

            if (element) {
                element.disabled = disabled;
            }
        });

        if (addSuspectButton) {
            addSuspectButton.disabled = disabled;
        }

        if (suspectsContainer) {

            suspectsContainer
                .querySelectorAll("input, select, textarea")
                .forEach(element => {
                    element.disabled = disabled;
                });
        }
    }


    // =========================================================
    // 22. DYNAMIC SUSPECT MANAGEMENT
    // =========================================================

    function addSuspectRow() {

        if (!suspectsContainer) return;

        suspectCounter++;

        const rowId = `suspect-${suspectCounter}`;

        const wrapper = document.createElement("div");

        wrapper.className =
            "border rounded-3 p-3 mb-3 suspect-card";

        wrapper.dataset.suspectId = rowId;

        wrapper.innerHTML = `

            <div class="d-flex justify-content-between align-items-center mb-3">

                <h6 class="fw-bold mb-0">
                    Suspect ${suspectsContainer.children.length + 1}
                </h6>

                <button type="button"
                        class="btn btn-sm btn-outline-danger"
                        data-remove-suspect>
                    Remove
                </button>

            </div>

            <div class="row g-3">

                <div class="col-md-4">

                    <label class="form-label">
                        Full Name
                    </label>

                    <input type="text"
                           class="form-control"
                           data-field="full_name"
                           maxlength="150"
                           placeholder="Suspect full name">

                </div>

                <div class="col-md-2">

                    <label class="form-label">
                        Age
                    </label>

                    <input type="number"
                           class="form-control"
                           data-field="age"
                           min="0"
                           max="120"
                           placeholder="Age">

                </div>

                <div class="col-md-3">

                    <label class="form-label">
                        Gender
                    </label>

                    <select class="form-select"
                            data-field="gender">

                        <option value="">Select</option>
                        <option value="MALE">Male</option>
                        <option value="FEMALE">Female</option>
                        <option value="OTHER">Other</option>

                    </select>

                </div>

                <div class="col-md-3">

                    <label class="form-label">
                        Contact Number
                    </label>

                    <input type="text"
                           class="form-control"
                           data-field="contact_number"
                           maxlength="20"
                           placeholder="Contact number">

                </div>

                <div class="col-md-6">

                    <label class="form-label">
                        Address
                    </label>

                    <input type="text"
                           class="form-control"
                           data-field="address"
                           placeholder="Address">

                </div>

                <div class="col-md-6">

                    <label class="form-label">
                        Alias Name
                    </label>

                    <input type="text"
                           class="form-control"
                           data-field="alias_name"
                           maxlength="150"
                           placeholder="Optional alias">

                </div>

            </div>
        `;

        suspectsContainer.appendChild(wrapper);

        updateSuspectNumbers();
    }


    function updateSuspectNumbers() {

        if (!suspectsContainer) return;

        const rows = suspectsContainer.querySelectorAll(
            "[data-suspect-id]"
        );

        rows.forEach((row, index) => {

            const heading = row.querySelector("h6");

            if (heading) {
                heading.textContent = `Suspect ${index + 1}`;
            }
        });
    }


    function collectSuspects() {

        if (!suspectsContainer) return [];

        const rows = suspectsContainer.querySelectorAll(
            "[data-suspect-id]"
        );

        const suspects = [];

        rows.forEach(row => {

            const read = field => {

                const element = row.querySelector(
                    `[data-field="${field}"]`
                );

                return element
                    ? element.value.trim()
                    : "";
            };

            const fullName = read("full_name");

            if (!fullName) {

                const hasOtherData = [

                    "age",
                    "gender",
                    "contact_number",
                    "address",
                    "alias_name"

                ].some(field => read(field));

                if (hasOtherData) {

                    throw new Error(
                        "Enter the full name for every suspect with other details."
                    );
                }

                return;
            }

            const ageValue = read("age");

            const suspect = {

                full_name: fullName,

                alias_name:
                    read("alias_name") || null,

                age:
                    ageValue === ""
                        ? null
                        : Number(ageValue),

                gender:
                    read("gender") || null,

                contact_number:
                    read("contact_number") || null,

                address:
                    read("address") || null
            };

            if (
                suspect.age !== null &&
                (
                    !Number.isInteger(suspect.age) ||
                    suspect.age < 0 ||
                    suspect.age > 120
                )
            ) {

                throw new Error(
                    `Invalid age for suspect ${fullName}.`
                );
            }

            suspects.push(suspect);
        });

        return suspects;
    }


    // Remove suspect event

    suspectsContainer?.addEventListener(
        "click",
        event => {

            const removeButton = event.target.closest(
                "[data-remove-suspect]"
            );

            if (!removeButton) return;

            const row = removeButton.closest(
                "[data-suspect-id]"
            );

            if (row) {

                row.remove();

                updateSuspectNumbers();
            }
        }
    );


    // Add suspect event

    addSuspectButton?.addEventListener(
        "click",
        addSuspectRow
    );


    // =========================================================
    // 23. COMPLAINANT PAYLOAD
    // =========================================================

    function buildComplainantPayload() {

        const fullName = getValue("complainant_name");

        if (!fullName) {

            throw new Error(
                "Complainant name is required."
            );
        }

        const ageValue = getValue("complainant_age");

        const age = ageValue === ""
            ? null
            : Number(ageValue);

        if (
            age !== null &&
            (
                !Number.isInteger(age) ||
                age < 0 ||
                age > 120
            )
        ) {

            throw new Error(
                "Complainant age must be between 0 and 120."
            );
        }

        return {

            full_name: fullName,

            age: age,

            gender:
                getOptionalText("complainant_gender"),

            contact_number:
                getOptionalText("complainant_contact"),

            address:
                getOptionalText("complainant_address")
        };
    }


    // =========================================================
    // 24. FIR FORM PAYLOAD
    // =========================================================

    function buildFIRPayload(isEditing = false) {

        const incidentDate = getValue("incident_date");

        if (!incidentDate) {

            throw new Error(
                "Incident date and time are required."
            );
        }

        const latitudeValue = getValue("latitude");

        const longitudeValue = getValue("longitude");

        const payload = {

            fir_number:
                getValue("fir_number"),

            title:
                getValue("title"),

            description:
                getValue("description"),

            incident_type:
                getValue("incident_type"),

            crime_category:
                getOptionalText("crime_category"),

            law_regime:
                getOptionalText("law_regime"),

            crime_type_id:
                getSelectedCrimeTypeId(),

            legal_provision_ids:
                Array.from(selectedLegalProvisionIds),

            incident_date:
                incidentDate,

            incident_time:
                getOptionalText("incident_time"),

            incident_location:
                getValue("incident_location"),

            city:
                getOptionalText("city"),

            district:
                getOptionalText("district"),

            state:
                getOptionalText("state"),

            latitude:
                latitudeValue === ""
                    ? null
                    : Number(latitudeValue),

            longitude:
                longitudeValue === ""
                    ? null
                    : Number(longitudeValue),

            modus_operandi:
                getOptionalText("modus_operandi"),

            status:
                getValue("status"),

            priority:
                getValue("priority"),

            remarks:
                getOptionalText("remarks")
        };


        // Required field validations

        if (!payload.title) {
            throw new Error("Case title is required.");
        }

        if (!payload.description) {
            throw new Error("Incident description is required.");
        }

        if (!payload.incident_type) {
            throw new Error("Incident type is required.");
        }

        if (!payload.incident_location) {
            throw new Error("Incident location is required.");
        }


        // Latitude validation

        if (
            payload.latitude !== null &&
            (
                !Number.isFinite(payload.latitude) ||
                payload.latitude < -90 ||
                payload.latitude > 90
            )
        ) {

            throw new Error(
                "Latitude must be between -90 and 90."
            );
        }


        // Longitude validation

        if (
            payload.longitude !== null &&
            (
                !Number.isFinite(payload.longitude) ||
                payload.longitude < -180 ||
                payload.longitude > 180
            )
        ) {

            throw new Error(
                "Longitude must be between -180 and 180."
            );
        }


        // People associations are created only during registration.
        // FIR edit does not overwrite complainant or suspect records.

        if (!isEditing) {

            payload.complainant =
                buildComplainantPayload();

            payload.suspects =
                collectSuspects();
        }

        return payload;
    }


    // =========================================================
    // 25. CREATE / UPDATE FIR
    // =========================================================

    // =========================================================
// 25. CREATE / UPDATE FIR
// =========================================================

firForm?.addEventListener(
    "submit",
    async event => {

        event.preventDefault();

        hideMessage();

        // Frontend permission check.
        if (!canRegisterFIR) {

            showMessage(
                "You are not authorized to register or update FIR records.",
                "danger"
            );

            return;
        }

        if (!firForm.checkValidity()) {

            firForm.reportValidity();

            return;
        }

        const editingFirId = getValue("editingFirId");

        const isEditing = Boolean(editingFirId);

        if (isEditing && !canEditFIR) {

            showMessage(
                "You are not authorized to edit FIR records.",
                "danger"
            );

            return;
        }

        let payload;

        try {

            payload = buildFIRPayload(isEditing);

        } catch (error) {

            showMessage(error.message, "danger");

            return;
        }

        const url = isEditing

            ? `${API_BASE_URL}/api/firs/${encodeURIComponent(editingFirId)}`

            : `${API_BASE_URL}/api/firs`;

        const method = isEditing ? "PUT" : "POST";

        setLoading(true);

        try {

            const result = await apiRequest(url, {

                method,

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify(payload)
            });

            showMessage(

                isEditing

                    ? `FIR ${result.fir_number || editingFirId} updated successfully.`

                    : `FIR ${result.fir_number || ""} registered successfully with complainant and suspect details.`,

                "success"
            );

            resetForm();

            await loadFIRs();

        } catch (error) {

            console.error("FIR Save Error:", error);

            showMessage(error.message, "danger");

        } finally {

            setLoading(false);
        }
    }
);


    // =========================================================
    // 26. LOAD FIR RECORDS
    // =========================================================

    async function loadFIRs() {

        if (!tableBody) return;

        tableBody.innerHTML = `
            <tr>
                <td colspan="${getTableColumnCount()}" class="empty-state">
                    Loading FIR records...
                </td>
            </tr>
        `;

        try {

            const data = await apiRequest(
                `${API_BASE_URL}/api/firs`,
                {
                    method: "GET"
                }
            );

            // Supports both list responses and {items: []} responses.
            firRecords = Array.isArray(data)
                ? data
                : Array.isArray(data.items)
                    ? data.items
                    : [];

            currentPage = 1;

            updateStationColumn();

            updateStatistics();

            renderFIRTable();

        } catch (error) {

            console.error("FIR Load Error:", error);

            tableBody.innerHTML = `
                <tr>
                    <td colspan="${getTableColumnCount()}" class="empty-state">
                        ${escapeHTML(error.message)}
                    </td>
                </tr>
            `;

            if (recordCount) {
                recordCount.textContent =
                    "Unable to load FIR records.";
            }
        }
    }


    // =========================================================
    // 27. DASHBOARD STATISTICS
    // =========================================================

    function updateStatistics() {

        const totalElement =
            document.getElementById("totalFirs");

        const registeredElement =
            document.getElementById("registeredFirs");

        const investigationElement =
            document.getElementById("investigationFirs");

        const solvedElement =
            document.getElementById("solvedFirs");


        if (totalElement) {
            totalElement.textContent = firRecords.length;
        }

        if (registeredElement) {

            registeredElement.textContent =
                firRecords.filter(
                    fir => fir.status === "REGISTERED"
                ).length;
        }

        if (investigationElement) {

            investigationElement.textContent =
                firRecords.filter(
                    fir => fir.status === "UNDER_INVESTIGATION"
                ).length;
        }

        if (solvedElement) {

            solvedElement.textContent =
                firRecords.filter(
                    fir => fir.status === "SOLVED"
                ).length;
        }
    }


    // =========================================================
    // 28. FILTER AND SEARCH
    // =========================================================

    function getFilteredFIRs() {

        const search =
            searchInput?.value.trim().toLowerCase() || "";

        const selectedStatus =
            statusFilter?.value || "";

        return firRecords.filter(fir => {

            const searchableText = [

                fir.fir_number,
                fir.title,
                fir.incident_location,
                fir.city,
                fir.district,
                fir.crime_category,
                getFIRStationName(fir)

            ].join(" ").toLowerCase();

            const matchesSearch =
                !search || searchableText.includes(search);

            const matchesStatus =
                !selectedStatus || fir.status === selectedStatus;

            return matchesSearch && matchesStatus;
        });
    }


    // =========================================================
    // 29. RENDER FIR TABLE
    // =========================================================

    // =========================================================
// 29. RENDER FIR TABLE
// =========================================================

function renderFIRTable() {

    if (!tableBody) return;

    const filteredFIRs = getFilteredFIRs();

    const totalRecords = filteredFIRs.length;

    const totalPages = Math.ceil(
        totalRecords / FIR_PAGE_SIZE
    );

    if (currentPage > totalPages) {
        currentPage = Math.max(1, totalPages);
    }

    if (totalRecords === 0) {

        tableBody.innerHTML = `
            <tr>
                <td colspan="${getTableColumnCount()}" class="empty-state">
                    No FIR records found.
                </td>
            </tr>
        `;

        if (recordCount) {
            recordCount.textContent =
                `Showing 0 of ${firRecords.length} records`;
        }

        if (pagination) {
            pagination.innerHTML = "";
        }

        return;
    }

    const startIndex =
        (currentPage - 1) * FIR_PAGE_SIZE;

    const endIndex = Math.min(
        startIndex + FIR_PAGE_SIZE,
        totalRecords
    );

    const pageRecords = filteredFIRs.slice(
        startIndex,
        endIndex
    );

    tableBody.innerHTML = pageRecords.map(fir => {

        const statusClass =
            `status-${fir.status || "REGISTERED"}`;

        const priorityClass =
            `priority-${fir.priority || "MEDIUM"}`;

        return `

            <tr>

                <td>#${escapeHTML(fir.id)}</td>

                <td>
                    <span class="fir-number">
                        ${escapeHTML(fir.fir_number)}
                    </span>
                </td>

                <td>
                    <span class="case-title">
                        ${escapeHTML(fir.title)}
                    </span>
                </td>

                <td>
                    ${escapeHTML(formatCategory(fir.crime_category))}
                </td>

                ${isAdmin ? `

                    <td data-admin-station-cell="true"
                        class="text-nowrap">

                        ${escapeHTML(getFIRStationName(fir))}

                    </td>

                ` : ""}

                <td>
                    ${escapeHTML(formatDate(fir.incident_date))}
                </td>

                <td>
                    <span class="priority-badge ${priorityClass}">
                        ${escapeHTML(formatPriority(fir.priority))}
                    </span>
                </td>

                <td>
                    <span class="status-badge ${statusClass}">
                        ${escapeHTML(formatStatus(fir.status))}
                    </span>
                </td>

                <td class="text-nowrap">

                    <button type="button"
                            class="action-btn"
                            data-action="view"
                            data-id="${escapeHTML(fir.id)}">
                        View
                    </button>

                    ${canEditFIR ? `

                        <button type="button"
                                class="action-btn"
                                data-action="edit"
                                data-id="${escapeHTML(fir.id)}">
                            Edit
                        </button>

                    ` : ""}

                    <button type="button"
                            class="action-btn"
                            data-fir-pdf="${escapeHTML(fir.id)}">
                        PDF + QR
                    </button>

                </td>

            </tr>

        `;

    }).join("");

    if (recordCount) {

        recordCount.textContent =
            `Showing ${startIndex + 1}-${endIndex} of ${totalRecords} filtered records (${firRecords.length} total FIRs)`;
    }

    if (!pagination) return;

    let paginationHTML = `

        <button class="page-btn"
                data-page="${currentPage - 1}"
                ${currentPage === 1 ? "disabled" : ""}>
            Previous
        </button>

    `;

    if (currentPage > 3) {

        paginationHTML += `
            <button class="page-btn" data-page="1">1</button>
        `;

        if (currentPage > 4) {
            paginationHTML += `
                <span class="page-dots">...</span>
            `;
        }
    }

    const startPage = Math.max(
        1,
        currentPage - 2
    );

    const endPage = Math.min(
        totalPages,
        currentPage + 2
    );

    for (
        let page = startPage;
        page <= endPage;
        page++
    ) {

        paginationHTML += `

            <button class="page-btn ${page === currentPage ? "active" : ""}"
                    data-page="${page}">
                ${page}
            </button>

        `;
    }

    if (currentPage < totalPages - 2) {

        if (currentPage < totalPages - 3) {

            paginationHTML += `
                <span class="page-dots">...</span>
            `;
        }

        paginationHTML += `

            <button class="page-btn"
                    data-page="${totalPages}">
                ${totalPages}
            </button>

        `;
    }

    paginationHTML += `

        <button class="page-btn"
                data-page="${currentPage + 1}"
                ${currentPage === totalPages ? "disabled" : ""}>
            Next
        </button>

    `;

    pagination.innerHTML = paginationHTML;
}


    // =========================================================
    // 30. FIR DETAILS HELPERS
    // =========================================================

    function addDetail(label, value) {

        return `

            <div class="col-md-6">

                <div class="detail-label">
                    ${escapeHTML(label)}
                </div>

                <div class="detail-value">
                    ${escapeHTML(value ?? "—")}
                </div>

            </div>

        `;
    }


    function addPersonDetails(person, role) {

        if (!person) return "";

        return `

            <div class="col-12">

                <div class="border rounded-3 p-3">

                    <div class="fw-bold mb-3">
                        ${escapeHTML(role)}
                    </div>

                    <div class="row g-3">

                        ${addDetail("Name", person.full_name)}

                        ${addDetail("Alias", person.alias_name)}

                        ${addDetail("Age", person.age)}

                        ${addDetail("Gender", person.gender)}

                        ${addDetail("Contact", person.contact_number)}

                        ${addDetail("Address", person.address)}

                    </div>

                </div>

            </div>

        `;
    }


    // =========================================================
    // 31. VIEW FIR DETAILS
    // =========================================================

    async function viewFIR(firId) {

        try {

            const fir = await apiRequest(
                `${API_BASE_URL}/api/firs/${encodeURIComponent(firId)}`,
                {
                    method: "GET"
                }
            );

            const modalFirNumber =
                document.getElementById("modalFirNumber");

            if (modalFirNumber) {

                modalFirNumber.textContent =
                    `FIR Number: ${fir.fir_number}`;
            }

            const details = [

                ["FIR ID", fir.id],

                ["FIR Number", fir.fir_number],

                ["Case Title", fir.title],

                ["Crime Category", formatCategory(fir.crime_category)],

                ["Applicable Law", fir.law_regime],

                ["Incident Type", fir.incident_type],

                ["Incident Date", formatDateTime(fir.incident_date)],

                ["Separate Incident Time", fir.incident_time],

                ["Incident Location", fir.incident_location],

                ["City", fir.city],

                ["District", fir.district],

                ["State", fir.state],

                ["Latitude", fir.latitude],

                ["Longitude", fir.longitude],

                ["Priority", formatPriority(fir.priority)],

                ["Status", formatStatus(fir.status)],

                ["Description", fir.description],

                ["Modus Operandi", fir.modus_operandi],

                ["Remarks", fir.remarks],

                ["Registered By (User ID)", fir.registered_by],

                ["Station ID", fir.station_id],

                ["Police Station", getFIRStationName(fir)],

                ["Created At", formatDateTime(fir.created_at)]

            ];

            let html = details.map(
                ([label, value]) => addDetail(label, value)
            ).join("");


            // Fetch complainant and suspects separately.

            try {

                const people = await apiRequest(
                    `${API_BASE_URL}/api/firs/${encodeURIComponent(firId)}/people`,
                    {
                        method: "GET"
                    }
                );

                html += `

                    <div class="col-12">

                        <hr>

                        <h6 class="fw-bold">
                            People Involved
                        </h6>

                    </div>

                `;

                if (people.complainant) {

                    html += addPersonDetails(
                        people.complainant,
                        "Complainant"
                    );

                } else {

                    html += `

                        <div class="col-12 text-secondary small">
                            No complainant details found.
                        </div>

                    `;
                }

                const suspects = people.suspects || [];

                html += `

                    <div class="col-12 mt-3">

                        <h6 class="fw-bold">
                            Suspects (${suspects.length})
                        </h6>

                    </div>

                `;

                if (suspects.length > 0) {

                    suspects.forEach((person, index) => {

                        html += addPersonDetails(
                            person,
                            `Suspect ${index + 1}`
                        );
                    });

                } else {

                    html += `

                        <div class="col-12 text-secondary small">
                            No suspects recorded.
                        </div>

                    `;
                }

            } catch (peopleError) {

                console.error(
                    "People details could not be loaded:",
                    peopleError
                );

                html += `

                    <div class="col-12">

                        <div class="alert alert-warning small">

                            FIR details loaded, but people information
                            could not be retrieved.

                            ${escapeHTML(peopleError.message)}

                        </div>

                    </div>

                `;
            }

            const detailsContent =
                document.getElementById("firDetailsContent");

            if (detailsContent) {
                detailsContent.innerHTML = html;
            }

            const modalElement =
                document.getElementById("firDetailsModal");

            if (modalElement && window.bootstrap) {

                bootstrap.Modal
                    .getOrCreateInstance(modalElement)
                    .show();
            }

        } catch (error) {

            showMessage(error.message, "danger");
        }
    }


    // =========================================================
    // 32. DATE CONVERSION FOR EDITING
    // =========================================================

    function toDateTimeLocal(value) {

        if (!value) return "";

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return String(value).slice(0, 16);
        }

        const localDate = new Date(
            date.getTime() -
            date.getTimezoneOffset() * 60000
        );

        return localDate.toISOString().slice(0, 16);
    }


    // =========================================================
    // 33. RESTORE CRIME TYPE DURING EDIT
    // =========================================================

    function restoreCrimeCategory(fir) {

        if (!crimeCategorySelect) return;

        const possibleValues = [

            fir.crime_category,
            fir.crime_type_code,
            fir.crime_type?.code,
            fir.crime_type?.crime_type,
            fir.crime_type?.crime_category

        ]
            .filter(Boolean)
            .map(value => String(value).trim().toLowerCase());

        const options = Array.from(
            crimeCategorySelect.options
        );

        const matchingOption = options.find(option => {

            const values = [

                option.value,
                option.textContent,
                option.dataset.crimeTypeName,
                option.dataset.crimeCategory

            ]
                .filter(Boolean)
                .map(value => String(value).trim().toLowerCase());

            return values.some(value =>
                possibleValues.includes(value)
            );
        });

        if (matchingOption) {

            crimeCategorySelect.value =
                matchingOption.value;

        } else {

            crimeCategorySelect.value =
                fir.crime_category || "";
        }
    }


    // =========================================================
    // 34. RESTORE LEGAL PROVISIONS DURING EDIT
    // =========================================================

    function extractLegalProvisionIds(fir) {

        let ids = [];

        if (Array.isArray(fir.legal_provision_ids)) {

            ids = fir.legal_provision_ids;

        } else if (Array.isArray(fir.legal_provisions)) {

            ids = fir.legal_provisions.map(item =>

                typeof item === "object"
                    ? item.id
                    : item

            );

        } else if (Array.isArray(fir.applicable_legal_provisions)) {

            ids = fir.applicable_legal_provisions.map(item =>

                typeof item === "object"
                    ? item.id
                    : item

            );
        }

        return ids
            .map(Number)
            .filter(id => Number.isInteger(id) && id > 0);
    }


    async function restoreLegalProvisions(fir) {

        selectedLegalProvisionIds.clear();

        pendingLegalProvisionIds.clear();

        const existingIds =
            extractLegalProvisionIds(fir);

        const crimeTypeId =
            getSelectedCrimeTypeId();

        if (!crimeTypeId) {

            selectedLegalProvisionIds =
                new Set(existingIds);

            updateLegalSelectionSummary();

            return;
        }

        try {

            await loadLegalProvisions(crimeTypeId);

            const availableIds = new Set(
                availableLegalProvisions.map(item =>
                    Number(item.id)
                )
            );

            selectedLegalProvisionIds = new Set(

                existingIds.filter(id =>
                    availableIds.has(id)
                )
            );

            pendingLegalProvisionIds =
                new Set(selectedLegalProvisionIds);

        } catch (error) {

            console.error(
                "Could not restore legal provisions:",
                error
            );

            // Preserve the IDs returned by the FIR API.
            selectedLegalProvisionIds =
                new Set(existingIds);
        }

        updateLegalSelectionSummary();
    }


    // =========================================================
    // 35. FILL FORM FOR EDIT
    // =========================================================

    async function fillFormForEdit(fir) {

        const editingFirId =
            document.getElementById("editingFirId");

        if (editingFirId) {
            editingFirId.value = fir.id;
        }

        const firNumberField =
            document.getElementById("fir_number");

        if (firNumberField) {

            firNumberField.readOnly = true;

            firNumberField.value =
                fir.fir_number || "";
        }


        const fields = [

            "title",
            "description",
            "incident_type",
            "law_regime",
            "incident_location",
            "city",
            "district",
            "state",
            "latitude",
            "longitude",
            "modus_operandi",
            "status",
            "priority",
            "remarks"

        ];

        fields.forEach(field => {

            const element =
                document.getElementById(field);

            if (element) {
                element.value = fir[field] ?? "";
            }
        });


        // Restore crime type after the database options are loaded.

        restoreCrimeCategory(fir);


        const incidentDate =
            document.getElementById("incident_date");

        if (incidentDate) {

            incidentDate.value =
                toDateTimeLocal(fir.incident_date);
        }


        const incidentTime =
            document.getElementById("incident_time");

        if (incidentTime) {

            incidentTime.value =
                fir.incident_time
                    ? String(fir.incident_time).slice(0, 5)
                    : "";
        }


        // Restore legal provision selections if the API provides IDs.

        await restoreLegalProvisions(fir);


        // People associations are not updated during FIR editing.

        const complainantFields = [

            "complainant_name",
            "complainant_age",
            "complainant_gender",
            "complainant_contact",
            "complainant_address"

        ];

        complainantFields.forEach(id => {

            const element =
                document.getElementById(id);

            if (element) {
                element.value = "";
            }
        });


        if (suspectsContainer) {
            suspectsContainer.innerHTML = "";
        }

        // Disable people fields during edit.
        // This prevents the required complainant field from
        // blocking an FIR update.

        setPeopleFieldsDisabled(true);


        const formTitle =
            document.getElementById("formTitle");

        if (formTitle) {
            formTitle.textContent =
                `Update FIR #${fir.id}`;
        }


        if (submitButton) {
            submitButton.textContent = "Update FIR";
        }


        const cancelButton =
            document.getElementById("cancelEditButton");

        if (cancelButton) {
            cancelButton.hidden = false;
        }


        document.getElementById("firFormSection")?.scrollIntoView({

            behavior: "smooth",

            block: "start"

        });
    }


    // =========================================================
    // 36. EDIT FIR
    // =========================================================

    // =========================================================
// 36. EDIT FIR
// =========================================================

async function editFIR(firId) {

    if (!canEditFIR) {

        showMessage(
            "Only Investigators can edit FIR records.",
            "danger"
        );

        return;
    }

    try {

        const fir = await apiRequest(
            `${API_BASE_URL}/api/firs/${encodeURIComponent(firId)}`,
            {
                method: "GET"
            }
        );

        await fillFormForEdit(fir);

        hideMessage();

    } catch (error) {

        console.error("Edit FIR Error:", error);

        showMessage(error.message, "danger");
    }
}


    // =========================================================
    // 37. TABLE ACTION HANDLING
    // =========================================================

    // =========================================================
// 37. TABLE ACTION HANDLING
// =========================================================

tableBody?.addEventListener(
    "click",
    async event => {

        const button = event.target.closest(
            "button[data-action]"
        );

        if (!button) return;

        const firId = Number(button.dataset.id);

        if (
            !Number.isInteger(firId) ||
            firId <= 0
        ) {

            showMessage(
                "Invalid FIR ID.",
                "danger"
            );

            return;
        }

        if (button.dataset.action === "view") {
            await viewFIR(firId);
        }

        if (button.dataset.action === "edit") {

            if (!canEditFIR) {

                showMessage(
                    "You are not authorized to edit FIR records.",
                    "danger"
                );

                return;
            }

            await editFIR(firId);
        }
    }
);


    // =========================================================
    // 38. RESET FORM
    // =========================================================

    // =========================================================
// 38. RESET FORM
// =========================================================

function resetForm() {

    if (!canRegisterFIR) return;

    firForm?.reset();

    selectedLegalProvisionIds.clear();

    pendingLegalProvisionIds.clear();

    availableLegalProvisions = [];

    updateLegalSelectionSummary();

    if (legalProvisionModal) {
        legalProvisionModal.hide();
    }

    const editingFirId =
        document.getElementById("editingFirId");

    if (editingFirId) {
        editingFirId.value = "";
    }

    const formTitle =
        document.getElementById("formTitle");

    if (formTitle) {
        formTitle.textContent = "Register New FIR";
    }

    if (submitButton) {
        submitButton.textContent = "Register FIR";
    }

    const cancelButton =
        document.getElementById("cancelEditButton");

    if (cancelButton) {
        cancelButton.hidden = true;
    }

    const priority =
        document.getElementById("priority");

    if (priority) {
        priority.value = "MEDIUM";
    }

    const status =
        document.getElementById("status");

    if (status) {
        status.value = "REGISTERED";
    }

    const state =
        document.getElementById("state");

    if (state) {
        state.value = "Maharashtra";
    }

    const incidentDate =
        document.getElementById("incident_date");

    if (incidentDate) {
        incidentDate.value = "";
    }

    const firNumber =
        document.getElementById("fir_number");

    if (firNumber) {
        firNumber.readOnly = true;
    }

    if (suspectsContainer) {
        suspectsContainer.innerHTML = "";
    }

    suspectCounter = 0;

    setPeopleFieldsDisabled(false);

    loadNextFIRNumber();
}


    // =========================================================
    // 39. BUTTON EVENTS
    // =========================================================

    // =========================================================
// 39. BUTTON EVENTS
// =========================================================

document.getElementById("clearFormButton")?.addEventListener(
    "click",
    () => {

        if (!canRegisterFIR) return;

        resetForm();

        hideMessage();
    }
);


document.getElementById("cancelEditButton")?.addEventListener(
    "click",
    () => {

        if (!canRegisterFIR) return;

        resetForm();

        hideMessage();
    }
);


document.getElementById("newFirButton")?.addEventListener(
    "click",
    () => {

        if (!canRegisterFIR) return;

        resetForm();

        hideMessage();

        document.getElementById("firFormSection")?.scrollIntoView({

            behavior: "smooth",

            block: "start"
        });
    }
);


document.getElementById("refreshButton")?.addEventListener(
    "click",
    loadFIRs
);

    // =========================================================
    // 40. SEARCH LISTENER
    // =========================================================

    searchInput?.addEventListener(
        "input",
        () => {

            currentPage = 1;

            renderFIRTable();
        }
    );


    // =========================================================
    // 41. STATUS FILTER LISTENER
    // =========================================================

    statusFilter?.addEventListener(
        "change",
        () => {

            currentPage = 1;

            renderFIRTable();
        }
    );


    // =========================================================
    // 42. PAGINATION LISTENER
    // =========================================================

    pagination?.addEventListener(
        "click",
        event => {

            const button = event.target.closest(
                "[data-page]"
            );

            if (!button || button.disabled) return;

            const selectedPage =
                Number(button.dataset.page);

            const totalPages = Math.ceil(
                getFilteredFIRs().length / FIR_PAGE_SIZE
            );

            if (
                selectedPage < 1 ||
                selectedPage > totalPages
            ) {
                return;
            }

            currentPage = selectedPage;

            renderFIRTable();
        }
    );


    // =========================================================
    // 43. FIR PDF + QR GENERATION
    // =========================================================

    async function generateFIRPDF(firId) {

        const currentToken =
            sessionStorage.getItem("access_token");

        const currentTokenType =
            sessionStorage.getItem("token_type") || "bearer";

        if (!currentToken) {

            window.location.href = "/";

            return;
        }

        const button = document.querySelector(
            `[data-fir-pdf="${CSS.escape(String(firId))}"]`
        );

        if (button) {

            button.disabled = true;

            button.textContent = "Generating...";
        }

        try {

            const response = await fetch(

                `${API_BASE_URL}/api/firs/${encodeURIComponent(firId)}/generate-pdf`,

                {

                    method: "POST",

                    headers: {

                        Authorization:
                            `${currentTokenType} ${currentToken}`,

                        Accept: "application/pdf"

                    },

                    cache: "no-store"
                }
            );


            if (response.status === 401) {

                sessionStorage.removeItem("access_token");

                sessionStorage.removeItem("token_type");

                sessionStorage.removeItem("current_user");

                sessionStorage.removeItem("refresh_token");

                window.location.href = "/";

                return;
            }


            if (!response.ok) {

                const data =
                    await response.json().catch(() => ({}));

                throw new Error(
                    data.detail || "Unable to generate FIR PDF."
                );
            }


            const blob = await response.blob();

            if (
                blob.type &&
                !blob.type.toLowerCase().includes("application/pdf")
            ) {

                throw new Error(
                    "Invalid PDF response from server."
                );
            }


            const pdfUrl =
                URL.createObjectURL(blob);

            const pdfWindow =
                window.open(pdfUrl, "_blank");


            if (!pdfWindow) {

                const link =
                    document.createElement("a");

                link.href = pdfUrl;

                link.download =
                    `FIR_${firId}.pdf`;

                document.body.appendChild(link);

                link.click();

                link.remove();
            }


            setTimeout(() => {

                URL.revokeObjectURL(pdfUrl);

            }, 60000);

        } catch (error) {

            console.error("FIR PDF Error:", error);

            alert(
                error.message || "PDF generation failed."
            );

        } finally {

            if (button) {

                button.disabled = false;

                button.textContent = "PDF + QR";
            }
        }
    }


    // =========================================================
    // 44. PDF BUTTON EVENT DELEGATION
    // =========================================================

    tableBody?.addEventListener(
        "click",
        event => {

            const button = event.target.closest(
                "[data-fir-pdf]"
            );

            if (!button) return;

            const firId =
                button.getAttribute("data-fir-pdf");

            if (firId) {
                generateFIRPDF(firId);
            }
        }
    );


    // =========================================================
    // 45. LOGOUT
    // =========================================================

    document.getElementById("logoutButton")?.addEventListener(
        "click",
        () => {

            sessionStorage.removeItem("access_token");

            sessionStorage.removeItem("token_type");

            sessionStorage.removeItem("current_user");

            sessionStorage.removeItem("refresh_token");

            window.location.href = "/";
        }
    );

    // =========================================================
// 46. INITIALIZATION
// =========================================================

// Initialize Bootstrap legal-provision modal.

if (legalProvisionModalElement && window.bootstrap) {
    legalProvisionModal = new bootstrap.Modal(
        legalProvisionModalElement
    );
}

// Apply permissions before loading page data.
applyRolePermissions();

// Load database-driven crime types before initializing
// the FIR form and loading FIR records.

loadCrimeTypes()
    .catch((error) => {
        console.error(
            "Crime type initialization failed:",
            error
        );
    })
    .finally(() => {
        if (canRegisterFIR) {
            resetForm();
        }

        updateStationColumn();
        loadFIRs();
    });
})
