const apiBase = "/api/v1/businesses";
let csrfToken;

async function readJson(response) {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

async function refreshCsrf() {
  const response = await fetch("/api/v1/auth/csrf", {
    credentials: "same-origin",
    headers: { Accept: "application/json" },
  });
  const payload = await readJson(response);
  if (!response.ok || typeof payload?.csrf_token !== "string") {
    throw new Error(payload?.error?.message || "Secure access could not be initialized.");
  }
  csrfToken = payload.csrf_token;
}

async function request(path, { method = "GET", body, retryCsrf = true } = {}) {
  const headers = { Accept: "application/json" };
  if (method !== "GET") {
    if (!csrfToken) await refreshCsrf();
    headers["X-CSRFToken"] = csrfToken;
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(`${apiBase}${path}`, {
    method,
    credentials: "same-origin",
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const payload = await readJson(response);
  if (response.status === 400 && payload?.error?.code === "csrf_failed" && retryCsrf) {
    csrfToken = undefined;
    await refreshCsrf();
    return request(path, { method, body, retryCsrf: false });
  }
  if (!response.ok) {
    throw new Error(payload?.error?.message || "The request could not be completed.");
  }
  return payload;
}

export const recurringExpenseApi = {
  list: (businessId) => request(`/${encodeURIComponent(businessId)}/recurring-expenses`),
  create: (businessId, body) => request(
    `/${encodeURIComponent(businessId)}/recurring-expenses`,
    { method: "POST", body },
  ),
  generate: (businessId, scheduleId) => request(
    `/${encodeURIComponent(businessId)}/recurring-expenses/${encodeURIComponent(scheduleId)}/generate`,
    { method: "POST", body: {} },
  ),
  update: (businessId, scheduleId, body) => request(
    `/${encodeURIComponent(businessId)}/recurring-expenses/${encodeURIComponent(scheduleId)}`,
    { method: "PATCH", body },
  ),
};
