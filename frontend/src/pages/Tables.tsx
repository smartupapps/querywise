import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type SchemaColumn, type SchemaTable } from "../api";
import { ConnectionSelect, errText, useConnections, useToast } from "../ui";

type TPatch = { included?: boolean; description?: string };
type CPatch = { excluded?: boolean; sensitive?: boolean; description?: string };

export default function TablesPage() {
  const { list } = useConnections();
  const toast = useToast();
  const [connId, setConnId] = useState<number | null>(null);
  const [tables, setTables] = useState<SchemaTable[]>([]);
  const [tp, setTp] = useState<Record<number, TPatch>>({});
  const [cp, setCp] = useState<Record<number, CPatch>>({});
  const [q, setQ] = useState("");
  const [sel, setSel] = useState<number | null>(null);
  const conn = connId ?? list?.[0]?.id ?? null;

  const load = useCallback(() => {
    if (conn === null) return;
    api<SchemaTable[]>(`/connections/${conn}/schema`).then((t) => { setTables(t); setTp({}); setCp({}); }).catch((e) => toast(errText(e)));
  }, [conn, toast]);
  useEffect(load, [load]);

  const view = useMemo(() => tables.map((t) => ({
    ...t, ...tp[t.id], columns: t.columns.map((c) => ({ ...c, ...cp[c.id] })),
  })), [tables, tp, cp]);
  const visible = view.filter((t) => `${t.schema}.${t.name} ${t.description}`.toLowerCase().includes(q.toLowerCase()));
  const schemas = [...new Set(visible.map((t) => t.schema))];
  const selected = view.find((t) => t.id === sel);
  const dirty = Object.keys(tp).length + Object.keys(cp).length;

  const setIncluded = (ids: number[], v: boolean) => setTp((p) => ({ ...p, ...Object.fromEntries(ids.map((id) => [id, { ...p[id], included: v }])) }));
  const save = async () => {
    try {
      await api(`/connections/${conn}/schema`, { method: "PATCH", body: {
        tables: Object.entries(tp).map(([id, v]) => ({ id: Number(id), ...v })),
        columns: Object.entries(cp).map(([id, v]) => ({ id: Number(id), ...v })) } });
      toast("Saved"); load();
    } catch (e) { toast(errText(e)); }
  };
  const patchCol = (c: SchemaColumn, v: CPatch) => setCp((p) => ({ ...p, [c.id]: { ...p[c.id], ...v } }));

  return (
    <div>
      <div className="page-head"><div><h1 className="title">Tables</h1>
        <p className="muted">Choose which tables the AI may use. Hidden columns never reach the AI; sensitive columns block any query that selects or filters on them.</p></div>
        {list && conn !== null && <ConnectionSelect list={list} value={conn} onChange={(id) => { setConnId(id); setSel(null); }} />}</div>
      <div className="stats">
        <div><b>{view.filter((t) => t.included).length}</b><span>tables the AI may use</span></div>
        <div><b>{view.filter((t) => !t.included).length}</b><span>excluded</span></div>
        <div><b>{view.flatMap((t) => t.columns).filter((c) => c.sensitive).length}</b><span>sensitive columns</span></div>
      </div>
      <div className="toolbar">
        <input type="search" placeholder="Search tables" aria-label="Search tables" value={q} onChange={(e) => setQ(e.target.value)} style={{ maxWidth: 320 }} />
        <button className="btn sm" onClick={() => setIncluded(visible.map((t) => t.id), true)}>Include shown</button>
        <button className="btn sm" onClick={() => setIncluded(visible.map((t) => t.id), false)}>Exclude shown</button>
      </div>
      {tables.length === 0 && <div className="card muted">No tables yet. Press “Sync schema” on the Connections page.</div>}
      <div className="tables-layout">
        <div className="card">
          <ul className="tree">
            {schemas.map((s) => (
              <li key={s}><div className="sname">{s}</div>
                <ul className="tree" style={{ marginLeft: 12 }}>
                  {visible.filter((t) => t.schema === s).map((t) => (
                    <li key={t.id} className={`trow ${sel === t.id ? "sel" : ""} ${t.included ? "" : "off"}`}>
                      <input type="checkbox" checked={t.included} aria-label={`Allow ${t.schema}.${t.name}`} onChange={(e) => setIncluded([t.id], e.target.checked)} />
                      <button className="tname" onClick={() => setSel(t.id)}>
                        <span className="mono">{t.name}</span>
                        {t.kind === "view" && <span className="tag">view</span>}
                        {t.columns.some((c) => c.sensitive) && <span className="tag warn">sensitive</span>}
                        {t.row_estimate != null && t.row_estimate >= 0 && <span className="muted small">~{t.row_estimate.toLocaleString()} rows</span>}
                      </button>
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </div>
        <div className="card">
          {!selected ? <p className="muted">Select a table to describe it and hide or flag columns.</p> : (
            <>
              <h2 className="h3 mono">{selected.schema}.{selected.name}</h2>
              <label className="field"><span>Description for the AI</span>
                <input value={selected.description} onChange={(e) => setTp((p) => ({ ...p, [selected.id]: { ...p[selected.id], description: e.target.value } }))} placeholder="One line, useful where names are cryptic" /></label>
              <table className="cols" style={{ marginTop: 16 }}>
                <thead><tr><th>Column</th><th>Hide</th><th>Sensitive</th><th>Note</th></tr></thead>
                <tbody>{selected.columns.map((c) => (
                  <tr key={c.id} className={c.excluded ? "off" : ""}>
                    <td><span className="mono">{c.name}</span><div className="muted small">{c.data_type}{c.is_pk ? " · key" : ""}{c.fk_ref ? ` → ${c.fk_ref.split(".").slice(0, 2).join(".")}` : ""}</div></td>
                    <td><input type="checkbox" checked={c.excluded} aria-label={`Hide ${c.name}`} onChange={(e) => patchCol(c, { excluded: e.target.checked })} /></td>
                    <td><input type="checkbox" checked={c.sensitive} aria-label={`Mark ${c.name} sensitive`} onChange={(e) => patchCol(c, { sensitive: e.target.checked })} /></td>
                    <td><input className="cell-input" value={c.description} aria-label={`Note for ${c.name}`} onChange={(e) => patchCol(c, { description: e.target.value })} /></td>
                  </tr>))}</tbody>
              </table>
            </>
          )}
        </div>
      </div>
      {dirty > 0 && (
        <div className="savebar"><span>{dirty} unsaved change{dirty === 1 ? "" : "s"}</span>
          <button className="btn sm" onClick={load}>Discard</button><button className="btn sm primary" onClick={save}>Save changes</button></div>
      )}
    </div>
  );
}
