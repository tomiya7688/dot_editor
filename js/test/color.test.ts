import { describe, expect, it } from "vitest";
import { normalizeColor, toRgba } from "../src/color.js";
import { DotEditorError } from "../src/errors.js";

describe("normalizeColor", () => {
  it("#RRGGBB を大文字の #RRGGBB にする", () => {
    expect(normalizeColor("#0a78c8")).toBe("#0A78C8");
  });

  it("#RRGGBBAA を大文字で返す", () => {
    expect(normalizeColor("#ff000080")).toBe("#FF000080");
  });

  it("形式が違う色は invalid_color で拒否する", () => {
    for (const bad of ["", "#FFF", "FF0000", "#GG0000", "#FF00000", "#FF000080FF"]) {
      expect(() => normalizeColor(bad)).toThrow(DotEditorError);
    }
  });
});

describe("toRgba", () => {
  it("null は透明黒", () => {
    expect(toRgba(null)).toEqual([0, 0, 0, 0]);
  });

  it("#RRGGBB はアルファ255", () => {
    expect(toRgba("#0A78C8")).toEqual([10, 120, 200, 255]);
  });

  it("#RRGGBBAA はアルファを読む", () => {
    expect(toRgba("#FF000080")).toEqual([255, 0, 0, 128]);
  });
});
