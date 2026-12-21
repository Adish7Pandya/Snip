import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { requestPasswordReset } from "../api.js";
import Alert from "../components/Alert.jsx";
import AuthLayout from "../components/AuthLayout.jsx";
import Button from "../components/Button.jsx";
import Field from "../components/Field.jsx";

function ForgotPage() {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setInfo("");
    setBusy(true);

    try {
      const res = await requestPasswordReset(email);
      setInfo(res?.message || "If the email exists, a reset link was sent.");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout
      title="Reset your password"
      subtitle="Enter your work email and we will send a single-use reset link."
      footer={
        <Link to="/login" className="font-medium text-[var(--jet-black)] hover:underline">
          Back to sign in
        </Link>
      }
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <Alert type="error">{error}</Alert>
        <Alert type="success">{info}</Alert>

        <Field
          id="forgot-email"
          label="Work email"
          type="email"
          placeholder="you@company.com"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />

        <Button type="submit" fullWidth busy={busy}>
          <span>Send reset link</span>
          <ArrowRight size={15} strokeWidth={1.75} aria-hidden="true" />
        </Button>
      </form>
    </AuthLayout>
  );
}

export default ForgotPage;
