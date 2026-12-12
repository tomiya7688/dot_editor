//! Rust版のデスクトップGUI。作品の編集はすべて `hyper-dot-core` の `LayeredCanvas` を通す。

#![forbid(unsafe_code)]

use eframe::egui::{self, Color32, Sense, Stroke};
use hyper_dot_core::layered_canvas::LayeredCanvas;
use hyper_dot_core::raster::Color;
use hyper_dot_core::resolution::Resolution;
use hyper_dot_core::resolution_field::DetailPolicy;

const DEFAULT_SIZE: u32 = 16;
const CELL_PIXELS: f32 = 24.0;

///  {
///    責務: [GuiApp: 作品と画面の状態を保持する]
///    フィールド: [
///   canvas: 編集中の作品（変更は必ずLayeredCanvasのメソッドを通す）,
///   color: 描画に使うRGBA色,
///   path: 保存・読込に使うファイルパス,
///   message: 画面下部に出す直近の結果または失敗の説明
///   ]
/// }
struct GuiApp {
    canvas: LayeredCanvas,
    color: Color32,
    path: String,
    message: String,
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
        let canvas = LayeredCanvas::new(resolution).expect("既定の作品は作れる");
        Self {
            canvas,
            color: Color32::from_rgb(20, 20, 20),
            path: "art.json".to_owned(),
            message: "準備できました".to_owned(),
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
        let result = self
            .canvas
            .to_json()
            .map_err(|error| error.to_string())
            .and_then(|text| std::fs::write(&self.path, text).map_err(|error| error.to_string()));
        self.message = match result {
            Ok(()) => format!("保存しました: {}", self.path),
            Err(error) => format!("保存できません: {error}"),
        };
    }

    ///  {
    ///    責務: [load: JSON v2の作品を読み込んで置き換える]
    ///    処理: [読み込みとJSON解釈が成功したときだけ作品を置き換える]
    ///    引数: []
    ///    戻り値: [なし。結果はmessageへ入る]
    /// }
    fn load(&mut self) {
        let result = std::fs::read_to_string(&self.path)
            .map_err(|error| error.to_string())
            .and_then(|text| LayeredCanvas::from_json(&text).map_err(|error| error.to_string()));
        match result {
            Ok(canvas) => {
                self.canvas = canvas;
                self.message = format!("読み込みました: {}", self.path);
            }
            Err(error) => self.message = format!("読み込めません: {error}"),
        }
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
        let resolution = self.canvas.resolution();
        if x < 0.0 || y < 0.0 || x >= resolution.width() as f32 || y >= resolution.height() as f32 {
            return;
        }
        let (x, y) = (x as u32, y as u32);
        let result = if erase {
            self.canvas.erase(x, y, DetailPolicy::Preserve)
        } else {
            self.canvas
                .paint(x, y, Self::rgba(self.color), DetailPolicy::Preserve)
        };
        if let Err(error) = result {
            self.message = format!("編集できません: {error}");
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
        egui::Panel::top("toolbar").show(ui, |ui| {
            ui.horizontal(|ui| {
                let undo_clicked = ui
                    .add_enabled(self.canvas.can_undo(), egui::Button::new("取り消し"))
                    .clicked();
                if undo_clicked && let Err(error) = self.canvas.undo() {
                    self.message = format!("取り消せません: {error}");
                }
                let redo_clicked = ui
                    .add_enabled(self.canvas.can_redo(), egui::Button::new("やり直し"))
                    .clicked();
                if redo_clicked && let Err(error) = self.canvas.redo() {
                    self.message = format!("やり直せません: {error}");
                }
                ui.separator();
                ui.label("色");
                ui.color_edit_button_srgba(&mut self.color);
                ui.separator();
                ui.text_edit_singleline(&mut self.path);
                if ui.button("保存").clicked() {
                    self.save();
                }
                if ui.button("読込").clicked() {
                    self.load();
                }
            });
        });
        egui::Panel::bottom("status").show(ui, |ui| {
            ui.label(&self.message);
        });
        egui::CentralPanel::default().show(ui, |ui| {
            let resolution = self.canvas.resolution();
            let size = egui::vec2(
                resolution.width() as f32 * CELL_PIXELS,
                resolution.height() as f32 * CELL_PIXELS,
            );
            let (rect, response) = ui.allocate_exact_size(size, Sense::click_and_drag());
            let painter = ui.painter_at(rect);
            painter.rect_filled(rect, 0.0, Color32::from_gray(235));
            if let Ok(raster) = self.canvas.composite() {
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
