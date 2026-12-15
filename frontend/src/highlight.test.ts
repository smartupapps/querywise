import { describe, expect, it } from "vitest";
import { tokenize } from "./highlight";

describe("tokenize", () => {
  it("marks keywords, functions, strings and numbers", () => {
    const t = tokenize("SELECT COUNT(*) FROM shop.orders WHERE status = 'x' LIMIT 5");
    const cls = (text: string) => t.find((x) => x.text === text)?.cls;
    expect(cls("SELECT")).toBe("t-k");
    expect(cls("COUNT")).toBe("t-f");
    expect(cls("'x'")).toBe("t-s");
    expect(cls("5")).toBe("t-n");
  });
  it("round-trips the text", () => {
    const sql = "select a, b -- note\nfrom t";
    expect(tokenize(sql).map((x) => x.text).join("")).toBe(sql);
  });
});
