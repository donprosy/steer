const apiBase = "/api/v1/businesses";
let csrfToken;

async function json(response) {
  try { return await response.json(); } catch { return null; }
}

async function csrf() {
  const response = await fetch("/api/v1/auth/csrf", { credentials: "same-origin" });
  const payload = await json(response);
  if (!response.ok || !payload?.csrf_token) throw new Error("Secure access could not be initialized.");
  csrfToken = payload.csrf_token;
}

async function request(path, { method = "GET", body } = {}) {
  const headers = { Accept: "application/json" };
  if (method !== "GET") {
    if (!csrfToken) await csrf();
    headers["X-CSRFToken"] = csrfToken;
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(`${apiBase}${path}`, {
    method,
    credentials: "same-origin",
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const payload = await json(response);
  if (!response.ok) throw new Error(payload?.error?.message || "The request could not be completed.");
  return payload;
}

export const purchaseApi = {
  list: (businessId) => request(`/${encodeURIComponent(businessId)}/supplier-purchases`),
  create: (businessId, body) => request(`/${encodeURIComponent(businessId)}/supplier-purchases`, { method: "POST", body }),
  receive: (businessId, purchaseId) => request(`/${encodeURIComponent(businessId)}/supplier-purchases/${encodeURIComponent(purchaseId)}/receive`, { method: "POST", body: {} }),
  pay: (businessId, purchaseId, amount, payment_method = "cash") => request(`/${encodeURIComponent(businessId)}/supplier-purchases/${encodeURIComponent(purchaseId)}/payments`, { method: "POST", body: { amount, payment_method } }),
  cancel: (businessId, purchaseId, reason) => request(`/${encodeURIComponent(businessId)}/supplier-purchases/${encodeURIComponent(purchaseId)}/cancel`, { method: "POST", body: { reason } }),
};
