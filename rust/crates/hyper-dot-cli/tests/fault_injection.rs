//! 保存経路の障害注入（段階ごとの失敗・強制終了・2プロセスの競合）を、実プロセスと合図ファイルで決定的に検証する。
//!
//! 注入口はテスト用ビルドだけの `fault-injection` 機能で、環境変数 `PIXEL_CLI_FAULT` と `PIXEL_CLI_FAULT_DIR` で操作する。
//! すべて `CARGO_TARGET_TMPDIR` 配下の使い捨てフォルダで行い、利用者の実データには触れない。

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::thread;
use std::time::Duration;

use serde_json::Value;

/// {
///   責務: [command: 障害の指定と合図フォルダを付けてpixel-cliのコマンドを作る]
///   処理: [
///     1: 標準入力を閉じ、標準出力を取得する設定にする
///     2: 障害の指定があれば環境変数に設定する
///   ]
///   引数: [
///     arguments: コマンド行の語
///     fault: 段階=動作の指定（無ければ障害なし）
///     signals: 合図ファイルのフォルダ
///   ]
///   戻り値: [起動前のコマンド]
/// }
fn command(arguments: &[&str], fault: Option<&str>, signals: &Path) -> Command {
    let mut command = Command::new(env!("CARGO_BIN_EXE_pixel-cli"));
    command
        .args(arguments)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .env_remove("PIXEL_CLI_FAULT")
        .env("PIXEL_CLI_FAULT_DIR", signals);
    if let Some(fault) = fault {
        command.env("PIXEL_CLI_FAULT", fault);
    }
    command
}

/// {
///   責務: [finish: 子プロセスの終了を待ち、終了値と標準出力のJSONを返す]
///   処理: [
///     1: 終了を待って標準出力を集める
///     2: 標準出力をJSONとして読む。読めなければnullにする
///   ]
///   引数: [
///     child: 起動済みの子プロセス
///   ]
///   戻り値: [終了値とJSON]
/// }
fn finish(child: Child) -> (i32, Value) {
    let output = child.wait_with_output().expect("pixel-cli finishes");
    let json = serde_json::from_slice(&output.stdout).unwrap_or(Value::Null);
    (output.status.code().expect("exit code"), json)
}

/// {
///   責務: [cli: 障害なしでpixel-cliを実行し、終了値とJSONを返す]
///   処理: [
///     1: 障害指定なしで起動して終了を待つ
///   ]
///   引数: [
///     arguments: コマンド行の語
///     signals: 合図ファイルのフォルダ
///   ]
///   戻り値: [終了値とJSON]
/// }
fn cli(arguments: &[&str], signals: &Path) -> (i32, Value) {
    finish(command(arguments, None, signals).spawn().expect("starts"))
}

/// {
///   責務: [setup: テストごとの作業フォルダと合図フォルダと新しい作品を作る]
///   処理: [
///     1: ターゲットの一時領域の下にフォルダを作り直す
///     2: 4x4の作品を作る
///   ]
///   引数: [
///     name: テスト名
///   ]
///   戻り値: [作品フォルダ、作品のパス、合図フォルダ]
/// }
fn setup(name: &str) -> (PathBuf, String, PathBuf) {
    let folder = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("fault-{name}"));
    let _ = fs::remove_dir_all(&folder);
    let signals = folder.join("signals");
    fs::create_dir_all(&signals).unwrap();
    let work = folder.join("work");
    fs::create_dir_all(&work).unwrap();
    let project = work.join("art.json").to_string_lossy().into_owned();
    let (code, json) = cli(
        &["--json", "-p", &project, "project", "new", "--size", "4"],
        &signals,
    );
    assert_eq!(code, 0, "{json}");
    (work, project, signals)
}

/// {
///   責務: [wait_for: 合図ファイルが現れるまで待つ]
///   処理: [
///     1: ファイルが存在するまで短い間隔で確認する（時間合わせではなくファイルによる同期点）
///   ]
///   引数: [
///     path: 合図ファイル
///   ]
///   戻り値: [なし]
/// }
fn wait_for(path: &Path) {
    while !path.exists() {
        thread::sleep(Duration::from_millis(2));
    }
}

/// {
///   責務: [paint: 指定の画素を塗る引数列でコマンドを作る]
///   処理: [
///     1: pixel paint の引数を組み立てて起動前のコマンドを返す
///   ]
///   引数: [
///     project: 作品のパス
///     extra: 追加のグローバル引数
///     x: 横位置
///     fault: 障害の指定
///     signals: 合図フォルダ
///   ]
///   戻り値: [起動前のコマンド]
/// }
fn paint(project: &str, extra: &[&str], x: &str, fault: Option<&str>, signals: &Path) -> Command {
    let mut arguments = vec!["--json", "-p", project];
    arguments.extend_from_slice(extra);
    arguments.extend_from_slice(&["pixel", "paint", x, "0", "#FF0000"]);
    command(&arguments, fault, signals)
}

/// {
///   責務: [leftovers: 作品フォルダに残った一時ファイルの名前を返す]
///   処理: [
///     1: 末尾が.tmpのファイルを集める
///   ]
///   引数: [
///     folder: 作品フォルダ
///   ]
///   戻り値: [一時ファイル名の一覧]
/// }
fn leftovers(folder: &Path) -> Vec<String> {
    fs::read_dir(folder)
        .unwrap()
        .map(|entry| entry.unwrap().file_name().to_string_lossy().into_owned())
        .filter(|name| name.ends_with(".tmp"))
        .collect()
}

/// {
///   責務: [assert_recovers: 失敗の後に作品が読め、ロックが解放され、次の編集が成功することを確認する]
///   処理: [
///     1: statusが成功することを確認する
///     2: 短いロック待ちの編集が成功することを確認する
///   ]
///   引数: [
///     project: 作品のパス
///     signals: 合図フォルダ
///   ]
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
fn assert_recovers(project: &str, signals: &Path) {
    let (code, json) = cli(&["--json", "-p", project, "status"], signals);
    assert_eq!(code, 0, "{json}");
    let (code, json) = finish(
        paint(project, &["--lock-timeout-ms", "2000"], "3", None, signals)
            .spawn()
            .unwrap(),
    );
    assert_eq!(code, 0, "{json}");
}

/// {
///   責務: [pre_replace_failures_keep_project: 置換前の各段階の失敗で作品が不変・残骸なしになることを検証する]
///   処理: [
///     1: open/write/flush/fsync/renameの各段階で失敗を注入して編集する
///     2: io_error・作品バイト不変・一時ファイルなしを確認し、その後の編集が成功することを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn pre_replace_failures_keep_project() {
    for stage in ["open", "write", "flush", "fsync", "rename"] {
        let (work, project, signals) = setup(&format!("pre-{stage}"));
        let before = fs::read(&project).unwrap();
        let fault = format!("{stage}=fail");
        let (code, json) = finish(
            paint(&project, &[], "0", Some(&fault), &signals)
                .spawn()
                .unwrap(),
        );
        assert_eq!(code, 1, "{stage}: {json}");
        assert_eq!(json["error"], "io_error", "{stage}: {json}");
        assert_eq!(fs::read(&project).unwrap(), before, "{stage}");
        assert!(
            leftovers(&work).is_empty(),
            "{stage}: {:?}",
            leftovers(&work)
        );
        assert_recovers(&project, &signals);
    }
}

/// {
///   責務: [dir_sync_failure_is_commit_uncertain: 置換後の同期失敗が、旧ファイル維持を主張せずcommit_uncertainになることを検証する]
///   処理: [
///     1: dir_syncの失敗を注入して編集する
///     2: commit_uncertainで再読込の案内が出て、ファイルは新しい内容に変わっていることを確認する
///     3: 旧ファイルが残るとは仮定しない
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn dir_sync_failure_is_commit_uncertain() {
    let (work, project, signals) = setup("dir-sync");
    let before = fs::read(&project).unwrap();
    let (code, json) = finish(
        paint(&project, &[], "0", Some("dir_sync=fail"), &signals)
            .spawn()
            .unwrap(),
    );
    assert_eq!(code, 1, "{json}");
    assert_eq!(json["error"], "commit_uncertain", "{json}");
    assert!(json["message"].as_str().unwrap().contains("read it again"));
    // 置換は済んでおり、実際に新しい内容になっている。
    assert_ne!(fs::read(&project).unwrap(), before);
    assert!(leftovers(&work).is_empty());
    assert_recovers(&project, &signals);
}

/// {
///   責務: [after_rename_failure_is_commit_uncertain: 置換の直後の失敗が、旧ファイル維持を主張せずcommit_uncertainになることを検証する]
///   処理: [
///     1: after_renameの失敗を注入して編集する
///     2: commit_uncertainで再読込の案内が出て、ファイルは新しい内容に変わっていることを確認する
///     3: 一時ファイルが残らず、次の編集が成功することを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn after_rename_failure_is_commit_uncertain() {
    let (work, project, signals) = setup("after-rename");
    let before = fs::read(&project).unwrap();
    let (code, json) = finish(
        paint(&project, &[], "0", Some("after_rename=fail"), &signals)
            .spawn()
            .unwrap(),
    );
    assert_eq!(code, 1, "{json}");
    assert_eq!(json["error"], "commit_uncertain", "{json}");
    assert!(json["message"].as_str().unwrap().contains("read it again"));
    assert_ne!(fs::read(&project).unwrap(), before);
    assert!(leftovers(&work).is_empty());
    assert_recovers(&project, &signals);
}

/// {
///   責務: [create: project newの引数列でコマンドを作る]
///   処理: [
///     1: 4x4の新規作成の引数を組み立てて起動前のコマンドを返す
///   ]
///   引数: [
///     project: 作成先のパス
///     fault: 障害の指定
///     signals: 合図フォルダ
///   ]
///   戻り値: [起動前のコマンド]
/// }
fn create(project: &str, fault: Option<&str>, signals: &Path) -> Command {
    command(
        &["--json", "-p", project, "project", "new", "--size", "4"],
        fault,
        signals,
    )
}

/// {
///   責務: [new_failures_before_publish_leave_nothing: 新規作成で名前ができる前の失敗が、作品も一時ファイルも残さないことを検証する]
///   処理: [
///     1: open/write/flush/fsync/renameの各段階で失敗を注入して新規作成する
///     2: io_error・作品なし・一時ファイルなしを確認し、再実行が成功することを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn new_failures_before_publish_leave_nothing() {
    for stage in ["open", "write", "flush", "fsync", "rename"] {
        let (work, _, signals) = setup(&format!("new-pre-{stage}"));
        let project = work.join("new.json").to_string_lossy().into_owned();
        let fault = format!("{stage}=fail");
        let (code, json) = finish(create(&project, Some(&fault), &signals).spawn().unwrap());
        assert_eq!(code, 1, "{stage}: {json}");
        assert_eq!(json["error"], "io_error", "{stage}: {json}");
        assert!(!Path::new(&project).exists(), "{stage}");
        assert!(
            leftovers(&work).is_empty(),
            "{stage}: {:?}",
            leftovers(&work)
        );
        let (code, json) = finish(create(&project, None, &signals).spawn().unwrap());
        assert_eq!(code, 0, "{stage}: {json}");
        assert_recovers(&project, &signals);
    }
}

/// {
///   責務: [new_failures_after_publish_are_commit_uncertain: 新規作成で名前ができた後の失敗がcommit_uncertainになることを検証する]
///   処理: [
///     1: after_rename/dir_syncの失敗を注入して新規作成する
///     2: commit_uncertainで、作品は作られて読め、一時ファイルが残らないことを確認する
///     3: 再実行は既存の作品を置き換えずfile_existsになることを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn new_failures_after_publish_are_commit_uncertain() {
    for stage in ["after_rename", "dir_sync"] {
        let (work, _, signals) = setup(&format!("new-post-{stage}"));
        let project = work.join("new.json").to_string_lossy().into_owned();
        let fault = format!("{stage}=fail");
        let (code, json) = finish(create(&project, Some(&fault), &signals).spawn().unwrap());
        assert_eq!(code, 1, "{stage}: {json}");
        assert_eq!(json["error"], "commit_uncertain", "{stage}: {json}");
        assert!(leftovers(&work).is_empty(), "{stage}");
        let before = fs::read(&project).unwrap();
        let (code, json) = finish(create(&project, None, &signals).spawn().unwrap());
        assert_eq!(code, 1, "{stage}: {json}");
        assert_eq!(json["error"], "file_exists", "{stage}: {json}");
        assert_eq!(fs::read(&project).unwrap(), before, "{stage}");
        assert_recovers(&project, &signals);
    }
}

/// {
///   責務: [kill_during_new_leaves_nothing_or_valid_project: 新規作成の各段階で強制終了しても、作品は無いか読める完全なものになることを検証する]
///   処理: [
///     1: 各段階で停止させ、停止の合図を待ってから強制終了する
///     2: 名前ができる前なら作品が無く、再実行が成功することを確認する
///     3: 名前ができた後（一時ファイル削除後）なら作品が読め、次の編集が成功することを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
///   補足: [名前の作成と一時ファイル削除の間の強制終了は、interrupted_create_does_not_block_next_editで検証する]
/// }
#[test]
fn kill_during_new_leaves_nothing_or_valid_project() {
    for (stage, published) in [
        ("open", false),
        ("write", false),
        ("flush", false),
        ("fsync", false),
        ("rename", false),
        ("after_rename", true),
        ("dir_sync", true),
    ] {
        let (work, _, signals) = setup(&format!("new-kill-{stage}"));
        let project = work.join("new.json").to_string_lossy().into_owned();
        let fault = format!("{stage}=pause");
        let mut child = create(&project, Some(&fault), &signals).spawn().unwrap();
        wait_for(&signals.join(format!("{stage}.reached")));
        child.kill().unwrap();
        let _ = child.wait();
        assert_eq!(Path::new(&project).exists(), published, "{stage}");
        if !published {
            let (code, json) = finish(create(&project, None, &signals).spawn().unwrap());
            assert_eq!(code, 0, "{stage}: {json}");
        }
        assert_recovers(&project, &signals);
    }
}

/// {
///   責務: [temporary_name_collision_does_not_touch_existing_file: 一時名が既存ファイルと衝突しても、既存ファイルを壊さず保存できることを検証する]
///   処理: [
///     1: 最初の一時名を固定にする注入で、その名前のファイルとシンボリックリンクでない通常ファイルを先に置く
///     2: 編集が成功し、先に置いたファイルの内容が変わらないことを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn temporary_name_collision_does_not_touch_existing_file() {
    let (work, project, signals) = setup("collision");
    let squatter = work.join(".art.json.collide.tmp");
    fs::write(&squatter, b"keep me").unwrap();
    let (code, json) = finish(
        paint(&project, &[], "0", Some("tmp_collision=fixed"), &signals)
            .spawn()
            .unwrap(),
    );
    assert_eq!(code, 0, "{json}");
    assert_eq!(fs::read(&squatter).unwrap(), b"keep me");
    let (_, json) = cli(&["--json", "-p", &project, "status"], &signals);
    assert_eq!(json["result"]["layers"].as_array().map(Vec::len), Some(1));
}

/// {
///   責務: [kill_at_each_stage_leaves_valid_project: 保存の各段階で強制終了しても作品が読め、ロックが残らないことを検証する]
///   処理: [
///     1: open/write/flush/fsync/rename/after_rename/dir_syncの各段階で停止させ、停止の合図を待ってから強制終了する
///     2: 置換前の段階では作品が旧バイトのまま、置換後の段階では新しい内容であることを確認する
///     3: どの段階でも作品が読め、次の編集がロック待ちにならず成功することを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn kill_at_each_stage_leaves_valid_project() {
    for (stage, replaced) in [
        ("open", false),
        ("write", false),
        ("flush", false),
        ("fsync", false),
        ("rename", false),
        ("after_rename", true),
        ("dir_sync", true),
    ] {
        let (_work, project, signals) = setup(&format!("kill-{stage}"));
        let before = fs::read(&project).unwrap();
        let fault = format!("{stage}=pause");
        let mut child = paint(&project, &[], "0", Some(&fault), &signals)
            .spawn()
            .unwrap();
        wait_for(&signals.join(format!("{stage}.reached")));
        child.kill().unwrap();
        let _ = child.wait();
        let after = fs::read(&project).unwrap();
        if replaced {
            assert_ne!(after, before, "{stage}");
        } else {
            assert_eq!(after, before, "{stage}");
        }
        assert_recovers(&project, &signals);
    }
}

/// {
///   責務: [interrupted_create_does_not_block_next_edit: 新規作成が最終名を張った直後に中断されても、次の編集が成功することを検証する]
///   処理: [
///     1: 新規作成を最終名のリンクの直後で止め、合図を待ってから強制終了する
///     2: 一時名が残っていること（リンク数が2のままであること）を確認する
///     3: 次の編集がunsafe_pathにならず成功することを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
///   補足: [Unix専用。Windowsの一時リンクの掃除は未実装で、安全側の拒否のままになるため実行しない（Issueで追跡）]
/// }
#[cfg(unix)]
#[test]
fn interrupted_create_does_not_block_next_edit() {
    let folder = Path::new(env!("CARGO_TARGET_TMPDIR")).join("fault-interrupted-create");
    let _ = fs::remove_dir_all(&folder);
    let signals = folder.join("signals");
    let work = folder.join("work");
    fs::create_dir_all(&signals).unwrap();
    fs::create_dir_all(&work).unwrap();
    let project = work.join("art.json").to_string_lossy().into_owned();
    let mut child = command(
        &["--json", "-p", &project, "project", "new", "--size", "4"],
        Some("after_link=pause"),
        &signals,
    )
    .spawn()
    .unwrap();
    wait_for(&signals.join("after_link.reached"));
    child.kill().unwrap();
    let _ = child.wait();
    assert_eq!(leftovers(&work).len(), 1, "{:?}", leftovers(&work));
    assert_recovers(&project, &signals);
}

/// {
///   責務: [held_lock_blocks_second_process_then_sequences: 保存の途中で止めた1つ目が、2つ目をロックで締め出し、再開後に順次適用されることを検証する]
///   処理: [
///     1: 1つ目をrenameの直前で止め、合図を待つ
///     2: 2つ目が待ち時間0でproject_busyになり、作品が変わらないことを確認する
///     3: 長く待つ2つ目を起動し、1つ目を再開して両方成功し、2画素とも塗られていることを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn held_lock_blocks_second_process_then_sequences() {
    let (_work, project, signals) = setup("sequence");
    let before = fs::read(&project).unwrap();
    let first = paint(&project, &[], "0", Some("rename=pause"), &signals)
        .spawn()
        .unwrap();
    wait_for(&signals.join("rename.reached"));
    let (code, json) = finish(
        paint(&project, &["--lock-timeout-ms", "0"], "1", None, &signals)
            .spawn()
            .unwrap(),
    );
    assert_eq!(code, 1, "{json}");
    assert_eq!(json["error"], "project_busy", "{json}");
    assert_eq!(fs::read(&project).unwrap(), before);
    let second = paint(
        &project,
        &["--lock-timeout-ms", "60000"],
        "1",
        None,
        &signals,
    )
    .spawn()
    .unwrap();
    fs::write(signals.join("rename.go"), b"").unwrap();
    let (code, json) = finish(first);
    assert_eq!(code, 0, "{json}");
    let (code, json) = finish(second);
    assert_eq!(code, 0, "{json}");
    for x in ["0", "1"] {
        let (code, json) = cli(
            &["--json", "-p", &project, "pixel", "sample", x, "0"],
            &signals,
        );
        assert_eq!(code, 0, "{json}");
        assert!(
            json.to_string().to_lowercase().contains("ff0000"),
            "pixel {x} was lost: {json}"
        );
    }
}

/// {
///   責務: [waiting_process_with_stale_revision_conflicts: ロック待ちの間に別プロセスが保存すると、待った側がrevision_conflictになり何も保存しないことを検証する]
///   処理: [
///     1: 現在のrevisionを控え、1つ目をrenameの直前で止める
///     2: 控えたrevisionを付けた2つ目を長い待ち時間で起動し、1つ目を再開する
///     3: 1つ目は成功、2つ目はrevision_conflictで、作品は1つ目の結果のままであることを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn waiting_process_with_stale_revision_conflicts() {
    let (_work, project, signals) = setup("stale-wait");
    let (_, status) = cli(&["--json", "-p", &project, "status"], &signals);
    let revision = status["result"]["revision"].as_str().unwrap().to_string();
    let first = paint(&project, &[], "0", Some("rename=pause"), &signals)
        .spawn()
        .unwrap();
    wait_for(&signals.join("rename.reached"));
    let second = paint(
        &project,
        &["--lock-timeout-ms", "60000", "--if-revision", &revision],
        "1",
        None,
        &signals,
    )
    .spawn()
    .unwrap();
    fs::write(signals.join("rename.go"), b"").unwrap();
    let (code, json) = finish(first);
    assert_eq!(code, 0, "{json}");
    let after_first = fs::read(&project).unwrap();
    let (code, json) = finish(second);
    assert_eq!(code, 1, "{json}");
    assert_eq!(json["error"], "revision_conflict", "{json}");
    assert_eq!(fs::read(&project).unwrap(), after_first);
}
