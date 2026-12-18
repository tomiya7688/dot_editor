import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { Document } from "../src/document.js";
import { DotEditorError } from "../src/errors.js";

const here = dirname(fileURLToPath(import.meta.url));
const fixture = (name: string): string => readFileSync(join(here, "fixtures", name), "utf8");

/** 1枚のレイヤーを持つ最小の作品JSON文字列を作る */
function minimal(overrides: Record<string, unknown> = {}): string {
  return JSON.stringify({
    version: 2,
    canvas_size: 2,
    resolution: [2, 1],
    layers: [
      {
        name: "背景",
        visible: true,
        source: { version: 2, canvas_size: 2, resolution: [2, 1], pixels: [[null, "#11223300"]] },
      },
    ],
    ...overrides,
  });
}

describe("JSON v2 の読込", () => {
  it("Python/Rust が書いた fixture を読める", () => {
    const doc = Document.fromJson(fixture("layered_v2.json"));
    expect(doc.width).toBe(3);
    expect(doc.height).toBe(2);
    expect(doc.layerNames).toEqual(["背景", "半透明", "隠し"]);
    expect(doc.activeLayer).toBe("半透明");
    expect(doc.pixel(0, 0, "背景")).toBe("#0A78C8");
    expect(doc.pixel(1, 0, "半透明")).toBe("#FF000080");
  });

  it("fixture を読んで書き、もう一度読んでも同じ内容になる（往復）", () => {
    const first = Document.fromJson(fixture("layered_v2.json"));
    const second = Document.fromJson(first.toJson());
    expect(JSON.parse(second.toJson())).toEqual(JSON.parse(first.toJson()));
    expect(second.layerNames).toEqual(first.layerNames);
  });

  it("単一キャンバス形式（layers を持たない）は、レイヤー付きの作品としては拒否する", () => {
    expect(() => Document.fromJson(fixture("transparent_rectangular_v2.json"))).toThrow(DotEditorError);
  });

  it("書き出しは version 2 のレイヤー付き形式で、retained の欄を残す", () => {
    const out = JSON.parse(Document.fromJson(fixture("layered_v2.json")).toJson());
    expect(out.version).toBe(2);
    expect(out.resolution).toEqual([3, 2]);
    expect(out.layers[0].source.retained_field.length).toBe(1);
    expect(out.layers[1].source.retained_field.length).toBe(6);
    expect(out.layers[1].source.refined_cells).toEqual(JSON.parse(fixture("layered_v2.json")).layers[1].source.refined_cells);
  });

  it("書き出しの画素は null か #RRGGBB / #RRGGBBAA の大文字", () => {
    const doc = Document.fromJson(minimal());
    doc.paint(0, 0, "#abcdef");
    const out = JSON.parse(doc.toJson());
    expect(out.layers[0].source.pixels).toEqual([["#ABCDEF", "#11223300"]]);
  });

  it("描いた結果を書いて読み直すと、描いた画素が残る", () => {
    const doc = Document.fromJson(minimal());
    doc.paint(1, 0, "#FF8800");
    doc.erase(0, 0);
    const again = Document.fromJson(doc.toJson());
    expect(again.pixel(0, 0)).toBeNull();
    expect(again.pixel(1, 0)).toBe("#FF8800");
  });

  it("読込直後は履歴が空（作品に履歴を保存しない）", () => {
    const doc = Document.fromJson(minimal());
    expect(doc.canUndo).toBe(false);
    expect(doc.canRedo).toBe(false);
  });
});

describe("JSON v2 の検査（不正な作品は全体を拒否する）", () => {
  const bad: Array<[string, string]> = [
    ["文字列でない", "not json"],
    ["ルートが配列", "[]"],
    ["版が2でない（1）", JSON.stringify({ version: 1, canvas_size: 1, resolution: [1, 1], layers: [] })],
    ["版が無い", JSON.stringify({ canvas_size: 1, resolution: [1, 1], layers: [] })],
    ["レイヤーが0枚", minimal({ layers: [] })],
    ["canvas_size が幅と違う", minimal({ canvas_size: 3 })],
    ["resolution が無い", minimal({ resolution: undefined })],
    ["resolution の要素が0", minimal({ resolution: [0, 1] })],
    ["選択中の名前が存在しない", minimal({ active_layer: "無い" })],
    ["画素の形が違う", minimal({ layers: [{ name: "a", source: { version: 2, resolution: [2, 1], pixels: [[null]] } }] })],
    ["不正な色", minimal({ layers: [{ name: "a", source: { version: 2, resolution: [2, 1], pixels: [[null, "red"]] } }] })],
    ["名前が空", minimal({ layers: [{ name: " ", source: { version: 2, resolution: [2, 1], pixels: [[null, null]] } }] })],
    ["名前が重複", minimal({ layers: [
      { name: "a", source: { version: 2, resolution: [2, 1], pixels: [[null, null]] } },
      { name: "a", source: { version: 2, resolution: [2, 1], pixels: [[null, null]] } },
    ] })],
    ["レイヤーの解像度が違う", minimal({ layers: [
      { name: "a", source: { version: 2, resolution: [2, 1], pixels: [[null, null]] } },
      { name: "b", source: { version: 2, resolution: [1, 2], pixels: [[null], [null]] } },
    ] })],
    ["visible が真偽値でない", minimal({ layers: [{ name: "a", visible: "yes", source: { version: 2, resolution: [2, 1], pixels: [[null, null]] } }] })],
    ["上限（8192）を超える辺", minimal({ canvas_size: 8193, resolution: [8193, 1], layers: [{ name: "a", source: { version: 2, resolution: [8193, 1], pixels: [new Array(8193).fill(null)] } }] })],
  ];

  for (const [label, text] of bad) {
    it(`${label}は invalid_project で拒否する`, () => {
      expect(() => Document.fromJson(text)).toThrow(DotEditorError);
    });
  }
});

describe("retained 欄の扱い", () => {
  it("retained が付いたレイヤーは、画素の編集を拒否する（黙って食い違わせない）", () => {
    const doc = Document.fromJson(fixture("layered_v2.json"));
    expect(() => doc.paint(0, 0, "#000000", "背景")).toThrow(DotEditorError);
  });

  it("retained が無いレイヤーは編集できる", () => {
    const doc = Document.fromJson(minimal());
    expect(() => doc.paint(0, 0, "#000000")).not.toThrow();
  });
});
