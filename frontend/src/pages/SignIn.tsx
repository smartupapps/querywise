import { useEffect, useState } from "react";
import { api, setToken, type User } from "../api";
import { errText, useToast } from "../ui";

export default function SignIn({ onSignedIn }: { onSignedIn: () => void }) {
  const [users, setUsers] = useState<User[]>([]);
  const toast = useToast();
  useEffect(() => { api<User[]>("/auth/dev-users").then(setUsers).catch((e) => toast(errText(e))); }, [toast]);
  const login = async (email: string) => {
    try { setToken((await api<{ token: string }>("/auth/dev-login", { body: { email } })).token); onSignedIn(); }
    catch (e) { toast(errText(e)); }
  };
  return (
    <div className="signin">
      <div className="card">
        <div className="brand"><span className="logo">Q</span> QueryWise</div>
        <h1>Sign in</h1>
        <p className="muted">Development login. Pick a seeded user; production uses your company's single sign-on.</p>
        {users.map((u) => (
          <button key={u.id} className="btn userbtn" onClick={() => login(u.email)}>
            <span>{u.name}</span><span className="tag">{u.role}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
