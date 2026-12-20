import { DotEditorError } from "./errors.js";
import type { Size } from "./raster.js";

/**
 * {
 *   "責務": "比率のラベルと、その比率で上限内に収まる大きさの組を表す",
 *   "フィールド": {
 *     "label": "比率の表示（例: 16:9）", "width": "幅（セル数）", "height": "高さ（セル数）"
 *   }
 * }
 */
export interface RatioPreset {
  readonly label: string;
  readonly width: number;
  readonly height: number;
}

/**
 * {
 *   "責務": "新規作品の比率プリセット5行（Python の RATIO_PRESETS と同じ値と順）を固定する",
 *   "補足": "1辺8192・総画素33,177,600の上限内で各比率の最大となる大きさ"
 * }
 */
export const RATIO_PRESETS: readonly RatioPreset[] = [
  { label: "1:1", width: 5760, height: 5760 },
  { label: "16:9", width: 7680, height: 4320 },
  { label: "9:16", width: 4320, height: 7680 },
  { label: "3:2", width: 7053, height: 4702 },
  { label: "2:3", width: 4702, height: 7053 },
];

/**
 * {
 *   "責務": "比率ラベルに対応する新規作品の大きさを返す",
 *   "処理": ["1: 表からラベルが一致する行を探し、幅と高さを返す"],
 *   "引数": { "label": "比率のラベル（例: 16:9）" },
 *   "戻り値": "幅と高さ",
 *   "エラー": "表にないラベルは usage"
 * }
 */
export function presetSize(label: string): Size {
  const found = RATIO_PRESETS.find((preset) => preset.label === label);
  if (!found) {
    throw new DotEditorError("usage", `未対応の比率です: ${label}`);
  }
  return { width: found.width, height: found.height };
}
