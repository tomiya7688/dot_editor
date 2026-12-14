//! Rust版のデスクトップGUI。作品の編集はすべて `hyper-dot-core` の `LayeredCanvas` を通す。

#![forbid(unsafe_code)]

mod default_palette;
mod session;

use std::path::Path;

use default_palette::DEFAULT_PALETTE;
use eframe::egui::{self, Color32, Sense, Stroke};
use hyper_dot_core::raster::{Color, MAX_DIMENSION, MAX_PIXELS};
use hyper_dot_core::resolution::Resolution;
use session::Session;

const DEFAULT_SIZE: u32 = 16;
const CELL_PIXELS: f32 = 24.0;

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
///   shown_resolution: 入力欄が映している解像度（変わったら入力欄を合わせ直す）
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
}

impl GuiApp {
    ///  {
    ///    責務: [new: 既定の大きさの空の作品でGUIを作る]
    ///    処理: [既定の解像度で作品を作り、初期状態を設定する]
    ///    引数: []
    ///    戻り値: [GuiApp]
    /// }
    fn new() -> Self {
        let resolution = Resolution::new(DEFAULT_SIZE, DEFAULT_SIZE).expect("既定の解像度は正");
        let session = Session::new(resolution).expect("既定の作品は作れる");
        Self {
            session,
            color: Color32::from_rgb(20, 20, 20),
            path: "art.json".to_owned(),
            png_path: "art.png".to_owned(),
            message: "準備できました".to_owned(),
            resize_width: resolution.width(),
            resize_height: resolution.height(),
            shown_resolution: resolution,
        }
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
    ///    責務: [resolution_bar: 画素数の操作（増やす・減らす・任意の大きさ）の欄を描く]
    ///    処理: [現在の解像度と上限を表示し、ボタンと数値入力で操作を呼び、結果をmessageへ入れる]
    ///    引数: [ui: 上部パネルの描画先]
    ///    戻り値: [なし。操作の失敗は作品を変えず画面に出す]
    /// }
    fn resolution_bar(&mut self, ui: &mut egui::Ui) {
        ui.horizontal(|ui| {
            let before = self.session.resolution();
            ui.label(format!("画素数: {} × {}", before.width(), before.height()));
            if ui.button("増やす（2倍）").clicked() {
                let result = self.session.upscale();
                self.report_resize("増やす", before, result, "");
            }
            if ui.button("減らす（半分）").clicked() {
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
            if ui.button("この大きさにする").clicked() {
                let result = self.session.resize(self.resize_width, self.resize_height);
                self.report_resize("変更", before, result, "");
            }
            ui.separator();
            ui.label(format!("上限: 辺{MAX_DIMENSION}・総画素数{MAX_PIXELS}"));
        });
    }

    ///  {
    ///    責務: [palette_swatches: 既定パレットの色を並べ、押された色を描画色にする]
    ///    処理: [既定パレットの各色を見本ボタンとして描き、押されたらその色を self.color に設定する]
    ///    引数: [ui: 上部バーの描画先]
    ///    戻り値: [なし。描画色 self.color を変えることがある]
    /// }
    fn palette_swatches(&mut self, ui: &mut egui::Ui) {
        for [red, green, blue] in DEFAULT_PALETTE {
            let swatch = Color32::from_rgb(red, green, blue);
            let button = egui::Button::new("")
                .fill(swatch)
                .min_size(egui::vec2(18.0, 18.0));
            if ui.add(button).clicked() {
                self.color = swatch;
            }
        }
    }
}

impl eframe::App for GuiApp {
    ///  {
    ///    責務: [ui: 1フレームぶんの画面を描き、操作を受け付ける]
    ///    処理: [上部に操作、中央にキャンバス、下部に結果を描く]
    ///    引数: [ui: 画面全体の描画先, _frame: ウィンドウ]
    ///    戻り値: [なし]
    /// }
    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {
        self.follow_resolution();
        egui::Panel::top("toolbar").show(ui, |ui| {
            ui.horizontal(|ui| {
                let undo_clicked = ui
                    .add_enabled(self.session.can_undo(), egui::Button::new("取り消し"))
                    .clicked();
                if undo_clicked && let Err(error) = self.session.undo() {
                    self.message = format!("取り消せません: {error}");
                }
                let redo_clicked = ui
                    .add_enabled(self.session.can_redo(), egui::Button::new("やり直し"))
                    .clicked();
                if redo_clicked && let Err(error) = self.session.redo() {
                    self.message = format!("やり直せません: {error}");
                }
                ui.separator();
                ui.label("色");
                ui.color_edit_button_srgba(&mut self.color);
                self.palette_swatches(ui);
                ui.separator();
                ui.text_edit_singleline(&mut self.path);
                if ui.button("保存").clicked() {
                    self.save();
                }
                if ui.button("読込").clicked() {
                    self.load();
                }
                ui.separator();
                ui.text_edit_singleline(&mut self.png_path);
                if ui.button("PNG書き出し").clicked() {
                    self.export_png();
                }
            });
            self.resolution_bar(ui);
        });
        egui::Panel::bottom("status").show(ui, |ui| {
            ui.label(&self.message);
        });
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
            if let Some(pos) = response.interact_pointer_pos() {
                if response.dragged_by(egui::PointerButton::Primary) || response.clicked() {
                    self.apply_at(pos, rect.min, false);
                }
                if response.dragged_by(egui::PointerButton::Secondary) {
                    self.apply_at(pos, rect.min, true);
                }
            }
        });
    }
}

///  {
///    責務: [main: ウィンドウを開いてGUIを動かす]
///    処理: [ネイティブのウィンドウを作り、GuiAppを実行する]
///    引数: []
///    戻り値: [終了コード]
/// }
fn main() -> eframe::Result {
    let options = eframe::NativeOptions::default();
    eframe::run_native(
        "Hyper Dot",
        options,
        Box::new(|_cc| Ok(Box::new(GuiApp::new()))),
    )
}
