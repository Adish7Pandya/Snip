import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { resetPassword } from "../api.js";
import Alert from "../components/Alert.jsx";
import AuthLayout from "../components/AuthLayout.jsx";
import Button from "../components/Button.jsx";
import PasswordField from "../components/PasswordField.jsx";
import PasswordRequirements from "../components/PasswordRequirements.jsx";

function ResetPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const token = params.get("token") || "";
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);

    try {
      await resetPassword({ token, new_password: password });
      setDone(true);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout
      title="Set a new password"
      subtitle="All other active sessions will be signed out after you update your password."
      footer={
        <Link to="/login" className="font-medium text-[var(--jet-black)] hover:underline">
          Back to sign in
        </Link>
      }
    >
      {done ? (
        <div className="space-y-4">
          <Alert type="success">
            Password updated. Sign in with your new password to continue.
          </Alert>
          <Button fullWidth onClick={() => navigate("/login")}>
            <span>Go to sign in</span>
            <ArrowRight size={15} strokeWidth={1.75} aria-hidden="true" />
          </Button>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          <Alert type="error">{error}</Alert>
          {!token && (
            <Alert type="error">
              Reset token is missing from the link. Request a new password reset email.
            </Alert>
          )}
          <div>
            <PasswordField
              id="reset-password"
              label="New password"
              placeholder="Minimum 12 characters"
              required
              minLength={12}
              maxLength={72}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <PasswordRequirements password={password} />
          </div>
          <Button type="submit" fullWidth busy={busy} disabled={!token}>
            <span>Update password</span>
            <ArrowRight size={15} strokeWidth={1.75} aria-hidden="true" />
          </Button>
        </form>
      )}
    </AuthLayout>
  );
}

export default ResetPage;
