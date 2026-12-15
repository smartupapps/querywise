import { useState } from "react";
import { api, type Agent } from "../api";
import { Modal, errText, useAgents, useConnections, useSession, useToast } from "../ui";

interface TestResult { ok: boolean; message: string; latency_ms: number }
const LABEL: Record<string, string> = { fake: "Test model (no key)", ollama: "Ollama (local)", anthropic: "Anthropic Claude" };

export default function AgentsTab() {
  const { user } = useSession();
  const { list, reload } = useAgents();
  const conns = useConnections().list ?? [];
  const [editing, setEditing] = useState<Agent | "new" | null>(null);
  const [results, setResults] = useState<Record<number, TestResult | "busy">>({});
  const toast = useToast();
  const admin = user.role === "admin";

  const test = async (a: Agent) => {
    setResults((r) => ({ ...r, [a.id]: "busy" }));
    try { const t = await api<TestResult>(`/agents/${a.id}/test`, { body: {} }); setResults((r) => ({ ...r, [a.id]: t })); }
    catch (e) { setResults((r) => { const n = { ...r }; delete n[a.id]; return n; }); toast(errText(e)); }
  };
  const remove = async (a: Agent) => {
    try { await api(`/agents/${a.id}`, { method: "DELETE" }); reload(); toast(`Deleted ${a.name}`); } catch (e) { toast(errText(e)); }
  };

  return (
    <div>
      <div className="page-head">
        <div><h2 className="h3">Agents</h2><p className="muted">The AI models that write SQL. Assign one to a connection in the Database tab, or leave connections on the default agent. API keys are stored encrypted and never shown again.</p></div>
        {admin && <button className="btn primary" onClick={() => setEditing("new")}>Add agent</button>}
      </div>
      <div className="conn-grid">
        {list?.map((a) => {
          const t = results[a.id];
          const used = conns.filter((c) => c.agent_id === a.id).length;
          return (
            <div key={a.id} className="card">
              <div className="row"><h2 className="h3 grow">{a.name}</h2>{a.is_default && <span className="tag good">Default</span>}<span className="tag">{LABEL[a.provider]}</span></div>
              <dl className="facts">
                <div><dt>Model</dt><dd>{a.model || "n/a"}</dd></div>
                {a.provider === "ollama" && <div><dt>Server</dt><dd>{a.base_url || "default"}</dd></div>}
                <div><dt>Used by</dt><dd>{a.is_default ? "connections without their own agent" : `${used} connection${used === 1 ? "" : "s"}`}</dd></div>
              </dl>
              {a.provider === "anthropic" && <span className={`tag ${a.has_key ? "good" : "warn"}`}>{a.has_key ? "API key set" : "No API key"}</span>}
              {t && t !== "busy" && <div className={`note ${t.ok ? "ok" : "bad"}`}>{t.message} ({t.latency_ms} ms)</div>}
              {admin && (
                <div className="row" style={{ marginTop: 14 }}>
                  <button className="btn sm" onClick={() => setEditing(a)}>Edit</button>
                  <button className="btn sm" disabled={t === "busy"} onClick={() => test(a)}>{t === "busy" ? "Testing…" : "Test"}</button>
                  <button className="btn sm" disabled={a.is_default} title={a.is_default ? "Make another agent the default first" : ""} onClick={() => remove(a)}>Delete</button>
                </div>
              )}
            </div>
          );
        })}
      </div>
      {editing && <AgentModal agent={editing === "new" ? null : editing} onClose={() => setEditing(null)} onDone={() => { setEditing(null); reload(); }} />}
    </div>
  );
}

function AgentModal({ agent, onClose, onDone }: { agent: Agent | null; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState({
    name: agent?.name ?? "", provider: agent?.provider ?? "anthropic", model: agent?.model ?? "", base_url: agent?.base_url ?? "",
    max_tokens: agent?.max_tokens ?? 1500, api_key: "", is_default: agent?.is_default ?? false,
  });
  const [err, setErr] = useState("");
  const set = (k: string, v: string | number | boolean) => setF({ ...f, [k]: v });
  return (
    <Modal title={agent ? `Edit ${agent.name}` : "Add agent"} onClose={onClose}>
      <form onSubmit={async (e) => {
        e.preventDefault();
        try { await api(agent ? `/agents/${agent.id}` : "/agents", { method: agent ? "PATCH" : "POST", body: f }); onDone(); }
        catch (er) { setErr(errText(er)); }
      }}>
        <label className="field"><span>Name</span><input value={f.name} onChange={(e) => set("name", e.target.value)} autoFocus /></label>
        <label className="field"><span>Provider</span>
          <select value={f.provider} onChange={(e) => set("provider", e.target.value)}>{Object.entries(LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        {f.provider !== "fake" && <label className="field"><span>Model</span>
          <input value={f.model} onChange={(e) => set("model", e.target.value)} placeholder={f.provider === "ollama" ? "qwen2.5-coder:7b" : "claude-sonnet-5-5"} /></label>}
        {f.provider === "ollama" && <label className="field"><span>Ollama server URL</span><input value={f.base_url} onChange={(e) => set("base_url", e.target.value)} placeholder="http://localhost:11434" /></label>}
        {f.provider === "anthropic" && <label className="field"><span>API key</span>
          <input type="password" value={f.api_key} autoComplete="new-password" onChange={(e) => set("api_key", e.target.value)}
            placeholder={agent?.has_key ? "Saved. Type to replace it." : "sk-ant-…"} /></label>}
        {f.provider !== "fake" && <label className="field"><span>Max output tokens</span><input type="number" min={100} value={f.max_tokens} onChange={(e) => set("max_tokens", Number(e.target.value))} /></label>}
        <label className="row"><input type="checkbox" checked={f.is_default} disabled={agent?.is_default} onChange={(e) => set("is_default", e.target.checked)} /> Use as the default agent</label>
        {err && <div className="note bad">{err}</div>}
        <div className="row end"><button type="button" className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={!f.name}>{agent ? "Save" : "Add"}</button></div>
      </form>
    </Modal>
  );
}
