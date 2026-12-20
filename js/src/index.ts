/**
 * {
 *   "責務": "パッケージの公開入口。利用者が import する型と関数をまとめる",
 *   "処理": ["1: Document、色の関数、エラー型、上限の定数を再公開する"],
 *   "補足": "内部のモジュール（project-json・canvas-state など）は公開しない"
 * }
 */
export { Document, HISTORY_LIMIT, type EditOptions } from "./document.js";
export { normalizeColor, decodeColor, encodeColor, toRgba, type Pixel } from "./color.js";
export { DotEditorError, type DotEditorErrorCode } from "./errors.js";
export { MAX_DIMENSION, MAX_LAYERS, MAX_PIXELS } from "./project-json.js";
export { RATIO_PRESETS, ratioPresetSize, type RatioName, type RatioPreset } from "./ratio-presets.js";
