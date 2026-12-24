//! GUIのSessionで保存したJSON v2（tests/fixtures/gui_saved_v2.json）を pixel-cli が読み、層と全画素が期待値と一致することを確かめる検査。
//! hyper-dot-gui 側の検査（フィクスチャと一致するか）と同じフィクスチャ・同じ期待値を使う。
//! 実行するpixel-cliは CARGO_BIN_EXE_pixel-cli で同じパッケージのバイナリを指す。

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

use serde_json::{Value, json};

/// 作品の一辺の画素数（全画素を比べられる大きさ）
const SIZE: u32 = 8;
/// GUIで保存したJSON v2のフィクスチャ（hyper-dot-gui 側と共有する）
const FIXTURE: &str = concat!(
    env!("CARGO_MANIFEST_DIR"),
    "/tests/fixtures/gui_saved_v2.json"
);
/// 背景層の名前
const BASE_LAYER: &str = "背景";
/// 線画層の名前
const LINE_LAYER: &str = "線画";
/// 隠し層の名前（フィクスチャでは非表示で、選択中の層でもある）
const HIDDEN_LAYER: &str = "隠し";
/// 描いていない画素の色
const TRANSPARENT: [u8; 4] = [0, 0, 0, 0];

/// {
///   責務: [workspace: テストごとに空の作業フォルダを作る]
///   処理: [
///     1: ターゲットの一時領域の下にテスト名のフォルダを作り直す
///   ]
///   引数: [
///     name: テスト名
///   ]
///   戻り値: [作業フォルダのパス]
///   エラー: [作れなければパニックする]
/// }
fn workspace(name: &str) -> PathBuf {
    let path = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("gui-saved-fixture-{name}"));
    let _ = fs::remove_dir_all(&path);
    fs::create_dir_all(&path).expect("作業フォルダを作れる");
    path
}

/// {
///   責務: [fixture_copy: フィクスチャを作業フォルダへ複製し、そのパスを返す]
///   処理: [
///     1: フィクスチャを作業フォルダの指定の名前へコピーする
///   ]
///   引数: [
///     folder: 作業フォルダ
///     name: 複製先のファイル名
///   ]
///   戻り値: [複製したファイルのパス]
///   エラー: [コピーできなければパニックする]
///   補足: [pixel-cliの層の選択は保存を伴うため、フィクスチャ自体は変えない]
/// }
fn fixture_copy(folder: &Path, name: &str) -> PathBuf {
    let copy = folder.join(name);
    fs::copy(FIXTURE, &copy).expect("フィクスチャを複製できる");
    copy
}

/// {
///   責務: [cli_on: 指定の作品ファイルに対してpixel-cliを--jsonで実行し、結果のJSONを返す]
///   処理: [
///     1: --json -p <project> を先頭に付けて引数を並べる
///     2: 標準入力を閉じて起動し、終了値が0であることを確かめる
///     3: 標準出力をJSONとして読む
///   ]
///   引数: [
///     project: 作品ファイルのパス
///     arguments: コマンドの語
///   ]
///   戻り値: [標準出力のJSON]
///   エラー: [起動失敗、終了値が0以外、JSONでない出力はパニックする]
/// }
fn cli_on(project: &Path, arguments: &[&str]) -> Value {
    let project_text = project.to_str().expect("作品パスはUTF-8");
    let mut words = vec!["--json", "-p", project_text];
    words.extend_from_slice(arguments);
    let output = Command::new(env!("CARGO_BIN_EXE_pixel-cli"))
        .args(&words)
        .stdin(Stdio::null())
        .output()
        .expect("pixel-cli を起動できる");
    assert_eq!(
        output.status.code(),
        Some(0),
        "pixel-cli が失敗: {}",
        String::from_utf8_lossy(&output.stderr)
    );
    serde_json::from_slice(&output.stdout).expect("標準出力はJSON")
}

/// {
///   責務: [expected_color: 指定の層・画素に期待される色を返す]
///   処理: [
///     1: GUI側の検査と同じ表で、描いた画素の色を返す
///     2: 描いていない画素は透明とする
///   ]
///   引数: [
///     layer: 層の名前
///     x: 横座標
///     y: 縦座標
///   ]
///   戻り値: [期待される色（RGBA8）]
///   補足: [hyper-dot-gui の cli_roundtrip_tests.rs の expected_color と同じ値を保つこと]
/// }
fn expected_color(layer: &str, x: u32, y: u32) -> [u8; 4] {
    match (layer, x, y) {
        (BASE_LAYER, 0, 0) => [255, 0, 0, 255],
        (LINE_LAYER, 0, 0) => [0, 255, 0, 128],
        (LINE_LAYER, 1, 1) => [0, 0, 255, 255],
        (HIDDEN_LAYER, 2, 2) => [9, 8, 7, 255],
        _ => TRANSPARENT,
    }
}

/// {
///   責務: [pixel_cli_reads_fixture_layers: pixel-cliがフィクスチャの層の名前・順序・表示状態と選択中の層を読めることを確かめる]
///   処理: [
///     1: フィクスチャを作業フォルダへ複製する
///     2: layer list の名前・順序・表示状態を期待値と比べる
///     3: 選択中の層が隠し層であることを確かめる
///   ]
///   引数: []
///   戻り値: [なし。不一致はテストの失敗]
///   エラー: [pixel-cliの失敗や不一致があればテストが失敗する]
/// }
#[test]
fn pixel_cli_reads_fixture_layers() {
    let folder = workspace("layers");
    let project = fixture_copy(&folder, "work.json");

    let listed = cli_on(&project, &["layer", "list"]);
    let layers = listed["result"]["layers"]
        .as_array()
        .expect("layer list は配列");
    let names: Vec<&str> = layers
        .iter()
        .map(|item| item["name"].as_str().expect("名前は文字列"))
        .collect();
    assert_eq!(
        names,
        vec![BASE_LAYER, LINE_LAYER, HIDDEN_LAYER],
        "層の名前と順序"
    );
    let visible: Vec<&Value> = layers.iter().map(|item| &item["visible"]).collect();
    assert_eq!(
        visible,
        vec![&json!(true), &json!(true), &json!(false)],
        "表示状態"
    );

    let active: Vec<&str> = layers
        .iter()
        .filter(|item| item["active"] == json!(true))
        .map(|item| item["name"].as_str().expect("名前は文字列"))
        .collect();
    assert_eq!(active, vec![HIDDEN_LAYER], "選択中の層");
}

/// {
///   責務: [pixel_cli_reads_fixture_pixels: 層ごとに選んだpixel-cliの画素が、全画素とも期待値と一致することを確かめる]
///   処理: [
///     1: 層ごとにフィクスチャを複製し、layer select でその層を選ぶ
///     2: 選択中の層が指定の名前であることを確かめる
///     3: 全画素を pixel sample で読み、期待値と比べる
///   ]
///   引数: []
///   戻り値: [なし。不一致はテストの失敗]
///   エラー: [pixel-cliの失敗や不一致があればテストが失敗する]
///   補足: [pixel sample は選択中の層を読むため、層ごとに選び直す。複製したファイルだけを変える]
/// }
#[test]
fn pixel_cli_reads_fixture_pixels() {
    let folder = workspace("pixels");
    for (index, name) in [BASE_LAYER, LINE_LAYER, HIDDEN_LAYER]
        .into_iter()
        .enumerate()
    {
        let copy = fixture_copy(&folder, &format!("layer-{index}.json"));
        cli_on(&copy, &["layer", "select", name]);

        let listed = cli_on(&copy, &["layer", "list"]);
        let active = listed["result"]["layers"]
            .as_array()
            .expect("layer list は配列")
            .iter()
            .find(|item| item["active"] == json!(true))
            .map(|item| item["name"].clone());
        assert_eq!(active, Some(json!(name)), "選択中の層");

        for y in 0..SIZE {
            for x in 0..SIZE {
                let sampled = cli_on(&copy, &["pixel", "sample", &x.to_string(), &y.to_string()]);
                assert_eq!(
                    sampled["result"]["rgba"],
                    json!(expected_color(name, x, y)),
                    "層 {name} の ({x},{y}) の色"
                );
            }
        }
    }
}
