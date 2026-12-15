import { useState } from "react";
import { useSession } from "../ui";
import AgentsTab from "./Agents";
import ConnectionsPage from "./Connections";
import PreferencesTab from "./Preferences";
import TablesPage from "./Tables";

export type ConfigTab = "database" | "agents" | "preferences";
const TABS: { id: ConfigTab; label: string }[] = [
  { id: "database", label: "Database" }, { id: "agents", label: "Agents" }, { id: "preferences", label: "User preferences" },
];

export default function ConfigurationPage({ tab, onTab }: { tab: ConfigTab; onTab: (t: ConfigTab) => void }) {
  const { user } = useSession();
  const [showTables, setShowTables] = useState(false);
  return (
    <div>
      <h1 className="title">Configuration</h1>
      <div className="tabs" role="tablist" aria-label="Configuration">
        {TABS.map((t) => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} className={tab === t.id ? "on" : ""}
            onClick={() => { onTab(t.id); setShowTables(false); }}>{t.label}</button>
        ))}
      </div>
      <div role="tabpanel">
        {tab === "database" && (showTables && user.role === "admin"
          ? <div><button className="btn sm" style={{ marginBottom: 12 }} onClick={() => setShowTables(false)}>← Back to connections</button><TablesPage /></div>
          : <ConnectionsPage onTables={() => setShowTables(true)} />)}
        {tab === "agents" && <AgentsTab />}
        {tab === "preferences" && <PreferencesTab />}
      </div>
    </div>
  );
}
