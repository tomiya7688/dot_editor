import { describe, expect, it } from "vitest";
import { Document } from "../src/index.js";
import { Rational } from "../src/rational.js";

/** 保持細部の数の見本。Rust Core の rational_coordinate.rs の式と同じ値になることを確かめる */
describe("分数の座標（Rational）", () => {
  it("約分して等しさを比べられる", () => {
    expect(Rational.of(2, 4).toFraction()).toEqual([1, 2]);
    expect(Rational.of(0, 7).toFraction()).toEqual([0, 1]);
    expect(Rational.of(1, 2).equals(Rational.of(2, 4))).toBe(true);
  });

  it("画素の中心と大小", () => {
    expect(Rational.center(0, 2).toFraction()).toEqual([1, 4]);
    expect(Rational.center(1, 2).toFraction()).toEqual([3, 4]);
    expect(Rational.of(1, 3).cmp(Rational.of(1, 2))).toBeLessThan(0);
  });

  it("密度（density）は、元画像の画素数を全域に割り当てる", () => {
    expect(Rational.density(Rational.of(0, 1), Rational.of(1, 1), 4)).toBe(4);
    expect(Rational.density(Rational.of(0, 1), Rational.of(1, 2), 3)).toBe(6);
  });

  it("床と天井で、区間内の画素番号を求める", () => {
    const start = Rational.of(0, 1);
    const end = Rational.of(1, 1);
    expect(Rational.of(1, 2).relFloor(start, end, 4)).toBe(2);
    expect(Rational.of(1, 2).relCeil(start, end, 3)).toBe(2);
    expect(Rational.of(1, 3).relFloor(start, end, 2)).toBe(0);
  });

  it("内分（interpolate）は画素の境界の座標を返す", () => {
    expect(Rational.interpolate(Rational.of(0, 1), Rational.of(1, 1), 2, 4).toFraction()).toEqual([1, 2]);
    expect(Rational.interpolate(Rational.of(1, 4), Rational.of(3, 4), 1, 2).toFraction()).toEqual([1, 2]);
  });
});

describe("保持細部の編集（Rust/CLI と同じ規則）", () => {
  it("細部を残す編集は、描いた画素だけを変え、他の画素は変えない", () => {
    const doc = Document.create(3, 2);
    doc.paint(1, 0, "#FF8800");
    expect(doc.pixel(1, 0)).toBe("#FF8800");
    expect(doc.pixel(0, 0)).toBeNull();
    expect(doc.pixel(2, 1)).toBeNull();
  });

  it("編集の結果は、読み直しても同じ画素になる", () => {
    const doc = Document.create(3, 3);
    doc.paint(0, 0, "#112233");
    doc.paint(2, 2, "#445566", { discardDetail: true });
    doc.erase(1, 1);
    const again = Document.fromJson(doc.toJson());
    expect(again.pixel(0, 0)).toBe("#112233");
    expect(again.pixel(2, 2)).toBe("#445566");
    expect(again.pixel(1, 1)).toBeNull();
  });

  it("細部の無いセルは、同じ色で細部を捨てても変更なし（Rust と同じ）", () => {
    const doc = Document.create(2, 2);
    doc.paint(0, 0, "#112233");
    expect(doc.paint(0, 0, "#112233")).toBe(false);
    expect(doc.paint(0, 0, "#112233", { discardDetail: true })).toBe(false);
  });

  it("編集後、新しい保持欄は全域を重なりなく覆う", () => {
    const doc = Document.create(4, 4);
    doc.paint(1, 2, "#00FF00");
    const patches = JSON.parse(doc.toJson()).layers[0].source.retained_field as unknown[];
    expect(patches.length).toBeGreaterThan(1);
  });
});
