import { useEffect, useState } from "react";
import { api, hasToken, setToken, type User } from "./api";
import AskPage, { type Seed } from "./pages/Ask";
import ConnectionsPage from "./pages/Connections";
import HistoryPage from "./pages/History";
import SavedPage from "./pages/Saved";
import SignIn from "./pages/SignIn";
import TablesPage from "./pages/Tables";
import { SessionCtx, ToastProvider, type Session } from "./ui";

type Page = "ask" | "history" | "saved" | "connections" | "tables";
const NAV: { id: Page; label: string; admin?: boolean }[] = [
  { id: "ask", label: "Ask" }, { id: "history", label: "History" }, { id: "saved", label: "Saved queries" },
  { id: "connections", label: "Connections" }, { id: "tables", label: "Tables", admin: true },
];

export default function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [checking, setChecking] = useState(hasToken());
  const [page, setPage] = useState<Page>("ask");
  const [seed, setSeed] = useState<Seed | null>(null);

  const signOut = () => { setToken(""); setSession(null); };
  const load = () =>
    api<{ user: User; llm_provider: string; suggestions: string[] }>("/me")
      .then((m) => setSession({ user: m.user, llmProvider: m.llm_provider, suggestions: m.suggestions, signOut }))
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
              {NAV.filter((n) => !n.admin || session.user.role === "admin").map((n) => (
                <button key={n.id} className={page === n.id ? "on" : ""} aria-current={page === n.id ? "page" : undefined}
                  onClick={() => { if (n.id === "ask") setSeed(null); setPage(n.id); }}>{n.label}</button>
              ))}
            </nav>
            <div className="side-foot">
              <div><b>{session.user.name}</b><div className="muted small">{session.user.role} · {session.llmProvider} model</div></div>
              <button className="btn sm" onClick={signOut}>Sign out</button>
            </div>
          </aside>
          <main className="main">
            {page === "ask" && <AskPage key={seed ? JSON.stringify(seed) : "new"} seed={seed} />}
            {page === "history" && <HistoryPage onOpen={open} />}
            {page === "saved" && <SavedPage onOpen={open} />}
            {page === "connections" && <ConnectionsPage onTables={() => setPage("tables")} />}
            {page === "tables" && <TablesPage />}
          </main>
        </div>
      </ToastProvider>
    </SessionCtx.Provider>
  );
}
