import { ArrowLeft, Check, CheckCircle2, Lock, ShieldAlert, Vote } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { Alert, Avatar, Badge, PageLoader, Spinner } from "../components/ui";
import { api, assetUrl, fmtDate, newRequestId } from "../lib/api";
import { useAuth } from "../lib/auth";

export default function CandidateSelection() {
  const { id } = useParams();
  const nav = useNavigate();
  const { vote, clearVote } = useAuth();
  const [election, setElection] = useState(null);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(null);
  const [stage, setStage] = useState("select"); // select | confirm
  const [busy, setBusy] = useState(false);
  const requestId = useRef(newRequestId()); // reused on retry so a double submit counts once

  useEffect(() => { api(`/api/elections/${id}`).then(setElection).catch((e) => setError(e.message)); }, [id]);

  if (error) return <div className="mx-auto max-w-xl px-4 py-12"><Alert tone="error">{error}</Alert></div>;
  if (!election) return <PageLoader />;
  if (election.has_voted) return <Navigate to={`/elections/${id}/done`} replace />;
  if (election.status !== "active") return <div className="mx-auto max-w-xl px-4 py-12"><Alert tone="warn" title="Voting is not open">This election is {election.status}.</Alert></div>;
  if (!vote) return <Navigate to={`/verify?next=/elections/${id}`} replace />;

  const chosen = election.candidates.find((c) => c.id === selected);

  const submit = async () => {
    setBusy(true); setError("");
    try {
      const r = await api("/api/votes", { method: "POST", voteToken: vote.token,
        json: { election_id: id, candidate_id: selected, request_id: requestId.current } });
      clearVote();
      nav(`/elections/${id}/done`, { replace: true, state: { receipt: r } });
    } catch (e) {
      if (e.status === 403 || e.status === 401) { clearVote(); nav(`/verify?next=/elections/${id}`, { replace: true }); return; }
      if (e.status === 409) clearVote();
      setError(e.message); setStage("select");
    } finally { setBusy(false); }
  };

  if (stage === "confirm") {
    return (
      <div className="mx-auto max-w-lg px-4 py-10 sm:py-16">
        <div className="card text-center">
          <ShieldAlert className="mx-auto h-10 w-10 text-amber-500" />
          <h1 className="mt-3 text-2xl font-bold">Confirm your vote</h1>
          <p className="mt-1 text-sm text-soft-600">{election.title}</p>
          <div className="mt-6 flex items-center gap-4 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-left">
            <Avatar src={assetUrl(chosen.photo_url)} name={chosen.name} />
            <div><p className="text-lg font-bold">{chosen.name}</p><p className="text-sm text-soft-600">{chosen.party}</p></div>
          </div>
          <p className="mt-5 text-sm text-soft-600">This action is final. You cannot change or repeat your vote.</p>
          <Alert tone="error">{error}</Alert>
          <div className="mt-6 flex flex-col gap-3 sm:flex-row">
            <button className="btn-ghost flex-1" onClick={() => setStage("select")} disabled={busy}><ArrowLeft className="h-4 w-4" /> Change</button>
            <button className="btn-accent flex-1" onClick={submit} disabled={busy}>{busy ? <Spinner /> : <Lock className="h-4 w-4" />} Cast my vote</button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6 sm:py-12">
      <Link to="/elections" className="inline-flex items-center gap-1 text-sm text-soft-600 hover:text-navy-800"><ArrowLeft className="h-4 w-4" /> All elections</Link>
      <div className="mt-3 flex flex-wrap items-center gap-3"><h1 className="text-3xl font-bold">{election.title}</h1><Badge value="active" /></div>
      <p className="mt-1 text-soft-600">{election.description}</p>
      <p className="mt-1 text-xs text-soft-600">Closes {fmtDate(election.end_at)}</p>
      <div className="mt-4"><Alert tone="success" title="Identity verified">Choose ONE candidate. Your verification is valid for a single ballot.</Alert></div>
      <div className="mt-3"><Alert tone="error">{error}</Alert></div>

      <div role="radiogroup" aria-label="Candidates" className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {election.candidates.map((c) => {
          const on = c.id === selected;
          return (
            <button key={c.id} role="radio" aria-checked={on} onClick={() => setSelected(c.id)}
              className={`card relative text-left transition hover:-translate-y-0.5 hover:shadow-lg ${on ? "!border-emerald-500 ring-4 ring-emerald-500/15" : ""}`}>
              {on && <span className="absolute right-4 top-4 flex h-7 w-7 items-center justify-center rounded-full bg-emerald-500 text-white"><Check className="h-4 w-4" /></span>}
              <Avatar src={assetUrl(c.photo_url)} name={c.name} className="h-20 w-20" />
              <h2 className="mt-4 text-lg font-bold">{c.name}</h2>
              <p className="text-sm font-medium text-royal-600">{c.party}</p>
              {c.bio && <p className="mt-2 line-clamp-3 text-sm text-soft-600">{c.bio}</p>}
            </button>
          );
        })}
      </div>

      <div className="sticky bottom-0 -mx-4 mt-8 border-t border-soft-200 bg-white/95 px-4 py-4 backdrop-blur sm:mx-0 sm:rounded-2xl sm:border">
        <div className="flex items-center justify-between gap-3">
          <p className="min-w-0 truncate text-sm">{chosen ? <>Selected: <strong>{chosen.name}</strong></> : "Select a candidate to continue"}</p>
          <button className="btn-primary shrink-0" disabled={!selected} onClick={() => setStage("confirm")}><CheckCircle2 className="h-4 w-4" /> Review ballot</button>
        </div>
      </div>
    </div>
  );
}
