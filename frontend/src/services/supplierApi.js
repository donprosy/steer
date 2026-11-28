const apiBase = "/api/v1/businesses";
let csrfToken;

export class SupplierApiError extends Error {
  constructor(message, status, code) {
    super(message);
    this.name = "SupplierApiError";
    this.status = status;
    this.code = code;
  }
}

async function readResponse(response) {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

async function refreshCsrfToken() {
  const response = await fetch("/api/v1/auth/csrf", {
    credentials: "same-origin",
    headers: { Accept: "application/json" },
  });
  const payload = await readResponse(response);
  if (!response.ok || typeof payload?.csrf_token !== "string") {
    throw new SupplierApiError(payload?.error?.message || "Could not initialize secure access.", response.status);
  }
  csrfToken = payload.csrf_token;
}

async function request(path, { method = "GET", body, retryCsrf = true } = {}) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET") {
    if (!csrfToken) await refreshCsrfToken();
    headers["X-CSRFToken"] = csrfToken;
  }
  const response = await fetch(`${apiBase}${path}`, {
    method,
    credentials: "same-origin",
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const payload = await readResponse(response);
  if (response.status === 400 && payload?.error?.code === "csrf_failed" && retryCsrf) {
    csrfToken = undefined;
    await refreshCsrfToken();
    return request(path, { method, body, retryCsrf: false });
  }
  if (!response.ok) {
    throw new SupplierApiError(
      payload?.error?.message || "The request could not be completed.",
      response.status,
      payload?.error?.code,
    );
  }
  return payload;
}

export const supplierApi = {
  list(businessId, { page = 1, perPage = 25, query = "", status = "active" } = {}) {
    const search = new URLSearchParams({
      page: String(page),
      per_page: String(perPage),
      q: query,
      status,
    });
    return request(`/${encodeURIComponent(businessId)}/suppliers?${search}`);
  },
  get(businessId, supplierId) {
    return request(`/${encodeURIComponent(businessId)}/suppliers/${encodeURIComponent(supplierId)}`);
  },
  create(businessId, supplier) {
    return request(`/${encodeURIComponent(businessId)}/suppliers`, { method: "POST", body: supplier });
  },
  update(businessId, supplierId, supplier) {
    return request(`/${encodeURIComponent(businessId)}/suppliers/${encodeURIComponent(supplierId)}`, {
      method: "PATCH",
      body: supplier,
    });
  },
  remove(businessId, supplierId) {
    return request(`/${encodeURIComponent(businessId)}/suppliers/${encodeURIComponent(supplierId)}`, {
      method: "DELETE",
      body: {},
    });
  },
  restore(businessId, supplierId) {
    return request(
      `/${encodeURIComponent(businessId)}/suppliers/${encodeURIComponent(supplierId)}/restore`,
      { method: "POST", body: {} },
    );
  },
};
