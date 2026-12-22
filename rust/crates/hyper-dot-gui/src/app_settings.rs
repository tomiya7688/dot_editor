//! 右側の設定グループの描画と開閉の保存、起動時の開閉の読込、閉じた時の要約の文字。

use std::path::Path;

use eframe::egui::{self, Color32};
use hyper_dot_core::ui_prefs::{self, GroupsOpen};

use crate::GuiApp;

impl GuiApp {
    ///  {
    ///    責務: [settings_group: 右側の設定パネルの1グループを、折りたたみ部品で描く]
    ///    処理: [
    ///      1: 見出しを開閉部品で描き、開いている時だけ中身を描く（開閉は open で強制する）
    ///      2: 見出しが押されたら開閉を反転し、閉じている時は要約を1行出す
    ///    ]
    ///    引数: [
    ///      ui: 描画先,
    ///      id: 固定ID（開閉部品の識別に使う）,
    ///      title: 見出しの表示名,
    ///      open: 今の開閉（真で開く）,
    ///      summary: 閉じている時に見出しの下へ出す要約（空なら出さない）,
    ///      body: 中身を描く関数（開いている時だけ呼ばれる）
    ///    ]
    ///    戻り値: [押した後の開閉（真で開く）]
    ///    エラー: [なし]
    /// }
    fn settings_group(
        &mut self,
        ui: &mut egui::Ui,
        id: &str,
        title: &str,
        open: bool,
        summary: &str,
        body: impl FnOnce(&mut Self, &mut egui::Ui),
    ) -> bool {
        let header = egui::CollapsingHeader::new(title)
            .id_salt(id)
            .open(Some(open))
            .show(ui, |ui| body(self, ui));
        let now_open = open != header.header_response.clicked();
        if !now_open && !summary.is_empty() {
            ui.label(summary);
        }
        now_open
    }

    ///  {
    ///    責務: [settings_groups: 右側の設定パネルの6グループを、Python版と同じ順と既定で並べる]
    ///    処理: [
    ///      1: 各グループの要約を現在の表示文字から作る
    ///      2: 描画ツール・色・レイヤー・表示・ファイル・細部の順に、中身の部品を入れて描く
    ///      3: 押された開閉を groups_open へ戻す（保存は呼び出し側が行う）
    ///    ]
    ///    引数: [self: 現在の状態, ui: 右側の設定パネルの描画先]
    ///    戻り値: [なし。開閉が変わったら groups_open が変わる]
    ///    エラー: [なし]
    /// }
    pub(super) fn settings_groups(&mut self, ui: &mut egui::Ui) {
        let open = self.groups_open;
        let color_label = current_color_label(self.color);
        let resolution_label = self.resolution_label();
        let summary = |id: &str| group_summary(id, &color_label, &resolution_label);
        self.groups_open.tools = self.settings_group(
            ui,
            "tools",
            "描画ツール",
            open.tools,
            &summary("tools"),
            |app, ui| app.undo_redo_buttons(ui),
        );
        self.groups_open.color = self.settings_group(
            ui,
            "color",
            "色",
            open.color,
            &summary("color"),
            |app, ui| {
                ui.horizontal_wrapped(|ui| app.palette_swatches(ui));
            },
        );
        self.groups_open.layer = self.settings_group(
            ui,
            "layer",
            "レイヤー",
            open.layer,
            &summary("layer"),
            |app, ui| app.layer_panel(ui),
        );
        self.groups_open.view = self.settings_group(
            ui,
            "view",
            "表示",
            open.view,
            &summary("view"),
            |app, ui| app.view_panel(ui),
        );
        self.groups_open.file = self.settings_group(
            ui,
            "file",
            "ファイル・編集",
            open.file,
            &summary("file"),
            |app, ui| app.file_buttons(ui),
        );
        self.groups_open.detail = self.settings_group(
            ui,
            "detail",
            "細部・解像度",
            open.detail,
            &summary("detail"),
            |app, ui| app.resolution_bar(ui),
        );
    }

    ///  {
    ///    責務: [save_groups_open: 右側の設定グループの開閉を画面設定ファイルへ保存する]
    ///    処理: [保存先が決まっていれば save_ui_prefs で保存し、失敗は画面下部に出す（既存の設定ファイルは壊さない）]
    ///    引数: [self: 現在の状態（開閉と保存先を使う）]
    ///    戻り値: [なし。失敗はmessageへ入る]
    ///    エラー: [保存できない時は messageに説明を入れ、作品は変えない]
    /// }
    pub(super) fn save_groups_open(&mut self) {
        let Some(path) = self.groups_file.as_deref() else {
            return;
        };
        if let Err(error) = ui_prefs::save_ui_prefs(path, &self.groups_open) {
            self.message = format!("表示の設定を保存できません: {error}");
        }
    }
}

///  {
///    責務: [group_summary: 閉じた設定グループの見出しの下に出す要約を、Python版と同じ元の表示文字から作る]
///    処理: [グループIDで分岐する。色は現在の色の文字、表示と細部は画素数の文字を使う。元の表示が無いグループは空にする]
///    引数: [
///      group_id: 固定ID（tools・color・layer・file・view・detail のどれか）,
///      color_label: 現在の色の表示文字（「現在: #rrggbb」）,
///      resolution_label: 画素数の表示文字
///    ]
///    戻り値: [要約の1行（空なら出さない）]
///    エラー: [なし]
///    補足: [Python版の細部の要約の保持・破棄の文字は、Rust版にその設定が無いため含めない]
/// }
pub(super) fn group_summary(group_id: &str, color_label: &str, resolution_label: &str) -> String {
    match group_id {
        "color" => color_label.to_owned(),
        "view" | "detail" => resolution_label.to_owned(),
        _ => String::new(),
    }
}

///  {
///    責務: [current_color_label: 現在の描画色を、Python版と同じ「現在: #rrggbb」の表示文字にする]
///    処理: [赤・緑・青の各値を2桁の小文字の16進にして、「現在: #」の後ろに続ける]
///    引数: [color: 現在の描画色]
///    戻り値: [「現在: #rrggbb」の1行（16進は小文字）]
///    エラー: [なし]
/// }
pub(super) fn current_color_label(color: Color32) -> String {
    format!("現在: #{:02x}{:02x}{:02x}", color.r(), color.g(), color.b())
}

///  {
///    責務: [initial_groups_open: 起動時の右側の設定グループの開閉を、画面設定ファイルから決める]
///    処理: [保存先が決まっていれば load_ui_prefs で読み、決まらなければ既定の開閉にする（読めない時も既定）]
///    引数: [path: 画面設定ファイルの場所（決まらなければNone）]
///    戻り値: [起動時の開閉]
///    エラー: [なし（読めない・壊れている時は既定の開閉になり、ファイルは書き換えない）]
/// }
pub(super) fn initial_groups_open(path: Option<&Path>) -> GroupsOpen {
    path.map_or_else(GroupsOpen::default, ui_prefs::load_ui_prefs)
}
