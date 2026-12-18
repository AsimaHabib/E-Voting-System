import { Copy, HandHelping, ScrollText } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Alert, Badge, Empty, Modal, PageHeader, PageLoader } from "../../components/ui";
import { api, fmtDate } from "../../lib/api";

export default function SecurityCenter() {
  const [reqs, setReqs] = useState(null);
  const [logs, setLogs] = useState(null);
  const [page, setPage] = useState(1);
  const [error, setError] = useState("");
  const [issued, setIssued] = useState(null);

  const loadReqs = useCallback(() => api("/api/admin/fallback-requests").then(setReqs).catch((e) => setError(e.message)), []);
  useEffect(() => { loadReqs(); }, [loadReqs]);
  useEffect(() => { api(`/api/admin/audit-logs?page=${page}&page_size=20`).then(setLogs).catch((e) => setError(e.message)); }, [page]);

  const approve = async (r) => {
    if (!window.confirm(`Have you verified ${r.voter_name}'s identity in person or by phone?`)) return;
    try { const out = await api(`/api/admin/fallback-requests/${r.id}/approve`, { method: "POST" }); setIssued({ ...out, name: r.voter_name }); await loadReqs(); } catch (e) { setError(e.message); }
  };
  const deny = async (r) => { try { await api(`/api/admin/fallback-requests/${r.id}/deny`, { method: "POST" }); await loadReqs(); } catch (e) { setError(e.message); } };

  return (
    <div className="space-y-10">
      <section>
        <PageHeader title="Manual verification" subtitle="Accessibility and camera-failure fallback. Confirm identity yourself before issuing a code." />
        <Alert tone="error">{error}</Alert>
        {!reqs ? <PageLoader /> : reqs.length === 0 ? <Empty icon={HandHelping} title="No requests" /> : (
          <div className="mt-4 grid gap-3">
            {reqs.map((r) => (
              <div key={r.id} className="card flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0">
                  <p className="font-semibold">{r.voter_name} <span className="font-normal text-soft-600">· {r.voter_id} · {r.voter_cnic_masked}</span></p>
                  <p className="mt-1 text-sm text-soft-600">{r.reason}</p>
                  <p className="mt-1 text-xs text-soft-400">{fmtDate(r.requested_at)}</p>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <Badge value={r.status} />
                  {r.status === "pending" && <>
                    <button className="btn-accent btn-sm" onClick={() => approve(r)}>Issue code</button>
                    <button className="btn-ghost btn-sm !text-red-600" onClick={() => deny(r)}>Deny</button>
                  </>}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section>
        <h2 className="flex items-center gap-2 text-xl font-bold"><ScrollText className="h-5 w-5 text-royal-600" /> Audit log</h2>
        <p className="mt-1 text-sm text-soft-600">Security events only. Ballot choices are never recorded.</p>
        {!logs ? <PageLoader /> : (
          <>
            <div className="card mt-4 overflow-x-auto !p-0">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead className="bg-soft-50 text-xs uppercase tracking-wide text-soft-600"><tr><th className="p-3">Time</th><th>Action</th><th>Role</th><th>IP</th><th>Detail</th></tr></thead>
                <tbody className="divide-y divide-soft-100">
                  {logs.items.map((l) => (
                    <tr key={l.id}><td className="whitespace-nowrap p-3">{fmtDate(l.created_at)}</td><td className="font-medium">{l.action}</td><td>{l.actor_role || "-"}</td><td className="font-mono text-xs">{l.ip || "-"}</td>
                      <td className="max-w-[260px] truncate text-xs text-soft-600" title={l.detail}>{l.detail === "{}" ? "" : l.detail}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-3 flex items-center justify-end gap-2 text-sm">
              <button className="btn-ghost btn-sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Newer</button>
              <span>Page {page}</span>
              <button className="btn-ghost btn-sm" disabled={page * 20 >= logs.total} onClick={() => setPage(page + 1)}>Older</button>
            </div>
          </>
        )}
      </section>

      <Modal open={!!issued} title="One-time code" onClose={() => setIssued(null)}>
        {issued && (
          <div className="space-y-4 text-center">
            <p className="text-sm text-soft-600">Give this code to <strong>{issued.name}</strong> only. It is shown once and expires in {issued.expires_in_minutes} minutes.</p>
            <code className="block rounded-2xl bg-soft-100 py-5 text-4xl font-bold tracking-[0.3em]">{issued.code}</code>
            <button className="btn-ghost w-full" onClick={() => navigator.clipboard?.writeText(issued.code)}><Copy className="h-4 w-4" /> Copy</button>
          </div>
        )}
      </Modal>
    </div>
  );
}
