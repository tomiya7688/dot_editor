//! 作品とPNGの保存・読込・書き出し、解像度の追従、画素数の操作の報告、ファイル欄の描画。

use std::path::Path;

use eframe::egui;
use hyper_dot_core::resolution::Resolution;

use crate::CELL_PIXELS;
use crate::GuiApp;
use crate::app_discard::DiscardAction;

impl GuiApp {
    ///  {
    ///    責務: [save: 作品をJSON v2としてファイルへ保存する]
    ///    処理: [作品をJSONへ変換し、ファイルへ書く。失敗は説明を画面へ出し、作品は変えない]
    ///    引数: []
    ///    戻り値: [保存できたら真。結果はmessageへ入る]
    /// }
    pub(super) fn save(&mut self) -> bool {
        let result = self
            .works
            .save_work(&mut self.session, Path::new(&self.path));
        let ok = result.is_ok();
        self.message = match result {
            Ok(()) => format!("保存しました: {}", self.shown_path()),
            Err(error) => format!("保存できません: {error}"),
        };
        ok
    }

    ///  {
    ///    責務: [import_image: 画像ファイル欄のパスの画像を、通常のレイヤーとして最上位へ追加する]
    ///    処理: [Sessionの画像取り込み（CLIと同じ復号器）を呼ぶ。失敗は説明を画面へ出し、作品は変えない]
    ///    引数: []
    ///    戻り値: [なし。結果はmessageへ入る]
    /// }
    pub(super) fn import_image(&mut self) {
        self.message = match self.session.import_image(Path::new(&self.image_path)) {
            Ok(()) => format!("画像を読み込みました: {}", self.image_path),
            Err(error) => format!("画像を読み込めません: {error}"),
        };
    }

    ///  {
    ///    責務: [export_png: 表示中の画像をPNGとしてファイルへ書き出す]
    ///    処理: [SessionのPNG書き出しを呼ぶ。失敗は説明を画面へ出し、作品は変えない]
    ///    引数: []
    ///    戻り値: [なし。結果はmessageへ入る]
    /// }
    pub(super) fn export_png(&mut self) {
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
    pub(super) fn load(&mut self) {
        match self.works.load_work(Path::new(&self.path)) {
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
    pub(super) fn follow_resolution(&mut self) {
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
    pub(super) fn report_resize(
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
    ///    責務: [apply_at: キャンバス上の画面座標へ描画・塗りつぶし・消去を適用する]
    ///    処理: [座標を画素へ変換し、範囲内なら対応する編集メソッドを呼ぶ。消去でなく塗りつぶしツールなら領域を塗る]
    ///    引数: [pos: 画面上の位置, origin: キャンバスの左上, erase: 消去なら真]
    ///    戻り値: [なし。失敗はmessageへ入る]
    /// }
    pub(super) fn apply_at(&mut self, pos: egui::Pos2, origin: egui::Pos2, erase: bool) {
        let x = ((pos.x - origin.x) / CELL_PIXELS).floor();
        let y = ((pos.y - origin.y) / CELL_PIXELS).floor();
        if x < 0.0 || y < 0.0 {
            return;
        }
        // 範囲外の上限は Session 側で何もせず成功として扱う
        let (x, y) = (x as u32, y as u32);
        let result = if erase {
            self.session.erase(x, y)
        } else if self.tool == crate::app_tool::Tool::Fill {
            self.session.fill(x, y, Self::rgba(self.color)).map(|_| ())
        } else {
            self.session.paint(x, y, Self::rgba(self.color))
        };
        if let Err(error) = result {
            self.message = format!("編集できません: {error}");
        }
    }

    ///  {
    ///    責務: [file_buttons: 作品ファイルとPNGの欄と操作を描く]
    ///    処理: [作品の保存先の欄と保存・読込（未保存なら確認つき）、画像の欄と画像の読込、PNGの保存先の欄とPNG書き出しを、上から順に描く]
    ///    引数: [ui: 右側の設定パネルのファイルグループの描画先]
    ///    戻り値: [なし。操作の結果はmessageへ入る]
    ///    エラー: [なし（各操作の失敗はmessageへ入る）]
    /// }
    pub(super) fn file_buttons(&mut self, ui: &mut egui::Ui) {
        ui.text_edit_singleline(&mut self.path);
        ui.horizontal_wrapped(|ui| {
            if self.alt_button(ui, "save_project_button", true, "保存") {
                self.save();
            }
            if self.alt_button(ui, "load_project_button", true, "読込") {
                self.request_discard(DiscardAction::LoadProject);
            }
        });
        ui.text_edit_singleline(&mut self.image_path);
        if ui.button("画像を読み込む").clicked() {
            self.import_image();
        }
        ui.text_edit_singleline(&mut self.png_path);
        if self.alt_button(ui, "save_button", true, "PNG書き出し") {
            self.export_png();
        }
        // 作品の上限（合計画素数）の窓を開く。Alt の割当は付けない
        if ui.button("作品の上限").clicked() {
            self.open_canvas_limit_dialog();
        }
    }
}
