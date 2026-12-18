// Thin fetch wrapper: JWT header, error normalisation, 401 handling.
const BASE = import.meta.env.VITE_API_BASE || "";

let accessToken = null;
let onUnauthorized = () => {};

export const setToken = (t) => { accessToken = t; };
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn; };

export class ApiError extends Error {
  constructor(status, message, data) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

function toMessage(detail) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((e) => {
        const field = (e.loc || []).filter((p) => p !== "body").join(".");
        return `${field ? field + ": " : ""}${String(e.msg || "").replace(/^Value error, /, "")}`;
      })
      .join("; ");
  }
  return "Request failed";
}

export async function api(path, { method = "GET", json, form, voteToken, auth = true } = {}) {
  const headers = {};
  let body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  } else if (form) {
    body = form; // browser sets multipart boundary
  }
  if (auth && accessToken) headers.Authorization = `Bearer ${accessToken}`;
  if (voteToken) headers["X-Vote-Token"] = voteToken;

  let res;
  try {
    res = await fetch(`${BASE}${path}`, { method, headers, body });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Check your connection and try again.");
  }
  if (res.status === 204) return null;
  let data = null;
  try { data = await res.json(); } catch { /* non-JSON body */ }
  if (!res.ok) {
    if (res.status === 401 && auth && accessToken) onUnauthorized();
    const msg = res.status === 429
      ? "Too many attempts. Please wait a moment and try again."
      : toMessage(data?.detail);
    throw new ApiError(res.status, msg, data);
  }
  return data;
}

export const assetUrl = (p) => (p ? (p.startsWith("http") ? p : `${BASE}${p}`) : null);

export const fmtDate = (d) =>
  d ? new Date(d).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "-";

export const newRequestId = () =>
  (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}${Math.random().toString(16).slice(2)}`).replace(/-/g, "");
