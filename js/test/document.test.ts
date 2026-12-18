import { describe, expect, it } from "vitest";
import { Document } from "../src/document.js";
import { DotEditorError } from "../src/errors.js";

describe("Document.create", () => {
  it("指定の解像度で、背景の1枚だけを持つ空の作品を作る", () => {
    const doc = Document.create(3, 2);
    expect(doc.width).toBe(3);
    expect(doc.height).toBe(2);
    expect(doc.layerNames).toEqual(["背景"]);
    expect(doc.activeLayer).toBe("背景");
    expect(doc.pixel(0, 0)).toBeNull();
  });

  it("0や上限を超える解像度は usage で拒否する", () => {
    expect(() => Document.create(0, 4)).toThrow(DotEditorError);
    expect(() => Document.create(8193, 1)).toThrow(DotEditorError);
    expect(() => Document.create(8192, 8192)).toThrow(DotEditorError);
  });
});

describe("paint / erase / pixel", () => {
  it("描いた画素を読める（色は大文字に正規化される）", () => {
    const doc = Document.create(4, 4);
    doc.paint(1, 2, "#ff8800");
    expect(doc.pixel(1, 2)).toBe("#FF8800");
  });

  it("消去すると null（透明）に戻る", () => {
    const doc = Document.create(4, 4);
    doc.paint(0, 0, "#112233");
    doc.erase(0, 0);
    expect(doc.pixel(0, 0)).toBeNull();
  });

  it("範囲外の座標は out_of_bounds で拒否し、作品を変えない", () => {
    const doc = Document.create(2, 2);
    for (const [x, y] of [[-1, 0], [0, -1], [2, 0], [0, 2], [1.5, 0]]) {
      expect(() => doc.paint(x, y, "#000000")).toThrow(DotEditorError);
    }
    expect(doc.canUndo).toBe(false);
  });

  it("同じ色の上書きは履歴に積まない", () => {
    const doc = Document.create(2, 2);
    doc.paint(0, 0, "#112233");
    doc.paint(0, 0, "#112233");
    doc.undo();
    expect(doc.pixel(0, 0)).toBeNull();
    expect(doc.canUndo).toBe(false);
  });

  it("不正な色は invalid_color で拒否する", () => {
    const doc = Document.create(2, 2);
    expect(() => doc.paint(0, 0, "red")).toThrow(DotEditorError);
  });
});

describe("undo / redo", () => {
  it("描画を取り消し、やり直せる", () => {
    const doc = Document.create(2, 2);
    doc.paint(0, 0, "#112233");
    doc.paint(1, 0, "#445566");
    doc.undo();
    expect(doc.pixel(1, 0)).toBeNull();
    expect(doc.pixel(0, 0)).toBe("#112233");
    doc.redo();
    expect(doc.pixel(1, 0)).toBe("#445566");
  });

  it("新しい編集をすると、やり直しの履歴は消える", () => {
    const doc = Document.create(2, 2);
    doc.paint(0, 0, "#112233");
    doc.undo();
    doc.paint(1, 1, "#000000");
    expect(doc.canRedo).toBe(false);
  });

  it("履歴は50件までで、古いものから捨てる", () => {
    const doc = Document.create(64, 1);
    for (let x = 0; x < 60; x++) {
      doc.paint(x, 0, "#010203");
    }
    let undone = 0;
    while (doc.canUndo) {
      doc.undo();
      undone++;
    }
    expect(undone).toBe(50);
    expect(doc.pixel(0, 0)).toBe("#010203");
    expect(doc.pixel(59, 0)).toBeNull();
  });

  it("取り消せない時の undo は何もしない", () => {
    const doc = Document.create(2, 2);
    expect(() => doc.undo()).not.toThrow();
    expect(() => doc.redo()).not.toThrow();
  });
});

describe("レイヤーと合成", () => {
  it("上のレイヤーの半透明画素は下の色と混ざる", () => {
    const doc = Document.fromJson(
      JSON.stringify({
        version: 2,
        canvas_size: 1,
        resolution: [1, 1],
        active_layer: "上",
        layers: [
          { name: "下", visible: true, source: { version: 2, canvas_size: 1, resolution: [1, 1], pixels: [["#0000FF"]] } },
          { name: "上", visible: true, source: { version: 2, canvas_size: 1, resolution: [1, 1], pixels: [["#FF000080"]] } },
        ],
      }),
    );
    const rgba = doc.renderRgba();
    // 赤の半透明（128/255）を青の上に重ねる
    expect(rgba[0]).toBe(128);
    expect(rgba[1]).toBe(0);
    expect(rgba[2]).toBe(127);
    expect(rgba[3]).toBe(255);
  });

  it("表示されていないレイヤーは合成しない", () => {
    const doc = Document.fromJson(
      JSON.stringify({
        version: 2,
        canvas_size: 1,
        resolution: [1, 1],
        layers: [
          { name: "隠す", visible: false, source: { version: 2, canvas_size: 1, resolution: [1, 1], pixels: [["#FF0000"]] } },
        ],
      }),
    );
    expect(Array.from(doc.renderRgba())).toEqual([0, 0, 0, 0]);
  });

  it("編集は作業中（active）のレイヤーに対して行われる", () => {
    const doc = Document.fromJson(
      JSON.stringify({
        version: 2,
        canvas_size: 1,
        resolution: [1, 1],
        active_layer: "二枚目",
        layers: [
          { name: "一枚目", visible: true, source: { version: 2, canvas_size: 1, resolution: [1, 1], pixels: [[null]] } },
          { name: "二枚目", visible: true, source: { version: 2, canvas_size: 1, resolution: [1, 1], pixels: [[null]] } },
        ],
      }),
    );
    doc.paint(0, 0, "#00FF00");
    expect(doc.pixel(0, 0, "二枚目")).toBe("#00FF00");
    expect(doc.pixel(0, 0, "一枚目")).toBeNull();
  });
});
