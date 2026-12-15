export type Role = "admin" | "editor" | "viewer";
export interface User { id: number; email: string; name: string; role: Role }
export interface Connection {
  id: number; name: string; type: string; host: string; port: number | null; database: string;
  warehouse: string; role: string; row_limit: number; timeout_s: number; last_synced_at: string | null;
  table_count: number; included_count: number; has_credential: boolean; agent_id: number | null;
}
export interface Agent {
  id: number; name: string; provider: "fake" | "ollama" | "anthropic"; model: string; base_url: string;
  max_tokens: number; is_default: boolean; has_key: boolean;
}
export interface Preferences { default_connection_id: number | null; results_page_size: number }
export interface Check { name: string; status: "ok" | "fail" | "skip"; detail: string }
export interface Answer {
  id: number; connection_id: number; question: string; status: "ok" | "refused" | "unsupported" | "error";
  message: string; sql: string; explanation: string; tables_used: string[]; checks: Check[];
  steps: { name: string; detail: string }[]; ran?: boolean;
}
export interface Run {
  id: number; status: "running" | "done" | "error" | "cancelled" | "blocked"; row_count: number | null;
  duration_ms: number | null; error: string; sql: string; user_edited: boolean; checks?: Check[];
}
export interface Rows { columns: string[]; rows: (string | number | boolean | null)[][]; total: number; truncated: boolean }
export interface SchemaColumn {
  id: number; name: string; data_type: string; is_pk: boolean; fk_ref: string | null;
  excluded: boolean; sensitive: boolean; description: string;
}
export interface SchemaTable {
  id: number; schema: string; name: string; kind: string; included: boolean; description: string;
  row_estimate: number | null; columns: SchemaColumn[];
}
export interface Saved { id: number; connection_id: number; name: string; description: string; sql: string; updated_at: string }

let token = localStorage.getItem("qw_token") ?? "";
export const setToken = (t: string) => { token = t; t ? localStorage.setItem("qw_token", t) : localStorage.removeItem("qw_token"); };
export const hasToken = () => !!token;

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export async function api<T = unknown>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
  const res = await fetch(`/api/v1${path}`, {
    method: init.method ?? (init.body ? "POST" : "GET"),
    headers: { "Content-Type": "application/json", ...(token ? { "X-QW-Token": token } : {}) },
    body: init.body ? JSON.stringify(init.body) : undefined,
  });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data.detail;
    const msg = typeof detail === "string" ? detail : Array.isArray(detail) ? detail.map((d: { msg: string }) => d.msg).join("; ") : res.statusText;
    throw new ApiError(res.status, msg);
  }
  return data as T;
}

export async function downloadCsv(runId: number) {
  const res = await fetch(`/api/v1/runs/${runId}/export`, { headers: { "X-QW-Token": token } });
  if (!res.ok) throw new ApiError(res.status, "These results have expired. Run the query again.");
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url; a.download = `querywise-run-${runId}.csv`; a.click();
  URL.revokeObjectURL(url);
}
