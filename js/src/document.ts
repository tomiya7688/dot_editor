import { CanvasState } from "./canvas-state.js";
import { decodeColor, encodeColor, normalizeColor, type Pixel } from "./color.js";
import { DotEditorError } from "./errors.js";
import { parseProject, serializeProject, checkResolution, type LayerRecord, type ProjectData } from "./project-json.js";
import { Raster, type Color } from "./raster.js";
import type { DetailPolicy } from "./resolution-field.js";

/** 取り消しの履歴の上限（Rust Core と Python 版の HISTORY_LIMIT と同じ 50） */
export const HISTORY_LIMIT = 50;

/** 新規作品の背景レイヤーの名前（作品JSON v2 のフィクスチャと同じ語） */
const DEFAULT_LAYER_NAME = "背景";

/**
 * {
 *   "責務": "編集の指定（対象のレイヤー・細部の扱い）を表す",
 *   "フィールド": {
 *     "layer": "対象のレイヤー名（省略時は選択中のレイヤー）",
 *     "discardDetail": "true なら保持細部を捨てて単色にする（CLI の --discard-detail と同じ）。省略時は細部を残す"
 *   }
 * }
 */
export interface EditOptions {
  layer?: string;
  discardDetail?: boolean;
}

/**
 * {
 *   "責務": "1回の編集の前後の状態を、取り消し・やり直しのために記録する",
 *   "フィールド": {
 *     "layer": "変更したレイヤー名",
 *     "before": "変更前の状態",
 *     "after": "変更後の状態"
 *   },
 *   "補足": "状態は変更されないため、参照を保持するだけでよい"
 * }
 */
interface Edit {
  layer: string;
  before: CanvasState;
  after: CanvasState;
}

/**
 * {
 *   "責務": "作品（レイヤー付きの JSON v2）を保持し、描画・消去・取り消し・やり直し・合成を行う",
 *   "処理": [
 *     "1: 作品の記録（ProjectData）を保持し、履歴は作品に保存しない（メモリ上だけ）",
 *     "2: 編集は選んだレイヤーの状態を差し替え、変更前後を履歴に積む（上限は HISTORY_LIMIT）",
 *     "3: 保持細部は CanvasState の規則（Rust Core と同じ）で編集する"
 *   ],
 *   "フィールド": {
 *     "data": "作品の記録",
 *     "undoStack": "取り消し用の履歴（古い順）",
 *     "redoStack": "やり直し用の履歴（新しい取り消しの順）"
 *   },
 *   "補足": "履歴は保存されない。読込直後は空。CLI契約の方針と同じ"
 * }
 */
export class Document {
  private readonly data: ProjectData;
  private undoStack: Edit[] = [];
  private redoStack: Edit[] = [];

  /**
   * {
   *   "責務": "作品の記録から Document を作る（外部からは create と fromJson を使う）",
   *   "処理": ["1: 作品の記録を格納する"],
   *   "引数": {
   *     "data": "検査済みの作品の記録"
   *   },
   *   "戻り値": "Document のインスタンス",
   *   "エラー": "なし"
   * }
   */
  private constructor(data: ProjectData) {
    this.data = data;
  }

  /**
   * {
   *   "責務": "指定の解像度で、空の背景1枚の新規作品を作る",
   *   "処理": [
   *     "1: 解像度の上限と正の整数を確かめる",
   *     "2: 透明な画像から状態を作り、背景レイヤーとして選択中にする"
   *   ],
   *   "引数": {
   *     "width": "横幅（画素）",
   *     "height": "縦幅（画素）"
   *   },
   *   "戻り値": "新規作品の Document",
   *   "エラー": "解像度が不正なら usage"
   * }
   */
  static create(width: number, height: number): Document {
    checkResolution(width, height);
    const layer: LayerRecord = {
      name: DEFAULT_LAYER_NAME,
      visible: true,
      canvas: CanvasState.fromRaster(new Raster(width, height)),
      extraSource: {},
      extraLayer: {},
    };
    return new Document({ width, height, activeLayer: DEFAULT_LAYER_NAME, layers: [layer], extraRoot: {} });
  }

  /**
   * {
   *   "責務": "JSON v2 の文字列から作品を読み込む",
   *   "処理": ["1: parseProject で検査して Document にする（履歴は空）"],
   *   "引数": {
   *     "text": "作品JSONの文字列"
   *   },
   *   "戻り値": "読み込んだ Document",
   *   "エラー": "不正な作品は invalid_project"
   * }
   */
  static fromJson(text: string): Document {
    return new Document(parseProject(text));
  }

  /**
   * {
   *   "責務": "作品を JSON v2 の文字列にする",
   *   "処理": ["1: serializeProject で書き出す（履歴は含めない）"],
   *   "引数": {},
   *   "戻り値": "JSON v2 の文字列",
   *   "エラー": "上限超過は resource_limit"
   * }
   */
  toJson(): string {
    return serializeProject(this.data);
  }

  /** 横幅（画素数） */
  get width(): number {
    return this.data.width;
  }

  /** 縦幅（画素数） */
  get height(): number {
    return this.data.height;
  }

  /** レイヤー名の一覧（下から上の順） */
  get layerNames(): string[] {
    return this.data.layers.map((layer) => layer.name);
  }

  /** 選択中（編集の対象）のレイヤー名 */
  get activeLayer(): string {
    return this.data.activeLayer;
  }

  /** 取り消せるかどうか */
  get canUndo(): boolean {
    return this.undoStack.length > 0;
  }

  /** やり直せるかどうか */
  get canRedo(): boolean {
    return this.redoStack.length > 0;
  }

  /**
   * {
   *   "責務": "編集の対象のレイヤーを切り替える",
   *   "処理": [
   *     "1: 名前が存在するか確かめる",
   *     "2: 選択中の名前を変える（履歴は変えない）"
   *   ],
   *   "引数": {
   *     "name": "レイヤー名"
   *   },
   *   "戻り値": "なし",
   *   "エラー": "存在しない名前は usage"
   * }
   */
  setActiveLayer(name: string): void {
    this.findLayer(name);
    this.data.activeLayer = name;
  }

  /**
   * {
   *   "責務": "指定の画素の色を返す（保持細部と分割記録を反映した表示の色）",
   *   "処理": [
   *     "1: 座標が範囲内か確かめる",
   *     "2: レイヤーの状態から色を求め、保存形式の値にする"
   *   ],
   *   "引数": {
   *     "x": "横の座標（0始まり）",
   *     "y": "縦の座標（0始まり）",
   *     "layer": "レイヤー名（省略時は選択中のレイヤー）"
   *   },
   *   "戻り値": "画素（null は透明、または #RRGGBB / #RRGGBBAA）",
   *   "エラー": "範囲外は out_of_bounds、レイヤー名が無ければ usage"
   * }
   */
  pixel(x: number, y: number, layer?: string): Pixel {
    this.checkBounds(x, y);
    return encodeColor(this.findLayer(layer ?? this.data.activeLayer).canvas.sample(x, y));
  }

  /**
   * {
   *   "責務": "画素に色を描く",
   *   "処理": [
   *     "1: 色を正規化し、座標を確かめる",
   *     "2: 対象のレイヤーの状態を、細部の方針に従って描画し、変われば履歴に積む"
   *   ],
   *   "引数": {
   *     "x": "横の座標", "y": "縦の座標", "color": "#RRGGBB または #RRGGBBAA",
   *     "options": "対象レイヤーと細部の扱い（省略可）"
   *   },
   *   "戻り値": "画素が変わったら true、変わらなければ false",
   *   "エラー": "色が不正なら invalid_color、範囲外は out_of_bounds、上限超過は resource_limit"
   * }
   */
  paint(x: number, y: number, color: string, options: EditOptions = {}): boolean {
    const normalized = normalizeColor(color);
    return this.edit(x, y, decodeColor(normalized), options);
  }

  /**
   * {
   *   "責務": "画素を透明にする",
   *   "処理": ["1: 透明（0,0,0,0）を描く処理と同じ規則で変える"],
   *   "引数": {
   *     "x": "横の座標", "y": "縦の座標", "options": "対象レイヤーと細部の扱い（省略可）"
   *   },
   *   "戻り値": "画素が変わったら true",
   *   "エラー": "paint と同じ"
   * }
   */
  erase(x: number, y: number, options: EditOptions = {}): boolean {
    return this.edit(x, y, [0, 0, 0, 0], options);
  }

  /**
   * {
   *   "責務": "直前の編集を1回取り消す",
   *   "処理": [
   *     "1: 履歴が無ければ何もしない",
   *     "2: 変更前の状態に戻し、やり直しの履歴へ移す"
   *   ],
   *   "引数": {},
   *   "戻り値": "なし",
   *   "エラー": "なし"
   * }
   */
  undo(): void {
    const edit = this.undoStack.pop();
    if (!edit) {
      return;
    }
    this.findLayer(edit.layer).canvas = edit.before;
    this.redoStack.push(edit);
  }

  /**
   * {
   *   "責務": "取り消した編集を1回やり直す",
   *   "処理": [
   *     "1: やり直しの履歴が無ければ何もしない",
   *     "2: 変更後の状態に進め、取り消しの履歴へ戻す"
   *   ],
   *   "引数": {},
   *   "戻り値": "なし",
   *   "エラー": "なし"
   * }
   */
  redo(): void {
    const edit = this.redoStack.pop();
    if (!edit) {
      return;
    }
    this.findLayer(edit.layer).canvas = edit.after;
    this.undoStack.push(edit);
  }

  /**
   * {
   *   "責務": "表示中のレイヤーを下から上へ合成し、RGBA の画素列を作る",
   *   "処理": [
   *     "1: 背景を透明黒（0,0,0,0）にする",
   *     "2: 表示中のレイヤーの画像を、下の順から、アルファ合成（source over、直線アルファ）で重ねる",
   *     "3: 結果を0〜255の整数にまるめる"
   *   ],
   *   "引数": {},
   *   "戻り値": "幅×高さ×4 バイトの RGBA（行優先、左上から）",
   *   "エラー": "なし"
   * }
   */
  renderRgba(): Uint8Array {
    const { width, height } = this;
    // 内部のアルファは0〜1、色は0〜255で持つ
    const out = new Float64Array(width * height * 4);
    for (const layer of this.data.layers) {
      if (!layer.visible) {
        continue;
      }
      const src = layer.canvas.render().data;
      for (let i = 0; i < out.length; i += 4) {
        const sa8 = src[i + 3]!;
        if (sa8 === 0) {
          continue;
        }
        const sa = sa8 / 255;
        const da = out[i + 3]!;
        const outA = sa + da * (1 - sa);
        out[i] = (src[i]! * sa + out[i]! * da * (1 - sa)) / outA;
        out[i + 1] = (src[i + 1]! * sa + out[i + 1]! * da * (1 - sa)) / outA;
        out[i + 2] = (src[i + 2]! * sa + out[i + 2]! * da * (1 - sa)) / outA;
        out[i + 3] = outA;
      }
    }
    const result = new Uint8Array(out.length);
    for (let i = 0; i < out.length; i += 4) {
      result[i] = Math.round(out[i]!);
      result[i + 1] = Math.round(out[i + 1]!);
      result[i + 2] = Math.round(out[i + 2]!);
      result[i + 3] = Math.round(out[i + 3]! * 255);
    }
    return result;
  }

  /**
   * {
   *   "責務": "1画素の編集を行い、変われば履歴に積む",
   *   "処理": [
   *     "1: 座標とレイヤーを確かめる",
   *     "2: 対象の状態に、細部の方針に従って描画する（変更がなければ終わり）",
   *     "3: 変更前後を履歴に積み、やり直しの履歴を消す（上限を超えたら古い順に捨てる）"
   *   ],
   *   "引数": {
   *     "x": "横の座標", "y": "縦の座標", "color": "新しい色（RGBA）", "options": "対象レイヤーと細部の扱い"
   *   },
   *   "戻り値": "画素が変わったら true",
   *   "エラー": "out_of_bounds・usage・resource_limit"
   * }
   */
  private edit(x: number, y: number, color: Color, options: EditOptions): boolean {
    this.checkBounds(x, y);
    const name = options.layer ?? this.data.activeLayer;
    const layer = this.findLayer(name);
    const policy: DetailPolicy = options.discardDetail ? "discard" : "preserve";
    const before = layer.canvas;
    const after = before.paint(x, y, color, policy);
    if (!after) {
      return false;
    }
    layer.canvas = after;
    this.undoStack.push({ layer: name, before, after });
    if (this.undoStack.length > HISTORY_LIMIT) {
      this.undoStack.shift();
    }
    this.redoStack = [];
    return true;
  }

  /**
   * {
   *   "責務": "座標が作品の中かを確かめる",
   *   "処理": ["1: 整数で、0以上・幅/高さ未満かを確認する"],
   *   "引数": {
   *     "x": "横の座標", "y": "縦の座標"
   *   },
   *   "戻り値": "なし",
   *   "エラー": "範囲外は out_of_bounds"
   * }
   */
  private checkBounds(x: number, y: number): void {
    const inside = Number.isInteger(x) && Number.isInteger(y) && x >= 0 && y >= 0 && x < this.width && y < this.height;
    if (!inside) {
      throw new DotEditorError("out_of_bounds", `座標 (${x}, ${y}) は作品の範囲外です`);
    }
  }

  /**
   * {
   *   "責務": "レイヤー名から、レイヤーの記録を探す",
   *   "処理": ["1: 名前が一致する最初のレイヤーを返す"],
   *   "引数": {
   *     "name": "レイヤー名"
   *   },
   *   "戻り値": "レイヤーの記録",
   *   "エラー": "無ければ usage"
   * }
   */
  private findLayer(name: string): LayerRecord {
    const layer = this.data.layers.find((l) => l.name === name);
    if (!layer) {
      throw new DotEditorError("usage", `レイヤー「${name}」が見つかりません`);
    }
    return layer;
  }
}
