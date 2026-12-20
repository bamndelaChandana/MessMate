/* MessMate Admin Analytics Console — Real-Time Chart.js + Filters + Worker Monitor */

document.addEventListener("DOMContentLoaded", () => {
  const { getCsrfToken, showToast, escapeHtml, starsText } = window.MessMate;

  let initialData = null;
  try {
    initialData = JSON.parse(document.getElementById("initial-analytics")?.textContent || "null");
  } catch (_e) {
    initialData = null;
  }

  let liveEnabled = true;
  let pollHandle = null;
  let currentDays = 14;
  const charts = {};

  function chartTheme() {
    const isLight = document.documentElement.getAttribute("data-theme") === "light";
    return {
      grid: isLight ? "rgba(15, 23, 42, 0.08)" : "rgba(148, 163, 184, 0.12)",
      tick: isLight ? "#475569" : "#9aa7c7",
      tooltipBg: isLight ? "#0f172a" : "#0b1124",
    };
  }

  function buildCharts(data) {
    if (!window.Chart || !data) return;
    const t = chartTheme();
    Chart.defaults.font.family = '"Inter", -apple-system, sans-serif';
    Chart.defaults.color = t.tick;

    // 1. Meal-Wise Bar Chart
    const mealCtx = document.getElementById("chart-meal-bar");
    if (mealCtx) {
      charts.mealBar = new Chart(mealCtx, {
        type: "bar",
        data: {
          labels: data.charts.meal_bar.labels,
          datasets: [
            {
              label: "Avg Rating (★)",
              data: data.charts.meal_bar.ratings,
              backgroundColor: [
                "rgba(34, 211, 238, 0.82)",
                "rgba(124, 92, 252, 0.86)",
                "rgba(245, 158, 11, 0.86)",
              ],
              borderColor: ["#22d3ee", "#8b5cf6", "#fbbf24"],
              borderWidth: 1.5,
              borderRadius: 12,
              maxBarThickness: 58,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              backgroundColor: t.tooltipBg,
              padding: 12,
              cornerRadius: 10,
              callbacks: {
                afterLabel: (ctx) => `Reviews: ${data.charts.meal_bar.counts[ctx.dataIndex] || 0}`,
              },
            },
          },
          scales: {
            y: { min: 0, max: 5, grid: { color: t.grid }, ticks: { stepSize: 1 } },
            x: { grid: { display: false } },
          },
        },
      });
    }

    // 2. Daily & Weekly Trend Line Chart (Avg Rating + Volume bars)
    const trendCtx = document.getElementById("chart-trend-line");
    if (trendCtx) {
      charts.trendLine = new Chart(trendCtx, {
        type: "line",
        data: {
          labels: data.charts.trend_line.labels,
          datasets: [
            {
              label: "Avg Rating",
              data: data.charts.trend_line.avg_ratings,
              borderColor: "#8b5cf6",
              backgroundColor: "rgba(139, 92, 246, 0.16)",
              fill: true,
              tension: 0.36,
              spanGaps: true,
              pointRadius: 4,
              pointHoverRadius: 6,
              pointBackgroundColor: "#22d3ee",
              pointBorderColor: "#0b1124",
              pointBorderWidth: 2,
              yAxisID: "y",
            },
            {
              label: "Submissions",
              type: "bar",
              data: data.charts.trend_line.volumes,
              backgroundColor: "rgba(6, 182, 212, 0.22)",
              borderRadius: 6,
              maxBarThickness: 22,
              yAxisID: "y1",
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: "index", intersect: false },
          plugins: {
            legend: { position: "top", labels: { boxWidth: 10, usePointStyle: true } },
            tooltip: { backgroundColor: t.tooltipBg, padding: 12, cornerRadius: 10 },
          },
          scales: {
            y: {
              min: 1,
              max: 5,
              grid: { color: t.grid },
              title: { display: true, text: "Rating", font: { size: 11 } },
            },
            y1: {
              position: "right",
              beginAtZero: true,
              grid: { display: false },
              title: { display: true, text: "Count", font: { size: 11 } },
            },
            x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 8 } },
          },
        },
      });
    }

    // 3. Rating Distribution Doughnut Chart
    const distCtx = document.getElementById("chart-distribution");
    if (distCtx) {
      charts.distribution = new Chart(distCtx, {
        type: "doughnut",
        data: {
          labels: ["1 Star", "2 Stars", "3 Stars", "4 Stars", "5 Stars"],
          datasets: [
            {
              data: data.charts.rating_distribution,
              backgroundColor: ["#f43f5e", "#fb923c", "#f59e0b", "#22d3ee", "#10b981"],
              borderWidth: 0,
              hoverOffset: 8,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "66%",
          plugins: {
            legend: { position: "bottom", labels: { boxWidth: 10, usePointStyle: true, padding: 12 } },
            tooltip: { backgroundColor: t.tooltipBg, padding: 12, cornerRadius: 10 },
          },
        },
      });
    }

    // 4. Meal Comparison Grouped Line Chart (Breakfast vs Lunch vs Dinner)
    const compCtx = document.getElementById("chart-meal-comparison");
    if (compCtx) {
      charts.comparison = new Chart(compCtx, {
        type: "line",
        data: {
          labels: data.charts.meal_comparison.labels,
          datasets: [
            {
              label: "Breakfast",
              data: data.charts.meal_comparison.breakfast,
              borderColor: "#22d3ee",
              backgroundColor: "#22d3ee",
              tension: 0.34,
              spanGaps: true,
              borderWidth: 2.4,
              pointRadius: 3,
            },
            {
              label: "Lunch",
              data: data.charts.meal_comparison.lunch,
              borderColor: "#8b5cf6",
              backgroundColor: "#8b5cf6",
              tension: 0.34,
              spanGaps: true,
              borderWidth: 2.4,
              pointRadius: 3,
            },
            {
              label: "Dinner",
              data: data.charts.meal_comparison.dinner,
              borderColor: "#f59e0b",
              backgroundColor: "#f59e0b",
              tension: 0.34,
              spanGaps: true,
              borderWidth: 2.4,
              pointRadius: 3,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: "index", intersect: false },
          plugins: {
            legend: { position: "top", labels: { boxWidth: 10, usePointStyle: true } },
            tooltip: { backgroundColor: t.tooltipBg, padding: 12, cornerRadius: 10 },
          },
          scales: {
            y: { min: 1, max: 5, grid: { color: t.grid } },
            x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: 8 } },
          },
        },
      });
    }
  }

  function updateCharts(data) {
    if (!charts.mealBar) {
      buildCharts(data);
      return;
    }
    charts.mealBar.data.datasets[0].data = data.charts.meal_bar.ratings;
    charts.mealBar.options.plugins.tooltip.callbacks.afterLabel = (ctx) =>
      `Reviews: ${data.charts.meal_bar.counts[ctx.dataIndex] || 0}`;
    charts.mealBar.update();

    charts.trendLine.data.labels = data.charts.trend_line.labels;
    charts.trendLine.data.datasets[0].data = data.charts.trend_line.avg_ratings;
    charts.trendLine.data.datasets[1].data = data.charts.trend_line.volumes;
    charts.trendLine.update();

    charts.distribution.data.datasets[0].data = data.charts.rating_distribution;
    charts.distribution.update();

    charts.comparison.data.labels = data.charts.meal_comparison.labels;
    charts.comparison.data.datasets[0].data = data.charts.meal_comparison.breakfast;
    charts.comparison.data.datasets[1].data = data.charts.meal_comparison.lunch;
    charts.comparison.data.datasets[2].data = data.charts.meal_comparison.dinner;
    charts.comparison.update();
  }

  // Filter elements
  const dateFilter = document.getElementById("admin-date-filter");
  const mealFilter = document.getElementById("admin-meal-filter");
  const ratingFilter = document.getElementById("admin-rating-filter");
  const searchFilter = document.getElementById("admin-search-filter");
  const exportBtn = document.getElementById("export-csv-btn");
  const scopeLabel = document.getElementById("active-scope-label");

  function buildFilterParams() {
    const p = new URLSearchParams();
    if (dateFilter?.value) p.set("date", dateFilter.value);
    if (mealFilter?.value) p.set("meal", mealFilter.value);
    if (ratingFilter?.value) p.set("rating", ratingFilter.value);
    if (searchFilter?.value.trim()) p.set("search", searchFilter.value.trim());
    p.set("days", String(currentDays));
    return p;
  }

  function updateExportHref() {
    if (!exportBtn) return;
    exportBtn.href = `/api/admin/export-csv?${buildFilterParams().toString()}`;
  }

  function setText(id, val) {
    const el = document.getElementById(id);
    if (el) el.textContent = val;
  }

  function renderFeedbackTable(rows) {
    const body = document.getElementById("admin-feedback-body");
    if (!body) return;
    if (!rows || rows.length === 0) {
      body.innerHTML = `
        <tr><td colspan="6">
          <div class="empty-state">
            <div class="empty-icon"><i data-lucide="search-x"></i></div>
            <div style="font-weight:700;color:var(--text-primary);">No feedback entries for these filters</div>
            <div style="font-size:0.84rem;margin-top:4px;">Try switching to "All History" or clearing the meal/rating filters.</div>
          </div>
        </td></tr>
      `;
    } else {
      body.innerHTML = rows
        .map(
          (r) => `
          <tr>
            <td>
              <div style="font-weight:600;color:var(--text-primary);">${escapeHtml(r.student_name)}</div>
              <div class="text-muted" style="font-size:0.76rem;">${escapeHtml(r.roll_no)} • ${escapeHtml(r.hostel_block)}</div>
            </td>
            <td><span class="pill ${r.meal_type === "breakfast" ? "pill-cyan" : r.meal_type === "lunch" ? "pill-violet" : "pill-amber"}">${escapeHtml(r.meal_type.charAt(0).toUpperCase() + r.meal_type.slice(1))}</span></td>
            <td class="star-inline">${starsText(r.rating)} <span class="text-muted">${r.rating}/5</span></td>
            <td style="max-width:340px;">${r.comment ? escapeHtml(r.comment) : '<span class="text-muted">No comment</span>'}</td>
            <td style="white-space:nowrap;">${escapeHtml(r.feedback_date)}</td>
            <td class="text-muted" style="white-space:nowrap;font-size:0.78rem;">${escapeHtml((r.created_at || "").replace("T", " ").slice(11, 16))}</td>
          </tr>
        `
        )
        .join("");
    }
    if (window.lucide) window.lucide.createIcons();
  }

  function renderWorkerMetrics(worker) {
    if (!worker) return;
    setText("worker-state-text", worker.alive ? "Running" : "Stopped");
    const badge = document.getElementById("worker-state-pill");
    if (badge) {
      badge.className = `pill ${worker.alive ? "pill-emerald" : "pill-rose"}`;
      badge.innerHTML = `<span class="pulse-dot ${worker.alive ? "" : "paused"}"></span> ${worker.alive ? "Active Process" : "Stopped"}`;
    }
    setText("worker-pid", worker.worker_pid ? `PID ${worker.worker_pid}` : "—");
    setText("worker-queue-depth", String(worker.queue_depth ?? 0));
    setText("worker-processed", String(worker.processed_count ?? 0));
    setText("worker-latency", `${Number(worker.last_latency_ms ?? 0).toFixed(2)} ms`);
    setText("worker-parent-pid", `Parent PID ${worker.parent_pid || "—"}`);
    setText("worker-heartbeat", worker.last_heartbeat ? worker.last_heartbeat.replace("T", " ") : "Awaiting tick");
  }

  function renderTasksTable(tasks) {
    const body = document.getElementById("worker-tasks-body");
    if (!body) return;
    if (!tasks || tasks.length === 0) {
      body.innerHTML = `<tr><td colspan="6" class="text-muted" style="text-align:center;padding:24px;">No processed worker tasks recorded yet.</td></tr>`;
      return;
    }
    body.innerHTML = tasks
      .map(
        (t) => `
        <tr>
          <td><code style="font-size:0.78rem;color:var(--cyan-light);">${escapeHtml(t.task_id)}</code></td>
          <td><span class="pill pill-violet">${escapeHtml(t.task_type)}</span></td>
          <td>${t.meal_type ? escapeHtml(t.meal_type.charAt(0).toUpperCase() + t.meal_type.slice(1)) : "All Meals"}</td>
          <td>PID ${escapeHtml(t.worker_pid)}</td>
          <td>${Number(t.processing_ms).toFixed(2)} ms</td>
          <td class="text-muted" style="white-space:nowrap;font-size:0.78rem;">${escapeHtml((t.processed_at || "").replace("T", " ").slice(0, 19))}</td>
        </tr>
      `
      )
      .join("");
  }

  function renderNotifications(items, unreadCount) {
    const list = document.getElementById("admin-notif-list");
    const badgeDot = document.getElementById("notif-badge-dot");
    if (badgeDot) badgeDot.style.display = unreadCount > 0 ? "block" : "none";
    if (!list) return;
    if (!items || items.length === 0) {
      list.innerHTML = `<div class="empty-state"><div class="empty-icon"><i data-lucide="bell-off"></i></div>No notifications yet.</div>`;
      return;
    }
    list.innerHTML = items
      .map(
        (n) => `
        <div class="notif-item ${n.is_read ? "" : "unread"}">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
            <strong style="font-size:0.86rem;">${escapeHtml(n.title)}</strong>
            <span class="pill ${n.category === "danger" ? "pill-rose" : n.category === "warning" ? "pill-amber" : n.category === "success" ? "pill-emerald" : "pill-cyan"}" style="padding:2px 7px;font-size:0.68rem;">${escapeHtml(n.category)}</span>
          </div>
          <p style="margin:0;font-size:0.81rem;color:var(--text-secondary);">${escapeHtml(n.message)}</p>
          <div class="text-muted" style="font-size:0.72rem;margin-top:6px;">${escapeHtml((n.created_at || "").replace("T", " ").slice(0, 16))}</div>
        </div>
      `
      )
      .join("");
    if (window.lucide) window.lucide.createIcons();
  }

  function applyOverviewData(payload) {
    const a = payload.analytics;
    if (!a) return;

    // KPIs
    setText("kpi-total-students", String(a.kpis.total_students));
    setText("kpi-total-feedback", String(a.kpis.total_feedback));
    setText("kpi-overall-avg", Number(a.kpis.overall_avg_rating).toFixed(2));
    setText("kpi-today-avg", a.kpis.today_feedback_count > 0 ? Number(a.kpis.today_avg_rating).toFixed(2) : "—");
    setText("kpi-today-count", `${a.kpis.today_feedback_count} reviews today`);
    const deltaEl = document.getElementById("kpi-today-delta");
    if (deltaEl) {
      const d = Number(a.kpis.today_delta || 0);
      deltaEl.className = d > 0 ? "text-emerald" : d < 0 ? "text-rose" : "text-muted";
      deltaEl.textContent = d === 0 ? "Steady vs yesterday" : `${d > 0 ? "+" : ""}${d.toFixed(2)} vs yesterday`;
    }
    setText("dist-total-center", String(a.kpis.scope_feedback_count));
    setText("kpi-sentiment", `${a.kpis.sentiment_score >= 0 ? "+" : ""}${Number(a.kpis.sentiment_score).toFixed(2)}`);

    if (scopeLabel) {
      scopeLabel.textContent = a.selected_date
        ? `Cycle: ${a.selected_date}`
        : "All Historical Data";
    }

    // Meal insights cards
    ["breakfast", "lunch", "dinner"].forEach((m) => {
      const info = a.meal_breakdown[m];
      setText(`insight-${m}-avg`, info.count > 0 ? `${Number(info.avg_rating).toFixed(2)} ★` : "—");
      setText(`insight-${m}-count`, `${info.count} reviews`);
      const bar = document.getElementById(`insight-${m}-bar`);
      if (bar) bar.style.width = `${(info.avg_rating / 5) * 100}%`;
    });

    setText(
      "highest-meal-name",
      a.highest_meal ? `${a.highest_meal.meal_type.charAt(0).toUpperCase() + a.highest_meal.meal_type.slice(1)} (${Number(a.highest_meal.avg_rating).toFixed(2)}★)` : "No data yet"
    );
    setText(
      "lowest-meal-name",
      a.lowest_meal ? `${a.lowest_meal.meal_type.charAt(0).toUpperCase() + a.lowest_meal.meal_type.slice(1)} (${Number(a.lowest_meal.avg_rating).toFixed(2)}★)` : "No data yet"
    );

    updateCharts(a);
    renderFeedbackTable(payload.feedback);
    renderWorkerMetrics(payload.worker);
    renderNotifications(payload.notifications, payload.unread_count);
    setText("last-sync-time", new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }));
  }

  async function refreshOverview(silent = false) {
    updateExportHref();
    try {
      const res = await fetch(`/api/admin/overview?${buildFilterParams().toString()}`);
      if (!res.ok) return;
      const data = await res.json();
      applyOverviewData(data);
      if (!silent) showToast("Dashboard synced with live SQLite data.", "success", 2200);
    } catch (_err) {
      if (!silent) showToast("Unable to refresh dashboard right now.", "danger");
    }
  }

  async function refreshWorkerTab() {
    try {
      const res = await fetch("/api/admin/worker-status");
      if (!res.ok) return;
      const data = await res.json();
      renderWorkerMetrics(data.worker);
      renderTasksTable(data.tasks);
    } catch (_err) {
      // ignore
    }
  }

  // Filter listeners
  dateFilter?.addEventListener("change", () => refreshOverview(true));
  mealFilter?.addEventListener("change", () => refreshOverview(true));
  ratingFilter?.addEventListener("change", () => refreshOverview(true));

  let sTimer = null;
  searchFilter?.addEventListener("input", () => {
    clearTimeout(sTimer);
    sTimer = setTimeout(() => refreshOverview(true), 280);
  });

  document.getElementById("quick-today-btn")?.addEventListener("click", () => {
    if (dateFilter && initialData?.today_iso) {
      dateFilter.value = initialData.today_iso;
      refreshOverview(true);
    }
  });
  document.getElementById("quick-all-btn")?.addEventListener("click", () => {
    if (dateFilter) dateFilter.value = "";
    if (mealFilter) mealFilter.value = "";
    if (ratingFilter) ratingFilter.value = "";
    if (searchFilter) searchFilter.value = "";
    refreshOverview(true);
  });

  // Trend range buttons (7D / 14D / 30D)
  document.querySelectorAll("[data-trend-days]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-trend-days]").forEach((b) => b.classList.remove("active", "btn-primary"));
      btn.classList.add("active", "btn-primary");
      currentDays = Number(btn.getAttribute("data-trend-days"));
      refreshOverview(true);
    });
  });

  // Live auto-refresh toggle
  const liveBtn = document.getElementById("toggle-live-btn");
  const liveDot = document.getElementById("live-pulse-dot");
  const liveText = document.getElementById("live-status-text");

  function startPolling() {
    stopPolling();
    pollHandle = setInterval(() => {
      if (liveEnabled && !document.hidden) {
        refreshOverview(true);
        refreshWorkerTab();
      }
    }, 8000);
  }

  function stopPolling() {
    if (pollHandle) clearInterval(pollHandle);
    pollHandle = null;
  }

  liveBtn?.addEventListener("click", () => {
    liveEnabled = !liveEnabled;
    liveDot?.classList.toggle("paused", !liveEnabled);
    if (liveText) liveText.textContent = liveEnabled ? "Live" : "Paused";
    showToast(liveEnabled ? "Live updates resumed (8s interval)." : "Live auto-refresh paused.", "info", 2000);
  });

  document.getElementById("manual-refresh-btn")?.addEventListener("click", () => {
    refreshOverview(false);
    refreshWorkerTab();
  });

  // Trigger real multiprocessing recompute job
  document.getElementById("recompute-worker-btn")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    const orig = btn.innerHTML;
    btn.innerHTML = `<i data-lucide="loader-2"></i> Queuing...`;
    if (window.lucide) window.lucide.createIcons();

    try {
      const res = await fetch("/api/admin/worker/recompute", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": getCsrfToken(),
        },
        body: JSON.stringify({ date: dateFilter?.value || "" }),
      });
      const data = await res.json();
      if (res.ok) {
        showToast(data.message, "success");
        setTimeout(() => {
          refreshWorkerTab();
          refreshOverview(true);
        }, 700);
      } else {
        showToast(data.error || "Could not enqueue worker task.", "danger");
      }
    } finally {
      btn.disabled = false;
      btn.innerHTML = orig;
      if (window.lucide) window.lucide.createIcons();
    }
  });

  // Mark admin notifications as read
  document.getElementById("mark-admin-notifs-btn")?.addEventListener("click", async () => {
    const res = await fetch("/api/admin/notifications/read", {
      method: "POST",
      headers: { "X-CSRF-Token": getCsrfToken() },
    });
    if (res.ok) {
      document.querySelectorAll("#admin-notif-list .notif-item.unread").forEach((el) => el.classList.remove("unread"));
      const dot = document.getElementById("notif-badge-dot");
      if (dot) dot.style.display = "none";
      showToast("All notifications marked as read.", "info");
    }
  });

  // Redraw chart colors smoothly on dark/light toggle
  window.addEventListener("messmate:theme-changed", () => {
    const t = chartTheme();
    Chart.defaults.color = t.tick;
    Object.values(charts).forEach((ch) => {
      if (ch.options.scales?.y?.grid) ch.options.scales.y.grid.color = t.grid;
      if (ch.options.plugins?.tooltip) ch.options.plugins.tooltip.backgroundColor = t.tooltipBg;
      ch.update();
    });
  });

  window.addEventListener("messmate:tab-changed", (e) => {
    if (e.detail.tab === "worker") refreshWorkerTab();
    if (e.detail.tab === "analytics" || e.detail.tab === "overview") {
      Object.values(charts).forEach((ch) => ch.resize());
    }
  });

  // Initial render
  if (initialData) buildCharts(initialData);
  updateExportHref();
  startPolling();
});
