import { describe, expect, it } from "vitest";
import { inflateSync } from "node:zlib";
import { Document, DotEditorError } from "../src/index.js";

/**
 * {
 *   "責務": "テスト用に、PNG のチャンク（種別とデータ）を順に取り出す",
 *   "処理": ["1: 署名の後、長さ・種別・データ・CRC を読み、種別とデータの組にする"],
 *   "引数": {"png": "PNG のバイト列"},
 *   "戻り値": "チャンクの一覧（種別は文字列、データはバイト列）",
 *   "エラー": "なし（テスト用のため、形式が壊れていれば途中で止まる）"
 * }
 */
function chunksOf(png: Uint8Array): Array<{ kind: string; data: Buffer }> {
  const buf = Buffer.from(png);
  const out: Array<{ kind: string; data: Buffer }> = [];
  let at = 8;
  while (at < buf.length) {
    const length = buf.readUInt32BE(at);
    const kind = buf.subarray(at + 4, at + 8).toString("latin1");
    out.push({ kind, data: buf.subarray(at + 8, at + 8 + length) });
    at += 12 + length;
  }
  return out;
}

describe("レイヤーの追加と削除", () => {
  it("追加したレイヤーは最上層になり、選択中になる（名前の前後の空白は除く）", () => {
    const doc = Document.create(2, 2);
    doc.addLayer("  補助 ");
    expect(doc.layerNames).toEqual(["背景", "補助"]);
    expect(doc.activeLayer).toBe("補助");
  });

  it("空の名前と重複する名前は usage で拒否し、作品を変えない", () => {
    const doc = Document.create(2, 2);
    expect(() => doc.addLayer("   ")).toThrow(DotEditorError);
    expect(() => doc.addLayer("背景")).toThrow(DotEditorError);
    expect(doc.layerNames).toEqual(["背景"]);
    expect(doc.canUndo).toBe(false);
  });

  it("選択中のレイヤーを削除すると、先頭のレイヤーが選択される", () => {
    const doc = Document.create(2, 2);
    doc.addLayer("補助");
    doc.addLayer("上");
    doc.removeLayer();
    expect(doc.layerNames).toEqual(["背景", "補助"]);
    expect(doc.activeLayer).toBe("背景");
  });

  it("最後の1枚は削除できず、存在しない名前は usage で拒否する", () => {
    const doc = Document.create(2, 2);
    expect(() => doc.removeLayer()).toThrow(DotEditorError);
    doc.addLayer("補助");
    expect(() => doc.removeLayer("無い")).toThrow(DotEditorError);
    expect(doc.layerNames).toEqual(["背景", "補助"]);
  });

  it("追加と削除は取り消せ、やり直せる", () => {
    const doc = Document.create(2, 2);
    doc.addLayer("補助");
    doc.undo();
    expect(doc.layerNames).toEqual(["背景"]);
    expect(doc.activeLayer).toBe("背景");
    doc.redo();
    expect(doc.layerNames).toEqual(["背景", "補助"]);
    expect(doc.activeLayer).toBe("補助");
  });
});

describe("格子（解像度）の変更", () => {
  it("0や上限超えは usage で拒否する", () => {
    const doc = Document.create(2, 2);
    expect(() => doc.setResolution(0, 2)).toThrow(DotEditorError);
    expect(() => doc.setResolution(8193, 1)).toThrow(DotEditorError);
    expect(doc.width).toBe(2);
  });

  it("同じ解像度で細部を残す指定は変更なし（履歴に積まない）", () => {
    const doc = Document.create(2, 2);
    expect(doc.setResolution(2, 2)).toBe(false);
    expect(doc.canUndo).toBe(false);
  });

  it("変更は取り消せる", () => {
    const doc = Document.create(2, 2);
    doc.paint(1, 1, "#FF0000");
    expect(doc.setResolution(4, 4)).toBe(true);
    expect(doc.width).toBe(4);
    doc.undo();
    doc.undo();
    expect(doc.width).toBe(2);
    expect(doc.pixel(1, 1)).toBeNull();
  });
});

describe("分割と細部の破棄", () => {
  it("範囲外の分割は out_of_bounds で拒否し、作品を変えない", () => {
    const doc = Document.create(2, 2);
    expect(() => doc.splitCell(2, 0)).toThrow(DotEditorError);
    expect(doc.canUndo).toBe(false);
  });

  it("同じセルの二度目の分割は変更なし", () => {
    const doc = Document.create(2, 2);
    expect(doc.splitCell(0, 0)).toBe(true);
    expect(doc.splitCell(0, 0)).toBe(false);
  });

  it("領域分割は展開したセル数を返し、範囲外は invalid_region 相当の usage で拒否する", () => {
    const doc = Document.create(3, 3);
    expect(doc.splitRegion(0, 0, 2, 2)).toBe(4);
    expect(doc.splitRegion(0, 0, 2, 2)).toBe(0);
    expect(() => doc.splitRegion(2, 2, 2, 2)).toThrow(DotEditorError);
    expect(() => doc.splitRegion(0, 0, 0, 1)).toThrow(DotEditorError);
  });

  it("細部のないセルの破棄は変更なし", () => {
    const doc = Document.create(2, 2);
    expect(doc.discardDetail(0, 0)).toBe(false);
    expect(doc.canUndo).toBe(false);
  });
});

describe("PNG 書き出し", () => {
  it("PNG の署名と、IHDR・dtEd・IDAT・IEND の順のチャンクを持つ", () => {
    const doc = Document.create(2, 1);
    doc.paint(0, 0, "#FF0000");
    const png = doc.toPng();
    expect(Buffer.from(png.subarray(0, 8)).toString("hex")).toBe("89504e470d0a1a0a");
    expect(chunksOf(png).map((c) => c.kind)).toEqual(["IHDR", "dtEd", "IDAT", "IEND"]);
  });

  it("dtEd は、解像度・使った色（昇順）・拡大率を JSON で持つ", () => {
    const doc = Document.create(2, 1);
    doc.paint(0, 0, "#FF0000");
    const dted = chunksOf(doc.toPng()).find((c) => c.kind === "dtEd")!;
    expect(JSON.parse(dted.data.toString("utf8"))).toEqual({
      format_version: 1,
      width: 2,
      height: 1,
      scale: 1,
      palette: [
        [0, 0, 0, 0],
        [255, 0, 0, 255],
      ],
    });
  });

  it("IDAT を展開すると、走査線（フィルタ0）と RGBA の画素になる", () => {
    const doc = Document.create(1, 1);
    doc.paint(0, 0, "#0A0B0C80");
    const idat = chunksOf(doc.toPng()).find((c) => c.kind === "IDAT")!;
    expect([...inflateSync(idat.data)]).toEqual([0, 0x0a, 0x0b, 0x0c, 0x80]);
  });
});
