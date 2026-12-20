/**
 * {
 *   "責務": "新規作品の比率プリセット（1:1・16:9・9:16・3:2・2:3）の大きさを、設計書の表と同じ値で提供する",
 *   "処理": [
 *     "1: 比率名・幅・高さ・画素数の表を定数として持つ",
 *     "2: 比率名から大きさを引く関数を提供する"
 *   ],
 *   "補足": "表の値は docs/design/canvas-size-8k.md 3.8 節に合わせる。上限（limits.ts）の内側に収まる値だけを持つ"
 * }
 */
import { DotEditorError } from "./errors.js";

/** 比率プリセットの名前（"幅:高さ" の形） */
export type RatioName = "1:1" | "16:9" | "9:16" | "3:2" | "2:3";

/**
 * {
 *   "責務": "比率プリセット1件の大きさを表す",
 *   "フィールド": {
 *     "name": "比率名",
 *     "width": "幅（画素）",
 *     "height": "高さ（画素）",
 *     "pixels": "総画素数（幅×高さ）"
 *   }
 * }
 */
export interface RatioPreset {
  readonly name: RatioName;
  readonly width: number;
  readonly height: number;
  readonly pixels: number;
}

/** 比率プリセットの表（設計書の並び順）。上限の内側に収まる値だけを並べる */
export const RATIO_PRESETS: readonly RatioPreset[] = [
  { name: "1:1", width: 5760, height: 5760, pixels: 33_177_600 },
  { name: "16:9", width: 7680, height: 4320, pixels: 33_177_600 },
  { name: "9:16", width: 4320, height: 7680, pixels: 33_177_600 },
  { name: "3:2", width: 7053, height: 4702, pixels: 33_163_206 },
  { name: "2:3", width: 4702, height: 7053, pixels: 33_163_206 },
];

/**
 * {
 *   "責務": "比率名から、そのプリセットの大きさを返す",
 *   "処理": [
 *     "1: RATIO_PRESETS から比率名が一致する行を探す",
 *     "2: 見つかった行を返す"
 *   ],
 *   "引数": {
 *     "name": "比率名（RatioName）"
 *   },
 *   "戻り値": "RatioPreset（比率名・幅・高さ・画素数）",
 *   "エラー": "未知の比率名なら usage の DotEditorError"
 * }
 */
export function ratioPresetSize(name: RatioName): RatioPreset {
  const preset = RATIO_PRESETS.find((p) => p.name === name);
  if (preset === undefined) {
    throw new DotEditorError("usage", `未知の比率プリセットです: ${String(name)}`);
  }
  return preset;
}
