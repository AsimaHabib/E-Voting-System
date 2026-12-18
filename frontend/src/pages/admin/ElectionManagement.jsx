import { Ban, CalendarPlus, Pencil, Trash2, Users } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert, Badge, Empty, Field, Modal, PageHeader, PageLoader, Spinner } from "../../components/ui";
import { api, fmtDate } from "../../lib/api";

const pad = (n) => String(n).padStart(2, "0");
const toLocal = (iso) => { const d = new Date(iso); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`; };
const blank = () => { const s = new Date(Date.now() + 3600e3); const e = new Date(Date.now() + 86400e3 * 3); return { title: "", description: "", start_at: toLocal(s), end_at: toLocal(e) }; };

export default function ElectionManagement() {
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(null); // null | {id?, ...fields}
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => api("/api/admin/elections").then(setItems).catch((e) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);

  const save = async (e) => {
    e.preventDefault(); setBusy(true); setFormError("");
    const body = { title: editing.title, description: editing.description,
      start_at: new Date(editing.start_at).toISOString(), end_at: new Date(editing.end_at).toISOString() };
    try {
      await api(editing.id ? `/api/admin/elections/${editing.id}` : "/api/admin/elections", { method: editing.id ? "PUT" : "POST", json: body });
      setEditing(null); await load();
    } catch (err) { setFormError(err.message); } finally { setBusy(false); }
  };
  const act = async (fn) => { setError(""); try { await fn(); await load(); } catch (err) { setError(err.message); } };
  const remove = (e) => window.confirm(`Delete "${e.title}" and its candidates? This cannot be undone.`) && act(() => api(`/api/admin/elections/${e.id}`, { method: "DELETE" }));
  const cancel = (e) => window.confirm(`Cancel "${e.title}"? Voters will no longer see it.`) && act(() => api(`/api/admin/elections/${e.id}/cancel`, { method: "POST" }));

  return (
    <div>
      <PageHeader title="Election management" subtitle="Elections lock for editing once voting starts."
        actions={<button className="btn-primary" onClick={() => { setFormError(""); setEditing(blank()); }}><CalendarPlus className="h-4 w-4" /> New election</button>} />
      <Alert tone="error">{error}</Alert>
      {!items ? <PageLoader /> : items.length === 0 ? <Empty icon={CalendarPlus} title="No elections yet">Create your first election, then add candidates.</Empty> : (
        <div className="mt-4 grid gap-4">
          {items.map((e) => {
            const upcoming = e.status === "upcoming";
            return (
              <article key={e.id} className="card">
                <div className="flex flex-wrap items-center gap-2"><h2 className="text-lg font-bold">{e.title}</h2><Badge value={e.status} />{e.results_published && <Badge value="verified">Results published</Badge>}</div>
                <p className="mt-1 text-sm text-soft-600">{fmtDate(e.start_at)} - {fmtDate(e.end_at)} · {e.candidate_count} candidate(s)</p>
                <div className="mt-4 flex flex-wrap gap-2">
                  <Link to={`/admin/elections/${e.id}/candidates`} className="btn-ghost btn-sm"><Users className="h-4 w-4" /> Candidates</Link>
                  {upcoming && <button className="btn-ghost btn-sm" onClick={() => { setFormError(""); setEditing({ id: e.id, title: e.title, description: e.description, start_at: toLocal(e.start_at), end_at: toLocal(e.end_at) }); }}><Pencil className="h-4 w-4" /> Edit</button>}
                  {upcoming && <button className="btn-ghost btn-sm !text-red-600" onClick={() => remove(e)}><Trash2 className="h-4 w-4" /> Delete</button>}
                  {(e.status === "upcoming" || e.status === "active") && <button className="btn-ghost btn-sm !text-red-600" onClick={() => cancel(e)}><Ban className="h-4 w-4" /> Cancel</button>}
                </div>
              </article>
            );
          })}
        </div>
      )}

      <Modal open={!!editing} title={editing?.id ? "Edit election" : "New election"} onClose={() => setEditing(null)}>
        {editing && (
          <form onSubmit={save} className="space-y-4">
            <Alert tone="error">{formError}</Alert>
            <Field id="title" label="Title" value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} required minLength={3} />
            <div>
              <label className="label" htmlFor="desc">Description</label>
              <textarea id="desc" className="input min-h-[96px]" value={editing.description} onChange={(e) => setEditing({ ...editing, description: e.target.value })} />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field id="start" type="datetime-local" label="Starts" value={editing.start_at} onChange={(e) => setEditing({ ...editing, start_at: e.target.value })} required />
              <Field id="end" type="datetime-local" label="Ends" value={editing.end_at} onChange={(e) => setEditing({ ...editing, end_at: e.target.value })} required />
            </div>
            <button className="btn-primary w-full" disabled={busy}>{busy && <Spinner />} Save election</button>
          </form>
        )}
      </Modal>
    </div>
  );
}
