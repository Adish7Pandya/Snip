import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { signup } from "../api.js";
import Alert from "../components/Alert.jsx";
import AuthLayout from "../components/AuthLayout.jsx";
import Button from "../components/Button.jsx";
import Field from "../components/Field.jsx";
import PasswordField from "../components/PasswordField.jsx";
import PasswordRequirements from "../components/PasswordRequirements.jsx";

function SignupPage() {
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);

    try {
      await signup({
        full_name: fullName,
        company_name: companyName,
        email,
        password,
      });
      navigate(`/verify?email=${encodeURIComponent(email)}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout
      title="Set up Snip for your team"
      subtitle="Your work email domain identifies your team. Personal domains are not allowed."
      footer={
        <>
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-[var(--jet-black)] hover:underline">
            Sign in
          </Link>
        </>
      }
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <Alert type="error">{error}</Alert>

        <Field
          id="signup-name"
          label="Full name"
          type="text"
          placeholder="Priya Raman"
          required
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
        />

        <Field
          id="signup-company"
          label="Company name"
          type="text"
          placeholder="Acme Retail"
          required
          value={companyName}
          onChange={(e) => setCompanyName(e.target.value)}
        />

        <Field
          id="signup-email"
          label="Work email"
          type="email"
          placeholder="priya@acme.in"
          hint="Use your work email. Gmail, Yahoo, Outlook and other public providers are refused."
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />

        <div>
          <PasswordField
            id="signup-password"
            label="Password"
            placeholder="Minimum 12 characters"
            required
            minLength={12}
            maxLength={72}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <PasswordRequirements password={password} email={email} />
        </div>

        <Button type="submit" fullWidth busy={busy}>
          <span>Create account</span>
          <ArrowRight size={15} strokeWidth={1.75} aria-hidden="true" />
        </Button>
      </form>
    </AuthLayout>
  );
}

export default SignupPage;
