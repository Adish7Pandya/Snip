// Admin console: users, workspace and domain, audit log, email log (AC20), system health.
import { useState } from "react";
import { NavLink, Outlet, useNavigate, useOutletContext } from "react-router-dom";
import {
  get, getCurrentUser, getEmailLog, inviteUser, logout, requestPasswordReset, retryEmail,
  retryFailedEmails, send,
} from "../api.js";
import {
  Banner, Empty, Header, Message, Modal, Pill, ROLE_TONE, Stat, ago, formatDate, useAction, useLoad,
} from "./ui.jsx";

export default function ConsoleShell() {
  const navigate = useNavigate();
  const me = useLoad(getCurrentUser);
  if (!me.data) return <p className="p-8 text-sm text-slate-500">{me.error || "Loading…"}</p>;
  const user = me.data;
  const nav = [["users", "Users"], ["workspace", "Workspace & domain"], ["audit", "Audit log"], ["email", "Email log"], ["health", "System health"]];

  return (
    <div className="flex min-h-screen flex-col bg-[#f7f9fc] md:flex-row">
      <aside className="flex shrink-0 flex-col gap-4 bg-[#0f1429] p-4 text-slate-200 md:sticky md:top-0 md:h-screen md:w-60">
        <div>
          <div className="flex items-center gap-2">
            <span className="rounded-lg bg-indigo-600 px-2 py-1 text-sm font-bold text-white">s/</span>
            <span className="text-lg font-semibold text-white">snip</span>
          </div>
          <span className="pill mt-3 bg-white/10 text-indigo-200">ADMIN CONSOLE</span>
        </div>
        <nav className="flex gap-1 overflow-x-auto md:flex-col">
          {nav.map(([path, label]) => (
            <NavLink key={path} to={`/console/${path}`} className={({ isActive }) => `whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium ${isActive ? "bg-white/15 text-white" : "text-slate-300 hover:bg-white/5"}`}>
              {label}
            </NavLink>
          ))}
          <NavLink to="/app/workspaces" className="whitespace-nowrap rounded-lg px-3 py-2 text-sm text-slate-400">Open app →</NavLink>
        </nav>
        <div className="mt-auto text-sm">
          <p className="font-medium text-white">{user.name}</p>
          <p className="text-xs text-slate-400">Admin · @{user.domain}</p>
          <button type="button" className="mt-2 text-xs text-slate-300 underline" onClick={async () => { await logout().catch(() => {}); navigate("/login"); }}>Sign out</button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 p-5 md:p-8">
        {user.role === "admin" ? <Outlet context={user} /> : <Banner>403 · admin role required</Banner>}
      </main>
    </div>
  );
}

const STATUS = {
  active: ["green", "Active"], invited: ["indigo", "Invite sent"], expired: ["amber", "Invite expired"],
  revoked: ["red", "Invite revoked"], disabled: ["grey", "Disabled"],
};

export function Users() {
  const me = useOutletContext();
  const people = useLoad(() => get("/admin/people"), [], 5000);
  const [inviting, setInviting] = useState(false);
  const { run, message } = useAction();
  const rows = people.data || [];

  async function act(action, text) {
    await run(action, text);
    people.reload();
  }
  const resend = (person, text) => act(() => send("POST", `/admin/users/${person.id}/resend`, {}), text);

  return (
    <>
      <Header title="Users" subtitle={`Everyone at ${me.company_name} signs in with @${me.domain}`}>
        <button type="button" className="btn btn-primary" onClick={() => setInviting(true)}>+ Invite user</button>
      </Header>
      <Message message={message} />
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-5">
        {Object.entries(STATUS).map(([key, [, label]]) => <Stat key={key} label={label} value={rows.filter((r) => r.status === key).length} />)}
      </div>
      <div className="card overflow-x-auto !p-0">
        <table className="table">
          <thead><tr><th>User</th><th>Role</th><th>Status</th><th>Last sign-in</th><th /></tr></thead>
          <tbody>
            {rows.map((person) => (
              <tr key={person.id}>
                <td><b className="text-slate-900">{person.full_name}</b><br /><span className="text-slate-400">{person.email}</span></td>
                <td><Pill tone={ROLE_TONE[person.role]}>{person.role}</Pill></td>
                <td>
                  <Pill tone={STATUS[person.status][0]}>{STATUS[person.status][1]}</Pill>
                  {person.status === "invited" && <p className="mt-1 text-xs text-slate-400">expires {new Date(person.invite_expires_at).toLocaleString()}</p>}
                </td>
                <td>{ago(person.last_sign_in)}</td>
                <td className="space-x-2 whitespace-nowrap text-right">
                  {person.status === "invited" && (
                    <>
                      <button type="button" className="btn btn-plain btn-sm" onClick={() => resend(person, "New invite sent. The old link no longer works")}>Resend</button>
                      <button type="button" className="btn btn-danger btn-sm" onClick={() => act(() => send("POST", `/admin/users/${person.id}/revoke`, {}), "Invite revoked")}>Revoke</button>
                    </>
                  )}
                  {person.status === "expired" && <button type="button" className="btn btn-plain btn-sm" onClick={() => resend(person, "Invite sent again")}>Resend invite</button>}
                  {person.status === "revoked" && <button type="button" className="btn btn-plain btn-sm" onClick={() => resend(person, "Invited again")}>Invite again</button>}
                  {person.status === "active" && <button type="button" className="btn btn-plain btn-sm" onClick={() => act(() => requestPasswordReset(person.email), "Reset link sent")}>Send reset link</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {inviting && <InviteModal domain={me.domain} onClose={() => setInviting(false)} onDone={people.reload} />}
    </>
  );
}

function InviteModal({ domain, onClose, onDone }) {
  const [form, setForm] = useState({ full_name: "", email: "", role: "member", expires_hours: "24" });
  const { run, busy, message } = useAction();
  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value });

  async function submit(event) {
    event.preventDefault();
    if (await run(() => inviteUser({ ...form, expires_hours: Number(form.expires_hours) }))) {
      onDone();
      onClose();
    }
  }

  return (
    <Modal title="Invite user" subtitle={`Invites must use @${domain}. The link works once.`} onClose={onClose}>
      <Message message={message} />
      <form onSubmit={submit} className="space-y-3">
        <label className="block"><span className="label">Full name</span><input className="input" required value={form.full_name} onChange={set("full_name")} /></label>
        <label className="block"><span className="label">Work email</span><input className="input" type="email" required value={form.email} onChange={set("email")} placeholder={`name@${domain}`} /></label>
        <label className="block"><span className="label">Role</span>
          <select className="input" value={form.role} onChange={set("role")}>
            <option value="coordinator">Coordinator</option><option value="member">Member</option><option value="viewer">Viewer</option>
          </select>
        </label>
        <label className="block"><span className="label">Link expires after</span>
          <select className="input" value={form.expires_hours} onChange={set("expires_hours")}>
            <option value="24">24 hours</option><option value="48">48 hours</option><option value="168">7 days</option>
          </select>
        </label>
        <button type="submit" className="btn btn-primary" disabled={busy}>Send invite</button>
      </form>
    </Modal>
  );
}

export function Company() {
  const company = useLoad(() => get("/admin/company")).data;
  if (!company) return <p className="text-sm text-slate-500">Loading…</p>;
  return (
    <>
      <Header title="Workspace & domain" subtitle="One company per email domain" />
      <div className="card mb-4">
        <p className="label">Company</p><p className="text-lg font-semibold text-slate-900">{company.name}</p>
        <p className="label mt-3">Domain</p><p>@{company.domain} <Pill tone="green">Verified by email code</Pill></p>
        <p className="mt-3 text-sm text-slate-500">Created {formatDate(company.created_at)}</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Stat label="Users" value={company.users} />
        <Stat label="Workspaces" value={company.workspaces} />
        <Stat label="Links" value={company.links} />
      </div>
    </>
  );
}

export function Audit() {
  const audit = useLoad(() => get("/admin/audit"), [], 3000);
  const rows = audit.data || [];
  return (
    <>
      <Header title="Audit log" subtitle="One row per event, even when the message is delivered twice" />
      <div className="card overflow-x-auto !p-0">
        <table className="table">
          <thead><tr><th>When</th><th>Who</th><th>Action</th><th>Details</th><th>Event id</th></tr></thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <td className="whitespace-nowrap">{new Date(row.created_at).toLocaleString()}</td>
                <td>{row.actor || "—"}</td>
                <td><Pill tone="indigo">{row.action}</Pill></td>
                <td className="text-xs">{[row.details.link_title, row.details.shared_with_email].filter(Boolean).join(" → ")}</td>
                <td className="font-mono-code text-xs text-slate-400">{row.event_id}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!audit.loading && rows.length === 0 && <Empty>No events yet.</Empty>}
      </div>
    </>
  );
}

export function EmailLog() {
  const log = useLoad(getEmailLog, [], 2000);
  const { run, message } = useAction();
  const rows = log.data || [];
  const count = (status) => rows.filter((r) => r.status === status).length;
  const sent24h = rows.filter((r) => r.status === "sent" && Date.now() - new Date(r.updated_at) < 86400000).length;
  const nextTry = (row) => {
    if (row.status !== "retrying" || !row.next_attempt_at) return "—";
    return `in ${Math.max(0, Math.round((new Date(row.next_attempt_at) - Date.now()) / 1000))} s`;
  };

  async function act(action, text) {
    await run(action, text);
    log.reload();
  }

  return (
    <>
      <Header title="Email log" subtitle="Retries after 10 s, 1 min and 10 min, then email.dlq">
        <button type="button" className="btn btn-primary" disabled={!count("failed")} onClick={() => act(retryFailedEmails, "Failed emails queued again")}>Retry all failed</button>
      </Header>
      <Message message={message || (log.error && { ok: false, text: log.error })} />
      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <Stat label="Sent, last 24 h" value={sent24h} tone="text-green-700" />
        <Stat label="Retrying now" value={count("retrying")} tone="text-amber-600" />
        <Stat label="Failed" value={count("failed")} tone="text-red-600" />
      </div>
      <div className="card overflow-x-auto !p-0">
        <table className="table">
          <thead><tr><th>Template</th><th>To</th><th>Attempt</th><th>Last SMTP response</th><th>Next try</th><th>Status</th><th /></tr></thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <td className="font-mono-code text-xs">{row.template}</td>
                <td>{row.recipient}</td>
                <td>{row.attempt}/4</td>
                <td className="max-w-xs text-xs">{row.last_response}</td>
                <td className="whitespace-nowrap">{nextTry(row)}</td>
                <td><Pill tone={row.status === "sent" ? "green" : row.status === "failed" ? "red" : "amber"}>{row.status}</Pill></td>
                <td>{row.status === "failed" && <button type="button" className="btn btn-plain btn-sm" onClick={() => act(() => retryEmail(row.id), "Email queued again")}>Retry</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!log.loading && rows.length === 0 && <Empty>No emails yet.</Empty>}
      </div>
    </>
  );
}

export function Health() {
  const [samples, setSamples] = useState([]);
  const health = useLoad(async () => {
    const data = await get("/admin/health");
    const depth = data.queues.find((q) => q.name === "clicks.write")?.messages || 0;
    setSamples((old) => [...old.slice(-59), depth]);
    return data;
  }, [], 2000);
  const queues = health.data?.queues || [];
  const total = (key) => queues.reduce((sum, q) => sum + q[key], 0);
  const max = Math.max(1, ...samples);
  const down = queues.filter((q) => q.consumers === 0);

  return (
    <>
      <Header title="System health" subtitle="RabbitMQ queues, refreshed every 2 seconds" />
      <Message message={health.error && { ok: false, text: health.error }} />
      {down.length > 0 && <Banner>No worker is consuming: {down.map((q) => q.name).join(", ")}</Banner>}
      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <Stat label="Messages waiting" value={total("messages")} />
        <Stat label="Workers connected" value={total("consumers")} />
        <Stat label="Dead letters" value={total("dead")} tone={total("dead") ? "text-red-600" : "text-slate-900"} />
      </div>
      <section className="card mb-4">
        <h2 className="mb-2 font-semibold text-slate-900">clicks.write depth <span className="text-xs font-normal text-slate-400">last 2 minutes · peak {max}</span></h2>
        <div className="flex h-28 items-end gap-0.5 border-b border-slate-200">
          {samples.map((value, index) => <div key={index} title={`${value} messages`} className="flex-1 rounded-t bg-indigo-600" style={{ height: `${(value / max) * 100}%` }} />)}
        </div>
      </section>
      <div className="card overflow-x-auto !p-0">
        <table className="table">
          <thead><tr><th>Queue</th><th>Waiting</th><th>Workers</th><th>Dead letters</th></tr></thead>
          <tbody>
            {queues.map((q) => (
              <tr key={q.name}>
                <td className="font-mono-code text-xs">{q.name}</td>
                <td>{q.messages}</td>
                <td><Pill tone={q.consumers ? "green" : "red"}>{q.consumers}</Pill></td>
                <td>{q.dead}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
