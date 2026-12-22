//! レイヤーの欄（一覧・選択・表示切替・追加・削除・改名・上下移動）の描画と操作。編集はすべて Session を通す。

use eframe::egui;
use hyper_dot_core::layered_canvas::MoveDirection;

use crate::GuiApp;

impl GuiApp {
    ///  {
    ///    責務: [layer_panel: レイヤーの欄を描き、押された操作を実行する]
    ///    処理: [
    ///      1: 上層を上にして、名前（選択中は強調）を並べる。表示のチェックは置かない（表示グループの役目）
    ///      2: 名前の入力欄、追加・改名・削除・上下移動のボタンを描く
    ///    ]
    ///    引数: [self: 現在の状態, ui: 右側の設定パネルのレイヤーグループの描画先]
    ///    戻り値: [なし。結果はmessageへ入る]
    ///    副作用: [作品・入力欄・選択・messageを変えることがある]
    ///    エラー: [操作の失敗は作品を変えずmessageに説明を入れる]
    /// }
    pub(super) fn layer_panel(&mut self, ui: &mut egui::Ui) {
        for (name, _) in self.session.layers().into_iter().rev() {
            let selected = self.session.active_layer() == name;
            if ui.selectable_label(selected, &name).clicked() {
                self.select_layer(&name);
            }
        }
        ui.horizontal(|ui| {
            ui.label("名前");
            ui.text_edit_singleline(&mut self.layer_name_input);
        });
        ui.horizontal_wrapped(|ui| {
            if ui.button("追加").clicked() {
                self.add_layer();
            }
            if ui.button("名称変更").clicked() {
                self.rename_layer();
            }
            if ui.button("削除").clicked() {
                self.remove_layer();
            }
            if ui.button("上へ移動").clicked() {
                self.move_layer(MoveDirection::Up);
            }
            if ui.button("下へ移動").clicked() {
                self.move_layer(MoveDirection::Down);
            }
        });
    }

    ///  {
    ///  {
    ///    責務: [view_panel: 表示グループに、レイヤーごとの表示チェックと名前の一覧、表示切替の印を描く]
    ///    処理: [
    ///      1: レイヤーグループと同じ並び（上層が上）で1レイヤー1行を描き、選択中の名前は強調する
    ///      2: チェックの切り替えは set_layer_visible、名前のクリックは select_layer を呼ぶ
    ///      3: 行の下に、選択中レイヤーの表示切替ボタン（Alt＋Y）を描く
    ///    ]
    ///    引数: [self: 現在の状態, ui: 右側の設定パネルの表示グループの描画先]
    ///    戻り値: [なし。結果はmessageへ入る]
    ///    副作用: [作品の表示状態・選択・messageを変えることがある]
    ///    エラー: [操作の失敗は作品を変えずmessageに説明を入れる]
    /// }
    pub(super) fn view_panel(&mut self, ui: &mut egui::Ui) {
        for (name, visible) in self.session.layers().into_iter().rev() {
            ui.horizontal(|ui| {
                let mut shown = visible;
                if ui.checkbox(&mut shown, "").on_hover_text("表示").changed() {
                    self.set_layer_visible(&name, shown);
                }
                let selected = self.session.active_layer() == name;
                if ui.selectable_label(selected, &name).clicked() {
                    self.select_layer(&name);
                }
            });
        }
        ui.horizontal_wrapped(|ui| {
            // Alt＋Yは1段の操作。他の操作はレイヤー (L) メニューの2段で届くため、ここでは印を付けない
            if self.alt_button(ui, "layer_visibility_button", true, "表示切替") {
                self.toggle_active_layer_visibility();
            }
        });
    }

    ///  {
    ///    責務: [add_layer: 名前の入力欄の名前でレイヤーを追加する（ボタンとメニューで共通）]
    ///    処理: [Sessionの追加を呼び、成功したら入力欄を空にする]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [なし。結果はmessageへ入る]
    ///    副作用: [作品・入力欄・messageを変える]
    ///    エラー: [空名・重複・上限超過は作品を変えずmessageに説明を入れる]
    /// }
    pub(super) fn add_layer(&mut self) {
        match self.session.add_layer(&self.layer_name_input) {
            Ok(()) => {
                self.layer_name_input.clear();
                self.message = format!("レイヤーを追加しました: {}", self.session.active_layer());
            }
            Err(error) => {
                self.message = format!("レイヤーを追加できません（名前欄を確認）: {error}");
            }
        }
    }

    ///  {
    ///    責務: [rename_layer: 選択中のレイヤーを名前の入力欄の名前に変える（ボタンとメニューで共通）]
    ///    処理: [Sessionの改名を呼び、変わったら入力欄を空にする]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [なし。結果はmessageへ入る]
    ///    副作用: [作品・入力欄・messageを変える]
    ///    エラー: [空名・重複は作品を変えずmessageに説明を入れる]
    /// }
    pub(super) fn rename_layer(&mut self) {
        match self.session.rename_layer(&self.layer_name_input) {
            Ok(true) => {
                self.layer_name_input.clear();
                self.message = format!("名称を変更しました: {}", self.session.active_layer());
            }
            Ok(false) => self.message = "名前は変わりません".to_owned(),
            Err(error) => {
                self.message = format!("名称を変更できません（名前欄を確認）: {error}");
            }
        }
    }

    ///  {
    ///    責務: [remove_layer: 選択中のレイヤーを削除する（ボタンとメニューで共通）]
    ///    処理: [Sessionの削除を呼び、結果をmessageへ入れる]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [なし]
    ///    副作用: [作品とmessageを変える]
    ///    エラー: [最後の1層は削除せずmessageに説明を入れる]
    /// }
    pub(super) fn remove_layer(&mut self) {
        let name = self.session.active_layer().to_owned();
        self.message = match self.session.remove_layer() {
            Ok(()) => format!("レイヤーを削除しました: {name}"),
            Err(error) => format!("レイヤーを削除できません: {error}"),
        };
    }

    ///  {
    ///    責務: [move_layer: 選択中のレイヤーを1段動かす（ボタンとメニューで共通）]
    ///    処理: [Sessionの移動を呼び、端や失敗はmessageで知らせる]
    ///    引数: [self: 現在の状態, direction: 上層側か下層側か]
    ///    戻り値: [なし]
    ///    副作用: [作品とmessageを変える]
    ///    エラー: [移動の失敗はmessageに説明を入れる]
    /// }
    pub(super) fn move_layer(&mut self, direction: MoveDirection) {
        self.message = match self.session.move_layer(direction) {
            Ok(true) => "レイヤーを移動しました".to_owned(),
            Ok(false) => "これ以上は移動できません".to_owned(),
            Err(error) => format!("レイヤーを移動できません: {error}"),
        };
    }

    ///  {
    ///    責務: [select_layer: 一覧で押されたレイヤーを編集対象にする]
    ///    処理: [Sessionの選択を呼び、結果をmessageへ入れる]
    ///    引数: [self: 現在の状態, name: 選択するレイヤー名]
    ///    戻り値: [なし]
    ///    副作用: [選択とmessageを変える]
    ///    エラー: [失敗はmessageに説明を入れる]
    /// }
    pub(super) fn select_layer(&mut self, name: &str) {
        self.message = match self.session.select_layer(name) {
            Ok(_) => format!("選択中のレイヤー: {name}"),
            Err(error) => format!("レイヤーを選択できません: {error}"),
        };
    }

    ///  {
    ///    責務: [set_layer_visible: 指定のレイヤーの表示状態を変える]
    ///    処理: [Sessionの表示切替を呼び、結果をmessageへ入れる]
    ///    引数: [self: 現在の状態, name: 対象のレイヤー名, visible: 新しい表示状態]
    ///    戻り値: [なし]
    ///    副作用: [作品とmessageを変える]
    ///    エラー: [失敗はmessageに説明を入れる]
    /// }
    pub(super) fn set_layer_visible(&mut self, name: &str, visible: bool) {
        let label = if visible { "表示" } else { "非表示" };
        self.message = match self.session.set_layer_visibility(name, visible) {
            Ok(_) => format!("{name}: {label}"),
            Err(error) => format!("表示を切り替えられません: {error}"),
        };
    }

    ///  {
    ///    責務: [toggle_active_layer_visibility: 選択中レイヤーの表示と非表示を反転する]
    ///    処理: [現在の表示状態を一覧から引き、反対の値で set_layer_visible を呼ぶ]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [なし]
    ///    副作用: [作品とmessageを変える]
    ///    エラー: [失敗はmessageに説明を入れる]
    /// }
    pub(super) fn toggle_active_layer_visibility(&mut self) {
        let name = self.session.active_layer().to_owned();
        let visible = self
            .session
            .layers()
            .iter()
            .any(|(layer, visible)| *layer == name && *visible);
        self.set_layer_visible(&name, !visible);
    }
}

#[cfg(test)]
mod tests {
    use eframe::egui;

    use crate::GuiApp;
    use crate::menu_model::MenuCommand;
    use crate::tests::test_app;

    ///  {
    ///    責務: [panel_frame: 指定のグループ（表示かレイヤー）だけを画面なしで1フレーム描き、描いた文字と位置を返す]
    ///    処理: [入力の列を渡して draw を描き、出力の図形から文字を集める]
    ///    引数: [ctx: 描画の文脈, app: 対象の状態, events: このフレームの入力, draw: 描く関数（view_panel か layer_panel）]
    ///    戻り値: [(文字, 文字の範囲) の列（描いた順）]
    ///    副作用: [入力に応じて app の作品・選択・messageが変わる]
    /// }
    fn panel_frame(
        ctx: &egui::Context,
        app: &mut GuiApp,
        events: Vec<egui::Event>,
        draw: fn(&mut GuiApp, &mut egui::Ui),
    ) -> Vec<(String, egui::Rect)> {
        let input = egui::RawInput {
            screen_rect: Some(egui::Rect::from_min_size(
                egui::Pos2::ZERO,
                egui::vec2(400.0, 300.0),
            )),
            events,
            ..Default::default()
        };
        let mut output = ctx.run_ui(input, |ui| draw(app, ui));
        output.textures_delta.clear();
        output
            .shapes
            .iter()
            .filter_map(|clipped| match &clipped.shape {
                egui::Shape::Text(text) => Some((
                    text.galley.text().to_owned(),
                    text.galley.rect.translate(text.pos.to_vec2()),
                )),
                _ => None,
            })
            .filter(|(text, _)| !text.is_empty())
            .collect()
    }

    ///  {
    ///    責務: [view_frame: 表示グループだけを画面なしで1フレーム描く]
    ///    処理: [panel_frame に view_panel を渡す]
    ///    引数: [ctx: 描画の文脈, app: 対象の状態, events: このフレームの入力]
    ///    戻り値: [(文字, 文字の範囲) の列（描いた順）]
    ///    副作用: [入力に応じて app が変わる]
    /// }
    fn view_frame(
        ctx: &egui::Context,
        app: &mut GuiApp,
        events: Vec<egui::Event>,
    ) -> Vec<(String, egui::Rect)> {
        panel_frame(ctx, app, events, GuiApp::view_panel)
    }

    ///  {
    ///    責務: [names_in_order: 描いた文字のうちレイヤー名だけを、上から下の順に返す]
    ///    処理: [文字の上端で並べ替え、names に含まれるものだけを残す]
    ///    引数: [texts: 描いた文字と範囲, names: レイヤー名の一覧]
    ///    戻り値: [上から並んだレイヤー名]
    ///    副作用: [なし]
    /// }
    fn names_in_order(mut texts: Vec<(String, egui::Rect)>, names: &[String]) -> Vec<String> {
        texts.sort_by(|left, right| left.1.top().total_cmp(&right.1.top()));
        texts
            .into_iter()
            .map(|(text, _)| text)
            .filter(|text| names.contains(text))
            .collect()
    }

    ///  {
    ///    責務: [click: 指定のグループの指定位置を左クリックする（移動・押下・解放を別フレームで送る）]
    ///    処理: [panel_frame を3回呼ぶ]
    ///    引数: [ctx: 描画の文脈, app: 対象の状態, pos: クリックする位置, draw: 描く関数]
    ///    戻り値: [なし]
    ///    副作用: [クリックに応じて app が変わる]
    /// }
    fn click(
        ctx: &egui::Context,
        app: &mut GuiApp,
        pos: egui::Pos2,
        draw: fn(&mut GuiApp, &mut egui::Ui),
    ) {
        panel_frame(ctx, app, vec![egui::Event::PointerMoved(pos)], draw);
        for pressed in [true, false] {
            let event = egui::Event::PointerButton {
                pos,
                button: egui::PointerButton::Primary,
                pressed,
                modifiers: egui::Modifiers::NONE,
            };
            panel_frame(ctx, app, vec![event], draw);
        }
    }

    ///  {
    ///    責務: [view_list_matches_layer_list: 表示グループの並びがレイヤーグループと同じで、上層が上になることを確かめる]
    ///    処理: [2層を足し、両グループの名前を上から並べて比べ、Coreの逆順とも比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn view_list_matches_layer_list() {
        let mut app = test_app();
        app.session.add_layer("b").expect("追加できる");
        app.session.add_layer("a").expect("追加できる");
        let ctx = egui::Context::default();
        let core: Vec<String> = app
            .session
            .layers()
            .into_iter()
            .rev()
            .map(|(name, _)| name)
            .collect();
        let view = names_in_order(
            panel_frame(&ctx, &mut app, Vec::new(), GuiApp::view_panel),
            &core,
        );
        let layer = names_in_order(
            panel_frame(&ctx, &mut app, Vec::new(), GuiApp::layer_panel),
            &core,
        );
        assert_eq!(view, core);
        assert_eq!(layer, view);
    }

    ///  {
    ///    責務: [layer_list_has_no_visibility_check: レイヤーグループの行の左端を押しても表示が変わらず、名前として選択されることを確かめる]
    ///    処理: [上の層を選んだ状態で背景の行の左端を押し、表示が真のままで選択が背景に移ることを確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn layer_list_has_no_visibility_check() {
        let mut app = test_app();
        app.session.add_layer("上").expect("追加できる");
        let ctx = egui::Context::default();
        let texts = panel_frame(&ctx, &mut app, Vec::new(), GuiApp::layer_panel);
        let name = texts
            .iter()
            .find(|(text, _)| text == "背景")
            .expect("背景の行がある")
            .1;
        // 表示チェックが無いので、行の左端も名前の押下として扱われる
        let check_width = ctx.global_style().spacing.icon_width;
        click(
            &ctx,
            &mut app,
            egui::pos2(check_width / 2.0, name.center().y),
            GuiApp::layer_panel,
        );
        assert!(app.session.layers()[0].1);
        assert_eq!(app.session.active_layer(), "背景");
    }

    ///  {
    ///    責務: [view_check_and_name_click: 表示グループのチェックが取り消しで戻り、名前のクリックが選択することを確かめる]
    ///    処理: [背景の行のチェックを押して非表示にし、取り消し・やり直しを確かめた後、名前を押して選択を確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn view_check_and_name_click() {
        let mut app = test_app();
        app.session.add_layer("上").expect("追加できる");
        let ctx = egui::Context::default();
        let texts = view_frame(&ctx, &mut app, Vec::new());
        let name = texts
            .iter()
            .find(|(text, _)| text == "背景")
            .expect("背景の行がある")
            .1;
        // チェックは行の左端にある
        let check_width = ctx.global_style().spacing.icon_width;
        let checkbox = egui::pos2(check_width / 2.0, name.center().y);
        click(&ctx, &mut app, checkbox, GuiApp::view_panel);
        assert!(!app.session.layers()[0].1);
        app.session.undo().expect("取り消せる");
        assert!(app.session.layers()[0].1);
        app.session.redo().expect("やり直せる");
        assert!(!app.session.layers()[0].1);
        assert_eq!(app.session.active_layer(), "上");
        click(&ctx, &mut app, name.center(), GuiApp::view_panel);
        assert_eq!(app.session.active_layer(), "背景");
    }

    ///  {
    ///    責務: [menu_and_toggle_drive_layer_operations: メニューの項目と表示切替が作品のレイヤーを操作することを確かめる]
    ///    処理: [追加・表示切替・改名・移動・削除を順に呼び、端や最後の1層では項目が使えないことも確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn menu_and_toggle_drive_layer_operations() {
        let mut app = test_app();
        assert!(!app.menu_command_enabled(MenuCommand::RemoveLayer));
        app.layer_name_input = "上".to_owned();
        app.run_menu_command(MenuCommand::AddLayer);
        assert_eq!(app.session.active_layer(), "上");
        assert!(app.layer_name_input.is_empty());
        assert!(!app.menu_command_enabled(MenuCommand::MoveLayerUp));
        app.toggle_active_layer_visibility();
        assert!(!app.session.layers()[1].1);
        app.layer_name_input = "線画".to_owned();
        app.run_menu_command(MenuCommand::RenameLayer);
        app.run_menu_command(MenuCommand::MoveLayerDown);
        assert_eq!(app.session.layers()[0].0, "線画");
        assert!(!app.menu_command_enabled(MenuCommand::MoveLayerDown));
        app.run_menu_command(MenuCommand::MoveLayerUp);
        assert_eq!(app.session.layers()[1].0, "線画");
        app.run_menu_command(MenuCommand::RemoveLayer);
        assert_eq!(app.session.layers().len(), 1);
    }
}
