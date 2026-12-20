/* MessMate Student Dashboard Interactions */

document.addEventListener("DOMContentLoaded", () => {
  const { getCsrfToken, showToast, escapeHtml, burstConfetti, starsText } = window.MessMate;
  const ratingCaptions = {
    1: "Poor — needs immediate improvement",
    2: "Below average — could be better",
    3: "Decent — met basic expectations",
    4: "Great — really enjoyed this meal!",
    5: "Delicious — chef's kiss!",
  };

  // Interactive star pickers & feedback submission per meal card
  document.querySelectorAll("[data-meal-form]").forEach((form) => {
    const mealType = form.getAttribute("data-meal-form");
    const starBtns = form.querySelectorAll(".star-btn");
    const caption = form.querySelector(".star-caption");
    const ratingInput = form.querySelector('input[name="rating"]');
    const textarea = form.querySelector('textarea[name="comment"]');
    const counter = form.querySelector(".char-count");
    const submitBtn = form.querySelector('button[type="submit"]');

    let selectedRating = 0;

    const paintStars = (val) => {
      starBtns.forEach((btn) => {
        const s = Number(btn.getAttribute("data-star"));
        btn.classList.toggle("lit", s <= val);
      });
      if (caption) {
        caption.textContent = val ? ratingCaptions[val] : "Tap a star to rate this meal";
      }
    };

    starBtns.forEach((btn) => {
      const starVal = Number(btn.getAttribute("data-star"));
      btn.addEventListener("mouseenter", () => paintStars(starVal));
      btn.addEventListener("click", () => {
        selectedRating = starVal;
        ratingInput.value = String(starVal);
        paintStars(starVal);
      });
    });

    form.querySelector(".star-picker")?.addEventListener("mouseleave", () => {
      paintStars(selectedRating);
    });

    // Quick mood tags append seamlessly to textarea
    form.querySelectorAll(".quick-tag").forEach((tag) => {
      tag.addEventListener("click", () => {
        const word = tag.getAttribute("data-tag");
        tag.classList.toggle("selected");
        let current = textarea.value.trim();
        if (tag.classList.contains("selected")) {
          if (!current.toLowerCase().includes(word.toLowerCase())) {
            textarea.value = current ? `${current}, ${word}` : word;
          }
        }
        textarea.dispatchEvent(new Event("input"));
      });
    });

    textarea?.addEventListener("input", () => {
      const len = textarea.value.length;
      if (counter) counter.textContent = `${len} / 500`;
    });

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!selectedRating) {
        showToast("Please select a star rating from 1 to 5 first.", "warning");
        return;
      }

      const origHtml = submitBtn.innerHTML;
      submitBtn.disabled = true;
      submitBtn.innerHTML = `<i data-lucide="loader-2"></i> Submitting...`;
      if (window.lucide) window.lucide.createIcons();

      try {
        const res = await fetch("/api/student/feedback", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRF-Token": getCsrfToken(),
          },
          body: JSON.stringify({
            meal_type: mealType,
            rating: selectedRating,
            comment: textarea.value.trim(),
            feedback_date: form.getAttribute("data-feedback-date"),
          }),
        });
        const data = await res.json();
        if (!res.ok) {
          showToast(data.error || "Could not submit feedback.", "danger");
          submitBtn.disabled = false;
          submitBtn.innerHTML = origHtml;
          if (window.lucide) window.lucide.createIcons();
          return;
        }

        // Success burst & smooth DOM replacement
        burstConfetti(submitBtn);
        showToast(data.message, "success");

        const cardBody = form.closest(".meal-card-body");
        const submittedBlock = document.createElement("div");
        submittedBlock.className = "submitted-state";
        submittedBlock.innerHTML = `
          <div class="check-pop"><i data-lucide="check" style="width:22px;height:22px;"></i></div>
          <div style="font-weight:700;font-size:1rem;margin-bottom:4px;">Feedback Submitted!</div>
          <div class="star-inline" style="font-size:1.1rem;margin-bottom:6px;">${starsText(data.feedback.rating)} <span class="text-muted" style="font-weight:500;font-size:0.82rem;">(${data.feedback.rating}/5)</span></div>
          <p style="font-size:0.85rem;color:var(--text-secondary);margin:0 0 10px;">
            ${data.feedback.comment ? `"${escapeHtml(data.feedback.comment)}"` : "No written comment added."}
          </p>
          <div style="display:flex;align-items:center;justify-content:space-between;font-size:0.76rem;color:var(--text-muted);padding-top:10px;border-top:1px solid rgba(16,185,129,0.2);">
            <span>Recorded just now</span>
            <span class="pill pill-emerald" style="padding:2px 8px;font-size:0.7rem;">Queued #${escapeHtml((data.worker_task_id || "sync").slice(-6))}</span>
          </div>
        `;
        form.replaceWith(submittedBlock);

        // Update meal live average badge on media card
        const avgBadge = document.querySelector(`[data-meal-avg="${mealType}"]`);
        if (avgBadge) avgBadge.textContent = `${Number(data.meal_today_avg).toFixed(1)} ★`;
        const cntBadge = document.querySelector(`[data-meal-count="${mealType}"]`);
        if (cntBadge) cntBadge.textContent = `${data.meal_today_count} today`;

        // Update KPI counters
        const scoreEl = document.getElementById("kpi-mess-score");
        if (scoreEl) scoreEl.textContent = `${Number(data.mess_score).toFixed(2)}`;
        const todayProgEl = document.getElementById("kpi-today-progress");
        if (todayProgEl) todayProgEl.textContent = `${data.today_submitted_count} / 3`;
        const todayBar = document.getElementById("today-progress-bar");
        if (todayBar) todayBar.style.width = `${(data.today_submitted_count / 3) * 100}%`;
        const totalEl = document.getElementById("kpi-total-submitted");
        if (totalEl) totalEl.textContent = `${data.student_stats.total_submitted}`;
        const streakEl = document.getElementById("kpi-streak");
        if (streakEl) streakEl.textContent = `${data.student_stats.streak_days}d`;

        // Update overall meal averages row
        ["breakfast", "lunch", "dinner"].forEach((m) => {
          const el = document.querySelector(`[data-overall-avg="${m}"]`);
          if (el && data.overall_meals[m]) {
            el.textContent = `${Number(data.overall_meals[m].avg_rating).toFixed(2)}`;
          }
        });

        // Update media pill to Rated
        const mediaStatus = cardBody?.closest(".meal-card")?.querySelector("[data-meal-status-pill]");
        if (mediaStatus) {
          mediaStatus.className = "pill pill-emerald";
          mediaStatus.innerHTML = `<i data-lucide="check-circle-2" style="width:12px;height:12px;"></i> Rated`;
        }

        if (window.lucide) window.lucide.createIcons();
        refreshHistory();
      } catch (_err) {
        showToast("Network error while submitting feedback. Please retry.", "danger");
        submitBtn.disabled = false;
        submitBtn.innerHTML = origHtml;
        if (window.lucide) window.lucide.createIcons();
      }
    });
  });

  // History search & filter
  const histSearch = document.getElementById("history-search");
  const histMeal = document.getElementById("history-meal-filter");
  const histBody = document.getElementById("history-table-body");

  async function refreshHistory() {
    if (!histBody) return;
    const params = new URLSearchParams();
    if (histMeal?.value) params.set("meal", histMeal.value);
    if (histSearch?.value.trim()) params.set("search", histSearch.value.trim());

    try {
      const res = await fetch(`/api/student/history?${params.toString()}`);
      const data = await res.json();
      if (!data.items || data.items.length === 0) {
        histBody.innerHTML = `
          <tr><td colspan="5">
            <div class="empty-state" style="padding:28px;">
              <div class="empty-icon"><i data-lucide="inbox"></i></div>
              <div style="font-weight:600;color:var(--text-primary);">No matching feedback found</div>
              <div style="font-size:0.84rem;margin-top:4px;">Submit a meal rating or clear your search filters.</div>
            </div>
          </td></tr>
        `;
      } else {
        histBody.innerHTML = data.items
          .map(
            (r) => `
            <tr>
              <td><strong style="color:var(--text-primary);">${escapeHtml(r.feedback_date)}</strong></td>
              <td><span class="pill ${r.meal_type === "breakfast" ? "pill-cyan" : r.meal_type === "lunch" ? "pill-violet" : "pill-amber"}">${escapeHtml(r.meal_type.charAt(0).toUpperCase() + r.meal_type.slice(1))}</span></td>
              <td class="star-inline">${starsText(r.rating)} <span class="text-muted">(${r.rating}/5)</span></td>
              <td style="max-width:340px;">${r.comment ? escapeHtml(r.comment) : '<span class="text-muted">No comment</span>'}</td>
              <td class="text-muted" style="white-space:nowrap;">${escapeHtml((r.created_at || "").replace("T", " ").slice(0, 16))}</td>
            </tr>
          `
          )
          .join("");
      }
      if (window.lucide) window.lucide.createIcons();
    } catch (_err) {
      // ignore
    }
  }

  let searchTimer = null;
  histSearch?.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(refreshHistory, 260);
  });
  histMeal?.addEventListener("change", refreshHistory);

  // Profile update form
  document.getElementById("profile-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    const payload = {
      hostel_block: form.hostel_block.value,
      room_no: form.room_no.value.trim(),
      meal_plan: form.meal_plan.value,
    };
    const res = await fetch("/api/student/profile", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": getCsrfToken() },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (res.ok) {
      showToast(data.message, "success");
      const meta = document.getElementById("sidebar-student-meta");
      if (meta && data.student) {
        meta.textContent = `${data.student.hostel_block} • Room ${data.student.room_no}`;
      }
    } else {
      showToast(data.error || "Update failed.", "danger");
    }
  });

  // Password change form
  document.getElementById("password-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    const res = await fetch("/api/student/password", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": getCsrfToken() },
      body: JSON.stringify({
        current_password: form.current_password.value,
        new_password: form.new_password.value,
      }),
    });
    const data = await res.json();
    if (res.ok) {
      showToast(data.message, "success");
      form.reset();
    } else {
      showToast(data.error || "Could not update password.", "danger");
    }
  });

  // Mark student notifications as read
  document.getElementById("mark-notifs-read-btn")?.addEventListener("click", async () => {
    const res = await fetch("/api/student/notifications/read", {
      method: "POST",
      headers: { "X-CSRF-Token": getCsrfToken() },
    });
    if (res.ok) {
      document.querySelectorAll(".notif-item.unread").forEach((el) => el.classList.remove("unread"));
      document.getElementById("notif-badge-dot")?.remove();
      showToast("All notifications marked as read.", "info");
    }
  });
});
