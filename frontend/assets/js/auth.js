
document.addEventListener("DOMContentLoaded", () => {

    const loginForm = document.getElementById("loginForm");
    const identifierInput = document.getElementById("email");
    const passwordInput = document.getElementById("password");

    const togglePassword = document.getElementById("togglePassword");
    const loginButton = document.getElementById("loginButton");
    const loginButtonText = document.getElementById("loginButtonText");
    const loginMessage = document.getElementById("loginMessage");

    const API_BASE_URL = window.location.origin;


    // SHOW / HIDE PASSWORD

    togglePassword.addEventListener("click", () => {

        const isPassword = passwordInput.type === "password";

        passwordInput.type = isPassword ? "text" : "password";

        togglePassword.textContent = isPassword ? "Hide" : "Show";

        togglePassword.setAttribute(
            "aria-label",
            isPassword ? "Hide password" : "Show password"
        );
    });


    // MESSAGE

    function showMessage(message, type = "error") {

        loginMessage.textContent = message;
        loginMessage.className = `login-message ${type}`;
        loginMessage.hidden = false;
    }


    function hideMessage() {

        loginMessage.textContent = "";
        loginMessage.className = "login-message";
        loginMessage.hidden = true;
    }


    // LOADING

    function setLoading(isLoading) {

        loginButton.disabled = isLoading;

        loginButtonText.textContent = isLoading
            ? "Signing in..."
            : "Sign In";
    }


    // LOGIN

    loginForm.addEventListener("submit", async (event) => {

        event.preventDefault();

        hideMessage();

        const identifier = identifierInput.value.trim();
        const password = passwordInput.value;

        if (!identifier || !password) {
            showMessage(
                "Please enter your email/badge number and password."
            );
            return;
        }

        setLoading(true);

        try {

            const response = await fetch(
                `${API_BASE_URL}/api/auth/login`,
                {
                    method: "POST",

                    headers: {
                        "Content-Type": "application/json"
                    },

                    body: JSON.stringify({
                        identifier: identifier,
                        password: password
                    })
                }
            );

            const data = await response.json().catch(
                () => ({})
            );

            if (!response.ok) {

                showMessage(
                    typeof data.detail === "string"
                        ? data.detail
                        : "Login failed. Please try again."
                );

                return;
            }

            if (!data.access_token || !data.user) {

                showMessage(
                    "Invalid login response received from server."
                );

                return;
            }

            sessionStorage.setItem(
                "access_token",
                data.access_token
            );

            sessionStorage.setItem(
                "token_type",
                data.token_type || "bearer"
            );

            sessionStorage.setItem(
                "current_user",
                JSON.stringify(data.user)
            );

            if (data.refresh_token) {

                sessionStorage.setItem(
                    "refresh_token",
                    data.refresh_token
                );
            }

            showMessage(
                "Login successful. Redirecting to dashboard...",
                "success"
            );

            loginButtonText.textContent = "Success";

           const params = new URLSearchParams(window.location.search);
const nextPath = params.get("next");

const isSafeInternalPath =
    nextPath &&
    nextPath.startsWith("/") &&
    !nextPath.startsWith("//") &&
    !nextPath.includes("\\");

if (isSafeInternalPath) {
    window.location.replace(nextPath);
} else {
    window.location.replace("/pages/dashboard.html");
}

        } catch (error) {

            console.error("Login API Error:", error);

            showMessage(
                "Cannot connect to server. Check whether FastAPI is running."
            );

        } finally {

            if (loginButtonText.textContent !== "Success") {
                setLoading(false);
            }
        }

    });

});
