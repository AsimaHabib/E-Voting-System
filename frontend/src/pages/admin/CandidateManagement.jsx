import { ArrowLeft, ImageUp, Pencil, Trash2, UserPlus } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Alert, Avatar, Badge, Empty, Field, Modal, PageHeader, PageLoader, Spinner } from "../../components/ui";
import { api, assetUrl } from "../../lib/api";

const blank = { name: "", party: "Independent", bio: "", photo_url: null, display_order: 0 };

export default function CandidateManagement() {
  const { id } = useParams();
  const [election, setElection] = useState(null);
  const [error, setError] = useState("");
  const [form, setForm] = useState(null);
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => api(`/api/admin/elections/${id}`).then(setElection).catch((e) => setError(e.message)), [id]);
  useEffect(() => { load(); }, [load]);

  if (!election) return error ? <Alert tone="error">{error}</Alert> : <PageLoader />;
  const editable = election.status === "upcoming";

  const upload = async (file) => {
    if (!file) return;
    setFormError(""); setBusy(true);
    try {
      const fd = new FormData(); fd.append("file", file);
      const r = await api("/api/admin/uploads/candidate-photo", { method: "POST", form: fd });
      setForm((f) => ({ ...f, photo_url: r.photo_url }));
    } catch (e) { setFormError(e.message); } finally { setBusy(false); }
  };

  const save = async (e) => {
    e.preventDefault(); setBusy(true); setFormError("");
    const { id: cid, election_id, ...body } = form;
    try {
      await api(cid ? `/api/admin/candidates/${cid}` : `/api/admin/elections/${id}/candidates`, { method: cid ? "PUT" : "POST", json: body });
      setForm(null); await load();
    } catch (err) { setFormError(err.message); } finally { setBusy(false); }
  };
  const remove = async (c) => {
    if (!window.confirm(`Remove ${c.name}?`)) return;
    try { await api(`/api/admin/candidates/${c.id}`, { method: "DELETE" }); await load(); } catch (err) { setError(err.message); }
  };

  return (
    <div>
      <Link to="/admin/elections" className="inline-flex items-center gap-1 text-sm text-soft-600"><ArrowLeft className="h-4 w-4" /> Elections</Link>
      <div className="mt-2"><PageHeader title={`Candidates: ${election.title}`} subtitle={<Badge value={election.status} />}
        actions={editable && <button className="btn-primary" onClick={() => { setFormError(""); setForm({ ...blank, display_order: election.candidates.length }); }}><UserPlus className="h-4 w-4" /> Add candidate</button>} /></div>
      {!editable && <div className="mb-4"><Alert tone="warn">Candidates cannot be changed after an election has started.</Alert></div>}
      <Alert tone="error">{error}</Alert>
      {election.candidates.length === 0 ? <Empty icon={UserPlus} title="No candidates yet">Add at least two candidates before the election starts.</Empty> : (
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          {election.candidates.map((c) => (
            <article key={c.id} className="card flex gap-4">
              <Avatar src={assetUrl(c.photo_url)} name={c.name} className="h-20 w-20 shrink-0" />
              <div className="min-w-0 flex-1">
                <h2 className="truncate font-bold">{c.name}</h2>
                <p className="text-sm font-medium text-royal-600">{c.party}</p>
                <p className="mt-1 line-clamp-2 text-sm text-soft-600">{c.bio}</p>
                {editable && (
                  <div className="mt-3 flex gap-2">
                    <button className="btn-ghost btn-sm" onClick={() => { setFormError(""); setForm(c); }}><Pencil className="h-4 w-4" /> Edit</button>
                    <button className="btn-ghost btn-sm !text-red-600" onClick={() => remove(c)}><Trash2 className="h-4 w-4" /> Remove</button>
                  </div>
                )}
              </div>
            </article>
          ))}
        </div>
      )}

      <Modal open={!!form} title={form?.id ? "Edit candidate" : "Add candidate"} onClose={() => setForm(null)}>
        {form && (
          <form onSubmit={save} className="space-y-4">
            <Alert tone="error">{formError}</Alert>
            <div className="flex items-center gap-4">
              <Avatar src={assetUrl(form.photo_url)} name={form.name || "?"} className="h-20 w-20" />
              <label className="btn-ghost btn-sm cursor-pointer"><ImageUp className="h-4 w-4" /> Upload photo
                <input type="file" accept="image/jpeg,image/png" className="sr-only" onChange={(e) => upload(e.target.files[0])} />
              </label>
            </div>
            <Field id="cname" label="Full name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required minLength={2} />
            <Field id="party" label="Party" value={form.party} onChange={(e) => setForm({ ...form, party: e.target.value })} required />
            <div>
              <label className="label" htmlFor="bio">Profile</label>
              <textarea id="bio" className="input min-h-[96px]" value={form.bio} onChange={(e) => setForm({ ...form, bio: e.target.value })} maxLength={2000} />
            </div>
            <button className="btn-primary w-full" disabled={busy}>{busy && <Spinner />} Save candidate</button>
          </form>
        )}
      </Modal>
    </div>
  );
}
