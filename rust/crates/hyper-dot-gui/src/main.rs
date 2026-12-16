//! Rust版のデスクトップGUI。作品の編集はすべて `hyper-dot-core` の `LayeredCanvas` を通す。

#![forbid(unsafe_code)]

mod alt_keys;
mod canvas_limit_dialog;
mod color_dialog;
mod color_model;
mod default_palette;
mod session;

use std::path::{Path, PathBuf};

use alt_keys::ALT_KEY_TABLE;
use canvas_limit_dialog::{CanvasLimitState, LimitEvent};
use color_dialog::{ColorDialogState, DialogEvent};
use default_palette::DEFAULT_PALETTE;
use eframe::egui::{self, Color32, Sense, Stroke};
use hyper_dot_core::canvas_limits::{self, PIXELS_PER_MIB, read_canvas_limits};
use hyper_dot_core::palette_store::{self, PaletteStoreError, SavedPalette};
use hyper_dot_core::raster::{Color, MAX_DIMENSION, MAX_PIXELS};
use hyper_dot_core::resolution::Resolution;
use hyper_dot_core::ui_prefs::{self, GroupsOpen};
use session::Session;

const DEFAULT_SIZE: u32 = 16;
const CELL_PIXELS: f32 = 24.0;

///  {
///    責務: [SETTINGS_PANEL_WIDTH: 右側の設定パネルの幅（点）]
///    処理: [既定の窓（900×640）の中でキャンバスと並べても収まる幅にする]
///    フィールド: [なし（定数）]
///    副作用: [なし]
///    エラー: [なし]
/// }
const SETTINGS_PANEL_WIDTH: f32 = 220.0;

///  {
///    責務: [WINDOW_INNER_SIZE: 窓を開く時の内側の大きさ（論理点、幅×高さ）]
///    処理: [Python版の geometry("1040x740") と同じ値にする]
///    フィールド: [なし（定数）]
///    副作用: [なし]
///    エラー: [なし]
///    補足: [窓は既定どおり可変（縮小・拡大できる）。src/dot_editor.py と値を揃え、テストで比べる]
/// }
const WINDOW_INNER_SIZE: [f32; 2] = [1040.0, 740.0];

///  {
///    責務: [WINDOW_MIN_INNER_SIZE: 窓の内側の最低の大きさ（論理点、幅×高さ）]
///    処理: [Python版の minsize(900, 640) と同じ値にする（設計書 gui-usability.md §5）]
///    フィールド: [なし（定数）]
///    副作用: [なし]
///    エラー: [なし]
///    補足: [これより小さくは縮められない。src/dot_editor.py と値を揃え、テストで比べる]
/// }
const WINDOW_MIN_INNER_SIZE: [f32; 2] = [900.0, 640.0];

///  {
///    責務: [RUST_ALT_TARGETS: Rust版のGUIが実際に持つ部品のうち、アクセスキーの印を出す部品名の一覧]
///    処理: [ALT_KEY_TABLE の属性名だけを並べる。表にない名前は印が出ず、キーも受け付けない]
///    フィールド: [各要素はALT_KEY_TABLEの属性名]
///    副作用: [なし]
///    エラー: [なし]
///    補足: [色の見本・PNG以外の欄・寸法の数値欄は表に名前がないため対象外（未決事項）]
/// }
const RUST_ALT_TARGETS: &[&str] = &[
    "undo_button",
    "redo_button",
    "color_button",
    "save_project_button",
    "load_project_button",
    "save_button",
    "upscale_button",
    "halve_button",
    "size_button",
    "palette_save_button",
    "palette_load_button",
    "palette_delete_button",
];

///  {
///    責務: [PaletteConfirm: パレットの上書きや削除の確認待ちを表す]
///    フィールド: [
///   Nothing: 確認待ちの操作はない,
///   Overwrite: 同じ名前への上書きを確認中（名前）,
///   Delete: 削除を確認中（名前）
///   ]
///    副作用: [なし]
///    エラー: [なし]
/// }
#[derive(Debug, Clone, PartialEq, Eq)]
enum PaletteConfirm {
    Nothing,
    Overwrite(String),
    Delete(String),
}

///  {
///    責務: [GuiApp: 作品と画面の状態を保持する]
///    フィールド: [
///   session: 編集中の作品と現在のファイルパス（編集はSessionのメソッドを通す）,
///   color: 描画に使うRGBA色,
///   path: 保存・読込に使うファイルパス,
///   png_path: PNG書き出しに使うファイルパス,
///   message: 画面下部に出す直近の結果または失敗の説明,
///   resize_width: 任意の大きさの幅の入力欄の値,
///   resize_height: 任意の大きさの高さの入力欄の値,
///   shown_resolution: 入力欄が映している解像度（変わったら入力欄を合わせ直す）,
///   palette: 現在のパレットの色（RGB）,
///   palette_name: 現在のパレットの保存名（Noneは標準パレット）,
///   saved_palettes: 設定フォルダから読んだ保存済みパレット,
///   palette_file: パレットの保存先（決められなければNone）,
///   palette_name_input: 保存時に入力するパレット名,
///   palette_choice: 選択中のパレット（0は標準、nは保存済みのn番目）,
///   palette_confirm: 上書きや削除の確認待ち,
///   color_dialog: 任意の色を選ぶダイアログの状態（開いている間だけSome。閉じるとNone）,
///   canvas_limit: 作品の上限の窓の状態（開いている間だけSome。閉じるとNone）,
///   limits_file: 上限の設定ファイル canvas_limits.json の場所（決められなければNone）,
///   groups_open: 右側の設定グループの開閉（画面の状態。変わったら画面設定ファイルへ保存する）,
///   groups_file: 画面設定ファイル（決められなければNone。保存はせず画面の状態だけ変える）,
///   alt_fired: 今のフレームでAlt＋文字により実行するアクセスキー（無ければNone）,
///   alt_targets: 描画中に積む、今のフレームで描いた部品の名前と画面上の矩形（次のフレームでAlt＋文字の対象にし、印もこの記録で描く）
///   ]
/// }
struct GuiApp {
    session: Session,
    color: Color32,
    path: String,
    png_path: String,
    message: String,
    resize_width: u32,
    resize_height: u32,
    shown_resolution: Resolution,
    palette: Vec<[u8; 3]>,
    palette_name: Option<String>,
    saved_palettes: Vec<SavedPalette>,
    palette_file: Option<PathBuf>,
    palette_name_input: String,
    palette_choice: usize,
    palette_confirm: PaletteConfirm,
    color_dialog: Option<ColorDialogState>,
    canvas_limit: Option<CanvasLimitState>,
    limits_file: Option<PathBuf>,
    groups_open: GroupsOpen,
    groups_file: Option<PathBuf>,
    alt_fired: Option<char>,
    alt_targets: Vec<(&'static str, egui::Rect)>,
}

impl GuiApp {
    ///  {
    ///    責務: [new: 既定の大きさの空の作品でGUIを作る]
    ///    処理: [既定の解像度で作品を作り、初期状態を設定する。アクセスキーの表が規則に合うかも起動時に検査し、合わなければ画面に出す]
    ///    引数: []
    ///    戻り値: [GuiApp]
    /// }
    fn new() -> Self {
        let resolution = Resolution::new(DEFAULT_SIZE, DEFAULT_SIZE).expect("既定の解像度は正");
        let mut session = Session::new(resolution).expect("既定の作品は作れる");
        // 起動時の作品にも設定ファイルの上限を入れる。読めなければ既定のまま動かし、理由を出す
        let budget_message = match session::pixel_budget() {
            Ok(max_pixels) => {
                session.set_max_pixels(max_pixels);
                None
            }
            Err(error) => Some(format!(
                "作品の上限を既定値で動かします（設定ファイルを読めません）: {error}"
            )),
        };
        let groups_file = ui_prefs::default_ui_prefs_path();
        let mut app = Self {
            session,
            color: Color32::from_rgb(20, 20, 20),
            path: "art.json".to_owned(),
            png_path: "art.png".to_owned(),
            message: "準備できました".to_owned(),
            resize_width: resolution.width(),
            resize_height: resolution.height(),
            shown_resolution: resolution,
            palette: DEFAULT_PALETTE.to_vec(),
            palette_name: None,
            saved_palettes: Vec::new(),
            palette_file: palette_store::default_palette_path(),
            palette_name_input: String::new(),
            palette_choice: 0,
            palette_confirm: PaletteConfirm::Nothing,
            color_dialog: None,
            canvas_limit: None,
            limits_file: canvas_limits::default_canvas_limits_path(),
            groups_open: initial_groups_open(groups_file.as_deref()),
            groups_file,
            alt_fired: None,
            alt_targets: Vec::new(),
        };
        if let Err(error) = alt_keys::validate_alt_key_table(ALT_KEY_TABLE) {
            app.message = format!("アクセスキーの表が規則に合いません: {error}");
        }
        if let Err(error) = app.reload_saved_palettes() {
            app.message =
                format!("保存済みのパレットを読めません（標準パレットで動きます）: {error}");
        }
        if let Some(message) = budget_message {
            app.message = message;
        }
        app
    }

    ///  {
    ///    責務: [rgba: 画面の色をCoreの色（RGBA8）へ変換する]
    ///    処理: [各成分をそのまま配列へ入れる]
    ///    引数: [color: 画面の色]
    ///    戻り値: [RGBA8の色]
    /// }
    fn rgba(color: Color32) -> Color {
        [color.r(), color.g(), color.b(), color.a()]
    }

    ///  {
    ///    責務: [save: 作品をJSON v2としてファイルへ保存する]
    ///    処理: [作品をJSONへ変換し、ファイルへ書く。失敗は説明を画面へ出し、作品は変えない]
    ///    引数: []
    ///    戻り値: [なし。結果はmessageへ入る]
    /// }
    fn save(&mut self) {
        let result = self.session.save(Path::new(&self.path));
        self.message = match result {
            Ok(()) => format!("保存しました: {}", self.shown_path()),
            Err(error) => format!("保存できません: {error}"),
        };
    }

    ///  {
    ///    責務: [export_png: 表示中の画像をPNGとしてファイルへ書き出す]
    ///    処理: [SessionのPNG書き出しを呼ぶ。失敗は説明を画面へ出し、作品は変えない]
    ///    引数: []
    ///    戻り値: [なし。結果はmessageへ入る]
    /// }
    fn export_png(&mut self) {
        let result = self.session.export_png(Path::new(&self.png_path));
        self.message = match result {
            Ok(()) => format!("PNGを書き出しました: {}", self.png_path),
            Err(error) => format!("PNGを書き出せません: {error}"),
        };
    }

    ///  {
    ///    責務: [load: JSON v2の作品を読み込んで置き換える]
    ///    処理: [読み込みとJSON解釈が成功したときだけ作品を置き換える]
    ///    引数: []
    ///    戻り値: [なし。結果はmessageへ入る]
    /// }
    fn load(&mut self) {
        match Session::load(Path::new(&self.path)) {
            Ok(session) => {
                self.session = session;
                self.message = format!("読み込みました: {}", self.shown_path());
            }
            Err(error) => self.message = format!("読み込めません: {error}"),
        }
    }

    ///  {
    ///    責務: [follow_resolution: 作品の解像度が変わった時に任意の大きさの入力欄を合わせ直す]
    ///    処理: [現在の解像度と表示中の解像度が違えば、入力欄を現在の値にする。入力途中の値は変えない]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [なし]
    /// }
    fn follow_resolution(&mut self) {
        let current = self.session.resolution();
        if current != self.shown_resolution {
            self.resize_width = current.width();
            self.resize_height = current.height();
            self.shown_resolution = current;
        }
    }

    ///  {
    ///    責務: [report_resize: 画素数の操作の結果を画面の説明へ書く]
    ///    処理: [成功なら大きさの変化を、変更なしなら理由を、失敗なら説明を、messageへ入れる]
    ///    引数: [verb: 操作名, before: 操作前の解像度, result: 操作の結果, note: 成功時に添える補足（空可）]
    ///    戻り値: [なし。作品は操作の結果のまま]
    /// }
    fn report_resize(
        &mut self,
        verb: &str,
        before: Resolution,
        result: Result<bool, String>,
        note: &str,
    ) {
        let after = self.session.resolution();
        self.message = match result {
            Ok(true) => format!(
                "{verb}しました: {}×{} → {}×{}{note}",
                before.width(),
                before.height(),
                after.width(),
                after.height()
            ),
            Ok(false) => "変更はありません（すでにその大きさです）".to_owned(),
            Err(error) => format!("{verb}できません: {error}"),
        };
    }

    ///  {
    ///    責務: [apply_at: キャンバス上の画面座標へ描画または消去を適用する]
    ///    処理: [座標を画素へ変換し、範囲内なら対応する編集メソッドを呼ぶ]
    ///    引数: [pos: 画面上の位置, origin: キャンバスの左上, erase: 消去なら真]
    ///    戻り値: [なし。失敗はmessageへ入る]
    /// }
    fn apply_at(&mut self, pos: egui::Pos2, origin: egui::Pos2, erase: bool) {
        let x = ((pos.x - origin.x) / CELL_PIXELS).floor();
        let y = ((pos.y - origin.y) / CELL_PIXELS).floor();
        if x < 0.0 || y < 0.0 {
            return;
        }
        // 範囲外の上限は Session 側で何もせず成功として扱う
        let (x, y) = (x as u32, y as u32);
        let result = if erase {
            self.session.erase(x, y)
        } else {
            self.session.paint(x, y, Self::rgba(self.color))
        };
        if let Err(error) = result {
            self.message = format!("編集できません: {error}");
        }
    }

    ///  {
    ///    責務: [reload_saved_palettes: 設定フォルダから保存済みパレットを読み直す]
    ///    処理: [保存先があれば読み、成功なら一覧を入れ替える。失敗なら一覧を空にして理由を返す（ファイルは変えない）]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [成功なら空、失敗なら説明の文字列]
    /// }
    fn reload_saved_palettes(&mut self) -> Result<(), String> {
        let Some(path) = self.palette_file.clone() else {
            self.saved_palettes.clear();
            return Err("保存先のフォルダが分かりません".to_owned());
        };
        match palette_store::load_palettes(&path) {
            Ok(palettes) => {
                self.saved_palettes = palettes;
                if self.palette_choice > self.saved_palettes.len() {
                    self.palette_choice = 0;
                }
                Ok(())
            }
            Err(error) => {
                self.saved_palettes.clear();
                self.palette_choice = 0;
                Err(error.to_string())
            }
        }
    }

    ///  {
    ///    責務: [save_palette: 現在のパレットに現在の描画色を足して、入力した名前で保存する]
    ///    処理: [
    ///      1: 描画色が無ければ足す（64色まで）
    ///      2: Coreの保存を呼ぶ。同名で置き換えを求められたら確認待ちにする
    ///      3: 保存できたら、そのパレットを現在のパレットにして一覧を読み直す
    ///    ]
    ///    引数: [self: 現在の状態, replace: 同名を置き換えるなら真]
    ///    戻り値: [なし。結果はmessageへ入る]
    /// }
    fn save_palette(&mut self, replace: bool) {
        let name = self.palette_name_input.trim().to_owned();
        let mut colors = self.palette.clone();
        let current = [self.color.r(), self.color.g(), self.color.b()];
        if !colors.contains(&current) && colors.len() < palette_store::MAX_COLORS {
            colors.push(current);
        }
        let Some(path) = self.palette_file.clone() else {
            self.message = "パレットを保存できません: 保存先のフォルダが分かりません".to_owned();
            return;
        };
        match palette_store::save_palette(&path, &name, &colors, replace) {
            Ok(()) => {
                self.palette = colors;
                self.palette_name = Some(name.clone());
                self.palette_confirm = PaletteConfirm::Nothing;
                self.message = format!("パレットを保存しました: {name}");
                if let Err(error) = self.reload_saved_palettes() {
                    self.message = format!("パレットを保存しましたが、一覧を読めません: {error}");
                }
                if let Some(index) = self
                    .saved_palettes
                    .iter()
                    .position(|item| item.name == name)
                {
                    self.palette_choice = index + 1;
                }
            }
            Err(PaletteStoreError::NameExists(existing)) if !replace => {
                self.message = format!("同じ名前のパレットがあります: {existing}");
                self.palette_confirm = PaletteConfirm::Overwrite(existing);
            }
            Err(error) => self.message = format!("パレットを保存できません: {error}"),
        }
    }

    ///  {
    ///    責務: [choose_palette: 選ばれたパレットを現在のパレットにする]
    ///    処理: [一覧を読み直してから、0なら標準、nなら保存済みのn番目の色を現在のパレットにする]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [なし。結果はmessageへ入る]
    /// }
    fn choose_palette(&mut self) {
        self.palette_confirm = PaletteConfirm::Nothing;
        if let Err(error) = self.reload_saved_palettes() {
            self.message = format!("パレットを読めません: {error}");
            return;
        }
        if self.palette_choice == 0 {
            self.palette = DEFAULT_PALETTE.to_vec();
            self.palette_name = None;
            self.message = "標準パレットに戻しました".to_owned();
            return;
        }
        match self.saved_palettes.get(self.palette_choice - 1).cloned() {
            Some(saved) => {
                self.message = format!("パレットを読み込みました: {}", saved.name);
                self.palette = saved.colors;
                self.palette_name = Some(saved.name);
            }
            None => self.message = "選んだパレットが見つかりません".to_owned(),
        }
    }

    ///  {
    ///    責務: [delete_saved_palette: 確認のあと保存済みパレットを1件消す]
    ///    処理: [Coreの削除を呼び、今使っていたパレットなら標準へ戻す。一覧を読み直す]
    ///    引数: [self: 現在の状態, name: 削除するパレットの名前]
    ///    戻り値: [なし。結果はmessageへ入る]
    /// }
    fn delete_saved_palette(&mut self, name: &str) {
        self.palette_confirm = PaletteConfirm::Nothing;
        let Some(path) = self.palette_file.clone() else {
            self.message = "パレットを削除できません: 保存先のフォルダが分かりません".to_owned();
            return;
        };
        match palette_store::delete_palette(&path, name) {
            Ok(()) => {
                if self.palette_name.as_deref() == Some(name) {
                    self.palette = DEFAULT_PALETTE.to_vec();
                    self.palette_name = None;
                }
                self.palette_choice = 0;
                self.message = format!("パレットを削除しました: {name}");
                if let Err(error) = self.reload_saved_palettes() {
                    self.message = format!("パレットを削除しましたが、一覧を読めません: {error}");
                }
            }
            Err(error) => self.message = format!("パレットを削除できません: {error}"),
        }
    }

    ///  {
    ///    責務: [palette_choice_label: 選択欄に表示する今の選択の名前を作る]
    ///    処理: [0なら標準、有効な番号なら保存済みの名前、それ以外は空にする]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [表示用の文字列]
    /// }
    fn palette_choice_label(&self) -> String {
        if self.palette_choice == 0 {
            return "標準".to_owned();
        }
        self.saved_palettes
            .get(self.palette_choice - 1)
            .map_or_else(String::new, |saved| saved.name.clone())
    }

    ///  {
    ///    責務: [shown_path: 画面に出す現在のファイルパスの文字列を作る]
    ///    処理: [Sessionが持つパスを表示用の文字列へ変換する。無ければ空文字]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [表示用の文字列]
    /// }
    fn shown_path(&self) -> String {
        self.session
            .path()
            .map_or_else(String::new, |path| path.display().to_string())
    }
}

impl GuiApp {
    ///  {
    ///    責務: [begin_alt_frame: 1フレームの最初にAltの印の表示条件を決め、押されたアクセスキーを取り出す]
    ///    処理: [
    ///      1: 前のフレームに実際に描かれた部品の記録を取り出し、今のフレームの記録を空にする
    ///      2: Altとフォーカス、ポップアップと確認段の有無から表示を決める
    ///      3: 表示するなら、前のフレームで描かれて印が出ていた部品のキーだけをAlt＋文字として1つ取り出して消費する（閉じたグループの中の部品は描かれないため消費しない）
    ///    ]
    ///    引数: [self: 現在の状態, ctx: 描画の文脈]
    ///    戻り値: [印を出すなら真]
    ///    エラー: [なし]
    ///    補足: [描かれた部品の記録は各フレームの描画中に積まれ、次のフレームの押下判定に使う。利用者が見ている印と押下の対象が一致する]
    /// }
    fn begin_alt_frame(&mut self, ctx: &egui::Context) -> bool {
        let drawn_last = std::mem::take(&mut self.alt_targets);
        self.alt_fired = None;
        let (alt_down, focused) = ctx.input(|input| (input.modifiers.alt, input.focused));
        let popup_open = egui::Popup::is_any_open(ctx);
        let dialog_open =
            self.palette_confirm != PaletteConfirm::Nothing || self.color_dialog.is_some();
        let visible = alt_keys::hints_visible(alt_down, focused, popup_open, dialog_open);
        if visible {
            let available: Vec<char> = drawn_last
                .iter()
                .filter(|(name, _rect)| RUST_ALT_TARGETS.contains(name))
                .filter_map(|(name, _rect)| alt_keys::alt_key_for(name, ALT_KEY_TABLE))
                .collect();
            self.alt_fired = ctx.input_mut(|input| alt_keys::take_alt_key(input, &available));
        }
        visible
    }

    ///  {
    ///    責務: [alt_hit: 部品のアクセスキーが今のフレームで押されたかを返す]
    ///    処理: [押されたキーが、表で名前の部品に割り当てられたキーと一致するかを調べる]
    ///    引数: [self: 現在の状態, name: 表にある部品の属性名]
    ///    戻り値: [押されていれば真]
    ///    エラー: [なし]
    /// }
    fn alt_hit(&self, name: &str) -> bool {
        self.alt_fired.is_some() && alt_keys::alt_key_for(name, ALT_KEY_TABLE) == self.alt_fired
    }

    ///  {
    ///    責務: [alt_button: 印の対象になるボタンを描き、押下またはAlt＋キーで押されたかを返す]
    ///    処理: [
    ///      1: ボタンを描き、押せる時だけ印の位置を記録する
    ///      2: クリックされたか、そのボタンのアクセスキーが押されたなら真を返す（押せない時は偽）
    ///    ]
    ///    引数: [self: 現在の状態, ui: 描画先, name: 表にある部品の属性名, enabled: 押せるか, text: ボタンの文字]
    ///    戻り値: [押されたら真]
    ///    エラー: [なし]
    /// }
    fn alt_button(
        &mut self,
        ui: &mut egui::Ui,
        name: &'static str,
        enabled: bool,
        text: &str,
    ) -> bool {
        let response = ui.add_enabled(enabled, egui::Button::new(text));
        if enabled {
            self.alt_targets.push((name, response.rect));
        }
        enabled && (response.clicked() || self.alt_hit(name))
    }

    ///  {
    ///    責務: [draw_alt_hints: 記録した部品の上に、アクセスキーの印を重ねて描く]
    ///    処理: [前景の層の描画先を作り、記録した各部品の右上に表のキーの印を描く（部品の配置は変えない）]
    ///    引数: [self: 現在の状態, ctx: 描画の文脈]
    ///    戻り値: [なし]
    ///    エラー: [なし]
    ///    副作用: [描画先へ印を追加する]
    /// }
    fn draw_alt_hints(&self, ctx: &egui::Context) {
        let painter = ctx.layer_painter(egui::LayerId::new(
            egui::Order::Foreground,
            egui::Id::unique("alt_hints"),
        ));
        for (name, rect) in &self.alt_targets {
            if let Some(key) = alt_keys::alt_key_for(name, ALT_KEY_TABLE) {
                alt_keys::draw_hint(&painter, *rect, key);
            }
        }
    }

    ///  {
    ///    責務: [open_color_dialog: 任意の色を選ぶダイアログを現在の描画色で開く]
    ///    処理: [現在の描画色のRGBを初期色にして、ダイアログの状態を作る（透明度は確定の時に元の値を保つ）]
    ///    引数: []
    ///    戻り値: [なし]
    ///    副作用: [color_dialog を Some にする]
    ///    エラー: [なし]
    /// }
    fn open_color_dialog(&mut self) {
        let [red, green, blue, _alpha] = self.color.to_srgba_unmultiplied();
        self.color_dialog = Some(ColorDialogState::new([red, green, blue]));
    }

    ///  {
    ///    責務: [apply_color_dialog_event: ダイアログが閉じた理由に応じて描画色を決め、ダイアログを閉じる]
    ///    処理: [確定なら RGB を描画色へ入れ、元の透明度は保つ。キャンセルなら描画色は変えない。どちらも状態を消す]
    ///    引数: [event: ダイアログが返した閉じる理由]
    ///    戻り値: [なし]
    ///    副作用: [描画色を変えることがあり、color_dialog を None にする]
    ///    エラー: [なし]
    /// }
    fn apply_color_dialog_event(&mut self, event: DialogEvent) {
        if let DialogEvent::Confirmed([red, green, blue]) = event {
            let [_, _, _, alpha] = self.color.to_srgba_unmultiplied();
            self.color = Color32::from_rgba_unmultiplied(red, green, blue, alpha);
        }
        self.color_dialog = None;
    }

    ///  {
    ///    責務: [palette_bar: パレットの保存・読込・削除の欄を描く]
    ///    処理: [
    ///      1: 現在のパレット名と保存済みの選択欄を出す
    ///      2: 保存・読込・削除のボタンを置き、削除と上書きは確認の段を出してから実行する
    ///    ]
    ///    引数: [ui: 上部パネルの描画先]
    ///    戻り値: [なし。操作の結果はmessageへ入る]
    /// }
    fn palette_bar(&mut self, ui: &mut egui::Ui) {
        ui.horizontal(|ui| {
            ui.label(self.palette_label());
            let selected = self.palette_choice_label();
            egui::ComboBox::from_id_salt("saved_palettes")
                .selected_text(selected)
                .show_ui(ui, |ui| {
                    ui.selectable_value(&mut self.palette_choice, 0, "標準");
                    for (index, saved) in self.saved_palettes.iter().enumerate() {
                        ui.selectable_value(
                            &mut self.palette_choice,
                            index + 1,
                            saved.name.clone(),
                        );
                    }
                });
            if self.alt_button(ui, "palette_load_button", true, "読込") {
                self.choose_palette();
            }
            ui.add(egui::TextEdit::singleline(&mut self.palette_name_input).desired_width(120.0));
            if self.alt_button(ui, "palette_save_button", true, "保存") {
                self.save_palette(false);
            }
            if self.alt_button(ui, "palette_delete_button", true, "削除") {
                self.palette_confirm = PaletteConfirm::Nothing;
                match self.saved_palettes.get(self.palette_choice.wrapping_sub(1)) {
                    Some(saved) if self.palette_choice > 0 => {
                        self.palette_confirm = PaletteConfirm::Delete(saved.name.clone());
                    }
                    _ => self.message = "削除する保存済みパレットを選んでください".to_owned(),
                }
            }
            match self.palette_confirm.clone() {
                PaletteConfirm::Nothing => {}
                PaletteConfirm::Overwrite(name) => {
                    ui.label(format!("「{name}」を上書きしますか？"));
                    if ui.button("上書きする").clicked() {
                        self.save_palette(true);
                    }
                    if ui.button("やめる").clicked() {
                        self.palette_confirm = PaletteConfirm::Nothing;
                    }
                }
                PaletteConfirm::Delete(name) => {
                    ui.label(format!("「{name}」を削除しますか？（元に戻せません）"));
                    if ui.button("削除する").clicked() {
                        self.delete_saved_palette(&name);
                    }
                    if ui.button("やめる").clicked() {
                        self.palette_confirm = PaletteConfirm::Nothing;
                    }
                }
            }
        });
    }

    ///  {
    ///    責務: [resolution_bar: 画素数の操作（増やす・減らす・任意の大きさ）の欄を描く]
    ///    処理: [現在の解像度と上限を表示し、ボタンと数値入力で操作を呼び、結果をmessageへ入れる。右側パネルの幅に合わせて折り返す]
    ///    引数: [ui: 右側の設定パネルの細部・解像度グループの描画先]
    ///    戻り値: [なし。操作の失敗は作品を変えず画面に出す]
    /// }
    fn resolution_bar(&mut self, ui: &mut egui::Ui) {
        ui.horizontal_wrapped(|ui| {
            let before = self.session.resolution();
            ui.label(self.resolution_label());
            if self.alt_button(ui, "upscale_button", true, "増やす（2倍）") {
                let result = self.session.upscale();
                self.report_resize("増やす", before, result, "");
            }
            if self.alt_button(ui, "halve_button", true, "減らす（半分）") {
                let result = self.session.halve();
                let note = if before.width() % 2 == 1 || before.height() % 2 == 1 {
                    "（奇数の辺は切り捨てのため1画素ずれます）"
                } else {
                    ""
                };
                self.report_resize("減らす", before, result, note);
            }
            if before.width() % 2 == 1 || before.height() % 2 == 1 {
                ui.label("奇数の辺があります（減らすと1画素ずれます）");
            }
            ui.separator();
            ui.label("任意の大きさ: 幅");
            ui.add(egui::DragValue::new(&mut self.resize_width));
            ui.label("高さ");
            ui.add(egui::DragValue::new(&mut self.resize_height));
            if self.alt_button(ui, "size_button", true, "この大きさにする") {
                let result = self.session.resize(self.resize_width, self.resize_height);
                self.report_resize("変更", before, result, "");
            }
            ui.separator();
            ui.label(format!("上限: 辺{MAX_DIMENSION}・総画素数{MAX_PIXELS}"));
        });
    }

    ///  {
    ///    責務: [palette_swatches: 現在のパレットの色を並べ、押された色を描画色にする]
    ///    処理: [現在のパレットの各色を見本ボタンとして描き、押されたらその色を self.color に設定する]
    ///    引数: [ui: 右側の設定パネルの色グループの描画先]
    ///    戻り値: [なし。描画色 self.color を変えることがある]
    /// }
    fn palette_swatches(&mut self, ui: &mut egui::Ui) {
        for [red, green, blue] in self.palette.clone() {
            let swatch = Color32::from_rgb(red, green, blue);
            let button = egui::Button::new("")
                .fill(swatch)
                .min_size(egui::vec2(18.0, 18.0));
            if ui.add(button).clicked() {
                self.color = swatch;
            }
        }
    }

    ///  {
    ///    責務: [palette_label: 現在のパレット名の表示文字を作る]
    ///    処理: [保存名があればその名前、無ければ「標準」を「パレット: 」の後ろに付ける]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [表示する1行]
    ///    エラー: [なし]
    /// }
    fn palette_label(&self) -> String {
        let current = self
            .palette_name
            .clone()
            .unwrap_or_else(|| "標準".to_owned());
        format!("パレット: {current}")
    }

    ///  {
    ///    責務: [resolution_label: 現在の画素数の表示文字を作る]
    ///    処理: [現在の解像度の幅と高さを「画素数: 幅 × 高さ」の形にする]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [表示する1行]
    ///    エラー: [なし]
    /// }
    fn resolution_label(&self) -> String {
        let resolution = self.session.resolution();
        format!("画素数: {} × {}", resolution.width(), resolution.height())
    }

    ///  {
    ///    責務: [undo_redo_buttons: 取り消し・やり直しのボタンを描く]
    ///    処理: [既存の上部バーのボタンと同じ処理で、押されたら履歴を動かし、失敗は画面下部に出す]
    ///    引数: [ui: 右側の設定パネルの描画先ツールグループ]
    ///    戻り値: [なし。作品の履歴と結果の文言を変えることがある]
    ///    エラー: [取り消し・やり直しの失敗は作品を変えず、messageに説明を入れる]
    /// }
    fn undo_redo_buttons(&mut self, ui: &mut egui::Ui) {
        ui.horizontal_wrapped(|ui| {
            let can_undo = self.session.can_undo();
            let undo_clicked = self.alt_button(ui, "undo_button", can_undo, "取り消し");
            if undo_clicked && let Err(error) = self.session.undo() {
                self.message = format!("取り消せません: {error}");
            }
            let can_redo = self.session.can_redo();
            let redo_clicked = self.alt_button(ui, "redo_button", can_redo, "やり直し");
            if redo_clicked && let Err(error) = self.session.redo() {
                self.message = format!("やり直せません: {error}");
            }
        });
    }

    ///  {
    ///    責務: [file_buttons: 作品ファイルとPNGの欄と操作を描く]
    ///    処理: [作品の保存先の欄と保存・読込、PNGの保存先の欄とPNG書き出しを、上から順に描く]
    ///    引数: [ui: 右側の設定パネルのファイルグループの描画先]
    ///    戻り値: [なし。操作の結果はmessageへ入る]
    ///    エラー: [なし（各操作の失敗はmessageへ入る）]
    /// }
    fn file_buttons(&mut self, ui: &mut egui::Ui) {
        ui.text_edit_singleline(&mut self.path);
        ui.horizontal_wrapped(|ui| {
            if self.alt_button(ui, "save_project_button", true, "保存") {
                self.save();
            }
            if self.alt_button(ui, "load_project_button", true, "読込") {
                self.load();
            }
        });
        ui.text_edit_singleline(&mut self.png_path);
        if self.alt_button(ui, "save_button", true, "PNG書き出し") {
            self.export_png();
        }
        // 作品の上限（合計画素数）の窓を開く。Alt の割当は付けない
        if ui.button("作品の上限").clicked() {
            self.open_canvas_limit_dialog();
        }
    }

    ///  {
    ///    責務: [open_canvas_limit_dialog: 作品の上限の窓を、今の上限を入れて開く]
    ///    処理: [
    ///      1: 入力欄には作品で今使っている上限（MiB）を入れる
    ///      2: 設定ファイルが読めなければ、その旨を窓の注意に入れる（ファイルは書き換えない）
    ///    ]
    ///    引数: [self: 現在の状態（作品の上限と設定ファイルの場所を使う）]
    ///    戻り値: [なし。canvas_limit を Some にする]
    ///    副作用: [設定ファイルを読む（書かない）]
    ///    エラー: [読めない時は窓の注意に理由を入れる（開くこと自体は失敗しない）]
    /// }
    fn open_canvas_limit_dialog(&mut self) {
        let current_mib = self.session.max_pixels() / PIXELS_PER_MIB;
        let notice = self
            .limits_file
            .as_deref()
            .and_then(|path| read_canvas_limits(path).err())
            .map(|error| format!("{error}（保存しても既存のファイルは変えず、理由を出します）"));
        self.canvas_limit = Some(CanvasLimitState::new(current_mib, notice));
    }

    ///  {
    ///    責務: [apply_canvas_limit_event: 作品の上限の窓が閉じた理由に応じて作品の上限を更新し、窓を閉じる]
    ///    処理: [保存に成功した時だけ開いている作品の上限を新しい値にし、結果を画面下部に出す。キャンセルは何もしない]
    ///    引数: [self: 現在の状態, event: 窓が閉じた理由]
    ///    戻り値: [なし。canvas_limit は None になる]
    ///    副作用: [作品の上限と画面下部の文を変える]
    ///    エラー: [なし（保存の失敗は窓の中で出しているため、ここでは閉じない）]
    /// }
    fn apply_canvas_limit_event(&mut self, event: LimitEvent) {
        if let LimitEvent::Saved(limits) = event {
            self.session.set_max_pixels(limits.max_pixels());
            self.message = canvas_limit_dialog::saved_message(limits);
        }
        self.canvas_limit = None;
    }

    ///  {
    ///    責務: [settings_group: 右側の設定パネルの1グループを、折りたたみ部品で描く]
    ///    処理: [
    ///      1: 見出しを開閉部品で描き、開いている時だけ中身を描く（開閉は open で強制する）
    ///      2: 見出しが押されたら開閉を反転し、閉じている時は要約を1行出す
    ///    ]
    ///    引数: [
    ///      ui: 描画先,
    ///      id: 固定ID（開閉部品の識別に使う）,
    ///      title: 見出しの表示名,
    ///      open: 今の開閉（真で開く）,
    ///      summary: 閉じている時に見出しの下へ出す要約（空なら出さない）,
    ///      body: 中身を描く関数（開いている時だけ呼ばれる）
    ///    ]
    ///    戻り値: [押した後の開閉（真で開く）]
    ///    エラー: [なし]
    /// }
    fn settings_group(
        &mut self,
        ui: &mut egui::Ui,
        id: &str,
        title: &str,
        open: bool,
        summary: &str,
        body: impl FnOnce(&mut Self, &mut egui::Ui),
    ) -> bool {
        let header = egui::CollapsingHeader::new(title)
            .id_salt(id)
            .open(Some(open))
            .show(ui, |ui| body(self, ui));
        let now_open = open != header.header_response.clicked();
        if !now_open && !summary.is_empty() {
            ui.label(summary);
        }
        now_open
    }

    ///  {
    ///    責務: [settings_groups: 右側の設定パネルの6グループを、Python版と同じ順と既定で並べる]
    ///    処理: [
    ///      1: 各グループの要約を現在の表示文字から作る
    ///      2: 描画ツール・色・レイヤー・表示・ファイル・細部の順に、中身の部品を入れて描く
    ///      3: 押された開閉を groups_open へ戻す（保存は呼び出し側が行う）
    ///    ]
    ///    引数: [self: 現在の状態, ui: 右側の設定パネルの描画先]
    ///    戻り値: [なし。開閉が変わったら groups_open が変わる]
    ///    エラー: [なし]
    /// }
    fn settings_groups(&mut self, ui: &mut egui::Ui) {
        let open = self.groups_open;
        let palette_label = self.palette_label();
        let resolution_label = self.resolution_label();
        let summary = |id: &str| group_summary(id, &palette_label, &resolution_label);
        self.groups_open.tools = self.settings_group(
            ui,
            "tools",
            "描画ツール",
            open.tools,
            &summary("tools"),
            |app, ui| app.undo_redo_buttons(ui),
        );
        self.groups_open.color = self.settings_group(
            ui,
            "color",
            "色",
            open.color,
            &summary("color"),
            |app, ui| {
                ui.horizontal_wrapped(|ui| app.palette_swatches(ui));
            },
        );
        self.groups_open.layer = self.settings_group(
            ui,
            "layer",
            "レイヤー",
            open.layer,
            &summary("layer"),
            |_app, _ui| {},
        );
        self.groups_open.view = self.settings_group(
            ui,
            "view",
            "表示",
            open.view,
            &summary("view"),
            |_app, _ui| {},
        );
        self.groups_open.file = self.settings_group(
            ui,
            "file",
            "ファイル・編集",
            open.file,
            &summary("file"),
            |app, ui| app.file_buttons(ui),
        );
        self.groups_open.detail = self.settings_group(
            ui,
            "detail",
            "細部・解像度",
            open.detail,
            &summary("detail"),
            |app, ui| app.resolution_bar(ui),
        );
    }

    ///  {
    ///    責務: [save_groups_open: 右側の設定グループの開閉を画面設定ファイルへ保存する]
    ///    処理: [保存先が決まっていれば save_ui_prefs で保存し、失敗は画面下部に出す（既存の設定ファイルは壊さない）]
    ///    引数: [self: 現在の状態（開閉と保存先を使う）]
    ///    戻り値: [なし。失敗はmessageへ入る]
    ///    エラー: [保存できない時は messageに説明を入れ、作品は変えない]
    /// }
    fn save_groups_open(&mut self) {
        let Some(path) = self.groups_file.as_deref() else {
            return;
        };
        if let Err(error) = ui_prefs::save_ui_prefs(path, &self.groups_open) {
            self.message = format!("表示の設定を保存できません: {error}");
        }
    }
}

impl eframe::App for GuiApp {
    ///  {
    ///    責務: [ui: 1フレームぶんの画面を描き、操作を受け付ける]
    ///    処理: [
    ///      1: Altの押下とアクセスキーの入力を先に処理する（印が出ている時だけ）
    ///      2: 上部に色とパレット、右側に設定グループ、中央にキャンバス、下部に結果を描く（開閉が変わったら画面設定ファイルへ保存する）
    ///      3: 印が出ている時は、対象の部品の上にアクセスキーの印を重ねる
    ///    ]
    ///    引数: [ui: 画面全体の描画先, _frame: ウィンドウ]
    ///    戻り値: [なし]
    /// }
    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {
        self.follow_resolution();
        let alt_visible = self.begin_alt_frame(ui.ctx());
        egui::Panel::top("toolbar").show(ui, |ui| {
            ui.horizontal(|ui| {
                ui.label("色");
                // 色の見本を押すか、Alt＋Kで任意の色を選ぶダイアログを開く
                let swatch = egui::Button::new("")
                    .fill(self.color)
                    .min_size(egui::vec2(40.0, 20.0));
                let color_response = ui.add(swatch).on_hover_text("任意の色を選ぶ");
                if color_response.clicked() || self.alt_hit("color_button") {
                    self.open_color_dialog();
                }
                self.alt_targets.push(("color_button", color_response.rect));
            });
            self.palette_bar(ui);
        });
        egui::Panel::bottom("status").show(ui, |ui| {
            ui.label(&self.message);
        });
        let groups_before = self.groups_open;
        egui::Panel::right("settings")
            .default_size(SETTINGS_PANEL_WIDTH)
            .resizable(false)
            .show(ui, |ui| {
                // 高さが足りない時も、スクロールで全グループへ届くようにする
                egui::ScrollArea::vertical().show(ui, |ui| self.settings_groups(ui));
            });
        if self.groups_open != groups_before {
            self.save_groups_open();
        }
        egui::CentralPanel::default().show(ui, |ui| {
            let resolution = self.session.resolution();
            let size = egui::vec2(
                resolution.width() as f32 * CELL_PIXELS,
                resolution.height() as f32 * CELL_PIXELS,
            );
            let (rect, response) = ui.allocate_exact_size(size, Sense::click_and_drag());
            let painter = ui.painter_at(rect);
            painter.rect_filled(rect, 0.0, Color32::from_gray(235));
            if let Ok(raster) = self.session.composite() {
                for y in 0..resolution.height() {
                    for x in 0..resolution.width() {
                        let Ok([r, g, b, a]) = raster.sample(x, y) else {
                            continue;
                        };
                        if a == 0 {
                            continue;
                        }
                        let cell = egui::Rect::from_min_size(
                            rect.min + egui::vec2(x as f32, y as f32) * CELL_PIXELS,
                            egui::vec2(CELL_PIXELS, CELL_PIXELS),
                        );
                        painter.rect_filled(cell, 0.0, Color32::from_rgba_unmultiplied(r, g, b, a));
                    }
                }
            }
            painter.rect_stroke(
                rect,
                0.0,
                Stroke::new(1.0, Color32::GRAY),
                egui::StrokeKind::Inside,
            );
            // 色のダイアログを開いている間は、キャンバスへの描画を止める（ダイアログは操作を奪う）
            let canvas_active = self.color_dialog.is_none();
            if let Some(pos) = response.interact_pointer_pos().filter(|_| canvas_active) {
                if response.dragged_by(egui::PointerButton::Primary) || response.clicked() {
                    self.apply_at(pos, rect.min, false);
                }
                if response.dragged_by(egui::PointerButton::Secondary) {
                    self.apply_at(pos, rect.min, true);
                }
            }
        });
        // 任意の色のダイアログは、閉じる理由が出た時だけ描画色へ反映して閉じる
        if let Some(state) = self.color_dialog.as_mut()
            && let Some(event) = color_dialog::show(ui.ctx(), state)
        {
            self.apply_color_dialog_event(event);
        }
        // 作品の上限の窓は、保存成功かキャンセルで閉じる理由が出た時だけ反映して閉じる
        if let Some(state) = self.canvas_limit.as_mut()
            && let Some(event) =
                canvas_limit_dialog::show(ui.ctx(), state, self.limits_file.as_deref())
        {
            self.apply_canvas_limit_event(event);
        }
        // 印はすべての部品を描いた後に重ねる（キャンバスは印の対象外）
        if alt_visible {
            self.draw_alt_hints(ui.ctx());
        }
    }
}

///  {
///    責務: [group_summary: 閉じた設定グループの見出しの下に出す要約を、Python版と同じ元の表示文字から作る]
///    処理: [グループIDで分岐する。色はパレット名、表示と細部は画素数の文字を使う。元の表示が無いグループは空にする]
///    引数: [
///      group_id: 固定ID（tools・color・layer・file・view・detail のどれか）,
///      palette_label: パレット名の表示文字,
///      resolution_label: 画素数の表示文字
///    ]
///    戻り値: [要約の1行（空なら出さない）]
///    エラー: [なし]
///    補足: [Python版の細部の要約の保持・破棄の文字は、Rust版にその設定が無いため含めない]
/// }
fn group_summary(group_id: &str, palette_label: &str, resolution_label: &str) -> String {
    match group_id {
        "color" => palette_label.to_owned(),
        "view" | "detail" => resolution_label.to_owned(),
        _ => String::new(),
    }
}

///  {
///    責務: [initial_groups_open: 起動時の右側の設定グループの開閉を、画面設定ファイルから決める]
///    処理: [保存先が決まっていれば load_ui_prefs で読み、決まらなければ既定の開閉にする（読めない時も既定）]
///    引数: [path: 画面設定ファイルの場所（決まらなければNone）]
///    戻り値: [起動時の開閉]
///    エラー: [なし（読めない・壊れている時は既定の開閉になり、ファイルは書き換えない）]
/// }
fn initial_groups_open(path: Option<&Path>) -> GroupsOpen {
    path.map_or_else(GroupsOpen::default, ui_prefs::load_ui_prefs)
}

///  {
///    責務: [main: ウィンドウを開いてGUIを動かす]
///    処理: [ネイティブのウィンドウを作り、GuiAppを実行する]
///    引数: []
///    戻り値: [終了コード]
/// }
fn main() -> eframe::Result {
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size(WINDOW_INNER_SIZE)
            .with_min_inner_size(WINDOW_MIN_INNER_SIZE),
        ..eframe::NativeOptions::default()
    };
    eframe::run_native(
        "Hyper Dot",
        options,
        Box::new(|_cc| Ok(Box::new(GuiApp::new()))),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    ///  {
    ///    責務: [rust_targets_are_in_table: Rust版の印の対象がすべて表の部品名であることを確かめる]
    ///    処理: [RUST_ALT_TARGETS の各名前が ALT_KEY_TABLE から引けることを確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [表にない名前があればテストが失敗する]
    /// }
    #[test]
    fn rust_targets_are_in_table() {
        for name in RUST_ALT_TARGETS {
            assert!(
                alt_keys::alt_key_for(name, ALT_KEY_TABLE).is_some(),
                "{name} は表にありません"
            );
        }
    }

    // Python版の窓の設定（src/dot_editor.py）。窓の初期と最低の大きさを比べるために読む。
    const PYTHON_APP: &str = include_str!("../../../../src/dot_editor.py");

    ///  {
    ///    責務: [python_window_sizes: Python版の geometry と minsize の数字を読み出す]
    ///    処理: [geometry("幅x高さ") と minsize(幅, 高さ) の行から数字を取り、窓の初期と最低の組にする]
    ///    引数: []
    ///    戻り値: [(初期の幅と高さ, 最低の幅と高さ) の組]
    ///    エラー: [行が見つからない・数字が読めない場合はパニックする（テストの失敗として扱う）]
    /// }
    fn python_window_sizes() -> ([f32; 2], [f32; 2]) {
        let geometry_line = PYTHON_APP
            .lines()
            .find(|line| line.contains(".geometry(\""))
            .expect("Python版の geometry の行");
        let geometry = geometry_line
            .split_once(".geometry(\"")
            .and_then(|(_, rest)| rest.split_once('"'))
            .map(|(size, _)| size)
            .expect("geometry の文字列");
        let (width, height) = geometry.split_once('x').expect("geometry の幅x高さ");
        let minsize_line = PYTHON_APP
            .lines()
            .find(|line| line.contains(".minsize("))
            .expect("Python版の minsize の行");
        let minsize = minsize_line
            .split_once(".minsize(")
            .and_then(|(_, rest)| rest.split_once(')'))
            .map(|(args, _)| args)
            .expect("minsize の引数");
        let (min_width, min_height) = minsize.split_once(',').expect("minsize の幅, 高さ");
        let parse = |text: &str| text.trim().parse::<f32>().expect("数字");
        (
            [parse(width), parse(height)],
            [parse(min_width), parse(min_height)],
        )
    }

    ///  {
    ///    責務: [window_sizes_match_python: 窓の初期と最低の大きさがPython版と同じかを確かめる]
    ///    処理: [WINDOW_INNER_SIZE と WINDOW_MIN_INNER_SIZE を python_window_sizes の値と比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [値が違えばテストが失敗する]
    /// }
    #[test]
    fn window_sizes_match_python() {
        let (initial, minimum) = python_window_sizes();
        assert_eq!(WINDOW_INNER_SIZE, initial);
        assert_eq!(WINDOW_MIN_INNER_SIZE, minimum);
    }

    ///  {
    ///    責務: [rust_targets_have_no_duplicate_keys: Rust版の印の対象の中でアクセスキーが重ならないことを確かめる]
    ///    処理: [表から対象の組だけを取り出し、重複の検査結果が空であることを確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [重複があればテストが失敗する]
    /// }
    #[test]
    fn rust_targets_have_no_duplicate_keys() {
        let entries: Vec<(&str, &str)> = ALT_KEY_TABLE
            .iter()
            .copied()
            .filter(|(name, _key)| RUST_ALT_TARGETS.contains(name))
            .collect();
        assert_eq!(entries.len(), RUST_ALT_TARGETS.len());
        assert!(alt_keys::find_duplicate_keys(&entries).is_empty());
    }

    ///  {
    ///    責務: [summary_follows_python_mapping: 要約の文言がグループIDと元の表示文字の対応どおりかを確かめる]
    ///    処理: [色は パレット名、表示と細部は 画素数、元の表示が無いグループは空、を確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [対応が違えばテストが失敗する]
    /// }
    #[test]
    fn summary_follows_python_mapping() {
        let palette = "パレット: 標準";
        let resolution = "画素数: 16 × 16";
        assert_eq!(group_summary("color", palette, resolution), palette);
        assert_eq!(group_summary("view", palette, resolution), resolution);
        assert_eq!(group_summary("detail", palette, resolution), resolution);
        for id in ["tools", "layer", "file"] {
            assert_eq!(group_summary(id, palette, resolution), "", "{id}");
        }
    }

    ///  {
    ///    責務: [initial_open_states_follow_saved_file: 起動時の開閉が画面設定ファイルの内容と既定に結びつくことを確かめる]
    ///    処理: [保存先が無い時と、保存した後の読込、壊れたファイルの時を順に確かめる。一時フォルダは最後に消す]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [結びつきが違えばテストが失敗する]
    /// }
    #[test]
    fn initial_open_states_follow_saved_file() {
        use std::fs;

        assert_eq!(initial_groups_open(None), GroupsOpen::default());
        let dir = std::env::temp_dir().join(format!(
            "hyper-dot-gui-prefs-{}-{}",
            std::process::id(),
            line!()
        ));
        fs::create_dir_all(&dir).expect("テスト用フォルダを作れる");
        let file = dir.join("ui_prefs.json");
        assert_eq!(initial_groups_open(Some(&file)), GroupsOpen::default());
        let saved = GroupsOpen {
            view: true,
            detail: false,
            ..GroupsOpen::default()
        };
        ui_prefs::save_ui_prefs(&file, &saved).expect("保存できる");
        assert_eq!(initial_groups_open(Some(&file)), saved);
        fs::write(&file, "{broken").expect("壊れた内容を書ける");
        assert_eq!(initial_groups_open(Some(&file)), GroupsOpen::default());
        assert_eq!(fs::read_to_string(&file).expect("読める"), "{broken");
        let _ = fs::remove_dir_all(&dir);
    }

    ///  {
    ///    責務: [test_app: ファイルを読まず、テスト用の既定の状態のGuiAppを作る]
    ///    処理: [既定の解像度の作品と空の状態を組み立てる（保存済みパレットや画面設定は読まない）]
    ///    引数: []
    ///    戻り値: [テスト用のGuiApp]
    ///    エラー: [既定の解像度が作れなければパニックする（テストの失敗）]
    /// }
    fn test_app() -> GuiApp {
        let resolution = Resolution::new(DEFAULT_SIZE, DEFAULT_SIZE).expect("既定の解像度は正");
        GuiApp {
            session: Session::new(resolution).expect("既定の作品は作れる"),
            color: Color32::from_rgb(20, 20, 20),
            path: "art.json".to_owned(),
            png_path: "art.png".to_owned(),
            message: String::new(),
            resize_width: resolution.width(),
            resize_height: resolution.height(),
            shown_resolution: resolution,
            palette: DEFAULT_PALETTE.to_vec(),
            palette_name: None,
            saved_palettes: Vec::new(),
            palette_file: None,
            palette_name_input: String::new(),
            palette_choice: 0,
            palette_confirm: PaletteConfirm::Nothing,
            color_dialog: None,
            canvas_limit: None,
            limits_file: None,
            groups_open: GroupsOpen::default(),
            groups_file: None,
            alt_fired: None,
            alt_targets: Vec::new(),
        }
    }

    ///  {
    ///    責務: [alt_context: 窓がフォーカスを持ち Altを押した状態の文脈に、押下の入力を入れて作る]
    ///    処理: [既定の文脈を作り、フォーカス・Alt・入力の列を設定する（描画はしない）]
    ///    引数: [keys: 押されたキーの列（Alt付きの押下として入れる）]
    ///    戻り値: [入力を持つ描画の文脈]
    ///    エラー: [なし]
    /// }
    fn alt_context(keys: &[egui::Key]) -> egui::Context {
        let events = keys
            .iter()
            .map(|key| egui::Event::Key {
                key: *key,
                physical_key: Some(*key),
                pressed: true,
                repeat: false,
                modifiers: egui::Modifiers::ALT,
            })
            .collect();
        let ctx = egui::Context::default();
        ctx.input_mut(|input| {
            input.focused = true;
            input.modifiers = egui::Modifiers::ALT;
            input.events = events;
        });
        ctx
    }

    ///  {
    ///    責務: [closed_group_key_is_not_consumed: 前のフレームに描かれなかった部品（閉じたグループの中）のAlt＋キーを消費しないことを確かめる]
    ///    処理: [色ボタンだけが描かれた状態で、Alt＋2（元に戻すの印）を押す。元に戻すは描かれていない部品なので、入力が残ることを確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [キーが消費されたり実行されたりすれば、テストが失敗する]
    /// }
    #[test]
    fn closed_group_key_is_not_consumed() {
        let mut app = test_app();
        app.alt_targets = vec![("color_button", egui::Rect::ZERO)];
        let ctx = alt_context(&[egui::Key::Num2]);
        assert!(app.begin_alt_frame(&ctx));
        assert_eq!(app.alt_fired, None);
        assert_eq!(ctx.input(|input| input.events.len()), 1);
    }

    ///  {
    ///    責務: [open_group_key_still_fires: 描かれた部品のAlt＋キーは従来どおり実行されることを確かめる]
    ///    処理: [色ボタンが描かれた状態で、Alt＋Kを押す。Kで実行され、入力は取り除かれることを確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [実行されなければ、テストが失敗する]
    /// }
    #[test]
    fn open_group_key_still_fires() {
        let mut app = test_app();
        app.alt_targets = vec![("color_button", egui::Rect::ZERO)];
        let ctx = alt_context(&[egui::Key::K]);
        assert!(app.begin_alt_frame(&ctx));
        assert_eq!(app.alt_fired, Some('k'));
        assert_eq!(ctx.input(|input| input.events.len()), 0);
    }

    ///  {
    ///    責務: [hidden_hints_do_not_consume: 印が出ていない時（確認段の表示中）はキーを消費しないことを確かめる]
    ///    処理: [確認段を出した状態で、描かれた部品のAlt＋Kを押す。印は出ず、入力が残ることを確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [キーが消費されれば、テストが失敗する]
    /// }
    #[test]
    fn hidden_hints_do_not_consume() {
        let mut app = test_app();
        app.alt_targets = vec![("color_button", egui::Rect::ZERO)];
        app.palette_confirm = PaletteConfirm::Delete("x".to_owned());
        let ctx = alt_context(&[egui::Key::K]);
        assert!(!app.begin_alt_frame(&ctx));
        assert_eq!(app.alt_fired, None);
        assert_eq!(ctx.input(|input| input.events.len()), 1);
    }
}
