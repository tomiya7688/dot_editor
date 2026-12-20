import { describe, expect, it } from "vitest";
import { MAX_DIMENSION, MAX_PIXELS } from "../src/limits.js";
import { RATIO_PRESETS, ratioPresetSize, type RatioName } from "../src/ratio-presets.js";
import { DotEditorError } from "../src/errors.js";

/** 設計書 docs/design/canvas-size-8k.md 3.8 節の表（比率・幅・高さ・画素数） */
const EXPECTED: ReadonlyArray<[RatioName, number, number, number]> = [
  ["1:1", 5760, 5760, 33_177_600],
  ["16:9", 7680, 4320, 33_177_600],
  ["9:16", 4320, 7680, 33_177_600],
  ["3:2", 7053, 4702, 33_163_206],
  ["2:3", 4702, 7053, 33_163_206],
];

describe("比率プリセットの表", () => {
  it("設計書の表と同じ比率・大きさ・画素数を持つ", () => {
    for (const [name, width, height, pixels] of EXPECTED) {
      expect(ratioPresetSize(name)).toEqual({ name, width, height, pixels });
    }
  });

  it("RATIO_PRESETS は5件で、設計書の並び順のまま並ぶ", () => {
    expect(RATIO_PRESETS.map((p) => p.name)).toEqual(EXPECTED.map((e) => e[0]));
  });

  it("どの比率も上限（1辺 MAX_DIMENSION・総画素 MAX_PIXELS）の内側に収まる", () => {
    for (const preset of RATIO_PRESETS) {
      expect(preset.width).toBeLessThanOrEqual(MAX_DIMENSION);
      expect(preset.height).toBeLessThanOrEqual(MAX_DIMENSION);
      expect(preset.width * preset.height).toBeLessThanOrEqual(MAX_PIXELS);
      expect(preset.pixels).toBe(preset.width * preset.height);
    }
  });

  it("未知の比率名は usage で拒否する", () => {
    expect(() => ratioPresetSize("4:3" as RatioName)).toThrow(DotEditorError);
  });
});
