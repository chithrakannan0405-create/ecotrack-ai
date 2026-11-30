/**
 * EcoTrack AI Frontend Controller.
 * Connects Dashboard, Waste Reporting, AI Classification/Manual Review,
 * Smart Priority Engine, Collection Management, and Admin Dashboard to Flask APIs.
 */
(() => {
  const CATEGORIES = ["Plastic", "Paper", "Metal", "Glass", "Organic", "Cardboard"];
  const OVERFLOW_DEFAULTS = { low: 25, medium: 50, high: 75, critical: 95 };

  const state = {
    user: null,
    currentView: "dashboard",
    staffMembers: [],
    map: null,
    mapMarkers: [],
    notificationsRead: false,
  };

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showToast(message, isError = false) {
    const toast = document.getElementById("global-toast");
    toast.textContent = message;
    toast.classList.remove("hidden", "error");
    if (isError) toast.classList.add("error");
    clearTimeout(toast._timer);
    toast._timer = setTimeout(() => toast.classList.add("hidden"), 3800);
  }

  function priorityBadge(level, score) {
    const safeLevel = escapeHtml(level || "low");
    const num = Number(score || 0).toFixed(1);
    return `<span class="badge badge-${safeLevel}">${safeLevel} (${num})</span>`;
  }

  function statusBadge(status) {
    const safe = escapeHtml(status || "pending");
    return `<span class="badge badge-${safe}">${safe.replace("_", " ")}</span>`;
  }

  function showAuthAlert(msg, type = "error") {
    const box = document.getElementById("auth-alert");
    box.textContent = msg;
    box.className = `alert ${type}`;
    box.classList.remove("hidden");
  }

  function clearAuthAlert() {
    document.getElementById("auth-alert").classList.add("hidden");
  }

  function setAuthSubmitting(form, submitting, label) {
    const button = form.querySelector('button[type="submit"]');
    if (!button) return;
    button.disabled = submitting;
    button.setAttribute("aria-busy", String(submitting));
    if (!submitting) {
      button.textContent = button.dataset.defaultLabel;
      return;
    }
    button.dataset.defaultLabel = button.textContent;
    button.textContent = label;
  }

  function updateRoleVisibility() {
    const role = state.user?.role || "citizen";
    document.querySelectorAll(".role-staff").forEach((el) => {
      el.classList.toggle("hidden", !(role === "staff" || role === "admin"));
    });
    document.querySelectorAll(".role-admin").forEach((el) => {
      el.classList.toggle("hidden", role !== "admin");
    });
    document.getElementById("user-name-label").textContent = state.user?.full_name || "User";
    document.getElementById("user-role-badge").textContent = role;
  }

  function switchView(viewName) {
    state.currentView = viewName;
    const titles = {
      dashboard: ["Operations Dashboard", "Real-time waste metrics, priority scoring, and collection telemetry"],
      reporting: ["Waste Reporting", "Submit new waste incidents and track report lifecycle"],
      classifier: ["AI Waste Classification", "MobileNetV2 6-class image inference and manual review queue"],
      map: ["Location Map", "Explore geo-tagged waste reports and hotspots"],
      collections: ["Collection Management", "Prioritized dispatch queue, status updates, and collection logs"],
      admin: ["Admin Analytics & Governance", "User roles, location hotspots, and staff collection performance"],
      profile: ["Profile & Settings", "Manage your account and display preferences"],
    };

    const [title, subtitle] = titles[viewName] || titles.dashboard;
    document.getElementById("page-title").textContent = title;
    document.getElementById("page-subtitle").textContent = subtitle;

    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === viewName);
    });
    document.querySelectorAll(".view-section").forEach((sec) => {
      sec.classList.toggle("hidden", sec.id !== `view-${viewName}`);
    });
    document.getElementById("sidebar").classList.remove("open");

    if (viewName === "dashboard") loadDashboard();
    if (viewName === "reporting") loadReports();
    if (viewName === "classifier") loadClassifierView();
    if (viewName === "map") loadReportMap();
    if (viewName === "collections") loadCollections();
    if (viewName === "admin") loadAdminDashboard();
    if (viewName === "profile") loadProfile();
  }

  async function enterApp(user) {
    state.user = user;
    document.getElementById("auth-screen").classList.add("hidden");
    document.getElementById("app-shell").classList.remove("hidden");
    updateRoleVisibility();
    switchView("dashboard");
  }

  function exitToAuth() {
    state.user = null;
    EcoApi.setToken("");
    document.getElementById("app-shell").classList.add("hidden");
    document.getElementById("auth-screen").classList.remove("hidden");
  }

  function updateMlPill(statusObj) {
    const pill = document.getElementById("ml-status-pill");
    const banner = document.getElementById("ml-banner");
    if (statusObj?.model_available) {
      pill.textContent = "ML: MobileNetV2 Active";
      pill.className = "status-pill pill-ok";
      banner.className = "info-banner ok";
      banner.textContent = statusObj.message;
      banner.classList.remove("hidden");
    } else {
      pill.textContent = "ML: Manual Review Mode";
      pill.className = "status-pill pill-warn";
      banner.className = "info-banner";
      banner.textContent =
        `AI Model Notice: ${statusObj?.message || "Trained MobileNetV2 model not loaded."} Reports without a selected category are routed to Manual Review rather than guessed.`;
      banner.classList.remove("hidden");
    }
  }

  function loadProfile() {
    if (!state.user) return;
    document.getElementById("profile-full-name").value = state.user.full_name || "";
    document.getElementById("profile-email-input").value = state.user.email || "";
    document.getElementById("profile-name").textContent = state.user.full_name || "EcoTrack User";
    document.getElementById("profile-email").textContent = state.user.email || "";
    document.getElementById("profile-role").textContent = state.user.role || "citizen";
    const initials = (state.user.full_name || "ET")
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part[0])
      .join("")
      .toUpper();
    document.getElementById("profile-avatar").textContent = initials;
  }

  function updateNotifications(data) {
    const notifications = [];
    const highPriority = data.recent_priority_reports.filter((r) => r.priority_level === "high");
    highPriority.slice(0, 4).forEach((report) => {
      notifications.push({
        title: `High-priority report #${report.id}`,
        detail: `${report.location} requires attention`,
      });
    });
    if (data.kpis.manual_review_needed) {
      notifications.unshift({
        title: `${data.kpis.manual_review_needed} report(s) need review`,
        detail: "Open AI Classification to verify waste categories",
      });
    }

    const list = document.getElementById("notification-list");
    list.innerHTML = notifications.length
      ? notifications
          .map(
            (item) => `
              <div class="notification-item">
                <span class="notification-dot"></span>
                <div><strong>${escapeHtml(item.title)}</strong><br/><span class="panel-note">${escapeHtml(item.detail)}</span></div>
              </div>`
          )
          .join("")
      : `<div class="notification-item"><span class="notification-dot"></span><div><strong>You are all caught up</strong><br/><span class="panel-note">No new operational alerts.</span></div></div>`;

    const count = document.getElementById("notification-count");
    if (!state.notificationsRead && notifications.length) {
      count.textContent = String(notifications.length);
      count.classList.remove("hidden");
    } else {
      count.classList.add("hidden");
    }
  }

  async function loadReportMap() {
    try {
      const data = await EcoApi.getReports();
      const container = document.getElementById("report-map");
      if (typeof L === "undefined") {
        container.innerHTML = `<p class="panel-note" style="padding:20px">Map resources are still loading. Please refresh.</p>`;
        return;
      }
      if (!state.map) {
        state.map = L.map(container).setView([20.5937, 78.9629], 5);
        L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
          maxZoom: 19,
          attribution: "&copy; OpenStreetMap contributors",
        }).addTo(state.map);
      }
      state.mapMarkers.forEach((marker) => state.map.removeLayer(marker));
      state.mapMarkers = [];

      const markers = [];
      data.reports.forEach((report) => {
        if (!report.latitude || !report.longitude) return;
        const lat = Number(report.latitude);
        const lng = Number(report.longitude);
        if (!Number.isFinite(lat) || !Number.isFinite(lng)) return;
        const color = report.priority_level === "high" ? "#d84a4a" : report.priority_level === "medium" ? "#b56a13" : "#168552";
        const marker = L.circleMarker([lat, lng], {
          radius: 8,
          color: "#ffffff",
          weight: 2,
          fillColor: color,
          fillOpacity: 0.95,
        }).addTo(state.map);
        marker.bindPopup(
          `<strong>#${report.id} — ${escapeHtml(report.location)}</strong><br/>${escapeHtml(report.waste_category)} · ${escapeHtml(report.status)}`
        );
        markers.push(marker);
        state.mapMarkers.push(marker);
      });
      if (markers.length) {
        const group = L.featureGroup(markers);
        state.map.fitBounds(group.getBounds().pad(0.2));
      }
      setTimeout(() => state.map.invalidateSize(), 100);
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function exportReportsCsv() {
    try {
      const data = await EcoApi.getReports();
      const columns = ["id", "location", "waste_category", "overflow_percentage", "priority_level", "priority_score", "status", "created_at"];
      const escapeCsv = (value) => `"${String(value ?? "").replace(/"/g, '""')}"`;
      const rows = [
        columns.join(","),
        ...data.reports.map((report) => columns.map((column) => escapeCsv(report[column])).join(",")),
      ];
      const blob = new Blob([rows.join("\n")], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `ecotrack-reports-${new Date().toISOString().slice(0, 10)}.csv`;
      link.click();
      URL.revokeObjectURL(url);
      showToast("Reports exported as CSV.");
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function loadDashboard() {
    try {
      const data = await EcoApi.getDashboardSummary();
      document.getElementById("kpi-total").textContent = data.kpis.total_reports;
      document.getElementById("kpi-pending").textContent = data.kpis.pending_reports;
      document.getElementById("kpi-completed").textContent = data.kpis.completed_collections;
      document.getElementById("kpi-high").textContent = data.kpis.high_priority_reports;

      updateMlPill(data.classifier_status);
      updateNotifications(data);
      EcoCharts.renderCategoryDistribution("chart-categories", data.category_distribution);
      EcoCharts.renderWeeklyTrends("chart-weekly", data.weekly_trends);

      const tbody = document.getElementById("dash-priority-tbody");
      if (!data.recent_priority_reports.length) {
        tbody.innerHTML = `<tr><td colspan="7">No open waste reports found.</td></tr>`;
        return;
      }
      tbody.innerHTML = data.recent_priority_reports
        .map(
          (r) => `
          <tr>
            <td>#${r.id}</td>
            <td>${escapeHtml(r.location)}</td>
            <td>${escapeHtml(r.waste_category)}</td>
            <td>${r.overflow_percentage}%</td>
            <td>${priorityBadge(r.priority_level, r.priority_score)}</td>
            <td>${statusBadge(r.status)}</td>
            <td><button class="btn btn-outline btn-sm" onclick="window.__ecoInspect(${r.id})">Inspect</button></td>
          </tr>`
        )
        .join("");
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function loadReports() {
    try {
      const search = document.getElementById("rep-search").value.trim();
      const status = document.getElementById("rep-filter-status").value;
      const priority_level = document.getElementById("rep-filter-priority")?.value || "";
      const category = document.getElementById("rep-filter-category")?.value || "";
      const data = await EcoApi.getReports({ search, status, priority_level, category });
      const tbody = document.getElementById("reports-tbody");
      if (!data.reports.length) {
        tbody.innerHTML = `<tr><td colspan="6">No matching reports found.</td></tr>`;
        return;
      }
      tbody.innerHTML = data.reports
        .map(
          (r) => `
          <tr>
            <td>#${r.id}</td>
            <td>${escapeHtml(r.location)}</td>
            <td>${escapeHtml(r.waste_category)}</td>
            <td>${priorityBadge(r.priority_level, r.priority_score)}</td>
            <td>${statusBadge(r.status)}</td>
            <td><button class="btn btn-outline btn-sm" onclick="window.__ecoInspect(${r.id})">View</button></td>
          </tr>`
        )
        .join("");
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function loadClassifierView() {
    try {
      const [clsStatus, reviewData] = await Promise.all([
        EcoApi.getClassifierStatus(),
        EcoApi.getReports({ needs_manual_review: "1" }),
      ]);
      updateMlPill(clsStatus);
      const box = document.getElementById("classifier-detail-box");
      box.className = clsStatus.model_available ? "info-banner ok" : "info-banner";
      box.innerHTML = `
        <strong>Model Status:</strong> ${clsStatus.model_available ? "Loaded" : "Unavailable"}<br/>
        <strong>Details:</strong> ${escapeHtml(clsStatus.message)}<br/>
        <strong>Confidence Threshold:</strong> ${(clsStatus.confidence_threshold * 100).toFixed(0)}%
      `;

      const container = document.getElementById("manual-review-list");
      const items = reviewData.reports || [];
      if (!items.length) {
        container.innerHTML = `<p class="panel-note">No reports currently require manual classification review.</p>`;
        return;
      }
      container.innerHTML = items
        .map(
          (r) => `
          <div class="review-item" data-report-id="${r.id}">
            <div>
              <strong>#${r.id} — ${escapeHtml(r.location)}</strong>
              <div class="panel-note">
                Current: ${escapeHtml(r.waste_category)} |
                ML Prediction: ${escapeHtml(r.predicted_category || "Unavailable")}
                (${(Number(r.confidence_score || 0) * 100).toFixed(1)}%)
              </div>
              <div class="panel-note">${escapeHtml(r.review_notes || r.description || "")}</div>
            </div>
            <div class="review-controls">
              <select class="review-cat-select">
                ${CATEGORIES.map((c) => `<option value="${c}">${c}</option>`).join("")}
              </select>
              <input type="text" class="review-note-input" placeholder="Verification note (optional)" />
              <button type="button" class="btn btn-primary btn-sm review-save-btn">Verify Category</button>
            </div>
          </div>`
        )
        .join("");

      container.querySelectorAll(".review-save-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const card = btn.closest(".review-item");
          const reportId = card.dataset.reportId;
          const category = card.querySelector(".review-cat-select").value;
          const notes = card.querySelector(".review-note-input").value.trim();
          try {
            await EcoApi.reviewReport(reportId, { category, notes });
            showToast(`Report #${reportId} verified as ${category}.`);
            loadClassifierView();
          } catch (err) {
            showToast(err.message, true);
          }
        });
      });
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function loadCollectionSchedule() {
    try {
      const date = document.getElementById("route-date-filter").value;
      const data = await EcoApi.getCollectionSchedule(date ? { date } : {});
      const list = document.getElementById("route-schedule-list");
      if (!data.schedule.length) {
        list.innerHTML = `<p class="panel-note">No collection stops scheduled.</p>`;
        return;
      }
      list.innerHTML = data.schedule
        .map(
          (stop, index) => `
            <div class="route-stop">
              <div class="route-stop-number">${index + 1}</div>
              <div>
                <strong>#${stop.report_id} — ${escapeHtml(stop.location)}</strong>
                <span class="panel-note">${escapeHtml(stop.scheduled_at)} · ${escapeHtml(stop.staff_name)}</span>
              </div>
            </div>`
        )
        .join("");
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function loadCollections() {
    try {
      loadCollectionSchedule();
      const status = document.getElementById("col-filter-status").value;
      const priority_level = document.getElementById("col-filter-priority").value;
      const assigned_to_me = document.getElementById("col-assigned-me").checked ? "1" : "";
      const data = await EcoApi.getCollections({ status, priority_level, assigned_to_me });
      state.staffMembers = data.staff_members || [];
      const tbody = document.getElementById("collections-tbody");
      if (!data.reports.length) {
        tbody.innerHTML = `<tr><td colspan="8">No reports match the collection filters.</td></tr>`;
        return;
      }
      tbody.innerHTML = data.reports
        .map(
          (r) => `
          <tr>
            <td>#${r.id}</td>
            <td>${escapeHtml(r.location)}</td>
            <td>${escapeHtml(r.waste_category)}</td>
            <td>${r.overflow_percentage}%</td>
            <td>${priorityBadge(r.priority_level, r.priority_score)}</td>
            <td>${escapeHtml(r.assigned_staff_name || "Unassigned")}</td>
            <td>${statusBadge(r.status)}</td>
            <td>
              <button class="btn btn-primary btn-sm" onclick="window.__ecoInspect(${r.id})">Manage</button>
            </td>
          </tr>`
        )
        .join("");
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function loadAdminDashboard() {
    try {
      const [analytics, usersData, reportsData] = await Promise.all([
        EcoApi.getAdminAnalytics(),
        EcoApi.getAdminUsers(),
        EcoApi.getAdminReports(),
      ]);

      EcoCharts.renderLocationChart("chart-locations", analytics.location_reports);
      EcoCharts.renderStaffChart("chart-staff", analytics.collection_performance);

      document.getElementById("admin-locations-tbody").innerHTML = analytics.location_reports
        .map(
          (l) => `
          <tr>
            <td>${escapeHtml(l.location)}</td>
            <td>${l.total_reports}</td>
            <td>${l.open_count}</td>
            <td>${l.collected_count}</td>
            <td>${l.high_priority_count}</td>
            <td>${l.avg_overflow ?? 0}%</td>
          </tr>`
        )
        .join("") || `<tr><td colspan="6">No location data.</td></tr>`;

      document.getElementById("admin-staff-tbody").innerHTML = analytics.collection_performance
        .map(
          (s) => `
          <tr>
            <td>${escapeHtml(s.full_name)}</td>
            <td>${escapeHtml(s.role)}</td>
            <td>${s.assigned_total}</td>
            <td>${s.collected_total}</td>
            <td>${s.active_total}</td>
            <td>${s.log_actions}</td>
            <td><strong>${s.completion_rate}%</strong></td>
          </tr>`
        )
        .join("") || `<tr><td colspan="7">No staff performance records.</td></tr>`;

      const usersTbody = document.getElementById("admin-users-tbody");
      usersTbody.innerHTML = usersData.users
        .map(
          (u) => `
          <tr data-user-id="${u.id}">
            <td>${escapeHtml(u.full_name)}</td>
            <td>${escapeHtml(u.email)}</td>
            <td>
              <select class="admin-role-select">
                <option value="citizen" ${u.role === "citizen" ? "selected" : ""}>citizen</option>
                <option value="staff" ${u.role === "staff" ? "selected" : ""}>staff</option>
                <option value="admin" ${u.role === "admin" ? "selected" : ""}>admin</option>
              </select>
            </td>
            <td>
              <select class="admin-active-select">
                <option value="1" ${u.is_active ? "selected" : ""}>Active</option>
                <option value="0" ${!u.is_active ? "selected" : ""}>Inactive</option>
              </select>
            </td>
            <td>${u.reports_submitted}</td>
            <td>${u.collections_completed}</td>
            <td><button class="btn btn-primary btn-sm admin-user-save" type="button">Save</button></td>
          </tr>`
        )
        .join("");

      usersTbody.querySelectorAll(".admin-user-save").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const row = btn.closest("tr");
          const uid = row.dataset.userId;
          const role = row.querySelector(".admin-role-select").value;
          const is_active = row.querySelector(".admin-active-select").value === "1";
          try {
            await EcoApi.updateAdminUser(uid, { role, is_active });
            showToast("User permissions updated.");
            loadAdminDashboard();
          } catch (err) {
            showToast(err.message, true);
          }
        });
      });

      const reportsTbody = document.getElementById("admin-reports-tbody");
      reportsTbody.innerHTML = reportsData.reports
        .map(
          (r) => `
          <tr>
            <td>#${r.id}</td>
            <td>${escapeHtml(r.location)}</td>
            <td>${escapeHtml(r.reporter_name)}</td>
            <td>${escapeHtml(r.waste_category)}</td>
            <td>${priorityBadge(r.priority_level, r.priority_score)}</td>
            <td>${statusBadge(r.status)}</td>
            <td>
              <button class="btn btn-outline btn-sm" onclick="window.__ecoInspect(${r.id})">Inspect</button>
              <button class="btn btn-danger btn-sm admin-del-btn" data-id="${r.id}">Delete</button>
            </td>
          </tr>`
        )
        .join("");

      reportsTbody.querySelectorAll(".admin-del-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const rid = btn.dataset.id;
          try {
            await EcoApi.deleteAdminReport(rid);
            showToast(`Report #${rid} deleted.`);
            loadAdminDashboard();
          } catch (err) {
            showToast(err.message, true);
          }
        });
      });
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function openReportModal(reportId) {
    try {
      const data = await EcoApi.getReport(reportId);
      const r = data.report;
      const b = data.priority_breakdown;
      const logs = data.collection_logs || [];
      const canManage = state.user && (state.user.role === "staff" || state.user.role === "admin");

      if (canManage && !state.staffMembers.length) {
        const col = await EcoApi.getCollections();
        state.staffMembers = col.staff_members || [];
      }

      document.getElementById("modal-title").textContent = `Report #${r.id} — ${r.location}`;
      const body = document.getElementById("modal-body");

      body.innerHTML = `
        <div class="panel-note">
          Submitted by <strong>${escapeHtml(r.reporter_name)}</strong> at ${escapeHtml(r.created_at)}
        </div>
        <p>${escapeHtml(r.description || "No additional description provided.")}</p>
        ${r.image_url ? `<div class="image-preview"><img src="${escapeHtml(r.image_url)}" alt="Waste report photo" /></div>` : ""}

        <h4>Smart Priority Engine Breakdown</h4>
        <div>${priorityBadge(r.priority_level, r.priority_score)}</div>
        <p class="panel-note">${escapeHtml(r.priority_explanation)}</p>
        <div class="breakdown-grid">
          <div class="breakdown-cell">
            <strong>Overflow (50%)</strong><br/>
            ${b.overflow_percentage}% &rarr; ${b.overflow_points} pts
          </div>
          <div class="breakdown-cell">
            <strong>Waiting Time (30%)</strong><br/>
            ${b.hours_waiting}h &rarr; ${b.waiting_points} pts
          </div>
          <div class="breakdown-cell">
            <strong>Repeated Reports (20%)</strong><br/>
            ${b.repeat_count} prior &rarr; ${b.repeat_points} pts
          </div>
        </div>

        <h4>Waste Classification</h4>
        <p>
          <strong>Active Category:</strong> ${escapeHtml(r.waste_category)} |
          <strong>AI Model:</strong> ${r.model_available ? escapeHtml(r.model_version) : "Unavailable"} |
          <strong>Confidence:</strong> ${(Number(r.confidence_score || 0) * 100).toFixed(1)}% |
          <strong>Manual Review Needed:</strong> ${r.needs_manual_review ? "Yes" : "No"}
        </p>

        <div class="review-controls" style="margin-bottom:16px;">
          <select id="modal-review-cat">
            ${CATEGORIES.map((c) => `<option value="${c}" ${r.waste_category === c ? "selected" : ""}>${c}</option>`).join("")}
          </select>
          <input id="modal-review-notes" type="text" placeholder="Manual review note..." />
          <button id="modal-review-btn" class="btn btn-outline btn-sm" type="button">Save Category</button>
        </div>

        ${
          canManage
            ? `
          <h4>Collection Management</h4>
          <div class="stacked-form" style="margin-bottom:16px;">
            <div class="form-row">
              <div class="form-group">
                <label for="modal-status">Collection Status</label>
                <select id="modal-status">
                  ${["pending", "assigned", "in_progress", "collected", "rejected"]
                    .map((s) => `<option value="${s}" ${r.status === s ? "selected" : ""}>${s}</option>`)
                    .join("")}
                </select>
              </div>
              <div class="form-group">
                <label for="modal-assignee">Assigned Staff</label>
                <select id="modal-assignee">
                  <option value="">Unassigned</option>
                  ${state.staffMembers
                    .map(
                      (s) =>
                        `<option value="${s.id}" ${Number(r.assigned_to) === Number(s.id) ? "selected" : ""}>${escapeHtml(s.full_name)}</option>`
                    )
                    .join("")}
                </select>
              </div>
            </div>
            <div class="form-group">
              <label for="modal-col-notes">Collection Notes</label>
              <input id="modal-col-notes" type="text" placeholder="Route, truck, or clearance note..." />
            </div>
            <h4>Route Scheduling</h4>
            <div class="schedule-controls">
              <div class="form-group">
                <label for="modal-schedule-at">Scheduled date and time</label>
                <input id="modal-schedule-at" type="datetime-local" />
              </div>
              <div class="form-group">
                <label for="modal-route-order">Route order</label>
                <input id="modal-route-order" type="number" min="0" value="0" />
              </div>
              <div class="form-group">
                <label for="modal-schedule-notes">Route notes</label>
                <input id="modal-schedule-notes" type="text" placeholder="Access instructions or stop details..." />
              </div>
              <button id="modal-schedule-save" class="btn btn-outline btn-sm" type="button">Schedule Stop</button>
            </div>
            <button id="modal-col-save" class="btn btn-primary btn-sm" type="button">Update Collection Status</button>
          </div>`
            : ""
        }

        <h4>Report Activity Timeline</h4>
        <div>
          ${
            logs.length
              ? logs
                  .map(
                    (l) => `
                <div class="log-item">
                  <strong>${escapeHtml(l.previous_status)} &rarr; ${escapeHtml(l.new_status)}</strong>
                  by ${escapeHtml(l.staff_name)} (${escapeHtml(l.created_at)})<br/>
                  <span>${escapeHtml(l.notes)}</span>
                </div>`
                  )
                  .join("")
              : `<p class="panel-note">No collection status updates logged yet.</p>`
          }
        </div>
      `;

      document.getElementById("modal-review-btn").addEventListener("click", async () => {
        try {
          const category = document.getElementById("modal-review-cat").value;
          const notes = document.getElementById("modal-review-notes").value.trim();
          await EcoApi.reviewReport(reportId, { category, notes });
          showToast("Waste category updated.");
          openReportModal(reportId);
          if (state.currentView === "dashboard") loadDashboard();
          if (state.currentView === "reporting") loadReports();
        } catch (err) {
          showToast(err.message, true);
        }
      });

      if (canManage) {
        document.getElementById("modal-schedule-save").addEventListener("click", async () => {
          try {
            const scheduled_at = document.getElementById("modal-schedule-at").value;
            if (!scheduled_at) {
              showToast("Choose a scheduled date and time.", true);
              return;
            }
            await EcoApi.scheduleCollection(reportId, {
              scheduled_at,
              assigned_to: document.getElementById("modal-assignee").value || null,
              route_order: document.getElementById("modal-route-order").value,
              notes: document.getElementById("modal-schedule-notes").value.trim(),
            });
            showToast("Collection stop added to the route.");
            openReportModal(reportId);
            if (state.currentView === "collections") loadCollections();
          } catch (err) {
            showToast(err.message, true);
          }
        });

        document.getElementById("modal-col-save").addEventListener("click", async () => {
          try {
            const new_status = document.getElementById("modal-status").value;
            const assigned_to = document.getElementById("modal-assignee").value || null;
            const notes = document.getElementById("modal-col-notes").value.trim();
            await EcoApi.updateCollectionStatus(reportId, { new_status, assigned_to, notes });
            showToast(`Collection status updated to ${new_status}.`);
            openReportModal(reportId);
            if (state.currentView === "collections") loadCollections();
            if (state.currentView === "dashboard") loadDashboard();
          } catch (err) {
            showToast(err.message, true);
          }
        });
      }

      document.getElementById("detail-modal").classList.remove("hidden");
    } catch (err) {
      showToast(err.message, true);
    }
  }

  window.__ecoInspect = openReportModal;

  function setupImagePreview(inputId, previewId) {
    const input = document.getElementById(inputId);
    const preview = document.getElementById(previewId);
    input.addEventListener("change", () => {
      const file = input.files?.[0];
      if (!file) {
        preview.classList.add("hidden");
        preview.innerHTML = "";
        return;
      }
      const url = URL.createObjectURL(file);
      preview.innerHTML = `<img src="${url}" alt="Selected waste preview" />`;
      preview.classList.remove("hidden");
    });
  }

  function openCommandPalette() {
    const palette = document.getElementById("command-palette");
    const input = document.getElementById("command-palette-input");
    palette.classList.remove("hidden");
    input.value = "";
    renderCommandItems("");
    setTimeout(() => input.focus(), 50);
  }

  function closeCommandPalette() {
    document.getElementById("command-palette").classList.add("hidden");
  }

  function renderCommandItems(query) {
    const commands = [
      { label: "Dashboard", icon: "⌂", view: "dashboard" },
      { label: "Submit waste report", icon: "＋", view: "reporting" },
      { label: "AI waste classification", icon: "◉", view: "classifier" },
      { label: "Location map", icon: "⌖", view: "map" },
      { label: "Collection queue", icon: "✓", view: "collections", role: "staff" },
      { label: "Admin analytics", icon: "▦", view: "admin", role: "admin" },
      { label: "Profile and settings", icon: "○", view: "profile" },
      { label: "Toggle dark mode", icon: "☾", action: "theme" },
      { label: "Export reports as CSV", icon: "⇩", action: "export" },
    ].filter((item) => {
      if (item.role === "staff" && !["staff", "admin"].includes(state.user?.role)) return false;
      if (item.role === "admin" && state.user?.role !== "admin") return false;
      return item.label.toLowerCase().includes(query.trim().toLowerCase());
    });

    const list = document.getElementById("command-palette-list");
    list.innerHTML = commands
      .map(
        (item, index) => `
          <button class="command-item" type="button" data-command-index="${index}">
            <span class="quick-action-icon">${item.icon}</span>
            <span>${escapeHtml(item.label)}</span>
          </button>`
      )
      .join("") || `<div class="notification-item">No matching commands.</div>`;

    list.queryState = commands;
    list.querySelectorAll(".command-item").forEach((button, index) => {
      button.addEventListener("click", () => {
        const item = commands[index];
        closeCommandPalette();
        if (item.view) switchView(item.view);
        if (item.action === "theme") document.getElementById("theme-toggle").click();
        if (item.action === "export") exportReportsCsv();
      });
    });
  }

  function bindEvents() {
    document.getElementById("command-palette-button").addEventListener("click", openCommandPalette);
    document.getElementById("command-palette-backdrop").addEventListener("click", closeCommandPalette);
    document.getElementById("command-palette-input").addEventListener("input", (event) => {
      renderCommandItems(event.target.value);
    });
    document.addEventListener("keydown", (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        openCommandPalette();
      }
      if (event.key === "Escape") closeCommandPalette();
    });

    // Auth tabs
    document.getElementById("tab-login").addEventListener("click", () => {
      clearAuthAlert();
      document.getElementById("tab-login").classList.add("active");
      document.getElementById("tab-register").classList.remove("active");
      document.getElementById("login-form").classList.remove("hidden");
      document.getElementById("register-form").classList.add("hidden");
    });

    document.getElementById("tab-register").addEventListener("click", () => {
      clearAuthAlert();
      document.getElementById("tab-register").classList.add("active");
      document.getElementById("tab-login").classList.remove("active");
      document.getElementById("register-form").classList.remove("hidden");
      document.getElementById("login-form").classList.add("hidden");
    });

    document.querySelectorAll("[data-demo-email]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.getElementById("login-email").value = btn.dataset.demoEmail;
        document.getElementById("login-password").value = btn.dataset.demoPass;
      });
    });

    document.getElementById("login-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      clearAuthAlert();
      const form = e.currentTarget;
      setAuthSubmitting(form, true, "Signing in...");
      try {
        const res = await EcoApi.login({
          email: document.getElementById("login-email").value.trim(),
          password: document.getElementById("login-password").value,
        });
        EcoApi.setToken(res.token);
        enterApp(res.user);
      } catch (err) {
        showAuthAlert(err.message, "error");
      } finally {
        setAuthSubmitting(form, false);
      }
    });

    document.getElementById("register-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      clearAuthAlert();
      const form = e.currentTarget;
      setAuthSubmitting(form, true, "Creating account...");
      try {
        const res = await EcoApi.register({
          full_name: document.getElementById("reg-name").value.trim(),
          email: document.getElementById("reg-email").value.trim(),
          password: document.getElementById("reg-password").value,
        });
        EcoApi.setToken(res.token);
        enterApp(res.user);
      } catch (err) {
        showAuthAlert(err.message, "error");
      } finally {
        setAuthSubmitting(form, false);
      }
    });

    document.getElementById("logout-btn").addEventListener("click", exitToAuth);

    const savedTheme = localStorage.getItem("ecotrack_theme");
    if (savedTheme === "dark") {
      document.body.classList.add("dark-theme");
      document.getElementById("theme-toggle").textContent = "☀";
    }
    document.getElementById("theme-toggle").addEventListener("click", () => {
      const isDark = document.body.classList.toggle("dark-theme");
      localStorage.setItem("ecotrack_theme", isDark ? "dark" : "light");
      document.getElementById("theme-toggle").textContent = isDark ? "☀" : "☾";
      document.querySelectorAll(".view-section").forEach((section) => section.classList.remove("theme-refresh"));
    });

    const notificationToggle = document.getElementById("notification-toggle");
    notificationToggle.addEventListener("click", () => {
      const menu = document.getElementById("notification-menu");
      const opening = menu.classList.contains("hidden");
      menu.classList.toggle("hidden");
      notificationToggle.setAttribute("aria-expanded", String(opening));
    });
    document.getElementById("notification-clear").addEventListener("click", () => {
      state.notificationsRead = true;
      document.getElementById("notification-count").classList.add("hidden");
      showToast("Notifications marked as read.");
    });

    document.querySelectorAll("[data-open-view]").forEach((button) => {
      button.addEventListener("click", () => switchView(button.dataset.openView));
    });
    document.getElementById("export-reports-btn").addEventListener("click", exportReportsCsv);
    document.getElementById("map-refresh-btn").addEventListener("click", loadReportMap);

    document.getElementById("profile-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const payload = {
          full_name: document.getElementById("profile-full-name").value.trim(),
        };
        const password = document.getElementById("profile-password").value;
        if (password) payload.password = password;
        const res = await EcoApi.updateProfile(payload);
        state.user = res.user;
        document.getElementById("profile-password").value = "";
        updateRoleVisibility();
        loadProfile();
        showToast("Profile settings saved.");
      } catch (err) {
        showToast(err.message, true);
      }
    });

    // Sidebar navigation & mobile drawer
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });
    document.getElementById("sidebar-open").addEventListener("click", () => {
      document.getElementById("sidebar").classList.add("open");
    });
    document.getElementById("sidebar-close").addEventListener("click", () => {
      document.getElementById("sidebar").classList.remove("open");
    });

    document.getElementById("dash-refresh-btn").addEventListener("click", loadDashboard);

    // Overflow selector <-> slider sync
    const overflowSelect = document.getElementById("rep-overflow-level");
    const overflowSlider = document.getElementById("rep-overflow-pct");
    const overflowLabel = document.getElementById("rep-overflow-val");

    overflowSelect.addEventListener("change", () => {
      const pct = OVERFLOW_DEFAULTS[overflowSelect.value] ?? 50;
      overflowSlider.value = pct;
      overflowLabel.textContent = `${pct}%`;
    });

    overflowSlider.addEventListener("input", () => {
      const pct = Number(overflowSlider.value);
      overflowLabel.textContent = `${pct}%`;
      if (pct >= 90) overflowSelect.value = "critical";
      else if (pct >= 70) overflowSelect.value = "high";
      else if (pct >= 40) overflowSelect.value = "medium";
      else overflowSelect.value = "low";
    });

    setupImagePreview("rep-image", "rep-image-preview");
    setupImagePreview("cls-image", "cls-image-preview");

    // Report creation
    document.getElementById("report-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData();
      fd.append("location", document.getElementById("rep-location").value.trim());
      fd.append("overflow_level", overflowSelect.value);
      fd.append("overflow_percentage", overflowSlider.value);
      fd.append("description", document.getElementById("rep-description").value.trim());
      const cat = document.getElementById("rep-category").value;
      if (cat) fd.append("waste_category", cat);
      const lat = document.getElementById("rep-lat").value;
      const lng = document.getElementById("rep-lng").value;
      if (lat && lng) {
        fd.append("latitude", lat);
        fd.append("longitude", lng);
      }
      const file = document.getElementById("rep-image").files?.[0];
      if (file) fd.append("image", file);

      try {
        const res = await EcoApi.createReport(fd);
        const box = document.getElementById("report-submit-result");
        box.innerHTML = `
          <strong>Report #${res.report.id} Submitted</strong><br/>
          <strong>Priority:</strong> ${priorityBadge(res.priority.priority_level, res.priority.priority_score)}<br/>
          <span class="panel-note">${escapeHtml(res.priority.priority_explanation)}</span><br/>
          <strong>Category:</strong> ${escapeHtml(res.report.waste_category)}
          (${escapeHtml(res.classification.message)})
        `;
        box.classList.remove("hidden");
        e.target.reset();
        overflowSlider.value = 50;
        overflowLabel.textContent = "50%";
        document.getElementById("rep-image-preview").classList.add("hidden");
        showToast(`Report #${res.report.id} created.`);
        loadReports();
      } catch (err) {
        showToast(err.message, true);
      }
    });

    document.getElementById("rep-search").addEventListener("input", loadReports);
    document.getElementById("rep-filter-status").addEventListener("change", loadReports);
    document.getElementById("rep-filter-priority").addEventListener("change", loadReports);
    document.getElementById("rep-filter-category").addEventListener("change", loadReports);
    document.getElementById("rep-clear-filters").addEventListener("click", () => {
      document.getElementById("rep-search").value = "";
      document.getElementById("rep-filter-status").value = "";
      document.getElementById("rep-filter-priority").value = "";
      document.getElementById("rep-filter-category").value = "";
      loadReports();
    });

    // Standalone Classifier form
    document.getElementById("classify-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const file = document.getElementById("cls-image").files?.[0];
      if (!file) return;
      const fd = new FormData();
      fd.append("image", file);
      try {
        const res = await EcoApi.classifyImage(fd);
        const card = document.getElementById("classify-result-card");
        card.innerHTML = `
          <strong>Predicted Category:</strong> ${escapeHtml(res.predicted_category || "Unclassified (Manual Review Required)")}<br/>
          <strong>Confidence Score:</strong> ${(Number(res.confidence_score || 0) * 100).toFixed(1)}%<br/>
          <strong>Manual Review Needed:</strong> ${res.needs_manual_review ? "Yes" : "No"}<br/>
          <span class="panel-note">${escapeHtml(res.message)}</span>
        `;
        card.classList.remove("hidden");
      } catch (err) {
        showToast(err.message, true);
      }
    });

    // Collection filters
    document.getElementById("col-filter-status").addEventListener("change", loadCollections);
    document.getElementById("col-filter-priority").addEventListener("change", loadCollections);
    document.getElementById("col-assigned-me").addEventListener("change", loadCollections);
    document.getElementById("route-date-filter").addEventListener("change", loadCollectionSchedule);

    // Modal close
    document.getElementById("modal-close-btn").addEventListener("click", () => {
      document.getElementById("detail-modal").classList.add("hidden");
    });
    document.getElementById("modal-close-backdrop").addEventListener("click", () => {
      document.getElementById("detail-modal").classList.add("hidden");
    });
  }

  async function bootstrap() {
    bindEvents();
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/static/sw.js").catch(() => {});
    }
    const token = EcoApi.getToken();
    if (!token) return;
    try {
      const data = await EcoApi.me();
      enterApp(data.user);
    } catch {
      EcoApi.setToken("");
    }
  }

  document.addEventListener("DOMContentLoaded", bootstrap);
})();
