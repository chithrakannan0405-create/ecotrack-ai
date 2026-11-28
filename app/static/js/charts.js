/**
 * Chart.js rendering helpers for EcoTrack AI dashboards.
 */
const EcoCharts = (() => {
  const instances = {};

  function destroyIfExists(key) {
    if (instances[key]) {
      instances[key].destroy();
      delete instances[key];
    }
  }

  function renderCategoryDistribution(canvasId, items) {
    if (typeof Chart === "undefined") return;
    destroyIfExists(canvasId);
    const ctx = document.getElementById(canvasId);
    if (!ctx) return;

    const palette = [
      "#0f7a4c",
      "#10b981",
      "#34d399",
      "#0284c7",
      "#f59e0b",
      "#8b5cf6",
      "#64748b",
    ];

    instances[canvasId] = new Chart(ctx, {
      type: "doughnut",
      data: {
        labels: items.map((i) => i.category),
        datasets: [
          {
            data: items.map((i) => i.count),
            backgroundColor: items.map((_, idx) => palette[idx % palette.length]),
            borderWidth: 2,
            borderColor: "#ffffff",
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

  function renderWeeklyTrends(canvasId, trends) {
    if (typeof Chart === "undefined") return;
    destroyIfExists(canvasId);
    const ctx = document.getElementById(canvasId);
    if (!ctx) return;

    instances[canvasId] = new Chart(ctx, {
      type: "bar",
      data: {
        labels: trends.map((t) => t.label),
        datasets: [
          {
            label: "Submitted",
            data: trends.map((t) => t.submitted),
            backgroundColor: "#10b981",
            borderRadius: 6,
          },
          {
            label: "Collected",
            data: trends.map((t) => t.collected),
            backgroundColor: "#0f7a4c",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: true,
            ticks: { precision: 0 },
          },
        },
        plugins: {
          legend: { position: "bottom" },
        },
      },
    });
  }

  function renderLocationChart(canvasId, locations) {
    if (typeof Chart === "undefined") return;
    destroyIfExists(canvasId);
    const ctx = document.getElementById(canvasId);
    if (!ctx) return;

    const top = locations.slice(0, 8);
    instances[canvasId] = new Chart(ctx, {
      type: "bar",
      data: {
        labels: top.map((l) => l.location),
        datasets: [
          {
            label: "Total Reports",
            data: top.map((l) => Number(l.total_reports || 0)),
            backgroundColor: "#34d399",
            borderRadius: 6,
          },
          {
            label: "Collected",
            data: top.map((l) => Number(l.collected_count || 0)),
            backgroundColor: "#0f7a4c",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
        plugins: { legend: { position: "bottom" } },
      },
    });
  }

  function renderStaffChart(canvasId, staffList) {
    if (typeof Chart === "undefined") return;
    destroyIfExists(canvasId);
    const ctx = document.getElementById(canvasId);
    if (!ctx) return;

    instances[canvasId] = new Chart(ctx, {
      type: "bar",
      data: {
        labels: staffList.map((s) => s.full_name),
        datasets: [
          {
            label: "Assigned",
            data: staffList.map((s) => Number(s.assigned_total || 0)),
            backgroundColor: "#93c5fd",
            borderRadius: 6,
          },
          {
            label: "Collected",
            data: staffList.map((s) => Number(s.collected_total || 0)),
            backgroundColor: "#0f7a4c",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
        plugins: { legend: { position: "bottom" } },
      },
    });
  }

  return {
    renderCategoryDistribution,
    renderWeeklyTrends,
    renderLocationChart,
    renderStaffChart,
  };
})();
