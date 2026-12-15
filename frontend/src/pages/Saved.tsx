import { useCallback, useEffect, useState } from "react";
import { api, type Saved } from "../api";
import { Sql } from "../highlight";
import { Modal, errText, useSession, useToast } from "../ui";
import type { Seed } from "./Ask";

export default function SavedPage({ onOpen }: { onOpen: (s: Seed) => void }) {
  const { user } = useSession();
  const [q, setQ] = useState("");
  const [items, setItems] = useState<Saved[] | null>(null);
  const [edit, setEdit] = useState<Saved | null>(null);
  const toast = useToast();
  const load = useCallback(() => api<Saved[]>(`/saved-queries?q=${encodeURIComponent(q)}`).then(setItems).catch((e) => toast(errText(e))), [q, toast]);
  useEffect(() => { const t = window.setTimeout(load, 200); return () => window.clearTimeout(t); }, [load]);
  const canEdit = user.role !== "viewer";
  return (
    <div>
      <div className="page-head"><div><h1 className="title">Saved queries</h1><p className="muted">Queries you saved with a name and description.</p></div></div>
      <div className="toolbar"><input type="search" placeholder="Search saved queries" aria-label="Search saved queries" value={q} onChange={(e) => setQ(e.target.value)} style={{ maxWidth: 420 }} /></div>
      {items && items.length === 0 && <div className="card muted">No saved queries yet. Ask a question, then press Save.</div>}
      <ul className="list">
        {items?.map((s) => (
          <li key={s.id} className="card">
            <div className="card-head">
              <div><h2 className="h3">{s.name}</h2><p className="muted">{s.description}</p></div>
              <div className="row">
                <button className="btn sm primary" onClick={() => onOpen({ connectionId: s.connection_id, sql: s.sql, savedId: s.id, title: s.name, note: s.description })}>Open</button>
                {canEdit && <button className="btn sm" onClick={() => setEdit(s)}>Rename</button>}
                {canEdit && <button className="btn sm danger" onClick={async () => {
                  if (!window.confirm(`Delete “${s.name}”?`)) return;
                  await api(`/saved-queries/${s.id}`, { method: "DELETE" }).then(load).catch((e) => toast(errText(e)));
                }}>Delete</button>}
              </div>
            </div>
            <Sql sql={s.sql} />
          </li>
        ))}
      </ul>
      {edit && (
        <Modal title="Rename saved query" onClose={() => setEdit(null)}>
          <form onSubmit={async (e) => {
            e.preventDefault();
            try { await api(`/saved-queries/${edit.id}`, { method: "PATCH", body: { name: edit.name, description: edit.description } }); setEdit(null); load(); }
            catch (er) { toast(errText(er)); }
          }}>
            <label className="field"><span>Name</span><input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></label>
            <label className="field"><span>Description</span><textarea rows={3} value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} /></label>
            <div className="row end"><button type="button" className="btn" onClick={() => setEdit(null)}>Cancel</button>
              <button className="btn primary" disabled={!edit.name.trim() || !edit.description.trim()}>Save</button></div>
          </form>
        </Modal>
      )}
    </div>
  );
}
