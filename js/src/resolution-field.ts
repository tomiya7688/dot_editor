import { DotEditorError } from "./errors.js";
import { FieldBounds } from "./field-bounds.js";
import { Rational } from "./rational.js";
import { Raster, type Color, type RawColor, type Size } from "./raster.js";

/** 保持細部のパッチ数の上限（Rust Core の MAX_PATCHES と同じ） */
export const MAX_PATCHES = 4096;
/** 保持している画素数の合計の上限（Rust Core の MAX_STORED_PIXELS と同じ） */
export const MAX_STORED_PIXELS = 33_177_600;
/** 色の差分の絶対値の上限（Rust Core の MAX_OFFSET と同じ） */
export const MAX_OFFSET = 1_000_000;
/** 分数の座標の分母・分子の上限（保存形式の検査に使う） */
export const MAX_COORDINATE = 16_777_216;

/**
 * 編集の方針。preserve は細部を残し、discard は細部を捨てて単色にする。
 */
export type DetailPolicy = "preserve" | "discard";

/**
 * {
 *   "責務": "パッチの中身の出どころ（単色か、切り抜かれた画像か）を表す",
 *   "補足": "raster の場合、origin は元画像上の切り抜き原点、extent は元画像の範囲（分数）、original は元画像の寸法"
 * }
 */
export type PatchSource =
  | { kind: "solid"; color: Color }
  | {
      kind: "raster";
      raster: Raster;
      originX: number;
      originY: number;
      extent: FieldBounds;
      originalWidth: number;
      originalHeight: number;
    };

/**
 * {
 *   "責務": "保持細部の1つの矩形（パッチ）を表す。値は変更しない（編集は新しいパッチを作る）",
 *   "処理": [
 *     "1: 座標から色を引き、オフセットを足して返す（sampleRaw）",
 *     "2: 範囲を切り抜いた新しいパッチを作る（cropped）"
 *   ],
 *   "フィールド": {
 *     "bounds": "表示範囲（分数の矩形）",
 *     "grid": "保持している格子の寸法",
 *     "offset": "未飽和の色の差分（RGBA、整数）",
 *     "source": "色の出どころ"
 *   }
 * }
 */
export class FieldPatch {
  readonly bounds: FieldBounds;
  readonly grid: Size;
  readonly offset: RawColor;
  readonly source: PatchSource;

  /**
   * {
   *   "責務": "パッチを作る（外部からは fromRaster・fromSource・solid を使う）",
   *   "処理": ["1: 各フィールドを格納する"],
   *   "引数": {
   *     "bounds": "表示範囲", "grid": "格子の寸法", "offset": "色の差分", "source": "色の出どころ"
   *   },
   *   "戻り値": "FieldPatch のインスタンス",
   *   "エラー": "なし"
   * }
   */
  constructor(bounds: FieldBounds, grid: Size, offset: RawColor, source: PatchSource) {
    this.bounds = bounds;
    this.grid = grid;
    this.offset = offset;
    this.source = source;
  }

  /**
   * {
   *   "責務": "作品全体を覆う、画像を持つパッチを作る（新規作品の初期状態）",
   *   "処理": ["1: 表示範囲を全域、格子を画像の寸法にする"],
   *   "引数": {
   *     "raster": "元の画像"
   *   },
   *   "戻り値": "全域のパッチ",
   *   "エラー": "なし"
   * }
   */
  static fromRaster(raster: Raster): FieldPatch {
    return new FieldPatch(
      FieldBounds.full(),
      { width: raster.width, height: raster.height },
      [0, 0, 0, 0],
      {
        kind: "raster",
        raster,
        originX: 0,
        originY: 0,
        extent: FieldBounds.full(),
        originalWidth: raster.width,
        originalHeight: raster.height,
      },
    );
  }

  /**
   * {
   *   "責務": "保存形式の clip・extent・pixels・offset から、画像を持つパッチを作る",
   *   "処理": [
   *     "1: 元画像の寸法と範囲から、格子の密度を求める",
   *     "2: 範囲・画像・差分を格納する"
   *   ],
   *   "引数": {
   *     "bounds": "表示範囲（clip）",
   *     "extent": "元画像の範囲",
   *     "raster": "元画像",
   *     "offset": "色の差分"
   *   },
   *   "戻り値": "パッチ",
   *   "エラー": "なし（検査は呼び出し側）"
   * }
   */
  static fromSource(bounds: FieldBounds, extent: FieldBounds, raster: Raster, offset: RawColor): FieldPatch {
    const grid = {
      width: Rational.density(extent.left, extent.right, raster.width),
      height: Rational.density(extent.top, extent.bottom, raster.height),
    };
    return new FieldPatch(bounds, grid, offset, {
      kind: "raster",
      raster,
      originX: 0,
      originY: 0,
      extent,
      originalWidth: raster.width,
      originalHeight: raster.height,
    });
  }

  /**
   * {
   *   "責務": "単色のパッチを作る（画像を確保しない）",
   *   "処理": ["1: 表示範囲・格子・色を格納し、差分は0にする"],
   *   "引数": {
   *     "bounds": "表示範囲", "grid": "格子の寸法", "color": "単色"
   *   },
   *   "戻り値": "単色のパッチ",
   *   "エラー": "なし"
   * }
   */
  static solid(bounds: FieldBounds, grid: Size, color: Color): FieldPatch {
    return new FieldPatch(bounds, grid, [0, 0, 0, 0], { kind: "solid", color });
  }

  /**
   * {
   *   "責務": "差分だけを変えた同じ色のパッチを作る",
   *   "処理": ["1: 差分を置き換えた新しいパッチを返す（元は変えない）"],
   *   "引数": {
   *     "offset": "新しい差分"
   *   },
   *   "戻り値": "差分が変わったパッチ",
   *   "エラー": "なし"
   * }
   */
  withOffset(offset: RawColor): FieldPatch {
    return new FieldPatch(this.bounds, this.grid, offset, this.source);
  }

  /**
   * {
   *   "責務": "保存形式に書く表示範囲・画像・色を返す",
   *   "処理": [
   *     "1: 画像の場合、元画像上の範囲を、切り抜き原点と画像の寸法から求める",
   *     "2: 単色の場合、表示範囲と単色を返す"
   *   ],
   *   "引数": {},
   *   "戻り値": "{ extent: 元画像の範囲, raster: 画像（単色なら null）, color: 単色（画像なら透明）}",
   *   "エラー": "なし"
   * }
   */
  sourceData(): { extent: FieldBounds; raster: Raster | null; color: Color } {
    const src = this.source;
    if (src.kind === "solid") {
      return { extent: this.bounds, raster: null, color: src.color };
    }
    const { raster, originX, originY, extent, originalWidth, originalHeight } = src;
    const extentOut = new FieldBounds(
      Rational.interpolate(extent.left, extent.right, originX, originalWidth),
      Rational.interpolate(extent.top, extent.bottom, originY, originalHeight),
      Rational.interpolate(extent.left, extent.right, originX + raster.width, originalWidth),
      Rational.interpolate(extent.top, extent.bottom, originY + raster.height, originalHeight),
    );
    return { extent: extentOut, raster, color: [0, 0, 0, 0] };
  }

  /**
   * {
   *   "責務": "格子上の座標（中心の分数）の色を、差分込みの未飽和の値で返す",
   *   "処理": [
   *     "1: 単色ならその色、画像なら元画像上の画素（床）を読む",
   *     "2: 差分を足す"
   *   ],
   *   "引数": {
   *     "x": "横の座標（分数）", "y": "縦の座標（分数）"
   *   },
   *   "戻り値": "未飽和の RGBA",
   *   "エラー": "画像の範囲外は内部エラー"
   * }
   */
  sampleRaw(x: Rational, y: Rational): RawColor {
    let base: Color;
    const src = this.source;
    if (src.kind === "solid") {
      base = src.color;
    } else {
      const rx = x.relFloor(src.extent.left, src.extent.right, src.originalWidth) - src.originX;
      const ry = y.relFloor(src.extent.top, src.extent.bottom, src.originalHeight) - src.originY;
      if (rx < 0 || ry < 0 || rx >= src.raster.width || ry >= src.raster.height) {
        throw new Error("保持細部の切り抜きの外を参照しました（内部エラー）");
      }
      base = src.raster.sample(rx, ry);
    }
    return [0, 1, 2, 3].map((i) => base[i]! + this.offset[i]!) as RawColor;
  }

  /**
   * {
   *   "責務": "このパッチが保持している画素数を返す（予算の計算に使う）",
   *   "処理": ["1: 単色は1、画像は幅×高さを返す"],
   *   "引数": {},
   *   "戻り値": "保持画素数",
   *   "エラー": "なし"
   * }
   */
  storedPixels(): number {
    const src = this.source;
    return src.kind === "solid" ? 1 : src.raster.width * src.raster.height;
  }

  /**
   * {
   *   "責務": "表示範囲を切り抜いた新しいパッチを作る（必要な元画素だけを残す）",
   *   "処理": [
   *     "1: 切り抜き範囲を、元画像の画素の境界に外向きに丸めて求める",
   *     "2: 元画像の原点と寸法が変わらなければ画像を共有し、変わるなら切り抜いた画像を作る",
   *     "3: 差分と格子は変えない"
   *   ],
   *   "引数": {
   *     "bounds": "切り抜く表示範囲（この範囲に含まれる）"
   *   },
   *   "戻り値": "切り抜いた新しいパッチ",
   *   "エラー": "なし"
   * }
   */
  cropped(bounds: FieldBounds): FieldPatch {
    const src = this.source;
    if (src.kind === "solid") {
      return new FieldPatch(bounds, this.grid, this.offset, src);
    }
    const { raster, originX, originY, extent, originalWidth, originalHeight } = src;
    const x0 = bounds.left.relFloor(extent.left, extent.right, originalWidth);
    const y0 = bounds.top.relFloor(extent.top, extent.bottom, originalHeight);
    const x1 = bounds.right.relCeil(extent.left, extent.right, originalWidth);
    const y1 = bounds.bottom.relCeil(extent.top, extent.bottom, originalHeight);
    if (x0 === originX && y0 === originY && x1 === originX + raster.width && y1 === originY + raster.height) {
      return new FieldPatch(bounds, this.grid, this.offset, src);
    }
    const crop = new Raster(x1 - x0, y1 - y0);
    for (let y = 0; y < crop.height; y++) {
      for (let x = 0; x < crop.width; x++) {
        crop.paint(x, y, raster.sample(x0 + x - originX, y0 + y - originY));
      }
    }
    return new FieldPatch(bounds, this.grid, this.offset, {
      kind: "raster",
      raster: crop,
      originX: x0,
      originY: y0,
      extent,
      originalWidth,
      originalHeight,
    });
  }
}

/**
 * {
 *   "責務": "作品の1レイヤーの保持細部（パッチの並び）を表す。値は変えない（編集は新しい並びを返す）",
 *   "処理": [
 *     "1: 座標から、それを含むパッチを探して色を返す（sample）",
 *     "2: 表示範囲を変える編集（paint）で、パッチを切り抜き・差し替えた新しい並びを作る"
 *   ],
 *   "フィールド": {
 *     "patches": "パッチの並び（全域を重なりなく覆う）"
 *   },
 *   "補足": "Rust Core の ResolutionField と同じ規則。並びの順は保存形式の順と一致する"
 * }
 */
export class ResolutionField {
  readonly patches: readonly FieldPatch[];

  /**
   * {
   *   "責務": "パッチの並びから保持細部を作る",
   *   "処理": ["1: 並びを格納する"],
   *   "引数": {
   *     "patches": "パッチの並び"
   *   },
   *   "戻り値": "ResolutionField のインスタンス",
   *   "エラー": "なし"
   * }
   */
  constructor(patches: readonly FieldPatch[]) {
    this.patches = patches;
  }

  /**
   * {
   *   "責務": "画像1枚を全域の保持細部として作る（新規作品の初期状態）",
   *   "処理": ["1: 全域のパッチを1つ並べる"],
   *   "引数": {
   *     "raster": "元の画像"
   *   },
   *   "戻り値": "保持細部",
   *   "エラー": "なし"
   * }
   */
  static fromRaster(raster: Raster): ResolutionField {
    return new ResolutionField([FieldPatch.fromRaster(raster)]);
  }

  /**
   * {
   *   "責務": "保持している画素数の合計を返す（予算の検査に使う）",
   *   "処理": ["1: 各パッチの保持画素数を足す"],
   *   "引数": {},
   *   "戻り値": "合計画素数",
   *   "エラー": "なし"
   * }
   */
  storedPixels(): number {
    return this.patches.reduce((sum, p) => sum + p.storedPixels(), 0);
  }

  /**
   * {
   *   "責務": "格子上のセルの色を、飽和（0〜255）して返す",
   *   "処理": ["1: 未飽和の値を 0〜255 に収める"],
   *   "引数": {
   *     "grid": "格子の寸法", "x": "横の座標", "y": "縦の座標"
   *   },
   *   "戻り値": "RGBA の色",
   *   "エラー": "範囲外は out_of_bounds"
   * }
   */
  sample(grid: Size, x: number, y: number): Color {
    const raw = this.sampleRaw(grid, x, y);
    return raw.map((c) => Math.min(255, Math.max(0, c))) as Color;
  }

  /**
   * {
   *   "責務": "格子上のセルの色を、未飽和の値で返す",
   *   "処理": [
   *     "1: セルの中心を分数で求める",
   *     "2: 中心を含むパッチを探し、その色を返す"
   *   ],
   *   "引数": {
   *     "grid": "格子の寸法", "x": "横の座標", "y": "縦の座標"
   *   },
   *   "戻り値": "未飽和の RGBA",
   *   "エラー": "範囲外は out_of_bounds。対応するパッチが無ければ内部エラー"
   * }
   */
  sampleRaw(grid: Size, x: number, y: number): RawColor {
    if (x < 0 || y < 0 || x >= grid.width || y >= grid.height) {
      throw new DotEditorError("out_of_bounds", `座標 (${x}, ${y}) は範囲外です`);
    }
    const cx = Rational.center(x, grid.width);
    const cy = Rational.center(y, grid.height);
    const patch = this.patches.find((p) => p.bounds.contains(cx, cy));
    if (!patch) {
      throw new Error("保持細部のパッチが全域を覆っていません（内部エラー）");
    }
    return patch.sampleRaw(cx, cy);
  }

  /**
   * {
   *   "責務": "格子全体の色を、画像として作る（分数の計算を列・行ごとに一度だけ行い、パッチ単位で塗る）",
   *   "処理": [
   *     "1: 各列・各行の中心座標を求める",
   *     "2: パッチの順に、表示範囲に入る列・行を求め、まだ塗っていないセルへ元画像の色（差分込み）を書く。先のパッチが優先する（sampleRaw と同じ規則）",
   *     "3: 塗れなかったセルがあれば内部エラーにする"
   *   ],
   *   "引数": {
   *     "grid": "格子の寸法"
   *   },
   *   "戻り値": "画像",
   *   "エラー": "パッチが全域を覆わない場合、または元画像の外を参照した場合は内部エラー"
   * }
   */
  render(grid: Size): Raster {
    const out = new Raster(grid.width, grid.height);
    const xs = cellCenters(grid.width);
    const ys = cellCenters(grid.height);
    const filled = new Uint8Array(grid.width * grid.height);
    let missing = filled.length;
    for (const patch of this.patches) {
      if (missing === 0) {
        break;
      }
      const cols = hitIndices(xs, patch.bounds.left, patch.bounds.right);
      const rows = hitIndices(ys, patch.bounds.top, patch.bounds.bottom);
      const src = patch.source;
      const colSource =
        src.kind === "raster"
          ? cols.map((c) => sourceIndex(xs[c]!, src.extent.left, src.extent.right, src.originalWidth, src.originX, src.raster.width))
          : cols;
      const rowSource =
        src.kind === "raster"
          ? rows.map((r) => sourceIndex(ys[r]!, src.extent.top, src.extent.bottom, src.originalHeight, src.originY, src.raster.height))
          : rows;
      for (let r = 0; r < rows.length; r++) {
        const y = rows[r]!;
        for (let k = 0; k < cols.length; k++) {
          const x = cols[k]!;
          const cell = y * grid.width + x;
          if (filled[cell] === 1) {
            continue;
          }
          filled[cell] = 1;
          missing--;
          let base: Color;
          if (src.kind === "solid") {
            base = src.color;
          } else {
            const rx = colSource[k]!;
            const ry = rowSource[r]!;
            if (rx < 0 || ry < 0) {
              throw new Error("保持細部の切り抜きの外を参照しました（内部エラー）");
            }
            base = src.raster.sample(rx, ry);
          }
          for (let i = 0; i < 4; i++) {
            out.data[cell * 4 + i] = Math.min(255, Math.max(0, base[i]! + patch.offset[i]!));
          }
        }
      }
    }
    if (missing > 0) {
      throw new Error("保持細部のパッチが全域を覆っていません（内部エラー）");
    }
    return out;
  }

  /**
   * {
   *   "責務": "セルが細部（複数のパッチ、または元より細かい画像）を持つかを判定する",
   *   "処理": [
   *     "1: セルに重なるパッチを数える",
   *     "2: 2つ以上、またはパッチの格子がセルの格子より大きければ細部あり"
   *   ],
   *   "引数": {
   *     "grid": "格子の寸法", "x": "横の座標", "y": "縦の座標"
   *   },
   *   "戻り値": "細部があれば true",
   *   "エラー": "範囲外は out_of_bounds"
   * }
   */
  hasDetailAt(grid: Size, x: number, y: number): boolean {
    if (x < 0 || y < 0 || x >= grid.width || y >= grid.height) {
      throw new DotEditorError("out_of_bounds", `座標 (${x}, ${y}) は範囲外です`);
    }
    const bounds = FieldBounds.cell(grid, x, y);
    const overlapping = this.patches.filter((p) => p.bounds.intersection(bounds) !== null);
    const first = overlapping[0];
    if (!first) {
      throw new Error("保持細部のパッチがセルを覆っていません（内部エラー）");
    }
    return overlapping.length > 1 || first.grid.width > grid.width || first.grid.height > grid.height;
  }

  /**
   * {
   *   "責務": "セルを指定の色にした新しい保持細部を作る（方針により細部を残すか捨てるか変える）",
   *   "処理": [
   *     "1: 色が同じで（捨てる場合の細部も無ければ）変更なしとして null を返す",
   *     "2: 細部を残す場合、セルに重なるパッチの色を差分だけずらす（上限を超えれば失敗）",
   *     "3: 細部を捨てる場合、セルを単色のパッチに置き換える",
   *     "4: 並びの順を保って、切り抜いたパッチと新しいパッチを並べる"
   *   ],
   *   "引数": {
   *     "grid": "格子の寸法", "x": "横の座標", "y": "縦の座標",
   *     "color": "新しい色", "policy": "preserve か discard"
   *   },
   *   "戻り値": "新しい保持細部、変更なしなら null",
   *   "エラー": "パッチ数・保持画素数・差分の上限を超えると resource_limit"
   * }
   */
  paint(grid: Size, x: number, y: number, color: Color, policy: DetailPolicy): ResolutionField | null {
    const detail = this.hasDetailAt(grid, x, y);
    if (equalColor(this.sample(grid, x, y), color) && !(policy === "discard" && detail)) {
      return null;
    }
    const preserve = policy === "preserve" && detail;
    const bounds = FieldBounds.cell(grid, x, y);
    const reference = this.sampleRaw(grid, x, y);
    const delta = [0, 1, 2, 3].map((i) => color[i]! - reference[i]!) as RawColor;
    const out: FieldPatch[] = [];
    let pixels = 0;
    const push = (patch: FieldPatch): void => {
      if (out.length === MAX_PATCHES) {
        throw budgetError("保持細部のパッチ数が上限を超えます");
      }
      pixels += patch.storedPixels();
      if (pixels > MAX_STORED_PIXELS) {
        throw budgetError("保持細部の画素数が上限を超えます");
      }
      out.push(patch);
    };
    for (const patch of this.patches) {
      const overlap = patch.bounds.intersection(bounds);
      if (overlap) {
        for (const remainder of patch.bounds.outside(overlap)) {
          push(patch.cropped(remainder));
        }
        if (preserve) {
          const shifted = [0, 1, 2, 3].map((i) => patch.offset[i]! + delta[i]!) as RawColor;
          if (shifted.some((v) => Math.abs(v) > MAX_OFFSET)) {
            throw budgetError("色の差分が上限を超えます");
          }
          push(patch.cropped(overlap).withOffset(shifted));
        }
      } else {
        push(patch);
      }
    }
    if (!preserve) {
      push(FieldPatch.solid(bounds, grid, color));
    }
    return new ResolutionField(out);
  }
}

/**
 * {
 *   "責務": "2つの色が同じかを判定する",
 *   "処理": ["1: 4成分をそれぞれ比べる"],
 *   "引数": {
 *     "a": "色", "b": "色"
 *   },
 *   "戻り値": "同じなら true",
 *   "エラー": "なし"
 * }
 */
export function equalColor(a: Color, b: Color): boolean {
  return a[0] === b[0] && a[1] === b[1] && a[2] === b[2] && a[3] === b[3];
}

/**
 * {
 *   "責務": "保持細部の上限を超えたことを、resource_limit の例外として作る",
 *   "処理": ["1: 説明付きの DotEditorError を返す"],
 *   "引数": {
 *     "message": "説明（日本語）"
 *   },
 *   "戻り値": "DotEditorError",
 *   "エラー": "なし"
 * }
 */
export function budgetError(message: string): DotEditorError {
  return new DotEditorError("resource_limit", message);
}

/**
 * {
 *   "責務": "格子の列（行）それぞれの中心座標を、分数で一度に求める（描画の高速化用）",
 *   "処理": ["1: 0始まりの各位置について、中心の分数を並べた配列を返す"],
 *   "引数": {
 *     "count": "列（行）の数"
 *   },
 *   "戻り値": "中心座標の配列（添字が位置）",
 *   "エラー": "なし"
 * }
 */
function cellCenters(count: number): Rational[] {
  const centers: Rational[] = [];
  for (let i = 0; i < count; i++) {
    centers.push(Rational.center(i, count));
  }
  return centers;
}

/**
 * {
 *   "責務": "中心座標が区間（start 以上 end 未満）に入る列（行）の位置を、昇順に求める",
 *   "処理": ["1: 各中心について、start<=中心<end を分数で判定し、入るものの位置を集める"],
 *   "引数": {
 *     "centers": "中心座標の配列", "start": "区間の始点", "end": "区間の終点（含まない）"
 *   },
 *   "戻り値": "入る位置の配列",
 *   "エラー": "なし"
 * }
 */
function hitIndices(centers: readonly Rational[], start: Rational, end: Rational): number[] {
  const hits: number[] = [];
  centers.forEach((c, i) => {
    if (start.cmp(c) <= 0 && c.cmp(end) < 0) {
      hits.push(i);
    }
  });
  return hits;
}

/**
 * {
 *   "責務": "格子の中心座標が、元画像の何番目の画素に当たるかを求める（範囲外は -1）",
 *   "処理": [
 *     "1: 元画像の範囲上での床の画素番号を求め、切り抜きの原点を引く",
 *     "2: 切り抜きの寸法の外なら -1 を返す"
 *   ],
 *   "引数": {
 *     "center": "格子の中心座標", "start": "元画像の範囲の始点", "end": "元画像の範囲の終点",
 *     "pixels": "元画像の画素数", "origin": "切り抜きの原点", "count": "切り抜きの寸法"
 *   },
 *   "戻り値": "切り抜き上の画素番号、範囲外なら -1",
 *   "エラー": "なし"
 * }
 */
function sourceIndex(
  center: Rational,
  start: Rational,
  end: Rational,
  pixels: number,
  origin: number,
  count: number,
): number {
  const index = center.relFloor(start, end, pixels) - origin;
  return index < 0 || index >= count ? -1 : index;
}
