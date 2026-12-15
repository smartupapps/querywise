import { useEffect, useState } from "react";
import { api, hasToken, setToken, type Preferences, type User } from "./api";
import AskPage, { type Seed } from "./pages/Ask";
import ConfigurationPage, { type ConfigTab } from "./pages/Configuration";
import HistoryPage from "./pages/History";
import SavedPage from "./pages/Saved";
import SignIn from "./pages/SignIn";
import { SessionCtx, ToastProvider, type Session } from "./ui";

type Page = "ask" | "history" | "saved" | "config";
const NAV: { id: Page; label: string }[] = [
  { id: "ask", label: "Ask" }, { id: "history", label: "History" }, { id: "saved", label: "Saved queries" },
  { id: "config", label: "Configuration" },
];
const TABS: ConfigTab[] = ["database", "agents", "preferences"];
const fromHash = (): { page: Page; tab: ConfigTab } => {
  const m = location.hash.match(/^#config\/(\w+)/);
  return m && TABS.includes(m[1] as ConfigTab) ? { page: "config", tab: m[1] as ConfigTab } : { page: "ask", tab: "database" };
};

export default function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [checking, setChecking] = useState(hasToken());
  const [page, setPage] = useState<Page>(() => fromHash().page);
  const [tab, setTabState] = useState<ConfigTab>(() => fromHash().tab);
  const setTab = (t: ConfigTab) => { setTabState(t); history.replaceState(null, "", `#config/${t}`); };
  const [seed, setSeed] = useState<Seed | null>(null);

  const signOut = () => { setToken(""); setSession(null); };
  const load = () =>
    Promise.all([api<{ user: User; suggestions: string[] }>("/me"), api<Preferences>("/me/preferences")])
      .then(([m, prefs]) => setSession({
        user: m.user, suggestions: m.suggestions, prefs, signOut,
        setPrefs: (p) => setSession((s) => (s ? { ...s, prefs: p } : s)),
      }))
      .catch(() => setToken(""))
      .finally(() => setChecking(false));
  useEffect(() => { if (hasToken()) load(); }, []);

  if (checking) return null;
  if (!session) return <ToastProvider><SignIn onSignedIn={load} /></ToastProvider>;

  const open = (s: Seed) => { setSeed(s); setPage("ask"); };
  return (
    <SessionCtx.Provider value={session}>
      <ToastProvider>
        <div className="shell">
          <aside className="side">
            <div className="brand"><span className="logo">Q</span> QueryWise</div>
            <nav className="nav" aria-label="Main">
              {NAV.map((n) => (
                <button key={n.id} className={page === n.id ? "on" : ""} aria-current={page === n.id ? "page" : undefined}
                  onClick={() => { if (n.id === "ask") setSeed(null); if (n.id === "config") setTab(tab); else history.replaceState(null, "", "#"); setPage(n.id); }}>{n.label}</button>
              ))}
            </nav>
            <div className="side-foot">
              <div><b>{session.user.name}</b><div className="muted small">{session.user.role}</div></div>
              <button className="btn sm" onClick={signOut}>Sign out</button>
            </div>
          </aside>
          <main className="main">
            {page === "ask" && <AskPage key={seed ? JSON.stringify(seed) : "new"} seed={seed} />}
            {page === "history" && <HistoryPage onOpen={open} />}
            {page === "saved" && <SavedPage onOpen={open} />}
            {page === "config" && <ConfigurationPage tab={tab} onTab={setTab} />}
          </main>
        </div>
      </ToastProvider>
    </SessionCtx.Provider>
  );
}
