//! GUIのSessionで保存したJSON v2が、固定のフィクスチャ（hyper-dot-cli/tests/fixtures/gui_saved_v2.json）と一致することを確かめる検査。
//! pixel-cli は実行しない。フィクスチャは hyper-dot-cli 側の検査（pixel-cliが読む側）と共有する。
//! 層の名前・順序・表示状態と、全画素の期待値も、フィクスチャを作ったときの作品と同じ固定値で確かめる。

use std::fs;
use std::path::Path;

use hyper_dot_core::raster::Color;
use hyper_dot_core::resolution::Resolution;

use super::*;

/// 作品の一辺の画素数（全画素を比べられる大きさ）
const SIZE: u32 = 8;
/// 背景層の名前（新しい作品の最初の層）
const BASE_LAYER: &str = "背景";
/// 不透明な赤（背景層に描く）
const RED: Color = [255, 0, 0, 255];
/// 不透明な青（線画層に描く）
const BLUE: Color = [0, 0, 255, 255];
/// 半透明の緑（線画層の左上に描く）
const HALF_GREEN: Color = [0, 255, 0, 128];
/// 隠し層に描く色（表示をオフにしても画素は残ることを確かめるため）
const HIDDEN_INK: Color = [9, 8, 7, 255];
/// 描いていない画素の色
const TRANSPARENT: Color = [0, 0, 0, 0];
/// 線画層の名前（日本語の名前がそのまま往復することを確かめる）
const LINE_LAYER: &str = "線画";
/// 表示をオフにする層の名前
const HIDDEN_LAYER: &str = "隠し";
/// 固定のフィクスチャ（GUIの保存結果そのもの）の場所。hyper-dot-cli と共有する
const FIXTURE: &str = concat!(
    env!("CARGO_MANIFEST_DIR"),
    "/../hyper-dot-cli/tests/fixtures/gui_saved_v2.json"
);

///  {
///    責務: [gui_session_with_layers: 背景・線画・隠しの3層を持つ作品をGUIのSessionで作る]
///    処理: [
///     1: 8x8の作品を作る
///     2: 背景に赤、線画に青と半透明の緑、隠しに別の色を描く
///     3: 隠し層の表示をオフにする
///    ]
///    引数: []
///    戻り値: [作品のSession]
///    エラー: [操作が失敗したらパニックする（テストの前提が崩れるため）]
/// }
fn gui_session_with_layers() -> Session {
    let resolution = Resolution::new(SIZE, SIZE).expect("解像度は正");
    let mut session = Session::new(resolution).expect("作品を作れる");
    session.paint(0, 0, RED).expect("背景に描ける");
    session.add_layer(LINE_LAYER).expect("線画層を足せる");
    session.select_layer(LINE_LAYER).expect("線画層を選べる");
    session.paint(1, 1, BLUE).expect("線画に描ける");
    session.paint(0, 0, HALF_GREEN).expect("半透明で描ける");
    session.add_layer(HIDDEN_LAYER).expect("隠し層を足せる");
    session.select_layer(HIDDEN_LAYER).expect("隠し層を選べる");
    session.paint(2, 2, HIDDEN_INK).expect("隠し層に描ける");
    session
        .set_layer_visibility(HIDDEN_LAYER, false)
        .expect("隠し層を非表示にできる");
    session
}

///  {
///    責務: [expected_color: 作品の指定の層・画素に期待される色を返す]
///    処理: [
///     1: 層ごとに描いた画素の色を返す
///     2: 描いていない画素は透明とする
///    ]
///    引数: [
///     layer: 層の名前
///     x: 横座標
///     y: 縦座標
///    ]
///    戻り値: [期待される色（RGBA8）]
///    補足: [フィクスチャを作った作品と同じ値。pixel-cli側の検査も同じ値を使う]
/// }
fn expected_color(layer: &str, x: u32, y: u32) -> Color {
    match (layer, x, y) {
        (BASE_LAYER, 0, 0) => RED,
        (LINE_LAYER, 0, 0) => HALF_GREEN,
        (LINE_LAYER, 1, 1) => BLUE,
        (HIDDEN_LAYER, 2, 2) => HIDDEN_INK,
        _ => TRANSPARENT,
    }
}

/// {
///   責務: [gui_saved_json_v2_matches_fixture: GUIで保存したJSON v2が固定のフィクスチャと1バイトも違わないことを確かめる]
///   処理: [
///     1: GUIのSessionで3層の作品を作り、JSON v2の文字列にする
///     2: フィクスチャを読み、文字列として完全一致することを確かめる
///   ]
///   引数: []
///   戻り値: [なし。不一致はテストの失敗]
///   エラー: [フィクスチャが読めない、または保存に失敗した場合はテストが失敗する]
///   補足: [保存はファイルに触れない save_to_text を使う。pixel-cliは実行しない]
/// }
#[test]
fn gui_saved_json_v2_matches_fixture() {
    let mut session = gui_session_with_layers();
    let saved = session
        .save_to_text(Path::new("work.json"))
        .expect("JSON v2を作れる");
    let fixture = fs::read_to_string(FIXTURE).expect("フィクスチャを読める");
    assert_eq!(saved, fixture, "GUIの保存結果がフィクスチャと一致する");
}

/// {
///   責務: [gui_session_layers_and_pixels_match_expected: GUI側の層の名前・順序・表示状態と全画素の色が固定の期待値と一致することを確かめる]
///   処理: [
///     1: 3層の作品を作り、層の名前・順序・表示状態を確かめる
///     2: 層ごとに選択し、全画素の色を期待値と比べる
///   ]
///   引数: []
///   戻り値: [なし。不一致はテストの失敗]
///   エラー: [GUI側の操作が失敗、または不一致があればテストが失敗する]
/// }
#[test]
fn gui_session_layers_and_pixels_match_expected() {
    let mut session = gui_session_with_layers();
    let layers = session.layers();
    let names: Vec<&str> = layers.iter().map(|(name, _)| name.as_str()).collect();
    assert_eq!(
        names,
        vec![BASE_LAYER, LINE_LAYER, HIDDEN_LAYER],
        "層の名前と順序"
    );
    let visible: Vec<bool> = layers.iter().map(|(_, visible)| *visible).collect();
    assert_eq!(visible, vec![true, true, false], "表示状態");

    for name in names {
        session.select_layer(name).expect("層を選べる");
        for y in 0..SIZE {
            for x in 0..SIZE {
                let gui_color = session.canvas.sample(x, y).expect("範囲内の画素");
                assert_eq!(
                    gui_color,
                    expected_color(name, x, y),
                    "層 {name} の ({x},{y}) の色"
                );
            }
        }
    }
}
