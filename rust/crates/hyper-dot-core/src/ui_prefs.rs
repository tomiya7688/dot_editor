//! 利用者の画面設定（右側の設定グループの開閉）を、設定フォルダの ui_prefs.json として保存・読込する。
//! 形式と規則は docs/design/gui-usability.md の「5 右側の設定グループを開閉できるようにする」に従い、Python版 `src/ui_prefs.py` と同じ規則にする。

use std::fmt;
use std::fs::{self, File};
use std::io::{ErrorKind, Read, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

use serde_json::Value;

use crate::palette_store::config_dir;
use crate::strict_json::parse_strict_json;

/// 保存形式の名前（`format` の値）。
pub const FORMAT: &str = "dot-editor-ui";
/// 保存形式の版。これ以外は未知の版として読まない。
pub const VERSION: u64 = 1;
/// 設定フォルダの中のファイル名。
pub const FILE_NAME: &str = "ui_prefs.json";
/// ファイルの上限（バイト）。64 KiB（Python版 `src/ui_prefs.py` の MAX_FILE_BYTES と同じ値）。
pub const MAX_FILE_BYTES: u64 = 64 * 1024;

/// 一時ファイル名を一意にするための連番。
static TEMP_COUNTER: AtomicU64 = AtomicU64::new(0);

/// {
///   責務: [GroupsOpen: 右側の設定グループ6個の開閉状態を、固定IDごとに持つ]
///   フィールド: [
///     tools: 描画ツールの開閉（開いていればtrue）,
///     color: 色の開閉,
///     layer: レイヤーの開閉,
///     file: ファイルの開閉,
///     view: 表示の開閉,
///     detail: 細部・解像度の開閉
///   ]
///   副作用: [なし]
///   エラー: [なし]
/// }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct GroupsOpen {
    /// 描画ツールの開閉
    pub tools: bool,
    /// 色の開閉
    pub color: bool,
    /// レイヤーの開閉
    pub layer: bool,
    /// ファイルの開閉
    pub file: bool,
    /// 表示の開閉
    pub view: bool,
    /// 細部・解像度の開閉
    pub detail: bool,
}

impl Default for GroupsOpen {
    /// {
    ///   責務: [default: 既定の開閉を作る（tools・color・layer・file は開く、view・detail は閉じる）]
    ///   処理: [Python版 DEFAULT_GROUPS_OPEN と同じ値を入れる]
    ///   引数: []
    ///   戻り値: [既定の開閉]
    /// }
    fn default() -> Self {
        Self {
            tools: true,
            color: true,
            layer: true,
            file: true,
            view: false,
            detail: false,
        }
    }
}

impl GroupsOpen {
    /// {
    ///   責務: [entries: 固定IDと開閉の組を、画面の並びで返す]
    ///   処理: [6個のIDと開閉の組を、tools・color・layer・file・view・detailの順に並べる]
    ///   引数: [self: 開閉の状態]
    ///   戻り値: [IDと開閉の組の配列]
    /// }
    pub fn entries(&self) -> [(&'static str, bool); 6] {
        [
            ("tools", self.tools),
            ("color", self.color),
            ("layer", self.layer),
            ("file", self.file),
            ("view", self.view),
            ("detail", self.detail),
        ]
    }

    /// {
    ///   責務: [slot_mut: 固定IDに対応する開閉の場所を返す]
    ///   処理: [IDで分岐し、該当するフィールドへの可変参照を返す]
    ///   引数: [id: 固定ID（tools・color・layer・file・view・detail のどれか）]
    ///   戻り値: [該当するフィールドへの可変参照。未知のIDならNone]
    /// }
    fn slot_mut(&mut self, id: &str) -> Option<&mut bool> {
        match id {
            "tools" => Some(&mut self.tools),
            "color" => Some(&mut self.color),
            "layer" => Some(&mut self.layer),
            "file" => Some(&mut self.file),
            "view" => Some(&mut self.view),
            "detail" => Some(&mut self.detail),
            _ => None,
        }
    }
}

/// {
///   責務: [UiPrefsError: 画面設定の読込・保存の失敗を、利用者に出せる説明の種類で表す]
///   フィールド: [
///     InvalidFile: 壊れている・形式が違う・大きすぎる（詳細の文）,
///     UnsupportedVersion: 未知の版（版の値の文字列）,
///     InvalidValue: 開閉の値が真偽値でない（詳細の文）,
///     Io: 読み書きに失敗した（説明の文）
///   ]
///   副作用: [なし]
///   エラー: [なし（この列挙体自体が失敗を表す）]
/// }
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum UiPrefsError {
    InvalidFile(String),
    UnsupportedVersion(String),
    InvalidValue(String),
    Io(String),
}

impl fmt::Display for UiPrefsError {
    /// {
    ///   責務: [fmt: 利用者向けの日本語の説明を書く]
    ///   処理: [種類ごとに詳細の文を添えて書く]
    ///   引数: [formatter: 書き込み先]
    ///   戻り値: [書き込みの結果]
    /// }
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InvalidFile(detail) => {
                write!(formatter, "画面設定ファイルが壊れています: {detail}")
            }
            Self::UnsupportedVersion(version) => write!(formatter, "未知の版です: {version}"),
            Self::InvalidValue(detail) | Self::Io(detail) => write!(formatter, "{detail}"),
        }
    }
}

impl std::error::Error for UiPrefsError {}

/// {
///   責務: [default_ui_prefs_path: 画面設定ファイルの既定の場所を決める]
///   処理: [利用者の設定フォルダ（dot_editor）の直下のui_prefs.jsonにする]
///   引数: []
///   戻り値: [ui_prefs.jsonのパス。ホームの場所が分からなければNone]
/// }
pub fn default_ui_prefs_path() -> Option<PathBuf> {
    Some(config_dir()?.join(FILE_NAME))
}

/// {
///   責務: [parse_ui_prefs: 画面設定ファイルの文字列を検証し、開閉の状態にする]
///   処理: [
///     1: 厳格なJSONとして読み、キーの過不足と形式名を確かめる
///     2: 版が1でなければ未知の版として拒否する
///     3: groups_openの各キーを既知のIDと真偽値として検証し、既定の上に重ねる（無いIDは既定のまま）
///   ]
///   引数: [text: 画面設定ファイルの内容]
///   戻り値: [検証できた開閉の状態。壊れていればUiPrefsError]
/// }
pub fn parse_ui_prefs(text: &str) -> Result<GroupsOpen, UiPrefsError> {
    let invalid = |detail: &str| UiPrefsError::InvalidFile(detail.to_owned());
    let value = parse_strict_json(text)
        .map_err(|error| invalid(&format!("JSONとして読めません: {error}")))?;
    let Value::Object(top) = &value else {
        return Err(invalid("トップレベルはオブジェクトにしてください"));
    };
    if top.len() != 3
        || !["format", "version", "groups_open"]
            .iter()
            .all(|key| top.contains_key(*key))
    {
        return Err(invalid(
            "キーは format・version・groups_open の3つだけにしてください",
        ));
    }
    if top.get("format").and_then(Value::as_str) != Some(FORMAT) {
        return Err(invalid("形式名が違います"));
    }
    let version = &top["version"];
    if version.as_u64() != Some(VERSION) {
        return Err(UiPrefsError::UnsupportedVersion(version.to_string()));
    }
    let Value::Object(groups) = &top["groups_open"] else {
        return Err(invalid("groups_openは辞書にしてください"));
    };
    let mut result = GroupsOpen::default();
    for (key, opened) in groups {
        let Some(slot) = result.slot_mut(key) else {
            return Err(invalid(&format!("未知のグループIDです: {key}")));
        };
        let Some(opened) = opened.as_bool() else {
            return Err(UiPrefsError::InvalidValue(format!(
                "開閉は真偽値にしてください: {key}"
            )));
        };
        *slot = opened;
    }
    Ok(result)
}

/// {
///   責務: [dump_ui_prefs: 開閉の状態を画面設定ファイルの文字列へ変換する]
///   処理: [形式名・版・6個のIDの開閉を、Python版と同じ見た目（2桁の字下げ）の文字列にし、末尾に改行を付ける]
///   引数: [groups: 開閉の状態]
///   戻り値: [改行で終わるJSONの文字列]
/// }
pub fn dump_ui_prefs(groups: &GroupsOpen) -> String {
    let entries: Vec<String> = groups
        .entries()
        .iter()
        .map(|(id, opened)| format!("    \"{id}\": {opened}"))
        .collect();
    format!(
        "{{\n  \"format\": \"{FORMAT}\",\n  \"version\": {VERSION},\n  \"groups_open\": {{\n{}\n  }}\n}}\n",
        entries.join(",\n")
    )
}

/// {
///   責務: [read_ui_prefs: 保存済みの開閉を厳格に読む。ファイルが無い時は既定の開閉にする]
///   処理: [
///     1: ファイルが無ければ既定の開閉を返す
///     2: 64 KiBを超える、またはUTF-8でないファイルは拒否する
///     3: parse_ui_prefsで検証する（壊れていても書き換えないよう、エラーをそのまま返す）
///   ]
///   引数: [path: 読む画面設定ファイルのパス]
///   戻り値: [検証できた開閉の状態。壊れていればエラー]
/// }
pub fn read_ui_prefs(path: &Path) -> Result<GroupsOpen, UiPrefsError> {
    let file = match File::open(path) {
        Ok(file) => file,
        Err(error) if error.kind() == ErrorKind::NotFound => return Ok(GroupsOpen::default()),
        Err(error) => return Err(io_error("画面設定ファイルを読めません", path, &error)),
    };
    let mut bytes = Vec::new();
    file.take(MAX_FILE_BYTES + 1)
        .read_to_end(&mut bytes)
        .map_err(|error| io_error("画面設定ファイルを読めません", path, &error))?;
    if u64::try_from(bytes.len()).unwrap_or(u64::MAX) > MAX_FILE_BYTES {
        return Err(UiPrefsError::InvalidFile(
            "画面設定ファイルが64 KiBを超えています".to_owned(),
        ));
    }
    let text = std::str::from_utf8(&bytes)
        .map_err(|_| UiPrefsError::InvalidFile("UTF-8ではありません".to_owned()))?;
    parse_ui_prefs(text)
}

/// {
///   責務: [load_ui_prefs: 保存済みの開閉を読む。読めない・壊れている時は既定の開閉にする]
///   処理: [read_ui_prefsの結果を使い、失敗時は既定の開閉を返す。ファイルには一切書かない]
///   引数: [path: 読む画面設定ファイルのパス]
///   戻り値: [開閉の状態（失敗時は既定の開閉）]
/// }
pub fn load_ui_prefs(path: &Path) -> GroupsOpen {
    read_ui_prefs(path).unwrap_or_default()
}

/// {
///   責務: [save_ui_prefs: 開閉の状態を保存する。壊れたファイルは上書きしない]
///   処理: [
///     1: 既存のファイルを厳格に読み、壊れていれば何も書かずに失敗する
///     2: 文字列にして64 KiB以下であることを確かめる
///     3: 同じフォルダの一時ファイルへ書いてから置き換える（途中で失敗しても元のファイルを壊さない）
///   ]
///   引数: [
///     path: 保存先の画面設定ファイル,
///     groups: 保存する開閉の状態
///   ]
///   戻り値: [成功時は単位値。失敗時は既存のファイルを変えない]
/// }
pub fn save_ui_prefs(path: &Path, groups: &GroupsOpen) -> Result<(), UiPrefsError> {
    read_ui_prefs(path)?;
    let text = dump_ui_prefs(groups);
    if u64::try_from(text.len()).unwrap_or(u64::MAX) > MAX_FILE_BYTES {
        return Err(UiPrefsError::InvalidFile(
            "画面設定ファイルが64 KiBを超えるため保存しません".to_owned(),
        ));
    }
    write_atomic(path, text.as_bytes())
}

/// {
///   責務: [write_atomic: 一時ファイルへ書いてから置き換え、途中で失敗しても元のファイルを壊さない]
///   処理: [
///     1: 同じフォルダに一意な一時ファイルを作り、全内容を書いて同期する
///     2: 一時ファイルを最終ファイルへ置き換える
///     3: どこかで失敗したら一時ファイルを消し、Ioを返す
///   ]
///   引数: [path: 書き込み先, bytes: 書く内容]
///   戻り値: [成功時は単位値、失敗時はIo]
/// }
fn write_atomic(path: &Path, bytes: &[u8]) -> Result<(), UiPrefsError> {
    let directory = match path.parent() {
        Some(parent) if !parent.as_os_str().is_empty() => parent,
        _ => Path::new("."),
    };
    fs::create_dir_all(directory)
        .map_err(|error| io_error("画面設定のフォルダを作れません", directory, &error))?;
    let sequence = TEMP_COUNTER.fetch_add(1, Ordering::Relaxed);
    let temporary = directory.join(format!(
        ".{FILE_NAME}.{}.{sequence}.tmp",
        std::process::id()
    ));
    let result = write_temporary(&temporary, bytes).and_then(|()| fs::rename(&temporary, path));
    if let Err(error) = result {
        let _ = fs::remove_file(&temporary);
        return Err(io_error("画面設定ファイルを書けません", path, &error));
    }
    Ok(())
}

/// {
///   責務: [write_temporary: 新規の一時ファイルへ全内容を書いて同期する]
///   処理: [既存のファイルは作らず（create_new）、全内容を書いてからディスクへ同期する]
///   引数: [temporary: 作る一時ファイルのパス, bytes: 書く内容]
///   戻り値: [成功時は単位値、失敗時は入出力のエラー]
/// }
fn write_temporary(temporary: &Path, bytes: &[u8]) -> std::io::Result<()> {
    let mut file = File::create_new(temporary)?;
    file.write_all(bytes)?;
    file.sync_all()
}

/// {
///   責務: [io_error: 入出力の失敗を利用者向けの説明へ変換する]
///   処理: [動作の説明・パス・OSのエラーを1文にまとめる]
///   引数: [action: 行った動作の説明, path: 対象のパス, error: OSのエラー]
///   戻り値: [Io（説明の文）]
/// }
fn io_error(action: &str, path: &Path, error: &std::io::Error) -> UiPrefsError {
    UiPrefsError::Io(format!("{action}: {} ({error})", path.display()))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

    /// {
    ///   責務: [TempDir: テストごとの一時フォルダを作り、終わったら消す]
    ///   フィールド: [path: 作ったフォルダのパス]
    ///   副作用: [作成時にフォルダを作り、破棄時に中身ごと消す]
    ///   エラー: [作れない時はpanicする（テスト専用）]
    /// }
    struct TempDir {
        path: PathBuf,
    }

    impl TempDir {
        /// {
        ///   責務: [new: 一意な名前の一時フォルダを作る]
        ///   処理: [OSの一時フォルダの下に、プロセスIDと時刻で名前を決めて作る]
        ///   引数: [label: 名前に入れる目印]
        ///   戻り値: [作った一時フォルダ]
        /// }
        fn new(label: &str) -> Self {
            let nanos = SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .map_or(0, |duration| duration.as_nanos());
            let path = std::env::temp_dir().join(format!(
                "hyper-dot-ui-prefs-{label}-{}-{nanos}",
                std::process::id()
            ));
            fs::create_dir_all(&path).expect("テスト用フォルダを作れる");
            Self { path }
        }

        /// {
        ///   責務: [file: フォルダの中のui_prefs.jsonのパスを返す]
        ///   処理: [フォルダとファイル名を連結する]
        ///   引数: [self: 一時フォルダ]
        ///   戻り値: [ui_prefs.jsonのパス]
        /// }
        fn file(&self) -> PathBuf {
            self.path.join(FILE_NAME)
        }
    }

    impl Drop for TempDir {
        /// {
        ///   責務: [drop: 一時フォルダを中身ごと消す]
        ///   処理: [再帰的に削除し、失敗は無視する]
        ///   引数: [self: 破棄する一時フォルダ]
        ///   戻り値: [なし]
        /// }
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.path);
        }
    }

    /// {
    ///   責務: [default_values_match_python: 既定の開閉がPython版と同じであることを検証する]
    ///   処理: [既定の値を作り、6個のIDの開閉を期待値と照合する]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn default_values_match_python() {
        assert_eq!(
            GroupsOpen::default().entries(),
            [
                ("tools", true),
                ("color", true),
                ("layer", true),
                ("file", true),
                ("view", false),
                ("detail", false),
            ]
        );
    }

    /// {
    ///   責務: [save_then_load_round_trips: 保存した開閉を読み直すと同じ値になることを検証する]
    ///   処理: [既定と違う値を一時フォルダへ保存し、読込と厳格な読込の両方で同じ値になることを確かめる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn save_then_load_round_trips() {
        let dir = TempDir::new("round");
        let file = dir.file();
        let groups = GroupsOpen {
            view: true,
            file: false,
            ..GroupsOpen::default()
        };
        save_ui_prefs(&file, &groups).expect("保存できる");
        assert_eq!(load_ui_prefs(&file), groups);
        assert_eq!(read_ui_prefs(&file).expect("読める"), groups);
        assert_eq!(
            parse_ui_prefs(&dump_ui_prefs(&groups)).expect("書いた内容は読める"),
            groups
        );
    }

    /// {
    ///   責務: [missing_file_gives_defaults_without_creating_file: ファイルが無い時は既定を返し、ファイルを作らないことを検証する]
    ///   処理: [存在しないパスを読み、既定の値と、ファイルが作られていないことを確かめる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn missing_file_gives_defaults_without_creating_file() {
        let dir = TempDir::new("missing");
        let file = dir.file();
        assert_eq!(load_ui_prefs(&file), GroupsOpen::default());
        assert_eq!(
            read_ui_prefs(&file).expect("無いのは正常"),
            GroupsOpen::default()
        );
        assert!(!file.exists());
    }

    /// {
    ///   責務: [broken_file_gives_defaults_and_is_not_overwritten: 壊れたファイルで既定に戻り、上書きも削除もしないことを検証する]
    ///   処理: [壊れた内容を書き、読込は既定を返し、保存はエラーになり、内容が変わらないことを確かめる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn broken_file_gives_defaults_and_is_not_overwritten() {
        let dir = TempDir::new("broken");
        let file = dir.file();
        fs::write(&file, "{broken").expect("テストファイルを書ける");
        assert_eq!(load_ui_prefs(&file), GroupsOpen::default());
        assert!(read_ui_prefs(&file).is_err());
        let view_on = GroupsOpen {
            view: true,
            ..GroupsOpen::default()
        };
        assert!(save_ui_prefs(&file, &view_on).is_err());
        assert_eq!(fs::read_to_string(&file).expect("読める"), "{broken");
    }

    /// {
    ///   責務: [rejects_bad_text: 未知の版・未知のキー・型違いなどを拒否することを検証する]
    ///   処理: [不正な文字列を順に解析し、すべてエラーになることを確かめる]
    ///   引数: []
    ///   戻り値: [なし、受け入れてしまえばassertionで失敗する]
    /// }
    #[test]
    fn rejects_bad_text() {
        let good = r##""format": "dot-editor-ui", "version": 1"##;
        let cases = [
            "{not json".to_owned(),
            "[]".to_owned(),
            r##"{"format": "dot-editor-ui", "format": "x", "version": 1, "groups_open": {}}"##
                .to_owned(),
            r##"{"format": "other", "version": 1, "groups_open": {}}"##.to_owned(),
            r##"{"format": "dot-editor-ui", "version": 1}"##.to_owned(),
            format!(r##"{{{good}, "groups_open": {{}}, "extra": 1}}"##),
            r##"{"format": "dot-editor-ui", "version": 2, "groups_open": {}}"##.to_owned(),
            r##"{"format": "dot-editor-ui", "version": true, "groups_open": {}}"##.to_owned(),
            r##"{"format": "dot-editor-ui", "version": 1.0, "groups_open": {}}"##.to_owned(),
            format!(r##"{{{good}, "groups_open": []}}"##),
            format!(r##"{{{good}, "groups_open": {{"nope": true}}}}"##),
            format!(r##"{{{good}, "groups_open": {{"view": "yes"}}}}"##),
            format!(r##"{{{good}, "groups_open": {{"view": 1}}}}"##),
            format!(r##"{{{good}, "groups_open": {{"view": true, "view": false}}}}"##),
        ];
        for case in cases {
            assert!(
                parse_ui_prefs(&case).is_err(),
                "受け入れてはいけない: {case}"
            );
        }
    }

    /// {
    ///   責務: [partial_groups_open_keeps_defaults: 一部のIDだけの保存は、無いIDを既定のまま読むことを検証する]
    ///   処理: [viewだけを書いたファイルを読み、viewだけ変わり他は既定のままであることを確かめる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn partial_groups_open_keeps_defaults() {
        let text = r##"{"format": "dot-editor-ui", "version": 1, "groups_open": {"view": true}}"##;
        let groups = parse_ui_prefs(text).expect("一部のIDだけは読める");
        assert_eq!(
            groups,
            GroupsOpen {
                view: true,
                ..GroupsOpen::default()
            }
        );
    }

    /// {
    ///   責務: [oversized_file_is_rejected: 64 KiBを超えるファイルを拒否し、読込は既定に戻ることを検証する]
    ///   処理: [上限より1バイト大きいファイルを書き、厳格な読込はエラー、読込は既定になることを確かめる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn oversized_file_is_rejected() {
        let dir = TempDir::new("big");
        let file = dir.file();
        let size = usize::try_from(MAX_FILE_BYTES + 1).expect("64ビット環境で扱える");
        fs::write(&file, vec![b' '; size]).expect("テストファイルを書ける");
        assert!(matches!(
            read_ui_prefs(&file),
            Err(UiPrefsError::InvalidFile(_))
        ));
        assert_eq!(load_ui_prefs(&file), GroupsOpen::default());
    }

    /// {
    ///   責務: [default_path_uses_config_folder: 既定の場所がdot_editorフォルダのui_prefs.jsonであることを検証する]
    ///   処理: [HOMEが決まっている環境で、末尾の部品を確かめる（Windowsでは別の既定の場所）]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn default_path_uses_config_folder() {
        if let Some(path) = default_ui_prefs_path() {
            assert!(path.ends_with(Path::new("dot_editor").join(FILE_NAME)));
        }
    }
}
