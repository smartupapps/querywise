import { useState } from "react";
import { api, type Preferences } from "../api";
import { errText, useConnections, useSession, useToast } from "../ui";

export default function PreferencesTab() {
  const { prefs, setPrefs } = useSession();
  const { list } = useConnections();
  const toast = useToast();
  const [f, setF] = useState<Preferences>(prefs);
  return (
    <div className="card" style={{ maxWidth: 520 }}>
      <h2 className="h3">User preferences</h2>
      <p className="muted small">These apply only to you.</p>
      <form onSubmit={async (e) => {
        e.preventDefault();
        try { setPrefs(await api<Preferences>("/me/preferences", { method: "PUT", body: f })); toast("Preferences saved"); }
        catch (er) { toast(errText(er)); }
      }}>
        <label className="field"><span>Default connection on the Ask page</span>
          <select value={f.default_connection_id ?? ""} onChange={(e) => setF({ ...f, default_connection_id: e.target.value ? Number(e.target.value) : null })}>
            <option value="">First connection</option>
            {list?.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.type})</option>)}
          </select></label>
        <label className="field"><span>Rows shown at a time in results</span>
          <select value={f.results_page_size} onChange={(e) => setF({ ...f, results_page_size: Number(e.target.value) })}>
            {[25, 50, 100, 250, 500, 1000].map((n) => <option key={n} value={n}>{n}</option>)}
          </select></label>
        <div className="row end"><button className="btn primary">Save</button></div>
      </form>
    </div>
  );
}
