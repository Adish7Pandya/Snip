// Send requests through the Vite proxy and include the login cookie.
async function request(path, options = {}) {
  const headers = new Headers(options.headers || {});

  if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(path, {
    ...options,
    headers,
    credentials: "include",
  });
  const responseText = await response.text();
  let data = null;

  if (responseText) {
    try {
      data = JSON.parse(responseText);
    } catch {
      data = { detail: responseText };
    }
  }

  if (!response.ok) {
    const detail = data?.detail;
    const message = Array.isArray(detail)
      ? detail
          .map((item) => (typeof item === "string" ? item : item.msg))
          .filter(Boolean)
          .join("; ")
      : detail;
    const error = new Error(
      message || `Request failed with status ${response.status}`,
    );

    error.status = response.status;
    throw error;
  }

  return data;
}

function post(path, body, headers = {}) {
  return request(path, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });
}

export const signup = (details) => post("/auth/signup", details);
export const verifyOtp = (details) => post("/auth/otp/verify", details);
export const requestOtp = (email) => post("/auth/otp/request", { email });
export const login = (details) => post("/auth/login", details);
export const requestMagicLink = (email) =>
  post("/auth/magic/request", { email });
export const requestPasswordReset = (email) =>
  post("/auth/password/forgot", { email });
export const resetPassword = (details) =>
  post("/auth/password/reset", details);
export const getCurrentUser = () => request("/auth/me");
export const logout = () => post("/auth/logout", {});
export const getInvites = () => request("/admin/users");
export const inviteUser = (details) => post("/admin/users", details);
export const resendInvite = (userId) =>
  post(`/admin/users/${encodeURIComponent(userId)}/resend`, {});
export const getEmailLog = () => request("/admin/emails");
export const retryEmail = (emailId) =>
  post(`/admin/emails/${encodeURIComponent(emailId)}/retry`, {});
export const retryFailedEmails = () => post("/admin/emails/retry-failed", {});
export const previewInvite = (token) =>
  request(`/invites/${encodeURIComponent(token)}`);
export const acceptInvite = (token, password) =>
  post(`/invites/${encodeURIComponent(token)}/accept`, { password });
export const getWorkspaces = () => request("/workspaces");
export const createWorkspace = (details) => {
  if (typeof details === "string") {
    return post("/workspaces", { name: details, description: "", members: [] });
  }
  return post("/workspaces", {
    name: details.name,
    description: details.description || "",
    members: details.members || [],
  });
};
export const archiveWorkspace = (workspaceId) =>
  post(`/workspaces/${encodeURIComponent(workspaceId)}/archive`, {});
export const getWorkspaceMembers = (workspaceId) =>
  request(`/workspaces/${encodeURIComponent(workspaceId)}/members`);
export const addWorkspaceMember = (workspaceId, details) =>
  post(`/workspaces/${encodeURIComponent(workspaceId)}/members`, details);
export const updateWorkspaceMember = (workspaceId, userId, role) =>
  request(
    `/workspaces/${encodeURIComponent(workspaceId)}/members/${encodeURIComponent(userId)}`,
    { method: "PATCH", body: JSON.stringify({ role }) },
  );
export const removeWorkspaceMember = (workspaceId, userId) =>
  request(
    `/workspaces/${encodeURIComponent(workspaceId)}/members/${encodeURIComponent(userId)}`,
    { method: "DELETE" },
  );
export const getLinks = (workspaceId) =>
  request(`/links?workspace_id=${encodeURIComponent(workspaceId)}`);
export const getLink = (linkId) =>
  request(`/links/${encodeURIComponent(linkId)}`);
export const getSharedWithMe = () => request("/shared-with-me");
export const createLink = (details) => post("/links", details);
export const updateLink = (linkId, details) =>
  request(`/links/${encodeURIComponent(linkId)}`, {
    method: "PATCH",
    body: JSON.stringify(details),
  });
export const deleteLink = (linkId) =>
  request(`/links/${encodeURIComponent(linkId)}`, { method: "DELETE" });
export const getTrash = (workspaceId) =>
  request(`/links/trash?workspace_id=${encodeURIComponent(workspaceId)}`);
export const restoreLink = (linkId) =>
  post(`/links/${encodeURIComponent(linkId)}/restore`, {});
export const getShares = (linkId) =>
  request(`/links/${encodeURIComponent(linkId)}/shares`);
export const createReport = (details, idempotencyKey) =>
  post(
    "/reports",
    details,
    idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {},
  );
export const getReports = () => request("/reports");
export const reportDownloadUrl = (reportId) =>
  `/reports/${encodeURIComponent(reportId)}/download`;
export const getNotifications = () => request("/notifications");
export const markAllNotificationsRead = () =>
  post("/notifications/read-all", {});
export const updateNotificationPref = (details) =>
  request("/notifications/prefs", {
    method: "PUT",
    body: JSON.stringify(details),
  });
export const createShare = (linkId, details) =>
  post(`/links/${encodeURIComponent(linkId)}/shares`, details);
export const deleteShare = (linkId, userId) =>
  request(
    `/links/${encodeURIComponent(linkId)}/shares/${encodeURIComponent(userId)}`,
    { method: "DELETE" },
  );

export async function getQrImage(linkId, format) {
  const response = await fetch(
    `/links/${encodeURIComponent(linkId)}/qr.${format}`,
    { credentials: "include" },
  );
  if (!response.ok) {
    const body = await response.text();
    let detail = body;
    try {
      detail = JSON.parse(body)?.detail || body;
    } catch {
      // Response body may be plain text.
    }
    const error = new Error(
      detail || `Request failed with status ${response.status}`,
    );
    error.status = response.status;
    throw error;
  }
  return response.blob();
}

export function magicLogin(token) {
  return request(`/auth/magic?token=${encodeURIComponent(token)}`);
}

// Plain helpers for the newer screens.
export const get = (path) => request(path);
export const send = (method, path, body) =>
  request(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
