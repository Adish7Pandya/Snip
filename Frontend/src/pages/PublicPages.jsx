import { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  CheckCircle2,
  Link2Off,
  Loader2,
  Trash2,
} from "lucide-react";
import { acceptInvite, previewInvite } from "../api.js";
import PasswordField from "../components/PasswordField.jsx";
import PasswordRequirements from "../components/PasswordRequirements.jsx";
import Alert from "../components/Alert.jsx";
import AuthLayout from "../components/AuthLayout.jsx";
import Button from "../components/Button.jsx";

export function InviteAcceptPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const token = params.get("token") || "";
  const [invite, setInvite] = useState(null);
  const [message, setMessage] = useState(token ? "" : "This is an invalid link");
  const [password, setPassword] = useState("");
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) return undefined;
    let cancelled = false;
    previewInvite(token)
      .then((data) => !cancelled && setInvite(data))
      .catch((error) => !cancelled && setMessage(error.message));
    return () => {
      cancelled = true;
    };
  }, [token]);

  async function submit(event) {
    event.preventDefault();
    setFormError("");
    setBusy(true);
    try {
      await acceptInvite(token, password);
      navigate("/home", { replace: true });
    } catch (error) {
      if (error.status === 410) setMessage(error.message);
      else setFormError(error.message);
    } finally {
      setBusy(false);
    }
  }

  if (message) {
    return (
      <AuthLayout title={message} subtitle="Invite links work once and only for a limited time.">
        <Link to="/login" className="snip-btn snip-btn-secondary w-full">Go to sign in</Link>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout
      title={invite ? `Join ${invite.company_name}` : "Checking your invite…"}
      subtitle={invite ? `You were invited as ${invite.role}. Set a password to finish.` : ""}
    >
      {invite && (
        <form onSubmit={submit} className="space-y-4">
          <Alert type="success">
            <span className="inline-flex items-center gap-1.5 font-medium">
              <CheckCircle2 size={15} aria-hidden="true" />
              {invite.email} · email verified
            </span>
          </Alert>
          <Alert type="error">{formError}</Alert>
          <PasswordField id="invite-password" label="Password" placeholder="At least 12 characters" required minLength={12} maxLength={72} value={password} onChange={(e) => setPassword(e.target.value)} />
          <PasswordRequirements password={password} email={invite.email} />
          <Button type="submit" fullWidth busy={busy}>Set password and sign in</Button>
        </form>
      )}
    </AuthLayout>
  );
}

export function PublicPreviewPage() {
  const { code = "" } = useParams();
  useEffect(() => {
    const base = import.meta.env.VITE_SHORT_LINK_BASE_URL || "http://localhost:8000";
    window.location.replace(`${base}/${encodeURIComponent(code)}+`);
  }, [code]);
  return <p className="p-8 text-sm">Opening preview…</p>;
}

export function PublicErrorPage({ expired = false }) {
  const Icon = expired ? Trash2 : Link2Off;

  return (
    <AuthLayout
      title={expired ? "This link was turned off" : "This link does not exist"}
      subtitle={
        expired
          ? "The owner moved this short link to Trash. It may come back if restored within 30 days."
          : "This short link could not be found. Check the spelling and try again."
      }
    >
      <div className="space-y-5">
        <div className="snip-card-inner flex items-center gap-3">
          <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-[var(--r-control)] bg-[var(--jet-black)] text-[var(--light-cyan)]">
            <Icon size={18} strokeWidth={1.75} aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <p className="font-mono-code text-xs font-medium text-[var(--jet-black)]">
              {expired ? "HTTP 410 Gone" : "HTTP 404 Not Found"}
            </p>
            <p className="mt-0.5 text-xs text-[var(--blue-slate)]">
              {expired
                ? "Redirects stop immediately when a link is moved to Trash."
                : "Responses for unknown links are never cached."}
            </p>
          </div>
        </div>
        <Link to="/login" className="snip-btn snip-btn-primary w-full">
          Go to Snip
        </Link>
      </div>
    </AuthLayout>
  );
}
