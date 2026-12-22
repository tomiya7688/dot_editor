//! GUIのSessionで保存したJSON v2を、pixel-cliで読み込んで内容が一致することを確かめる検査。
//! 画素の値・層の名前と順序・表示状態を、GUI側の値とpixel-cliの出力で比べる。

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};

use hyper_dot_core::raster::Color;
use hyper_dot_core::resolution::Resolution;
use serde_json::{Value, json};

use super::*;

/// 作品の一辺の画素数（全画素を比べられる大きさ）
const SIZE: u32 = 8;
/// 不透明な赤（背景層に描く）
const RED: Color = [255, 0, 0, 255];
/// 不透明な青（線画層に描く）
const BLUE: Color = [0, 0, 255, 255];
/// 隠し層に描く色（表示をオフにしても画素は残ることを確かめるため）
const HIDDEN_INK: Color = [9, 8, 7, 255];
/// 線画層の名前（日本語の名前がそのまま往復することを確かめる）
const LINE_LAYER: &str = "線画";
/// 表示をオフにする層の名前
const HIDDEN_LAYER: &str = "隠し";

///  {
///    責務: [WorkFolder: テストの作業用の一時フォルダを持ち、終了時に消す]
///    フィールド: [path: 一時フォルダのパス]
///    補足: [途中で失敗しても消えるよう、Dropで後始末する]
/// }
struct WorkFolder {
    path: PathBuf,
}

impl WorkFolder {
    ///  {
    ///    責務: [create: temp_dir配下に新しい空のフォルダを作る]
    ///    処理: [
    ///     1: プロセス番号と連番を含む名前を決める
    ///     2: 同名の残りを消してから空のフォルダを作る
    ///    ]
    ///    引数: []
    ///    戻り値: [作ったフォルダ。作れなければテストを失敗させる]
    ///    エラー: [作成に失敗したらパニックする（テストの前提が崩れるため）]
    /// }
    fn create() -> Self {
        static SERIAL: AtomicU64 = AtomicU64::new(0);
        let serial = SERIAL.fetch_add(1, Ordering::Relaxed);
        let path = std::env::temp_dir().join(format!(
            "hyper-dot-gui-cli-roundtrip-{}-{serial}",
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&path);
        fs::create_dir(&path).expect("一時フォルダを作れる");
        Self { path }
    }

    ///  {
    ///    責務: [file: 作業フォルダの中のファイルのパスを作る]
    ///    処理: [作業フォルダと名前を結合する。ファイルは作らない]
    ///    引数: [name: ファイル名]
    ///    戻り値: [パス]
    /// }
    fn file(&self, name: &str) -> PathBuf {
        self.path.join(name)
    }
}

impl Drop for WorkFolder {
    ///  {
    ///    責務: [drop: 作業フォルダを中身ごと消す]
    ///    処理: [remove_dir_all で消す。失敗は無視する（既に無い場合など）]
    ///    引数: [self: 消す対象]
    ///    戻り値: [なし]
    /// }
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.path);
    }
}

///  {
///    責務: [pixel_cli_path: 同じターゲットでビルドされたpixel-cliの実行ファイルの場所を返す]
///    処理: [
///     1: テスト実行ファイル（target/<profile>/deps の中）から2つ上のフォルダを求める
///     2: その下の pixel-cli（Windowsでは拡張子付き）が存在することを確かめる
///    ]
///    引数: []
///    戻り値: [pixel-cliの実行ファイルのパス]
///    エラー: [無ければパニックする。cargo test --workspace なら一緒にビルドされる]
///    補足: [hyper-dot-cli は別クレートのためCARGO_BIN_EXEは使えない。同じ target フォルダを頼る]
/// }
fn pixel_cli_path() -> PathBuf {
    let test_exe = std::env::current_exe().expect("テスト実行ファイルの場所を調べられる");
    let profile_dir = test_exe
        .parent()
        .and_then(Path::parent)
        .expect("target/<profile> の場所を得られる");
    let path = profile_dir.join(format!("pixel-cli{}", std::env::consts::EXE_SUFFIX));
    assert!(
        path.is_file(),
        "pixel-cli が無い。cargo test --workspace で実行する: {}",
        path.display()
    );
    path
}

///  {
///    責務: [cli_on: 指定の作品ファイルに対してpixel-cliを--jsonで実行し、結果のJSONを返す]
///    処理: [
///     1: --json -p <project> を先頭に付けて引数を並べる
///     2: 標準入力を閉じて起動し、終了値が0であることを確かめる
///     3: 標準出力をJSONとして読む
///    ]
///    引数: [
///     project: 作品ファイルのパス
///     arguments: コマンドの語
///    ]
///    戻り値: [標準出力のJSON]
///    エラー: [起動失敗、終了値が0以外、JSONでない出力はパニックする]
/// }
fn cli_on(project: &Path, arguments: &[&str]) -> Value {
    let project_text = project.to_str().expect("作品パスはUTF-8");
    let mut words = vec!["--json", "-p", project_text];
    words.extend_from_slice(arguments);
    let output = Command::new(pixel_cli_path())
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
    session
        .paint(0, 0, [0, 255, 0, 128])
        .expect("半透明で描ける");
    session.add_layer(HIDDEN_LAYER).expect("隠し層を足せる");
    session.select_layer(HIDDEN_LAYER).expect("隠し層を選べる");
    session.paint(2, 2, HIDDEN_INK).expect("隠し層に描ける");
    session
        .set_layer_visibility(HIDDEN_LAYER, false)
        .expect("隠し層を非表示にできる");
    session
}

/// {
///   責務: [gui_saved_json_v2_matches_pixel_cli: GUIで保存したJSON v2をpixel-cliが読み、層と画素が一致することを確かめる]
///   処理: [
///     1: GUIのSessionで3層の作品を作り、一時フォルダへ保存する
///     2: layer list の名前・順序・表示状態をGUIの値と比べる
///     3: 層ごとに layer select して、全画素の色をGUIの値と比べる。描いた画素の期待値も確かめる
///   ]
///   引数: []
///   戻り値: [なし。不一致はテストの失敗]
///   エラー: [pixel-cli の失敗や不一致があればテストが失敗する]
///   補足: [層のコピーに対してlayer selectするので、保存したファイルは変えない]
/// }
#[test]
fn gui_saved_json_v2_matches_pixel_cli() {
    let folder = WorkFolder::create();
    let project = folder.file("work.json");

    let mut session = gui_session_with_layers();
    session.save(&project).expect("JSON v2を保存できる");
    let base = session.layers()[0].0.clone();

    // 層の名前・順序・表示状態（pixel-cliの layer list と比べる）
    let expected_layers = session.layers();
    let expected_names: Vec<&str> = vec![base.as_str(), LINE_LAYER, HIDDEN_LAYER];
    let names: Vec<&str> = expected_layers
        .iter()
        .map(|(name, _)| name.as_str())
        .collect();
    assert_eq!(names, expected_names, "GUI側の層の名前と順序");
    assert_eq!(
        expected_layers
            .iter()
            .map(|(_, visible)| *visible)
            .collect::<Vec<_>>(),
        vec![true, true, false],
        "GUI側の表示状態"
    );

    let listed = cli_on(&project, &["layer", "list"]);
    let listed_layers = listed["result"]["layers"]
        .as_array()
        .expect("layer list は配列");
    assert_eq!(listed_layers.len(), expected_layers.len(), "層の数");
    for (item, (name, visible)) in listed_layers.iter().zip(&expected_layers) {
        assert_eq!(item["name"], json!(name), "層の名前と順序");
        assert_eq!(item["visible"], json!(visible), "層の表示状態: {name}");
    }

    // 層ごとに画素を比べる。pixel-cli の pixel sample は選択中の層を読む。
    let painted = [
        (base.as_str(), (0_u32, 0_u32), RED),
        (LINE_LAYER, (1, 1), BLUE),
        (HIDDEN_LAYER, (2, 2), HIDDEN_INK),
    ];
    for (index, (name, _)) in expected_layers.iter().enumerate() {
        session.select_layer(name).expect("GUI側で層を選べる");
        let copy = folder.file(&format!("layer-{index}.json"));
        fs::copy(&project, &copy).expect("作品をコピーできる");
        cli_on(&copy, &["layer", "select", name]);

        let active = cli_on(&copy, &["layer", "list"]);
        let active_name = active["result"]["layers"]
            .as_array()
            .expect("layer list は配列")
            .iter()
            .find(|item| item["active"] == json!(true))
            .map(|item| item["name"].clone());
        assert_eq!(active_name, Some(json!(name)), "選択中の層");

        for y in 0..SIZE {
            for x in 0..SIZE {
                let gui_color = session.canvas.sample(x, y).expect("範囲内の画素");
                let sampled = cli_on(&copy, &["pixel", "sample", &x.to_string(), &y.to_string()]);
                assert_eq!(
                    sampled["result"]["rgba"],
                    json!(gui_color),
                    "層 {name} の ({x},{y}) の色"
                );
            }
        }

        // 描いた画素の期待値。GUIとpixel-cliが同じに揃っても空の値にならないことを確かめる。
        for (painted_name, (x, y), color) in painted {
            if painted_name == name {
                let sampled = cli_on(&copy, &["pixel", "sample", &x.to_string(), &y.to_string()]);
                assert_eq!(sampled["result"]["rgba"], json!(color), "描いた画素 {name}");
            }
        }
    }
}
