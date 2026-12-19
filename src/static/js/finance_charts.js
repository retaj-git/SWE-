document.addEventListener("DOMContentLoaded", () => {
    // Apply progress bar widths cleanly without inline Jinja styles
    document.querySelectorAll(".budget-progress-bar").forEach((bar) => {
        const width = Math.min(100, Math.max(0, parseFloat(bar.dataset.width || "0")));
        bar.style.width = `${width}%`;
    });

    const analyticsRoot = document.getElementById("finance-analytics-root");
    if (!analyticsRoot || typeof Chart === "undefined") {
        return;
    }

    const endpoint = analyticsRoot.getAttribute("data-analytics-url") || "/api/finance/analytics";

    const palette = [
        "#0d6efd",
        "#198754",
        "#ffc107",
        "#dc3545",
        "#6f42c1",
        "#0dcaf0",
        "#fd7e14",
        "#6c757d",
    ];

    function renderCategoryChart(categoryData) {
        const canvas = document.getElementById("categorySpendingChart");
        const emptyEl = document.getElementById("categoryChartEmpty");
        if (!canvas) return;

        if (!categoryData || categoryData.length === 0) {
            canvas.classList.add("d-none");
            if (emptyEl) emptyEl.classList.remove("d-none");
            return;
        }

        if (emptyEl) emptyEl.classList.add("d-none");
        canvas.classList.remove("d-none");

        new Chart(canvas, {
            type: "doughnut",
            data: {
                labels: categoryData.map((item) => item.category),
                datasets: [
                    {
                        label: "Approved Spending (EGP)",
                        data: categoryData.map((item) => item.total),
                        backgroundColor: categoryData.map((_, i) => palette[i % palette.length]),
                        borderWidth: 1,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { position: "bottom" },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${ctx.label}: ${Number(ctx.raw).toFixed(2)} EGP`,
                        },
                    },
                },
            },
        });
    }

    function renderBudgetComparisonChart(budgetsData) {
        const canvas = document.getElementById("budgetComparisonChart");
        const emptyEl = document.getElementById("budgetChartEmpty");
        if (!canvas) return;

        if (!budgetsData || budgetsData.length === 0) {
            canvas.classList.add("d-none");
            if (emptyEl) emptyEl.classList.remove("d-none");
            return;
        }

        if (emptyEl) emptyEl.classList.add("d-none");
        canvas.classList.remove("d-none");

        const labels = budgetsData.map((b) => `${b.club_name} (${b.semester})`);
        new Chart(canvas, {
            type: "bar",
            data: {
                labels,
                datasets: [
                    {
                        label: "Approved Spent (EGP)",
                        data: budgetsData.map((b) => b.spent),
                        backgroundColor: "#dc3545",
                    },
                    {
                        label: "Pending Audit (EGP)",
                        data: budgetsData.map((b) => b.pending),
                        backgroundColor: "#ffc107",
                    },
                    {
                        label: "Remaining Balance (EGP)",
                        data: budgetsData.map((b) => b.remaining),
                        backgroundColor: "#198754",
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            callback: (val) => `${val} EGP`,
                        },
                    },
                },
                plugins: {
                    legend: { position: "bottom" },
                },
            },
        });
    }

    function renderStatusChart(statusBreakdown) {
        const canvas = document.getElementById("expenseStatusChart");
        const emptyEl = document.getElementById("statusChartEmpty");
        if (!canvas || !statusBreakdown) return;

        const labels = ["Approved", "Pending Audit", "Rejected"];
        const counts = labels.map((st) => (statusBreakdown[st] ? statusBreakdown[st].count : 0));
        const totalCount = counts.reduce((acc, n) => acc + n, 0);

        if (totalCount === 0) {
            canvas.classList.add("d-none");
            if (emptyEl) emptyEl.classList.remove("d-none");
            return;
        }

        if (emptyEl) emptyEl.classList.add("d-none");
        canvas.classList.remove("d-none");

        new Chart(canvas, {
            type: "pie",
            data: {
                labels,
                datasets: [
                    {
                        data: counts,
                        backgroundColor: ["#198754", "#ffc107", "#dc3545"],
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { position: "bottom" },
                },
            },
        });
    }

    fetch(endpoint)
        .then((res) => {
            if (!res.ok) throw new Error("Failed to load financial analytics");
            return res.json();
        })
        .then((data) => {
            renderCategoryChart(data.category_spending || []);
            renderBudgetComparisonChart(data.budgets || []);
            renderStatusChart(data.status_breakdown || null);
        })
        .catch(() => {
            // Silently keep server-rendered KPI cards visible if charts fail to fetch
        });
});