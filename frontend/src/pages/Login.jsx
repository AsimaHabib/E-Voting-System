import { LogIn } from "lucide-react";
import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import AuthShell from "../components/AuthShell";
import { Alert, Field, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";

export default function Login() {
  const { signIn } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError(""); setBusy(true);
    try {
      const out = await api("/api/auth/login", { method: "POST", json: { identifier, password }, auth: false });
      signIn(out);
      nav(loc.state?.from || "/dashboard", { replace: true });
    } catch (err) {
      setError(err.message);
    } finally { setBusy(false); }
  };

  return (
    <AuthShell title="Voter sign in" subtitle="Use your Voter ID, CNIC or e-mail. You will verify your iris before voting."
      footer={<>New voter? <Link to="/register" className="font-semibold text-royal-600">Create an account</Link></>}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <Alert tone="error">{error}</Alert>
        <Field id="identifier" label="Voter ID, CNIC or e-mail" value={identifier} autoComplete="username"
          onChange={(e) => setIdentifier(e.target.value)} required />
        <Field id="password" type="password" label="Password" value={password} autoComplete="current-password"
          onChange={(e) => setPassword(e.target.value)} required />
        <button className="btn-primary w-full" disabled={busy || !identifier || !password}>
          {busy ? <Spinner /> : <LogIn className="h-4 w-4" />} Sign in
        </button>
      </form>
    </AuthShell>
  );
}
