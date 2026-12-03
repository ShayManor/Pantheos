// Auth plumbing: auth.jsx installs a token getter and a 401 handler once
// Firebase is up. With the gate off both stay null and requests go out bare.
let getToken = null;
let onAuthFailure = null;
export const setTokenProvider = (fn) => { getToken = fn; };
export const setOnAuthFailure = (fn) => { onAuthFailure = fn; };

async function authHeaders() {
  let t = null;
  try {
    t = getToken ? await getToken() : null;
  } catch {
    // A refresh that cannot complete (revoked session, hard network failure)
    // is an auth failure: route it where a 401 goes, so the user lands back on
    // sign-in instead of a screen of failing requests.
    onAuthFailure?.();
  }
  return t ? { Authorization: `Bearer ${t}` } : {};
}

async function req(method, url, body) {
  const opts = { method, headers: await authHeaders() };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  if (res.status === 401) onAuthFailure?.();
  if (!res.ok) {
    const err = new Error(`${method} ${url} → ${res.status}`);
    err.status = res.status;
    throw err;
  }
  const ct = res.headers.get("content-type") || "";
  return ct.includes("application/json") ? res.json() : res.text();
}

// Parse an SSE-style body (frames separated by \n\n; `event:`/`data:` lines)
// and dispatch to handler callbacks. Used by ticketRunStream.
async function streamSSE(res, h) {
  if (!res.ok || !res.body) { h.onError?.({ message: `HTTP ${res.status}` }); return; }
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let sep;
    while ((sep = buf.indexOf("\n\n")) !== -1) {
      const frame = buf.slice(0, sep); buf = buf.slice(sep + 2);
      let ev = null, data = null;
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) ev = line.slice(6).trim();
        else if (line.startsWith("data:")) data = line.slice(5).trim();
      }
      if (!data) continue;
      const p = JSON.parse(data);
      if (ev === "reasoning") h.onReasoning?.(p.delta);
      else if (ev === "text") h.onText?.(p.delta);
      else if (ev === "tool") h.onTool?.(p);
      else if (ev === "done") h.onDone?.(p);
      else if (ev === "error") h.onError?.(p);
    }
  }
}

const qs = (o) => {
  const p = Object.entries(o).filter(([, v]) => v !== undefined && v !== null)
    .map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
  return p ? `?${p}` : "";
};

export const api = {
  tickets: () => req("GET", "/api/tickets"),
  createTicket: (data) => req("POST", "/api/tickets", data),
  areas: () => req("GET", "/api/areas"),
  projects: () => req("GET", "/api/projects"),
  hosts: () => req("GET", "/api/hosts"),
  containers: () => req("GET", "/api/containers"),
  containerMetrics: (id) => req("GET", `/api/containers/${id}/metrics`),
  containerLogs: (id, { before, mode, limit } = {}) =>
    req("GET", `/api/containers/${id}/logs${qs({ before, mode, limit })}`),
  containerLogRange: (id, from, to) =>
    req("GET", `/api/containers/${id}/logs/range${qs({ from, to })}`),
  usage: (project) => req("GET", `/api/monitor/usage${qs({ project })}`),
  errseries: () => req("GET", "/api/monitor/errseries"),
  analytics: (site, range) => req("GET", `/api/analytics/${site}${qs({ range })}`),
  analyticsUser: (site, id) => req("GET", `/api/analytics/${site}/users/${encodeURIComponent(id)}`),
  authMe: () => req("GET", "/api/auth/me"),

  launch: (id) => req("POST", `/api/tickets/${id}/launch`),
  ticketRunStream: async (id, h) => {
    const res = await fetch(`/api/tickets/${id}/run/stream`, { headers: await authHeaders() });
    if (res.status === 401) onAuthFailure?.();
    await streamSSE(res, h);
  },
  ticketRuns: (id) => req("GET", `/api/tickets/${id}/runs`),
  setLife: (id, life) => req("PATCH", `/api/tickets/${id}`, { life }),
  deleteTicket: (id) => req("DELETE", `/api/tickets/${id}`),

  getAreaContext: (id) => req("GET", `/api/areas/${id}/context`),
  setAreaContext: (id, context) => req("PUT", `/api/areas/${id}/context`, { context }),
  getProjectContext: (key) => req("GET", `/api/projects/${key}/context`),
  setProjectContext: (key, context) => req("PUT", `/api/projects/${key}/context`, { context }),

  delphiContext: () => req("GET", "/api/delphi/context"),
  createSession: (title) => req("POST", "/api/delphi/sessions", { title }),
  listSessions: () => req("GET", "/api/delphi/sessions"),
  getSession: (id) => req("GET", `/api/delphi/sessions/${id}`),
  deleteSession: (id) => req("DELETE", `/api/delphi/sessions/${id}`),
  enqueueChat: (sessionId, text, model) =>
    req("POST", "/api/delphi/chat", { session_id: sessionId, text, model }),
  cancelMessage: (id) => req("DELETE", `/api/delphi/messages/${id}`),
  draftTicket: (ctx) => req("POST", "/api/delphi/draft_ticket", ctx),
  addConnector: (name, url, token) => req("POST", "/api/delphi/connectors", { name, url, token }),
  toggleConnector: (id, on) => req("PATCH", `/api/delphi/connectors/${id}`, { on }),
  deleteConnector: (id) => req("DELETE", `/api/delphi/connectors/${id}`),
  addSkill: (name) => req("POST", "/api/delphi/skills", { name }),
  toggleSkill: (id, on) => req("PATCH", `/api/delphi/skills/${id}`, { on }),
  deleteSkill: (id) => req("DELETE", `/api/delphi/skills/${id}`),
};
