//! 左クリックの描画ツール（ブラシ・塗りつぶし）の選択と、その切り替えボタン。

use eframe::egui;

use crate::GuiApp;

///  {
///    責務: [Tool: 左クリックで使う描画ツールを表す]
///    フィールド: [
///   Brush: 1画素ずつ描く（ドラッグで連続して描ける）,
///   Fill: 同色でつながった領域をクリックの1回で塗りつぶす
///   ]
///    副作用: [なし]
///    エラー: [なし]
/// }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum Tool {
    Brush,
    Fill,
}

impl GuiApp {
    ///  {
    ///    責務: [tool_buttons: ブラシと塗りつぶしの切り替えボタンを描く]
    ///    処理: [選択中のツールを強調した2つのボタンを描き、押された方（またはAlt＋B／Alt＋I）へツールを切り替える]
    ///    引数: [self: 現在の状態, ui: 描画先]
    ///    戻り値: [なし。切り替えるとmessageへ現在のツールを入れる]
    ///    エラー: [なし]
    ///    副作用: [toolとmessageを変える]
    /// }
    pub(super) fn tool_buttons(&mut self, ui: &mut egui::Ui) {
        for (tool, name, label) in [
            (Tool::Brush, "brush_button", "ブラシ"),
            (Tool::Fill, "fill_button", "塗りつぶし"),
        ] {
            let response = ui.add(egui::Button::new(label).selected(self.tool == tool));
            self.alt_targets.push((name, response.rect));
            if response.clicked() || self.alt_hit(name) {
                self.tool = tool;
                self.message = format!("ツール: {label}");
            }
        }
    }
}
