import { createContext, useContext, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { get, getCurrentUser, getWorkspaces, logout } from "../api.js";
import { Pill, ROLE_TONE, useLoad } from "./ui.jsx";

const AppContext = createContext(null);
export const useApp = () => useContext(AppContext);

export default function AppShell() {
  const navigate = useNavigate();
  const location = useLocation();
  const [chosen, setChosen] = useState(localStorage.getItem("snip.workspace") || "");
  const { data, error, reload } = useLoad(async () => {
    const [user, workspaces] = await Promise.all([getCurrentUser(), getWorkspaces()]);
    return { user, workspaces };
  });
  const unread = useLoad(() => get("/notifications"), [location.pathname], 5000).data?.unread_count;

  if (!data) return <p className="p-8 text-sm text-slate-500">{error || "Loading…"}</p>;

  const { user, workspaces } = data;
  const workspace =
    workspaces.find((item) => item.id === chosen) ||
    workspaces.find((item) => item.name === "Diwali Campaign 2026") ||
    workspaces[0] ||
    null;
  const role = workspace?.role || "";

  function pick(id) {
    localStorage.setItem("snip.workspace", id);
    setChosen(id);
  }

  async function signOut() {
    try {
      await logout();
    } finally {
      navigate("/login", { replace: true });
    }
  }

  const viewer = user.role === "viewer";
  const nav = [
    ["workspaces", "Workspaces"],
    ["links", "Links"],
    viewer && ["shared", "Shared with me"],
    (role === "coordinator") && ["people", "People"],
    !viewer && ["trash", "Trash"],
    ["reports", "Reports"],
    ["notifications", "Notifications"],
  ].filter(Boolean);

  return (
    <AppContext.Provider value={{ user, workspaces, workspace, role, pick, reload }}>
      <div className="flex min-h-screen flex-col bg-[#f7f9fc] md:flex-row">
        <aside className="flex shrink-0 flex-col gap-4 border-slate-200 bg-white p-4 md:sticky md:top-0 md:h-screen md:w-60 md:border-r">
          <div>
            <div className="flex items-center gap-2">
              <span className="rounded-lg bg-indigo-700 px-2 py-1 text-sm font-bold text-white">s/</span>
              <span className="text-lg font-semibold text-slate-900">snip</span>
            </div>
            <p className="mt-2 text-xs text-slate-500">{user.company_name} · @{user.domain}</p>
          </div>
          {workspace && (
            <label className="block">
              <span className="label uppercase tracking-wide">Workspace</span>
              <select className="input font-medium" value={workspace.id} onChange={(event) => pick(event.target.value)}>
                {workspaces.map((item) => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </select>
            </label>
          )}
          <nav className="flex gap-1 overflow-x-auto md:flex-col">
            {nav.map(([path, label]) => (
              <NavLink
                key={path}
                to={`/app/${path}`}
                className={({ isActive }) =>
                  `flex items-center justify-between gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium ${
                    isActive ? "bg-indigo-50 text-indigo-800" : "text-slate-600 hover:bg-slate-50"
                  }`
                }
              >
                {label}
                {path === "notifications" && unread > 0 && (
                  <span className="pill bg-indigo-700 text-white">{unread}</span>
                )}
              </NavLink>
            ))}
            {user.role === "admin" && (
              <NavLink to="/console/users" className="whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium text-slate-600">
                Admin console →
              </NavLink>
            )}
          </nav>
          <div className="mt-auto border-t border-slate-100 pt-3">
            <p className="text-sm font-medium text-slate-900">{user.name}</p>
            <div className="mt-1 flex items-center justify-between">
              <Pill tone={ROLE_TONE[user.role]}>{user.role[0].toUpperCase() + user.role.slice(1)}</Pill>
              <button type="button" onClick={signOut} className="text-xs text-slate-500 hover:text-slate-900">Sign out</button>
            </div>
          </div>
        </aside>
        <main className="min-w-0 flex-1 p-5 md:p-8">
          <Outlet />
        </main>
      </div>
    </AppContext.Provider>
  );
}
