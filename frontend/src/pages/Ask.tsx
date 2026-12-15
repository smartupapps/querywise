import { useState } from "react";
import { api, type Answer } from "../api";
import { Sql } from "../highlight";
import { Results, useRunner } from "../Results";
import { ConnectionSelect, Modal, errText, useConnections, useSession, useToast } from "../ui";

export interface Seed { connectionId: number; answer?: Answer; sql?: string; savedId?: number; title?: string; note?: string }

export default function AskPage({ seed }: { seed: Seed | null }) {
  const { user, suggestions, prefs } = useSession();
  const toast = useToast();
  const { list } = useConnections();
  const [connId, setConnId] = useState<number | null>(seed?.connectionId ?? null);
  const [text, setText] = useState(seed?.answer?.question ?? "");
  const [loading, setLoading] = useState(false);
  const [answer, setAnswer] = useState<Answer | null>(
    seed?.answer ?? (seed?.sql ? ({ id: 0, connection_id: seed.connectionId, question: seed.title ?? "", status: "ok", message: "",
      sql: seed.sql, explanation: seed.note ?? "", tables_used: [], checks: [], steps: [] } as Answer) : null));
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [saving, setSaving] = useState(false);
  const [fb, setFb] = useState<"up" | "down" | null>(null);
  const runner = useRunner();
  const canRun = user.role !== "viewer";

  const pref = list?.find((c) => c.id === prefs.default_connection_id)?.id;
  const conn = connId ?? pref ?? list?.[0]?.id ?? null;
  const current = list?.find((c) => c.id === conn);
  const sqlNow = editing ? draft : answer?.sql ?? "";

  const ask = async (q: string) => {
    if (!q.trim() || conn === null) return;
    setLoading(true); setAnswer(null); setEditing(false); setFb(null); runner.clear();
    try { setAnswer(await api<Answer>("/ask", { body: { connection_id: conn, question: q.trim() } })); }
    catch (e) { toast(errText(e)); }
    finally { setLoading(false); }
  };

  const run = () => {
    if (!answer) return;
    const edited = editing && draft.trim() !== answer.sql.trim();
    if (answer.id) runner.start({ question_id: answer.id, ...(edited ? { sql: draft } : {}) });
    else if (seed?.savedId) runner.start({ saved_query_id: seed.savedId, ...(edited ? { sql: draft } : {}) });
    else runner.start({ connection_id: answer.connection_id, sql: sqlNow });
  };

  const copy = async () => {
    try { await navigator.clipboard.writeText(sqlNow); toast("SQL copied"); } catch { toast("Copy is blocked by the browser. Select the SQL and copy it."); }
  };

  const hero = !answer && !loading;
  return (
    <div>
      <div className={`askbox ${hero ? "hero" : ""}`}>
        {hero && <h1 className="ask-title">Ask your data anything</h1>}
        {list && list.length > 0 && conn !== null && (
          <div className="conn" style={{ marginBottom: 10, maxWidth: 320 }}><ConnectionSelect list={list} value={conn} onChange={setConnId} /></div>
        )}
        <form className="askrow" onSubmit={(e) => { e.preventDefault(); ask(text); }}>
          <textarea value={text} onChange={(e) => setText(e.target.value)} rows={2} aria-label="Your question"
            placeholder="For example: What are the top 5 products by revenue this year?"
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(text); } }} />
          <button className="btn primary" disabled={loading || !text.trim() || conn === null}>{loading ? "Working…" : "Ask"}</button>
        </form>
        {current && !current.has_credential && (
          <div className="note warn">You have not added your own login for this connection yet. Add it on the Connections page; queries run under your database account.</div>
        )}
        {hero && (
          <div className="sugg"><p>Try one of these</p>
            <div className="chips">{suggestions.map((s) => <button key={s} className="chip" onClick={() => { setText(s); ask(s); }}>{s}</button>)}</div>
          </div>
        )}
      </div>

      {loading && <div className="card" aria-live="polite"><span className="spin" /> Finding tables, writing SQL and checking it…</div>}

      {answer && answer.status !== "ok" && (
        <div className="card refused">
          <h2>{answer.status === "refused" ? "QueryWise won't run that" : answer.status === "unsupported" ? "The model couldn't answer that" : "That didn't pass the checks"}</h2>
          <p>{answer.message}</p>
          {answer.sql && <details style={{ marginTop: 12 }}><summary>Closest SQL, not checked</summary><Sql sql={answer.sql} /></details>}
        </div>
      )}

      {answer && answer.status === "ok" && (
        <div className="answer">
          <div>
            <div className="card">
              <div className="card-head">
                <h2 className="h3">{answer.question || "SQL"}</h2>
                <div className="row">
                  <button className="btn sm" onClick={copy}>Copy</button>
                  <button className="btn sm" onClick={() => { setDraft(answer.sql); setEditing(!editing); }}>{editing ? "Done editing" : "Edit"}</button>
                  <button className="btn sm" onClick={() => setSaving(true)} disabled={!canRun}>Save</button>
                  <button className="btn sm primary" onClick={run} disabled={!canRun || runner.run?.status === "running"}>Run</button>
                </div>
              </div>
              {editing ? <textarea className="code" value={draft} onChange={(e) => setDraft(e.target.value)} aria-label="Edit SQL" spellCheck={false} />
                : <Sql sql={answer.sql} />}
              {editing && <p className="muted small" style={{ marginTop: 8 }}>Edited SQL is checked again before it runs.</p>}
              {!canRun && <p className="muted small" style={{ marginTop: 8 }}>Viewers can ask and copy SQL. Ask an admin for the Editor role to run or save it.</p>}
            </div>
            {runner.run && <div style={{ marginTop: 16 }}><Results run={runner.run} onCancel={runner.cancel} /></div>}
          </div>
          <div className="answer-side">
            {answer.explanation && (
              <div className="card"><h3 className="h3">What this does</h3><p style={{ marginTop: 8 }}>{answer.explanation}</p>
                {answer.tables_used.length > 0 && <div className="chips" style={{ marginTop: 12 }}>{answer.tables_used.map((t) => <span key={t} className="chip static">{t}</span>)}</div>}
              </div>
            )}
            {answer.checks.length > 0 && (
              <div className="card"><h3 className="h3">Safety checks</h3>
                <ul className="checks">{answer.checks.map((c) => (
                  <li key={c.name} className={c.status}><span aria-hidden>{c.status === "ok" ? "✓" : c.status === "fail" ? "✕" : "–"}</span>
                    <span>{c.name}{c.detail && <span className="muted small"> · {c.detail}</span>}</span></li>))}</ul>
              </div>
            )}
            {answer.id > 0 && (
              <div className="card"><h3 className="h3">Was this right?</h3>
                <div className="row" style={{ marginTop: 10 }}>
                  <button className="btn sm" aria-pressed={fb === "up"} onClick={() => { setFb("up"); api(`/questions/${answer.id}/feedback`, { body: { rating: "up" } }).then(() => toast("Thanks for the feedback")); }}>👍 Yes</button>
                  <button className="btn sm" aria-pressed={fb === "down"} onClick={() => setFb("down")}>👎 No</button>
                </div>
                {fb === "down" && <Feedback questionId={answer.id} sql={sqlNow} onDone={() => { setFb(null); toast("Feedback saved"); }} />}
              </div>
            )}
            {answer.steps.length > 0 && (
              <div className="card"><h3 className="h3">How it was made</h3>
                <ol className="steps" style={{ marginTop: 10, paddingLeft: 18 }}>{answer.steps.map((s, i) => <li key={i}><b>{s.name}.</b> <span className="muted">{s.detail}</span></li>)}</ol>
              </div>
            )}
          </div>
        </div>
      )}

      {saving && answer && <SaveModal connectionId={answer.connection_id} sql={sqlNow} questionId={answer.id || undefined}
        defaultName={answer.question} defaultDescription={answer.explanation} onClose={() => setSaving(false)} />}
    </div>
  );
}

function Feedback({ questionId, sql, onDone }: { questionId: number; sql: string; onDone: () => void }) {
  const [comment, setComment] = useState("");
  const [corrected, setCorrected] = useState(sql);
  const toast = useToast();
  return (
    <form onSubmit={(e) => { e.preventDefault(); api(`/questions/${questionId}/feedback`, { body: { rating: "down", comment, corrected_sql: corrected === sql ? "" : corrected } }).then(onDone).catch((er) => toast(errText(er))); }}>
      <label className="field"><span>What was wrong? (optional)</span><textarea rows={2} value={comment} onChange={(e) => setComment(e.target.value)} /></label>
      <label className="field"><span>Corrected SQL (optional)</span><textarea className="code" rows={4} value={corrected} onChange={(e) => setCorrected(e.target.value)} /></label>
      <div className="row end"><button className="btn primary sm">Send</button></div>
    </form>
  );
}

function SaveModal(p: { connectionId: number; sql: string; questionId?: number; defaultName: string; defaultDescription: string; onClose: () => void }) {
  const [name, setName] = useState(p.defaultName.slice(0, 120));
  const [description, setDescription] = useState(p.defaultDescription);
  const [err, setErr] = useState("");
  const toast = useToast();
  const ok = name.trim() && description.trim();
  return (
    <Modal title="Save this query" onClose={p.onClose}>
      <form onSubmit={async (e) => {
        e.preventDefault();
        try { await api("/saved-queries", { body: { connection_id: p.connectionId, name, description, sql: p.sql, source_question_id: p.questionId } }); toast("Saved"); p.onClose(); }
        catch (er) { setErr(errText(er)); }
      }}>
        <label className="field"><span>Name (required)</span><input value={name} onChange={(e) => setName(e.target.value)} autoFocus /></label>
        <label className="field"><span>Description (required)</span><textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} /></label>
        {err && <div className="note bad">{err}</div>}
        <div className="row end"><button type="button" className="btn" onClick={p.onClose}>Cancel</button><button className="btn primary" disabled={!ok}>Save</button></div>
      </form>
    </Modal>
  );
}
