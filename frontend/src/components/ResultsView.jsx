import { CheckCircle2, ShieldAlert } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { assetUrl } from "../lib/api";
import { Alert, Avatar } from "./ui";

export const PALETTE = ["#2557c9", "#10b981", "#182a63", "#5b8def", "#059669", "#94a0b8", "#f59e0b", "#7c3aed"];

export default function ResultsView({ data }) {
  const rows = data.candidates;
  const top = rows[0]?.votes;
  const tied = rows.filter((r) => r.votes === top).length > 1;
  return (
    <div className="space-y-5">
      {!data.integrity_ok && (
        <Alert tone="error" title="Integrity check failed">Ballots ({data.total_ballots}) do not equal participation records ({data.participants}). Investigate before certifying.</Alert>
      )}
      <div className="grid gap-4 sm:grid-cols-3">
        {[["Ballots counted", data.total_ballots], ["Eligible voters", data.eligible_voters], ["Turnout", `${data.turnout_percent}%`]].map(([k, v]) => (
          <div key={k} className="card !p-4"><p className="text-xs text-soft-600">{k}</p><p className="mt-1 font-display text-2xl font-bold">{v}</p></div>
        ))}
      </div>
      <div className="grid gap-5 lg:grid-cols-2">
        <div className="card">
          <h3 className="font-bold">Votes by candidate</h3>
          <div className="mt-4 h-72" role="img" aria-label="Bar chart of votes per candidate">
            <ResponsiveContainer>
              <BarChart data={rows} margin={{ left: -16, right: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#dde3ec" vertical={false} />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} interval={0} tickFormatter={(v) => (v.length > 11 ? v.slice(0, 10) + "..." : v)} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip cursor={{ fill: "#eef1f6" }} />
                <Bar dataKey="votes" radius={[8, 8, 0, 0]}>{rows.map((_, i) => <Cell key={i} fill={PALETTE[i % PALETTE.length]} />)}</Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="card">
          <h3 className="font-bold">Vote share</h3>
          <div className="mt-4 h-72" role="img" aria-label="Pie chart of vote share">
            {data.total_ballots === 0 ? <p className="flex h-full items-center justify-center text-sm text-soft-600">No ballots cast</p> : (
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={rows} dataKey="votes" nameKey="name" innerRadius={55} outerRadius={95} paddingAngle={2}>
                    {rows.map((_, i) => <Cell key={i} fill={PALETTE[i % PALETTE.length]} />)}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>
      <div className="card divide-y divide-soft-100 !p-0">
        {rows.map((r, i) => (
          <div key={r.candidate_id} className="flex items-center gap-4 p-4">
            <span className="w-6 text-center font-display font-bold text-soft-400">{i + 1}</span>
            <Avatar src={assetUrl(r.photo_url)} name={r.name} className="h-12 w-12" />
            <div className="min-w-0 flex-1">
              <p className="truncate font-semibold">{r.name} {i === 0 && top > 0 && !tied && <CheckCircle2 className="ml-1 inline h-4 w-4 text-emerald-500" />}</p>
              <p className="text-xs text-soft-600">{r.party}</p>
              <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-soft-100"><div className="h-full rounded-full bg-emerald-500" style={{ width: `${r.percent}%` }} /></div>
            </div>
            <div className="text-right"><p className="font-display text-lg font-bold">{r.votes}</p><p className="text-xs text-soft-600">{r.percent}%</p></div>
          </div>
        ))}
      </div>
      {tied && top > 0 && <Alert tone="warn" title="Tie"><span className="flex items-center gap-2"><ShieldAlert className="h-4 w-4" /> The leading candidates have equal votes. Follow your election rules for tie-breaking.</span></Alert>}
    </div>
  );
}
