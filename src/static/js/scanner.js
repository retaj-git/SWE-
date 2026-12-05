document.addEventListener("DOMContentLoaded", () => {
    const startBtn = document.getElementById("start-camera-btn");
    const stopBtn = document.getElementById("stop-camera-btn");
    const manualForm = document.getElementById("manual-scan-form");
    const manualInput = document.getElementById("manual-qr-input");
    const eventSelect = document.getElementById("event-filter-select");
    const resultBox = document.getElementById("scan-result-box");
    const scanLogBody = document.getElementById("scan-log-body");
    const presentCounter = document.getElementById("present-counter");

    let html5QrCode = null;
    let isScanning = false;
    let lastScannedCode = "";
    let lastScanTime = 0;

    function showFeedback(status, message, attendee = null) {
        let alertClass = "alert-danger";
        let badgeText = "INVALID TICKET";

        if (status === "valid") {
            alertClass = "alert-success";
            badgeText = "ACCESS GRANTED";
        } else if (status === "duplicate") {
            alertClass = "alert-warning";
            badgeText = "DUPLICATE SCAN";
        }

        const attendeeDetails = attendee
            ? `<div class="mt-2 pt-2 border-top small">
                 <strong>Attendee:</strong> ${attendee.name} (${attendee.email})<br>
                 <strong>Event:</strong> ${attendee.event} | <strong>Ticket #${attendee.ticket_id}</strong>
               </div>`
            : "";

        resultBox.className = `alert ${alertClass} shadow-sm mb-3`;
        resultBox.innerHTML = `
            <div class="d-flex justify-content-between align-items-center">
                <span class="badge bg-dark">${badgeText}</span>
                <small class="text-muted">${new Date().toLocaleTimeString()}</small>
            </div>
            <p class="fw-bold mb-0 mt-2">${message}</p>
            ${attendeeDetails}
        `;
        resultBox.classList.remove("d-none");

        // Append to recent scan log table
        if (scanLogBody) {
            const emptyRow = document.getElementById("empty-log-row");
            if (emptyRow) emptyRow.remove();

            const badgeColor = status === "valid" ? "bg-success" : status === "duplicate" ? "bg-warning text-dark" : "bg-danger";
            const row = document.createElement("tr");
            row.innerHTML = `
                <td class="small">${new Date().toLocaleTimeString()}</td>
                <td class="small fw-semibold">${attendee ? attendee.name : "Unknown"}</td>
                <td class="small">${attendee ? attendee.event : "-"}</td>
                <td><span class="badge ${badgeColor}">${badgeText}</span></td>
            `;
            scanLogBody.prepend(row);
        }

        // Increment live checked-in counter on valid scan
        if (status === "valid" && presentCounter) {
            const currentVal = parseInt(presentCounter.textContent, 10) || 0;
            presentCounter.textContent = currentVal + 1;
        }
    }

    async function verifyPayload(qrPayload) {
        const trimmed = qrPayload.trim();
        if (!trimmed) return;

        // Prevent rapid duplicate API calls for the exact same QR within 3 seconds
        const now = Date.now();
        if (trimmed === lastScannedCode && now - lastScanTime < 3000) {
            return;
        }
        lastScannedCode = trimmed;
        lastScanTime = now;

        const selectedEventId = eventSelect ? eventSelect.value : "";

        try {
            const response = await fetch("/api/scan-ticket", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    qr_payload: trimmed,
                    event_id: selectedEventId || null,
                }),
            });

            const data = await response.json();
            showFeedback(data.status || "invalid", data.message || "Verification failed.", data.attendee || null);
        } catch (err) {
            showFeedback("invalid", "Network error while verifying ticket.");
        }
    }

    // Camera Scanner Controls
    if (startBtn && typeof Html5Qrcode !== "undefined") {
        startBtn.addEventListener("click", async () => {
            if (isScanning) return;
            try {
                html5QrCode = new Html5Qrcode("qr-reader");
                await html5QrCode.start(
                    { facingMode: "environment" },
                    { fps: 10, qrbox: { width: 240, height: 240 } },
                    (decodedText) => {
                        verifyPayload(decodedText);
                    },
                    () => {}
                );
                isScanning = true;
                startBtn.classList.add("d-none");
                stopBtn.classList.remove("d-none");
            } catch (err) {
                showFeedback("invalid", "Camera access unavailable or denied. Use manual payload verification below.");
            }
        });
    }

    if (stopBtn) {
        stopBtn.addEventListener("click", async () => {
            if (html5QrCode && isScanning) {
                await html5QrCode.stop();
                html5QrCode.clear();
                isScanning = false;
                stopBtn.classList.add("d-none");
                startBtn.classList.remove("d-none");
            }
        });
    }

    // Manual Verification Fallback (great for desktop/Codespaces testing)
    if (manualForm) {
        manualForm.addEventListener("submit", (e) => {
            e.preventDefault();
            if (manualInput && manualInput.value.trim()) {
                lastScannedCode = ""; // Allow immediate manual re-test to demonstrate duplicate detection
                verifyPayload(manualInput.value);
                manualInput.value = "";
            }
        });
    }
});