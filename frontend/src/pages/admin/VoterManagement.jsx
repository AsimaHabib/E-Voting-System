import { Check, Lock, RotateCcw, Search, UserX, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Alert, Badge, Empty, PageHeader, PageLoader } from "../../components/ui";
import { api } from "../../lib/api";

const FILTERS = [["", "All"], ["enrolled", "Awaiting approval"], ["verified", "Verified"], ["pending", "No iris"], ["rejected", "Rejected"]];

export default function VoterManagement() {
  const [params, setParams] = useSearchParams();
  const status = params.get("status") || "";
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const size = 15;

  const load = useCallback(() => {
    const p = new URLSearchParams({ page, page_size: size });
    if (status) p.set("status", status);
    if (query) p.set("q", query);
    return api(`/api/admin/voters?${p}`).then(setData).catch((e) => setError(e.message));
  }, [status, query, page]);
  useEffect(() => { setData(null); load(); }, [load]);

  const act = async (id, action, confirmMsg) => {
    if (confirmMsg && !window.confirm(confirmMsg)) return;
    setError("");
    try { await api(`/api/admin/voters/${id}/${action}`, { method: "POST" }); await load(); } catch (e) { setError(e.message); }
  };

  return (
    <div>
      <PageHeader title="Voter management" subtitle="Approve registrations and monitor verification. CNICs are masked." />
      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex gap-2 overflow-x-auto pb-1">
          {FILTERS.map(([v, l]) => (
            <button key={v} onClick={() => { setPage(1); setParams(v ? { status: v } : {}); }}
              className={`shrink-0 rounded-full px-4 py-2 text-sm font-medium ${status === v ? "bg-navy-900 text-white" : "border border-soft-200 bg-white"}`}>{l}</button>
          ))}
        </div>
        <form onSubmit={(e) => { e.preventDefault(); setPage(1); setQuery(q.trim()); }} className="relative">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-soft-400" />
          <input className="input !py-2.5 pl-9 sm:w-64" placeholder="Search name, e-mail, voter ID" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search voters" />
        </form>
      </div>
      <Alert tone="error">{error}</Alert>
      {!data ? <PageLoader /> : data.items.length === 0 ? <Empty icon={UserX} title="No voters found" /> : (
        <>
          <div className="card overflow-x-auto !p-0">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="bg-soft-50 text-xs uppercase tracking-wide text-soft-600">
                <tr><th className="p-4">Voter</th><th>Voter ID</th><th>CNIC</th><th>Iris</th><th>Status</th><th className="pr-4 text-right">Actions</th></tr>
              </thead>
              <tbody className="divide-y divide-soft-100">
                {data.items.map((v) => (
                  <tr key={v.id} className={v.is_active ? "" : "opacity-60"}>
                    <td className="p-4"><p className="font-semibold">{v.full_name}</p><p className="text-xs text-soft-600">{v.email}</p></td>
                    <td>{v.voter_id}</td><td className="font-mono text-xs">{v.cnic_masked}</td>
                    <td>{v.biometric_enrolled ? <Badge value="verified">Enrolled</Badge> : <Badge value="pending">None</Badge>}</td>
                    <td><Badge value={v.verification_status} />{!v.is_active && <Badge value="rejected">Disabled</Badge>}</td>
                    <td className="pr-4"><div className="flex justify-end gap-1.5">
                      {v.verification_status === "enrolled" && <button className="btn-accent btn-sm" onClick={() => act(v.id, "approve")}><Check className="h-4 w-4" /> Approve</button>}
                      {v.verification_status !== "rejected" && v.verification_status !== "verified" && <button className="btn-ghost btn-sm" aria-label="Reject" onClick={() => act(v.id, "reject", `Reject ${v.full_name}?`)}><X className="h-4 w-4" /></button>}
                      {v.biometric_enrolled && <button className="btn-ghost btn-sm" title="Delete the stored template so the voter can re-enrol" onClick={() => act(v.id, "reset-biometric", `Delete ${v.full_name}'s iris template? They must re-enrol and be approved again.`)}><RotateCcw className="h-4 w-4" /></button>}
                      {v.is_active ? <button className="btn-ghost btn-sm !text-red-600" title="Disable account" onClick={() => act(v.id, "deactivate", `Disable ${v.full_name}?`)}><UserX className="h-4 w-4" /></button>
                        : <button className="btn-ghost btn-sm" title="Re-enable and unlock" onClick={() => act(v.id, "reactivate")}><Lock className="h-4 w-4" /></button>}
                    </div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-4 flex items-center justify-between text-sm text-soft-600">
            <span>{data.total} voter(s)</span>
            <div className="flex items-center gap-2">
              <button className="btn-ghost btn-sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
              <span>Page {page} / {Math.max(1, Math.ceil(data.total / size))}</span>
              <button className="btn-ghost btn-sm" disabled={page * size >= data.total} onClick={() => setPage(page + 1)}>Next</button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
