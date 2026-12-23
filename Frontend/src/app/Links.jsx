// Screens: links (C3, M2, V2), link detail (C4, M3, M4, V3), share (C7, M5), redirect test and QR.
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  createLink, createShare, deleteLink, deleteShare, get, getLinks, getQrImage, getShares,
  getWorkspaceMembers, updateLink,
} from "../api.js";
import { useApp } from "./AppShell.jsx";
import {
  Banner, Empty, Header, Message, Modal, Pill, Stat, ago, errorText, formatDate, saveFile,
  shortUrl, useAction, useLoad,
} from "./ui.jsx";

const canEdit = (link, role, user) =>
  role === "coordinator" || (role === "member" && link.owner_id === user.id);

export function Links() {
  const { user, workspace, role } = useApp();
  const links = useLoad(() => (workspace ? getLinks(workspace.id) : []), [workspace?.id], 5000);
  const members = useLoad(() => (workspace ? getWorkspaceMembers(workspace.id) : []), [workspace?.id]).data || [];
  const [form, setForm] = useState({ destination: "", title: "", alias: "" });
  const [search, setSearch] = useState("");
  const [tab, setTab] = useState("all");
  const [selected, setSelected] = useState([]);
  const [editing, setEditing] = useState(null);
  const { run, busy, message } = useAction();

  useEffect(() => setSelected([]), [workspace?.id, tab]);

  if (!workspace) return <Banner>You are not in a workspace yet. Look at “Shared with me” for links shared with you.</Banner>;

  const all = links.data || [];
  const tabs =
    role === "coordinator" ? [["all", "All"], ["mine", "Created by me"], ["disabled", "Owner disabled"]]
      : role === "member" ? [["all", "All"], ["mine", "Mine"]] : [["all", "All"]];
  const rows = all.filter(
    (link) =>
      (tab !== "mine" || link.owner_id === user.id) &&
      (tab !== "disabled" || link.owner_disabled) &&
      `${link.code} ${link.title} ${link.destination}`.toLowerCase().includes(search.toLowerCase()),
  );
  const editable = rows.filter((link) => canEdit(link, role, user));
  const writer = role === "coordinator" || role === "member";
  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value });

  async function create(event) {
    event.preventDefault();
    const ok = await run(async () => {
      await createLink({
        workspace_id: workspace.id,
        destination: form.destination.trim(),
        title: form.title.trim(),
        alias: form.alias.trim() || null,
      });
    }, "Link created");
    if (ok) setForm({ destination: "", title: "", alias: "" });
    links.reload();
  }

  async function bulk(action, text) {
    await run(() => Promise.all(selected.map(action)), text);
    setSelected([]);
    links.reload();
  }

  async function remove(link) {
    await run(() => deleteLink(link.id), `Moved to Trash. snip.to/${link.code} now answers 410`);
    links.reload();
  }

  return (
    <>
      <Header title="Links" subtitle={workspace.name}>
        <input className="input !w-64" placeholder="Search links" value={search} onChange={(e) => setSearch(e.target.value)} />
        {role === "member" && <Link to="/app/trash" className="btn btn-plain">My trash</Link>}
      </Header>
      <Message message={message || (links.error && { ok: false, text: links.error })} />
      {!writer && <Banner>View only. You can open statistics and export CSV.</Banner>}
      {writer && (
        <form onSubmit={create} className="card mb-4">
          <div className="grid gap-3 lg:grid-cols-[2fr_1.2fr_1.2fr_auto]">
            <label><span className="label">Destination URL</span>
              <input className="input" required value={form.destination} onChange={set("destination")} placeholder="https://…" />
            </label>
            <label><span className="label">Title</span>
              <input className="input" value={form.title} onChange={set("title")} placeholder="Diwali playlist" />
            </label>
            <label><span className="label">Custom alias (optional)</span>
              <span className="flex items-center rounded-lg border border-slate-200">
                <span className="pl-3 text-sm text-slate-400">snip.to/</span>
                <input className="w-full rounded-lg px-1 py-2 text-sm outline-none" value={form.alias} onChange={set("alias")} placeholder="auto" />
              </span>
            </label>
            <button type="submit" className="btn btn-primary self-end" disabled={busy}>Create link</button>
          </div>
          <p className="mt-2 text-xs text-slate-400">
            {role === "member" ? "Custom aliases need at least 4 characters. " : "Coordinators may use short aliases of 1–3 characters. "}
            Letters, numbers and hyphens, up to 40.
          </p>
        </form>
      )}
      <div className="mb-3 flex gap-1">
        {tabs.map(([id, label]) => (
          <button key={id} type="button" onClick={() => setTab(id)} className={`rounded-lg px-3 py-1.5 text-sm font-medium ${tab === id ? "bg-indigo-50 text-indigo-800" : "text-slate-500"}`}>
            {label}
          </button>
        ))}
      </div>
      {selected.length > 0 && (
        <div className="mb-3 flex flex-wrap items-center gap-3 rounded-lg bg-slate-900 px-4 py-2 text-sm text-white">
          {selected.length} selected
          {role === "coordinator" && (
            <select
              className="input !w-52"
              value=""
              onChange={(e) => bulk((id) => updateLink(id, { owner_id: e.target.value }), "Owner changed")}
            >
              <option value="">Change owner…</option>
              {members.filter((m) => m.role !== "viewer").map((m) => <option key={m.id} value={m.id}>{m.full_name}</option>)}
            </select>
          )}
          <button type="button" className="btn btn-danger btn-sm" onClick={() => bulk(deleteLink, "Moved to Trash")}>Move to trash</button>
        </div>
      )}
      <div className="card overflow-x-auto !p-0">
        <table className="table">
          <thead>
            <tr>
              {writer && (
                <th><input type="checkbox" aria-label="Select all" checked={editable.length > 0 && selected.length === editable.length} onChange={(e) => setSelected(e.target.checked ? editable.map((l) => l.id) : [])} /></th>
              )}
              <th>Short link</th><th>Title &amp; destination</th><th>Owner</th><th>Clicks 30d</th><th />
            </tr>
          </thead>
          <tbody>
            {rows.map((link) => {
              const mine = link.owner_id === user.id;
              const allowed = canEdit(link, role, user);
              return (
                <tr key={link.id} className={role === "member" && mine ? "bg-green-50" : ""}>
                  {writer && (
                    <td><input type="checkbox" aria-label={`Select ${link.code}`} disabled={!allowed} checked={selected.includes(link.id)} onChange={(e) => setSelected(e.target.checked ? [...selected, link.id] : selected.filter((id) => id !== link.id))} /></td>
                  )}
                  <td><Link to={`/app/links/${link.id}`} className="font-mono-code font-medium text-indigo-700">snip.to/{link.code}</Link></td>
                  <td>
                    <p className="font-medium text-slate-900">{link.title || "Untitled"}</p>
                    <p className="max-w-xs truncate text-xs text-slate-400">{link.destination}</p>
                  </td>
                  <td className="whitespace-nowrap">
                    {link.owner_name} {mine && <Pill tone="green">you</Pill>} {link.owner_disabled && <Pill tone="red">disabled</Pill>}
                  </td>
                  <td>{link.clicks_30d}</td>
                  <td className="space-x-2 whitespace-nowrap text-right">
                    {allowed ? (
                      <>
                        {link.owner_disabled && role === "coordinator" && (
                          <button type="button" className="btn btn-plain btn-sm" onClick={async () => { await run(() => updateLink(link.id, { owner_id: user.id }), "Reassigned to you"); links.reload(); }}>Reassign</button>
                        )}
                        <button type="button" className="btn btn-plain btn-sm" onClick={() => setEditing(link)}>Edit</button>
                        <button type="button" className="btn btn-danger btn-sm" onClick={() => remove(link)}>Delete</button>
                      </>
                    ) : (
                      <span className="text-xs text-slate-400">View only</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {!links.loading && rows.length === 0 && <Empty>No links here.</Empty>}
      </div>
      {editing && <EditModal link={editing} onClose={() => setEditing(null)} onSaved={links.reload} />}
    </>
  );
}

function EditModal({ link, onClose, onSaved }) {
  const [title, setTitle] = useState(link.title);
  const [destination, setDestination] = useState(link.destination);
  const { run, busy, message } = useAction();

  async function save(event) {
    event.preventDefault();
    if (await run(() => updateLink(link.id, { title, destination }))) {
      onSaved();
      onClose();
    }
  }

  return (
    <Modal title={`Edit snip.to/${link.code}`} subtitle="The short link never changes, so printed QR codes keep working." onClose={onClose}>
      <Message message={message} />
      <form onSubmit={save} className="space-y-3">
        <label className="block"><span className="label">Title</span><input className="input" value={title} onChange={(e) => setTitle(e.target.value)} /></label>
        <label className="block"><span className="label">Destination URL</span><input className="input" required value={destination} onChange={(e) => setDestination(e.target.value)} /></label>
        <button type="submit" className="btn btn-primary" disabled={busy}>Save</button>
      </form>
    </Modal>
  );
}

function BarChart({ days }) {
  const max = Math.max(1, ...days.map((d) => d.clicks));
  return (
    <div>
      <p className="mb-1 text-right text-xs text-slate-400">peak {max}</p>
      <div className="flex h-36 items-end gap-0.5 border-b border-slate-200">
        {days.map((d) => (
          <div key={d.day} title={`${formatDate(d.day)}: ${d.clicks} clicks`} className="flex-1 rounded-t bg-indigo-600 hover:bg-indigo-800" style={{ height: `${(d.clicks / max) * 100}%`, minHeight: d.clicks ? 2 : 0 }} />
        ))}
      </div>
      <div className="mt-1 flex justify-between text-xs text-slate-400">
        <span>{formatDate(days[0].day)}</span><span>{formatDate(days[days.length - 1].day)}</span>
      </div>
    </div>
  );
}

export function LinkDetail() {
  const { id } = useParams();
  const { user } = useApp();
  const navigate = useNavigate();
  const stats = useLoad(() => get(`/links/${id}/stats`), [id], 4000);
  const [modal, setModal] = useState("");
  const { run, message } = useAction();
  const link = stats.data?.link;
  const role = link?.my_role || "";
  const editor = link ? canEdit(link, role, user) : false;
  const members = useLoad(() => (link && role ? getWorkspaceMembers(link.workspace_id) : []), [link?.workspace_id, role]).data || [];
  const shares = useLoad(() => (editor ? getShares(id) : []), [id, editor]);

  if (stats.error && !stats.data) {
    return (
      <div className="card text-center">
        <h1 className="text-xl font-semibold text-slate-900">This link doesn't exist</h1>
        <p className="mt-2 text-sm text-slate-500">{stats.error}. It was deleted, never shared with you, or your access ended.</p>
        <Link className="btn btn-primary mt-4" to="/app/links">Back to links</Link>
      </div>
    );
  }
  if (!link) return <p className="text-sm text-slate-500">Loading…</p>;
  const data = stats.data;

  return (
    <>
      <Link to="/app/links" className="text-sm text-slate-500">← Links</Link>
      <Header title={`snip.to/${link.code}`} subtitle={`${link.title} · ${link.workspace_name} · owner ${link.owner_name}`}>
        {editor && <button type="button" className="btn btn-primary" onClick={() => setModal("share")}>Share stats</button>}
        <a className="btn btn-plain" href={`/links/${id}/clicks.csv`}>Export CSV</a>
        {role === "coordinator" && (
          <select
            className="input !w-44"
            value=""
            onChange={async (e) => { await run(() => updateLink(id, { owner_id: e.target.value }), "Owner changed"); stats.reload(); }}
          >
            <option value="">Change owner…</option>
            {members.filter((m) => m.role !== "viewer").map((m) => <option key={m.id} value={m.id}>{m.full_name}</option>)}
          </select>
        )}
        {editor && <button type="button" className="btn btn-plain" onClick={() => setModal("edit")}>Edit</button>}
        {editor && (
          <button type="button" className="btn btn-danger" onClick={async () => { if (await run(() => deleteLink(id))) navigate("/app/trash"); }}>Delete</button>
        )}
      </Header>
      <Message message={message} />
      {role === "coordinator" && link.owner_id !== user.id && (
        <Banner>You can edit this link because you coordinate {link.workspace_name}. It belongs to {link.owner_name}.</Banner>
      )}
      {!editor && <Banner>View only — only {link.owner_name} or a coordinator can change this link.</Banner>}
      <p className="mb-4 break-all text-sm text-slate-500">Goes to <a className="text-indigo-700" href={link.destination} target="_blank" rel="noreferrer">{link.destination}</a></p>

      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <Stat label="Clicks, last 30 days" value={data.clicks_30d} />
        <Stat label="Unique visitors" value={data.unique_visitors} />
        <Stat label="Top source" value={data.top_source || "—"} />
      </div>
      <section className="card mb-4">
        <h2 className="mb-2 font-semibold text-slate-900">Clicks per day</h2>
        <BarChart days={data.per_day} />
      </section>

      <QrPanel link={link} />

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="card">
          <h2 className="mb-3 font-semibold text-slate-900">Who can see this link</h2>
          <p className="label">Option A · workspace access</p>
          {members.length === 0 && <p className="text-sm text-slate-400">Only people in the workspace.</p>}
          {members.map((m) => (
            <p key={m.id} className="flex justify-between py-1 text-sm"><span>{m.full_name}</span><span className="capitalize text-slate-400">{m.role}</span></p>
          ))}
          {editor && (
            <>
              <p className="label mt-4">Option B · shared individually</p>
              {shares.data?.length === 0 && <p className="text-sm text-slate-400">Nobody yet.</p>}
              {(shares.data || []).map((share) => (
                <ShareRow key={share.user_id} share={share} onRemove={async () => { await run(() => deleteShare(id, share.user_id), "Share removed"); shares.reload(); }} />
              ))}
            </>
          )}
        </section>
        <section className="card">
          <h2 className="mb-3 font-semibold text-slate-900">Activity</h2>
          {data.activity.map((item, index) => (
            <p key={index} className="flex justify-between gap-3 py-1.5 text-sm"><span>{item.text}</span><span className="whitespace-nowrap text-slate-400">{ago(item.at)}</span></p>
          ))}
        </section>
      </div>

      {modal === "edit" && <EditModal link={link} onClose={() => setModal("")} onSaved={stats.reload} />}
      {modal === "share" && <ShareModal link={link} onClose={() => { setModal(""); shares.reload(); stats.reload(); }} />}
    </>
  );
}

function ShareRow({ share, onRemove }) {
  return (
    <div className="flex items-center justify-between gap-2 py-1.5 text-sm">
      <span>{share.full_name} <span className="text-slate-400">· {share.ends ? `until ${formatDate(share.ends)}` : "no end date"}</span></span>
      <button type="button" className="btn btn-danger btn-sm" onClick={onRemove}>Remove</button>
    </div>
  );
}

function blockedReason(person) {
  if (person.status === "invited") return "Has not accepted the invite";
  if (person.status === "disabled") return "Account disabled";
  if (person.role !== "viewer") return "Add Members to the workspace instead";
  return "";
}

function ShareModal({ link, onClose }) {
  const people = useLoad(() => get("/people")).data || [];
  const shares = useLoad(() => getShares(link.id), [link.id]);
  const [search, setSearch] = useState("");
  const [days, setDays] = useState("30");
  const { run, message } = useAction();

  const rows = people.filter((p) => `${p.full_name} ${p.email}`.toLowerCase().includes(search.toLowerCase()));

  async function share(person) {
    await run(() => createShare(link.id, { email: person.email, days: days === "never" ? null : Number(days) }), `Shared with ${person.full_name}`);
    shares.reload();
  }

  return (
    <Modal wide title={`Share stats for snip.to/${link.code}`} subtitle="Viewers see this one link and its statistics. They cannot change it." onClose={onClose}>
      <Message message={message} />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <input className="input flex-1" placeholder="Search people" value={search} onChange={(e) => setSearch(e.target.value)} />
        <label className="flex items-center gap-2 text-sm text-slate-500">Access ends
          <select className="input !w-36" value={days} onChange={(e) => setDays(e.target.value)}>
            <option value="7">In 7 days</option>
            <option value="30">In 30 days</option>
            <option value="never">Never</option>
          </select>
        </label>
      </div>
      <div className="max-h-64 overflow-y-auto rounded-lg border border-slate-100">
        {rows.map((person) => {
          const reason = blockedReason(person);
          return (
            <button key={person.id} type="button" onClick={() => share(person)} className={`flex w-full items-center justify-between gap-3 border-b border-slate-50 px-3 py-2 text-left text-sm hover:bg-slate-50 ${reason ? "text-slate-300" : "text-slate-800"}`}>
              <span>{person.full_name} <span className="text-slate-400">{person.email}</span></span>
              <span className={`text-xs ${reason ? "text-slate-400" : "font-medium text-indigo-700"}`}>{reason || "Share"}</span>
            </button>
          );
        })}
      </div>
      <p className="label mt-4">Already shared with</p>
      {shares.data?.length === 0 && <p className="text-sm text-slate-400">Nobody yet.</p>}
      {(shares.data || []).map((item) => (
        <ShareRow key={item.user_id} share={item} onRemove={async () => { await run(() => deleteShare(link.id, item.user_id), "Share removed"); shares.reload(); }} />
      ))}
    </Modal>
  );
}

function QrPanel({ link }) {
  const [image, setImage] = useState("");
  const [problem, setProblem] = useState("");
  const [trace, setTrace] = useState(null);
  const [big, setBig] = useState(false);
  const [copied, setCopied] = useState(false);
  const { run, message } = useAction();

  useEffect(() => {
    let url = "";
    let cancelled = false;
    getQrImage(link.id, "svg")
      .then((blob) => {
        if (cancelled) return;
        url = URL.createObjectURL(blob);
        setImage(url);
      })
      .catch((error) => !cancelled && setProblem(errorText(error)));
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [link.id]);

  const download = (format) => run(async () => saveFile(await getQrImage(link.id, format), `snip-${link.code}.${format}`));

  async function copy() {
    await navigator.clipboard.writeText(shortUrl(link.code));
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <section className="card mb-4">
      <h2 className="mb-3 font-semibold text-slate-900">QR code and redirect</h2>
      <Message message={message} />
      <div className="flex flex-wrap items-start gap-5">
        {image ? <img src={image} alt={`QR code for ${link.code}`} className="h-36 w-36 rounded-lg border border-slate-200" /> : <p className="w-36 text-xs text-slate-400">{problem || "Loading QR…"}</p>}
        <div className="min-w-0 flex-1 space-y-3">
          <p className="break-all font-mono-code text-sm">{shortUrl(link.code)}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn-plain btn-sm" onClick={() => download("png")}>QR as PNG</button>
            <button type="button" className="btn btn-plain btn-sm" onClick={() => download("svg")}>QR as SVG</button>
            <button type="button" className="btn btn-plain btn-sm" onClick={copy}>{copied ? "Copied" : "Copy link"}</button>
            <button type="button" className="btn btn-plain btn-sm" onClick={() => setBig(true)} disabled={!image}>Big QR for print</button>
            <a className="btn btn-plain btn-sm" href={shortUrl(`${link.code}+`)} target="_blank" rel="noreferrer">Preview page (+)</a>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => run(async () => setTrace((await get(`/links/${link.id}/test-redirect`)).steps))}>Test the redirect</button>
          </div>
          {trace && (
            <ol className="rounded-lg bg-slate-900 p-3 font-mono-code text-xs text-slate-100">
              {trace.map((step, index) => <li key={index} className="break-all"><span className="text-slate-400">{step.ms} ms</span> {step.text}</li>)}
            </ol>
          )}
        </div>
      </div>
      {big && (
        <Modal wide title="Print QR" onClose={() => setBig(false)}>
          <div className="print-area flex flex-col items-center gap-3 bg-white p-6">
            <img src={image} alt="" className="w-full max-w-md" />
            <p className="font-mono-code text-2xl">snip.to/{link.code}</p>
          </div>
          <button type="button" className="btn btn-primary" onClick={() => window.print()}>Print</button>
        </Modal>
      )}
    </section>
  );
}
