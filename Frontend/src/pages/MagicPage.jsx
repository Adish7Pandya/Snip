import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { magicLogin } from "../api.js";
import Alert from "../components/Alert.jsx";
import AuthLayout from "../components/AuthLayout.jsx";

function MagicPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const token = params.get("token") || "";
  const [error, setError] = useState("");
  // A sign-in link works only once, so remember the request and never send it twice.
  const signIn = useRef(null);

  useEffect(() => {
    if (!token) {
      setError("Sign-in token is missing. Request a new magic link.");
      return;
    }

    let cancelled = false;
    // React runs effects twice in development; the second run reuses the first request.
    if (signIn.current?.token !== token) {
      signIn.current = { token, promise: magicLogin(token) };
    }
    signIn.current.promise
      .then(() => {
        if (!cancelled) navigate("/home", { replace: true });
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || "Invalid or expired magic link.");
      });

    return () => {
      cancelled = true;
    };
  }, [token, navigate]);

  return (
    <AuthLayout
      title={error ? "Magic link failed" : "Signing you in"}
      subtitle={
        error
          ? "This sign-in link cannot be used."
          : "Verifying your one-time sign-in token."
      }
      footer={
        <Link to="/login" className="font-medium text-[var(--jet-black)] hover:underline">
          Back to sign in
        </Link>
      }
    >
      {error ? (
        <Alert type="error">{error}</Alert>
      ) : (
        <div className="flex items-center justify-center gap-2.5 py-6 text-sm text-[var(--blue-slate)]">
          <Loader2 size={18} strokeWidth={1.75} className="animate-spin" aria-hidden="true" />
          <span>Please wait...</span>
        </div>
      )}
    </AuthLayout>
  );
}

export default MagicPage;
