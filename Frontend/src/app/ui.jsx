// Small shared pieces used by every screen after sign-in.
import { useCallback, useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { useNavigate } from "react-router-dom";

export const SHORT_BASE =
  (import.meta.env.VITE_SHORT_LINK_BASE_URL || "http://localhost:8000").replace(/\/$/, "");

export const shortUrl = (code) => `${SHORT_BASE}/${code}`;

export function errorText(error) {
  return error.status ? `${error.status} · ${error.message}` : error.message;
}

/** Load data, optionally refreshing every few seconds. */
export function useLoad(loader, deps = [], interval = 0) {
  const [state, setState] = useState({ data: null, error: "", loading: true });
  const navigate = useNavigate();
  const loaderRef = useRef(loader);
  loaderRef.current = loader;
  const latest = useRef(0);

  const reload = useCallback(async () => {
    const run = ++latest.current;
    try {
      const data = await loaderRef.current();
      // A slower, older request must not overwrite a newer one.
      if (run === latest.current) setState({ data, error: "", loading: false });
    } catch (error) {
      if (error.status === 401) navigate("/login", { replace: true });
      else if (run === latest.current) {
        setState((old) => ({ ...old, error: errorText(error), loading: false }));
      }
    }
  }, [navigate]);

  useEffect(() => {
    setState({ data: null, error: "", loading: true });
    reload();
    const timer = interval ? setInterval(reload, interval) : null;
    return () => {
      latest.current += 1;
      if (timer) clearInterval(timer);
    };
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps

  return { ...state, reload };
}

/** Run an action and keep its success or error message. */
export function useAction() {
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);
  const run = useCallback(async (action, success) => {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      if (success) setMessage({ ok: true, text: success });
      return true;
    } catch (error) {
      setMessage({ ok: false, text: errorText(error) });
      return false;
    } finally {
      setBusy(false);
    }
  }, []);
  return { run, busy, message, setMessage };
}

export function Message({ message }) {
  if (!message) return null;
  const tone = message.ok
    ? "border-green-200 bg-green-50 text-green-800"
    : "border-red-200 bg-red-50 text-red-700";
  return (
    <div role="status" className={`mb-4 rounded-lg border px-4 py-2.5 text-sm ${tone}`}>
      {message.text}
    </div>
  );
}

export function Banner({ children }) {
  return (
    <div className="mb-4 rounded-lg border border-indigo-100 bg-indigo-50 px-4 py-2.5 text-sm text-indigo-900">
      {children}
    </div>
  );
}

export function Header({ title, subtitle, children }) {
  return (
    <header className="mb-5 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
      </div>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </header>
  );
}

export function Empty({ children }) {
  return <p className="px-4 py-8 text-center text-sm text-slate-400">{children}</p>;
}

export function Stat({ label, value, tone = "text-slate-900" }) {
  return (
    <div className="card">
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className={`mt-1 text-2xl font-semibold ${tone}`}>{value}</p>
    </div>
  );
}

const TONES = {
  indigo: "bg-indigo-100 text-indigo-800",
  green: "bg-green-100 text-green-800",
  amber: "bg-amber-100 text-amber-800",
  red: "bg-red-100 text-red-700",
  grey: "bg-slate-100 text-slate-600",
};

export function Pill({ tone = "grey", children }) {
  return <span className={`pill ${TONES[tone]}`}>{children}</span>;
}

export const ROLE_TONE = { admin: "indigo", coordinator: "indigo", member: "green", viewer: "grey" };

export function Modal({ title, subtitle, onClose, wide, children }) {
  useEffect(() => {
    const onKey = (event) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
      onClick={(event) => event.target === event.currentTarget && onClose()}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={`max-h-[92vh] w-full overflow-y-auto rounded-2xl bg-white p-6 ${wide ? "max-w-2xl" : "max-w-md"}`}
      >
        <div className="mb-4 flex items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
            {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
          </div>
          <button type="button" onClick={onClose} aria-label="Close" className="text-slate-400 hover:text-slate-700">
            <X size={18} />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function formatDate(value) {
  return value
    ? new Date(value).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })
    : "—";
}

export function ago(value) {
  if (!value) return "Never";
  const minutes = Math.max(0, Math.round((Date.now() - new Date(value)) / 60000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 1440) return `${Math.round(minutes / 60)} h ago`;
  return `${Math.round(minutes / 1440)} days ago`;
}

export const daysUntil = (value) => Math.ceil((new Date(value) - Date.now()) / 86400000);

export function saveFile(blob, name) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = name;
  anchor.click();
  URL.revokeObjectURL(url);
}
