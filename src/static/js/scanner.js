document.addEventListener("DOMContentLoaded", () => {
    const resultBox = document.getElementById("scan-result-box");
    const resultIcon = document.getElementById("scan-result-icon");
    const resultText = document.getElementById("scan-result-text");
    const eventSelect = document.getElementById("event-filter-select");
    const presentCounter = document.getElementById("present-counter");
    const scanLogBody = document.getElementById("scan-log-body");

    const startBtn = document.getElementById("start-camera-btn");
    const stopBtn = document.getElementById("stop-camera-btn");
    const manualScanForm = document.getElementById("manual-scan-form");
    const manualQrInput = document.getElementById("manual-qr-input");

    const manualTabBtn = document.getElementById("manual-tab");
    const manualSearchForm = document.getElementById("manual-search-form");
    const manualSearchInput = document.getElementById("manual-search-input");
    const manualResultsBody = document.getElementById("manual-results-body");

    let html5QrCode = null;
    let isScanning = false;
    let scanCooldown = false;

    // Synthesize audio feedback using Web Audio API (UC-02: distinct valid vs duplicate/error sound)
    function playFeedbackTone(type) {
        try {
            const AudioCtx = window.AudioContext || window.webkitAudioContext;
            if (!AudioCtx) return;
            const ctx = new AudioCtx();
            const now = ctx.currentTime;

            if (type === "valid") {
                const osc = ctx.createOscillator();
                const gain = ctx.createGain();
                osc.type = "sine";
                osc.frequency.setValueAtTime(880, now);
                osc.frequency.setValueAtTime(1174, now + 0.08);
                gain.gain.setValueAtTime(0.15, now);
                gain.gain.exponentialRampToValueAtTime(0.001, now + 0.25);
                osc.connect(gain);
                gain.connect(ctx.destination);
                osc.start(now);
                osc.stop(now + 0.25);
            } else {
                // Duplicate or invalid: double low warning buzzer
                [0, 0.16].forEach((offset) => {
                    const osc = ctx.createOscillator();
                    const gain = ctx.createGain();
                    osc.type = "sawtooth";
                    osc.frequency.setValueAtTime(type === "duplicate" ? 220 : 180, now + offset);
                    gain.gain.setValueAtTime(0.18, now + offset);
                    gain.gain.exponentialRampToValueAtTime(0.001, now + offset + 0.13);
                    osc.connect(gain);
                    gain.connect(ctx.destination);
                    osc.start(now + offset);
                    osc.stop(now + offset + 0.13);
                });
            }
        } catch (err) {
            // Ignore audio errors when browser blocks autoplay
        }
    }

    function showBanner(status, message) {
        resultBox.classList.remove("d-none", "alert-success", "alert-danger", "alert-warning");
        if (status === "valid") {
            resultBox.classList.add("alert-success");
            resultIcon.textContent = "✓";
        } else if (status === "duplicate") {
            resultBox.classList.add("alert-danger");
            resultIcon.textContent = "⚠";
        } else {
            resultBox.classList.add("alert-danger");
            resultIcon.textContent = "✕";
        }
        resultText.textContent = message;
        playFeedbackTone(status);
    }

    function appendLogRow(attendeeName, eventTitle, status) {
        const emptyRow = document.getElementById("empty-log-row");
        if (emptyRow) emptyRow.remove();

        const nowStr = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
        const badgeMap = {
            valid: '<span class="badge bg-success">Present</span>',
            duplicate: '<span class="badge bg-danger">Duplicate</span>',
            invalid: '<span class="badge bg-secondary">Invalid</span>',
        };

        const tr = document.createElement("tr");
        tr.innerHTML = `
            <td class="small text-muted">${nowStr}</td>
            <td class="fw-semibold">${attendeeName || "Unknown"}</td>
            <td class="small">${eventTitle || "-"}</td>
            <td>${badgeMap[status] || badgeMap.invalid}</td>
        `;
        scanLogBody.prepend(tr);
    }

    function incrementPresentCounter() {
        if (!presentCounter) return;
        const current = parseInt(presentCounter.textContent, 10) || 0;
        presentCounter.textContent = String(current + 1);
    }

    async function verifyQrPayload(payload) {
        try {
            const res = await fetch("/api/scan-ticket", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    qr_payload: payload,
                    event_id: eventSelect ? eventSelect.value : "",
                }),
            });
            const data = await res.json();
            showBanner(data.status || "invalid", data.message || "Scan failed.");
            const att = data.attendee || {};
            appendLogRow(att.name, att.event, data.status || "invalid");
            if (data.status === "valid") {
                incrementPresentCounter();
            }
        } catch (err) {
            showBanner("invalid", "Network error while verifying ticket.");
        }
    }

    // Camera scanner controls
    if (startBtn && stopBtn) {
        startBtn.addEventListener("click", async () => {
            if (isScanning || typeof Html5Qrcode === "undefined") return;
            html5QrCode = new Html5Qrcode("qr-reader");
            try {
                await html5QrCode.start(
                    { facingMode: "environment" },
                    { fps: 10, qrbox: { width: 220, height: 220 } },
                    (decodedText) => {
                        if (scanCooldown) return;
                        scanCooldown = true;
                        verifyQrPayload(decodedText);
                        setTimeout(() => { scanCooldown = false; }, 2000);
                    }
                );
                isScanning = true;
                startBtn.classList.add("d-none");
                stopBtn.classList.remove("d-none");
            } catch (err) {
                showBanner("invalid", "Camera access denied or unavailable. Use Manual Check-In instead.");
            }
        });

        stopBtn.addEventListener("click", async () => {
            if (!html5QrCode || !isScanning) return;
            await html5QrCode.stop();
            isScanning = false;
            stopBtn.classList.add("d-none");
            startBtn.classList.remove("d-none");
        });
    }

    // Direct ticket code form
    if (manualScanForm) {
        manualScanForm.addEventListener("submit", (e) => {
            e.preventDefault();
            const code = manualQrInput.value.trim();
            if (!code) return;
            verifyQrPayload(code);
            manualQrInput.value = "";
        });
    }

    // Manual Check-In search & action (FR-10)
    async function loadManualAttendees() {
        if (!manualResultsBody) return;
        const q = manualSearchInput ? manualSearchInput.value.trim() : "";
        const evId = eventSelect ? eventSelect.value : "";
        const params = new URLSearchParams();
        if (q) params.set("q", q);
        if (evId) params.set("event_id", evId);

        manualResultsBody.innerHTML = '<tr><td colspan="4" class="text-center text-muted py-3 small">Searching...</td></tr>';

        try {
            const res = await fetch(`/api/manual-checkin/search?${params.toString()}`);
            const data = await res.json();
            const rows = data.results || [];

            if (!rows.length) {
                manualResultsBody.innerHTML = '<tr><td colspan="4" class="text-center text-muted py-3 small">No matching registered students found.</td></tr>';
                return;
            }

            manualResultsBody.innerHTML = "";
            rows.forEach((item) => {
                const tr = document.createElement("tr");
                const isPresent = item.attendance_status === "Present";
                tr.innerHTML = `
                    <td class="small text-muted">#${item.user_id}</td>
                    <td>
                        <div class="fw-semibold small">${item.name}</div>
                        <div class="text-muted" style="font-size: 0.75rem;">${item.email}</div>
                    </td>
                    <td class="small">${item.event_title}</td>
                    <td class="text-end">
                        ${isPresent
                            ? '<span class="badge bg-success">Present</span>'
                            : `<button type="button" class="btn btn-primary btn-sm manual-checkin-btn" data-reg-id="${item.registration_id}">Mark Present</button>`
                        }
                    </td>
                `;
                manualResultsBody.appendChild(tr);
            });

            manualResultsBody.querySelectorAll(".manual-checkin-btn").forEach((btn) => {
                btn.addEventListener("click", async () => {
                    const regId = btn.getAttribute("data-reg-id");
                    btn.disabled = true;
                    try {
                        const res = await fetch("/api/manual-checkin", {
                            method: "POST",
                            headers: { "Content-Type": "application/json" },
                            body: JSON.stringify({ registration_id: regId }),
                        });
                        const result = await res.json();
                        showBanner(result.status || "invalid", result.message || "Manual check-in failed.");
                        const att = result.attendee || {};
                        appendLogRow(att.name, att.event, result.status || "invalid");
                        if (result.status === "valid") {
                            incrementPresentCounter();
                            btn.outerHTML = '<span class="badge bg-success">Present</span>';
                        } else {
                            btn.disabled = false;
                        }
                    } catch (err) {
                        showBanner("invalid", "Network error during manual check-in.");
                        btn.disabled = false;
                    }
                });
            });
        } catch (err) {
            manualResultsBody.innerHTML = '<tr><td colspan="4" class="text-center text-danger py-3 small">Failed to load attendees.</td></tr>';
        }
    }

    if (manualSearchForm) {
        manualSearchForm.addEventListener("submit", (e) => {
            e.preventDefault();
            loadManualAttendees();
        });
    }

    if (manualTabBtn) {
        manualTabBtn.addEventListener("shown.bs.tab", loadManualAttendees);
    }

    if (eventSelect) {
        eventSelect.addEventListener("change", () => {
            if (manualTabBtn && manualTabBtn.classList.contains("active")) {
                loadManualAttendees();
            }
        });
    }
});