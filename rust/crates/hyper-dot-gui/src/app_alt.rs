//! Altのアクセスキーの印の表示条件・押下の判定・印付きボタン・印の描画。

use eframe::egui;

use crate::GuiApp;
use crate::PaletteConfirm;
use crate::RUST_ALT_TARGETS;
use crate::alt_keys::{self, ALT_KEY_TABLE};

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
    pub(super) fn begin_alt_frame(&mut self, ctx: &egui::Context) -> bool {
        let drawn_last = std::mem::take(&mut self.alt_targets);
        self.alt_fired = None;
        let (alt_down, focused) = ctx.input(|input| (input.modifiers.alt, input.focused));
        let popup_open = egui::Popup::is_any_open(ctx) || self.menu.open().is_some();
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
    pub(super) fn alt_hit(&self, name: &str) -> bool {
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
    pub(super) fn alt_button(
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
    pub(super) fn draw_alt_hints(&self, ctx: &egui::Context) {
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
}
