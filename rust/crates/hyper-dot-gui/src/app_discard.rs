//! 未保存の変更を失う操作（新規作品など）の前の確認。保存・破棄・キャンセルの3択で、既定はキャンセル（Python版の confirm_discard と同じ）。

use std::path::{Path, PathBuf};

use eframe::egui;

use crate::GuiApp;
use crate::app_launch::approve_close;

///  {
///    責務: [DiscardAction: 確認のあとに行う、未保存の変更を失う操作を表す]
///    フィールド: [NewProject: 新規作品（今は作品のリセットも同じ仕組みで足せる）, CloseWindow: 起動引数つきの起動で、書き出さずに窓を閉じる, LoadProject: 作品ファイルの読込, QuitApp: 起動引数なしの起動で、窓を閉じる]
///    副作用: [なし]
///    エラー: [なし]
/// }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DiscardAction {
    NewProject,
    CloseWindow,
    LoadProject,
    QuitApp,
}

///  {
///    責務: [DiscardChoice: 確認の窓での利用者の選択を表す]
///    フィールド: [Save: 保存してから続ける, Discard: 変更を捨てて続ける, Cancel: 続けない]
///    副作用: [なし]
///    エラー: [なし]
/// }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DiscardChoice {
    Save,
    Discard,
    Cancel,
}

///  {
///    責務: [needs_confirm: 確認が必要かを返す]
///    処理: [未保存の変更があるときだけ必要とする]
///    引数: [dirty: 未保存の変更があるか]
///    戻り値: [確認が必要なら真]
/// }
pub fn needs_confirm(dirty: bool) -> bool {
    dirty
}

///  {
///    責務: [discard_allowed: 選択から、操作を続けてよいかを決める]
///    処理: [保存は保存できた時だけ続ける。破棄は続ける。キャンセルは続けない]
///    引数: [choice: 利用者の選択, saved_ok: 保存を試みた結果（保存しない選択では無視する）]
///    戻り値: [続けてよければ真]
/// }
pub fn discard_allowed(choice: DiscardChoice, saved_ok: bool) -> bool {
    match choice {
        DiscardChoice::Save => saved_ok,
        DiscardChoice::Discard => true,
        DiscardChoice::Cancel => false,
    }
}

///  {
///    責務: [discard_question: 確認の窓の文言を決める]
///    処理: [窓を閉じる確認は「保存せずに閉じますか」にする（書き出して終了の起動で、保存先を持たないため）。新規作品の確認は従来の文言、読込と通常起動の終了の確認は同じ形の文言にする]
///    引数: [action: 確認の対象]
///    戻り値: [文言]
/// }
pub fn discard_question(action: DiscardAction) -> String {
    match action {
        DiscardAction::NewProject => {
            "保存されていない変更があります。新規作品の前に保存しますか？".to_owned()
        }
        DiscardAction::CloseWindow => "保存せずに閉じますか".to_owned(),
        DiscardAction::LoadProject => {
            "保存されていない変更があります。読込の前に保存しますか？".to_owned()
        }
        DiscardAction::QuitApp => {
            "保存されていない変更があります。閉じる前に保存しますか？".to_owned()
        }
    }
}

///  {
///    責務: [discard_buttons: 確認の窓のボタンの表示名と選択を決める]
///    処理: [新規作品・読込・通常起動の終了は保存・破棄・キャンセルの3択。起動引数つきの起動の窓を閉じる確認は、はい（閉じる＝破棄して続ける）といいえ（閉じない＝キャンセル）の2択]
///    引数: [action: 確認の対象]
///    戻り値: [表示名と選択の並び。最後の項目が「続けない」の選択で、Escと初期の選択もこれ]
/// }
pub fn discard_buttons(action: DiscardAction) -> &'static [(&'static str, DiscardChoice)] {
    match action {
        DiscardAction::NewProject | DiscardAction::LoadProject | DiscardAction::QuitApp => &[
            ("保存", DiscardChoice::Save),
            ("破棄", DiscardChoice::Discard),
            ("キャンセル", DiscardChoice::Cancel),
        ],
        DiscardAction::CloseWindow => &[
            ("はい", DiscardChoice::Discard),
            ("いいえ", DiscardChoice::Cancel),
        ],
    }
}

impl GuiApp {
    ///  {
    ///    責務: [request_discard: 未保存の変更を失う操作を、必要なら確認のうえで行う]
    ///    処理: [未保存でなければすぐ実行し、未保存なら確認待ちにする]
    ///    引数: [action: 行う操作]
    ///    戻り値: [なし。確認待ちなら discard_confirm が Some になる]
    /// }
    pub(super) fn request_discard(&mut self, action: DiscardAction) {
        if needs_confirm(self.session.is_dirty()) {
            self.discard_confirm = Some(action);
        } else {
            self.run_discard_action(action);
        }
    }

    ///  {
    ///    責務: [apply_discard_choice: 確認の窓の選択を反映し、続けてよければ操作を行う]
    ///    処理: [確認待ちを閉じ、保存を選んだ時は保存し（読込の時は save_before_load）、続けてよければ操作を行う。保存に失敗（読込元と同じ保存先の拒否を含む）したら、作品はそのままで確認待ちに戻る]
    ///    引数: [choice: 利用者の選択]
    ///    戻り値: [なし。結果は message へ入る]
    /// }
    pub(super) fn apply_discard_choice(&mut self, choice: DiscardChoice) {
        let Some(action) = self.discard_confirm.take() else {
            return;
        };
        let saved_ok = choice == DiscardChoice::Save
            && match action {
                DiscardAction::LoadProject => self.save_before_load(),
                DiscardAction::NewProject | DiscardAction::CloseWindow | DiscardAction::QuitApp => {
                    self.save()
                }
            };
        if choice == DiscardChoice::Save && !saved_ok {
            self.discard_confirm = Some(action);
            return;
        }
        if discard_allowed(choice, saved_ok) {
            self.run_discard_action(action);
        }
    }

    ///  {
    ///    責務: [save_before_load: 読込の前の保存を、読込元を上書きしない保存先へ行う]
    ///    処理: [作品の現在の保存先（無ければ欄のパス）へ保存する。それが欄の読込元と同じ時は保存せず、理由を伝える]
    ///    引数: []
    ///    戻り値: [保存できたら真。失敗と保存しなかった時は偽で、理由はmessageへ入る]
    /// }
    fn save_before_load(&mut self) -> bool {
        let target = PathBuf::from(&self.path);
        let destination = self
            .session
            .path()
            .map_or_else(|| target.clone(), Path::to_path_buf);
        if same_file(&destination, &target) {
            self.message = "保存できません: 保存先が読込元と同じです。「キャンセル」して欄を別の名前にし、「保存」してから読み込んでください".to_owned();
            return false;
        }
        match self.works.save_work(&mut self.session, &destination) {
            Ok(()) => true,
            Err(error) => {
                self.message = format!("保存できません: {error}");
                false
            }
        }
    }

    ///  {
    ///    責務: [run_discard_action: 確認を済ませた操作を行う]
    ///    処理: [新規作品なら、同じ解像度・上限の空の作品に置き換え、保存先を外して保存済みの基準にする。読込なら欄のパスを読み込む。通常起動の終了は、描画の文脈が要るためここでは何もしない（finish_dialog_choice が閉じる）]
    ///    引数: [action: 行う操作]
    ///    戻り値: [なし。結果は message へ入る]
    /// }
    fn run_discard_action(&mut self, action: DiscardAction) {
        match action {
            DiscardAction::NewProject => match self.session.blank_like() {
                Ok(session) => {
                    self.session = session;
                    self.message = "新しい作品を作りました".to_owned();
                }
                Err(error) => self.message = format!("新規作品を作れません: {error}"),
            },
            DiscardAction::CloseWindow => self.close_without_export(),
            DiscardAction::LoadProject => self.load(),
            DiscardAction::QuitApp => {}
        }
    }

    ///  {
    ///    責務: [show_discard_dialog: 保存確認の窓を描き、選択を反映する]
    ///    処理: [確認待ちの間だけ窓を出す。キャンセルのボタンを初期の選択にし、Escもキャンセル]
    ///    引数: [ctx: 描画の文脈]
    ///    戻り値: [なし]
    /// }
    pub(super) fn show_discard_dialog(&mut self, ctx: &egui::Context) {
        let Some(action) = self.discard_confirm else {
            return;
        };
        let mut choice = None;
        egui::Window::new("未保存の変更")
            .collapsible(false)
            .resizable(false)
            .show(ctx, |ui| {
                ui.label(discard_question(action));
                if action != DiscardAction::CloseWindow {
                    ui.label("「破棄」を選ぶと、変更を捨てて続けます。");
                }
                ui.horizontal(|ui| {
                    for (label, value) in discard_buttons(action) {
                        let response = ui.button(*label);
                        if *value == DiscardChoice::Cancel {
                            response.request_focus();
                        }
                        if response.clicked() {
                            choice = Some(*value);
                        }
                    }
                });
            });
        if choice.is_none() && ctx.input(|input| input.key_pressed(egui::Key::Escape)) {
            choice = Some(DiscardChoice::Cancel);
        }
        if let Some(choice) = choice {
            self.finish_dialog_choice(ctx, action, choice);
        }
    }

    ///  {
    ///    責務: [finish_dialog_choice: 確認の窓の選択を反映し、通常起動の終了なら窓を閉じる]
    ///    処理: [選択を反映する。終了の確認で、キャンセルでなく確認待ちが残っていなければ（保存の失敗でなければ）、閉じる許可を記録して閉じる命令を出す]
    ///    引数: [ctx: 描画の文脈, action: 確認の対象, choice: 利用者の選択]
    ///    戻り値: [なし]
    /// }
    pub(super) fn finish_dialog_choice(
        &mut self,
        ctx: &egui::Context,
        action: DiscardAction,
        choice: DiscardChoice,
    ) {
        self.apply_discard_choice(choice);
        if action == DiscardAction::QuitApp
            && choice != DiscardChoice::Cancel
            && self.discard_confirm.is_none()
        {
            approve_close(ctx);
            ctx.send_viewport_cmd(egui::ViewportCommand::Close);
        }
    }
}

///  {
///    責務: [same_file: 2つのパスが同じファイルを指すかを返す]
///    処理: [表記が同じなら真。違う時は、両方の実体を解決できて一致すれば真]
///    引数: [a: 1つ目のパス, b: 2つ目のパス]
///    戻り値: [同じファイルなら真]
/// }
fn same_file(a: &Path, b: &Path) -> bool {
    a == b
        || matches!(
            (std::fs::canonicalize(a), std::fs::canonicalize(b)),
            (Ok(a), Ok(b)) if a == b
        )
}

#[cfg(test)]
mod tests {
    use super::*;

    ///  {
    ///    責務: [close_confirm_is_yes_no: 窓を閉じる確認が「保存せずに閉じますか」のはい／いいえになることを確かめる]
    ///    処理: [窓を閉じる確認の文言と、はい・いいえのボタンの組を取り出して比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn close_confirm_is_yes_no() {
        assert_eq!(
            discard_question(DiscardAction::CloseWindow),
            "保存せずに閉じますか"
        );
        assert_eq!(
            discard_buttons(DiscardAction::CloseWindow),
            &[
                ("はい", DiscardChoice::Discard),
                ("いいえ", DiscardChoice::Cancel)
            ]
        );
        assert_eq!(discard_buttons(DiscardAction::NewProject).len(), 3);
    }
}
