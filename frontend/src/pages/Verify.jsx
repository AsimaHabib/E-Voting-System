import { HandHelping, KeyRound, ScanEye, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";
import IrisCapture from "../components/IrisCapture";
import { Alert, Badge, Field, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";

function safeNext(p) {
  return p && /^\/elections\/[A-Za-z0-9-]+$/.test(p) ? p : "/elections";
}

export default function Verify() {
  const { user, grantVote } = useAuth();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const [fail, setFail] = useState(null);
  const [showFallback, setShowFallback] = useState(false);

  if (user.verification_status !== "verified" || !user.biometric_enrolled) return <Navigate to="/dashboard" replace />;

  const onResult = (r) => {
    if (!r) return;
    if (r.verified) {
      grantVote(r.vote_token, r.expires_in);
      nav(next, { replace: true });
    } else setFail(r);
  };

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:py-14">
      <div className="mb-8 text-center">
        <span className="badge bg-emerald-500/10 text-emerald-700"><ShieldCheck className="h-3.5 w-3.5" /> Identity check</span>
        <h1 className="mt-3 text-3xl font-bold">Verify with your iris</h1>
        <p className="mx-auto mt-2 max-w-xl text-soft-600">Look into the camera. We compare your iris with your enrolled template and confirm a live eye. This authorises ONE ballot.</p>
      </div>
      <div className="grid gap-10 lg:grid-cols-[1fr_380px]">
        <div>
          {fail && (
            <div className="mb-4">
              <Alert tone="error" title="Verification failed">
                {fail.message}
                {typeof fail.attempts_remaining === "number" && <span className="mt-1 block">Attempts remaining before a temporary lock: {fail.attempts_remaining}</span>}
              </Alert>
            </div>
          )}
          <IrisCapture purpose="verify" cta="Verify my iris" onResult={onResult} />
        </div>
        <aside className="card h-fit">
          <h2 className="flex items-center gap-2 text-lg font-bold"><HandHelping className="h-5 w-5 text-royal-600" /> Can't use the camera?</h2>
          <p className="mt-2 text-sm text-soft-600">If you have an accessibility need or your camera is not working, an election officer can verify you manually and give you a one-time code.</p>
          <button className="btn-ghost mt-4 w-full" onClick={() => setShowFallback(!showFallback)}>{showFallback ? "Hide" : "Use manual verification"}</button>
          {showFallback && <Fallback onDone={(r) => { grantVote(r.vote_token, r.expires_in); nav(next, { replace: true }); }} />}
        </aside>
      </div>
    </div>
  );
}

function Fallback({ onDone }) {
  const [reqs, setReqs] = useState(null);
  const [reason, setReason] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState({ tone: "info", text: "" });

  const load = useCallback(() => api("/api/biometric/fallback/mine").then(setReqs).catch((e) => setMsg({ tone: "error", text: e.message })), []);
  useEffect(() => { load(); }, [load]);
  if (!reqs) return <div className="mt-4 flex justify-center"><Spinner /></div>;
  const open = reqs.find((r) => r.status === "pending" || r.status === "approved");

  const request = async (e) => {
    e.preventDefault(); setBusy(true); setMsg({ tone: "info", text: "" });
    try { const r = await api("/api/biometric/fallback/request", { method: "POST", json: { reason } }); setMsg({ tone: "success", text: r.message }); setReason(""); await load(); }
    catch (err) { setMsg({ tone: "error", text: err.message }); } finally { setBusy(false); }
  };
  const redeem = async (e) => {
    e.preventDefault(); setBusy(true); setMsg({ tone: "info", text: "" });
    try { onDone(await api("/api/biometric/fallback/redeem", { method: "POST", json: { code, password } })); }
    catch (err) { setMsg({ tone: "error", text: err.message }); } finally { setBusy(false); }
  };

  return (
    <div className="mt-4 space-y-4 border-t border-soft-200 pt-4">
      <Alert tone={msg.tone}>{msg.text}</Alert>
      {!open && (
        <form onSubmit={request} className="space-y-3">
          <Field id="reason" label="Why do you need manual verification?" value={reason} onChange={(e) => setReason(e.target.value)} minLength={10} maxLength={500} required />
          <button className="btn-primary w-full" disabled={busy || reason.trim().length < 10}>{busy ? <Spinner /> : <HandHelping className="h-4 w-4" />} Request manual verification</button>
        </form>
      )}
      {open?.status === "pending" && <Alert tone="info" title="Request sent">Waiting for an election officer. Contact the election office to confirm your identity, then return here. <Badge value="pending" /></Alert>}
      {open?.status === "approved" && (
        <form onSubmit={redeem} className="space-y-3">
          <Alert tone="success">Approved. Enter the 8-digit code the officer gave you.</Alert>
          <Field id="code" label="One-time code" inputMode="numeric" maxLength={8} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} required />
          <Field id="fbpw" type="password" label="Your password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
          <button className="btn-accent w-full" disabled={busy || code.length !== 8 || !password}>{busy ? <Spinner /> : <KeyRound className="h-4 w-4" />} Verify with code</button>
        </form>
      )}
    </div>
  );
}
