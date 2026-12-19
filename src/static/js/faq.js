document.addEventListener("DOMContentLoaded", () => {
    const searchInput = document.getElementById("faqSearchInput");
    const clearBtn = document.getElementById("faqClearBtn");
    const categoryButtons = Array.from(document.querySelectorAll("#faqCategoryPills button"));
    const items = Array.from(document.querySelectorAll(".faq-item"));
    const noResultsEl = document.getElementById("faqNoResults");

    if (!searchInput || items.length === 0) return;

    let selectedCategory = "All";

    const setExpanded = (itemEl, expanded) => {
        const collapseEl = itemEl.querySelector(".accordion-collapse");
        const triggerBtn = itemEl.querySelector(".accordion-button");
        if (!collapseEl || !triggerBtn) return;

        if (typeof bootstrap !== "undefined" && bootstrap.Collapse) {
            const instance = bootstrap.Collapse.getOrCreateInstance(collapseEl, { toggle: false });
            if (expanded) {
                instance.show();
            } else {
                instance.hide();
            }
        } else {
            collapseEl.classList.toggle("show", expanded);
            triggerBtn.classList.toggle("collapsed", !expanded);
            triggerBtn.setAttribute("aria-expanded", expanded ? "true" : "false");
        }
    };

    const applyFilters = () => {
        const rawQuery = searchInput.value.trim().toLowerCase();
        const tokens = rawQuery.split(/\s+/).filter(Boolean);
        let visibleCount = 0;

        items.forEach((item) => {
            const itemCategory = item.dataset.category || "";
            const haystack = item.dataset.search || "";
            const matchesCategory = selectedCategory === "All" || itemCategory === selectedCategory;
            const matchesQuery = tokens.length === 0 || tokens.every((tok) => haystack.includes(tok));
            const shouldShow = matchesCategory && matchesQuery;

            item.classList.toggle("d-none", !shouldShow);
            if (shouldShow) {
                visibleCount += 1;
                if (tokens.length > 0) {
                    setExpanded(item, true);
                } else {
                    setExpanded(item, false);
                }
            }
        });

        if (noResultsEl) {
            noResultsEl.classList.toggle("d-none", visibleCount > 0);
        }
    };

    searchInput.addEventListener("input", applyFilters);

    if (clearBtn) {
        clearBtn.addEventListener("click", () => {
            searchInput.value = "";
            selectedCategory = "All";
            categoryButtons.forEach((btn) => {
                const isAll = btn.dataset.category === "All";
                btn.classList.toggle("btn-dark", isAll);
                btn.classList.toggle("active", isAll);
                btn.classList.toggle("btn-outline-dark", !isAll);
            });
            applyFilters();
            searchInput.focus();
        });
    }

    categoryButtons.forEach((btn) => {
        btn.addEventListener("click", () => {
            selectedCategory = btn.dataset.category || "All";
            categoryButtons.forEach((b) => {
                const active = b === btn;
                b.classList.toggle("btn-dark", active);
                b.classList.toggle("active", active);
                b.classList.toggle("btn-outline-dark", !active);
            });
            applyFilters();
        });
    });

    if (searchInput.value.trim().length > 0) {
        applyFilters();
    }
});