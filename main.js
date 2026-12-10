/**
 * CampusPulse — Client-Side Interactivity
 * Handles mobile nav, toast alerts, form validation, live event search/filter,
 * 1-click AJAX registration, and admin CRUD / participant modals.
 */

(function () {
    "use strict";

    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const csrfToken = csrfMeta ? csrfMeta.getAttribute("content") : "";

    function escapeHtml(value) {
        const div = document.createElement("div");
        div.textContent = value == null ? "" : String(value);
        return div.innerHTML;
    }

    // ------------------------------------------------------------------------
    // Toast & Flash Alert Helpers
    // ------------------------------------------------------------------------
    function showToast(message, type) {
        const container = document.getElementById("toast-container");
        if (!container) return;

        const toast = document.createElement("div");
        toast.className = `toast toast-${type || "info"}`;
        toast.setAttribute("role", "status");

        const textSpan = document.createElement("span");
        textSpan.textContent = message;

        const closeBtn = document.createElement("button");
        closeBtn.type = "button";
        closeBtn.className = "alert-close";
        closeBtn.setAttribute("aria-label", "Close notification");
        closeBtn.innerHTML = "&times;";
        closeBtn.addEventListener("click", function () {
            toast.remove();
        });

        toast.appendChild(textSpan);
        toast.appendChild(closeBtn);
        container.appendChild(toast);

        window.setTimeout(function () {
            if (toast.parentNode) toast.remove();
        }, 4500);
    }

    document.querySelectorAll("[data-dismissible]").forEach(function (alertEl) {
        const closeBtn = alertEl.querySelector(".alert-close");
        if (closeBtn) {
            closeBtn.addEventListener("click", function () {
                alertEl.remove();
            });
        }
        window.setTimeout(function () {
            if (alertEl.parentNode) alertEl.remove();
        }, 6500);
    });

    // ------------------------------------------------------------------------
    // Mobile Navbar Toggle
    // ------------------------------------------------------------------------
    const navToggle = document.querySelector("[data-nav-toggle]");
    const navMenu = document.querySelector("[data-nav-menu]");
    if (navToggle && navMenu) {
        navToggle.addEventListener("click", function () {
            const isOpen = navMenu.classList.toggle("is-open");
            navToggle.setAttribute("aria-expanded", String(isOpen));
        });
    }

    // ------------------------------------------------------------------------
    // Password Visibility Toggle
    // ------------------------------------------------------------------------
    document.querySelectorAll("[data-toggle-password]").forEach(function (btn) {
        btn.addEventListener("click", function () {
            const targetId = btn.getAttribute("data-toggle-password");
            const input = document.getElementById(targetId);
            if (!input) return;
            const show = input.type === "password";
            input.type = show ? "text" : "password";
            btn.textContent = show ? "Hide" : "Show";
        });
    });

    // ------------------------------------------------------------------------
    // Confirmation Prompts for Destructive/Cancel Forms
    // ------------------------------------------------------------------------
    document.addEventListener("submit", function (event) {
        const form = event.target;
        if (!(form instanceof HTMLFormElement)) return;
        const confirmMsg = form.getAttribute("data-confirm-message");
        if (confirmMsg && !form.classList.contains("js-cancel-form")) {
            if (!window.confirm(confirmMsg)) {
                event.preventDefault();
            }
        }
    });

    // ------------------------------------------------------------------------
    // Client-Side Form Validation
    // ------------------------------------------------------------------------
    function setFieldError(field, message) {
        if (!field.id) return;
        const errEl = document.querySelector(`[data-error-for="${field.id}"]`);
        if (message) {
            field.classList.add("is-invalid");
            if (errEl) errEl.textContent = message;
        } else {
            field.classList.remove("is-invalid");
            if (errEl) errEl.textContent = "";
        }
    }

    function validateField(field) {
        const value = field.value.trim();

        if (field.hasAttribute("required") && !value) {
            setFieldError(field, "This field is required.");
            return false;
        }

        if (value && field.type === "email") {
            const emailOk = /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value);
            if (!emailOk) {
                setFieldError(field, "Enter a valid email address.");
                return false;
            }
        }

        const minLen = field.getAttribute("minlength");
        if (value && minLen && value.length < parseInt(minLen, 10)) {
            setFieldError(field, `Must be at least ${minLen} characters.`);
            return false;
        }

        if (field.type === "number" && value) {
            const num = Number(value);
            const minVal = field.getAttribute("min");
            if (Number.isNaN(num) || (minVal !== null && num < Number(minVal))) {
                setFieldError(field, `Value must be at least ${minVal}.`);
                return false;
            }
        }

        const matchId = field.getAttribute("data-match");
        if (matchId) {
            const target = document.getElementById(matchId);
            if (target && field.value !== target.value) {
                setFieldError(field, "Passwords do not match.");
                return false;
            }
        }

        setFieldError(field, "");
        return true;
    }

    document.querySelectorAll("[data-validate-form]").forEach(function (form) {
        const fields = form.querySelectorAll("input, select, textarea");
        fields.forEach(function (field) {
            field.addEventListener("blur", function () {
                validateField(field);
            });
            field.addEventListener("input", function () {
                if (field.classList.contains("is-invalid")) {
                    validateField(field);
                }
            });
        });

        form.addEventListener("submit", function (event) {
            let valid = true;
            fields.forEach(function (field) {
                if (!validateField(field)) valid = false;
            });

            // Cross-field time check for Admin Event Form
            const startInput = form.querySelector("#evt-start");
            const endInput = form.querySelector("#evt-end");
            if (startInput && endInput && startInput.value && endInput.value) {
                if (endInput.value <= startInput.value) {
                    setFieldError(endInput, "End time must be after start time.");
                    valid = false;
                }
            }

            if (!valid) {
                event.preventDefault();
                showToast("Please fix the highlighted form errors.", "danger");
            }
        });
    });

    // ------------------------------------------------------------------------
    // Live Event Search & Filtering (Landing Page)
    // ------------------------------------------------------------------------
    const filterForm = document.getElementById("event-filter-form");
    const eventsGrid = document.getElementById("events-grid");

    if (filterForm && eventsGrid) {
        const searchInput = document.getElementById("search-input");
        const categorySelect = document.getElementById("category-filter");
        const dateFromInput = document.getElementById("date-from");
        const dateToInput = document.getElementById("date-to");
        const statusSelect = document.getElementById("status-filter");
        const resetBtn = document.getElementById("reset-filters-btn");
        const resultsSummary = document.getElementById("results-summary");
        const heroCount = document.getElementById("hero-event-count");
        const categoryPills = document.querySelectorAll("[data-category-pill]");
        let debounceTimer = null;

        function buildEventCardHtml(ev) {
            const desc =
                ev.description && ev.description.length > 135
                    ? `${ev.description.slice(0, 135)}…`
                    : ev.description || "";
            const catClass = escapeHtml((ev.category || "other").toLowerCase());
            const featuredBadge = ev.is_featured
                ? '<span class="badge badge-featured">Featured</span>'
                : "";
            const userBadge =
                ev.user_reg_status === "confirmed" || ev.user_reg_status === "waitlisted"
                    ? `<span class="badge badge-status-${escapeHtml(ev.user_reg_status)}">${escapeHtml(
                          ev.user_reg_status.charAt(0).toUpperCase() + ev.user_reg_status.slice(1)
                      )}</span>`
                    : "";
            const seatStatusClass = ev.is_full ? "text-warning" : "text-success";
            const seatStatusText = ev.is_full ? "Waitlist open" : `${ev.seats_left} left`;
            const ctaText =
                ev.user_reg_status === "confirmed" || ev.user_reg_status === "waitlisted"
                    ? "View Registration"
                    : "View Details & Register";

            return `
                <article class="event-card">
                    <div class="event-card-top">
                        <div class="badge-row">
                            <span class="badge badge-category badge-${catClass}">${escapeHtml(ev.category)}</span>
                            ${featuredBadge}
                            ${userBadge}
                        </div>
                        <h3 class="event-card-title">
                            <a href="/events/${Number(ev.id)}">${escapeHtml(ev.title)}</a>
                        </h3>
                        <p class="event-card-desc">${escapeHtml(desc)}</p>
                    </div>

                    <div class="event-card-meta">
                        <div class="meta-item">
                            <span class="meta-label">Date</span>
                            <span>${escapeHtml(ev.event_date_display)} &bull; ${escapeHtml(ev.start_time_display)}</span>
                        </div>
                        <div class="meta-item">
                            <span class="meta-label">Venue</span>
                            <span>${escapeHtml(ev.venue)}</span>
                        </div>
                        <div class="meta-item">
                            <span class="meta-label">Host</span>
                            <span>${escapeHtml(ev.organizer)}</span>
                        </div>
                    </div>

                    <div class="event-card-footer">
                        <div class="capacity-wrap">
                            <div class="capacity-text">
                                <span>${Number(ev.confirmed_count)}/${Number(ev.max_capacity)} registered</span>
                                <span class="${seatStatusClass}">${escapeHtml(seatStatusText)}</span>
                            </div>
                            <div class="progress-bar">
                                <div class="progress-fill" style="width: ${Number(ev.occupancy_pct)}%"></div>
                            </div>
                        </div>
                        <a href="/events/${Number(ev.id)}" class="btn btn-primary btn-block">${ctaText}</a>
                    </div>
                </article>
            `;
        }

        function syncCategoryPills(activeCat) {
            categoryPills.forEach(function (pill) {
                const pillCat = pill.getAttribute("data-category-pill") || "";
                pill.classList.toggle("is-active", pillCat === activeCat);
            });
        }

        async function fetchAndRenderEvents() {
            const params = new URLSearchParams(new FormData(filterForm));
            const queryString = params.toString();

            try {
                const response = await fetch(`/api/events?${queryString}`, {
                    headers: { Accept: "application/json" },
                });
                const payload = await response.json();
                if (!response.ok || !payload.ok) {
                    throw new Error(payload.error || "Unable to load events.");
                }

                const list = payload.events || [];
                if (resultsSummary) {
                    resultsSummary.innerHTML = `Showing <strong>${list.length}</strong> event${list.length === 1 ? "" : "s"}`;
                }
                if (heroCount) {
                    heroCount.textContent = String(list.length);
                }

                if (list.length === 0) {
                    eventsGrid.innerHTML = `
                        <div class="empty-state">
                            <h3>No matching events found</h3>
                            <p>Try clearing your search filters or selecting another category.</p>
                            <button type="button" class="btn btn-outline" id="inline-clear-filters">Show All Events</button>
                        </div>
                    `;
                    const inlineClear = document.getElementById("inline-clear-filters");
                    if (inlineClear && resetBtn) {
                        inlineClear.addEventListener("click", function () {
                            resetBtn.click();
                        });
                    }
                } else {
                    eventsGrid.innerHTML = list.map(buildEventCardHtml).join("");
                }

                const newUrl = queryString ? `/?${queryString}` : "/";
                window.history.replaceState({}, "", newUrl);
            } catch (err) {
                showToast(err.message || "Error filtering events.", "danger");
            }
        }

        filterForm.addEventListener("submit", function (event) {
            event.preventDefault();
            fetchAndRenderEvents();
        });

        if (searchInput) {
            searchInput.addEventListener("input", function () {
                window.clearTimeout(debounceTimer);
                debounceTimer = window.setTimeout(fetchAndRenderEvents, 260);
            });
        }

        [categorySelect, dateFromInput, dateToInput, statusSelect].forEach(function (el) {
            if (!el) return;
            el.addEventListener("change", function () {
                if (el === categorySelect) syncCategoryPills(categorySelect.value);
                fetchAndRenderEvents();
            });
        });

        categoryPills.forEach(function (pill) {
            pill.addEventListener("click", function () {
                const selected = pill.getAttribute("data-category-pill") || "";
                if (categorySelect) categorySelect.value = selected;
                syncCategoryPills(selected);
                fetchAndRenderEvents();
            });
        });

        if (resetBtn) {
            resetBtn.addEventListener("click", function () {
                filterForm.reset();
                if (categorySelect) categorySelect.value = "";
                if (statusSelect) statusSelect.value = "active";
                syncCategoryPills("");
                fetchAndRenderEvents();
            });
        }
    }

    // ------------------------------------------------------------------------
    // One-Click AJAX Registration & Cancellation (Event Detail Page)
    // ------------------------------------------------------------------------
    const regCard = document.getElementById("registration-card");
    if (regCard) {
        const regForm = document.getElementById("one-click-register-form");
        if (regForm) {
            regForm.addEventListener("submit", async function (event) {
                event.preventDefault();
                const submitBtn = regForm.querySelector('button[type="submit"]');
                if (submitBtn) submitBtn.disabled = true;

                try {
                    const formData = new FormData(regForm);
                    const response = await fetch(regForm.action, {
                        method: "POST",
                        headers: {
                            "X-Requested-With": "XMLHttpRequest",
                            "X-CSRF-Token": csrfToken,
                            Accept: "application/json",
                        },
                        body: formData,
                    });
                    const payload = await response.json();
                    if (!response.ok || !payload.ok) {
                        if (payload.redirect) {
                            window.location.href = payload.redirect;
                            return;
                        }
                        throw new Error(payload.error || "Registration failed.");
                    }

                    showToast(payload.message, payload.status === "confirmed" ? "success" : "warning");
                    window.setTimeout(function () {
                        window.location.reload();
                    }, 900);
                } catch (err) {
                    showToast(err.message || "Could not complete registration.", "danger");
                    if (submitBtn) submitBtn.disabled = false;
                }
            });
        }

        const cancelForm = regCard.querySelector(".js-cancel-form");
        if (cancelForm) {
            cancelForm.addEventListener("submit", async function (event) {
                event.preventDefault();
                const confirmMsg = cancelForm.getAttribute("data-confirm-message");
                if (confirmMsg && !window.confirm(confirmMsg)) return;

                try {
                    const response = await fetch(cancelForm.action, {
                        method: "POST",
                        headers: {
                            "X-Requested-With": "XMLHttpRequest",
                            "X-CSRF-Token": csrfToken,
                            Accept: "application/json",
                        },
                        body: new FormData(cancelForm),
                    });
                    const payload = await response.json();
                    if (!response.ok || !payload.ok) {
                        throw new Error(payload.error || "Cancellation failed.");
                    }
                    showToast(payload.message, "info");
                    window.setTimeout(function () {
                        window.location.reload();
                    }, 800);
                } catch (err) {
                    showToast(err.message || "Could not cancel registration.", "danger");
                }
            });
        }
    }

    // ------------------------------------------------------------------------
    // Modal Helpers & Admin Dashboard Controls
    // ------------------------------------------------------------------------
    function openModal(modalId) {
        const modal = document.getElementById(modalId);
        if (!modal) return;
        modal.classList.add("is-open");
        modal.setAttribute("aria-hidden", "false");
    }

    function closeModal(modalId) {
        const modal = document.getElementById(modalId);
        if (!modal) return;
        modal.classList.remove("is-open");
        modal.setAttribute("aria-hidden", "true");
    }

    document.querySelectorAll("[data-close-modal]").forEach(function (btn) {
        btn.addEventListener("click", function () {
            closeModal(btn.getAttribute("data-close-modal"));
        });
    });

    document.querySelectorAll(".modal-backdrop").forEach(function (backdrop) {
        backdrop.addEventListener("click", function (event) {
            if (event.target === backdrop) {
                closeModal(backdrop.id);
            }
        });
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            document.querySelectorAll(".modal-backdrop.is-open").forEach(function (modal) {
                closeModal(modal.id);
            });
        }
    });

    // Admin Table Live Search
    const adminTableSearch = document.getElementById("admin-table-search");
    const adminTable = document.getElementById("admin-events-table");
    if (adminTableSearch && adminTable) {
        adminTableSearch.addEventListener("input", function () {
            const term = adminTableSearch.value.trim().toLowerCase();
            adminTable.querySelectorAll("tbody tr[data-search-text]").forEach(function (row) {
                const hay = row.getAttribute("data-search-text") || "";
                row.style.display = hay.includes(term) ? "" : "none";
            });
        });
    }

    // Admin Create / Edit Event Modal
    const openCreateBtn = document.getElementById("open-create-event-btn");
    const eventForm = document.getElementById("event-form");
    const eventModalTitle = document.getElementById("event-modal-title");
    const eventModalSubmit = document.getElementById("event-modal-submit");

    if (openCreateBtn && eventForm) {
        openCreateBtn.addEventListener("click", function () {
            eventForm.reset();
            eventForm.action = "/admin/events/create";
            eventForm.querySelectorAll(".is-invalid").forEach(function (el) {
                el.classList.remove("is-invalid");
            });
            eventForm.querySelectorAll(".field-error").forEach(function (el) {
                el.textContent = "";
            });
            if (eventModalTitle) eventModalTitle.textContent = "Create New Event";
            if (eventModalSubmit) eventModalSubmit.textContent = "Create Event";
            openModal("event-modal");
        });
    }

    document.querySelectorAll(".js-edit-event").forEach(function (btn) {
        btn.addEventListener("click", async function () {
            const eventId = btn.getAttribute("data-event-id");
            if (!eventId || !eventForm) return;

            try {
                const response = await fetch(`/admin/events/${eventId}/json`, {
                    headers: { Accept: "application/json" },
                });
                const payload = await response.json();
                if (!response.ok || !payload.ok) {
                    throw new Error(payload.error || "Unable to fetch event details.");
                }

                const ev = payload.event;
                eventForm.action = `/admin/events/${eventId}/edit`;
                document.getElementById("evt-title").value = ev.title || "";
                document.getElementById("evt-category").value = ev.category || "Technical";
                document.getElementById("evt-status").value = ev.status || "upcoming";
                document.getElementById("evt-date").value = ev.event_date || "";
                document.getElementById("evt-capacity").value = ev.max_capacity || 100;
                document.getElementById("evt-start").value = ev.start_time || "";
                document.getElementById("evt-end").value = ev.end_time || "";
                document.getElementById("evt-venue").value = ev.venue || "";
                document.getElementById("evt-organizer").value = ev.organizer || "";
                document.getElementById("evt-deadline").value = ev.registration_deadline || "";
                document.getElementById("evt-featured").checked = Boolean(ev.is_featured);
                document.getElementById("evt-description").value = ev.description || "";

                if (eventModalTitle) eventModalTitle.textContent = `Edit Event: ${ev.title}`;
                if (eventModalSubmit) eventModalSubmit.textContent = "Save Changes";
                openModal("event-modal");
            } catch (err) {
                showToast(err.message || "Failed to load event.", "danger");
            }
        });
    });

    // Admin Delete Event Modal
    const deleteForm = document.getElementById("delete-event-form");
    const deleteNameEl = document.getElementById("delete-event-name");
    document.querySelectorAll(".js-delete-event").forEach(function (btn) {
        btn.addEventListener("click", function () {
            const eventId = btn.getAttribute("data-event-id");
            const title = btn.getAttribute("data-event-title");
            if (!deleteForm || !eventId) return;
            deleteForm.action = `/admin/events/${eventId}/delete`;
            if (deleteNameEl) deleteNameEl.textContent = title || "this event";
            openModal("delete-modal");
        });
    });

    // Admin View & Manage Participants Modal
    const participantsBody = document.getElementById("participants-modal-body");
    const participantsTitle = document.getElementById("participants-modal-title");
    const participantsSubtitle = document.getElementById("participants-modal-subtitle");
    const participantsExportLink = document.getElementById("participants-export-link");

    async function loadParticipants(eventId) {
        if (!participantsBody) return;
        participantsBody.innerHTML = '<p class="muted">Loading participant roster...</p>';
        openModal("participants-modal");

        try {
            const response = await fetch(`/admin/events/${eventId}/participants`, {
                headers: { Accept: "application/json" },
            });
            const payload = await response.json();
            if (!response.ok || !payload.ok) {
                throw new Error(payload.error || "Unable to load participants.");
            }

            const ev = payload.event;
            const list = payload.participants || [];
            if (participantsTitle) participantsTitle.textContent = `Participants — ${ev.title}`;
            if (participantsSubtitle) {
                participantsSubtitle.textContent = `${list.length} total record(s) • Venue: ${ev.venue} • Capacity: ${ev.max_capacity}`;
            }
            if (participantsExportLink) {
                participantsExportLink.href = `/admin/events/${ev.id}/export`;
            }

            if (list.length === 0) {
                participantsBody.innerHTML = '<p class="muted">No students have registered for this event yet.</p>';
                return;
            }

            const rowsHtml = list
                .map(function (p) {
                    return `
                        <tr>
                            <td><code>${escapeHtml(p.student_id)}</code></td>
                            <td>
                                <strong>${escapeHtml(p.full_name)}</strong><br>
                                <small class="muted">${escapeHtml(p.email)}</small>
                            </td>
                            <td>
                                ${escapeHtml(p.department)}<br>
                                <small class="muted">${escapeHtml(p.year_of_study)}</small>
                            </td>
                            <td>${escapeHtml(p.phone)}</td>
                            <td>${escapeHtml(p.notes || "—")}</td>
                            <td>
                                <select
                                    class="js-reg-status-select"
                                    data-reg-id="${Number(p.reg_id)}"
                                    aria-label="Status for ${escapeHtml(p.full_name)}"
                                >
                                    <option value="confirmed" ${p.status === "confirmed" ? "selected" : ""}>Confirmed</option>
                                    <option value="waitlisted" ${p.status === "waitlisted" ? "selected" : ""}>Waitlisted</option>
                                    <option value="cancelled" ${p.status === "cancelled" ? "selected" : ""}>Cancelled</option>
                                </select>
                            </td>
                            <td><small class="muted">${escapeHtml(p.registered_at)}</small></td>
                        </tr>
                    `;
                })
                .join("");

            participantsBody.innerHTML = `
                <div class="table-responsive">
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th>Student ID</th>
                                <th>Student</th>
                                <th>Department</th>
                                <th>Phone</th>
                                <th>Notes</th>
                                <th>Status</th>
                                <th>Registered</th>
                            </tr>
                        </thead>
                        <tbody>${rowsHtml}</tbody>
                    </table>
                </div>
            `;

            participantsBody.querySelectorAll(".js-reg-status-select").forEach(function (selectEl) {
                let prevVal = selectEl.value;
                selectEl.addEventListener("change", async function () {
                    const regId = selectEl.getAttribute("data-reg-id");
                    const newStatus = selectEl.value;
                    try {
                        const res = await fetch(`/admin/registrations/${regId}/status`, {
                            method: "POST",
                            headers: {
                                "Content-Type": "application/json",
                                "X-Requested-With": "XMLHttpRequest",
                                "X-CSRF-Token": csrfToken,
                                Accept: "application/json",
                            },
                            body: JSON.stringify({ status: newStatus }),
                        });
                        const data = await res.json();
                        if (!res.ok || !data.ok) {
                            throw new Error(data.error || "Unable to update status.");
                        }
                        prevVal = newStatus;
                        showToast(data.message || "Status updated.", "success");
                    } catch (err) {
                        selectEl.value = prevVal;
                        showToast(err.message || "Failed to update status.", "danger");
                    }
                });
            });
        } catch (err) {
            participantsBody.innerHTML = `<p class="text-danger">${escapeHtml(err.message)}</p>`;
        }
    }

    document.querySelectorAll(".js-view-participants").forEach(function (btn) {
        btn.addEventListener("click", function () {
            const eventId = btn.getAttribute("data-event-id");
            if (eventId) loadParticipants(eventId);
        });
    });
})();
