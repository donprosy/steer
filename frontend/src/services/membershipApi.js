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

export const membershipApi = {
  list: (businessId) => request(`/${encodeURIComponent(businessId)}/members`),
  invite: (businessId, email, role) => request(`/${encodeURIComponent(businessId)}/members/invitations`, { method: "POST", body: { email, role } }),
  resend: (businessId, invitationId) => request(`/${encodeURIComponent(businessId)}/members/invitations/${encodeURIComponent(invitationId)}/resend`, { method: "POST", body: {} }),
  revoke: (businessId, invitationId) => request(`/${encodeURIComponent(businessId)}/members/invitations/${encodeURIComponent(invitationId)}/revoke`, { method: "POST", body: {} }),
  update: (businessId, membershipId, body) => request(`/${encodeURIComponent(businessId)}/members/${encodeURIComponent(membershipId)}`, { method: "PATCH", body }),
  acceptInvitation: (token) => request("/invitations/accept", { method: "POST", body: { token } }),
};
