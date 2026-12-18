import { BarChart3, CalendarClock, CheckCircle2, Clock, Vote } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Badge, Empty, PageHeader, PageLoader } from "../components/ui";
import { api, fmtDate } from "../lib/api";
import { useAuth } from "../lib/auth";

export default function Elections() {
  const { user, vote } = useAuth();
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { api("/api/elections").then(setItems).catch((e) => setError(e.message)); }, []);

  const eligible = user.verification_status === "verified";
  const action = (e) => {
    if (e.status === "closed" && e.results_published) return <Link to={`/elections/${e.id}/results`} className="btn-ghost btn-sm"><BarChart3 className="h-4 w-4" /> Results</Link>;
    if (e.status !== "active") return null;
    if (e.has_voted) return <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-emerald-600"><CheckCircle2 className="h-4 w-4" /> Voted</span>;
    if (!eligible) return <span className="text-xs text-soft-600">Not yet approved</span>;
    return vote ? <Link to={`/elections/${e.id}`} className="btn-accent btn-sm"><Vote className="h-4 w-4" /> Vote now</Link>
      : <Link to={`/verify?next=/elections/${e.id}`} className="btn-primary btn-sm">Verify &amp; vote</Link>;
  };

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6 sm:py-12">
      <PageHeader title="Elections" subtitle="Active, upcoming and completed elections." />
      <Alert tone="error">{error}</Alert>
      {!items && !error ? <PageLoader /> : items?.length === 0 ? <Empty icon={CalendarClock} title="No elections yet" /> : (
        <div className="grid gap-4">
          {items?.map((e) => (
            <article key={e.id} className="card flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2"><h2 className="text-lg font-bold">{e.title}</h2><Badge value={e.status} /></div>
                {e.description && <p className="mt-1 line-clamp-2 text-sm text-soft-600">{e.description}</p>}
                <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-soft-600">
                  <span className="inline-flex items-center gap-1"><Clock className="h-3.5 w-3.5" /> {fmtDate(e.start_at)} - {fmtDate(e.end_at)}</span>
                  <span>{e.candidate_count} candidates</span>
                </p>
              </div>
              <div className="shrink-0">{action(e)}</div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
