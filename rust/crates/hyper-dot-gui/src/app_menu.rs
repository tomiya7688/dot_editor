//! メニューバー（ファイル・編集・レイヤー）の描画、メニューのキー操作（Altの単独押し・F/E/L・項目の文字・Esc）、項目から既存の処理を呼ぶ。

use eframe::egui;
use hyper_dot_core::layered_canvas::MoveDirection;

use crate::GuiApp;
use crate::PaletteConfirm;
use crate::alt_keys::draw_hint;
use crate::app_discard::DiscardAction;
use crate::menu_model::{self, MenuCommand, MenuTitle, Step, group_for};

///  {
///    責務: [POPUP_MIN_WIDTH: 開いたメニューの最低の幅（点）]
///    処理: [項目の文字と札が収まる幅にする]
///    フィールド: [なし（定数）]
///    副作用: [なし]
///    エラー: [なし]
/// }
const POPUP_MIN_WIDTH: f32 = 200.0;

///  {
///    責務: [letter_of: 押されたキーが英字1文字なら、その文字を返す]
///    処理: [キーの名前が1文字の英字なら大文字で返す（数字・矢印などはNone）]
///    引数: [key: 押されたキー]
///    戻り値: [英字1文字。英字でなければNone]
///    エラー: [なし]
/// }
fn letter_of(key: egui::Key) -> Option<char> {
    let name = key.name();
    let mut chars = name.chars();
    match (chars.next(), chars.next()) {
        (Some(c), None) if c.is_ascii_alphabetic() => Some(c.to_ascii_uppercase()),
        _ => None,
    }
}

impl GuiApp {
    ///  {
    ///    責務: [menu_frame: 1フレームぶんのメニューのキー操作を処理し、実行する項目を返す]
    ///    処理: [
    ///      1: Altの押下の変化を取り込み、確認段の表示中はメニューを閉じて何もしない
    ///      2: Alt＋F/E/L と、Altなしの文字・Escを処理し、使った文字の押下と文字入力を取り除く
    ///      3: 項目が選ばれたら、その処理を返す（実行は呼び出し側が行う）
    ///    ]
    ///    引数: [self: 現在の状態, ctx: 描画の文脈]
    ///    戻り値: [実行する項目の処理。無ければNone]
    ///    エラー: [なし]
    ///    副作用: [入力の押下と文字入力の列から、メニューが使った分を取り除く]
    /// }
    pub(super) fn menu_frame(&mut self, ctx: &egui::Context) -> Option<MenuCommand> {
        let dialog_open = self.color_dialog.is_some()
            || self.canvas_limit.is_some()
            || self.discard_confirm.is_some()
            || self.palette_confirm != PaletteConfirm::Nothing;
        let menu = &mut self.menu;
        ctx.input_mut(|input| {
            menu.set_alt(input.modifiers.alt);
            if dialog_open {
                menu.close();
                return None;
            }
            let mut command = None;
            let mut consumed: Vec<char> = Vec::new();
            input.events.retain(|event| {
                let egui::Event::Key {
                    key,
                    pressed: true,
                    repeat: false,
                    modifiers,
                    ..
                } = event
                else {
                    return true;
                };
                if matches!(key, egui::Key::AltLeft | egui::Key::AltRight) {
                    return true;
                }
                if modifiers.alt {
                    menu.mark_chord();
                    return match letter_of(*key) {
                        Some(letter) => !menu.alt_letter(letter),
                        None => true,
                    };
                }
                if modifiers.ctrl || modifiers.command {
                    menu.other_key();
                    return true;
                }
                if *key == egui::Key::Escape {
                    return !menu.escape();
                }
                let Some(letter) = letter_of(*key) else {
                    menu.other_key();
                    return true;
                };
                match menu.plain_letter(letter) {
                    Step::Ignored => true,
                    Step::Consumed => {
                        consumed.push(letter);
                        false
                    }
                    Step::Run(next) => {
                        consumed.push(letter);
                        command = Some(next);
                        false
                    }
                }
            });
            // 使った文字は、同じフレームの文字入力（パス欄など）へ渡さない
            if !consumed.is_empty() {
                input.events.retain(|event| {
                    !matches!(event, egui::Event::Text(text)
                        if consumed.iter().any(|letter| text.eq_ignore_ascii_case(&letter.to_string())))
                });
            }
            command
        })
    }

    ///  {
    ///    責務: [menu_command_enabled: 項目の処理が今の作品で使えるかを返す]
    ///    処理: [元に戻す・やり直すは履歴の有無、レイヤーの削除と移動は層数と選択位置で決め、追加・名称変更、新規作品・画像を読み込む・読込・保存・名前を付けて保存・PNG書き出しは常に使える]
    ///    引数: [self: 現在の状態, command: 項目の処理]
    ///    戻り値: [使えれば真]
    ///    エラー: [なし]
    /// }
    pub(super) fn menu_command_enabled(&self, command: MenuCommand) -> bool {
        match command {
            MenuCommand::Undo => self.session.can_undo(),
            MenuCommand::Redo => self.session.can_redo(),
            MenuCommand::RemoveLayer => self.session.layers().len() > 1,
            MenuCommand::MoveLayerUp => self
                .session
                .layers()
                .last()
                .is_some_and(|(name, _)| name != self.session.active_layer()),
            MenuCommand::MoveLayerDown => self
                .session
                .layers()
                .first()
                .is_some_and(|(name, _)| name != self.session.active_layer()),
            MenuCommand::NewProject
            | MenuCommand::ImportImage
            | MenuCommand::Load
            | MenuCommand::Save
            | MenuCommand::SaveAs
            | MenuCommand::ExportPng
            | MenuCommand::AddLayer
            | MenuCommand::RenameLayer => true,
            MenuCommand::ExportAndQuit => self.export_quit_label().is_some(),
        }
    }

    ///  {
    ///    責務: [run_menu_command: メニューの項目から、既存の処理を呼ぶ]
    ///    処理: [使えない項目は何もしない。使えれば新規作品（確認つき）・画像の読込・読込（確認つき）・保存・名前を付けて保存・PNG書き出し・取り消し・やり直し・レイヤー操作のメソッドを呼ぶ]
    ///    引数: [self: 現在の状態, command: 実行する項目の処理]
    ///    戻り値: [なし。結果はmessageへ入る（既存のメソッドと同じ）]
    ///    エラー: [なし（各処理の失敗はmessageへ入る）]
    /// }
    pub(super) fn run_menu_command(&mut self, command: MenuCommand) {
        if !self.menu_command_enabled(command) {
            return;
        }
        match command {
            MenuCommand::NewProject => self.request_discard(DiscardAction::NewProject),
            MenuCommand::ImportImage => self.import_image(),
            MenuCommand::Load => self.request_discard(DiscardAction::LoadProject),
            MenuCommand::Save | MenuCommand::SaveAs => {
                self.save();
            }
            MenuCommand::ExportPng => self.export_png(),
            MenuCommand::ExportAndQuit => self.export_and_quit(),
            MenuCommand::Undo => self.undo(),
            MenuCommand::Redo => self.redo(),
            MenuCommand::AddLayer => self.add_layer(),
            MenuCommand::RemoveLayer => self.remove_layer(),
            MenuCommand::MoveLayerUp => self.move_layer(MoveDirection::Up),
            MenuCommand::MoveLayerDown => self.move_layer(MoveDirection::Down),
            MenuCommand::RenameLayer => self.rename_layer(),
        }
    }

    ///  {
    ///    責務: [menu_bar: メニューバーの見出しと、開いている見出しの項目を描き、クリックを処理する]
    ///    処理: [
    ///      1: 見出しを描き、Altの操作中は文字の札を重ねる。クリックは開閉を切り替える
    ///      2: 開いている見出しの項目を、見出しの下に重ねて描く（項目の文字の札付き。使えない項目は押せない）
    ///      3: 項目が押されたら閉じて処理を実行する。見出しと項目の外を押したら閉じる
    ///    ]
    ///    引数: [self: 現在の状態, ui: 画面の最上部の描画先]
    ///    戻り値: [なし]
    ///    エラー: [なし]
    /// }
    pub(super) fn menu_bar(&mut self, ui: &mut egui::Ui) {
        let mut clicked: Option<MenuTitle> = None;
        let mut title_rects: Vec<(MenuTitle, egui::Rect)> = Vec::new();
        ui.horizontal(|ui| {
            for group in menu_model::MENU_GROUPS {
                let response = ui.button(group.label);
                if self.menu.shows_hints() {
                    draw_hint(ui.painter(), response.rect, group.key);
                }
                if response.clicked() {
                    clicked = Some(group.title);
                }
                title_rects.push((group.title, response.rect));
            }
        });
        if let Some(title) = clicked {
            self.menu.click_title(title);
        }
        let Some(title) = self.menu.open() else {
            return;
        };
        let Some(&(_, anchor)) = title_rects.iter().find(|(t, _)| *t == title) else {
            return;
        };
        let group = group_for(title);
        let mut picked: Option<MenuCommand> = None;
        let popup_id = ui.scope_id().with(("menu_popup", group.label));
        let popup = egui::Area::new(popup_id)
            .order(egui::Order::Foreground)
            .fixed_pos(anchor.left_bottom())
            .show(ui.ctx(), |ui| {
                egui::Frame::popup(ui.style()).show(ui, |ui| {
                    ui.set_min_width(POPUP_MIN_WIDTH);
                    for item in group.items {
                        let enabled = self.menu_command_enabled(item.command);
                        let response = ui.add_enabled(enabled, egui::Button::new(item.label));
                        draw_hint(ui.painter(), response.rect, item.key);
                        if response.clicked() {
                            picked = Some(item.command);
                        }
                    }
                    // --export つきの起動の時だけ、ファイル メニューの下へ「書き出して終了」を足す
                    if title == MenuTitle::File
                        && let Some(label) = self.export_quit_label()
                    {
                        let response = ui.add(egui::Button::new(label));
                        draw_hint(ui.painter(), response.rect, menu_model::EXPORT_QUIT_KEY);
                        if response.clicked() {
                            picked = Some(MenuCommand::ExportAndQuit);
                        }
                    }
                });
            });
        let popup_rect = popup.response.rect;
        if let Some(command) = picked {
            self.menu.close();
            self.run_menu_command(command);
            return;
        }
        // 見出しと項目の外を押したら閉じる（見出しの押下は開閉の処理に任せる）
        let pressed = ui.input(|input| {
            if input.pointer.any_pressed() {
                input.pointer.interact_pos()
            } else {
                None
            }
        });
        if let Some(pos) = pressed
            && !popup_rect.contains(pos)
            && !title_rects.iter().any(|(_, rect)| rect.contains(pos))
        {
            self.menu.close();
        }
    }
}
