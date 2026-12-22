//! レイヤー操作のテスト（取り消し・やり直しと保存・再読込）。

use super::*;

const RED: Color = [255, 0, 0, 255];

///  {
///    責務: [session: 2×2の空のセッションを作る]
///    処理: [2×2の解像度でSession::newを呼ぶ]
///    引数: []
///    戻り値: [空のSession]
/// }
fn session() -> Session {
    let resolution = Resolution::new(2, 2).expect("テストの解像度は正");
    Session::new(resolution).expect("テストのセッションは作れる")
}

///  {
///    責務: [state: レイヤーの並び・表示状態と選択中の名前を比較用にまとめる]
///    処理: [layers と active_layer を組にする]
///    引数: [session: 読む作品]
///    戻り値: [(レイヤーの列, 選択中の名前)]
/// }
fn state(session: &Session) -> (Vec<(String, bool)>, String) {
    (session.layers(), session.active_layer().to_owned())
}

///  {
///    責務: [assert_undo_redo: 1回の操作が1回の取り消しで戻り、1回のやり直しで再現することを確かめる]
///    処理: [操作前後の状態を控え、undoで前、redoで後と一致することを確かめる]
///    引数: [session: 対象の作品, operate: 確かめるレイヤー操作]
///    戻り値: [なし。不一致はassertionで失敗する]
/// }
fn assert_undo_redo(session: &mut Session, operate: impl FnOnce(&mut Session)) {
    let before = state(session);
    operate(session);
    let after = state(session);
    assert_ne!(before, after);
    session.undo().expect("取り消せる");
    assert_eq!(state(session), before);
    session.redo().expect("やり直せる");
    assert_eq!(state(session), after);
}

#[test]
///  {
///    責務: [layer_operations_undo_and_redo: 追加・表示切替・改名・移動・削除が各1回で取り消し・やり直しできることを確かめる]
///    処理: [各操作を順に行い、assert_undo_redo で確かめる]
///    引数: []
///    戻り値: [なし]
/// }
fn layer_operations_undo_and_redo() {
    let mut session = session();
    assert_undo_redo(&mut session, |s| s.add_layer("上").expect("追加できる"));
    assert_undo_redo(&mut session, |s| {
        assert!(s.set_layer_visibility("上", false).expect("切替できる"));
    });
    assert_undo_redo(&mut session, |s| {
        assert!(s.rename_layer("線画").expect("改名できる"));
    });
    assert_undo_redo(&mut session, |s| {
        assert!(s.move_layer(MoveDirection::Down).expect("下へ動く"));
    });
    assert_undo_redo(&mut session, |s| {
        assert!(s.move_layer(MoveDirection::Up).expect("上へ動く"));
    });
    assert_undo_redo(&mut session, |s| s.remove_layer().expect("削除できる"));
}

#[test]
///  {
///    責務: [selection_switches_target_without_history: 選択は描画先を切り替え、履歴を積まず、未保存になることを確かめる]
///    処理: [追加後に背景を選んで版番号と履歴を確かめ、描いた内容の取り消し・やり直しで選択が保たれることを確かめる]
///    引数: []
///    戻り値: [なし]
/// }
fn selection_switches_target_without_history() {
    let mut session = session();
    session.add_layer("上").expect("追加できる");
    session.undo().expect("取り消せる");
    session.redo().expect("やり直せる");
    session.saved_revision = session.revision;
    assert!(!session.select_layer("上").expect("同じ選択"));
    assert!(!session.is_dirty());
    assert!(session.select_layer("背景").expect("選択できる"));
    assert!(session.is_dirty());
    session.paint(0, 0, RED).expect("描ける");
    session.undo().expect("取り消せる");
    assert_eq!(session.active_layer(), "背景");
    session.redo().expect("やり直せる");
    assert_eq!(session.active_layer(), "背景");
    session.undo().expect("描画を取り消す");
    session.undo().expect("追加を取り消す");
    assert!(!session.can_undo(), "選択は履歴に積まない");
}

#[test]
///  {
///    責務: [rejected_operations_change_nothing: 失敗や端の操作が作品も版番号も履歴も変えないことを確かめる]
///    処理: [最後の1層の削除・空名・重複・存在しない選択・端の移動・同名の改名を試す]
///    引数: []
///    戻り値: [なし]
/// }
fn rejected_operations_change_nothing() {
    let mut session = session();
    assert!(session.remove_layer().is_err());
    assert!(session.add_layer("  ").is_err());
    assert!(session.add_layer("背景").is_err());
    assert!(session.select_layer("なし").is_err());
    assert!(!session.move_layer(MoveDirection::Up).expect("端"));
    assert!(!session.move_layer(MoveDirection::Down).expect("端"));
    assert!(!session.rename_layer("背景").expect("同名"));
    assert!(
        !session
            .set_layer_visibility("背景", true)
            .expect("同じ状態")
    );
    assert!(!session.is_dirty());
    assert!(!session.can_undo());
}

#[test]
///  {
///    責務: [layers_survive_save_and_reload: レイヤーの順・名前・表示・選択が保存と再読込で残ることを確かめる]
///    処理: [JSON v2の文字列へ保存して読み直し、状態を比べる]
///    引数: []
///    戻り値: [なし]
/// }
fn layers_survive_save_and_reload() {
    let mut session = session();
    session.add_layer("上").expect("追加できる");
    session.paint(1, 1, RED).expect("描ける");
    session.set_layer_visibility("上", false).expect("非表示");
    session.select_layer("背景").expect("選択できる");
    let path = Path::new("layers.json");
    let text = session.save_to_text(path).expect("保存できる");
    let loaded = Session::from_json_text(&text, path, DEFAULT_MAX_PIXELS).expect("読める");
    assert_eq!(state(&loaded), state(&session));
    let mut loaded = loaded;
    assert_eq!(loaded.save_to_text(path).expect("再保存できる"), text);
}
