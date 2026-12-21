import { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  ExternalLink,
  Link2Off,
  Loader2,
  Trash2,
} from "lucide-react";
import { acceptInvite } from "../api.js";
import Alert from "../components/Alert.jsx";
import AuthLayout from "../components/AuthLayout.jsx";
import Button from "../components/Button.jsx";
import CustomShortLinkBox from "../components/CustomShortLinkBox.jsx";

export function InviteAcceptPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const token = params.get("token") || "";
  const [status, setStatus] = useState("loading");
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (!token) {
      setStatus("error");
      setMessage("Invite token is missing. Ask your admin for a fresh invite link.");
      return;
    }

    let cancelled = false;
    acceptInvite(token)
      .then(() => {
        if (!cancelled) {
          setStatus("ok");
        }
      })
      .catch((error) => {
        if (!cancelled) {
          setStatus("error");
          setMessage(
            error.message || "This invite link is no longer valid. Ask your admin to resend.",
          );
        }
      });

    return () => {
      cancelled = true;
    };
  }, [token]);

  return (
    <AuthLayout
      title={
        status === "loading"
          ? "Accepting invite"
          : status === "ok"
            ? "Welcome to Snip"
            : "Invite unavailable"
      }
      subtitle={
        status === "loading"
          ? "Verifying your one-time invite link."
          : status === "ok"
            ? "Your email is verified and your session is active."
            : "This link cannot be used."
      }
    >
      {status === "loading" && (
        <div className="flex items-center justify-center gap-2.5 py-6 text-sm text-[var(--blue-slate)]">
          <Loader2 size={18} strokeWidth={1.75} className="animate-spin" aria-hidden="true" />
          <span>Checking invite link...</span>
        </div>
      )}

      {status === "ok" && (
        <div className="space-y-4">
          <Alert type="success">
            <span className="inline-flex items-center gap-1.5 font-medium">
              <CheckCircle2 size={15} strokeWidth={1.75} aria-hidden="true" />
              Account verified. You are signed in.
            </span>
          </Alert>
          <Button fullWidth onClick={() => navigate("/home")}>
            <span>Go to workspace</span>
            <ArrowRight size={15} strokeWidth={1.75} aria-hidden="true" />
          </Button>
        </div>
      )}

      {status === "error" && (
        <div className="space-y-4">
          <Alert type="error">
            <span className="inline-flex items-center gap-1.5">
              <AlertCircle size={15} strokeWidth={1.75} aria-hidden="true" />
              {message}
            </span>
          </Alert>
          <Link to="/login" className="snip-btn snip-btn-secondary w-full">
            Back to sign in
          </Link>
        </div>
      )}
    </AuthLayout>
  );
}

export function PublicPreviewPage() {
  const { code = "" } = useParams();

  return (
    <AuthLayout
      title={`snip.to/${code}+`}
      subtitle="Link preview is not yet available from the backend API."
      footer={
        <Link to="/login" className="font-medium text-[var(--jet-black)] hover:underline">
          Go to Snip
        </Link>
      }
    >
      <div className="space-y-4">
        <CustomShortLinkBox
          prefix="snip.to/"
          value={code}
          readOnly
          showCopy
          ariaLabel="Short link preview"
        />
        <Alert type="info">
          Opening this short code directly redirects through the backend server when active.
        </Alert>
        <a
          href={`/${encodeURIComponent(code)}`}
          className="snip-btn snip-btn-primary w-full"
        >
          <span>Continue to destination</span>
          <ExternalLink size={15} strokeWidth={1.75} aria-hidden="true" />
        </a>
      </div>
    </AuthLayout>
  );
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
