document.addEventListener("DOMContentLoaded", () => {
    const modalEl = document.getElementById("clubLeaderOnboardingModal");
    if (!modalEl || typeof bootstrap === "undefined") {
        return;
    }

    const modal = new bootstrap.Modal(modalEl);
    const steps = Array.from(modalEl.querySelectorAll(".onboarding-step"));
    const progressBar = document.getElementById("onboardingProgressBar");
    const prevBtn = document.getElementById("onboardingPrevBtn");
    const nextBtn = document.getElementById("onboardingNextBtn");
    const finishBtn = document.getElementById("onboardingFinishBtn");

    let currentStep = 0;
    let persisted = false;

    const persistCompletion = () => {
        if (persisted) return;
        persisted = true;
        fetch("/club/onboarding/complete", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
        }).catch(() => {
            persisted = false;
        });
    };

    const renderStep = () => {
        steps.forEach((el, idx) => {
            el.classList.toggle("d-none", idx !== currentStep);
        });
        const pct = Math.round(((currentStep + 1) / steps.length) * 100);
        if (progressBar) progressBar.style.width = `${pct}%`;
        if (prevBtn) prevBtn.disabled = currentStep === 0;
        if (nextBtn) nextBtn.classList.toggle("d-none", currentStep === steps.length - 1);
        if (finishBtn) finishBtn.classList.toggle("d-none", currentStep !== steps.length - 1);
    };

    if (prevBtn) {
        prevBtn.addEventListener("click", () => {
            if (currentStep > 0) {
                currentStep -= 1;
                renderStep();
            }
        });
    }

    if (nextBtn) {
        nextBtn.addEventListener("click", () => {
            if (currentStep < steps.length - 1) {
                currentStep += 1;
                renderStep();
            }
        });
    }

    if (finishBtn) {
        finishBtn.addEventListener("click", () => {
            persistCompletion();
            modal.hide();
        });
    }

    modalEl.addEventListener("hidden.bs.modal", persistCompletion);

    renderStep();
    modal.show();
});