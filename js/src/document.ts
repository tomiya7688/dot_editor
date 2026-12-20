import { blendOver } from "./alpha.js";
import { CanvasState } from "./canvas-state.js";
import { decodeColor, encodeColor, normalizeColor, type Pixel } from "./color.js";
import { dotArtData } from "./dot-art.js";
import { DotEditorError } from "./errors.js";
import { DEFAULT_MAX_PIXELS, MAX_LAYERS } from "./limits.js";
import { decodePng, encodePng } from "./png.js";
import { parseProject, serializeProject, checkResolution, type LayerRecord, type ProjectData } from "./project-json.js";
import { Raster, type Color, type Size } from "./raster.js";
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
 *   "責務": "作品の状態（寸法・選択中のレイヤー・レイヤーの並び）を、取り消し用に写す",
 *   "フィールド": {
 *     "width": "横幅", "height": "縦幅", "activeLayer": "選択中のレイヤー名", "layers": "レイヤーの記録の写し"
 *   },
 *   "補足": "Rust Core の DocumentState と同じく、作品全体を単位にする"
 * }
 */
interface DocState {
  width: number;
  height: number;
  activeLayer: string;
  layers: LayerRecord[];
}

/**
 * {
 *   "責務": "1回の編集の前後の状態を、取り消し・やり直しのために記録する",
 *   "フィールド": {
 *     "before": "変更前の状態", "after": "変更後の状態"
 *   },
 *   "補足": "状態は写しとして持つため、後から変わらない"
 * }
 */
interface Edit {
  before: DocState;
  after: DocState;
}

/**
 * {
 *   "責務": "作品（レイヤー付きの JSON v2）を保持し、描画・編集・取り消し・やり直し・合成・書き出しを行う",
 *   "処理": [
 *     "1: 作品の記録（ProjectData）を保持し、履歴は作品に保存しない（メモリ上だけ）",
 *     "2: 編集は作品全体の状態を写して履歴に積む（上限は HISTORY_LIMIT）",
 *     "3: 保持細部・分割・格子の変更は CanvasState の規則（Rust Core と同じ）で行う"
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

  /**
   * {
   *   "責務": "作品を PNG（RGBA、8bit）のバイト列にする。使った色があれば完成絵の補助チャンク dtEd を付ける",
   *   "処理": [
   *     "1: 表示中のレイヤーを、表示の寸法（子セルを含む）で合成する",
   *     "2: 色数が上限以内なら、dtEd（解像度・パレット・拡大率1）を IHDR の直後に入れて PNG にする"
   *   ],
   *   "引数": {},
   *   "戻り値": "PNG のバイト列（CLI の export render の既定と同じバイト列）",
   *   "エラー": "なし"
   * }
   */
  toPng(): Uint8Array {
    const image = this.composite();
    const extra = dotArtData(image.width, image.height, image.data);
    return encodePng(image.width, image.height, image.data, extra ? { kind: "dtEd", data: extra } : undefined);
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
   *   "責務": "PNG 画像から、背景1枚の作品を作る（取り込み）",
   *   "処理": [
   *     "1: PNG を RGBA に読み、解像度の上限を確かめる",
   *     "2: 画素を背景レイヤーに写し、履歴が空の作品にする"
   *   ],
   *   "引数": { "bytes": "PNG ファイルのバイト列（8bit の RGB / RGBA）" },
   *   "戻り値": "読み込んだ Document",
   *   "エラー": "壊れた・未対応の PNG は usage、寸法が上限超過なら usage"
   * }
   */
  static fromPng(bytes: Uint8Array): Document {
    let decoded: ReturnType<typeof decodePng>;
    try {
      decoded = decodePng(bytes);
    } catch (error) {
      throw new DotEditorError("usage", error instanceof Error ? error.message : "PNG を読めません");
    }
    checkResolution(decoded.width, decoded.height);
    const raster = new Raster(decoded.width, decoded.height);
    raster.data.set(decoded.rgba);
    const layer: LayerRecord = {
      name: DEFAULT_LAYER_NAME,
      visible: true,
      canvas: CanvasState.fromRaster(raster),
      extraSource: {},
      extraLayer: {},
    };
    return new Document({
      width: decoded.width,
      height: decoded.height,
      activeLayer: DEFAULT_LAYER_NAME,
      layers: [layer],
      extraRoot: {},
    });
  }

  /**
   * {
   *   "責務": "4近傍で連結する同色の領域を指定色で塗りつぶす（消しゴムなら透明にする）",
   *   "処理": [
   *     "1: 座標を確かめ、起点の表示色を基準に幅優先で領域を集める",
   *     "2: 同色への置換は変更なし。領域の各画素を同じ規則で描画し、1回の履歴にまとめる"
   *   ],
   *   "引数": {
   *     "x": "起点の横座標", "y": "起点の縦座標", "color": "置換色", "options": "対象レイヤー・細部の扱い・erase（透明にする）"
   *   },
   *   "戻り値": "変更した画素数",
   *   "エラー": "範囲外は out_of_bounds、色が不正なら invalid_color、上限超過は resource_limit"
   * }
   */
  fill(x: number, y: number, color: string, options: EditOptions & { erase?: boolean } = {}): number {
    this.checkBounds(x, y);
    const replacement: Color = options.erase ? [0, 0, 0, 0] : decodeColor(normalizeColor(color));
    const name = options.layer ?? this.data.activeLayer;
    const layer = this.findLayer(name);
    const policy: DetailPolicy = options.discardDetail ? "discard" : "preserve";
    const same = (a: Color, b: Color): boolean => a[0] === b[0] && a[1] === b[1] && a[2] === b[2] && a[3] === b[3];
    const original = layer.canvas.sample(x, y);
    if (same(original, replacement) && policy === "preserve") {
      return 0;
    }
    const width = this.width;
    const height = this.height;
    const visited = new Uint8Array(width * height);
    const queue: number[] = [y * width + x];
    visited[y * width + x] = 1;
    const points: number[] = [];
    for (let head = 0; head < queue.length; head++) {
      const index = queue[head]!;
      const px = index % width;
      const py = (index - px) / width;
      if (!same(layer.canvas.sample(px, py), original)) {
        continue;
      }
      points.push(index);
      for (const [nx, ny] of [[px - 1, py], [px + 1, py], [px, py - 1], [px, py + 1]] as const) {
        if (nx >= 0 && ny >= 0 && nx < width && ny < height && !visited[ny * width + nx]) {
          visited[ny * width + nx] = 1;
          queue.push(ny * width + nx);
        }
      }
    }
    const before = this.snapshot();
    let canvas = layer.canvas;
    let changed = 0;
    for (const index of points) {
      const next = canvas.paint(index % width, Math.floor(index / width), replacement, policy);
      if (next) {
        canvas = next;
        changed++;
      }
    }
    if (changed === 0) {
      return 0;
    }
    layer.canvas = canvas;
    this.record(before);
    return changed;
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
   *   "責務": "選択中のレイヤーのセルを展開する（子セルを表示する）",
   *   "処理": [
   *     "1: 座標を確かめる",
   *     "2: 展開済みなら変更なし、それ以外は展開して履歴に積む"
   *   ],
   *   "引数": {
   *     "x": "横の座標", "y": "縦の座標"
   *   },
   *   "戻り値": "変わったら true",
   *   "エラー": "範囲外は out_of_bounds、子の格子が上限を超えれば resource_limit"
   * }
   */
  splitCell(x: number, y: number): boolean {
    this.checkBounds(x, y);
    const layer = this.findLayer(this.data.activeLayer);
    return this.commitLayer(layer.name, layer.canvas.splitCell(x, y));
  }

  /**
   * {
   *   "責務": "選択中のレイヤーの長方形の範囲のセルを、まとめて展開する（1回の編集）",
   *   "処理": [
   *     "1: 範囲を Canvas の規則で検査し、展開する",
   *     "2: 新しく展開したセルが1つ以上あれば履歴に積む"
   *   ],
   *   "引数": {
   *     "x": "左上の横の座標", "y": "左上の縦の座標", "width": "幅", "height": "高さ"
   *   },
   *   "戻り値": "新しく展開したセル数（変わらなければ 0）",
   *   "エラー": "範囲が不正・格子の外は usage、上限超えは resource_limit"
   * }
   */
  splitRegion(x: number, y: number, width: number, height: number): number {
    const layer = this.findLayer(this.data.activeLayer);
    const { canvas, expanded } = layer.canvas.splitRegion(x, y, width, height);
    return this.commitLayer(layer.name, canvas) ? expanded : 0;
  }

  /**
   * {
   *   "責務": "選択中のレイヤーで、セルの表示色を保ったまま保持細部を捨てる",
   *   "処理": [
   *     "1: 座標を確かめる",
   *     "2: 細部が無ければ変更なし、あれば破棄して履歴に積む"
   *   ],
   *   "引数": {
   *     "x": "横の座標", "y": "縦の座標"
   *   },
   *   "戻り値": "変わったら true",
   *   "エラー": "範囲外は out_of_bounds"
   * }
   */
  discardDetail(x: number, y: number): boolean {
    this.checkBounds(x, y);
    const layer = this.findLayer(this.data.activeLayer);
    return this.commitLayer(layer.name, layer.canvas.discardDetail(x, y));
  }

  /**
   * {
   *   "責務": "作品の格子（解像度）を、全レイヤーについて変える",
   *   "処理": [
   *     "1: 寸法の上限と正の整数を確かめる",
   *     "2: 同じ寸法で細部を残す指定なら変更なしにする",
   *     "3: 全レイヤーを、細部の方針に従って変え、作品全体の寸法を変えて履歴に積む"
   *   ],
   *   "引数": {
   *     "width": "新しい横幅", "height": "新しい縦幅",
   *     "options": "discardDetail が true なら細部を捨てる（CLI の --discard-detail と同じ）"
   *   },
   *   "戻り値": "変わったら true",
   *   "エラー": "寸法が不正・上限超えは usage"
   * }
   */
  setResolution(width: number, height: number, options: { discardDetail?: boolean } = {}): boolean {
    checkResolution(width, height);
    const policy: DetailPolicy = options.discardDetail ? "discard" : "preserve";
    const grid: Size = { width, height };
    if (width === this.width && height === this.height && policy === "preserve") {
      return false;
    }
    const before = this.snapshot();
    this.data.layers = this.data.layers.map((layer) => ({
      ...layer,
      canvas: layer.canvas.setResolution(grid, policy) ?? layer.canvas,
    }));
    this.data.width = width;
    this.data.height = height;
    this.record(before);
    return true;
  }

  /**
   * {
   *   "責務": "最上層に空のレイヤーを追加し、それを選択中にする",
   *   "処理": [
   *     "1: 名前の前後の空白を除き、空でなく重複しないことを確かめる",
   *     "2: レイヤー数と合計画素数（現在の合計＋追加分の w×h）の上限を確かめる",
   *     "3: 透明な1枚を最上層に加え、履歴に積む"
   *   ],
   *   "引数": {
   *     "name": "レイヤー名"
   *   },
   *   "戻り値": "なし",
   *   "エラー": "名前が不正・重複は usage、レイヤー数や画素数の上限超えは resource_limit"
   * }
   */
  addLayer(name: string): void {
    const clean = name.trim();
    if (clean === "") {
      throw new DotEditorError("usage", "レイヤー名は空にできません");
    }
    if (this.data.layers.some((layer) => layer.name === clean)) {
      throw new DotEditorError("usage", `レイヤー「${clean}」は既にあります`);
    }
    if (this.data.layers.length >= MAX_LAYERS) {
      throw new DotEditorError("resource_limit", "レイヤー数が上限を超えます");
    }
    const { width, height } = this;
    if (this.totalStoredPixels() + width * height > DEFAULT_MAX_PIXELS) {
      throw new DotEditorError("resource_limit", "合計画素数が上限を超えます");
    }
    const before = this.snapshot();
    this.data.layers.push({
      name: clean,
      visible: true,
      canvas: CanvasState.fromRaster(new Raster(width, height)),
      extraSource: {},
      extraLayer: {},
    });
    this.data.activeLayer = clean;
    this.record(before);
  }

  /**
   * {
   *   "責務": "指定のレイヤー（省略時は選択中）を削除する",
   *   "処理": [
   *     "1: 最後の1枚でないことと、名前が存在することを確かめる",
   *     "2: レイヤーを取り除き、削除したものが選択中だった場合は先頭のレイヤーを選択する",
   *     "3: 履歴に積む"
   *   ],
   *   "引数": {
   *     "name": "削除するレイヤー名（省略時は選択中）"
   *   },
   *   "戻り値": "なし",
   *   "エラー": "最後の1枚・存在しない名前は usage"
   * }
   */
  removeLayer(name?: string): void {
    const target = this.findLayer(name ?? this.data.activeLayer).name;
    if (this.data.layers.length === 1) {
      throw new DotEditorError("usage", "レイヤーは最低1枚必要です（最後の1枚は削除できません）");
    }
    const before = this.snapshot();
    this.data.layers = this.data.layers.filter((layer) => layer.name !== target);
    if (target === this.data.activeLayer) {
      this.data.activeLayer = this.data.layers[0]!.name;
    }
    this.record(before);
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
    this.restore(edit.before);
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
    this.restore(edit.after);
    this.undoStack.push(edit);
  }

  /**
   * {
   *   "責務": "表示中のレイヤーを合成した RGBA の画素列を返す（表示の寸法は nativeResolution と同じ）",
   *   "処理": [
   *     "1: 合成の寸法（子セルを含む表示の寸法）を求める",
   *     "2: 表示中のレイヤーを下から上へ、Rust と同じ整数の重ね合わせで合成する"
   *   ],
   *   "引数": {},
   *   "戻り値": "幅×高さ×4 バイトの RGBA（行優先、左上から）。背景は透明黒",
   *   "エラー": "子の格子が上限を超えれば resource_limit"
   * }
   */
  renderRgba(): Uint8Array {
    return this.composite().data;
  }

  /**
   * {
   *   "責務": "表示（合成）の寸法を返す。展開済みのセルがあれば、子セルの寸法になる",
   *   "処理": ["1: 各レイヤーの表示の寸法を調べ、格子と違うものがあればそれを返す"],
   *   "引数": {},
   *   "戻り値": "寸法（幅・高さ）",
   *   "エラー": "子の格子が上限を超えれば resource_limit"
   * }
   */
  nativeResolution(): Size {
    const logical = { width: this.width, height: this.height };
    for (const layer of this.data.layers) {
      const native = layer.canvas.nativeResolution();
      if (native.width !== logical.width || native.height !== logical.height) {
        return native;
      }
    }
    return logical;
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
    return this.commitLayer(name, layer.canvas.paint(x, y, color, policy));
  }

  /**
   * {
   *   "責務": "レイヤーの新しい状態を確定し、変更前の作品の状態を履歴に積む",
   *   "処理": [
   *     "1: 新しい状態が無ければ変更なし（false）",
   *     "2: 変更前の状態を写し、レイヤーを差し替え、履歴に積む（やり直しの履歴は消す）"
   *   ],
   *   "引数": {
   *     "name": "対象のレイヤー名", "next": "新しい状態（変更がなければ null）"
   *   },
   *   "戻り値": "変わったら true",
   *   "エラー": "なし"
   * }
   */
  private commitLayer(name: string, next: CanvasState | null): boolean {
    if (!next) {
      return false;
    }
    const before = this.snapshot();
    this.findLayer(name).canvas = next;
    this.record(before);
    return true;
  }

  /**
   * {
   *   "責務": "現在の作品の状態を写す（取り消し用、レイヤーの記録は複製する）",
   *   "処理": ["1: 寸法・選択中の名前・レイヤーの記録（浅い複製）を返す"],
   *   "引数": {},
   *   "戻り値": "状態の写し",
   *   "エラー": "なし"
   * }
   */
  private snapshot(): DocState {
    return {
      width: this.data.width,
      height: this.data.height,
      activeLayer: this.data.activeLayer,
      layers: this.data.layers.map((layer) => ({ ...layer })),
    };
  }

  /**
   * {
   *   "責務": "写した状態を作品に戻す（戻した後も、履歴の写しは変わらない）",
   *   "処理": ["1: 寸法・選択中の名前・レイヤーの記録を複製して格納する"],
   *   "引数": {
   *     "state": "戻す状態の写し"
   *   },
   *   "戻り値": "なし",
   *   "エラー": "なし"
   * }
   */
  private restore(state: DocState): void {
    this.data.width = state.width;
    this.data.height = state.height;
    this.data.activeLayer = state.activeLayer;
    this.data.layers = state.layers.map((layer) => ({ ...layer }));
  }

  /**
   * {
   *   "責務": "取り消し用の履歴に1件積み、やり直しの履歴を消す（上限を超えたら古い順に捨てる）",
   *   "処理": [
   *     "1: 変更前の写しと、現在の状態の写しを履歴に積む",
   *     "2: 上限を超えたら先頭（古い方）を捨て、やり直しの履歴を空にする"
   *   ],
   *   "引数": {
   *     "before": "変更前の状態の写し"
   *   },
   *   "戻り値": "なし",
   *   "エラー": "なし"
   * }
   */
  private record(before: DocState): void {
    this.undoStack.push({ before, after: this.snapshot() });
    if (this.undoStack.length > HISTORY_LIMIT) {
      this.undoStack.shift();
    }
    this.redoStack = [];
  }

  /**
   * {
   *   "責務": "表示中のレイヤーを下から上へ、Rust と同じ整数の重ね合わせで合成する",
   *   "処理": [
   *     "1: 表示の寸法を求め、透明黒の画像を作る",
   *     "2: 表示中のレイヤーを、表示の寸法の画像にして、下の順から重ねる（最近傍で拡大する）"
   *   ],
   *   "引数": {},
   *   "戻り値": "合成した画像",
   *   "エラー": "子の格子が上限を超えれば resource_limit"
   * }
   */
  private composite(): Raster {
    const target = this.nativeResolution();
    const out = new Raster(target.width, target.height);
    for (const layer of this.data.layers) {
      if (!layer.visible) {
        continue;
      }
      const source = scaleNearest(layer.canvas.renderNative(), target).data;
      const dest = out.data;
      for (let i = 0; i < dest.length; i += 4) {
        // 上の画素が透明なら、blendOver は下の色をそのまま返すため、書き込みを省く
        if (source[i + 3] === 0) {
          continue;
        }
        const blended = blendOver(
          [source[i]!, source[i + 1]!, source[i + 2]!, source[i + 3]!],
          [dest[i]!, dest[i + 1]!, dest[i + 2]!, dest[i + 3]!],
        );
        dest.set(blended, i);
      }
    }
    return out;
  }

  /**
   * {
   *   "責務": "全レイヤーの保持する画素数（保存のための量）の合計を求める",
   *   "処理": ["1: 各レイヤーの保持細部の画素数を足す"],
   *   "引数": {},
   *   "戻り値": "合計の画素数",
   *   "エラー": "なし"
   * }
   */
  private totalStoredPixels(): number {
    return this.data.layers.reduce((sum, layer) => sum + layer.canvas.field.storedPixels(), 0);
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

/**
 * {
 *   "責務": "画像を、最近傍法で目標の寸法に拡大・縮小する（Rust の scale_nearest と同じ位置の選び方）",
 *   "処理": [
 *     "1: 寸法が同じならそのまま返す",
 *     "2: 出力画素の中心が属する元の画素を選んで色を写す"
 *   ],
 *   "引数": {
 *     "source": "元の画像", "target": "目標の寸法"
 *   },
 *   "戻り値": "目標の寸法の画像",
 *   "エラー": "なし"
 * }
 */
function scaleNearest(source: Raster, target: Size): Raster {
  if (source.width === target.width && source.height === target.height) {
    return source;
  }
  const out = new Raster(target.width, target.height);
  for (let y = 0; y < target.height; y++) {
    for (let x = 0; x < target.width; x++) {
      const sx = Math.floor(((2 * x + 1) * source.width) / (2 * target.width));
      const sy = Math.floor(((2 * y + 1) * source.height) / (2 * target.height));
      out.paint(x, y, source.sample(sx, sy));
    }
  }
  return out;
}
