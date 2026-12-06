
"use strict";

/*
=========================================================
 FIR MANAGEMENT - PDF + QR BUTTON
 Adds a visible PDF + QR button to every FIR row.
 Uses authenticated FastAPI endpoint.
=========================================================
*/

(() => {

    const API_BASE_URL = window.location.origin;

    function getToken() {
        return sessionStorage.getItem("access_token");
    }

    function getTokenType() {
        return sessionStorage.getItem("token_type") || "bearer";
    }

    function redirectToLogin() {
        const nextPath =
            window.location.pathname +
            window.location.search;

        window.location.href =
            "/?next=" + encodeURIComponent(nextPath);
    }

    function styleButton(button) {

        button.type = "button";
        button.textContent = "PDF + QR";
        button.title = "Generate FIR PDF with QR code";

        button.style.display = "inline-flex";
        button.style.alignItems = "center";
        button.style.justifyContent = "center";
        button.style.gap = "5px";
        button.style.padding = "6px 10px";
        button.style.margin = "3px";
        button.style.border = "1px solid #14243a";
        button.style.borderRadius = "6px";
        button.style.background = "#14243a";
        button.style.color = "#ffffff";
        button.style.fontSize = "11px";
        button.style.fontWeight = "600";
        button.style.whiteSpace = "nowrap";
        button.style.cursor = "pointer";
        button.style.visibility = "visible";
        button.style.opacity = "1";
    }

    function addPDFButtons() {

        const tableBody =
            document.getElementById("firTableBody");

        if (!tableBody) return;

        const rows = tableBody.querySelectorAll("tr");

        rows.forEach(row => {

            const cells = row.querySelectorAll("td");

            // Ignore loading and empty-state rows.
            if (cells.length < 8) return;

            const firstCellText =
                cells[0].textContent.trim();

            const idMatch =
                firstCellText.match(/#?\s*(\d+)/);

            if (!idMatch) return;

            const firId = idMatch[1];

            const actionCell = cells[cells.length - 1];

            let button = actionCell.querySelector(
                "[data-fir-pdf], [data-pdf-qr-action]"
            );

            if (!button) {

                button = document.createElement("button");

                button.setAttribute(
                    "data-pdf-qr-action",
                    firId
                );

                actionCell.appendChild(button);
            }

            // Ensure the correct FIR ID is attached.
            button.setAttribute(
                "data-pdf-qr-action",
                firId
            );

            styleButton(button);

        });
    }

    async function generatePDF(firId, button) {

        const token = getToken();

        if (!token) {
            redirectToLogin();
            return;
        }

        let pdfWindow = null;

        try {

            button.disabled = true;
            button.textContent = "Generating...";

            // Open synchronously to avoid popup blocking.
            pdfWindow = window.open("about:blank", "_blank");

            const response = await fetch(
                `${API_BASE_URL}/api/firs/${encodeURIComponent(firId)}/generate-pdf`,
                {
                    method: "POST",
                    headers: {
                        "Authorization":
                            `${getTokenType()} ${token}`,
                        "Accept": "application/pdf"
                    },
                    cache: "no-store"
                }
            );

            if (response.status === 401) {

                if (pdfWindow) pdfWindow.close();

                sessionStorage.removeItem("access_token");
                sessionStorage.removeItem("token_type");
                sessionStorage.removeItem("current_user");

                redirectToLogin();
                return;
            }

            if (!response.ok) {

                const errorData =
                    await response.json().catch(() => ({}));

                throw new Error(
                    errorData.detail ||
                    `PDF generation failed (${response.status}).`
                );
            }

            const contentType =
                response.headers.get("content-type") || "";

            if (!contentType.toLowerCase().includes("application/pdf")) {
                throw new Error(
                    "Server did not return a valid PDF."
                );
            }

            const blob = await response.blob();

            const pdfUrl = URL.createObjectURL(blob);

            if (pdfWindow && !pdfWindow.closed) {

                pdfWindow.location.href = pdfUrl;

            } else {

                const downloadLink =
                    document.createElement("a");

                downloadLink.href = pdfUrl;
                downloadLink.download =
                    `FIR_${firId}.pdf`;

                document.body.appendChild(downloadLink);
                downloadLink.click();
                downloadLink.remove();
            }

            button.textContent = "PDF + QR";

            setTimeout(() => {
                URL.revokeObjectURL(pdfUrl);
            }, 120000);

        } catch (error) {

            if (pdfWindow && !pdfWindow.closed) {
                pdfWindow.close();
            }

            console.error("FIR PDF + QR Error:", error);

            alert(
                error.message ||
                "Unable to generate FIR PDF."
            );

        } finally {

            button.disabled = false;
            button.textContent = "PDF + QR";
        }
    }

    function initialize() {

        const tableBody =
            document.getElementById("firTableBody");

        if (!tableBody) {
            console.error(
                "FIR PDF + QR: firTableBody not found."
            );
            return;
        }

        // Add buttons to existing rows.
        addPDFButtons();

        // Handle clicks for both existing and injected buttons.
        tableBody.addEventListener("click", event => {

            const button = event.target.closest(
                "[data-fir-pdf], [data-pdf-qr-action]"
            );

            if (!button) return;

            event.preventDefault();
            event.stopPropagation();

            const firId =
                button.getAttribute("data-fir-pdf") ||
                button.getAttribute("data-pdf-qr-action");

            if (!firId) return;

            generatePDF(firId, button);

        }, true);

        // FIR rows are loaded dynamically by fir.js.
        const observer = new MutationObserver(() => {
            addPDFButtons();
        });

        observer.observe(tableBody, {
            childList: true,
            subtree: true
        });

        console.log(
            "FIR PDF + QR button system initialized."
        );
    }

    if (document.readyState === "loading") {

        document.addEventListener(
            "DOMContentLoaded",
            initialize
        );

    } else {

        initialize();
    }

})();
