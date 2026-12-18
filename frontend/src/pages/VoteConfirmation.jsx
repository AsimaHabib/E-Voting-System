import { CheckCircle2, Copy, Printer } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { Alert, PageLoader } from "../components/ui";
import { api, fmtDate } from "../lib/api";

export default function VoteConfirmation() {
  const { id } = useParams();
  const { state } = useLocation();
  const [receipt, setReceipt] = useState(state?.receipt || null);
  const [title, setTitle] = useState("");
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    api("/api/votes/mine").then((rows) => {
      const r = rows.find((x) => x.election_id === id);
      if (r) { setTitle(r.election_title); setReceipt((cur) => cur || r); } else setError("No vote found for this election.");
    }).catch((e) => setError(e.message));
  }, [id]);

  if (error && !receipt) return <div className="mx-auto max-w-xl px-4 py-12"><Alert tone="error">{error}</Alert></div>;
  if (!receipt) return <PageLoader />;

  const copy = async () => { try { await navigator.clipboard.writeText(receipt.receipt_code); setCopied(true); setTimeout(() => setCopied(false), 1800); } catch { /* ignore */ } };

  return (
    <div className="mx-auto max-w-lg px-4 py-12 sm:py-20">
      <div className="card text-center">
        <span className="mx-auto flex h-20 w-20 items-center justify-center rounded-full bg-emerald-500/10"><CheckCircle2 className="h-12 w-12 text-emerald-500" /></span>
        <h1 className="mt-5 text-3xl font-bold">Vote recorded</h1>
        <p className="mt-2 text-soft-600">{receipt.replayed ? "Your vote was already recorded." : "Thank you. Your vote has been recorded securely."}</p>
        {title && <p className="mt-1 text-sm font-semibold">{title}</p>}
        <div className="mt-6 rounded-2xl bg-soft-100 p-5">
          <p className="text-xs uppercase tracking-wider text-soft-600">Participation receipt</p>
          <code className="mt-1 block break-all text-xl font-bold tracking-widest text-navy-900">{receipt.receipt_code}</code>
          <p className="mt-1 text-xs text-soft-600">{fmtDate(receipt.voted_at)}</p>
        </div>
        <p className="mt-4 text-xs text-soft-600">This receipt proves you voted. It does not reveal, and cannot be used to find, your choice.</p>
        <div className="mt-6 flex flex-col gap-3 sm:flex-row">
          <button onClick={copy} className="btn-ghost flex-1"><Copy className="h-4 w-4" /> {copied ? "Copied" : "Copy receipt"}</button>
          <button onClick={() => window.print()} className="btn-ghost flex-1"><Printer className="h-4 w-4" /> Print</button>
        </div>
        <Link to="/dashboard" className="btn-primary mt-3 w-full">Back to dashboard</Link>
      </div>
    </div>
  );
}
