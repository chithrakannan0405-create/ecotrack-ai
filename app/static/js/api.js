/**
 * API client wrapper for EcoTrack AI.
 * Handles Bearer token storage, JSON/FormData requests, and unified error extraction.
 */
const EcoApi = (() => {
  const TOKEN_KEY = "ecotrack_auth_token";

  function getToken() {
    return localStorage.getItem(TOKEN_KEY) || "";
  }

  function setToken(token) {
    if (token) {
      localStorage.setItem(TOKEN_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_KEY);
    }
  }

  async function request(path, options = {}) {
    const headers = new Headers(options.headers || {});
    const token = getToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }

    const isFormData = options.body instanceof FormData;
    if (!isFormData && options.body && typeof options.body !== "string") {
      headers.set("Content-Type", "application/json");
      options.body = JSON.stringify(options.body);
    }

    const response = await fetch(path, {
      ...options,
      headers,
    });

    let data = {};
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      data = await response.json();
    }

    if (!response.ok) {
      const err = new Error(data.error || `Request failed (${response.status})`);
      err.status = response.status;
      err.data = data;
      throw err;
    }

    return data;
  }

  return {
    getToken,
    setToken,
    register: (payload) => request("/api/auth/register", { method: "POST", body: payload }),
    login: (payload) => request("/api/auth/login", { method: "POST", body: payload }),
    me: () => request("/api/auth/me"),
    updateProfile: (payload) => request("/api/auth/me", { method: "PATCH", body: payload }),
    getDashboardSummary: () => request("/api/dashboard/summary"),
    getClassifierStatus: () => request("/api/classifier/status"),
    classifyImage: (formData) => request("/api/classify", { method: "POST", body: formData }),
    getReports: (params = {}) => {
      const qs = new URLSearchParams(
        Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
      ).toString();
      return request(`/api/reports${qs ? `?${qs}` : ""}`);
    },
    getReport: (id) => request(`/api/reports/${id}`),
    createReport: (formData) => request("/api/reports", { method: "POST", body: formData }),
    reviewReport: (id, payload) =>
      request(`/api/reports/${id}/review`, { method: "POST", body: payload }),
    getCollections: (params = {}) => {
      const qs = new URLSearchParams(
        Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
      ).toString();
      return request(`/api/collections${qs ? `?${qs}` : ""}`);
    },
    updateCollectionStatus: (id, payload) =>
      request(`/api/collections/${id}/status`, { method: "PATCH", body: payload }),
    getCollectionSchedule: (params = {}) => {
      const qs = new URLSearchParams(
        Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
      ).toString();
      return request(`/api/collections/schedule${qs ? `?${qs}` : ""}`);
    },
    scheduleCollection: (id, payload) =>
      request(`/api/collections/${id}/schedule`, { method: "PUT", body: payload }),
    getAdminAnalytics: () => request("/api/admin/analytics"),
    getAdminUsers: () => request("/api/admin/users"),
    updateAdminUser: (id, payload) =>
      request(`/api/admin/users/${id}`, { method: "PATCH", body: payload }),
    getAdminReports: () => request("/api/admin/reports"),
    deleteAdminReport: (id) => request(`/api/admin/reports/${id}`, { method: "DELETE" }),
  };
})();
