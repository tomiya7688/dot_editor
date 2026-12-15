//! 作品の合計画素数の上限（保持しているレイヤーの画素数の合計）を、利用者の設定ファイル canvas_limits.json として保存・読込する。
//! 既定は4160 MiB、設定できる範囲は128〜16384 MiB。規則は docs/design/canvas-size-8k.md の3.3〜3.5に従い、ui_prefs.rs と同じ作りにする。

use std::fmt;
use std::fs::{self, File};
use std::io::{ErrorKind, Read, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

use serde_json::Value;

use crate::palette_store::config_dir;
use crate::strict_json::parse_strict_json;

/// 保存形式の名前（`format` の値）。
pub const FORMAT: &str = "dot-editor-limits";
/// 保存形式の版。これ以外は未知の版として読まない。
pub const VERSION: u64 = 1;
/// 設定フォルダの中のファイル名。
pub const FILE_NAME: &str = "canvas_limits.json";
/// ファイルの上限（バイト）。64 KiB（ui_prefs.rs と同じ値）。
pub const MAX_FILE_BYTES: u64 = 64 * 1024;
/// 1 MiB に入る画素数（RGBAの4バイト/画素で換算する。1,048,576 ÷ 4）。
pub const PIXELS_PER_MIB: u64 = 262_144;
/// 既定の合計上限（MiB）。RGBAで4 GiB＋64 MiB（保持細部の上限を含む）。
pub const DEFAULT_MAX_MEMORY_MIB: u64 = 4160;
/// 設定できる下限（MiB）。8K 1レイヤー（約126.6 MiB）が1枚入る最小の値。
pub const MIN_MAX_MEMORY_MIB: u64 = 128;
/// 設定できる上限（MiB）。
pub const MAX_MAX_MEMORY_MIB: u64 = 16_384;
/// 既定の合計画素数の上限（画素数）。4160 × 262,144 = 1,090,519,040。
pub const DEFAULT_MAX_PIXELS: u64 = DEFAULT_MAX_MEMORY_MIB * PIXELS_PER_MIB;

/// 一時ファイル名を一意にするための連番。
static TEMP_COUNTER: AtomicU64 = AtomicU64::new(0);

/// {
///   責務: [CanvasLimits: 合計画素数の上限をMiB単位で持つ。範囲外の値は作れない]
///   フィールド: [
///     max_memory_mib: 上限のMiB（128以上16384以下の整数）
///   ]
///   副作用: [なし]
///   エラー: [なし（作る時にnewで範囲を検証する）]
///   補足: [上限の画素数は max_memory_mib × 262,144 で求める]
/// }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct CanvasLimits {
    max_memory_mib: u64,
}

impl Default for CanvasLimits {
    /// {
    ///   責務: [default: 既定の上限（4160 MiB）を作る]
    ///   処理: [既定のMiB値を入れる（範囲内が保証されている）]
    ///   引数: []
    ///   戻り値: [既定の上限]
    /// }
    fn default() -> Self {
        Self {
            max_memory_mib: DEFAULT_MAX_MEMORY_MIB,
        }
    }
}

impl CanvasLimits {
    /// {
    ///   責務: [new: MiB値を範囲で検証して上限を作る]
    ///   処理: [
    ///     1: 128以上16384以下であることを確かめる
    ///     2: 範囲外は既定に戻さず OutOfRange を返す
    ///   ]
    ///   引数: [max_memory_mib: 上限のMiB]
    ///   戻り値: [範囲内なら上限、範囲外ならOutOfRange]
    /// }
    pub fn new(max_memory_mib: u64) -> Result<Self, CanvasLimitsError> {
        if (MIN_MAX_MEMORY_MIB..=MAX_MAX_MEMORY_MIB).contains(&max_memory_mib) {
            Ok(Self { max_memory_mib })
        } else {
            Err(CanvasLimitsError::OutOfRange(max_memory_mib))
        }
    }

    /// {
    ///   責務: [max_memory_mib: 上限のMiB値を返す]
    ///   処理: [保存している値をそのまま返す]
    ///   引数: [self: 上限]
    ///   戻り値: [MiB値]
    /// }
    pub fn max_memory_mib(&self) -> u64 {
        self.max_memory_mib
    }

    /// {
    ///   責務: [max_pixels: 合計画素数の上限（画素数）を求める]
    ///   処理: [MiB値に1 MiBあたりの画素数を掛ける（整数で正確に換算できる）]
    ///   引数: [self: 上限]
    ///   戻り値: [合計画素数の上限]
    /// }
    pub fn max_pixels(&self) -> u64 {
        self.max_memory_mib * PIXELS_PER_MIB
    }
}

/// {
///   責務: [CanvasLimitsError: 上限の設定の読込・保存・検証の失敗を、利用者に出せる説明の種類で表す]
///   フィールド: [
///     InvalidFile: 壊れている・形式が違う・大きすぎる（詳細の文）,
///     UnsupportedVersion: 未知の版（版の値の文字列）,
///     OutOfRange: 範囲外のMiB値,
///     Io: 読み書きに失敗した（説明の文）
///   ]
///   副作用: [なし]
///   エラー: [なし（この列挙体自体が失敗を表す）]
/// }
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum CanvasLimitsError {
    InvalidFile(String),
    UnsupportedVersion(String),
    OutOfRange(u64),
    Io(String),
}

impl fmt::Display for CanvasLimitsError {
    /// {
    ///   責務: [fmt: 利用者向けの日本語の説明を書く]
    ///   処理: [種類ごとに詳細の文を添えて書く]
    ///   引数: [formatter: 書き込み先]
    ///   戻り値: [書き込みの結果]
    /// }
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InvalidFile(detail) => {
                write!(formatter, "上限の設定ファイルが壊れています: {detail}")
            }
            Self::UnsupportedVersion(version) => write!(formatter, "未知の版です: {version}"),
            Self::OutOfRange(value) => write!(
                formatter,
                "作品の合計画素数の上限（MiB）は{MIN_MAX_MEMORY_MIB}から{MAX_MAX_MEMORY_MIB}の整数にしてください: {value}"
            ),
            Self::Io(detail) => write!(formatter, "{detail}"),
        }
    }
}

impl std::error::Error for CanvasLimitsError {}

/// {
///   責務: [default_canvas_limits_path: 上限の設定ファイルの既定の場所を決める]
///   処理: [利用者の設定フォルダ（dot_editor）の直下のcanvas_limits.jsonにする（palette_store::config_dirと同じ場所）]
///   引数: []
///   戻り値: [canvas_limits.jsonのパス。ホームの場所が分からなければNone]
/// }
pub fn default_canvas_limits_path() -> Option<PathBuf> {
    Some(config_dir()?.join(FILE_NAME))
}

/// {
///   責務: [parse_canvas_limits: 設定ファイルの文字列を検証し、上限にする]
///   処理: [
///     1: 厳格なJSONとして読み、キーの過不足と形式名を確かめる
///     2: 版が1でなければ未知の版として拒否する
///     3: max_memory_mibを整数として読み、範囲を検証する（壊れた値を既定に戻さない）
///   ]
///   引数: [text: 設定ファイルの内容]
///   戻り値: [検証できた上限。壊れていればCanvasLimitsError]
/// }
pub fn parse_canvas_limits(text: &str) -> Result<CanvasLimits, CanvasLimitsError> {
    let invalid = |detail: &str| CanvasLimitsError::InvalidFile(detail.to_owned());
    let value = parse_strict_json(text)
        .map_err(|error| invalid(&format!("JSONとして読めません: {error}")))?;
    let Value::Object(top) = &value else {
        return Err(invalid("トップレベルはオブジェクトにしてください"));
    };
    if top.len() != 3
        || !["format", "version", "max_memory_mib"]
            .iter()
            .all(|key| top.contains_key(*key))
    {
        return Err(invalid(
            "キーは format・version・max_memory_mib の3つだけにしてください",
        ));
    }
    if top.get("format").and_then(Value::as_str) != Some(FORMAT) {
        return Err(invalid("形式名が違います"));
    }
    let version = &top["version"];
    if version.as_u64() != Some(VERSION) {
        return Err(CanvasLimitsError::UnsupportedVersion(version.to_string()));
    }
    let Some(mib) = top["max_memory_mib"].as_u64() else {
        return Err(invalid("max_memory_mibは整数にしてください"));
    };
    CanvasLimits::new(mib)
}

/// {
///   責務: [dump_canvas_limits: 上限を設定ファイルの文字列へ変換する]
///   処理: [形式名・版・max_memory_mibを2桁の字下げのJSONにし、末尾に改行を付ける]
///   引数: [limits: 保存する上限]
///   戻り値: [改行で終わるJSONの文字列]
/// }
pub fn dump_canvas_limits(limits: &CanvasLimits) -> String {
    format!(
        "{{\n  \"format\": \"{FORMAT}\",\n  \"version\": {VERSION},\n  \"max_memory_mib\": {}\n}}\n",
        limits.max_memory_mib()
    )
}

/// {
///   責務: [read_canvas_limits: 保存済みの上限を厳格に読む。ファイルが無い時は既定の上限にする]
///   処理: [
///     1: ファイルが無ければ既定の上限を返す（ファイルは作らない）
///     2: 64 KiBを超える、またはUTF-8でないファイルは拒否する
///     3: parse_canvas_limitsで検証する。壊れていても既定に戻さず、エラーを返す
///   ]
///   引数: [path: 読む上限の設定ファイルのパス]
///   戻り値: [検証できた上限。壊れていればエラー]
/// }
pub fn read_canvas_limits(path: &Path) -> Result<CanvasLimits, CanvasLimitsError> {
    let file = match File::open(path) {
        Ok(file) => file,
        Err(error) if error.kind() == ErrorKind::NotFound => return Ok(CanvasLimits::default()),
        Err(error) => return Err(io_error("上限の設定ファイルを読めません", path, &error)),
    };
    let mut bytes = Vec::new();
    file.take(MAX_FILE_BYTES + 1)
        .read_to_end(&mut bytes)
        .map_err(|error| io_error("上限の設定ファイルを読めません", path, &error))?;
    if u64::try_from(bytes.len()).unwrap_or(u64::MAX) > MAX_FILE_BYTES {
        return Err(CanvasLimitsError::InvalidFile(
            "上限の設定ファイルが64 KiBを超えています".to_owned(),
        ));
    }
    let text = std::str::from_utf8(&bytes)
        .map_err(|_| CanvasLimitsError::InvalidFile("UTF-8ではありません".to_owned()))?;
    parse_canvas_limits(text)
}

/// {
///   責務: [save_canvas_limits: 上限を設定ファイルへ保存する。壊れたファイルは上書きしない]
///   処理: [
///     1: 既存のファイルを厳格に読み、壊れていれば何も書かずに失敗する
///     2: 同じフォルダの一時ファイルへ書いてから置き換える（途中で失敗しても元のファイルを壊さない）
///   ]
///   引数: [
///     path: 保存先の設定ファイル,
///     limits: 保存する上限
///   ]
///   戻り値: [成功時は単位値。失敗時は既存のファイルを変えない]
/// }
pub fn save_canvas_limits(path: &Path, limits: &CanvasLimits) -> Result<(), CanvasLimitsError> {
    read_canvas_limits(path)?;
    write_atomic(path, dump_canvas_limits(limits).as_bytes())
}

/// {
///   責務: [budget_exceeded_message: 合計画素数の超過を、必要なMiBを示す利用者向けの文にする]
///   処理: [
///     1: 必要な画素数を1 MiB単位に切り上げる
///     2: 現在の上限をMiBで示し、文にまとめる
///   ]
///   引数: [
///     needed_pixels: 操作後の合計画素数,
///     max_pixels: 現在の上限の画素数
///   ]
///   戻り値: [説明の文]
/// }
pub fn budget_exceeded_message(needed_pixels: u64, max_pixels: u64) -> String {
    let needed_mib = needed_pixels.div_ceil(PIXELS_PER_MIB);
    let max_mib = max_pixels / PIXELS_PER_MIB;
    format!(
        "作品の合計画素数が上限を超えるため拒否しました（必要: {needed_mib} MiB、現在の上限: {max_mib} MiB）。上限は設定で変えられます"
    )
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
fn write_atomic(path: &Path, bytes: &[u8]) -> Result<(), CanvasLimitsError> {
    let directory = match path.parent() {
        Some(parent) if !parent.as_os_str().is_empty() => parent,
        _ => Path::new("."),
    };
    fs::create_dir_all(directory)
        .map_err(|error| io_error("上限の設定フォルダを作れません", directory, &error))?;
    let sequence = TEMP_COUNTER.fetch_add(1, Ordering::Relaxed);
    let temporary = directory.join(format!(
        ".{FILE_NAME}.{}.{sequence}.tmp",
        std::process::id()
    ));
    let result = write_temporary(&temporary, bytes).and_then(|()| fs::rename(&temporary, path));
    if let Err(error) = result {
        let _ = fs::remove_file(&temporary);
        return Err(io_error("上限の設定ファイルを書けません", path, &error));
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
fn io_error(action: &str, path: &Path, error: &std::io::Error) -> CanvasLimitsError {
    CanvasLimitsError::Io(format!("{action}: {} ({error})", path.display()))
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
                "hyper-dot-canvas-limits-{label}-{}-{nanos}",
                std::process::id()
            ));
            fs::create_dir_all(&path).expect("テスト用フォルダを作れる");
            Self { path }
        }

        /// {
        ///   責務: [file: フォルダの中のcanvas_limits.jsonのパスを返す]
        ///   処理: [フォルダとファイル名を連結する]
        ///   引数: [self: 一時フォルダ]
        ///   戻り値: [canvas_limits.jsonのパス]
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
    ///   責務: [default_is_4160_mib_in_pixels: 既定の上限が4160 MiB（1,090,519,040画素）であることを検証する]
    ///   処理: [既定値のMiBと画素数を期待値と照合する]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn default_is_4160_mib_in_pixels() {
        let limits = CanvasLimits::default();
        assert_eq!(limits.max_memory_mib(), 4160);
        assert_eq!(limits.max_pixels(), 1_090_519_040);
        assert_eq!(DEFAULT_MAX_PIXELS, 1_090_519_040);
    }

    /// {
    ///   責務: [range_boundaries_are_checked: 下限・上限ちょうどは通り、1つ外れると拒否することを検証する]
    ///   処理: [127・128・16384・16385とゼロを順に作り、受理と拒否を確かめる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn range_boundaries_are_checked() {
        assert!(CanvasLimits::new(0).is_err());
        assert!(CanvasLimits::new(127).is_err());
        assert_eq!(
            CanvasLimits::new(128)
                .expect("下限ちょうどは通る")
                .max_pixels(),
            128 * 262_144
        );
        assert_eq!(
            CanvasLimits::new(16_384)
                .expect("上限ちょうどは通る")
                .max_pixels(),
            16_384 * 262_144
        );
        assert_eq!(
            CanvasLimits::new(16_385),
            Err(CanvasLimitsError::OutOfRange(16_385))
        );
    }

    /// {
    ///   責務: [parse_accepts_valid_and_rejects_broken: 正しい形式を受理し、壊れた形式・値を拒否することを検証する]
    ///   処理: [正しい文字列を読み、壊れた文字列を順に解析して、すべて期待どおりに判定する]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn parse_accepts_valid_and_rejects_broken() {
        let good = r#""format": "dot-editor-limits", "version": 1"#;
        assert_eq!(
            parse_canvas_limits(&format!(r#"{{{good}, "max_memory_mib": 8192}}"#))
                .expect("正しい値は読める")
                .max_memory_mib(),
            8192
        );
        let cases = [
            "{not json".to_owned(),
            "[]".to_owned(),
            r#"{"format": "other", "version": 1, "max_memory_mib": 4160}"#.to_owned(),
            r#"{"format": "dot-editor-limits", "version": 1}"#.to_owned(),
            format!(r#"{{{good}, "max_memory_mib": 4160, "extra": 1}}"#),
            r#"{"format": "dot-editor-limits", "version": 2, "max_memory_mib": 4160}"#.to_owned(),
            r#"{"format": "dot-editor-limits", "version": 1, "max_memory_mib": 4160.0}"#.to_owned(),
            r#"{"format": "dot-editor-limits", "version": 1, "max_memory_mib": "4160"}"#.to_owned(),
            r#"{"format": "dot-editor-limits", "version": 1, "max_memory_mib": -1}"#.to_owned(),
            r#"{"format": "dot-editor-limits", "version": 1, "max_memory_mib": 127}"#.to_owned(),
            r#"{"format": "dot-editor-limits", "version": 1, "max_memory_mib": 16385}"#.to_owned(),
        ];
        for case in cases {
            assert!(
                parse_canvas_limits(&case).is_err(),
                "受け入れてはいけない: {case}"
            );
        }
    }

    /// {
    ///   責務: [missing_file_gives_default_without_creating_file: ファイルが無い時は既定を返し、ファイルを作らないことを検証する]
    ///   処理: [存在しないパスを読み、既定の上限と、ファイルが作られていないことを確かめる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn missing_file_gives_default_without_creating_file() {
        let dir = TempDir::new("missing");
        let file = dir.file();
        assert_eq!(
            read_canvas_limits(&file).expect("無いのは正常"),
            CanvasLimits::default()
        );
        assert!(!file.exists());
    }

    /// {
    ///   責務: [broken_file_is_error_not_default: 壊れた値は既定に戻さずエラーにし、保存でも上書きしないことを検証する]
    ///   処理: [範囲外の値を書き、読込はエラー、保存もエラーで内容が変わらないことを確かめる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn broken_file_is_error_not_default() {
        let dir = TempDir::new("broken");
        let file = dir.file();
        let broken = r#"{"format": "dot-editor-limits", "version": 1, "max_memory_mib": 1}"#;
        fs::write(&file, broken).expect("テストファイルを書ける");
        assert_eq!(
            read_canvas_limits(&file),
            Err(CanvasLimitsError::OutOfRange(1))
        );
        let limits = CanvasLimits::new(8192).expect("範囲内");
        assert!(save_canvas_limits(&file, &limits).is_err());
        assert_eq!(fs::read_to_string(&file).expect("読める"), broken);
    }

    /// {
    ///   責務: [save_then_read_round_trips: 保存した上限を読み直すと同じ値になることを検証する]
    ///   処理: [一時フォルダへ保存し、読込の結果と内容の一致を確かめる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn save_then_read_round_trips() {
        let dir = TempDir::new("round");
        let file = dir.file();
        let limits = CanvasLimits::new(16_384).expect("範囲内");
        save_canvas_limits(&file, &limits).expect("保存できる");
        assert_eq!(read_canvas_limits(&file).expect("読める"), limits);
        assert_eq!(
            parse_canvas_limits(&dump_canvas_limits(&limits)).expect("書いた内容は読める"),
            limits
        );
    }

    /// {
    ///   責務: [oversized_file_is_rejected: 64 KiBを超えるファイルを拒否することを検証する]
    ///   処理: [上限より1バイト大きいファイルを書き、読込がInvalidFileになることを確かめる]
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
            read_canvas_limits(&file),
            Err(CanvasLimitsError::InvalidFile(_))
        ));
    }

    /// {
    ///   責務: [budget_message_shows_needed_mib: 超過の説明が必要なMiBを切り上げて示すことを検証する]
    ///   処理: [1画素超過と既定ちょうどの画素数を与え、MiBの表記を確かめる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn budget_message_shows_needed_mib() {
        let message = budget_exceeded_message(DEFAULT_MAX_PIXELS + 1, DEFAULT_MAX_PIXELS);
        assert!(message.contains("必要: 4161 MiB"), "{message}");
        assert!(message.contains("現在の上限: 4160 MiB"), "{message}");
    }

    /// {
    ///   責務: [default_path_uses_config_folder: 既定の場所がdot_editorフォルダのcanvas_limits.jsonであることを検証する]
    ///   処理: [HOMEが決まっている環境で、末尾の部品を確かめる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn default_path_uses_config_folder() {
        if let Some(path) = default_canvas_limits_path() {
            assert!(path.ends_with(Path::new("dot_editor").join(FILE_NAME)));
        }
    }
}
