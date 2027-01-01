import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { Document, DotEditorError } from "../src/index.js";

const here = dirname(fileURLToPath(import.meta.url));
const fixture = (name: string): string => readFileSync(join(here, "fixtures", name), "utf8");

/** 空の作品（2×1、背景1枚）の JSON を、オブジェクトとして作る */
function canonical(): Record<string, any> {
  return JSON.parse(Document.create(2, 1).toJson());
}

describe("JSON v2 の読込と書出し", () => {
  it("Rust/Python が書いた fixture（3枚・分割1件）を読める", () => {
    const doc = Document.fromJson(fixture("layered_v2.json"));
    expect(doc.width).toBe(3);
    expect(doc.height).toBe(2);
    expect(doc.layerNames).toEqual(["背景", "半透明", "隠し"]);
    expect(doc.activeLayer).toBe("半透明");
    expect(doc.pixel(0, 0, "背景")).toBe("#0A78C8");
    expect(doc.pixel(1, 0, "半透明")).toBe("#FF000080");
  });

  it("fixture を読んで書くと、同じ内容になる（往復。refined_cells と保持欄を含む）", () => {
    const original = JSON.parse(fixture("layered_v2.json"));
    const out = JSON.parse(Document.fromJson(fixture("layered_v2.json")).toJson());
    expect(out).toEqual(original);
  });

  it("単一キャンバス形式（layers を持たない）は、レイヤー付きの作品としては拒否する", () => {
    expect(() => Document.fromJson(fixture("transparent_rectangular_v2.json"))).toThrow(DotEditorError);
  });

  it("読込直後は履歴が空（作品に履歴を保存しない）", () => {
    const doc = Document.fromJson(JSON.stringify(canonical()));
    expect(doc.canUndo).toBe(false);
    expect(doc.canRedo).toBe(false);
  });

  it("新規作品の保持欄は、全域を1枚で覆うパッチになる（Rust/CLI と同じ）", () => {
    const source = canonical().layers[0].source;
    expect(source.retained_field).toEqual([
      {
        clip: [[0, 1], [0, 1], [1, 1], [1, 1]],
        extent: [[0, 1], [0, 1], [1, 1], [1, 1]],
        resolution: [2, 1],
        pixels: [[null, null]],
        offset: [0, 0, 0, 0],
      },
    ]);
    expect(source.retained_splits).toEqual([]);
  });

  it("書き出しの画素は null か大文字の #RRGGBB / #RRGGBBAA", () => {
    const doc = Document.fromJson(fixture("layered_v2.json"));
    doc.paint(0, 0, "#abcdef", { layer: "背景" });
    const pixels = JSON.parse(doc.toJson()).layers[0].source.pixels;
    expect(pixels[0][0]).toBe("#ABCDEF");
  });

  it("未知のキーは失わずに書き戻す", () => {
    const data = canonical();
    data.extra_root = { keep: 1 };
    data.layers[0].extra_layer = "x";
    data.layers[0].source.extra_source = [1, 2];
    const out = JSON.parse(Document.fromJson(JSON.stringify(data)).toJson());
    expect(out.extra_root).toEqual({ keep: 1 });
    expect(out.layers[0].extra_layer).toBe("x");
    expect(out.layers[0].source.extra_source).toEqual([1, 2]);
  });
});

describe("JSON v2 の検査（不正な作品は全体を拒否する）", () => {
  const cases: Array<[string, (c: Record<string, any>) => void]> = [
    ["版が2でない", (c) => (c.version = 1)],
    ["レイヤーが0枚", (c) => (c.layers = [])],
    ["解像度の要素が0", (c) => (c.resolution = [0, 1])],
    ["canvas_size が幅と違う", (c) => (c.canvas_size = 3)],
    ["選択中の名前が無い", (c) => (c.active_layer = "無い")],
    ["レイヤー名が空", (c) => (c.layers[0].name = " ")],
    ["visible が真偽値でない", (c) => (c.layers[0].visible = "yes")],
    ["retained_field が無い", (c) => delete c.layers[0].source.retained_field],
    ["retained_splits が無い", (c) => delete c.layers[0].source.retained_splits],
    ["pixels と保持細部が食い違う", (c) => (c.layers[0].source.pixels[0][0] = "#FF0000")],
    ["パッチに隙間がある", (c) => (c.layers[0].source.retained_field[0].clip[2] = [1, 2])],
    ["パッチが重なる", (c) => {
      const p = c.layers[0].source.retained_field[0];
      c.layers[0].source.retained_field = [p, { ...p, clip: [[0, 1], [0, 1], [1, 2], [1, 1]], extent: p.extent }];
    }],
    ["clip が extent の外", (c) => (c.layers[0].source.retained_field[0].extent = [[0, 1], [0, 1], [1, 2], [1, 1]])],
    ["オフセットが範囲外", (c) => (c.layers[0].source.retained_field[0].offset = [2000000, 0, 0, 0])],
    ["色の形式が不正", (c) => (c.layers[0].source.pixels[0][1] = "red")],
    ["refined_cells が保持細部と食い違う", (c) => (c.layers[0].source.refined_cells = [{ x: 0, y: 0, expanded: false, children: [[null, null], [null, null]] }])],
    ["分割記録の座標が格子の外", (c) => (c.layers[0].source.retained_splits = [{ resolution: [2, 1], x: 5, y: 0, base: null, expanded: false }])],
  ];

  for (const [label, mutate] of cases) {
    it(`${label}は invalid_project で拒否する`, () => {
      const data = canonical();
      mutate(data);
      expect(() => Document.fromJson(JSON.stringify(data))).toThrow(DotEditorError);
    });
  }

  it("JSON でない文字列は invalid_project で拒否する", () => {
    expect(() => Document.fromJson("not json")).toThrow(DotEditorError);
  });

  it("合計画素数が上限を超える作品は、画像を作る前に resource_limit で拒否する", () => {
    // 各レイヤーは宣言だけが大きく、画素は空。確保の前の検査で、中身の検査（invalid_project）より先に拒否されること
    const patch = {
      clip: [[0, 1], [0, 1], [1, 1], [1, 1]],
      extent: [[0, 1], [0, 1], [1, 1], [1, 1]],
      resolution: [8192, 4048],
      pixels: [],
      offset: [0, 0, 0, 0],
    };
    const layers = Array.from({ length: 33 }, (_, i) => ({
      name: `L${i}`,
      visible: true,
      source: { canvas_size: 8192, resolution: [8192, 4048], pixels: [], retained_field: [patch], retained_splits: [] },
    }));
    const data = { version: 2, canvas_size: 8192, resolution: [8192, 4048], active_layer: "L0", layers };
    let caught: unknown = null;
    try {
      Document.fromJson(JSON.stringify(data));
    } catch (error) {
      caught = error;
    }
    expect(caught).toBeInstanceOf(DotEditorError);
    expect((caught as DotEditorError).code).toBe("resource_limit");
  });
});
