/**
 * {
 *   "責務": "作品の上限の値を1か所にまとめる（Rust Core と同じ値）",
 *   "処理": ["1: 辺・総画素数・レイヤー数・分割記録数・既定の合計画素数の上限を定数として持つ"],
 *   "補足": "循環 import を避けるため、project-json と canvas-state の両方がここから読む"
 * }
 */

/** 辺（幅・高さ各）の上限（8192。Rust の MAX_DIMENSION と同じ） */
export const MAX_DIMENSION = 8192;

/** 総画素数の上限（7680×4320 = 33,177,600。Rust の MAX_PIXELS と同じ） */
export const MAX_PIXELS = 33_177_600;

/** レイヤー数の上限（256。Rust の MAX_LAYERS と同じ） */
export const MAX_LAYERS = 256;

/** 分割記録（細部を持つセル）の上限（4096。Rust の MAX_SPLIT_CELLS と同じ） */
export const MAX_SPLIT_CELLS = 4096;

/** 既定の合計画素数の上限（4160 MiB × 262144 画素/MiB。Rust の DEFAULT_MAX_PIXELS と同じ） */
export const DEFAULT_MAX_PIXELS = 4160 * 262_144;
