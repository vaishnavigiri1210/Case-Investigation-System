
"use strict";

/*
 * POLICE CASE INTELLIGENCE SYSTEM
 * Profile Page
 *
 * APIs:
 * GET    /api/profile/me
 * PATCH  /api/profile/me
 * GET    /api/profile/me/photo
 * POST   /api/profile/me/photo
 * DELETE /api/profile/me/photo
 */

(() => {
    const API_BASE = "/api/profile";

    const elements = {
        alert: document.getElementById("profileAlert"),
        form: document.getElementById("profileForm"),

        fullName: document.getElementById("profileFullName"),
        email: document.getElementById("profileEmail"),
        phone: document.getElementById("profilePhone"),
        badge: document.getElementById("profileBadge"),
        role: document.getElementById("profileRole"),
        station: document.getElementById("profileStation"),

        photo: document.getElementById("profilePhotoPreview"),
        photoPlaceholder: document.getElementById("profilePhotoPlaceholder"),
        photoInitials: document.getElementById("profilePhotoInitials"),
        photoInput: document.getElementById("profilePhotoInput"),
        photoUserName: document.getElementById("photoUserName"),

        uploadPhoto: document.getElementById("uploadPhotoBtn"),
        removePhoto: document.getElementById("removePhotoBtn"),

        saveButton: document.getElementById("saveProfileBtn"),
        saveText: document.getElementById("saveProfileText"),
        reloadButton: document.getElementById("reloadProfileBtn"),

        accountStatus: document.getElementById("profileAccountStatus"),
        lastLogin: document.getElementById("profileLastLogin")
    };

    let currentProfile = null;
    let currentPhotoUrl = null;
    let selectedPhoto = null;

    function getToken() {
        return sessionStorage.getItem("access_token") ||
               localStorage.getItem("access_token") ||
               "";
    }

    function getTokenType() {
        return sessionStorage.getItem("token_type") ||
               localStorage.getItem("token_type") ||
               "bearer";
    }

    function authHeaders(extra = {}) {
        const token = getToken();

        if (!token) {
            throw new Error("Login session not found. Please login again.");
        }

        return {
            ...extra,
            Authorization: `${getTokenType()} ${token}`
        };
    }

    async function apiRequest(url, options = {}) {
        const headers = authHeaders(options.headers || {});

        const response = await fetch(url, {
            ...options,
            headers,
            credentials: "same-origin"
        });

        if (response.status === 401) {
            throw new Error("Your session has expired. Please login again.");
        }

        if (response.status === 403) {
            throw new Error("You are not authorized to perform this action.");
        }

        if (!response.ok) {
            let message = `Request failed (${response.status})`;

            try {
                const data = await response.json();
                message = data.detail || data.message || message;
            } catch (_) {
                // Keep default message when response is not JSON.
            }

            throw new Error(message);
        }

        return response;
    }

    function showAlert(message, type = "success") {
        if (!elements.alert) return;

        elements.alert.className = `alert alert-${type}`;
        elements.alert.textContent = message;
        elements.alert.style.display = "block";

        window.scrollTo({ top: 0, behavior: "smooth" });
    }

    function hideAlert() {
        if (!elements.alert) return;

        elements.alert.style.display = "none";
        elements.alert.textContent = "";
    }

    function normalizeProfile(data) {
        if (!data || typeof data !== "object") {
            throw new Error("Invalid profile response received from server.");
        }

        // Supports both direct response and wrapped response formats.
        return data.profile || data.user || data.data || data;
    }

    function normalizeRole(role) {
        if (!role) return "Not assigned";

        const value = typeof role === "object"
            ? (role.value || role.name || "")
            : String(role);

        const normalized = value.toUpperCase();

        const labels = {
            ADMIN: "Admin",
            STATION_OFFICER: "Chief Officer",
            CHIEF_OFFICER: "Chief Officer",
            INVESTIGATOR: "Investigation Officer"
        };

        return labels[normalized] || value.replaceAll("_", " ");
    }

    function getInitials(name) {
        if (!name) return "U";

        const parts = String(name).trim().split(/\s+/);

        if (parts.length === 1) {
            return parts[0].substring(0, 1).toUpperCase();
        }

        return (
            parts[0].substring(0, 1) +
            parts[parts.length - 1].substring(0, 1)
        ).toUpperCase();
    }

    function formatDate(value) {
        if (!value) return "Not available";

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return String(value);
        }

        return date.toLocaleString("en-IN", {
            dateStyle: "medium",
            timeStyle: "short"
        });
    }

    function setPhotoPlaceholder(name) {
        if (elements.photoInitials) {
            elements.photoInitials.textContent = getInitials(name);
        }

        if (elements.photo) {
            elements.photo.style.display = "none";
            elements.photo.removeAttribute("src");
        }

        if (elements.photoPlaceholder) {
            elements.photoPlaceholder.style.display = "flex";
        }
    }

    function setPhoto(imageUrl) {
        if (!imageUrl || !elements.photo) {
            setPhotoPlaceholder(currentProfile?.full_name);
            return;
        }

        elements.photo.onload = () => {
            elements.photo.style.display = "block";

            if (elements.photoPlaceholder) {
                elements.photoPlaceholder.style.display = "none";
            }
        };

        elements.photo.onerror = () => {
            setPhotoPlaceholder(currentProfile?.full_name);
        };

        elements.photo.src = imageUrl;
    }

    function updateSidebar(profile, photoUrl = null) {
        const name = profile.full_name || profile.name || "User";
        const role = normalizeRole(profile.role);
        const station = profile.station_name || profile.station || "";

        const avatarSelectors = [
            "#sidebarAvatar",
            "#sidebarUserAvatar",
            ".sidebar-user-avatar",
            ".pcs-user-avatar",
            "[data-user-avatar]",
            ".user-avatar img"
        ];

        const nameSelectors = [
            "#sidebarUserName",
            "#sidebarUserFullName",
            ".sidebar-user-name",
            ".sidebar-user-info .name",
            "[data-user-name]"
        ];

        const roleSelectors = [
            "#sidebarUserRole",
            ".sidebar-user-role",
            ".sidebar-user-info .role",
            "[data-user-role]"
        ];

        document.querySelectorAll(avatarSelectors.join(",")).forEach((node) => {
            if (node.tagName === "IMG") {
                if (photoUrl) {
                    node.src = photoUrl;
                } else {
                    node.dataset.initials = getInitials(name);
                    node.alt = name;
                }
            } else {
                node.textContent = getInitials(name);
                if (photoUrl) {
                    node.style.backgroundImage = `url("${photoUrl}")`;
                    node.style.backgroundSize = "cover";
                    node.style.backgroundPosition = "center";
                }
            }
        });

        document.querySelectorAll(nameSelectors.join(",")).forEach((node) => {
            node.textContent = name;
        });

        document.querySelectorAll(roleSelectors.join(",")).forEach((node) => {
            node.textContent = station ? `${role} · ${station}` : role;
        });

        // Notify the universal app shell that profile information changed.
        window.dispatchEvent(new CustomEvent("pcs:profile-updated", {
            detail: {
                profile,
                photoUrl
            }
        }));
    }

    function fillProfile(profile) {
        currentProfile = profile;

        if (elements.fullName) {
            elements.fullName.value = profile.full_name || profile.name || "";
        }

        if (elements.email) {
            elements.email.value = profile.email || "";
        }

        if (elements.phone) {
            elements.phone.value =
                profile.phone_number || profile.phone || "";
        }

        if (elements.badge) {
            elements.badge.value =
                profile.badge_number || profile.badge || "Not assigned";
        }

        if (elements.role) {
            elements.role.value = normalizeRole(profile.role);
        }

        if (elements.station) {
            elements.station.value =
                profile.station_name ||
                profile.station ||
                "Not assigned";
        }

        if (elements.accountStatus) {
            const active = profile.is_active;

            elements.accountStatus.textContent =
                active === false ? "Inactive" :
                active === true ? "Active" :
                profile.account_status || "Not available";
        }

        if (elements.lastLogin) {
            elements.lastLogin.textContent = formatDate(profile.last_login);
        }

        if (elements.photoUserName) {
            elements.photoUserName.textContent =
                profile.full_name || profile.name || "User";
        }

        setPhotoPlaceholder(profile.full_name || profile.name);
        updateSidebar(profile);
    }

    async function loadProfilePhoto() {
        try {
            const response = await apiRequest(`${API_BASE}/me/photo`);

            const contentType = response.headers.get("content-type") || "";

            if (contentType.includes("application/json")) {
                const data = await response.json();
                const url = data.profile_photo_url || data.photo_url || null;

                if (url) {
                    setPhoto(url);
                    updateSidebar(currentProfile, url);
                } else {
                    setPhotoPlaceholder(currentProfile?.full_name);
                }

                return;
            }

            const blob = await response.blob();

            if (!blob.size || !blob.type.startsWith("image/")) {
                setPhotoPlaceholder(currentProfile?.full_name);
                return;
            }

            if (currentPhotoUrl) {
                URL.revokeObjectURL(currentPhotoUrl);
            }

            currentPhotoUrl = URL.createObjectURL(blob);

            setPhoto(currentPhotoUrl);
            updateSidebar(currentProfile, currentPhotoUrl);

        } catch (error) {
            // Missing photo should not stop the rest of the profile page.
            console.warn("Profile photo could not be loaded:", error.message);
            setPhotoPlaceholder(currentProfile?.full_name);
        }
    }

    async function loadProfile() {
        hideAlert();

        try {
            const response = await apiRequest(`${API_BASE}/me`);
            const data = await response.json();

            const profile = normalizeProfile(data);

            fillProfile(profile);
            await loadProfilePhoto();

        } catch (error) {
            console.error("Profile loading error:", error);
            showAlert(error.message || "Unable to load profile.", "danger");
        }
    }

    async function saveProfile(event) {
        event.preventDefault();
        hideAlert();

        if (!elements.form.reportValidity()) {
            return;
        }

        const fullName = elements.fullName.value.trim();
        const email = elements.email.value.trim();
        const phone = elements.phone.value.trim();

        if (!fullName || !email) {
            showAlert("Full Name and Email are required.", "warning");
            return;
        }

        const formData = new FormData();
        formData.append("full_name", fullName);
        formData.append("email", email);
        formData.append("phone_number", phone);

        elements.saveButton.disabled = true;
        elements.saveText.textContent = "Saving...";

        try {
            const response = await apiRequest(`${API_BASE}/me`, {
                method: "PATCH",
                body: formData
            });

            let data = {};

            try {
                data = await response.json();
            } catch (_) {
                // Some successful PATCH endpoints return an empty body.
            }

            const updatedProfile = normalizeProfile(
                data && Object.keys(data).length ? data : {
                    ...currentProfile,
                    full_name: fullName,
                    email,
                    phone_number: phone
                }
            );

            fillProfile(updatedProfile);

            showAlert("Profile updated successfully.", "success");

            // Refresh from server to ensure saved values are authoritative.
            await loadProfile();

        } catch (error) {
            console.error("Profile save error:", error);
            showAlert(error.message || "Unable to update profile.", "danger");
        } finally {
            elements.saveButton.disabled = false;
            elements.saveText.textContent = "Save Changes";
        }
    }

    async function uploadProfilePhoto() {
        hideAlert();

        const file = elements.photoInput?.files?.[0];

        if (!file) {
            showAlert("Please choose a profile photo first.", "warning");
            return;
        }

        const allowedTypes = [
            "image/jpeg",
            "image/png",
            "image/webp"
        ];

        if (!allowedTypes.includes(file.type)) {
            showAlert("Only JPG, PNG and WEBP images are allowed.", "warning");
            return;
        }

        if (file.size > 5 * 1024 * 1024) {
            showAlert("Photo size must be less than or equal to 5 MB.", "warning");
            return;
        }

        const formData = new FormData();
        formData.append("photo", file);

        elements.uploadPhoto.disabled = true;
        elements.uploadPhoto.textContent = "Uploading...";

        try {
            await apiRequest(`${API_BASE}/me/photo`, {
                method: "POST",
                body: formData
            });

            selectedPhoto = null;
            elements.photoInput.value = "";

            showAlert("Profile photo uploaded successfully.", "success");

            await loadProfilePhoto();

        } catch (error) {
            console.error("Photo upload error:", error);
            showAlert(error.message || "Unable to upload profile photo.", "danger");
        } finally {
            elements.uploadPhoto.disabled = false;
            elements.uploadPhoto.innerHTML =
                '<i class="fa-solid fa-upload me-1"></i> Upload';
        }
    }

    async function removeProfilePhoto() {
        hideAlert();

        const confirmed = window.confirm(
            "Are you sure you want to remove your profile photo?"
        );

        if (!confirmed) return;

        elements.removePhoto.disabled = true;

        try {
            await apiRequest(`${API_BASE}/me/photo`, {
                method: "DELETE"
            });

            if (currentPhotoUrl) {
                URL.revokeObjectURL(currentPhotoUrl);
                currentPhotoUrl = null;
            }

            elements.photoInput.value = "";
            setPhotoPlaceholder(currentProfile?.full_name);
            updateSidebar(currentProfile, null);

            showAlert("Profile photo removed successfully.", "success");

        } catch (error) {
            console.error("Photo remove error:", error);
            showAlert(error.message || "Unable to remove profile photo.", "danger");
        } finally {
            elements.removePhoto.disabled = false;
        }
    }

    function previewSelectedPhoto() {
        const file = elements.photoInput?.files?.[0];

        if (!file) return;

        if (!file.type.startsWith("image/")) {
            showAlert("Please select a valid image file.", "warning");
            elements.photoInput.value = "";
            return;
        }

        if (file.size > 5 * 1024 * 1024) {
            showAlert("Photo size must be less than or equal to 5 MB.", "warning");
            elements.photoInput.value = "";
            return;
        }

        selectedPhoto = file;

        const previewUrl = URL.createObjectURL(file);
        setPhoto(previewUrl);
    }

    function initialize() {
        if (!elements.form) {
            console.error("Profile form not found. Check profile.html IDs.");
            return;
        }

        elements.form.addEventListener("submit", saveProfile);

        elements.uploadPhoto?.addEventListener("click", uploadProfilePhoto);
        elements.removePhoto?.addEventListener("click", removeProfilePhoto);
        elements.photoInput?.addEventListener("change", previewSelectedPhoto);
        elements.reloadButton?.addEventListener("click", loadProfile);

        loadProfile();
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initialize);
    } else {
        initialize();
    }
})();
