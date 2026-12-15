import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, type Agent, type Connection, type Preferences, type User } from "./api";

export interface Session {
  user: User; suggestions: string[]; prefs: Preferences; setPrefs: (p: Preferences) => void; signOut: () => void;
}
export const SessionCtx = createContext<Session>(null as never);
export const useSession = () => useContext(SessionCtx);

const ToastCtx = createContext<(msg: string) => void>(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [msg, setMsg] = useState("");
  const timer = useRef<number>();
  const show = useCallback((m: string) => {
    setMsg(m);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setMsg(""), 3500);
  }, []);
  return (
    <ToastCtx.Provider value={show}>
      {children}
      {msg && <div className="toast" role="status">{msg}</div>}
    </ToastCtx.Provider>
  );
}

export function useConnections() {
  const [list, setList] = useState<Connection[] | null>(null);
  const reload = useCallback(() => api<Connection[]>("/connections").then(setList), []);
  useEffect(() => { reload(); }, [reload]);
  return { list, reload };
}

export function ConnectionSelect({ list, value, onChange }: { list: Connection[]; value: number | null; onChange: (id: number) => void }) {
  return (
    <label className="conn">
      <span className="sr-only" style={{ position: "absolute", left: -9999 }}>Database connection</span>
      <select value={value ?? ""} onChange={(e) => onChange(Number(e.target.value))} aria-label="Database connection">
        {list.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.type})</option>)}
      </select>
    </label>
  );
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [onClose]);
  return (
    <div className="modal-bg" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={title}>
        <h2 className="h3" style={{ marginBottom: 8 }}>{title}</h2>
        {children}
      </div>
    </div>
  );
}

export const errText = (e: unknown) => (e instanceof Error ? e.message : String(e));

export function useAgents() {
  const [list, setList] = useState<Agent[] | null>(null);
  const reload = useCallback(() => api<Agent[]>("/agents").then(setList), []);
  useEffect(() => { reload(); }, [reload]);
  return { list, reload };
}
