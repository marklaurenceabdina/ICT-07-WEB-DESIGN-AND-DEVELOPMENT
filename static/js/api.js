import { csrfToken } from "./csrf.js";

export async function apiFetch(url, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});

  headers.set("Accept", "application/json");

  if (!["GET", "HEAD"].includes(method)) {
    headers.set("X-CSRFToken", csrfToken());
  }

  if (
    options.body &&
    !(options.body instanceof FormData) &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(url, {
    ...options,
    method,
    headers,
    credentials: "same-origin",
  });

  let payload = null;
  if (response.status !== 204) {
    try {
      payload = await response.json();
    } catch {
      payload = { detail: response.statusText };
    }
  }

  if (!response.ok) {
    const message =
      typeof payload === "object" && payload && payload.detail
        ? payload.detail
        : "Request failed";
    const error = new Error(message);
    error.status = response.status;
    error.payload = payload;
    throw error;
  }

  return payload;
}
