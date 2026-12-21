//! 複数プロセスが同じパレットファイルへ同時に保存・削除しても、更新が失われないことを確かめる。
//! 子プロセスは、このテスト自身の実行ファイルを環境変数付きで起動して作る。

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Child, Command};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use hyper_dot_core::palette_store::{
    PaletteStoreError, delete_palette, load_palettes, save_palette, save_palette_with_timeout,
};

const ENV_PATH: &str = "PALETTE_TEST_PATH";
const ENV_NAME: &str = "PALETTE_TEST_NAME";
const ENV_GO: &str = "PALETTE_TEST_GO";
const ENV_MODE: &str = "PALETTE_TEST_MODE";
const CHILD_TEST: &str = "child_worker";
const RED: [u8; 3] = [255, 0, 0];

/// {
///   責務: [unique_dir: テストごとに衝突しない一時フォルダを作る]
///   処理: [プロセスID・時刻・目印でフォルダ名を作って作成する]
///   引数: [label: 名前に入れる目印]
///   戻り値: [作ったフォルダのパス]
/// }
fn unique_dir(label: &str) -> PathBuf {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_nanos();
    let dir = std::env::temp_dir().join(format!(
        "dot_editor_palette_conc_{label}_{}_{nanos}",
        std::process::id()
    ));
    fs::create_dir_all(&dir).unwrap();
    dir
}

/// {
///   責務: [spawn_child: 開始合図を待つ子プロセスを起動する]
///   処理: [自分自身を、子用テストだけ実行する引数と環境変数付きで起動する]
///   引数: [path: パレットファイル, name: 操作する名前, go: 開始合図のファイル, mode: save か delete]
///   戻り値: [子プロセス]
/// }
fn spawn_child(path: &Path, name: &str, go: &Path, mode: &str) -> Child {
    Command::new(std::env::current_exe().unwrap())
        .args(["--exact", CHILD_TEST, "--nocapture", "--test-threads=1"])
        .env(ENV_PATH, path)
        .env(ENV_NAME, name)
        .env(ENV_GO, go)
        .env(ENV_MODE, mode)
        .spawn()
        .unwrap()
}

/// {
///   責務: [child_worker: 子プロセスとして、合図を待って保存か削除を1回行う。holdではロックを握ったまま待つ]
///   処理: [
///     1: 環境変数が無ければ何もしない
///     2: holdなら、ロック用ファイルを握って準備完了の印（GOのパス）を作り、長く待つ
///     3: それ以外は合図のファイルが現れたら保存か削除を1回行う
///   ]
///   引数: [なし]
///   戻り値: [なし。操作に失敗したらpanicして終了コードを非0にする]
/// }
#[test]
fn child_worker() {
    let Ok(path) = std::env::var(ENV_PATH) else {
        return;
    };
    let name = std::env::var(ENV_NAME).unwrap();
    let go = std::env::var(ENV_GO).unwrap();
    let mode = std::env::var(ENV_MODE).unwrap();
    if mode == "hold" {
        let sidecar = Path::new(&path).with_file_name(".palettes.json.lock");
        let holder = fs::OpenOptions::new()
            .create(true)
            .truncate(false)
            .write(true)
            .open(sidecar)
            .unwrap();
        holder.lock().unwrap();
        fs::write(&go, b"ready").unwrap();
        std::thread::sleep(Duration::from_secs(60));
        return;
    }
    let deadline = Instant::now() + Duration::from_secs(30);
    while !Path::new(&go).exists() {
        assert!(Instant::now() < deadline, "開始合図が来ません");
        std::hint::spin_loop();
    }
    if mode == "delete" {
        delete_palette(Path::new(&path), &name).unwrap();
    } else {
        save_palette(Path::new(&path), &name, &[RED], false).unwrap();
    }
}

/// {
///   責務: [run_children: 子プロセスを全部起動して同時に開始させ、全員の成功を確かめる]
///   処理: [起動後に合図ファイルを作り、全員の終了コードを調べる]
///   引数: [path: パレットファイル, jobs: (名前, モード)の並び, dir: 作業フォルダ]
///   戻り値: [なし]
/// }
fn run_children(path: &Path, jobs: &[(String, &str)], dir: &Path) {
    let go = dir.join("go");
    let mut children: Vec<Child> = jobs
        .iter()
        .map(|(name, mode)| spawn_child(path, name, &go, mode))
        .collect();
    fs::write(&go, b"go").unwrap();
    for child in &mut children {
        assert!(child.wait().unwrap().success(), "子プロセスが失敗しました");
    }
}

/// {
///   責務: [concurrent_adds_from_many_processes_all_survive: 8プロセスが異なる名前を同時に追加しても全部残る]
///   処理: [子プロセスまたはロック保持者を使って状況を作り、結果の一覧とファイルを確かめる]
///   引数: [なし]
///   戻り値: [なし。食い違えばpanicする]
/// }
#[test]
fn concurrent_adds_from_many_processes_all_survive() {
    let dir = unique_dir("add");
    let path = dir.join("palettes.json");
    let jobs: Vec<(String, &str)> = (0..8).map(|i| (format!("p{i}"), "save")).collect();
    run_children(&path, &jobs, &dir);
    let mut names: Vec<String> = load_palettes(&path)
        .unwrap()
        .into_iter()
        .map(|palette| palette.name)
        .collect();
    names.sort();
    let expected: Vec<String> = (0..8).map(|i| format!("p{i}")).collect();
    assert_eq!(names, expected);
    let _ = fs::remove_dir_all(&dir);
}

/// {
///   責務: [concurrent_add_and_delete_both_apply: 追加と削除を同時に行っても双方の結果が残る]
///   処理: [子プロセスまたはロック保持者を使って状況を作り、結果の一覧とファイルを確かめる]
///   引数: [なし]
///   戻り値: [なし。食い違えばpanicする]
/// }
#[test]
fn concurrent_add_and_delete_both_apply() {
    let dir = unique_dir("mix");
    let path = dir.join("palettes.json");
    for i in 0..4 {
        save_palette(&path, &format!("old{i}"), &[RED], false).unwrap();
    }
    let mut jobs: Vec<(String, &str)> = (0..4).map(|i| (format!("old{i}"), "delete")).collect();
    jobs.extend((0..4).map(|i| (format!("new{i}"), "save")));
    run_children(&path, &jobs, &dir);
    let mut names: Vec<String> = load_palettes(&path)
        .unwrap()
        .into_iter()
        .map(|palette| palette.name)
        .collect();
    names.sort();
    let expected: Vec<String> = (0..4).map(|i| format!("new{i}")).collect();
    assert_eq!(names, expected);
    let _ = fs::remove_dir_all(&dir);
}

/// {
///   責務: [lock_timeout_reports_busy_and_keeps_file: 他者がロックを持つ間は期限でBusyになり、ファイルを変えない]
///   処理: [子プロセスまたはロック保持者を使って状況を作り、結果の一覧とファイルを確かめる]
///   引数: [なし]
///   戻り値: [なし。食い違えばpanicする]
/// }
#[test]
fn lock_timeout_reports_busy_and_keeps_file() {
    let dir = unique_dir("busy");
    let path = dir.join("palettes.json");
    save_palette(&path, "keep", &[RED], false).unwrap();
    let before = fs::read(&path).unwrap();
    let holder = fs::OpenOptions::new()
        .create(true)
        .truncate(false)
        .write(true)
        .open(dir.join(".palettes.json.lock"))
        .unwrap();
    holder.lock().unwrap();
    let result =
        save_palette_with_timeout(&path, "other", &[RED], false, Duration::from_millis(100));
    assert!(
        matches!(result, Err(PaletteStoreError::Busy(_))),
        "{result:?}"
    );
    assert_eq!(fs::read(&path).unwrap(), before);
    drop(holder);
    save_palette(&path, "other", &[RED], false).unwrap();
    let _ = fs::remove_dir_all(&dir);
}

/// {
///   責務: [killed_lock_holder_releases_lock: ロックを握ったまま殺されたプロセスの後も、保存が行えることを確かめる]
///   処理: [子プロセスでロックを握らせ、取れないことを確かめてから子を殺し、保存できて内容が正しいことを確かめる]
///   引数: [なし]
///   戻り値: [なし。食い違えばpanicする]
/// }
#[test]
fn killed_lock_holder_releases_lock() {
    let dir = unique_dir("kill");
    let path = dir.join("palettes.json");
    save_palette(&path, "keep", &[RED], false).unwrap();
    let ready = dir.join("ready");
    let mut holder = spawn_child(&path, "unused", &ready, "hold");
    let deadline = Instant::now() + Duration::from_secs(10);
    while !ready.exists() {
        assert!(Instant::now() < deadline, "子プロセスがロックを取れません");
        std::thread::sleep(Duration::from_millis(10));
    }
    let blocked =
        save_palette_with_timeout(&path, "other", &[RED], false, Duration::from_millis(100));
    assert!(
        matches!(blocked, Err(PaletteStoreError::Busy(_))),
        "{blocked:?}"
    );
    holder.kill().unwrap();
    holder.wait().unwrap();
    save_palette(&path, "after", &[RED], false).unwrap();
    let mut names: Vec<String> = load_palettes(&path)
        .unwrap()
        .into_iter()
        .map(|palette| palette.name)
        .collect();
    names.sort();
    assert_eq!(names, vec!["after".to_owned(), "keep".to_owned()]);
    let _ = fs::remove_dir_all(&dir);
}
