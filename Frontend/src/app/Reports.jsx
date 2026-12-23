// Screens: reports (Q5) and notifications (Q6).
import { useState } from "react";
import { createReport, get, getReports, markAllNotificationsRead, reportDownloadUrl, send } from "../api.js";
import { useApp } from "./AppShell.jsx";
import {
  Banner, Empty, Header, Message, Pill, ago, daysUntil, formatDate, useAction, useLoad,
} from "./ui.jsx";

const isoDay = (offset) => new Date(Date.now() - offset * 86400000).toISOString().slice(0, 10);

export function Reports() {
  const { workspaces, workspace } = useApp();
  const reports = useLoad(getReports, [], 2000);
  const [form, setForm] = useState({ workspace_id: "", date_from: isoDay(30), date_to: isoDay(0), file_format: "pdf" });
  const [emailMe, setEmailMe] = useState(true);
  const { run, busy, message } = useAction();
  const workspaceId = form.workspace_id || workspace?.id || "";
  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value });
  const nameOf = (id) => workspaces.find((w) => w.id === id)?.name || "Workspace";

  async function build(details) {
    await run(async () => {
      await send("PUT", "/notifications/prefs", { event_type: "report.ready", in_app: true, email: emailMe });
      await createReport(details, crypto.randomUUID());
    }, "202 Accepted · report queued");
    reports.reload();
  }

  const rows = reports.data || [];
  return (
    <>
      <Header title="Reports" subtitle="Reports are built in the background. You can leave this page." />
      <Message message={message} />
      {!workspace ? <Banner>You need a workspace to build a report.</Banner> : (
        <form
          className="card mb-4 grid items-end gap-3 md:grid-cols-5"
          onSubmit={(event) => { event.preventDefault(); build({ ...form, workspace_id: workspaceId }); }}
        >
          <label><span className="label">Workspace</span>
            <select className="input" value={workspaceId} onChange={set("workspace_id")}>
              {workspaces.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
            </select>
          </label>
          <label><span className="label">From</span><input type="date" className="input" required value={form.date_from} onChange={set("date_from")} /></label>
          <label><span className="label">To</span><input type="date" className="input" required value={form.date_to} onChange={set("date_to")} /></label>
          <label><span className="label">Format</span>
            <select className="input" value={form.file_format} onChange={set("file_format")}>
              <option value="pdf">PDF — charts + tables</option>
              <option value="csv">CSV</option>
            </select>
          </label>
          <button type="submit" className="btn btn-primary" disabled={busy}>New report</button>
          <label className="flex items-center gap-2 text-sm text-slate-600 md:col-span-5">
            <input type="checkbox" checked={emailMe} onChange={(e) => setEmailMe(e.target.checked)} /> Email me when ready
          </label>
        </form>
      )}
      <div className="card overflow-x-auto !p-0">
        <h2 className="px-4 py-3 font-semibold text-slate-900">Recent reports</h2>
        <table className="table">
          <thead><tr><th>Workspace</th><th>Range</th><th>Format</th><th>Requested</th><th>Status</th><th /></tr></thead>
          <tbody>
            {rows.map((report) => {
              const expired = report.status === "ready" && new Date(report.expires_at) < new Date();
              return (
                <tr key={report.id}>
                  <td>{nameOf(report.workspace_id)}</td>
                  <td>{formatDate(report.date_from)} – {formatDate(report.date_to)}</td>
                  <td className="uppercase">{report.file_format}</td>
                  <td>{ago(report.created_at)}</td>
                  <td>
                    {report.status === "running" && (
                      <div className="w-32">
                        <Pill tone="indigo">Running {report.progress}%</Pill>
                        <div className="mt-1 h-1.5 rounded bg-slate-100"><div className="h-1.5 rounded bg-indigo-600" style={{ width: `${report.progress}%` }} /></div>
                      </div>
                    )}
                    {report.status === "queued" && <Pill tone="amber">Queued</Pill>}
                    {report.status === "ready" && <Pill tone={expired ? "grey" : "green"}>{expired ? "Expired" : "Ready"}</Pill>}
                    {report.status === "failed" && <Pill tone="red">Failed</Pill>}
                    {report.error && <p className="mt-1 max-w-xs text-xs text-slate-400">{report.error}</p>}
                  </td>
                  <td className="whitespace-nowrap text-right">
                    {report.status === "ready" && (
                      <>
                        <a className="btn btn-plain btn-sm" href={reportDownloadUrl(report.id)}>Download</a>
                        <span className="ml-2 text-xs text-slate-400">{expired ? "410 Gone" : `expires in ${daysUntil(report.expires_at)} days`}</span>
                      </>
                    )}
                    {report.status === "failed" && (
                      <button type="button" className="btn btn-plain btn-sm" onClick={() => build({ workspace_id: report.workspace_id, date_from: report.date_from, date_to: report.date_to, file_format: report.file_format })}>Try again</button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {!reports.loading && rows.length === 0 && <Empty>No reports yet.</Empty>}
      </div>
    </>
  );
}

const PREFS = [
  ["report.ready", "Report ready"],
  ["link.shared", "Link shared with me"],
  ["link.spike", "Traffic spike"],
  ["link.changed", "My links changed"],
  ["access.ending", "Access or invite ending"],
];

export function Notifications() {
  const list = useLoad(() => get("/notifications"), [], 3000);
  const prefs = useLoad(() => get("/notifications/prefs"));
  const { run, message } = useAction();
  const items = list.data?.items || [];
  const today = new Date().toDateString();
  const groups = [
    ["Today", items.filter((i) => new Date(i.created_at).toDateString() === today)],
    ["Earlier", items.filter((i) => new Date(i.created_at).toDateString() !== today)],
  ];
  const prefOf = (type) => (prefs.data || []).find((p) => p.event_type === type) || { in_app: true, email: true };

  async function toggle(type, field) {
    const current = prefOf(type);
    await run(() => send("PUT", "/notifications/prefs", { event_type: type, in_app: current.in_app, email: current.email, [field]: !current[field] }), "Preference saved");
    prefs.reload();
  }

  return (
    <>
      <Header title="Notifications" subtitle={`${list.data?.unread_count || 0} unread`}>
        <button type="button" className="btn btn-plain" onClick={async () => { await run(markAllNotificationsRead); list.reload(); }}>Mark all as read</button>
      </Header>
      <Message message={message} />
      <div className="grid gap-4 lg:grid-cols-[1fr_380px]">
        <div>
          {items.length === 0 && <div className="card"><Empty>No notifications yet.</Empty></div>}
          {groups.map(([label, group]) => group.length > 0 && (
            <section key={label} className="mb-4">
              <p className="label uppercase">{label}</p>
              {group.map((item) => (
                <div key={item.id} className={`card mb-2 !p-4 ${item.read_at ? "" : "!border-indigo-200 !bg-indigo-50"}`}>
                  <div className="flex justify-between gap-3">
                    <b className="text-sm text-slate-900">{item.title}</b>
                    <span className="whitespace-nowrap text-xs text-slate-400">{ago(item.created_at)}</span>
                  </div>
                  <p className="mt-1 text-sm text-slate-600">{item.body}</p>
                  {item.type === "report.ready" && item.link?.startsWith("/reports/") && <a className="text-sm font-medium text-indigo-700" href={item.link}>Download</a>}
                </div>
              ))}
            </section>
          ))}
        </div>
        <section className="card h-fit !p-0">
          <h2 className="px-4 py-3 font-semibold text-slate-900">Where to tell me</h2>
          <table className="table">
            <thead><tr><th>Event</th><th>In app</th><th>Email</th></tr></thead>
            <tbody>
              {PREFS.map(([type, label]) => (
                <tr key={type}>
                  <td>{label}</td>
                  {["in_app", "email"].map((field) => (
                    <td key={field}><input type="checkbox" aria-label={`${label} ${field}`} checked={prefOf(type)[field]} onChange={() => toggle(type, field)} /></td>
                  ))}
                </tr>
              ))}
              <tr><td>Sign-in codes and resets</td><td><input type="checkbox" checked disabled /></td><td><input type="checkbox" checked disabled /> <span className="text-xs text-slate-400">always on</span></td></tr>
            </tbody>
          </table>
        </section>
      </div>
    </>
  );
}
