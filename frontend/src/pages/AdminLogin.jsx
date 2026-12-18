import { ShieldCheck } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import AuthShell from "../components/AuthShell";
import { Alert, Field, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";

export default function AdminLogin() {
  const { signIn } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError(""); setBusy(true);
    try {
      signIn(await api("/api/auth/admin/login", { method: "POST", json: { email, password }, auth: false }));
      nav("/admin", { replace: true });
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  };

  return (
    <AuthShell title="Administrator sign in" subtitle="Restricted to authorised election officials. All sign-ins are audited.">
      <form onSubmit={submit} className="space-y-4" noValidate>
        <Alert tone="error">{error}</Alert>
        <Field id="email" type="email" label="E-mail" value={email} autoComplete="username" onChange={(e) => setEmail(e.target.value)} required />
        <Field id="password" type="password" label="Password" value={password} autoComplete="current-password" onChange={(e) => setPassword(e.target.value)} required />
        <button className="btn-primary w-full" disabled={busy || !email || !password}>
          {busy ? <Spinner /> : <ShieldCheck className="h-4 w-4" />} Sign in
        </button>
      </form>
    </AuthShell>
  );
}
