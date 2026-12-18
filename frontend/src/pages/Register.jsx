import { UserPlus } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import AuthShell from "../components/AuthShell";
import { Alert, Field, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";

const empty = { full_name: "", cnic: "", email: "", phone: "", voter_id: "", password: "", confirm: "" };

function clientErrors(f) {
  const e = {};
  if (f.full_name.trim().length < 3) e.full_name = "Enter your full name";
  if (!/^\d{5}-?\d{7}-?\d$/.test(f.cnic.trim())) e.cnic = "13 digits, e.g. 35202-1234567-1";
  if (!/^\S+@\S+\.\S+$/.test(f.email)) e.email = "Enter a valid e-mail";
  if (!/^\+?\d{10,15}$/.test(f.phone.replace(/[\s-]/g, ""))) e.phone = "10-15 digits";
  if (!/^[A-Za-z0-9-]{6,20}$/.test(f.voter_id.trim())) e.voter_id = "6-20 letters, digits or dashes";
  if (f.password.length < 10 || !/[A-Za-z]/.test(f.password) || !/\d/.test(f.password)) e.password = "At least 10 characters with letters and digits";
  if (f.confirm !== f.password) e.confirm = "Passwords do not match";
  return e;
}

export default function Register() {
  const { signIn } = useAuth();
  const nav = useNavigate();
  const [f, setF] = useState(empty);
  const [touched, setTouched] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const errs = clientErrors(f);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const show = (k) => (touched ? errs[k] : undefined);

  const submit = async (e) => {
    e.preventDefault();
    setTouched(true);
    if (Object.keys(errs).length) return;
    setError(""); setBusy(true);
    try {
      const { confirm, ...body } = f;
      signIn(await api("/api/auth/register", { method: "POST", json: body, auth: false }));
      nav("/enroll", { replace: true });
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  };

  return (
    <AuthShell wide title="Register to vote" subtitle="Step 1 of 2: your details. Next you will enrol your iris with your camera."
      footer={<>Already registered? <Link to="/login" className="font-semibold text-royal-600">Sign in</Link></>}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <Alert tone="error">{error}</Alert>
        <Field id="full_name" label="Full name" value={f.full_name} onChange={set("full_name")} error={show("full_name")} autoComplete="name" />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="cnic" label="CNIC number" placeholder="35202-1234567-1" inputMode="numeric" value={f.cnic} onChange={set("cnic")} error={show("cnic")} />
          <Field id="voter_id" label="Voter ID" value={f.voter_id} onChange={set("voter_id")} error={show("voter_id")} />
          <Field id="email" type="email" label="E-mail" value={f.email} onChange={set("email")} error={show("email")} autoComplete="email" />
          <Field id="phone" type="tel" label="Phone number" placeholder="03001234567" value={f.phone} onChange={set("phone")} error={show("phone")} autoComplete="tel" />
          <Field id="password" type="password" label="Password" value={f.password} onChange={set("password")} error={show("password")} autoComplete="new-password" />
          <Field id="confirm" type="password" label="Confirm password" value={f.confirm} onChange={set("confirm")} error={show("confirm")} autoComplete="new-password" />
        </div>
        <button className="btn-primary w-full" disabled={busy}>
          {busy ? <Spinner /> : <UserPlus className="h-4 w-4" />} Continue to iris enrolment
        </button>
      </form>
    </AuthShell>
  );
}
