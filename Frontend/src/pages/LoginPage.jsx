import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowRight, KeyRound, Mail, Sparkles } from "lucide-react";
import { login, requestMagicLink, requestOtp } from "../api.js";
import Alert from "../components/Alert.jsx";
import AuthLayout from "../components/AuthLayout.jsx";
import Button from "../components/Button.jsx";
import Field from "../components/Field.jsx";
import PasswordField from "../components/PasswordField.jsx";

// Google sign-in must start on the same host as its callback (GOOGLE_REDIRECT_URI),
// otherwise the browser does not send the sign-in cookie back.
const GOOGLE_LOGIN_URL = "http://localhost:8000/auth/google/login";

function LoginPage() {
  const navigate = useNavigate();
  const [mode, setMode] = useState("password"); // "password" | "otp" | "magic"
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [params] = useSearchParams();
  // A failed Google sign-in comes back here with the reason in the address.
  const [error, setError] = useState(params.get("google_error") || "");
  const [info, setInfo] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setInfo("");
    setBusy(true);

    try {
      if (mode === "password") {
        await login({ email, password });
        // The password is only step one; the emailed code finishes sign-in.
        navigate(`/verify?email=${encodeURIComponent(email)}`);
      } else if (mode === "otp") {
        await requestOtp(email);
        navigate(`/verify?email=${encodeURIComponent(email)}`);
      } else {
        const res = await requestMagicLink(email);
        setInfo(res?.message || "If the email exists, a sign-in link was sent.");
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout
      title="Sign in to Snip"
      subtitle="Use your work email to access your company workspaces."
      footer={
        <>
          Setting up a new company?{" "}
          <Link to="/signup" className="font-medium text-[var(--jet-black)] hover:underline">
            Create an admin account
          </Link>
        </>
      }
    >
      <div
        className="mb-5 grid grid-cols-3 gap-1 rounded-[var(--r-control)] bg-[var(--surface-subtle)] p-1 border border-[var(--border-subtle)]"
        role="tablist"
        aria-label="Sign-in method"
      >
        {[
          { id: "password", label: "Password", icon: KeyRound },
          { id: "otp", label: "Email code", icon: Mail },
          { id: "magic", label: "Magic link", icon: Sparkles },
        ].map(({ id, label, icon: Icon }) => {
          const active = mode === id;
          return (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => {
                setMode(id);
                setError("");
                setInfo("");
              }}
              className={`inline-flex items-center justify-center gap-1.5 rounded-[var(--r-control-inner)] px-2 py-2 text-xs font-medium transition-all ${
                active
                  ? "bg-[var(--jet-black)] text-[var(--light-cyan)] shadow-[var(--shadow-sm)]"
                  : "text-[var(--blue-slate)] hover:text-[var(--jet-black)]"
              }`}
            >
              <Icon size={13} strokeWidth={1.75} aria-hidden="true" />
              <span>{label}</span>
            </button>
          );
        })}
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        <Alert type="error">{error}</Alert>
        <Alert type="success">{info}</Alert>

        <Field
          id="login-email"
          label="Work email"
          type="email"
          autoComplete="email"
          placeholder="you@company.com"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />

        {mode === "password" && (
          <PasswordField
            id="login-password"
            label="Password"
            autoComplete="current-password"
            placeholder="Enter your password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        )}

        <Button type="submit" fullWidth busy={busy}>
          <span>
            {mode === "password"
              ? "Sign in"
              : mode === "otp"
                ? "Send 6-digit code"
                : "Send magic link"}
          </span>
          <ArrowRight size={15} strokeWidth={1.75} aria-hidden="true" />
        </Button>


        {/* Google sign-in is a full-page redirect handled by the backend. */}
        <a
          href={GOOGLE_LOGIN_URL}
          className="inline-flex w-full items-center justify-center gap-2 rounded-[var(--r-control)] border border-[var(--border-default)] px-4 py-2 text-sm font-medium text-[var(--jet-black)] hover:bg-[var(--surface-subtle)] transition-colors"
        >
          Continue with Google
        </a>

        {mode === "password" && (
          <div className="pt-1 text-center">
            <Link
              to="/forgot"
              className="text-xs font-medium text-[var(--blue-slate)] hover:text-[var(--jet-black)] transition-colors"
            >
              Forgot your password?
            </Link>
          </div>
        )}
      </form>
    </AuthLayout>
  );
}

export default LoginPage;
