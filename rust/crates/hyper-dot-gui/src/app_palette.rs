//! パレットの保存・読込・削除・選択と、パレット欄・色の見本の描画。

use eframe::egui::{self, Color32};
use hyper_dot_core::palette_store::{self, PaletteStoreError};

use crate::GuiApp;
use crate::PaletteConfirm;
use crate::default_palette::DEFAULT_PALETTE;

impl GuiApp {
    ///  {
    ///    責務: [reload_saved_palettes: 設定フォルダから保存済みパレットを読み直す]
    ///    処理: [保存先があれば読み、成功なら一覧を入れ替える。失敗なら一覧を空にして理由を返す（ファイルは変えない）]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [成功なら空、失敗なら説明の文字列]
    /// }
    pub(super) fn reload_saved_palettes(&mut self) -> Result<(), String> {
        let Some(path) = self.palette_file.clone() else {
            self.saved_palettes.clear();
            return Err("保存先のフォルダが分かりません".to_owned());
        };
        match self.palettes.load_palettes(&path) {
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
    pub(super) fn save_palette(&mut self, replace: bool) {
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
        match self.palettes.save_palette(&path, &name, &colors, replace) {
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
    pub(super) fn delete_saved_palette(&mut self, name: &str) {
        self.palette_confirm = PaletteConfirm::Nothing;
        let Some(path) = self.palette_file.clone() else {
            self.message = "パレットを削除できません: 保存先のフォルダが分かりません".to_owned();
            return;
        };
        match self.palettes.delete_palette(&path, name) {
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
    ///    責務: [palette_bar: パレットの保存・読込・削除の欄を描く]
    ///    処理: [
    ///      1: 現在のパレット名と保存済みの選択欄を出す
    ///      2: 保存・読込・削除のボタンを置き、削除と上書きは確認の段を出してから実行する
    ///    ]
    ///    引数: [ui: 上部パネルの描画先]
    ///    戻り値: [なし。操作の結果はmessageへ入る]
    /// }
    pub(super) fn palette_bar(&mut self, ui: &mut egui::Ui) {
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
    ///    責務: [palette_swatches: 現在のパレットの色を並べ、押された色を描画色にする]
    ///    処理: [現在のパレットの各色を見本ボタンとして描き、押されたらその色を self.color に設定する]
    ///    引数: [ui: 右側の設定パネルの色グループの描画先]
    ///    戻り値: [なし。描画色 self.color を変えることがある]
    /// }
    pub(super) fn palette_swatches(&mut self, ui: &mut egui::Ui) {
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
    pub(super) fn palette_label(&self) -> String {
        let current = self
            .palette_name
            .clone()
            .unwrap_or_else(|| "標準".to_owned());
        format!("パレット: {current}")
    }
}
