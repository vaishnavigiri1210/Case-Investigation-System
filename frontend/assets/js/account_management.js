
document.addEventListener("DOMContentLoaded", () => {

    const API = window.location.origin;

    const token = sessionStorage.getItem("access_token");
    const tokenType = sessionStorage.getItem("token_type") || "bearer";

    const messageBox = document.getElementById("messageBox");

    if (!token) {
        window.location.replace("/");
        return;
    }

    const authHeaders = {
        "Authorization": `${tokenType} ${token}`
    };


    // =====================================================
    // MESSAGE
    // =====================================================

    function showMessage(message, type = "success") {

        messageBox.textContent = message;
        messageBox.className = `message ${type}`;

        window.scrollTo({
            top: 0,
            behavior: "smooth"
        });
    }


    // =====================================================
    // API
    // =====================================================

    async function apiRequest(url, options = {}) {

        const response = await fetch(`${API}${url}`, {
            ...options,
            headers: {
                ...authHeaders,
                ...(options.headers || {})
            }
        });

        const data = await response.json().catch(() => ({}));

        if (response.status === 401) {
            sessionStorage.clear();
            window.location.replace("/");
            throw new Error("Session expired. Please login again.");
        }

        if (!response.ok) {
            throw new Error(
                typeof data.detail === "string"
                    ? data.detail
                    : "Request failed."
            );
        }

        return data;
    }


    // =====================================================
    // BUTTON LOADING
    // =====================================================

    function setButtonLoading(button, loading, normalText) {

        button.disabled = loading;

        button.textContent = loading
            ? "Please wait..."
            : normalText;
    }


    // =====================================================
    // PHOTO PREVIEW
    // =====================================================

    function setupPreview(inputId, previewId) {

        const input = document.getElementById(inputId);
        const preview = document.getElementById(previewId);

        input.addEventListener("change", () => {

            const file = input.files[0];

            if (!file) {
                preview.removeAttribute("src");
                preview.style.display = "none";
                return;
            }

            const allowed = [
                "image/jpeg",
                "image/png",
                "image/webp"
            ];

            if (!allowed.includes(file.type)) {
                input.value = "";
                preview.style.display = "none";
                showMessage(
                    "Only JPG, PNG or WEBP photos are allowed.",
                    "error"
                );
                return;
            }

            if (file.size > 5 * 1024 * 1024) {
                input.value = "";
                preview.style.display = "none";
                showMessage(
                    "Photo must be 5 MB or smaller.",
                    "error"
                );
                return;
            }

            preview.src = URL.createObjectURL(file);
            preview.style.display = "block";
        });
    }

    setupPreview("chiefPhoto", "chiefPreview");
    setupPreview("investigatorPhoto", "investigatorPreview");


    // =====================================================
    // LOAD CURRENT USER AND ROLE
    // =====================================================

    async function initializePage() {

        try {

            const user = await apiRequest("/api/auth/me");

            document.getElementById("pageDescription").textContent =
                `Logged in as ${user.full_name} (${user.role}).`;

            if (user.role === "ADMIN") {

                document.getElementById(
                    "adminRegistrationPanel"
                ).hidden = false;

            } else if (user.role === "STATION_OFFICER") {

                document.getElementById(
                    "investigatorRegistrationPanel"
                ).hidden = false;

                document.getElementById(
                    "assignedStationText"
                ).textContent =
                    `Station ID: ${user.station_id}. New investigators are automatically assigned to your station.`;

            } else if (user.role === "INVESTIGATOR") {

                showMessage(
                    "You can change your own password here. Account registration is restricted to authorized officers.",
                    "success"
                );

            } else {

                throw new Error("Unknown account role.");

            }

        } catch (error) {

            showMessage(error.message, "error");

        }
    }


    // =====================================================
    // ADMIN: STATION + CHIEF REGISTRATION
    // =====================================================

    const adminForm = document.getElementById(
        "adminRegistrationForm"
    );

    adminForm.addEventListener("submit", async (event) => {

        event.preventDefault();

        const button = document.getElementById(
            "adminSubmitButton"
        );

        setButtonLoading(
            button,
            true,
            "Create Station & Chief Officer"
        );

        try {

            const formData = new FormData(adminForm);

            const result = await apiRequest(
                "/api/accounts/stations-with-chief",
                {
                    method: "POST",
                    body: formData
                }
            );

            adminForm.reset();

            document.getElementById(
                "chiefPreview"
            ).style.display = "none";

            showMessage(
                `${result.message} Station: ${result.station.station_name}. Chief Officer: ${result.chief_officer.full_name}. Share the initial password securely with the Chief Officer.`,
                "success"
            );

        } catch (error) {

            showMessage(error.message, "error");

        } finally {

            setButtonLoading(
                button,
                false,
                "Create Station & Chief Officer"
            );

        }
    });


    // =====================================================
    // CHIEF OFFICER: INVESTIGATOR REGISTRATION
    // =====================================================

    const investigatorForm = document.getElementById(
        "investigatorRegistrationForm"
    );

    investigatorForm.addEventListener("submit", async (event) => {

        event.preventDefault();

        const button = document.getElementById(
            "investigatorSubmitButton"
        );

        setButtonLoading(
            button,
            true,
            "Register Investigator"
        );

        try {

            const formData = new FormData(
                investigatorForm
            );

            const result = await apiRequest(
                "/api/accounts/investigators",
                {
                    method: "POST",
                    body: formData
                }
            );

            investigatorForm.reset();

            document.getElementById(
                "investigatorPreview"
            ).style.display = "none";

            showMessage(
                `${result.message} Name: ${result.officer.full_name}. Share the initial password securely with the Investigator.`,
                "success"
            );

        } catch (error) {

            showMessage(error.message, "error");

        } finally {

            setButtonLoading(
                button,
                false,
                "Register Investigator"
            );

        }
    });


    // =====================================================
    // CHANGE OWN PASSWORD
    // =====================================================

    const passwordForm = document.getElementById(
        "changePasswordForm"
    );

    passwordForm.addEventListener("submit", async (event) => {

        event.preventDefault();

        const currentPassword = document.getElementById(
            "currentPassword"
        ).value;

        const newPassword = document.getElementById(
            "newPassword"
        ).value;

        const confirmPassword = document.getElementById(
            "confirmPassword"
        ).value;

        const button = document.getElementById(
            "changePasswordButton"
        );

        if (newPassword.length < 8) {
            showMessage(
                "New password must contain at least 8 characters.",
                "error"
            );
            return;
        }

        if (newPassword !== confirmPassword) {
            showMessage(
                "New password and confirm password do not match.",
                "error"
            );
            return;
        }

        setButtonLoading(
            button,
            true,
            "Change Password"
        );

        try {

            const result = await apiRequest(
                "/api/auth/change-password",
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({
                        current_password: currentPassword,
                        new_password: newPassword
                    })
                }
            );

            passwordForm.reset();

            showMessage(
                result.message + " Please login again.",
                "success"
            );

            // Clear this browser's current session.
            sessionStorage.clear();

            setTimeout(() => {
                window.location.replace("/");
            }, 1800);

        } catch (error) {

            showMessage(error.message, "error");

        } finally {

            setButtonLoading(
                button,
                false,
                "Change Password"
            );

        }
    });


    // =====================================================
    // NAVIGATION
    // =====================================================

    document.getElementById("backButton").addEventListener(
        "click",
        () => {
            window.location.href = "/pages/dashboard.html";
        }
    );


    initializePage();

});
