import { useState } from "react";
import { api, type Connection } from "../api";
import { Modal, errText, useAgents, useConnections, useSession, useToast } from "../ui";

interface TestResult { ok: boolean; message: string; can_write: boolean; warnings: string[] }
const LABEL: Record<string, string> = { postgres: "PostgreSQL", snowflake: "Snowflake", oracle: "Oracle" };

export default function ConnectionsPage({ onTables }: { onTables: () => void }) {
  const { user } = useSession();
  const { list, reload } = useConnections();
  const agents = useAgents().list ?? [];
  const [adding, setAdding] = useState(false);
  const [login, setLogin] = useState<Connection | null>(null);
  const [results, setResults] = useState<Record<number, TestResult | "busy">>({});
  const toast = useToast();
  const admin = user.role === "admin";

  const test = async (c: Connection) => {
    setResults((r) => ({ ...r, [c.id]: "busy" }));
    try { const t = await api<TestResult>(`/connections/${c.id}/test`, { body: {} }); setResults((r) => ({ ...r, [c.id]: t })); }
    catch (e) { setResults((r) => { const n = { ...r }; delete n[c.id]; return n; }); toast(errText(e)); }
  };
  const setAgent = async (c: Connection, agentId: number | null) => {
    const { name, type, host, port, database, warehouse, role, row_limit, timeout_s } = c;
    try { await api(`/connections/${c.id}`, { method: "PATCH", body: { name, type, host, port, database, warehouse, role, row_limit, timeout_s, agent_id: agentId } }); reload(); }
    catch (e) { toast(errText(e)); }
  };
  const sync = async (c: Connection) => {
    toast("Syncing schema…");
    try { const s = await api<{ tables: number; added: number }>(`/connections/${c.id}/sync`, { body: {} }); toast(`Found ${s.tables} tables (${s.added} new, excluded until you include them)`); reload(); }
    catch (e) { toast(errText(e)); }
  };

  return (
    <div>
      <div className="page-head">
        <div><h2 className="h3">Databases</h2><p className="muted">Databases QueryWise can ask. Each person adds their own database login, so the database's own permissions always apply.</p></div>
        {admin && <button className="btn primary" onClick={() => setAdding(true)}>Add connection</button>}
      </div>
      {list && list.length === 0 && <div className="card muted">No connections yet.{admin ? " Add one to get started." : " Ask an admin to add one."}</div>}
      <div className="conn-grid">
        {list?.map((c) => {
          const t = results[c.id];
          return (
            <div key={c.id} className="card">
              <div className="row"><h2 className="h3 grow">{c.name}</h2><span className="tag">{LABEL[c.type] ?? c.type}</span></div>
              <p className="muted small mono">{c.host}{c.port ? `:${c.port}` : ""}/{c.database}</p>
              <dl className="facts">
                <div><dt>Tables allowed</dt><dd>{c.included_count} of {c.table_count}</dd></div>
                <div><dt>Row limit</dt><dd>{c.row_limit.toLocaleString()}</dd></div>
                <div><dt>Timeout</dt><dd>{c.timeout_s}s</dd></div>
                <div><dt>Agent</dt><dd>{admin
                  ? <select aria-label={`Agent for ${c.name}`} value={c.agent_id ?? ""} onChange={(e) => setAgent(c, e.target.value ? Number(e.target.value) : null)}>
                      <option value="">Default agent</option>{agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select>
                  : (agents.find((a) => a.id === c.agent_id)?.name ?? "Default agent")}</dd></div>
              </dl>
              <div className="row">
                <span className={`tag ${c.has_credential ? "good" : "warn"}`}>{c.has_credential ? "Your login is set" : "Add your login"}</span>
                <span className="muted small">{c.last_synced_at ? `Synced ${new Date(c.last_synced_at).toLocaleString()}` : "Not synced yet"}</span>
              </div>
              {t && t !== "busy" && (
                <div className={`note ${!t.ok ? "bad" : t.can_write ? "warn" : "ok"}`}>
                  {t.message}{t.warnings.map((w) => <div key={w}>{w}</div>)}
                </div>
              )}
              <div className="row" style={{ marginTop: 14 }}>
                <button className="btn sm" onClick={() => setLogin(c)}>{c.has_credential ? "Change login" : "Add login"}</button>
                <button className="btn sm" disabled={!c.has_credential || t === "busy"} onClick={() => test(c)}>{t === "busy" ? "Testing…" : "Test"}</button>
                {admin && <button className="btn sm" disabled={!c.has_credential} onClick={() => sync(c)}>Sync schema</button>}
                {admin && <button className="btn sm" onClick={onTables}>Choose tables</button>}
              </div>
            </div>
          );
        })}
      </div>
      {adding && <AddModal onClose={() => setAdding(false)} onDone={() => { setAdding(false); reload(); }} />}
      {login && <LoginModal conn={login} onClose={() => setLogin(null)} onDone={() => { setLogin(null); reload(); toast("Login saved. It is stored encrypted and never shown again."); }} />}
    </div>
  );
}

function LoginModal({ conn, onClose, onDone }: { conn: Connection; onClose: () => void; onDone: () => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [key, setKey] = useState("");
  const [err, setErr] = useState("");
  return (
    <Modal title={`Your login for ${conn.name}`} onClose={onClose}>
      <form onSubmit={async (e) => { e.preventDefault(); try { await api(`/connections/${conn.id}/credential`, { method: "PUT", body: { username, password, private_key: key } }); onDone(); } catch (er) { setErr(errText(er)); } }}>
        <p className="muted small">Use a read-only database user if you can. Queries run as you.</p>
        <label className="field"><span>User name</span><input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="off" autoFocus /></label>
        <label className="field"><span>Password</span><input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" /></label>
        {conn.type === "snowflake" && <label className="field"><span>Or RSA private key (PEM)</span><textarea rows={3} className="code" value={key} onChange={(e) => setKey(e.target.value)} /></label>}
        {err && <div className="note bad">{err}</div>}
        <div className="row end"><button type="button" className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={!username || (!password && !key)}>Save</button></div>
      </form>
    </Modal>
  );
}

function AddModal({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState({ name: "", type: "postgres", host: "", port: "", database: "", warehouse: "", role: "", row_limit: 1000, timeout_s: 30 });
  const [err, setErr] = useState("");
  const [login, setLogin] = useState({ username: "", password: "", private_key: "" });
  const [testing, setTesting] = useState(false);
  const [result, setResult] = useState<TestResult | null>(null);
  const set = (k: string, v: string | number) => { setF({ ...f, [k]: v }); setResult(null); };
  const setLog = (k: string, v: string) => { setLogin({ ...login, [k]: v }); setResult(null); };
  const sf = f.type === "snowflake";
  const canTest = !!f.host && !!f.database && !!login.username && (!!login.password || !!login.private_key);
  const testIt = async () => {
    setTesting(true); setResult(null); setErr("");
    try { setResult(await api<TestResult>("/connections/test", { body: { ...f, name: f.name || "New connection", port: f.port ? Number(f.port) : null, ...login } })); }
    catch (er) { setErr(errText(er)); }
    finally { setTesting(false); }
  };
  return (
    <Modal title="Add connection" onClose={onClose}>
      <form onSubmit={async (e) => {
        e.preventDefault();
        try {
          const c = await api<Connection>("/connections", { body: { ...f, port: f.port ? Number(f.port) : null } });
          // A login typed for the test becomes the admin's own login for this connection.
          if (canTest) await api(`/connections/${c.id}/credential`, { method: "PUT", body: login });
          onDone();
        } catch (er) { setErr(errText(er)); }
      }}>
        <label className="field"><span>Name</span><input value={f.name} onChange={(e) => set("name", e.target.value)} autoFocus /></label>
        <label className="field"><span>Database type</span>
          <select value={f.type} onChange={(e) => set("type", e.target.value)}>{Object.entries(LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <div className="two">
          <label className="field"><span>{sf ? "Account" : "Host"}</span><input value={f.host} onChange={(e) => set("host", e.target.value)} /></label>
          {!sf && <label className="field"><span>Port</span><input inputMode="numeric" value={f.port} onChange={(e) => set("port", e.target.value)} placeholder={f.type === "oracle" ? "1521" : "5432"} /></label>}
        </div>
        <label className="field"><span>{f.type === "oracle" ? "Service name" : "Database"}</span><input value={f.database} onChange={(e) => set("database", e.target.value)} /></label>
        {sf && <div className="two">
          <label className="field"><span>Warehouse</span><input value={f.warehouse} onChange={(e) => set("warehouse", e.target.value)} /></label>
          <label className="field"><span>Read-only role</span><input value={f.role} onChange={(e) => set("role", e.target.value)} /></label></div>}
        <div className="two">
          <label className="field"><span>Row limit</span><input type="number" min={1} value={f.row_limit} onChange={(e) => set("row_limit", Number(e.target.value))} /></label>
          <label className="field"><span>Timeout (seconds)</span><input type="number" min={1} value={f.timeout_s} onChange={(e) => set("timeout_s", Number(e.target.value))} /></label></div>
        <p className="muted small">To try these settings before saving, enter a database login. If you add the connection, it is also saved as your own login for it, encrypted.</p>
        <div className="two">
          <label className="field"><span>Test user name</span><input value={login.username} onChange={(e) => setLog("username", e.target.value)} autoComplete="off" /></label>
          <label className="field"><span>Test password</span><input type="password" value={login.password} onChange={(e) => setLog("password", e.target.value)} autoComplete="new-password" /></label></div>
        {sf && <label className="field"><span>Or RSA private key (PEM)</span><textarea rows={3} className="code" value={login.private_key} onChange={(e) => setLog("private_key", e.target.value)} /></label>}
        {result && <div className={`note ${result.ok ? "ok" : "bad"}`} role="status">{result.message}{result.warnings.map((w) => <div key={w}>{w}</div>)}</div>}
        {err && <div className="note bad">{err}</div>}
        <div className="row end"><button type="button" className="btn" onClick={onClose}>Cancel</button>
          <button type="button" className="btn" disabled={!canTest || testing} onClick={testIt}>{testing ? "Testing…" : "Test connection"}</button>
          <button className="btn primary" disabled={!f.name || !f.host || !f.database}>Add</button></div>
      </form>
    </Modal>
  );
}
