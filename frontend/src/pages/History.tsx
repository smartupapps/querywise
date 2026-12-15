import { useEffect, useState } from "react";
import { api, type Answer } from "../api";
import { errText, useToast } from "../ui";
import type { Seed } from "./Ask";

export default function HistoryPage({ onOpen }: { onOpen: (s: Seed) => void }) {
  const [q, setQ] = useState("");
  const [items, setItems] = useState<Answer[] | null>(null);
  const toast = useToast();
  useEffect(() => {
    const t = window.setTimeout(() => api<Answer[]>(`/history?q=${encodeURIComponent(q)}`).then(setItems).catch((e) => toast(errText(e))), 200);
    return () => window.clearTimeout(t);
  }, [q, toast]);
  return (
    <div>
      <div className="page-head"><div><h1 className="title">History</h1><p className="muted">Every question you asked, its SQL, and whether it ran.</p></div></div>
      <div className="toolbar"><input type="search" placeholder="Search questions and SQL" aria-label="Search history" value={q} onChange={(e) => setQ(e.target.value)} style={{ maxWidth: 420 }} /></div>
      {items && items.length === 0 && <div className="card muted">Nothing here yet. Ask a question first.</div>}
      <ul className="list">
        {items?.map((h) => (
          <li key={h.id} className="card row">
            <div className="grow">
              <button className="hist-q" onClick={() => onOpen({ connectionId: h.connection_id, answer: h })}>{h.question}</button>
              <div className="muted small">{h.tables_used.join(", ") || h.message}</div>
            </div>
            <span className={`tag ${h.status === "ok" ? "good" : "warn"}`}>{h.status === "ok" ? "answered" : h.status}</span>
            <span className={`tag ${h.ran ? "good" : ""}`}>{h.ran ? "ran" : "not run"}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
