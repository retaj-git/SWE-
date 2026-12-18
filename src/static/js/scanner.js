document.addEventListener("DOMContentLoaded", () => {
    const startBtn = document.getElementById("start-camera-btn");
    const stopBtn = document.getElementById("stop-camera-btn");
    const manualForm = document.getElementById("manual-scan-form");
    const manualInput = document.getElementById("manual-qr-input");
    const eventSelect = document.getElementById("event-filter-select");
    const resultBox = document.getElementById("scan-result-box");
    const scanLogBody = document.getElementById("scan-log-body");
    const presentCounter = document.getElementById("present-counter");

    // FR-10 Manual Check-In Elements
    const attendeeSearchForm = document.getElementById("attendee-search-form");
    const attendeeSearchInput = document.getElementById("attendee-search-input");
    const attendeeResultsBody = document.getElementById("attendee-results-body");

    let html5QrCode = null;
    let isScanning = false;
    let lastScannedCode = "";
    let lastScanTime = 0;

    // Web Audio API beep feedback for UC-02 / FR-09
    function playBeep(type) {
        try {
            const AudioCtx = window.AudioContext || window.webkitAudioContext;
            if (!AudioCtx) return;
            const ctx = new AudioCtx();
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.connect(gain);
            gain.connect(ctx.destination);

            if (type === "valid") {
                osc.type = "sine";
                osc.frequency.setValueAtTime(880, ctx.currentTime);
                gain.gain.setValueAtTime(0.15, ctx.currentTime);
                osc.start();
                osc.stop(ctx.currentTime + 0.14);
            } else if (type === "duplicate") {
                osc.type = "triangle";
                osc.frequency.setValueAtTime(420, ctx.currentTime);
                gain.gain.setValueAtTime(0.15, ctx.currentTime);
                osc.start();
                osc.stop(ctx.currentTime + 0.12);
                setTimeout(() => {
                    const osc2 = ctx.createOscillator();
                    const gain2 = ctx.createGain();
                    osc2.type = "triangle";
                    osc2.frequency.setValueAtTime(340, ctx.currentTime);
                    gain2.gain.setValueAtTime(0.15, ctx.currentTime);
                    osc2.connect(gain2);
                    gain2.connect(ctx.destination);
                    osc2.start();
                    osc2.stop(ctx.currentTime + 0.16);
                }, 140);
            } else {
                osc.type = "sawtooth";
                osc.frequency.setValueAtTime(220, ctx.currentTime);
                gain.gain.setValueAtTime(0.15, ctx.currentTime);
                osc.start();
                osc.stop(ctx.currentTime + 0.25);
            }
        } catch (err) {
            // Audio playback is best-effort
        }
    }

    function showFeedback(status, message, attendee = null) {
        playBeep(status);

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

        if (status === "valid" && presentCounter) {
            const currentVal = parseInt(presentCounter.textContent, 10) || 0;
            presentCounter.textContent = currentVal + 1;
        }
    }

    async function verifyPayload(qrPayload) {
        const trimmed = qrPayload.trim();
        if (!trimmed) return;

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

    // FR-10: Search registered attendees by ID, name, or university email
    async function searchAttendees(query) {
        if (!attendeeResultsBody) return;
        const selectedEventId = eventSelect ? eventSelect.value : "";
        const params = new URLSearchParams();
        if (selectedEventId) params.set("event_id", selectedEventId);
        if (query) params.set("q", query.trim());

        try {
            const response = await fetch(`/api/event-attendees?${params.toString()}`);
            const data = await response.json();
            const list = data.attendees || [];

            if (list.length === 0) {
                attendeeResultsBody.innerHTML = `
                    <tr><td colspan="4" class="text-center text-muted py-3 small">No matching registered attendees found.</td></tr>
                `;
                return;
            }

            attendeeResultsBody.innerHTML = list.map((a) => {
                const isPresent = a.status === "Present";
                const actionHtml = isPresent
                    ? `<span class="badge bg-secondary">Present</span>`
                    : `<button type="button" class="btn btn-success btn-sm manual-checkin-btn" data-reg-id="${a.registration_id}">Mark Present</button>`;
                return `
                    <tr>
                        <td class="small">#${a.user_id}</td>
                        <td class="small">
                            <div class="fw-semibold">${a.name}</div>
                            <div class="text-muted">${a.email}</div>
                        </td>
                        <td class="small">${a.event_title}</td>
                        <td class="text-end">${actionHtml}</td>
                    </tr>
                `;
            }).join("");

            attendeeResultsBody.querySelectorAll(".manual-checkin-btn").forEach((btn) => {
                btn.addEventListener("click", async () => {
                    const regId = btn.getAttribute("data-reg-id");
                    btn.disabled = true;
                    await performManualCheckIn(regId);
                    searchAttendees(attendeeSearchInput ? attendeeSearchInput.value : "");
                });
            });
        } catch (err) {
            attendeeResultsBody.innerHTML = `
                <tr><td colspan="4" class="text-center text-danger py-3 small">Failed to load attendees.</td></tr>
            `;
        }
    }

    async function performManualCheckIn(registrationId) {
        try {
            const response = await fetch("/api/manual-checkin", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ registration_id: registrationId }),
            });
            const data = await response.json();
            showFeedback(data.status || "invalid", data.message || "Manual check-in failed.", data.attendee || null);
        } catch (err) {
            showFeedback("invalid", "Network error while performing manual check-in.");
        }
    }

    if (attendeeSearchForm) {
        attendeeSearchForm.addEventListener("submit", (e) => {
            e.preventDefault();
            searchAttendees(attendeeSearchInput ? attendeeSearchInput.value : "");
        });
    }

    if (eventSelect) {
        eventSelect.addEventListener("change", () => {
            if (attendeeResultsBody) {
                searchAttendees(attendeeSearchInput ? attendeeSearchInput.value : "");
            }
        });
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
                showFeedback("invalid", "Camera access unavailable or denied. Use manual payload verification or Manual Check-In tab.");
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

    if (manualForm) {
        manualForm.addEventListener("submit", (e) => {
            e.preventDefault();
            if (manualInput && manualInput.value.trim()) {
                lastScannedCode = "";
                verifyPayload(manualInput.value);
                manualInput.value = "";
            }
        });
    }
});