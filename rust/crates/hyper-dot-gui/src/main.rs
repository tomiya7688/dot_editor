//! Rust版のデスクトップGUI。作品の編集はすべて `hyper-dot-core` の `LayeredCanvas` を通す。

#![forbid(unsafe_code)]
// ブラウザ版では起動引数の処理など、デスクトップ専用の部品が使われないため、未使用の警告を出さない
#![cfg_attr(target_arch = "wasm32", allow(dead_code))]

mod alt_keys;
mod app_alt;
mod app_dialogs;
mod app_discard;
mod app_files;
mod app_launch;
mod app_layer;
mod app_menu;
mod app_palette;
mod app_resolution;
mod app_settings;
mod app_tool;
mod canvas_limit_dialog;
mod color_dialog;
mod color_model;
mod default_palette;
mod file_store;
mod image_file;
mod launch_args;
mod menu_model;
mod session;
#[cfg(test)]
mod tests;
#[cfg(target_arch = "wasm32")]
mod web;

use std::path::PathBuf;

use alt_keys::ALT_KEY_TABLE;
use app_discard::DiscardAction;
use app_settings::initial_groups_open;
use canvas_limit_dialog::CanvasLimitState;
use color_dialog::ColorDialogState;
use default_palette::DEFAULT_PALETTE;
use eframe::egui::{self, Color32, Sense, Stroke};
use file_store::{DesktopStore, PaletteStore, WorkStore};
use hyper_dot_core::canvas_limits;
use hyper_dot_core::palette_store::{self, SavedPalette};
use hyper_dot_core::raster::Color;
use hyper_dot_core::resolution::Resolution;
use hyper_dot_core::ui_prefs::{self, GroupsOpen};
use menu_model::MenuState;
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
    "brush_button",
    "fill_button",
    "layer_visibility_button",
    "color_button",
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
///   tool: 左クリックの描画ツール（ブラシまたは塗りつぶし）,
///   path: 保存・読込に使うファイルパス,
///   png_path: PNG書き出しに使うファイルパス,
///   message: 画面下部に出す直近の結果または失敗の説明,
///   resize_width: 任意の大きさの幅の入力欄の値,
///   resize_height: 任意の大きさの高さの入力欄の値,
///   shown_resolution: 入力欄が映している解像度（変わったら入力欄を合わせ直す）,
///   palette: 現在のパレットの色（RGB）,
///   palette_name: 現在のパレットの保存名（Noneは標準パレット）,
///   saved_palettes: 設定フォルダから読んだ保存済みパレット,
///   works: 作品の読み書きの差し替え口（デスクトップは std::fs の実装）,
///   palettes: パレットの読み書きの差し替え口（デスクトップはCoreの保存関数の実装）,
///   palette_file: パレットの保存先（決められなければNone）,
///   palette_name_input: 保存時に入力するパレット名,
///   palette_choice: 選択中のパレット（0は標準、nは保存済みのn番目）,
///   palette_confirm: 上書きや削除の確認待ち,
///   discard_confirm: 未保存の変更を失う操作の確認待ち（無ければNone）,
///   image_path: 画像を読み込むファイルのパス,
///   layer_name_input: レイヤーの追加と改名に使う名前の入力欄の値,
///   color_dialog: 任意の色を選ぶダイアログの状態（開いている間だけSome。閉じるとNone）,
///   canvas_limit: 作品の上限の窓の状態（開いている間だけSome。閉じるとNone）,
///   limits_file: 上限の設定ファイル canvas_limits.json の場所（決められなければNone）,
///   groups_open: 右側の設定グループの開閉（画面の状態。変わったら画面設定ファイルへ保存する）,
///   groups_file: 画面設定ファイル（決められなければNone。保存はせず画面の状態だけ変える）,
///   alt_fired: 今のフレームでAlt＋文字により実行するアクセスキー（無ければNone）,
///   alt_targets: 描画中に積む、今のフレームで描いた部品の名前と画面上の矩形（次のフレームでAlt＋文字の対象にし、印もこの記録で描く）,
///   menu: メニューバーの開いている見出しと、Altの単独押し・F/Eの操作の状態,
///   launch: 起動引数つきの起動の状態（引数なしの起動ではNone）
///   ]
/// }
struct GuiApp {
    session: Session,
    color: Color32,
    tool: app_tool::Tool,
    path: String,
    png_path: String,
    message: String,
    resize_width: u32,
    resize_height: u32,
    shown_resolution: Resolution,
    palette: Vec<[u8; 3]>,
    palette_name: Option<String>,
    saved_palettes: Vec<SavedPalette>,
    works: Box<dyn WorkStore>,
    palettes: Box<dyn PaletteStore>,
    palette_file: Option<PathBuf>,
    palette_name_input: String,
    palette_choice: usize,
    palette_confirm: PaletteConfirm,
    discard_confirm: Option<DiscardAction>,
    image_path: String,
    layer_name_input: String,
    color_dialog: Option<ColorDialogState>,
    canvas_limit: Option<CanvasLimitState>,
    limits_file: Option<PathBuf>,
    groups_open: GroupsOpen,
    groups_file: Option<PathBuf>,
    alt_fired: Option<char>,
    alt_targets: Vec<(&'static str, egui::Rect)>,
    menu: MenuState,
    launch: Option<app_launch::LaunchState>,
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
            tool: app_tool::Tool::Brush,
            path: "art.json".to_owned(),
            png_path: "art.png".to_owned(),
            message: "準備できました".to_owned(),
            resize_width: resolution.width(),
            resize_height: resolution.height(),
            shown_resolution: resolution,
            palette: DEFAULT_PALETTE.to_vec(),
            palette_name: None,
            saved_palettes: Vec::new(),
            works: Box::new(DesktopStore),
            palettes: Box::new(DesktopStore),
            palette_file: palette_store::default_palette_path(),
            palette_name_input: String::new(),
            palette_choice: 0,
            palette_confirm: PaletteConfirm::Nothing,
            discard_confirm: None,
            image_path: "image.png".to_owned(),
            layer_name_input: String::new(),
            color_dialog: None,
            canvas_limit: None,
            limits_file: canvas_limits::default_canvas_limits_path(),
            groups_open: initial_groups_open(groups_file.as_deref()),
            groups_file,
            alt_fired: None,
            alt_targets: Vec::new(),
            menu: MenuState::default(),
            launch: None,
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
        if let Some(command) = self.menu_frame(ui.ctx()) {
            self.run_menu_command(command);
        }
        egui::Panel::top("menubar").show(ui, |ui| self.menu_bar(ui));
        egui::Panel::top("toolbar").show(ui, |ui| {
            ui.horizontal(|ui| {
                self.tool_buttons(ui);
                ui.separator();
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
                // 塗りつぶしはドラッグ中に連続で塗らず、クリックの1回だけ適用する
                let drag_paints = self.tool == app_tool::Tool::Brush
                    && response.dragged_by(egui::PointerButton::Primary);
                if drag_paints || response.clicked() {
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
        // 未保存の確認は、選択が出た時だけ反映して閉じる
        self.show_discard_dialog(ui.ctx());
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
        // 起動引数つきの起動の時だけ、閉じる操作と終了の命令を処理する
        self.launch_frame(ui.ctx());
    }
}

///  {
///    責務: [fail_start: 開始前の誤りを知らせて終了値2で終わる]
///    処理: [理由をstderrへ出し、結果ファイルの指定があれば error を書いて、プロセスを終了値2で終える]
///    引数: [message: 理由, result: 結果ファイルの場所（あれば）]
///    戻り値: [戻らない]
/// }
#[cfg(not(target_arch = "wasm32"))]
fn fail_start(message: &str, result: Option<&std::path::Path>) -> ! {
    eprintln!("{message}");
    if let Some(path) = result
        && let Err(error) =
            launch_args::write_result(path, &launch_args::LaunchStatus::Error(message.to_owned()))
    {
        eprintln!("結果ファイルを書けません: {error}");
    }
    std::process::exit(2)
}

///  {
///    責務: [main: ウィンドウを開いてGUIを動かす]
///    処理: [起動引数を読み、誤りは開始前に終了値2で終える。ネイティブのウィンドウを作り、GuiAppを実行する。起動引数つきの起動は、窓を閉じたあとに決まった終了値で終わる]
///    引数: []
///    戻り値: [終了コード]
/// }
#[cfg(not(target_arch = "wasm32"))]
fn main() -> eframe::Result {
    let argv: Vec<String> = std::env::args().skip(1).collect();
    let launch = match launch_args::parse_args(&argv) {
        Ok(launch) => launch,
        Err(error) => fail_start(&error.message, error.result.as_deref()),
    };
    let startup = launch.map(|args| match app_launch::launch_startup(&args) {
        Ok(session) => (session, args),
        Err(message) => fail_start(&message, args.result.as_deref()),
    });
    // 窓を閉じたあとの終了値。既定の3は、結果を決めずに終わった時（書き出さない扱い）
    let exit = std::rc::Rc::new(std::cell::Cell::new(3));
    let exit_for_app = std::rc::Rc::clone(&exit);
    let has_launch = startup.is_some();
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size(WINDOW_INNER_SIZE)
            .with_min_inner_size(WINDOW_MIN_INNER_SIZE),
        ..eframe::NativeOptions::default()
    };
    eframe::run_native(
        "Hyper Dot",
        options,
        Box::new(move |_cc| {
            Ok(Box::new(match startup {
                Some((session, args)) => GuiApp::with_launch(session, args, exit_for_app),
                None => GuiApp::new(),
            }))
        }),
    )?;
    if has_launch {
        std::process::exit(exit.get());
    }
    Ok(())
}

///  {
///    責務: [main: ブラウザ（wasm32）の入口。キャンバス要素へ画面を載せる]
///    処理: [web::start を呼ぶ。ブラウザでは起動引数も終了値も無い]
///    引数: []
///    戻り値: [なし]
/// }
#[cfg(target_arch = "wasm32")]
fn main() {
    web::start();
}
