//! 画素数の欄と取り消し・やり直しの描画、画面に出す文字（パスと画素数）。

use eframe::egui;
use hyper_dot_core::raster::{MAX_DIMENSION, MAX_PIXELS};

use crate::GuiApp;

impl GuiApp {
    ///  {
    ///    責務: [shown_path: 画面に出す現在のファイルパスの文字列を作る]
    ///    処理: [Sessionが持つパスを表示用の文字列へ変換する。無ければ空文字]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [表示用の文字列]
    /// }
    pub(super) fn shown_path(&self) -> String {
        self.session
            .path()
            .map_or_else(String::new, |path| path.display().to_string())
    }

    ///  {
    ///    責務: [resolution_bar: 画素数の操作（増やす・減らす・任意の大きさ）の欄を描く]
    ///    処理: [現在の解像度と上限を表示し、ボタンと数値入力で操作を呼び、結果をmessageへ入れる。右側パネルの幅に合わせて折り返す]
    ///    引数: [ui: 右側の設定パネルの細部・解像度グループの描画先]
    ///    戻り値: [なし。操作の失敗は作品を変えず画面に出す]
    /// }
    pub(super) fn resolution_bar(&mut self, ui: &mut egui::Ui) {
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
    ///    責務: [resolution_label: 現在の画素数の表示文字を作る]
    ///    処理: [現在の解像度の幅と高さを「画素数: 幅 × 高さ」の形にする]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [表示する1行]
    ///    エラー: [なし]
    /// }
    pub(super) fn resolution_label(&self) -> String {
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
    pub(super) fn undo_redo_buttons(&mut self, ui: &mut egui::Ui) {
        ui.horizontal_wrapped(|ui| {
            let can_undo = self.session.can_undo();
            let undo_clicked = self.alt_button(ui, "undo_button", can_undo, "取り消し");
            if undo_clicked {
                self.undo();
            }
            let can_redo = self.session.can_redo();
            let redo_clicked = self.alt_button(ui, "redo_button", can_redo, "やり直し");
            if redo_clicked {
                self.redo();
            }
        });
    }

    ///  {
    ///    責務: [undo: 直前の編集を取り消す（ボタンとメニューで共通の処理）]
    ///    処理: [作品の取り消しを呼び、失敗は説明を画面下部に出す（作品は変えない）]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [なし。結果はmessageへ入る]
    ///    エラー: [取り消しの失敗はmessageに説明を入れ、作品は変えない]
    /// }
    pub(super) fn undo(&mut self) {
        if let Err(error) = self.session.undo() {
            self.message = format!("取り消せません: {error}");
        }
    }

    ///  {
    ///    責務: [redo: 取り消した編集をやり直す（ボタンとメニューで共通の処理）]
    ///    処理: [作品のやり直しを呼び、失敗は説明を画面下部に出す（作品は変えない）]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [なし。結果はmessageへ入る]
    ///    エラー: [やり直しの失敗はmessageに説明を入れ、作品は変えない]
    /// }
    pub(super) fn redo(&mut self) {
        if let Err(error) = self.session.redo() {
            self.message = format!("やり直せません: {error}");
        }
    }
}
