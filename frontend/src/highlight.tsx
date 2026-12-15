import { Fragment } from "react";

const KEYWORDS = new Set(`select from where group by order having limit offset fetch first rows only join inner left right full outer cross on as and or not in is null exists case when then else end distinct union all intersect except with between like ilike asc desc over partition interval current_date`.split(/\s+/));
const TOKEN = /(--[^\n]*)|('(?:[^']|'')*')|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_$]*)(\s*\()?|(\s+|.)/g;

export function tokenize(sql: string): { text: string; cls: string }[] {
  const out: { text: string; cls: string }[] = [];
  for (const m of sql.matchAll(TOKEN)) {
    const [text, comment, str, num, word, paren] = m;
    if (comment) out.push({ text, cls: "t-c" });
    else if (str) out.push({ text, cls: "t-s" });
    else if (num) out.push({ text, cls: "t-n" });
    else if (word) {
      if (KEYWORDS.has(word.toLowerCase())) out.push({ text: word, cls: "t-k" });
      else if (paren) out.push({ text: word, cls: "t-f" });
      else out.push({ text: word, cls: "" });
      if (paren) out.push({ text: paren, cls: "" });
    } else out.push({ text, cls: "" });
  }
  return out;
}

export function Sql({ sql }: { sql: string }) {
  return (
    <pre className="code" aria-label="SQL">
      {tokenize(sql).map((t, i) => (t.cls ? <span key={i} className={t.cls}>{t.text}</span> : <Fragment key={i}>{t.text}</Fragment>))}
    </pre>
  );
}
