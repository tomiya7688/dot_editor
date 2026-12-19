import { DotEditorError } from "./errors.js";
import { MAX_DIMENSION, MAX_PIXELS, MAX_SPLIT_CELLS } from "./limits.js";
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
    return this.projection(this.resolution);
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

  /**
   * {
   *   "責務": "指定の座標のセルが展開済み（子セルを表示中）かを返す",
   *   "処理": ["1: 現在の格子の、同じ座標の分割記録で expanded が真のものがあるかを調べる"],
   *   "引数": {
   *     "x": "横の座標", "y": "縦の座標"
   *   },
   *   "戻り値": "展開済みなら true",
   *   "エラー": "なし"
   * }
   */
  isExpanded(x: number, y: number): boolean {
    return this.splits.some((s) => matches(s, this.resolution, x, y) && s.expanded);
  }

  /**
   * {
   *   "責務": "長方形の範囲のセルを、まとめて展開する（Rust の Canvas::split_region と同じ規則）",
   *   "処理": [
   *     "1: 幅・高さ・範囲を確かめ、子の格子の上限を確かめる",
   *     "2: 既存の分割記録と展開状態を数え、記録の上限を超えるなら resource_limit にする",
   *     "3: 変わるセルが無ければ変更なし（canvas は null）",
   *     "4: 分割記録を複製し、無いセルは現在の色を基準色として追加し、展開済みにする"
   *   ],
   *   "引数": {
   *     "x": "領域の左上の横座標", "y": "領域の左上の縦座標", "width": "領域の幅", "height": "領域の高さ"
   *   },
   *   "戻り値": "canvas は新しい状態（変更がなければ null）、expanded は新たに展開したセル数",
   *   "エラー": "範囲不正は usage、範囲外は usage、子の格子や記録数の上限超えは resource_limit"
   * }
   */
  splitRegion(x: number, y: number, width: number, height: number): { canvas: CanvasState | null; expanded: number } {
    if (!(width >= 1 && height >= 1)) {
      throw new DotEditorError("usage", "領域の幅と高さは1以上にしてください");
    }
    const endX = x + width;
    const endY = y + height;
    if (x < 0 || y < 0 || endX > this.width || endY > this.height) {
      throw new DotEditorError("usage", "領域が格子の外にあります");
    }
    this.childResolution();
    const grid = this.resolution;
    const area = width * height;
    let retained = 0;
    let expandedBefore = 0;
    for (const split of this.splits) {
      if (sameSize(split.resolution, grid) && split.x >= x && split.x < endX && split.y >= y && split.y < endY) {
        retained += 1;
        expandedBefore += split.expanded ? 1 : 0;
      }
    }
    if (area - retained > MAX_SPLIT_CELLS - this.splits.length) {
      throw new DotEditorError("resource_limit", "分割の記録が上限を超えます");
    }
    const changed = area - expandedBefore;
    if (changed === 0) {
      return { canvas: null, expanded: 0 };
    }
    const splits = this.splits.map((s) => ({ ...s }));
    for (let py = y; py < endY; py++) {
      for (let px = x; px < endX; px++) {
        const index = splits.findIndex((s) => matches(s, grid, px, py));
        if (index >= 0) {
          splits[index] = { ...splits[index]!, expanded: true };
        } else {
          splits.push({ resolution: { ...grid }, x: px, y: py, base: this.field.sample(grid, px, py), expanded: true });
        }
      }
    }
    return { canvas: new CanvasState({ ...grid }, this.field, splits), expanded: changed };
  }

  /**
   * {
   *   "責務": "1つのセルを展開する（既に展開済みなら変更なし）",
   *   "処理": [
   *     "1: 格子の範囲と展開状態を確かめる",
   *     "2: 1×1 の領域の分割（splitRegion）に委ねる"
   *   ],
   *   "引数": {
   *     "x": "横の座標", "y": "縦の座標"
   *   },
   *   "戻り値": "変わった新しい状態。変更がなければ null",
   *   "エラー": "splitRegion と同じ"
   * }
   */
  splitCell(x: number, y: number): CanvasState | null {
    if (x < 0 || y < 0 || x >= this.width || y >= this.height || this.isExpanded(x, y)) {
      return null;
    }
    return this.splitRegion(x, y, 1, 1).canvas;
  }

  /**
   * {
   *   "責務": "セルの表示色を保ったまま、そのセルの保持細部を捨てる（Rust の discard_detail と同じ）",
   *   "処理": [
   *     "1: そのセルに細部が無ければ変更なし",
   *     "2: 現在の色で、破棄の方針の描画を行う"
   *   ],
   *   "引数": {
   *     "x": "横の座標", "y": "縦の座標"
   *   },
   *   "戻り値": "変わった新しい状態。変更がなければ null",
   *   "エラー": "なし"
   * }
   */
  discardDetail(x: number, y: number): CanvasState | null {
    if (!this.hasDetailAt(x, y)) {
      return null;
    }
    return this.paint(x, y, this.sample(x, y), "discard");
  }

  /**
   * {
   *   "責務": "格子の解像度を変える（Rust の Canvas::set_resolution と同じ規則）",
   *   "処理": [
   *     "1: 同じ解像度で細部を残す指定なら変更なし",
   *     "2: 残す指定は、保持細部と分割記録をそのまま持つ新しい格子にする",
   *     "3: 捨てる指定は、新しい格子の表示色を1枚の保持細部にし、分割記録を空にする"
   *   ],
   *   "引数": {
   *     "resolution": "新しい格子の寸法", "policy": "細部を残す（preserve）か捨てる（discard）"
   *   },
   *   "戻り値": "新しい状態（変更がなければ null）",
   *   "エラー": "なし（寸法の検査は呼び出し側で行う）"
   * }
   */
  setResolution(resolution: Size, policy: DetailPolicy): CanvasState | null {
    const grid = { ...resolution };
    if (sameSize(grid, this.resolution) && policy === "preserve") {
      return null;
    }
    if (policy === "preserve") {
      return new CanvasState(grid, this.field, this.splits.map((s) => ({ ...s })));
    }
    return new CanvasState(grid, ResolutionField.fromRaster(this.projection(grid)), []);
  }

  /**
   * {
   *   "責務": "指定の格子で、保持細部を描き、その上に分割記録の基準色を重ねる（render と同じ規則を任意の格子で行う）",
   *   "処理": [
   *     "1: 保持細部を指定の格子で描く",
   *     "2: その格子の分割記録の基準色を、対応する画素に重ねる"
   *   ],
   *   "引数": {
   *     "grid": "描く格子の寸法"
   *   },
   *   "戻り値": "描いた画像",
   *   "エラー": "なし"
   * }
   */
  private projection(grid: Size): Raster {
    const raster = this.field.render(grid);
    for (const split of this.splits) {
      if (sameSize(split.resolution, grid)) {
        raster.paint(split.x, split.y, split.base);
      }
    }
    return raster;
  }

  /**
   * {
   *   "責務": "表示に使う格子の寸法を返す（展開済みのセルがあれば、子セルの2倍の寸法）",
   *   "処理": [
   *     "1: 展開済みの分割記録が現在の格子にあるかを調べる",
   *     "2: あれば子の格子（2倍）、無ければ現在の格子を返す"
   *   ],
   *   "引数": {},
   *   "戻り値": "寸法（幅・高さ）",
   *   "エラー": "子の格子が上限を超えれば resource_limit"
   * }
   */
  nativeResolution(): Size {
    const expanded = this.splits.some((s) => sameSize(s.resolution, this.resolution) && s.expanded);
    return expanded ? this.childResolution() : { ...this.resolution };
  }

  /**
   * {
   *   "責務": "展開済みの子セルを含めた、表示の画像を作る（Rust の Canvas::render_native と同じ）",
   *   "処理": [
   *     "1: 展開が無ければ render と同じ画像を返す",
   *     "2: 各セルを2×2の画素にして、色を広げる",
   *     "3: 展開済みのセルは、子セルの色（sampleChild）で2×2の画素を置き換える"
   *   ],
   *   "引数": {},
   *   "戻り値": "表示の画像（寸法は nativeResolution と同じ）",
   *   "エラー": "子の格子が上限を超えれば resource_limit"
   * }
   */
  renderNative(): Raster {
    const target = this.nativeResolution();
    if (sameSize(target, this.resolution)) {
      return this.render();
    }
    const source = this.render();
    const output = new Raster(target.width, target.height);
    for (let y = 0; y < this.height; y++) {
      for (let x = 0; x < this.width; x++) {
        const color = source.sample(x, y);
        for (let cy = 0; cy < 2; cy++) {
          for (let cx = 0; cx < 2; cx++) {
            output.paint(2 * x + cx, 2 * y + cy, color);
          }
        }
      }
    }
    for (const split of this.splits) {
      if (!sameSize(split.resolution, this.resolution) || !split.expanded) {
        continue;
      }
      for (let cy = 0; cy < 2; cy++) {
        for (let cx = 0; cx < 2; cx++) {
          output.paint(2 * split.x + cx, 2 * split.y + cy, this.sampleChild(split.x, split.y, cx, cy));
        }
      }
    }
    return output;
  }

  /**
   * {
   *   "責務": "現在の格子の2倍の寸法を、子セルの格子として検査して返す（Rust の child_resolution と同じ）",
   *   "処理": [
   *     "1: 2倍の寸法が辺の上限と総画素数の上限を超えないかを確かめる"
   *   ],
   *   "引数": {},
   *   "戻り値": "子の格子の寸法",
   *   "エラー": "上限超えは resource_limit"
   * }
   */
  private childResolution(): Size {
    const width = this.width * 2;
    const height = this.height * 2;
    if (width > MAX_DIMENSION || height > MAX_DIMENSION || width * height > MAX_PIXELS) {
      throw new DotEditorError("resource_limit", "分割後の解像度が上限を超えます");
    }
    return { width, height };
  }
}

/**
 * {
 *   "責務": "2つの寸法が同じかを判定する",
 *   "処理": ["1: 幅と高さが両方一致するかを比べる"],
 *   "引数": {"a": "寸法", "b": "寸法"},
 *   "戻り値": "同じなら true",
 *   "エラー": "なし"
 * }
 */
function sameSize(a: Size, b: Size): boolean {
  return a.width === b.width && a.height === b.height;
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
