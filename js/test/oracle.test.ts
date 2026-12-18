import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { Document } from "../src/index.js";

/** Rust CLI（pixel-cli）が記録した1手の遷移 */
interface Transition {
  before: unknown;
  op: { op: "paint" | "erase"; x: number; y: number; color?: string; discard?: boolean };
  after: unknown;
  changed: boolean;
}

const here = dirname(fileURLToPath(import.meta.url));
const transitions = (
  JSON.parse(readFileSync(join(here, "fixtures", "oracle", "transitions.json"), "utf8")) as { transitions: Transition[] }
).transitions;

describe("Rust CLI（正解）との遷移の照合", () => {
  it("遷移が十分な数ある", () => {
    expect(transitions.length).toBeGreaterThanOrEqual(90);
  });

  transitions.forEach((t, index) => {
    const label = `${index}: ${t.op.op} (${t.op.x},${t.op.y})${t.op.discard ? " discard" : ""}`;
    it(`${label} の結果が CLI と一致する`, () => {
      const doc = Document.fromJson(JSON.stringify(t.before));
      const options = { discardDetail: t.op.discard === true };
      const changed =
        t.op.op === "paint"
          ? doc.paint(t.op.x, t.op.y, t.op.color!, options)
          : doc.erase(t.op.x, t.op.y, options);
      expect(changed).toBe(t.changed);
      expect(JSON.parse(doc.toJson())).toEqual(t.after);
    });
  });

  it("CLI が書いた作品は、読んで書いても同じ内容になる", () => {
    for (const t of transitions) {
      const doc = Document.fromJson(JSON.stringify(t.before));
      expect(JSON.parse(doc.toJson())).toEqual(t.before);
    }
  });
});
