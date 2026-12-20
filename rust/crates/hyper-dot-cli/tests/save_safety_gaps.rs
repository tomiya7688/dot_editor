//! 保存安全性（Issue #118）の既存テストで未検証だった部分を補う。実プロセスで検証する。

use std::fs::{self, OpenOptions};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::thread;
use std::time::Duration;

use serde_json::Value;

/// {
///   責務: [cli: 標準入力を閉じた状態でpixel-cliを実行し、終了値と標準出力のJSONを返す]
///   処理: [
///     1: ビルド済みのバイナリを指定の引数で起動する
///     2: 標準出力をJSONとして読む。読めなければnullにする
///   ]
///   引数: [
///     arguments: コマンド行の語
///   ]
///   戻り値: [終了値とJSON]
/// }
fn cli(arguments: &[&str]) -> (i32, Value) {
    let output = Command::new(env!("CARGO_BIN_EXE_pixel-cli"))
        .args(arguments)
        .stdin(Stdio::null())
        .output()
        .expect("pixel-cli starts");
    let json = serde_json::from_slice(&output.stdout).unwrap_or(Value::Null);
    (output.status.code().expect("exit code"), json)
}

/// {
///   責務: [workspace: テストごとに空の作業フォルダを作る]
///   処理: [
///     1: ターゲットの一時領域の下にテスト名のフォルダを作り直す
///   ]
///   引数: [
///     name: テスト名
///   ]
///   戻り値: [作業フォルダのパス]
/// }
fn workspace(name: &str) -> PathBuf {
    let path = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("save-gaps-{name}"));
    let _ = fs::remove_dir_all(&path);
    fs::create_dir_all(&path).unwrap();
    path
}

/// {
///   責務: [run_ok: 成功するはずのコマンドを実行する]
///   処理: [
///     1: --json付きで実行し、終了値0を確認する
///   ]
///   引数: [
///     project: プロジェクトのパス
///     words: コマンドの語
///   ]
///   戻り値: [標準出力のJSON]
/// }
fn run_ok(project: &str, words: &[&str]) -> Value {
    let mut arguments = vec!["--json", "-p", project];
    arguments.extend(words);
    let (code, json) = cli(&arguments);
    assert_eq!(code, 0, "{words:?}: {json}");
    json
}

/// {
///   責務: [rich_project: 複数レイヤー・半透明・細分化セルを持つ作品を作る]
///   処理: [
///     1: 2x2の作品に層Lを足し、半透明の画素を塗る
///     2: セルを細分化して子セルを塗る
///   ]
///   引数: [
///     folder: 作業フォルダ
///   ]
///   戻り値: [プロジェクトのパス]
/// }
fn rich_project(folder: &Path) -> String {
    let project = folder.join("art.json").to_string_lossy().into_owned();
    run_ok(&project, &["project", "new", "--size", "2"]);
    run_ok(&project, &["layer", "add", "L"]);
    run_ok(&project, &["pixel", "paint", "0", "0", "#11223380"]);
    run_ok(&project, &["detail", "split-region", "1", "1", "1", "1"]);
    run_ok(
        &project,
        &["pixel", "paint", "1", "1", "#445566", "--child", "1", "0"],
    );
    project
}

/// {
///   責務: [names: フォルダ内のファイル名を整列して返す]
///   処理: [
///     1: 一覧を読み、名前を文字列にして並べ替える
///   ]
///   引数: [
///     folder: 対象フォルダ
///   ]
///   戻り値: [整列したファイル名]
/// }
fn names(folder: &Path) -> Vec<String> {
    let mut found: Vec<String> = fs::read_dir(folder)
        .unwrap()
        .map(|e| e.unwrap().file_name().to_string_lossy().into_owned())
        .collect();
    found.sort();
    found
}

/// {
///   責務: [conflict_busy_and_failure_keep_bytes_and_modified_time: 競合・ロック期限切れ・実行失敗で作品のバイト列と更新日時が変わらず、種別が区別されることを検証する]
///   処理: [
///     1: 古いrevision、ロック競合、範囲外の座標、不正な色を順に実行する
///     2: それぞれ競合はrevision_conflict、ロックはproject_busy、失敗はout_of_bounds(終了値1)、使い方はusage(終了値2)になることを確認する
///     3: 毎回、バイト列と更新日時が変わっていないことを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn rejected_saves_keep_bytes_and_modified_time_with_distinct_errors() {
    let folder = workspace("rejected");
    let project = rich_project(&folder);
    let stale = run_ok(&project, &["status"])["result"]["revision"]
        .as_str()
        .unwrap()
        .to_owned();
    run_ok(&project, &["pixel", "paint", "0", "1", "#FF0000"]);
    let bytes = fs::read(&project).unwrap();
    let modified = fs::metadata(&project).unwrap().modified().unwrap();
    thread::sleep(Duration::from_millis(1100));

    let holder = OpenOptions::new()
        .create(true)
        .write(true)
        .truncate(false)
        .open(fs::canonicalize(&folder).unwrap().join(".art.json.lock"))
        .unwrap();
    let cases: [(bool, Vec<&str>, i32, &str); 4] = [
        (
            false,
            vec![
                "--if-revision",
                &stale,
                "pixel",
                "paint",
                "1",
                "0",
                "#00FF00",
            ],
            1,
            "revision_conflict",
        ),
        (
            true,
            vec![
                "--lock-timeout-ms",
                "100",
                "pixel",
                "paint",
                "1",
                "0",
                "#00FF00",
            ],
            1,
            "project_busy",
        ),
        (
            false,
            vec!["pixel", "paint", "9", "9", "#00FF00"],
            1,
            "out_of_bounds",
        ),
        (false, vec!["pixel", "paint", "1", "0", "red"], 2, "usage"),
    ];
    for (locked, words, expected_code, expected_error) in cases {
        if locked {
            holder.lock().unwrap();
        }
        let mut arguments = vec!["--json", "-p", project.as_str()];
        arguments.extend(&words);
        let (code, json) = cli(&arguments);
        if locked {
            holder.unlock().unwrap();
        }
        assert_eq!(code, expected_code, "{words:?}: {json}");
        assert_eq!(json["error"], expected_error, "{words:?}: {json}");
        assert_eq!(fs::read(&project).unwrap(), bytes, "{words:?}");
        assert_eq!(
            fs::metadata(&project).unwrap().modified().unwrap(),
            modified,
            "{words:?}"
        );
    }
    drop(holder);
    assert!(
        names(&folder).iter().all(|name| !name.ends_with(".tmp")),
        "{:?}",
        names(&folder)
    );
}

/// {
///   責務: [dry_run_creates_no_sidecar_temporary_or_project: dry-runがロック用ファイル・一時ファイル・作品を一切作らないことを検証する]
///   処理: [
///     1: ロック用ファイルを消した状態で、編集のdry-runを実行して一覧が変わらないことを確認する
///     2: 空のフォルダで新規作成のdry-runを実行しても何も作られないことを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn dry_run_creates_no_sidecar_temporary_or_project() {
    let folder = workspace("dry-sidecar");
    let project = rich_project(&folder);
    for name in names(&folder) {
        if name != "art.json" {
            fs::remove_file(folder.join(name)).unwrap();
        }
    }
    let before = names(&folder);
    let bytes = fs::read(&project).unwrap();
    let json = {
        let (code, json) = cli(&[
            "--json",
            "--dry-run",
            "-p",
            &project,
            "pixel",
            "paint",
            "0",
            "1",
            "#FF0000",
        ]);
        assert_eq!(code, 0, "{json}");
        json
    };
    assert_eq!(json["saved"], false);
    assert_eq!(names(&folder), before);
    assert_eq!(fs::read(&project).unwrap(), bytes);

    let empty = workspace("dry-new");
    let fresh = empty.join("new.json").to_string_lossy().into_owned();
    let (code, _) = cli(&[
        "--json",
        "--dry-run",
        "-p",
        &fresh,
        "project",
        "new",
        "--size",
        "4",
    ]);
    assert_eq!(code, 0);
    assert!(names(&empty).is_empty(), "{:?}", names(&empty));
}

/// {
///   責務: [successful_edit_preserves_format_alpha_layers_and_detail: 成功した別の編集が、形式v2・半透明・レイヤー・細分化セルを壊さないことを検証する]
///   処理: [
///     1: 複数レイヤー・半透明・細分化セル・子セルを持つ作品の保存内容を読む
///     2: 別の画素を塗った後、形式、レイヤー構成、背景層、半透明画素、細分化セルが保持されることを確認する
///     3: 古いrevisionでの競合後も、同じ内容のままであることを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn successful_edit_preserves_format_alpha_layers_and_detail() {
    let folder = workspace("preserve");
    let project = rich_project(&folder);
    let stale = run_ok(&project, &["status"])["result"]["revision"]
        .as_str()
        .unwrap()
        .to_owned();
    let read = || -> Value { serde_json::from_slice(&fs::read(&project).unwrap()).unwrap() };
    let before = read();
    assert_eq!(before["version"], 2);
    run_ok(&project, &["pixel", "paint", "0", "1", "#FF0000"]);
    let (code, json) = cli(&[
        "--json",
        "-p",
        &project,
        "--if-revision",
        &stale,
        "pixel",
        "paint",
        "1",
        "0",
        "#00FF00",
    ]);
    assert_eq!(
        (code, json["error"].as_str()),
        (1, Some("revision_conflict"))
    );
    let after = read();
    assert_eq!(after["version"], 2);
    assert_eq!(after["resolution"], before["resolution"]);
    assert_eq!(after["active_layer"], before["active_layer"]);
    let (old_layers, new_layers) = (
        before["layers"].as_array().unwrap(),
        after["layers"].as_array().unwrap(),
    );
    assert_eq!(new_layers.len(), old_layers.len());
    assert_eq!(
        new_layers[0], old_layers[0],
        "background layer is untouched"
    );
    assert_eq!(new_layers[1]["name"], "L");
    assert_eq!(new_layers[1]["visible"], old_layers[1]["visible"]);
    let (old_source, new_source) = (&old_layers[1]["source"], &new_layers[1]["source"]);
    assert_eq!(new_source["version"], 2);
    assert_eq!(new_source["pixels"][0][0], "#11223380");
    assert_eq!(new_source["pixels"][1][0], "#FF0000");
    assert_eq!(new_source["pixels"][0][1], old_source["pixels"][0][1]);
    assert_eq!(new_source["refined_cells"], old_source["refined_cells"]);
    assert_eq!(new_source["retained_splits"], old_source["retained_splits"]);
}
