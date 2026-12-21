import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowRight, RefreshCw } from "lucide-react";
import { requestOtp, verifyOtp } from "../api.js";
import Alert from "../components/Alert.jsx";
import AuthLayout from "../components/AuthLayout.jsx";
import Button from "../components/Button.jsx";
import Field from "../components/Field.jsx";
import OtpInput from "../components/OtpInput.jsx";

function VerifyPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [email, setEmail] = useState(params.get("email") || "");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [resending, setResending] = useState(false);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setInfo("");
    setBusy(true);

    try {
      await verifyOtp({ email, code });
      navigate("/home");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleResend() {
    if (!email) return;
    setError("");
    setInfo("");
    setResending(true);

    try {
      const res = await requestOtp(email);
      setInfo(res?.message || "A new verification code was requested.");
    } catch (err) {
      setError(err.message);
    } finally {
      setResending(false);
    }
  }

  return (
    <AuthLayout
      title="Check your email"
      subtitle="Enter the 6-digit verification code we sent. Codes expire in 10 minutes."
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
          id="verify-email"
          label="Work email"
          type="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />

        <div className="space-y-1.5">
          <label className="block text-xs font-medium text-[var(--jet-black)]">
            6-digit code
          </label>
          <OtpInput value={code} onChange={setCode} disabled={busy} />
        </div>

        <Button type="submit" fullWidth busy={busy} disabled={code.length !== 6}>
          <span>Verify and continue</span>
          <ArrowRight size={15} strokeWidth={1.75} aria-hidden="true" />
        </Button>

        <Button
          type="button"
          variant="secondary"
          fullWidth
          busy={resending}
          onClick={handleResend}
        >
          <RefreshCw size={14} strokeWidth={1.75} aria-hidden="true" />
          <span>Resend code</span>
        </Button>
      </form>
    </AuthLayout>
  );
}

export default VerifyPage;
