import { Megaphone, Users } from "lucide-react";
import { useEffect, useState } from "react";
import ResultsView from "../../components/ResultsView";
import { Alert, Badge, Empty, PageHeader, PageLoader, Spinner } from "../../components/ui";
import { api, fmtDate } from "../../lib/api";

export default function ElectionResults() {
  const [elections, setElections] = useState(null);
  const [selId, setSelId] = useState("");
  const [detail, setDetail] = useState(null); // { election, results | participation }
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api("/api/admin/elections").then((list) => {
      const usable = list.filter((e) => e.status !== "cancelled");
      setElections(usable);
      if (usable[0]) setSelId(usable[0].id);
    }).catch((e) => setError(e.message));
  }, []);

  const load = async (id, list = elections) => {
    const election = list.find((e) => e.id === id);
    if (!election) return;
    setDetail(null); setError("");
    try {
      if (election.status === "closed") setDetail({ election, results: await api(`/api/admin/elections/${id}/results`) });
      else setDetail({ election, participation: await api(`/api/admin/elections/${id}/participation`) });
    } catch (e) { setError(e.message); }
  };
  useEffect(() => { if (selId && elections) load(selId); /* eslint-disable-next-line */ }, [selId, elections]);

  const publish = async () => {
    if (!window.confirm("Publish results to all voters? This cannot be undone.")) return;
    setBusy(true);
    try {
      const updated = await api(`/api/admin/elections/${selId}/publish-results`, { method: "POST" });
      const list = elections.map((e) => (e.id === updated.id ? updated : e));
      setElections(list); await load(selId, list);
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  };

  if (!elections) return error ? <Alert tone="error">{error}</Alert> : <PageLoader />;
  if (elections.length === 0) return <Empty icon={Users} title="No elections to report on" />;
  const e = detail?.election;

  return (
    <div>
      <PageHeader title="Results & analytics" subtitle="Tallies are withheld until an election closes. Only aggregate counts exist; no voter-to-choice data is available."
        actions={<select className="input !w-auto !py-2.5" value={selId} onChange={(ev) => setSelId(ev.target.value)} aria-label="Select election">
          {elections.map((x) => <option key={x.id} value={x.id}>{x.title}</option>)}</select>} />
      <Alert tone="error">{error}</Alert>
      {!detail && !error ? <PageLoader /> : detail && (
        <div className="mt-4 space-y-5">
          <div className="flex flex-wrap items-center gap-3">
            <Badge value={e.status} /><span className="text-sm text-soft-600">{fmtDate(e.start_at)} - {fmtDate(e.end_at)}</span>
            {e.status === "closed" && (e.results_published ? <Badge value="verified">Published</Badge> :
              <button className="btn-accent btn-sm ml-auto" onClick={publish} disabled={busy}>{busy ? <Spinner /> : <Megaphone className="h-4 w-4" />} Publish results</button>)}
          </div>
          {detail.results ? <ResultsView data={detail.results} /> : detail.participation && (
            <div className="space-y-4">
              <Alert tone="info" title={e.status === "active" ? "Voting in progress" : "Voting has not started"}>Results stay hidden from everyone, including administrators, until the election closes.</Alert>
              <div className="grid gap-4 sm:grid-cols-3">
                {[["Eligible voters", detail.participation.eligible_voters], ["Votes cast", detail.participation.votes_cast], ["Turnout", `${detail.participation.turnout_percent}%`]].map(([k, v]) => (
                  <div key={k} className="card !p-4"><p className="text-xs text-soft-600">{k}</p><p className="mt-1 font-display text-2xl font-bold">{v}</p></div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
