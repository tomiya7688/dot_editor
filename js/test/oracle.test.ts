import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { Document } from "../src/index.js";

/** Rust CLI（pixel-cli）が記録した1手の操作 */
type Op =
  | { op: "paint"; x: number; y: number; color: string; discard?: boolean }
  | { op: "erase"; x: number; y: number; discard?: boolean }
  | { op: "split"; x: number; y: number }
  | { op: "split_region"; x: number; y: number; width: number; height: number }
  | { op: "discard"; x: number; y: number }
  | { op: "resolution_set"; width: number; height: number; discard?: boolean }
  | { op: "layer_add"; name: string }
  | { op: "layer_remove"; layer?: string };

/** Rust CLI（pixel-cli）が記録した1手の遷移 */
interface Transition {
  before: unknown;
  op: Op;
  after: unknown;
  changed: boolean;
}

/** Rust CLI が書き出した PNG の記録（作品JSONと、そのPNGのbase64） */
interface PngRecord {
  label: string;
  project: unknown;
  png_base64: string;
}

const here = dirname(fileURLToPath(import.meta.url));
const fixture = JSON.parse(readFileSync(join(here, "fixtures", "oracle", "transitions.json"), "utf8")) as {
  transitions: Transition[];
  pngs: PngRecord[];
};
const transitions = fixture.transitions;

/**
 * {
 *   "責務": "記録された1手の操作を Document に行い、変更の有無を返す（CLI の changed と比べるため）",
 *   "処理": [
 *     "1: 操作の種類に応じて、Document の対応する操作を呼ぶ",
 *     "2: 値を返す操作は、その結果を、値を返さない操作は true を変更の有無とする"
 *   ],
 *   "引数": {
 *     "doc": "作品", "op": "記録された操作"
 *   },
 *   "戻り値": "変更があれば true",
 *   "エラー": "Document の操作が失敗すればそのまま投げる"
 * }
 */
function applyOp(doc: Document, op: Op): boolean {
  switch (op.op) {
    case "paint":
      return doc.paint(op.x, op.y, op.color, { discardDetail: op.discard === true });
    case "erase":
      return doc.erase(op.x, op.y, { discardDetail: op.discard === true });
    case "split":
      return doc.splitCell(op.x, op.y);
    case "split_region":
      return doc.splitRegion(op.x, op.y, op.width, op.height) > 0;
    case "discard":
      return doc.discardDetail(op.x, op.y);
    case "resolution_set":
      return doc.setResolution(op.width, op.height, { discardDetail: op.discard === true });
    case "layer_add":
      doc.addLayer(op.name);
      return true;
    case "layer_remove":
      doc.removeLayer(op.layer);
      return true;
  }
}

/**
 * {
 *   "責務": "記録された操作の説明を、テスト名に使う短い文字列にする",
 *   "処理": ["1: 操作の種類と座標・名前を並べる"],
 *   "引数": {"op": "記録された操作"},
 *   "戻り値": "説明の文字列",
 *   "エラー": "なし"
 * }
 */
function label(op: Op): string {
  const discard = "discard" in op && op.discard ? " discard" : "";
  switch (op.op) {
    case "paint":
    case "erase":
      return `${op.op} (${op.x},${op.y})${discard}`;
    case "split":
    case "discard":
      return `${op.op} (${op.x},${op.y})`;
    case "split_region":
      return `split_region (${op.x},${op.y}) ${op.width}x${op.height}`;
    case "resolution_set":
      return `resolution_set ${op.width}x${op.height}${discard}`;
    case "layer_add":
      return `layer_add ${op.name}`;
    case "layer_remove":
      return `layer_remove ${op.layer ?? "(選択中)"}`;
  }
}

describe("Rust CLI（正解）との遷移の照合", () => {
  it("遷移が十分な数ある（画素・分割・格子・レイヤーを含む）", () => {
    expect(transitions.length).toBeGreaterThanOrEqual(290);
    const kinds = new Set(transitions.map((t) => t.op.op));
    for (const kind of ["paint", "erase", "split", "split_region", "discard", "resolution_set", "layer_add", "layer_remove"]) {
      expect(kinds.has(kind as Op["op"])).toBe(true);
    }
  });

  transitions.forEach((t, index) => {
    it(`${index}: ${label(t.op)} の結果が CLI と一致する`, () => {
      const doc = Document.fromJson(JSON.stringify(t.before));
      expect(applyOp(doc, t.op)).toBe(t.changed);
      expect(JSON.parse(doc.toJson())).toEqual(t.after);
    });
  });

  it("CLI が書いた作品は、読んで書いても同じ内容になる", () => {
    for (const t of transitions) {
      const doc = Document.fromJson(JSON.stringify(t.before));
      expect(JSON.parse(doc.toJson())).toEqual(t.before);
    }
  });

  fixture.pngs.forEach((record) => {
    it(`${record.label}: PNG が CLI の出力とバイト単位で一致する`, () => {
      const doc = Document.fromJson(JSON.stringify(record.project));
      const expected = Buffer.from(record.png_base64, "base64");
      expect(Buffer.from(doc.toPng()).equals(expected)).toBe(true);
    });
  });
});
