import { BadgeCheck, CalendarCheck, CalendarClock, HandHelping, ShieldQuestion, TrendingUp, Users, Vote } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Alert, PageHeader, PageLoader } from "../../components/ui";
import { api } from "../../lib/api";

export default function AdminDashboard() {
  const [s, setS] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { api("/api/admin/stats").then(setS).catch((e) => setError(e.message)); }, []);
  if (error) return <Alert tone="error">{error}</Alert>;
  if (!s) return <PageLoader />;

  const cards = [
    ["Registered voters", s.total_voters, Users, "text-royal-600 bg-royal-500/10"],
    ["Verified voters", s.verified_voters, BadgeCheck, "text-emerald-600 bg-emerald-500/10"],
    ["Unverified voters", s.unverified_voters, ShieldQuestion, "text-amber-600 bg-amber-500/10"],
    ["Total elections", s.total_elections, CalendarClock, "text-royal-600 bg-royal-500/10"],
    ["Active elections", s.active_elections, CalendarCheck, "text-emerald-600 bg-emerald-500/10"],
    ["Votes cast", s.total_votes_cast, Vote, "text-navy-700 bg-navy-700/10"],
    ["Participation", `${s.participation_percent}%`, TrendingUp, "text-emerald-600 bg-emerald-500/10"],
  ];

  return (
    <div className="space-y-6">
      <PageHeader title="Overview" subtitle="Live figures computed from the database." />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map(([label, value, Icon, tone]) => (
          <div key={label} className="card !p-5">
            <span className={`flex h-10 w-10 items-center justify-center rounded-xl ${tone}`}><Icon className="h-5 w-5" /></span>
            <p className="mt-4 font-display text-3xl font-bold">{value}</p>
            <p className="text-sm text-soft-600">{label}</p>
          </div>
        ))}
      </div>

      {(s.pending_approval > 0 || s.pending_fallback_requests > 0) && (
        <div className="grid gap-4 md:grid-cols-2">
          {s.pending_approval > 0 && <Link to="/admin/voters?status=enrolled"><Alert tone="warn" title={`${s.pending_approval} voter(s) awaiting approval`}>Review enrolled voters.</Alert></Link>}
          {s.pending_fallback_requests > 0 && <Link to="/admin/security"><Alert tone="info" title={`${s.pending_fallback_requests} manual verification request(s)`}><span className="flex items-center gap-2"><HandHelping className="h-4 w-4" /> Confirm identities and issue codes.</span></Alert></Link>}
        </div>
      )}

      <div className="card">
        <h2 className="font-bold">Votes cast per day</h2>
        <p className="text-xs text-soft-600">Participation counts only. No candidate information is shown here.</p>
        <div className="mt-4 h-64" role="img" aria-label="Votes cast per day">
          {s.turnout_by_day.length === 0 ? <p className="flex h-full items-center justify-center text-sm text-soft-600">No votes cast yet</p> : (
            <ResponsiveContainer>
              <LineChart data={s.turnout_by_day} margin={{ left: -16, right: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#dde3ec" vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Line type="monotone" dataKey="votes" stroke="#10b981" strokeWidth={3} dot={{ r: 4 }} />
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>
    </div>
  );
}
