import { DotEditorError } from "./errors.js";
import { FieldBounds } from "./field-bounds.js";
import { Rational } from "./rational.js";
import { Raster, type Color, type Size } from "./raster.js";
import { ResolutionField, equalColor, type DetailPolicy } from "./resolution-field.js";

/**
 * {
 *   "責務": "分割したセル（細部を持つ親セル）の記録を表す",
 *   "フィールド": {
 *     "resolution": "分割を記録した時の格子の寸法",
 *     "x": "親セルの横の座標",
 *     "y": "親セルの縦の座標",
 *     "base": "親セルの色（画素として表示する色）",
 *     "expanded": "子セルに展開しているか"
 *   }
 * }
 */
export interface SplitCell {
  resolution: Size;
  x: number;
  y: number;
  base: Color;
  expanded: boolean;
}

/**
 * {
 *   "責務": "分割記録が、指定の格子上の指定のセルを指すかを判定する",
 *   "処理": ["1: 格子の寸法と座標がすべて一致するかを比べる"],
 *   "引数": {
 *     "split": "分割記録", "grid": "格子の寸法", "x": "横の座標", "y": "縦の座標"
 *   },
 *   "戻り値": "一致すれば true",
 *   "エラー": "なし"
 * }
 */
function matches(split: SplitCell, grid: Size, x: number, y: number): boolean {
  return split.resolution.width === grid.width && split.resolution.height === grid.height && split.x === x && split.y === y;
}

/**
 * {
 *   "責務": "1レイヤーの状態（格子の寸法・保持細部・分割記録）を保持し、描画・編集の規則を持つ",
 *   "処理": [
 *     "1: 座標の色は、分割記録があればその基準色、無ければ保持細部から求める（sample）",
 *     "2: 編集（paint）は、新しい状態を返す。変更がなければ null を返す（元の状態は変えない）",
 *     "3: 描画（render）は、保持細部の上に分割記録の基準色を重ねる"
 *   ],
 *   "フィールド": {
 *     "resolution": "現在の格子の寸法",
 *     "field": "保持細部",
 *     "splits": "分割記録の並び"
 *   },
 *   "補足": "Rust Core の Canvas（edit.rs・render.rs・history.rs の commit）と同じ規則。履歴は持たない（呼び出し側が持つ）"
 * }
 */
export class CanvasState {
  readonly resolution: Size;
  readonly field: ResolutionField;
  readonly splits: readonly SplitCell[];

  /**
   * {
   *   "責務": "状態を作る（外部からは fromRaster を使う）",
   *   "処理": ["1: 寸法・保持細部・分割記録を格納する"],
   *   "引数": {
   *     "resolution": "格子の寸法", "field": "保持細部", "splits": "分割記録"
   *   },
   *   "戻り値": "CanvasState のインスタンス",
   *   "エラー": "なし"
   * }
   */
  constructor(resolution: Size, field: ResolutionField, splits: readonly SplitCell[]) {
    this.resolution = resolution;
    this.field = field;
    this.splits = splits;
  }

  /**
   * {
   *   "責務": "画像1枚から、分割記録の無い新しい状態を作る",
   *   "処理": ["1: 画像の寸法と、全域の保持細部を使う"],
   *   "引数": {
   *     "raster": "元の画像"
   *   },
   *   "戻り値": "新しい状態",
   *   "エラー": "なし"
   * }
   */
  static fromRaster(raster: Raster): CanvasState {
    return new CanvasState({ width: raster.width, height: raster.height }, ResolutionField.fromRaster(raster), []);
  }

  /** 横幅（画素数） */
  get width(): number {
    return this.resolution.width;
  }

  /** 縦幅（画素数） */
  get height(): number {
    return this.resolution.height;
  }

  /**
   * {
   *   "責務": "セルの色（表示の色）を返す",
   *   "処理": [
   *     "1: 現在の格子に一致する分割記録があれば、その基準色を返す",
   *     "2: 無ければ保持細部から求める"
   *   ],
   *   "引数": {
   *     "x": "横の座標", "y": "縦の座標"
   *   },
   *   "戻り値": "RGBA の色",
   *   "エラー": "範囲外は out_of_bounds"
   * }
   */
  sample(x: number, y: number): Color {
    const split = this.splits.find((s) => matches(s, this.resolution, x, y));
    if (split) {
      return split.base;
    }
    return this.field.sample(this.resolution, x, y);
  }

  /**
   * {
   *   "責務": "セルが細部を持つか（保持細部の複数・細かい格子、または分割の記録）を判定する",
   *   "処理": [
   *     "1: 保持細部が細部を持てば true",
   *     "2: 親セルに重なる分割記録が、セル全体を覆う、または中心を含み基準色が保持細部と違えば true"
   *   ],
   *   "引数": {
   *     "x": "横の座標", "y": "縦の座標"
   *   },
   *   "戻り値": "細部があれば true",
   *   "エラー": "範囲外は out_of_bounds"
   * }
   */
  hasDetailAt(x: number, y: number): boolean {
    if (this.field.hasDetailAt(this.resolution, x, y)) {
      return true;
    }
    const bounds = FieldBounds.cell(this.resolution, x, y);
    for (const split of this.splits) {
      const splitBounds = FieldBounds.cell(split.resolution, split.x, split.y);
      const overlap = splitBounds.intersection(bounds);
      if (!overlap) {
        continue;
      }
      if (overlap.equals(splitBounds)) {
        return true;
      }
      const cx = Rational.center(split.x, split.resolution.width);
      const cy = Rational.center(split.y, split.resolution.height);
      if (bounds.contains(cx, cy) && !equalColor(split.base, this.field.sample(split.resolution, split.x, split.y))) {
        return true;
      }
    }
    return false;
  }

  /**
   * {
   *   "責務": "セルを指定の色にした新しい状態を作る（細部の残し方は方針で決める）",
   *   "処理": [
   *     "1: 色が同じで（捨てる場合に細部も無ければ）変更なしとして null を返す",
   *     "2: 分割記録が一致し preserve なら、その基準色だけを変える",
   *     "3: それ以外は保持細部を編集し、分割記録の基準色を更新する（discard では覆われた記録を消す）",
   *     "4: 変更があれば新しい状態を返す"
   *   ],
   *   "引数": {
   *     "x": "横の座標", "y": "縦の座標", "color": "新しい色", "policy": "preserve か discard"
   *   },
   *   "戻り値": "新しい状態、変更なしなら null",
   *   "エラー": "範囲外は out_of_bounds、上限超過は resource_limit"
   * }
   */
  paint(x: number, y: number, color: Color, policy: DetailPolicy): CanvasState | null {
    const grid = this.resolution;
    const detail = this.hasDetailAt(x, y);
    if (equalColor(this.sample(x, y), color) && !(policy === "discard" && detail)) {
      return null;
    }
    const splits = this.splits.map((s) => ({ ...s }));
    let field = this.field;
    let changed: boolean;
    const own = policy === "preserve" ? splits.find((s) => matches(s, grid, x, y)) : undefined;
    if (own) {
      changed = !equalColor(own.base, color);
      own.base = color;
    } else {
      const raw = this.field.sampleRaw(grid, x, y);
      const delta = [0, 1, 2, 3].map((i) => color[i]! - raw[i]!) as Color;
      const next = this.field.paint(grid, x, y, color, policy);
      if (next) {
        field = next;
      }
      const metadataChanged = updateSplits(splits, FieldBounds.cell(grid, x, y), policy, color, delta);
      changed = next !== null || metadataChanged;
    }
    if (!changed) {
      return null;
    }
    return new CanvasState({ ...grid }, field, splits);
  }

  /**
   * {
   *   "責務": "作品の現在の格子全体の色を、分割記録を重ねた画像として返す",
   *   "処理": [
   *     "1: 保持細部の格子を画像にする",
   *     "2: 現在の格子に一致する分割記録の基準色を、その親セルに書く"
   *   ],
   *   "引数": {},
   *   "戻り値": "画像",
   *   "エラー": "なし"
   * }
   */
  render(): Raster {
    const raster = this.field.render(this.resolution);
    for (const split of this.splits) {
      if (split.resolution.width === this.resolution.width && split.resolution.height === this.resolution.height) {
        raster.paint(split.x, split.y, split.base);
      }
    }
    return raster;
  }

  /**
   * {
   *   "責務": "分割したセルの子セル（2×2）の色を、倍の格子の保持細部から読む",
   *   "処理": [
   *     "1: 親セルが現在の格子で分割されているかを確かめる",
   *     "2: 倍の格子の座標（2x+cx, 2y+cy）の色を返す"
   *   ],
   *   "引数": {
   *     "x": "親セルの横の座標", "y": "親セルの縦の座標", "cx": "子の横（0か1）", "cy": "子の縦（0か1）"
   *   },
   *   "戻り値": "RGBA の色",
   *   "エラー": "分割されていなければ usage"
   * }
   */
  sampleChild(x: number, y: number, cx: number, cy: number): Color {
    if (!this.splits.some((s) => matches(s, this.resolution, x, y))) {
      throw new DotEditorError("usage", "分割されていないセルです");
    }
    const grid = { width: this.resolution.width * 2, height: this.resolution.height * 2 };
    return this.field.sample(grid, 2 * x + cx, 2 * y + cy);
  }
}

/**
 * {
 *   "責務": "分割記録を更新する（細部を残す時は基準色を差分だけずらし、捨てる時は覆われた記録を消す）",
 *   "処理": [
 *     "1: 記録ごとに、編集範囲と重なるかを確かめる（重ならなければ変えない）",
 *     "2: preserve では、中心が編集範囲に入る記録の基準色に差分を足して飽和させる",
 *     "3: discard では、記録が編集範囲に完全に覆われれば消し、一部なら中心が入る時に基準色を置き換える"
 *   ],
 *   "引数": {
 *     "splits": "分割記録の並び（その場で更新する）",
 *     "target": "編集範囲（セルの矩形）",
 *     "policy": "preserve か discard",
 *     "replacement": "置き換える色（discard のとき使う）",
 *     "delta": "色の差分（preserve のとき使う）"
 *   },
 *   "戻り値": "何か変わったら true",
 *   "エラー": "なし"
 * }
 */
function updateSplits(
  splits: SplitCell[],
  target: FieldBounds,
  policy: DetailPolicy,
  replacement: Color,
  delta: Color,
): boolean {
  let changed = false;
  const kept: SplitCell[] = [];
  for (const split of splits) {
    const bounds = FieldBounds.cell(split.resolution, split.x, split.y);
    const overlap = bounds.intersection(target);
    if (!overlap) {
      kept.push(split);
      continue;
    }
    const cx = Rational.center(split.x, split.resolution.width);
    const cy = Rational.center(split.y, split.resolution.height);
    const inside = target.contains(cx, cy);
    if (policy === "preserve") {
      if (inside) {
        const updated = [0, 1, 2, 3].map((i) => clamp255(split.base[i]! + delta[i]!)) as Color;
        if (!equalColor(updated, split.base)) {
          kept.push({ ...split, base: updated });
          changed = true;
          continue;
        }
      }
      kept.push(split);
    } else {
      if (overlap.equals(bounds)) {
        changed = true;
        continue;
      }
      if (inside && !equalColor(split.base, replacement)) {
        kept.push({ ...split, base: replacement });
        changed = true;
        continue;
      }
      kept.push(split);
    }
  }
  splits.length = 0;
  splits.push(...kept);
  return changed;
}

/**
 * {
 *   "責務": "色の成分を 0〜255 に収める",
 *   "処理": ["1: 下限0、上限255で挟む"],
 *   "引数": {
 *     "value": "成分の値"
 *   },
 *   "戻り値": "0〜255 の整数",
 *   "エラー": "なし"
 * }
 */
function clamp255(value: number): number {
  return Math.min(255, Math.max(0, value));
}
