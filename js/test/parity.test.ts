import { describe, expect, it } from "vitest";
import { Document, DotEditorError, RATIO_PRESETS, ratioPresetSize } from "../src/index.js";
import { decodePng } from "../src/png.js";

describe("比率プリセット（Python の ratio_presets と同じ表）", () => {
  it("5行の大きさが一致し、上限内に収まる", () => {
    expect(RATIO_PRESETS.map((p) => [p.name, p.width, p.height])).toEqual([
      ["1:1", 5760, 5760],
      ["16:9", 7680, 4320],
      ["9:16", 4320, 7680],
      ["3:2", 7053, 4702],
      ["2:3", 4702, 7053],
    ]);
    for (const p of RATIO_PRESETS) {
      expect(p.width * p.height).toBeLessThanOrEqual(33_177_600);
      expect(Math.max(p.width, p.height)).toBeLessThanOrEqual(8192);
    }
  });

  it("ratioPresetSize は大きさを返し、未知のラベルは usage で拒否する", () => {
    expect(ratioPresetSize("16:9")).toMatchObject({ width: 7680, height: 4320 });
    expect(() => ratioPresetSize("5:4" as never)).toThrow(DotEditorError);
  });
});

describe("fill", () => {
  it("4近傍で連結する同色領域を塗り、変更数を返す", () => {
    const doc = Document.create(3, 3);
    doc.paint(1, 0, "#FF0000");
    doc.paint(1, 1, "#FF0000");
    doc.paint(1, 2, "#FF0000");
    expect(doc.fill(0, 0, "#00FF00")).toBe(3);
    expect(doc.pixel(0, 2)).toBe("#00FF00");
    expect(doc.pixel(2, 0)).toBeNull();
    expect(doc.pixel(1, 1)).toBe("#FF0000");
  });

  it("1回の取り消しで元に戻る", () => {
    const doc = Document.create(4, 4);
    expect(doc.fill(0, 0, "#112233")).toBe(16);
    expect(doc.pixel(3, 3)).toBe("#112233");
    doc.undo();
    expect(doc.pixel(3, 3)).toBeNull();
    expect(doc.canUndo).toBe(false);
  });

  it("同じ色なら変更なし、範囲外は out_of_bounds", () => {
    const doc = Document.create(2, 2);
    doc.paint(0, 0, "#112233");
    expect(doc.fill(0, 0, "#112233")).toBe(0);
    expect(() => doc.fill(5, 0, "#000000")).toThrow(DotEditorError);
  });

  it("eraseFill は領域を透明にする", () => {
    const doc = Document.create(2, 2);
    doc.fill(0, 0, "#112233");
    expect(doc.fill(0, 0, "#000000", { erase: true })).toBe(4);
    expect(doc.pixel(1, 1)).toBeNull();
  });
});

describe("PNG 読込", () => {
  it("書き出した PNG を読み戻すと同じ画素になる", () => {
    const doc = Document.create(3, 2);
    doc.paint(0, 0, "#FF0000");
    doc.paint(2, 1, "#00FF0080");
    const back = Document.fromPng(doc.toPng());
    expect(back.width).toBe(3);
    expect(back.height).toBe(2);
    expect(back.pixel(0, 0)).toBe("#FF0000");
    expect(back.pixel(2, 1)).toBe("#00FF0080");
    expect(back.pixel(1, 0)).toBeNull();
    expect(back.canUndo).toBe(false);
  });

  it("PNG でない入力は usage で拒否する", () => {
    expect(() => Document.fromPng(new Uint8Array([1, 2, 3]))).toThrow(DotEditorError);
  });

  it("IHDR の辺が上限（8192）を超えるPNGは、画素を確保する前に拒否する", () => {
    const png = withIhdr(Document.create(1, 1).toPng(), 8193, 1);
    expect(() => decodePng(png)).toThrow(/上限/);
    expect(() => Document.fromPng(png)).toThrow(DotEditorError);
  });

  it("IHDR の総画素数が上限を超えるPNGは、画素を確保する前に拒否する", () => {
    const png = withIhdr(Document.create(1, 1).toPng(), 8192, 8192);
    expect(() => decodePng(png)).toThrow(/上限/);
  });
});

/**
 * {
 *   "責務": "テスト用に、PNG の IHDR の幅・高さを書き換えて CRC を直す",
 *   "処理": [
 *     "1: 幅・高さ（ファイルの16〜23バイト目）を書き換える",
 *     "2: IHDR の CRC（種別とデータの範囲）を計算し直す"
 *   ],
 *   "引数": {
 *     "png": "元のPNGのバイト列", "width": "新しい幅", "height": "新しい高さ"
 *   },
 *   "戻り値": "書き換えたPNGのバイト列（新しい配列）",
 *   "エラー": "なし"
 * }
 */
function withIhdr(png: Uint8Array, width: number, height: number): Uint8Array {
  const out = png.slice();
  const view = new DataView(out.buffer);
  view.setUint32(16, width);
  view.setUint32(20, height);
  view.setUint32(29, crc32(out.subarray(12, 29)));
  return out;
}

/**
 * {
 *   "責務": "テスト用に、バイト列の CRC-32 を求める",
 *   "処理": ["1: 標準の多項式（0xEDB88320）で各バイトを畳み込み、反転して返す"],
 *   "引数": {
 *     "bytes": "対象のバイト列"
 *   },
 *   "戻り値": "CRC-32 の値（符号なし32bit）",
 *   "エラー": "なし"
 * }
 */
function crc32(bytes: Uint8Array): number {
  let crc = 0xffffffff;
  for (const byte of bytes) {
    crc ^= byte;
    for (let k = 0; k < 8; k++) {
      crc = crc & 1 ? (crc >>> 1) ^ 0xedb88320 : crc >>> 1;
    }
  }
  return (crc ^ 0xffffffff) >>> 0;
}
