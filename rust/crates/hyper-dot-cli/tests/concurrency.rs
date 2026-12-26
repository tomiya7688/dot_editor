//! Concurrent-edit protection: revisions, locking and non-clobbering creation, via real processes.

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
    let path = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("concurrency-{name}"));
    let _ = fs::remove_dir_all(&path);
    fs::create_dir_all(&path).unwrap();
    path
}

/// {
///   責務: [new_project: 新しい16x16のプロジェクトを作り、パスを返す]
///   処理: [
///     1: project newを実行して成功を確認する
///   ]
///   引数: [
///     folder: 作業フォルダ
///   ]
///   戻り値: [プロジェクトのパス]
/// }
fn new_project(folder: &Path) -> String {
    let project = folder.join("art.json").to_string_lossy().into_owned();
    let (code, _) = cli(&["--json", "-p", &project, "project", "new", "--size", "16"]);
    assert_eq!(code, 0);
    project
}

/// {
///   責務: [revision_of_status: statusが返すrevisionを取り出す]
///   処理: [
///     1: status --jsonを実行し、resultのrevisionを読む
///   ]
///   引数: [
///     project: プロジェクトのパス
///   ]
///   戻り値: [revisionの文字列]
/// }
fn revision_of_status(project: &str) -> String {
    let (code, json) = cli(&["--json", "-p", project, "status"]);
    assert_eq!(code, 0);
    json["result"]["revision"]
        .as_str()
        .expect("revision")
        .to_owned()
}

/// {
///   責務: [status_reports_revision_and_edits_change_it: revisionの形と、編集で変わることを検証する]
///   処理: [
///     1: statusとproject infoが同じ書式のrevisionを返すことを確認する
///     2: 塗ると保存後のrevisionが結果とstatusの両方で新しい値になることを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn status_reports_revision_and_edits_change_it() {
    let project = new_project(&workspace("revision"));
    let before = revision_of_status(&project);
    assert!(before.starts_with("sha256:") && before.len() == 71);
    let (_, info) = cli(&["--json", "-p", &project, "project", "info"]);
    assert_eq!(info["result"]["revision"], before.as_str());
    let (code, painted) = cli(&[
        "--json", "-p", &project, "pixel", "paint", "1", "1", "#FF0000",
    ]);
    assert_eq!(code, 0);
    let after = revision_of_status(&project);
    assert_ne!(after, before);
    assert_eq!(painted["result"]["revision"], after.as_str());
}

/// {
///   責務: [stale_revision_conflicts_and_saves_nothing: 古いrevisionでは編集も保存もされないことを検証する]
///   処理: [
///     1: 別の編集で作品を進めた後、古いrevisionを付けた編集を実行する
///     2: revision_conflictで失敗し、ファイルが変わっていないことを確認する
///     3: 現在のrevisionを付けた編集は成功することを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn stale_revision_conflicts_and_saves_nothing() {
    let project = new_project(&workspace("stale"));
    let stale = revision_of_status(&project);
    cli(&["-p", &project, "pixel", "paint", "0", "0", "#00FF00"]);
    let bytes = fs::read(&project).unwrap();
    let (code, json) = cli(&[
        "--json",
        "-p",
        &project,
        "--if-revision",
        &stale,
        "pixel",
        "paint",
        "2",
        "2",
        "#0000FF",
    ]);
    assert_eq!(code, 1);
    assert_eq!(json["error"], "revision_conflict");
    assert_eq!(fs::read(&project).unwrap(), bytes);
    let current = revision_of_status(&project);
    let (code, _) = cli(&[
        "--json",
        "-p",
        &project,
        "--if-revision",
        &current,
        "pixel",
        "paint",
        "2",
        "2",
        "#0000FF",
    ]);
    assert_eq!(code, 0);
}

/// {
///   責務: [bad_or_missing_revision_cases: 不正な表記は使い方の誤り、存在しないファイルへの期待は競合になることを検証する]
///   処理: [
///     1: 形式の誤ったrevisionと範囲外のロック待ちが終了値2になることを確認する
///     2: 存在しない作品に既存のrevisionを要求するとrevision_conflictになることを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn bad_or_missing_revision_cases() {
    let folder = workspace("bad");
    let project = new_project(&folder);
    let (code, _) = cli(&[
        "--json",
        "-p",
        &project,
        "--if-revision",
        "sha256:xyz",
        "status",
    ]);
    assert_eq!(code, 2);
    let (code, _) = cli(&[
        "--json",
        "-p",
        &project,
        "--lock-timeout-ms",
        "60001",
        "status",
    ]);
    assert_eq!(code, 2);
    let missing = folder.join("missing.json").to_string_lossy().into_owned();
    let revision = revision_of_status(&project);
    let (code, json) = cli(&[
        "--json",
        "-p",
        &missing,
        "--if-revision",
        &revision,
        "pixel",
        "paint",
        "0",
        "0",
        "#FF0000",
    ]);
    assert_eq!(code, 1);
    assert_eq!(json["error"], "revision_conflict");
}

/// {
///   責務: [parallel_edits_are_all_applied: 同時に起動した編集がどれも失われないことを検証する]
///   処理: [
///     1: 16個のプロセスが別々の画素を同時に塗る。ロックの順番待ちは公平でなく、負荷の高い
///        CIでは保存の同期が遅れて既定の5秒を超えるため、待ち時間は指定できる最大値にする
///     2: すべて成功し（失敗時は応答を表示する）、16画素すべてが塗られていることを確認する
///     3: 一時ファイルが残っていないことを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn parallel_edits_are_all_applied() {
    let folder = workspace("parallel");
    let project = new_project(&folder);
    let handles: Vec<_> = (0..16)
        .map(|x| {
            let project = project.clone();
            thread::spawn(move || {
                cli(&[
                    "--json",
                    "--lock-timeout-ms",
                    "60000",
                    "-p",
                    &project,
                    "pixel",
                    "paint",
                    &x.to_string(),
                    "0",
                    "#FF0000",
                ])
            })
        })
        .collect();
    for handle in handles {
        let (code, json) = handle.join().unwrap();
        assert_eq!(code, 0, "{json}");
    }
    for x in 0..16 {
        let (_, json) = cli(&[
            "--json",
            "-p",
            &project,
            "pixel",
            "sample",
            &x.to_string(),
            "0",
        ]);
        assert!(
            json.to_string().to_lowercase().contains("ff0000"),
            "pixel {x} was lost: {json}"
        );
    }
    let leftovers: Vec<_> = fs::read_dir(&folder)
        .unwrap()
        .map(|entry| entry.unwrap().file_name().to_string_lossy().into_owned())
        .filter(|name| name.ends_with(".tmp"))
        .collect();
    assert!(leftovers.is_empty(), "{leftovers:?}");
}

/// {
///   責務: [concurrent_new_never_replaces: 同時の新規作成でちょうど1つだけが成功することを検証する]
///   処理: [
///     1: 8個のプロセスが同じ名前で--forceなしのproject newを同時に実行する
///     2: 成功が1件、残りがfile_existsであることを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn concurrent_new_never_replaces() {
    let folder = workspace("race-new");
    let project = folder.join("art.json").to_string_lossy().into_owned();
    let handles: Vec<_> = (0..8)
        .map(|_| {
            let project = project.clone();
            thread::spawn(move || cli(&["--json", "-p", &project, "project", "new", "--size", "4"]))
        })
        .collect();
    let results: Vec<_> = handles
        .into_iter()
        .map(|handle| handle.join().unwrap())
        .collect();
    assert_eq!(results.iter().filter(|(code, _)| *code == 0).count(), 1);
    for (code, json) in &results {
        if *code != 0 {
            assert_eq!(json["error"], "file_exists");
        }
    }
}

/// {
///   責務: [busy_lock_and_dry_run: 他者がロック中なら待って失敗し、dry-runは何も作らないことを検証する]
///   処理: [
///     1: テスト自身がsidecarのロックを握り、短い待ち時間の編集がproject_busyになることを確認する
///     2: ロックを握ったままでもdry-runは成功し、作品を変えないことを確認する
///     3: ロックを離すと編集が成功することを確認する
///     4: ロックのないフォルダでdry-runがsidecarや一時ファイルを作らないことを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn busy_lock_and_dry_run() {
    let folder = workspace("busy");
    let project = new_project(&folder);
    let sidecar = fs::canonicalize(&folder).unwrap().join(".art.json.lock");
    let holder = OpenOptions::new()
        .create(true)
        .write(true)
        .truncate(false)
        .open(&sidecar)
        .unwrap();
    holder.lock().unwrap();
    let bytes = fs::read(&project).unwrap();
    let (code, json) = cli(&[
        "--json",
        "-p",
        &project,
        "--lock-timeout-ms",
        "100",
        "pixel",
        "paint",
        "0",
        "0",
        "#FF0000",
    ]);
    assert_eq!((code, json["error"].as_str()), (1, Some("project_busy")));
    let (code, _) = cli(&[
        "--json",
        "-p",
        &project,
        "--dry-run",
        "pixel",
        "paint",
        "0",
        "0",
        "#FF0000",
    ]);
    assert_eq!(code, 0);
    assert_eq!(fs::read(&project).unwrap(), bytes);
    drop(holder);
    thread::sleep(Duration::from_millis(50));
    let (code, _) = cli(&[
        "--json", "-p", &project, "pixel", "paint", "0", "0", "#FF0000",
    ]);
    assert_eq!(code, 0);

    let quiet = workspace("quiet");
    let project = new_project(&quiet);
    let before: Vec<_> = fs::read_dir(&quiet)
        .unwrap()
        .map(|e| e.unwrap().file_name())
        .collect();
    cli(&[
        "--json",
        "-p",
        &project,
        "--dry-run",
        "pixel",
        "paint",
        "1",
        "1",
        "#FF0000",
    ]);
    let mut after: Vec<_> = fs::read_dir(&quiet)
        .unwrap()
        .map(|e| e.unwrap().file_name())
        .collect();
    let mut expected = before;
    expected.sort();
    after.sort();
    assert_eq!(after, expected);
}

/// {
///   責務: [export_to_an_alias_of_the_project_is_rejected: 別の書き方で同じ作品ファイルへの書き出しを拒否することを検証する]
///   処理: [
///     1: ./を含む別名のパスへPNGを書き出そうとする
///     2: invalid_outputで失敗し、作品が変わっていないことを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn export_to_an_alias_of_the_project_is_rejected() {
    let folder = workspace("alias");
    let project = new_project(&folder);
    let bytes = fs::read(&project).unwrap();
    let alias = folder
        .join(".")
        .join("art.json")
        .to_string_lossy()
        .into_owned();
    let (code, json) = cli(&["--json", "-p", &project, "export", "render", "-o", &alias]);
    assert_eq!((code, json["error"].as_str()), (1, Some("invalid_output")));
    assert_eq!(fs::read(&project).unwrap(), bytes);
}

/// {
///   責務: [export_to_a_differently_cased_name_of_the_project_is_rejected: 大文字小文字を区別しないファイルシステムで、綴りの違う同じファイルへの書出しが作品を壊さないことを検証する]
///   処理: [
///     1: 大文字だけ変えた名前が同じファイルを指すか調べ、区別するファイルシステムなら何もしない
///     2: 区別しない場合、その名前へのPNG書出しがinvalid_outputで失敗することを確認する
///     3: 作品のバイト列が変わっていないことを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn export_to_a_differently_cased_name_of_the_project_is_rejected() {
    let folder = workspace("case-alias");
    let project = new_project(&folder);
    let bytes = fs::read(&project).unwrap();
    let shouty = folder.join("ART.JSON");
    if !shouty.exists() {
        // 大文字小文字を区別するファイルシステムでは別のファイルなので、この条件は起きない
        return;
    }
    let (code, json) = cli(&[
        "--json",
        "-p",
        &project,
        "export",
        "render",
        "-o",
        &shouty.to_string_lossy(),
    ]);
    assert_eq!(
        (code, json["error"].as_str()),
        (1, Some("invalid_output")),
        "{json}"
    );
    assert_eq!(fs::read(&project).unwrap(), bytes);
}

/// {
///   責務: [same_revision_race_has_one_winner: 同じrevisionを前提にした同時編集で、更新が失われないことを検証する]
///   処理: [
///     1: 現在のrevisionを控え、2つの実プロセスが同じrevisionを条件に別の色を塗る
///     2: 成功は1つだけで、もう一方はrevision_conflictになることを確認する
///     3: 保存後のrevisionが成功した側の結果と一致することを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn same_revision_race_has_one_winner() {
    let project = new_project(&workspace("race"));
    let revision = revision_of_status(&project);
    let handles: Vec<_> = ["#FF0000", "#00FF00"]
        .into_iter()
        .map(|color| {
            let project = project.clone();
            let revision = revision.clone();
            thread::spawn(move || {
                cli(&[
                    "--json",
                    "-p",
                    &project,
                    "--if-revision",
                    &revision,
                    "pixel",
                    "paint",
                    "2",
                    "2",
                    color,
                ])
            })
        })
        .collect();
    let results: Vec<_> = handles.into_iter().map(|h| h.join().unwrap()).collect();
    let winners: Vec<_> = results.iter().filter(|(code, _)| *code == 0).collect();
    assert_eq!(winners.len(), 1, "exactly one writer wins: {results:?}");
    for (code, json) in &results {
        if *code != 0 {
            assert_eq!(json["error"], "revision_conflict");
        }
    }
    assert_eq!(
        revision_of_status(&project),
        winners[0].1["result"]["revision"].as_str().unwrap()
    );
}

/// {
///   責務: [stale_temporary_files_do_not_break_saving: 残骸の一時ファイルがあっても保存が成功し、作品が壊れないことを検証する]
///   処理: [
///     1: 作品と同じフォルダに、一時ファイル名の形をした残骸を置く
///     2: 編集が成功し、残骸が無関係のまま残り、作品が読めることを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn stale_temporary_files_do_not_break_saving() {
    let folder = workspace("stale-tmp");
    let project = new_project(&folder);
    let stale = folder.join(".art.json.1.1.1.tmp");
    fs::write(&stale, b"leftover").unwrap();
    let (code, _) = cli(&[
        "--json", "-p", &project, "pixel", "paint", "3", "3", "#0000FF",
    ]);
    assert_eq!(code, 0);
    assert_eq!(fs::read(&stale).unwrap(), b"leftover");
    assert_eq!(cli(&["--json", "-p", &project, "status"]).0, 0);
}

/// {
///   責務: [dry_run_keeps_modification_time: dry-runが作品の更新日時を変えないことを検証する]
///   処理: [
///     1: 作品の更新日時を控え、dry-runの編集を実行する
///     2: 成功し、更新日時と内容が変わっていないことを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn dry_run_keeps_modification_time() {
    let project = new_project(&workspace("dry-mtime"));
    let before = fs::metadata(&project).unwrap().modified().unwrap();
    let bytes = fs::read(&project).unwrap();
    // 更新日時の粒度より長く待ち、書き込みがあれば必ず差が出るようにする
    thread::sleep(Duration::from_millis(1100));
    let (code, _) = cli(&[
        "--json",
        "-p",
        &project,
        "--dry-run",
        "pixel",
        "paint",
        "1",
        "1",
        "#FF0000",
    ]);
    assert_eq!(code, 0);
    assert_eq!(fs::metadata(&project).unwrap().modified().unwrap(), before);
    assert_eq!(fs::read(&project).unwrap(), bytes);
}

/// {
///   責務: [replace_failure_keeps_project_and_cleans_temporary: 置換前の失敗で作品が変わらず、一時ファイルが残らないことを検証する]
///   処理: [
///     1: Windowsでは作品を削除共有なしで開き続け、置換(rename)を実際に失敗させる
///     2: 編集がio_errorで失敗し、作品のバイト列が変わっていないことを確認する
///     3: 失敗後に一時ファイルが残っていないことを確認する
///     4: 開いたハンドルを閉じると、同じ編集が成功することを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる。Windows以外では何もしない]
/// }
#[cfg(windows)]
#[test]
fn replace_failure_keeps_project_and_cleans_temporary() {
    use std::os::windows::fs::OpenOptionsExt;

    let folder = workspace("replace-fail");
    let project = new_project(&folder);
    let bytes = fs::read(&project).unwrap();
    // FILE_SHARE_READ(1)だけを許可し、削除・置換を拒否させる
    let holder = OpenOptions::new()
        .read(true)
        .share_mode(1)
        .open(&project)
        .unwrap();
    let (code, json) = cli(&[
        "--json", "-p", &project, "pixel", "paint", "0", "0", "#FF0000",
    ]);
    assert_eq!((code, json["error"].as_str()), (1, Some("io_error")));
    assert_eq!(fs::read(&project).unwrap(), bytes);
    let leftovers: Vec<_> = fs::read_dir(&folder)
        .unwrap()
        .map(|e| e.unwrap().file_name().to_string_lossy().into_owned())
        .filter(|name| name.ends_with(".tmp"))
        .collect();
    assert!(
        leftovers.is_empty(),
        "temporary files remain: {leftovers:?}"
    );
    drop(holder);
    let (code, _) = cli(&[
        "--json", "-p", &project, "pixel", "paint", "0", "0", "#FF0000",
    ]);
    assert_eq!(code, 0);
}

/// {
///   責務: [unwritable_folder_fails_before_writing_and_keeps_project: 作品の置き場に書けない時、書込前に失敗して作品が変わらないことを検証する]
///   処理: [
///     1: Unixで作品のフォルダを読み取り専用にする(root等で書けてしまう環境では何もしない)
///     2: 編集がio_errorで失敗し、作品のバイト列が変わらないことを確認する
///     3: 権限を戻したあと、一時ファイルが残っていないことと、同じ編集が成功することを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる。Unix以外では何もしない]
/// }
#[cfg(unix)]
#[test]
fn unwritable_folder_fails_before_writing_and_keeps_project() {
    use std::os::unix::fs::PermissionsExt;

    /// {
    ///   責務: [Restore: スコープを出る時に、読み取り専用にしたフォルダの権限を必ず元に戻す]
    ///   フィールド: [0: 権限を戻すフォルダのパス]
    /// }
    struct Restore(PathBuf);
    impl Drop for Restore {
        /// {
        ///   責務: [drop: フォルダの権限を書込可能へ戻す]
        ///   処理: [0o755を設定する。失敗しても後始末の流れは止めない]
        ///   引数: [self: 権限を戻す対象]
        ///   戻り値: [なし]
        /// }
        fn drop(&mut self) {
            let _ = fs::set_permissions(&self.0, fs::Permissions::from_mode(0o755));
        }
    }

    let folder = workspace("unwritable");
    let project = new_project(&folder);
    let bytes = fs::read(&project).unwrap();
    let restore = Restore(folder.clone());
    fs::set_permissions(&folder, fs::Permissions::from_mode(0o555)).expect("make folder read-only");
    let probe = folder.join("probe");
    if fs::File::create(&probe).is_ok() {
        // 管理者権限などで書けてしまう環境では、この条件を再現できない
        let _ = fs::remove_file(&probe);
        return;
    }
    let (code, json) = cli(&[
        "--json", "-p", &project, "pixel", "paint", "0", "0", "#FF0000",
    ]);
    drop(restore);
    assert_eq!(
        (code, json["error"].as_str()),
        (1, Some("io_error")),
        "{json}"
    );
    assert_eq!(fs::read(&project).unwrap(), bytes);
    let names: Vec<_> = fs::read_dir(&folder)
        .unwrap()
        .map(|e| e.unwrap().file_name().to_string_lossy().into_owned())
        .collect();
    // ロック用の補助ファイルは残ってよい。一時ファイルだけ残っていないことを確認する
    assert!(
        names.iter().all(|name| !name.ends_with(".tmp")),
        "temporary files remain: {names:?}"
    );
    let (code, _) = cli(&[
        "--json", "-p", &project, "pixel", "paint", "0", "0", "#FF0000",
    ]);
    assert_eq!(code, 0);
}

/// {
///   責務: [killed_edits_leave_a_valid_project_and_release_the_lock: 編集中に強制終了しても作品が壊れず、ロックが回収されることを確かめる]
///   処理: [
///     1: 編集プロセスを起動し、0〜数十msの異なる遅延で強制終了する(40回)
///     2: 毎回、statusが成功しrevisionが読めることを確認する
///     3: 最後に通常の編集が成功し、ロック待ちにならないことを確認する
///   ]
///   引数: []
///   戻り値: [なし、不一致ならテストを失敗させる]
/// }
#[test]
fn killed_edits_leave_a_valid_project_and_release_the_lock() {
    let folder = workspace("kill-mid-save");
    let project = new_project(&folder);
    for round in 0..40u64 {
        let color = format!("#{:02X}0000", round + 1);
        let mut child = Command::new(env!("CARGO_BIN_EXE_pixel-cli"))
            .args(["--json", "-p", &project, "pixel", "paint", "1", "1", &color])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .spawn()
            .expect("pixel-cli starts");
        // 起動直後から保存完了後までの様々な時点で止める
        thread::sleep(Duration::from_micros(round * 700));
        let _ = child.kill();
        let _ = child.wait();
        let (code, json) = cli(&["--json", "-p", &project, "status"]);
        assert_eq!(code, 0, "round {round}: project must stay readable: {json}");
        assert!(json["result"]["revision"].is_string());
    }
    let (code, json) = cli(&[
        "--json",
        "-p",
        &project,
        "--lock-timeout-ms",
        "2000",
        "pixel",
        "paint",
        "3",
        "3",
        "#00FF00",
    ]);
    assert_eq!(code, 0, "lock must be reclaimed after kills: {json}");
}
