// Backend location. Set VITE_API_BASE_URL in frontend/.env to point elsewhere
// (e.g. http://192.168.1.20:8000 when the dashboard runs on another PC).
const API_BASE = (
  import.meta.env.VITE_API_BASE_URL ||
  `${window.location.protocol}//${window.location.hostname}:8000`
).replace(/\/$/, "");

// ws://host:8000/ws/live (wss:// when the API is served over https)
export const WS_URL = `${API_BASE.replace(/^http/, "ws")}/ws/live`;

let unauthorizedHandler = null;
// App registers a callback so any 401 sends the user back to the login screen
export const onUnauthorized = (fn) => {
  unauthorizedHandler = fn;
};

// Every request carries the session cookie; writes also send the CSRF header the
// backend requires for cookie sessions.
async function request(path, { method = "GET", json, body, headers = {} } = {}) {
  const opts = {
    method,
    credentials: "include",
    headers: { "X-Requested-With": "vigil-gate", ...headers },
  };
  if (json !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(json);
  } else if (body !== undefined) {
    opts.body = body;
  }

  const res = await fetch(`${API_BASE}${path}`, opts);
  if (res.status === 401 && !path.startsWith("/api/auth/login")) {
    if (unauthorizedHandler) unauthorizedHandler();
  }
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    const detail = data && data.detail;
    const message = typeof detail === "string" ? detail : `Request failed (${res.status})`;
    const err = new Error(message);
    err.status = res.status;
    throw err;
  }
  return data;
}

const qs = (params) => {
  const parts = Object.entries(params)
    .filter(([, v]) => v !== undefined && v !== null && v !== "")
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`);
  return parts.length ? `?${parts.join("&")}` : "";
};

export const api = {
  // Authentication
  login: (username, password) => request("/api/auth/login", { method: "POST", json: { username, password } }),
  logout: () => request("/api/auth/logout", { method: "POST" }),
  me: () => request("/api/auth/me"),
  changePassword: (currentPassword, newPassword) =>
    request("/api/auth/change-password", {
      method: "POST",
      json: { current_password: currentPassword, new_password: newPassword },
    }),

  // Vehicles Whitelist
  getVehicles: (query = "", status = "") => request(`/api/vehicles${qs({ query, status })}`),
  addVehicle: (data) => request("/api/vehicles", { method: "POST", json: data }),
  updateVehicle: (id, data) => request(`/api/vehicles/${id}`, { method: "PUT", json: data }),
  deleteVehicle: (id) => request(`/api/vehicles/${id}`, { method: "DELETE" }),

  // Gate Events
  getEvents: (status = "", limit = 50, offset = 0) => request(`/api/events${qs({ limit, offset, status })}`),
  reviewEvent: (id, action, reviewedBy = "", notes = "", openBarrier = true) =>
    request(`/api/events/${id}/review`, {
      method: "POST",
      json: { action, reviewed_by: reviewedBy, notes, open_barrier: openBarrier },
    }),
  quickWhitelist: (id, data) => request(`/api/events/${id}/whitelist`, { method: "POST", json: data }),

  // Statistics
  getStats: () => request("/api/stats"),

  // Stream controls
  startStream: (sourceType = "demo", sourceUri = "") =>
    request("/api/stream/start", { method: "POST", json: { source_type: sourceType, source_uri: sourceUri } }),
  startRtspStream: (rtspUrl) =>
    request("/api/stream/start", { method: "POST", json: { source_type: "rtsp", source_uri: rtspUrl } }),
  stopStream: () => request("/api/stream/stop", { method: "POST" }),
  toggleGate: () => request("/api/stream/gate/toggle", { method: "POST" }),
  uploadVideo: (file) => {
    const formData = new FormData();
    formData.append("file", file);
    return request("/api/stream/upload", { method: "POST", body: formData });
  },

  // Inspection
  getSamples: () => request("/api/inspect/samples"),
  inspectImage: (file, imagePath = null) => {
    const formData = new FormData();
    if (file) {
      formData.append("file", file);
    } else if (imagePath) {
      formData.append("image_path", imagePath);
    }
    return request("/api/inspect/image", { method: "POST", body: formData });
  },

  // Visitor Passes
  getVisitorPasses: () => request("/api/visitors"),
  createVisitorPass: (data) => request("/api/visitors", { method: "POST", json: data }),
  revokeVisitorPass: (id) => request(`/api/visitors/${id}`, { method: "DELETE" }),
};

// Plate to show in the UI: the corrected (normalized) plate, falling back to raw OCR text
export const displayPlate = (evt) => (evt && (evt.normalized_plate || evt.plate_number)) || "";
// Raw OCR text, only when it differs from the corrected plate (shown as a hint)
export const rawOcrHint = (evt) =>
  evt && evt.plate_number && evt.normalized_plate && evt.plate_number !== evt.normalized_plate
    ? evt.plate_number
    : "";

export const API_BASE_URL = API_BASE;
