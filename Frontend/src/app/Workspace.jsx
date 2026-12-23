// Screens: workspaces (C1, M1, V1), new workspace (C2), people (C6), trash (C5), shared with me (V4).
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  addWorkspaceMember, archiveWorkspace, createWorkspace, deleteShare, get, getLinks,
  getSharedWithMe, getShares, getTrash, getWorkspaceMembers, removeWorkspaceMember,
  restoreLink, updateWorkspaceMember,
} from "../api.js";
import { useApp } from "./AppShell.jsx";
import {
  Banner, Empty, Header, Message, Pill, ROLE_TONE, ago, formatDate, useAction, useLoad,
} from "./ui.jsx";

export function Workspaces() {
  const { user, workspaces, pick, reload } = useApp();
  const navigate = useNavigate();
  const { run, message } = useAction();
  const canCreate = ["coordinator", "admin"].includes(user.role);

  function open(id, path) {
    pick(id);
    navigate(path);
  }

  return (
    <>
      <Header title="Workspaces" subtitle={`Campaigns and teams at ${user.company_name}`}>
        {canCreate && <Link to="/app/workspaces/new" className="btn btn-primary">+ New workspace</Link>}
      </Header>
      <Message message={message} />
      {user.role === "member" && (
        <Banner>
          You're in {workspaces.length} of {user.company_name}'s workspaces. Only coordinators create
          workspaces — ask your coordinator if you need a new one.
        </Banner>
      )}
      {user.role === "viewer" && (
        <Banner>View only. You can open links and download click data, but not change anything.</Banner>
      )}
      {workspaces.length === 0 && <div className="card"><Empty>You are not in any workspace yet.</Empty></div>}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {workspaces.map((item) => (
          <div key={item.id} className="card flex flex-col">
            <div className="flex items-start justify-between gap-2">
              <button type="button" onClick={() => open(item.id, "/app/links")} className="text-left text-base font-semibold text-slate-900 hover:text-indigo-700">
                {item.name}
              </button>
              <Pill tone={ROLE_TONE[item.role]}>{item.role}</Pill>
            </div>
            <p className="mt-1 flex-1 text-sm text-slate-500">{item.description || "No description"}</p>
            <p className="mt-3 text-sm text-slate-600">{item.links_count} links · {item.people_count} people</p>
            <div className="mt-3 flex items-center justify-between text-sm">
              <button type="button" className="font-medium text-indigo-700" onClick={() => open(item.id, item.role === "coordinator" ? "/app/people" : "/app/links")}>
                {item.role === "coordinator" ? "Manage people →" : "Open links →"}
              </button>
              {item.role === "coordinator" && (
                <button
                  type="button"
                  className="text-xs text-slate-400 hover:text-red-600"
                  onClick={() => window.confirm(`Archive ${item.name}?`) && run(async () => { await archiveWorkspace(item.id); await reload(); }, "Workspace archived")}
                >
                  Archive
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </>
  );
}

export function NewWorkspace() {
  const { user, pick, reload } = useApp();
  const navigate = useNavigate();
  const people = useLoad(() => get("/people")).data || [];
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [search, setSearch] = useState("");
  const [chosen, setChosen] = useState([]);
  const { run, busy, message } = useAction();

  const matches = people.filter(
    (person) =>
      search &&
      person.status === "active" &&
      ["member", "viewer"].includes(person.role) &&
      !chosen.some((item) => item.email === person.email) &&
      `${person.full_name} ${person.email}`.toLowerCase().includes(search.toLowerCase()),
  );

  async function submit(event) {
    event.preventDefault();
    await run(async () => {
      const created = await createWorkspace({
        name: name.trim(),
        description: description.trim(),
        members: chosen.map(({ email, role }) => ({ email, role })),
      });
      await reload();
      pick(created.id);
      navigate("/app/links");
    });
  }

  if (!["coordinator", "admin"].includes(user.role)) {
    return <Banner>Only coordinators create workspaces.</Banner>;
  }

  return (
    <>
      <Header title="New workspace" subtitle="Group the links of one campaign or team" />
      <Message message={message} />
      <div className="grid gap-4 lg:grid-cols-[1fr_300px]">
        <form onSubmit={submit} className="card space-y-4">
          <label className="block"><span className="label">Name</span>
            <input className="input" required value={name} onChange={(e) => setName(e.target.value)} placeholder="Diwali Campaign 2026" />
          </label>
          <label className="block"><span className="label">Description</span>
            <textarea className="input" rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
          </label>
          <div>
            <span className="label">People</span>
            <input className="input" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search by name or email" />
            {matches.map((person) => (
              <button
                key={person.id}
                type="button"
                className="mt-1 block w-full rounded-lg border border-slate-100 px-3 py-2 text-left text-sm hover:bg-slate-50"
                onClick={() => { setChosen([...chosen, { ...person, role: person.role }]); setSearch(""); }}
              >
                {person.full_name} <span className="text-slate-400">{person.email}</span>
              </button>
            ))}
            {chosen.map((person) => (
              <div key={person.id} className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-50 px-3 py-2 text-sm">
                <span>{person.full_name} <span className="text-slate-400">{person.email}</span></span>
                <span className="flex items-center gap-2">
                  <Segmented value={person.role} onChange={(role) => setChosen(chosen.map((item) => (item.id === person.id ? { ...item, role } : item)))} />
                  <button type="button" aria-label="Remove" className="text-slate-400" onClick={() => setChosen(chosen.filter((item) => item.id !== person.id))}>×</button>
                </span>
              </div>
            ))}
          </div>
          <div className="flex gap-2">
            <button type="submit" className="btn btn-primary" disabled={busy}>Create workspace</button>
            <Link to="/app/workspaces" className="btn btn-plain">Cancel</Link>
          </div>
        </form>
        <aside className="card h-fit space-y-3 text-sm text-slate-600">
          <h3 className="font-semibold text-slate-900">Who can do what here</h3>
          <p><b>Coordinator</b> — manages people, edits and deletes every link, shares links.</p>
          <p><b>Member</b> — creates links; edits and deletes only their own.</p>
          <p><b>Viewer</b> — sees links and click data. Cannot change anything.</p>
        </aside>
      </div>
    </>
  );
}

function Segmented({ value, onChange, disabled }) {
  return (
    <span className="inline-flex rounded-lg border border-slate-200 bg-white p-0.5">
      {["member", "viewer"].map((role) => (
        <button
          key={role}
          type="button"
          disabled={disabled}
          onClick={() => role !== value && onChange(role)}
          className={`rounded-md px-2.5 py-1 text-xs font-medium capitalize ${value === role ? "bg-indigo-700 text-white" : "text-slate-500"}`}
        >
          {role}
        </button>
      ))}
    </span>
  );
}

export function People() {
  const { workspace, role, reload: reloadShell } = useApp();
  const [email, setEmail] = useState("");
  const [newRole, setNewRole] = useState("member");
  const { run, message } = useAction();
  const members = useLoad(() => (workspace ? getWorkspaceMembers(workspace.id) : []), [workspace?.id]);
  const company = useLoad(() => get("/people")).data || [];
  // Single-link shares of every link in this workspace, grouped by person.
  const shared = useLoad(async () => {
    if (!workspace || role !== "coordinator") return [];
    const links = await getLinks(workspace.id);
    const lists = await Promise.all(links.map(async (link) => (await getShares(link.id)).map((share) => ({ ...share, link }))));
    const byUser = {};
    lists.flat().forEach((share) => {
      byUser[share.user_id] ||= { ...share, links: [] };
      byUser[share.user_id].links.push(share.link);
    });
    return Object.values(byUser);
  }, [workspace?.id, role]);

  if (!workspace) return <Banner>Create a workspace first.</Banner>;
  const coordinator = role === "coordinator";
  const list = members.data || [];
  const addable = company.filter(
    (person) => person.status === "active" && ["member", "viewer"].includes(person.role) && !list.some((item) => item.id === person.id),
  );

  async function change(action, text) {
    await run(action, text);
    await Promise.all([members.reload(), shared.reload(), reloadShell()]);
  }

  return (
    <>
      <Header title="People" subtitle={workspace.name} />
      <Message message={message} />
      <section className="card mb-5 !p-0">
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <h2 className="font-semibold text-slate-900">Workspace access <Pill tone="indigo">Option A</Pill></h2>
          {coordinator && (
            <form
              className="flex flex-wrap gap-2"
              onSubmit={(event) => {
                event.preventDefault();
                change(() => addWorkspaceMember(workspace.id, { email, role: newRole }), "Added to the workspace").then(() => setEmail(""));
              }}
            >
              <select className="input !w-56" required value={email} onChange={(e) => setEmail(e.target.value)}>
                <option value="">Add a person…</option>
                {addable.map((person) => <option key={person.id} value={person.email}>{person.full_name} ({person.role})</option>)}
              </select>
              <select className="input !w-28" value={newRole} onChange={(e) => setNewRole(e.target.value)}>
                <option value="member">Member</option>
                <option value="viewer">Viewer</option>
              </select>
              <button type="submit" className="btn btn-primary">Add</button>
            </form>
          )}
        </div>
        <div className="overflow-x-auto">
          <table className="table">
            <thead><tr><th>Person</th><th>Role here</th><th /></tr></thead>
            <tbody>
              {list.map((person) => (
                <tr key={person.id}>
                  <td><b className="text-slate-900">{person.full_name}</b><br /><span className="text-slate-400">{person.email}</span></td>
                  <td>
                    {person.role === "coordinator" || !coordinator ? (
                      <Pill tone={ROLE_TONE[person.role]}>{person.role}</Pill>
                    ) : (
                      <Segmented value={person.role} onChange={(next) => change(() => updateWorkspaceMember(workspace.id, person.id, next), "Role updated")} />
                    )}
                  </td>
                  <td className="text-right">
                    {coordinator && (person.role === "coordinator" ? (
                      <span className="text-xs text-slate-400">Can't remove</span>
                    ) : (
                      <button type="button" className="btn btn-danger btn-sm" onClick={() => change(() => removeWorkspaceMember(workspace.id, person.id), "Removed from the workspace")}>Remove</button>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      {coordinator && (
        <section className="card !p-0">
          <h2 className="px-4 py-3 font-semibold text-slate-900">Shared individual links <Pill tone="indigo">Option B</Pill></h2>
          {shared.data?.length === 0 && <Empty>No single-link shares.</Empty>}
          <div className="overflow-x-auto">
            <table className="table">
              <tbody>
                {(shared.data || []).map((person) => (
                  <tr key={person.user_id}>
                    <td><b className="text-slate-900">{person.full_name}</b><br /><span className="text-slate-400">{person.email}</span></td>
                    <td>{person.links.map((link) => <Link key={link.id} className="mr-2 text-indigo-700" to={`/app/links/${link.id}`}>snip.to/{link.code}</Link>)}</td>
                    <td className="space-x-2 whitespace-nowrap text-right">
                      {!list.some((item) => item.id === person.user_id) && (
                        <button type="button" className="btn btn-plain btn-sm" onClick={() => change(() => addWorkspaceMember(workspace.id, { email: person.email, role: "viewer" }), "Added as Viewer")}>Add to workspace</button>
                      )}
                      <button type="button" className="btn btn-danger btn-sm" onClick={() => change(() => Promise.all(person.links.map((link) => deleteShare(link.id, person.user_id))), "Shares removed")}>Remove shares</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}

export function Trash() {
  const { user, workspace, role } = useApp();
  const { run, message } = useAction();
  const trash = useLoad(() => (workspace ? getTrash(workspace.id) : []), [workspace?.id]);
  if (!workspace) return <Banner>No workspace yet.</Banner>;
  const rows = trash.data || [];

  return (
    <>
      <Header title="Trash" subtitle={`${workspace.name} · deleted links answer 410 and can be restored for 30 days`} />
      <Message message={message || (trash.error && { ok: false, text: trash.error })} />
      <div className="card overflow-x-auto !p-0">
        <table className="table">
          <thead><tr><th>Short link</th><th>Title</th><th>Owner</th><th>Deleted by</th><th>Erased in</th><th /></tr></thead>
          <tbody>
            {rows.map((link) => {
              const left = Math.max(0, 30 - Math.floor((Date.now() - new Date(link.deleted_at)) / 86400000));
              const canRestore = role === "coordinator" || (role === "member" && link.owner_id === user.id);
              return (
                <tr key={link.id}>
                  <td className="font-mono-code">snip.to/{link.code}</td>
                  <td>{link.title}</td>
                  <td>{link.owner_name}</td>
                  <td>{link.deleted_by_name || "—"} · {ago(link.deleted_at)}</td>
                  <td><Pill tone={left < 7 ? "red" : "amber"}>{left} days left</Pill></td>
                  <td className="text-right">
                    <button
                      type="button"
                      className="btn btn-plain btn-sm"
                      disabled={!canRestore}
                      onClick={async () => { await run(() => restoreLink(link.id), `Restored. snip.to/${link.code} redirects again`); trash.reload(); }}
                    >
                      Restore
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {!trash.loading && rows.length === 0 && <Empty>Trash is empty.</Empty>}
      </div>
    </>
  );
}

export function SharedWithMe() {
  const shared = useLoad(getSharedWithMe);
  const rows = shared.data || [];
  return (
    <>
      <Header title="Shared with me" subtitle="Single links that someone shared with you" />
      <Banner>View only. You see the statistics of these links, nothing else in their workspaces.</Banner>
      <div className="card overflow-x-auto !p-0">
        <table className="table">
          <thead><tr><th>Short link</th><th>Title</th><th>Workspace</th><th>Shared by</th><th>Access until</th><th>Clicks 30d</th><th /></tr></thead>
          <tbody>
            {rows.map((link) => (
              <tr key={link.id}>
                <td><Link className="font-mono-code text-indigo-700" to={`/app/links/${link.id}`}>snip.to/{link.code}</Link></td>
                <td>{link.title}</td>
                <td>{link.workspace_name}</td>
                <td>{link.shared_by} · {formatDate(link.shared_at)}</td>
                <td>{link.access_ends ? formatDate(link.access_ends) : "no end date"}</td>
                <td>{link.clicks_30d}</td>
                <td><a className="btn btn-plain btn-sm" href={`/links/${link.id}/clicks.csv`}>Export CSV</a></td>
              </tr>
            ))}
          </tbody>
        </table>
        {!shared.loading && rows.length === 0 && <Empty>Nothing is shared with you right now.</Empty>}
      </div>
    </>
  );
}
