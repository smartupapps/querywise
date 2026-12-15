import { useEffect, useMemo, useState } from "react";
import { api, downloadCsv, type Rows, type Run } from "./api";
import { errText, useSession, useToast } from "./ui";

export function Results({ run, onCancel }: { run: Run; onCancel: () => void }) {
  const toast = useToast();
  const { prefs } = useSession();
  const [shown, setShown] = useState(prefs.results_page_size);
  const [data, setData] = useState<Rows | null>(null);
  const [sort, setSort] = useState<{ col: number; dir: 1 | -1 } | null>(null);

  useEffect(() => {
    setData(null);
    setShown(prefs.results_page_size);
    if (run.status === "done") api<Rows>(`/runs/${run.id}/rows?limit=1000`).then(setData).catch((e) => toast(errText(e)));
  }, [run.id, run.status, toast, prefs.results_page_size]);

  const rows = useMemo(() => {
    if (!data || !sort) return data?.rows ?? [];
    return [...data.rows].sort((a, b) => {
      const x = a[sort.col], y = b[sort.col];
      if (x === y) return 0;
      if (x === null) return 1;
      if (y === null) return -1;
      return (x < y ? -1 : 1) * sort.dir;
    });
  }, [data, sort]);

  if (run.status === "running")
    return (
      <div className="card" aria-live="polite">
        <div className="row"><span className="spin" /> <b>Running under your database login…</b>
          <span className="grow" /><button className="btn sm" onClick={onCancel}>Cancel</button></div>
      </div>
    );
  if (run.status === "blocked" || run.status === "error" || run.status === "cancelled")
    return (
      <div className="card">
        <div className="note bad" style={{ marginTop: 0 }}>
          <b>{run.status === "blocked" ? "Blocked before running. " : run.status === "cancelled" ? "" : "The query failed. "}</b>{run.error}
        </div>
      </div>
    );
  if (!data) return <div className="card"><span className="spin" /> Loading rows…</div>;
  const isNum = (i: number) => typeof data.rows.find((r) => r[i] !== null)?.[i] === "number";
  return (
    <div className="card">
      <div className="card-head">
        <div>
          <h3 className="h3">Result</h3>
          <p className="muted small">
            {data.total} row{data.total === 1 ? "" : "s"} · {run.duration_ms ?? 0} ms
            {data.truncated && " · more rows exist but the row limit stopped the query"}
          </p>
        </div>
        <button className="btn sm" onClick={() => downloadCsv(run.id).catch((e) => toast(errText(e)))}>Download CSV</button>
      </div>
      <div className="grid-wrap">
        <table className="grid">
          <thead><tr>
            {data.columns.map((c, i) => (
              <th key={c} className={isNum(i) ? "num" : ""} aria-sort={sort?.col === i ? (sort.dir === 1 ? "ascending" : "descending") : "none"}>
                <button onClick={() => setSort(sort?.col === i ? { col: i, dir: (-sort.dir) as 1 | -1 } : { col: i, dir: 1 })}>
                  {c} {sort?.col === i ? (sort.dir === 1 ? "▲" : "▼") : ""}
                </button>
              </th>
            ))}
          </tr></thead>
          <tbody>
            {rows.slice(0, shown).map((r, ri) => (
              <tr key={ri}>{r.map((v, ci) => <td key={ci} className={isNum(ci) ? "num" : ""}>{v === null ? <span className="muted">null</span> : String(v)}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > shown && (
        <div className="row end">
          <span className="muted small grow">Showing {shown} of {rows.length} rows</span>
          <button className="btn sm" onClick={() => setShown(shown + prefs.results_page_size)}>Show more</button>
        </div>
      )}
    </div>
  );
}

export function useRunner() {
  const [run, setRun] = useState<Run | null>(null);
  const toast = useToast();

  useEffect(() => {
    if (!run || run.status !== "running") return;
    const t = window.setInterval(() => api<Run>(`/runs/${run.id}`).then((r) => setRun((cur) => (cur?.id === r.id ? { ...r, checks: cur.checks } : cur))), 500);
    return () => window.clearInterval(t);
  }, [run]);

  return {
    run,
    clear: () => setRun(null),
    start: async (body: Record<string, unknown>) => {
      setRun(null);
      try { setRun(await api<Run>("/runs", { body })); } catch (e) { toast(errText(e)); }
    },
    cancel: () => run && api(`/runs/${run.id}/cancel`, { method: "POST", body: {} }).catch((e) => toast(errText(e))),
  };
}
