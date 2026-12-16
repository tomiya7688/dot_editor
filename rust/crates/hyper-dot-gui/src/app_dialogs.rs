//! 任意の色のダイアログと作品の上限の窓を開き、閉じた理由を画面へ反映する。

use eframe::egui::Color32;
use hyper_dot_core::canvas_limits::{PIXELS_PER_MIB, read_canvas_limits};

use crate::GuiApp;
use crate::canvas_limit_dialog::{self, CanvasLimitState, LimitEvent};
use crate::color_dialog::{ColorDialogState, DialogEvent};

impl GuiApp {
    ///  {
    ///    責務: [open_color_dialog: 任意の色を選ぶダイアログを現在の描画色で開く]
    ///    処理: [現在の描画色のRGBを初期色にして、ダイアログの状態を作る（透明度は確定の時に元の値を保つ）]
    ///    引数: []
    ///    戻り値: [なし]
    ///    副作用: [color_dialog を Some にする]
    ///    エラー: [なし]
    /// }
    pub(super) fn open_color_dialog(&mut self) {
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
    pub(super) fn apply_color_dialog_event(&mut self, event: DialogEvent) {
        if let DialogEvent::Confirmed([red, green, blue]) = event {
            let [_, _, _, alpha] = self.color.to_srgba_unmultiplied();
            self.color = Color32::from_rgba_unmultiplied(red, green, blue, alpha);
        }
        self.color_dialog = None;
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
    pub(super) fn open_canvas_limit_dialog(&mut self) {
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
    pub(super) fn apply_canvas_limit_event(&mut self, event: LimitEvent) {
        if let LimitEvent::Saved(limits) = event {
            self.session.set_max_pixels(limits.max_pixels());
            self.message = canvas_limit_dialog::saved_message(limits);
        }
        self.canvas_limit = None;
    }
}
