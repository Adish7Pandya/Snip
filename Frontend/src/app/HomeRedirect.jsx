import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { getCurrentUser, getWorkspaces } from "../api.js";

// After sign-in, send each role to its first screen.
export default function HomeRedirect() {
  const navigate = useNavigate();
  useEffect(() => {
    let cancelled = false;
    async function go() {
      try {
        const user = await getCurrentUser();
        let path = "/app/workspaces";
        if (user.role === "admin") path = "/console/users";
        else if (user.role === "viewer" && (await getWorkspaces()).length === 0) path = "/app/shared";
        if (!cancelled) navigate(path, { replace: true });
      } catch {
        if (!cancelled) navigate("/login", { replace: true });
      }
    }
    go();
    return () => {
      cancelled = true;
    };
  }, [navigate]);
  return <p className="p-8 text-sm text-slate-500">Loading…</p>;
}
