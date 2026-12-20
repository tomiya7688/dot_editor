//! 利用者のパレット（名前付きの色の並び）を、設定フォルダのJSONとして保存・読込・削除する。
//! 形式と制限は docs/design/gui-usability.md の「2 パレットの保存」に従い、Python版 `src/palette_store.py` と同じ規則にする。

use std::fs::{self, File, OpenOptions, TryLockError};
use std::io::{ErrorKind, Read, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, Instant};

use serde_json::{Value, json};

use crate::strict_json::parse_strict_json;

/// 保存形式の名前（`format` の値）。
pub const FORMAT: &str = "dot-editor-palettes";
/// 保存形式の版。これ以外は未知の版として読まない。
pub const VERSION: u64 = 1;
/// 設定フォルダの中のファイル名。
pub const FILE_NAME: &str = "palettes.json";
/// ファイルの上限（バイト）。1 MiB。
pub const MAX_FILE_BYTES: u64 = 1024 * 1024;
/// 保存できるパレットの件数の上限。
pub const MAX_PALETTES: usize = 50;
/// 名前の文字数（前後の空白を除いた後）の上限。
pub const MAX_NAME_CHARS: usize = 40;
/// 1パレットの色数の上限。
pub const MAX_COLORS: usize = 64;

/// ロック取得を待つ既定の最長時間（5秒）。Python版と同じ値にする。
pub const LOCK_TIMEOUT: Duration = Duration::from_secs(5);
/// ロックを試す間隔。
const LOCK_POLL: Duration = Duration::from_millis(10);

/// RGBの3成分の色。
pub type Rgb = [u8; 3];

/// 一時ファイル名を一意にするための連番。
static TEMP_COUNTER: AtomicU64 = AtomicU64::new(0);

/// {
///   責務: [SavedPalette: 名前付きで保存された色のパレット1件を表す]
///   フィールド: [
///     name: 前後の空白を除いた名前（1〜40文字、同じ名前は1つだけ）,
///     colors: RGBの色の並び（1〜64色、並び順は保存したまま）
///   ]
///   副作用: [なし]
///   エラー: [なし]
/// }
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SavedPalette {
    /// 前後の空白を除いた名前
    pub name: String,
    /// RGBの色の並び
    pub colors: Vec<Rgb>,
}

/// {
///   責務: [PaletteStoreError: パレットの保存・読込・削除の失敗を、利用者に出せる説明の種類で表す]
///   フィールド: [
///     InvalidName: 名前が空、または40文字を超える,
///     InvalidColors: 色の数が1〜64の範囲外、または色が#rrggbb形式でない,
///     InvalidFile: 壊れている・形式が違う（詳細の文）,
///     UnsupportedVersion: 未知の版（版の値の文字列）,
///     NameExists: 同じ名前のパレットがある（名前）,
///     Limit: 件数またはサイズの上限を超える（説明の文）,
///     NotFound: 指定の名前のパレットが無い（名前）,
///     Io: 読み書きに失敗した（説明の文）,
///     Busy: 別のプロセスが更新中で、期限までロックを取れなかった（説明の文。ファイルは変えていない）
///   ]
///   副作用: [なし]
///   エラー: [なし（この列挙体自体が失敗を表す）]
/// }
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum PaletteStoreError {
    InvalidName,
    InvalidColors,
    InvalidFile(String),
    UnsupportedVersion(String),
    NameExists(String),
    Limit(String),
    NotFound(String),
    Io(String),
    Busy(String),
}

impl std::fmt::Display for PaletteStoreError {
    /// {
    ///   責務: [fmt: 利用者向けの日本語の説明を書く]
    ///   処理: [種類ごとに文言を選び、詳細の文があれば添える]
    ///   引数: [formatter: 書き込み先]
    ///   戻り値: [書き込みの結果]
    /// }
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::InvalidName => {
                write!(
                    formatter,
                    "パレットの名前は1〜{MAX_NAME_CHARS}文字にしてください"
                )
            }
            Self::InvalidColors => write!(
                formatter,
                "色は1〜{MAX_COLORS}色で、#rrggbb形式だけ使えます"
            ),
            Self::InvalidFile(detail) => {
                write!(formatter, "パレットファイルの形式が違います: {detail}")
            }
            Self::UnsupportedVersion(version) => write!(formatter, "未知の版です: {version}"),
            Self::NameExists(name) => write!(formatter, "同じ名前のパレットがあります: {name}"),
            Self::Limit(detail) | Self::Io(detail) | Self::Busy(detail) => {
                write!(formatter, "{detail}")
            }
            Self::NotFound(name) => write!(formatter, "パレットが見つかりません: {name}"),
        }
    }
}

impl std::error::Error for PaletteStoreError {}

/// {
///   責務: [config_dir: 利用者単位の設定フォルダ（dot_editor）の場所を決める]
///   処理: [
///     1: Windowsは%APPDATA%（無ければUSERPROFILEのAppData\Roaming）の下のdot_editorにする
///     2: それ以外はHOMEの下の.config/dot_editorにする
///   ]
///   引数: []
///   戻り値: [設定フォルダのパス。ホームの場所が分からなければNone]
/// }
pub fn config_dir() -> Option<PathBuf> {
    let base = if cfg!(windows) {
        match std::env::var_os("APPDATA") {
            Some(appdata) => PathBuf::from(appdata),
            None => PathBuf::from(std::env::var_os("USERPROFILE")?)
                .join("AppData")
                .join("Roaming"),
        }
    } else {
        PathBuf::from(std::env::var_os("HOME")?).join(".config")
    };
    Some(base.join("dot_editor"))
}

/// {
///   責務: [default_palette_path: パレットファイルの既定の場所を決める]
///   処理: [設定フォルダの直下のpalettes.jsonにする]
///   引数: []
///   戻り値: [palettes.jsonのパス。ホームの場所が分からなければNone]
/// }
pub fn default_palette_path() -> Option<PathBuf> {
    Some(config_dir()?.join(FILE_NAME))
}

/// {
///   責務: [clean_name: 利用者が入れた名前を保存できる形（前後の空白を除く、1〜40文字）にそろえる]
///   処理: [前後の空白を除き、文字数が範囲外ならInvalidNameにする]
///   引数: [value: 入力された名前]
///   戻り値: [前後の空白を除いた名前、範囲外ならInvalidName]
/// }
fn clean_name(value: &str) -> Result<String, PaletteStoreError> {
    let name = value.trim();
    if (1..=MAX_NAME_CHARS).contains(&name.chars().count()) {
        Ok(name.to_owned())
    } else {
        Err(PaletteStoreError::InvalidName)
    }
}

/// {
///   責務: [clean_colors: 色の並びが1〜64色であることを確かめる]
///   処理: [件数が範囲外ならInvalidColorsにし、範囲内なら複製して返す]
///   引数: [colors: RGBの色の並び]
///   戻り値: [同じ並びの複製、件数が範囲外ならInvalidColors]
/// }
fn clean_colors(colors: &[Rgb]) -> Result<Vec<Rgb>, PaletteStoreError> {
    if (1..=MAX_COLORS).contains(&colors.len()) {
        Ok(colors.to_vec())
    } else {
        Err(PaletteStoreError::InvalidColors)
    }
}

/// {
///   責務: [parse_hex: #rrggbb（小文字の16進数だけ）の文字列を色へ変換する]
///   処理: [先頭の#と6桁の小文字16進数を確かめ、2桁ずつ成分にする]
///   引数: [value: 色の文字列]
///   戻り値: [RGBの色。形式が違えばNone]
/// }
fn parse_hex(value: &str) -> Option<Rgb> {
    let digits = value.strip_prefix('#')?;
    if digits.len() != 6
        || !digits
            .bytes()
            .all(|byte| matches!(byte, b'0'..=b'9' | b'a'..=b'f'))
    {
        return None;
    }
    let channel = |start: usize| u8::from_str_radix(&digits[start..start + 2], 16).ok();
    Some([channel(0)?, channel(2)?, channel(4)?])
}

/// {
///   責務: [format_hex: 色を#rrggbb（小文字）の文字列へ変換する]
///   処理: [3成分をそれぞれ2桁の小文字16進数として連結する]
///   引数: [color: RGBの色]
///   戻り値: [#rrggbb形式の文字列]
/// }
fn format_hex(color: Rgb) -> String {
    format!("#{:02x}{:02x}{:02x}", color[0], color[1], color[2])
}

/// {
///   責務: [parse_palettes: パレットファイルの文字列を検証し、保存済みパレットの一覧にする]
///   処理: [
///     1: 厳格なJSONとして読み、キーの過不足と形式名を確かめる
///     2: 版が1でなければ未知の版として拒否する
///     3: 各パレットの名前・色を検証し、同名と件数の上限を確かめる
///   ]
///   引数: [text: パレットファイルの内容]
///   戻り値: [ファイルの順のSavedPaletteの一覧。壊れていればPaletteStoreError]
/// }
pub fn parse_palettes(text: &str) -> Result<Vec<SavedPalette>, PaletteStoreError> {
    let invalid = |detail: &str| PaletteStoreError::InvalidFile(detail.to_owned());
    let value = parse_strict_json(text).map_err(|error| {
        PaletteStoreError::InvalidFile(format!("JSONとして読めません: {error}"))
    })?;
    let Value::Object(top) = &value else {
        return Err(invalid("トップレベルはオブジェクトにしてください"));
    };
    if top.len() != 3
        || !["format", "version", "palettes"]
            .iter()
            .all(|key| top.contains_key(*key))
    {
        return Err(invalid(
            "キーは format・version・palettes の3つだけにしてください",
        ));
    }
    if top.get("format").and_then(Value::as_str) != Some(FORMAT) {
        return Err(invalid("形式名が違います"));
    }
    let version = &top["version"];
    if version.as_u64() != Some(VERSION) {
        return Err(PaletteStoreError::UnsupportedVersion(version.to_string()));
    }
    let Some(entries) = top["palettes"].as_array() else {
        return Err(invalid("palettesは配列にしてください"));
    };
    if entries.len() > MAX_PALETTES {
        return Err(PaletteStoreError::Limit(format!(
            "パレットは{MAX_PALETTES}件までです"
        )));
    }
    let mut palettes: Vec<SavedPalette> = Vec::with_capacity(entries.len());
    for entry in entries {
        let Value::Object(item) = entry else {
            return Err(invalid("パレットの項目はオブジェクトにしてください"));
        };
        if item.len() != 2 || !item.contains_key("name") || !item.contains_key("colors") {
            return Err(invalid(
                "パレットの項目のキーは name と colors だけにしてください",
            ));
        }
        let name = clean_name(
            item["name"]
                .as_str()
                .ok_or(PaletteStoreError::InvalidName)?,
        )?;
        if palettes.iter().any(|palette| palette.name == name) {
            return Err(invalid(&format!("同じ名前が複数あります: {name}")));
        }
        let values = item["colors"]
            .as_array()
            .ok_or(PaletteStoreError::InvalidColors)?;
        let colors = values
            .iter()
            .map(|value| {
                value
                    .as_str()
                    .and_then(parse_hex)
                    .ok_or(PaletteStoreError::InvalidColors)
            })
            .collect::<Result<Vec<Rgb>, _>>()?;
        palettes.push(SavedPalette {
            name,
            colors: clean_colors(&colors)?,
        });
    }
    Ok(palettes)
}

/// {
///   責務: [dump_palettes: 保存済みパレットの一覧をファイルの文字列へ変換する]
///   処理: [形式名と版を付け、色を#rrggbb形式にして整形したJSONにし、末尾に改行を付ける]
///   引数: [palettes: SavedPaletteの一覧]
///   戻り値: [改行で終わるJSONの文字列]
/// }
pub fn dump_palettes(palettes: &[SavedPalette]) -> String {
    let entries: Vec<Value> = palettes
        .iter()
        .map(|palette| {
            json!({
                "name": palette.name,
                "colors": palette.colors.iter().map(|color| format_hex(*color)).collect::<Vec<_>>(),
            })
        })
        .collect();
    let document = json!({
        "format": FORMAT,
        "version": VERSION,
        "palettes": entries,
    });
    let mut text = serde_json::to_string_pretty(&document).unwrap_or_default();
    text.push('\n');
    text
}

/// {
///   責務: [load_palettes: 保存済みパレットを読む。ファイルが無い時は空の一覧にする]
///   処理: [
///     1: ファイルが無ければ空の一覧を返す
///     2: 1 MiBを超える、またはUTF-8でないファイルは拒否する
///     3: parse_palettesで検証する（壊れていても書き換えないよう、エラーをそのまま返す）
///   ]
///   引数: [path: 読むパレットファイルのパス]
///   戻り値: [SavedPaletteの一覧。ファイルが無ければ空、壊れていればエラー]
/// }
pub fn load_palettes(path: &Path) -> Result<Vec<SavedPalette>, PaletteStoreError> {
    let file = match File::open(path) {
        Ok(file) => file,
        Err(error) if error.kind() == ErrorKind::NotFound => return Ok(Vec::new()),
        Err(error) => return Err(io_error("パレットファイルを読めません", path, &error)),
    };
    let mut bytes = Vec::new();
    file.take(MAX_FILE_BYTES + 1)
        .read_to_end(&mut bytes)
        .map_err(|error| io_error("パレットファイルを読めません", path, &error))?;
    if u64::try_from(bytes.len()).unwrap_or(u64::MAX) > MAX_FILE_BYTES {
        return Err(PaletteStoreError::InvalidFile(
            "パレットファイルが1 MiBを超えています".to_owned(),
        ));
    }
    let text = std::str::from_utf8(&bytes)
        .map_err(|_| PaletteStoreError::InvalidFile("UTF-8ではありません".to_owned()))?;
    parse_palettes(text)
}

/// {
///   責務: [save_palette: 名前付きでパレットを保存する（既定の待ち時間でロックを取る）]
///   処理: [save_palette_with_timeout を LOCK_TIMEOUT で呼ぶ]
///   引数: [
///     path: 保存先のパレットファイル,
///     name: パレットの名前,
///     colors: RGBの色の並び,
///     replace: 同名のパレットを置き換えるなら真
///   ]
///   戻り値: [成功時は単位値。失敗時は既存のファイルを変えない]
/// }
pub fn save_palette(
    path: &Path,
    name: &str,
    colors: &[Rgb],
    replace: bool,
) -> Result<(), PaletteStoreError> {
    save_palette_with_timeout(path, name, colors, replace, LOCK_TIMEOUT)
}

/// {
///   責務: [save_palette_with_timeout: プロセス間で排他して、パレットを1件保存または置き換える]
///   処理: [
///     1: 名前と色を検証する
///     2: 同じフォルダのロックファイルを期限まで待って取る（取れなければBusyで、何も書かない）
///     3: ロック下でファイルを読み直す（壊れていれば何も書かずに失敗する）
///     4: 同名があれば、replaceが偽ならNameExistsにし、真なら置き換える。無ければ50件の上限を確かめて追加する
///     5: 原子的に書き込み、ロックを手放す
///   ]
///   引数: [
///     path: 保存先のパレットファイル,
///     name: パレットの名前,
///     colors: RGBの色の並び,
///     replace: 同名のパレットを置き換えるなら真,
///     timeout: ロックを待つ最長時間
///   ]
///   戻り値: [成功時は単位値。失敗時は既存のファイルを変えない]
/// }
pub fn save_palette_with_timeout(
    path: &Path,
    name: &str,
    colors: &[Rgb],
    replace: bool,
    timeout: Duration,
) -> Result<(), PaletteStoreError> {
    let _lock = PaletteLock::acquire(path, timeout)?;
    let mut palettes = load_palettes(path)?;
    upsert_palette(&mut palettes, name, colors, replace)?;
    write_palettes(path, &palettes)
}

/// {
///   責務: [delete_palette: 名前の一致する保存済みパレットを1件消す（既定の待ち時間で排他する）]
///   処理: [delete_palette_with_timeoutに既定の待ち時間を渡す]
///   引数: [path: 対象のパレットファイル, name: 消すパレットの名前]
///   戻り値: [成功時は単位値。失敗時は既存のファイルを変えない]
/// }
pub fn delete_palette(path: &Path, name: &str) -> Result<(), PaletteStoreError> {
    delete_palette_with_timeout(path, name, LOCK_TIMEOUT)
}

/// {
///   責務: [delete_palette_with_timeout: プロセス間で排他して、名前の一致するパレットを1件消す]
///   処理: [
///     1: 同じフォルダのロックファイルを期限まで待って取る（取れなければBusyで、何も書かない）
///     2: ロック下でファイルを読み直し、同名の1件を除く（同名が無ければNotFound）
///     3: 原子的に書き込み、ロックを手放す
///   ]
///   引数: [path: 対象のパレットファイル, name: 消すパレットの名前, timeout: ロックを待つ最長時間]
///   戻り値: [成功時は単位値。失敗時は既存のファイルを変えない]
/// }
pub fn delete_palette_with_timeout(
    path: &Path,
    name: &str,
    timeout: Duration,
) -> Result<(), PaletteStoreError> {
    let _lock = PaletteLock::acquire(path, timeout)?;
    let mut palettes = load_palettes(path)?;
    remove_palette(&mut palettes, name)?;
    write_palettes(path, &palettes)
}

/// {
///   責務: [upsert_palette: 一覧へ名前付きパレットを追加または置き換える（ファイルに触れない）]
///   処理: [名前と色を検証し、同名はreplaceが偽ならNameExists、真なら置き換え。無ければ50件の上限を確かめて追加する]
///   引数: [palettes: 対象の一覧, name: 名前, colors: RGBの色の並び, replace: 同名を置き換えるなら真]
///   戻り値: [成功時は単位値。失敗時は一覧を変えない]
/// }
pub fn upsert_palette(
    palettes: &mut Vec<SavedPalette>,
    name: &str,
    colors: &[Rgb],
    replace: bool,
) -> Result<(), PaletteStoreError> {
    let name = clean_name(name)?;
    let colors = clean_colors(colors)?;
    let saved = SavedPalette {
        name: name.clone(),
        colors,
    };
    match palettes.iter().position(|palette| palette.name == name) {
        Some(index) if replace => palettes[index] = saved,
        Some(_) => return Err(PaletteStoreError::NameExists(name)),
        None if palettes.len() >= MAX_PALETTES => {
            return Err(PaletteStoreError::Limit(format!(
                "パレットは{MAX_PALETTES}件までです。不要なものを削除してください"
            )));
        }
        None => palettes.push(saved),
    }
    Ok(())
}

/// {
///   責務: [remove_palette: 一覧から名前の一致するパレットを1件取り除く（ファイルに触れない）]
///   処理: [名前を検証し、同名が無ければNotFound、あれば取り除く]
///   引数: [palettes: 対象の一覧, name: 消すパレットの名前]
///   戻り値: [成功時は単位値。失敗時は一覧を変えない]
/// }
pub fn remove_palette(
    palettes: &mut Vec<SavedPalette>,
    name: &str,
) -> Result<(), PaletteStoreError> {
    let name = clean_name(name)?;
    let before = palettes.len();
    palettes.retain(|palette| palette.name != name);
    if palettes.len() == before {
        return Err(PaletteStoreError::NotFound(name));
    }
    Ok(())
}

/// {
///   責務: [PaletteLock: パレットファイル1つに対するプロセス間ロックの所有者。手放すと自動で解放される]
///   フィールド: [_file: ロックを持つ同フォルダの `.palettes.json.lock`（削除しない）]
///   副作用: [破棄時（プロセス終了を含む）にOSがロックを解放する]
///   エラー: [なし]
///   補足: [規則: ロックファイルは対象と同じフォルダの `.<ファイル名>.lock`、OSの助言ロック、既定5秒、取れなければBusy]
/// }
struct PaletteLock {
    _file: File,
}

impl PaletteLock {
    /// {
    ///   責務: [acquire: ロックファイルを開き、期限までロックを試みる]
    ///   処理: [
    ///     1: フォルダを作り、`.<ファイル名>.lock` を作成または開く（削除しない）
    ///     2: 10msごとに try_lock を試す
    ///     3: 期限を過ぎたらBusyにする
    ///   ]
    ///   引数: [path: パレットファイルのパス, timeout: 待つ最長時間]
    ///   戻り値: [ロック。取れなければBusy、開けなければIo]
    /// }
    fn acquire(path: &Path, timeout: Duration) -> Result<Self, PaletteStoreError> {
        let directory = match path.parent() {
            Some(parent) if !parent.as_os_str().is_empty() => parent,
            _ => Path::new("."),
        };
        fs::create_dir_all(directory)
            .map_err(|error| io_error("パレットのフォルダを作れません", directory, &error))?;
        let name = path.file_name().map_or_else(
            || FILE_NAME.to_owned(),
            |n| n.to_string_lossy().into_owned(),
        );
        let sidecar = directory.join(format!(".{name}.lock"));
        let file = OpenOptions::new()
            .create(true)
            .truncate(false)
            .write(true)
            .open(&sidecar)
            .map_err(|error| io_error("ロックファイルを開けません", &sidecar, &error))?;
        let deadline = Instant::now() + timeout;
        loop {
            match file.try_lock() {
                Ok(()) => return Ok(Self { _file: file }),
                Err(TryLockError::WouldBlock) => {
                    if Instant::now() >= deadline {
                        return Err(PaletteStoreError::Busy(format!(
                            "別のプロセスがパレットを更新中です。しばらくしてからやり直してください: {}",
                            path.display()
                        )));
                    }
                    std::thread::sleep(LOCK_POLL);
                }
                Err(TryLockError::Error(error)) => {
                    return Err(io_error("ロックを取れません", &sidecar, &error));
                }
            }
        }
    }
}

/// {
///   責務: [write_palettes: 一覧を1 MiB以下の文字列にして原子的に書く]
///   処理: [文字列にし、上限を確かめてから write_atomic で書く]
///   引数: [path: 書き込み先, palettes: 書く一覧]
///   戻り値: [成功時は単位値、上限超過はLimit、書けなければIo]
/// }
fn write_palettes(path: &Path, palettes: &[SavedPalette]) -> Result<(), PaletteStoreError> {
    let text = dump_palettes(palettes);
    if u64::try_from(text.len()).unwrap_or(u64::MAX) > MAX_FILE_BYTES {
        return Err(PaletteStoreError::Limit(
            "パレットファイルが1 MiBを超えるため保存しません".to_owned(),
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
fn write_atomic(path: &Path, bytes: &[u8]) -> Result<(), PaletteStoreError> {
    let directory = match path.parent() {
        Some(parent) if !parent.as_os_str().is_empty() => parent,
        _ => Path::new("."),
    };
    fs::create_dir_all(directory)
        .map_err(|error| io_error("パレットのフォルダを作れません", directory, &error))?;
    let sequence = TEMP_COUNTER.fetch_add(1, Ordering::Relaxed);
    let temporary = directory.join(format!(
        ".{FILE_NAME}.{}.{sequence}.tmp",
        std::process::id()
    ));
    if let Err(error) = write_temporary(&temporary, bytes) {
        let _ = fs::remove_file(&temporary);
        return Err(io_error("パレットファイルを書けません", path, &error));
    }
    if let Err(error) = fs::rename(&temporary, path) {
        let _ = fs::remove_file(&temporary);
        return Err(io_error("パレットファイルを書けません", path, &error));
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
fn io_error(action: &str, path: &Path, error: &std::io::Error) -> PaletteStoreError {
    PaletteStoreError::Io(format!("{action}: {} ({error})", path.display()))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

    /// 見本の共通ファイル（Python版のテストも同じファイルを読む）。
    const SHARED_SAMPLE: &str = include_str!("../../../../shared/palettes_sample.json");
    const RED: Rgb = [255, 0, 0];
    const BLUE: Rgb = [0, 0, 255];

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
                "hyper-dot-palette-{label}-{}-{nanos}",
                std::process::id()
            ));
            fs::create_dir_all(&path).expect("テスト用フォルダを作れる");
            Self { path }
        }

        /// {
        ///   責務: [file: フォルダの中のpalettes.jsonのパスを返す]
        ///   処理: [フォルダとファイル名を連結する]
        ///   引数: [self: 一時フォルダ]
        ///   戻り値: [palettes.jsonのパス]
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
    ///   責務: [shared_sample_loads_with_expected_values: 両版で共有する見本を読め、内容が見本どおりであることを検証する]
    ///   処理: [
    ///     1: 見本のJSON文字列を解析する
    ///     2: 名前と色の並びが期待どおりであることを照合する
    ///   ]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn shared_sample_loads_with_expected_values() {
        let palettes = parse_palettes(SHARED_SAMPLE).expect("見本は読める");
        assert_eq!(
            palettes,
            vec![
                SavedPalette {
                    name: "肌色セット".to_owned(),
                    colors: vec![[255, 204, 153], [192, 128, 96], [96, 32, 16]],
                },
                SavedPalette {
                    name: "Gray 3".to_owned(),
                    colors: vec![[0, 0, 0], [128, 128, 128], [255, 255, 255]],
                },
            ]
        );
    }

    /// {
    ///   責務: [dump_then_parse_round_trips: 書いた内容を読み直すと同じ一覧になることを検証する]
    ///   処理: [見本を読み、書き出して読み直し、元と一致することを確かめる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn dump_then_parse_round_trips() {
        let palettes = parse_palettes(SHARED_SAMPLE).expect("見本は読める");
        let text = dump_palettes(&palettes);
        assert!(text.ends_with('\n'));
        assert!(text.contains("\"#ffcc99\""));
        assert_eq!(parse_palettes(&text).expect("書いた内容は読める"), palettes);
    }

    /// {
    ///   責務: [rejects_bad_text: 形式違い・未知の版・不正な名前や色を拒否することを検証する]
    ///   処理: [不正な文字列を順に解析し、すべてエラーになることを確かめる]
    ///   引数: []
    ///   戻り値: [なし、受け入れてしまえばassertionで失敗する]
    /// }
    #[test]
    fn rejects_bad_text() {
        let good = r##""format": "dot-editor-palettes", "version": 1"##;
        let cases = [
            "{not json".to_owned(),
            r##"{"format": "dot-editor-palettes", "format": "x", "version": 1, "palettes": []}"##
                .to_owned(),
            r##"{"format": "other", "version": 1, "palettes": []}"##.to_owned(),
            format!(r##"{{{good}, "palettes": [], "extra": 1}}"##),
            r##"{"format": "dot-editor-palettes", "version": 2, "palettes": []}"##.to_owned(),
            r##"{"format": "dot-editor-palettes", "version": true, "palettes": []}"##.to_owned(),
            r##"{"format": "dot-editor-palettes", "version": 1.0, "palettes": []}"##.to_owned(),
            format!(r##"{{{good}, "palettes": [{{"name": "a", "colors": ["#fff"]}}]}}"##),
            format!(r##"{{{good}, "palettes": [{{"name": "a", "colors": ["#FFFFFF"]}}]}}"##),
            format!(r##"{{{good}, "palettes": [{{"name": "a", "colors": []}}]}}"##),
            format!(r##"{{{good}, "palettes": [{{"name": "  ", "colors": ["#000000"]}}]}}"##),
            format!(
                r##"{{{good}, "palettes": [{{"name": "{}", "colors": ["#000000"]}}]}}"##,
                "x".repeat(41)
            ),
            format!(
                r##"{{{good}, "palettes": [{{"name": "a", "colors": ["#000000"]}}, {{"name": "a", "colors": ["#ffffff"]}}]}}"##
            ),
        ];
        for case in cases {
            assert!(
                parse_palettes(&case).is_err(),
                "受け入れてはいけない: {case}"
            );
        }
    }

    /// {
    ///   責務: [save_replace_and_delete_on_disk: 保存・同名の扱い・削除が一時フォルダのファイルで動くことを検証する]
    ///   処理: [
    ///     1: 保存し、同名は失敗、置き換えは成功することを確かめる
    ///     2: 削除し、無い名前の削除は失敗することを確かめる
    ///   ]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn save_replace_and_delete_on_disk() {
        let dir = TempDir::new("basic");
        let file = dir.file();
        save_palette(&file, "  赤  ", &[RED], false).expect("保存できる");
        assert_eq!(
            save_palette(&file, "赤", &[BLUE], false),
            Err(PaletteStoreError::NameExists("赤".to_owned()))
        );
        save_palette(&file, "赤", &[BLUE], true).expect("置き換えできる");
        assert_eq!(
            load_palettes(&file).expect("読める"),
            vec![SavedPalette {
                name: "赤".to_owned(),
                colors: vec![BLUE],
            }]
        );
        delete_palette(&file, "赤").expect("削除できる");
        assert!(load_palettes(&file).expect("読める").is_empty());
        assert_eq!(
            delete_palette(&file, "赤"),
            Err(PaletteStoreError::NotFound("赤".to_owned()))
        );
    }

    /// {
    ///   責務: [rejects_broken_file_without_overwrite: 壊れたファイルを上書きも削除もせず、内容を残すことを検証する]
    ///   処理: [壊れた内容を書き、保存と削除がエラーになり、内容が変わらないことを確かめる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn rejects_broken_file_without_overwrite() {
        let dir = TempDir::new("broken");
        let file = dir.file();
        fs::write(&file, "{broken").expect("テストファイルを書ける");
        assert!(save_palette(&file, "new", &[RED], false).is_err());
        assert!(delete_palette(&file, "new").is_err());
        assert_eq!(fs::read_to_string(&file).expect("読める"), "{broken");
    }

    /// {
    ///   責務: [limit_fifty_palettes: 保存できる件数は50件までで、同名の置き換えは件数を増やさないことを検証する]
    ///   処理: [50件保存して51件目の失敗を確かめ、置き換えが成功して件数が50のままであることを確かめる]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn limit_fifty_palettes() {
        let dir = TempDir::new("limit");
        let file = dir.file();
        for index in 0..MAX_PALETTES {
            save_palette(&file, &format!("p{index}"), &[RED], false).expect("上限までは保存できる");
        }
        assert!(matches!(
            save_palette(&file, "extra", &[RED], false),
            Err(PaletteStoreError::Limit(_))
        ));
        save_palette(&file, "p0", &[BLUE], true).expect("同名の置き換えは上限に当たらない");
        assert_eq!(load_palettes(&file).expect("読める").len(), MAX_PALETTES);
    }

    /// {
    ///   責務: [oversized_file_is_rejected: 1 MiBを超えるファイルを読まずに拒否することを検証する]
    ///   処理: [上限より1バイト大きいファイルを書き、読込がエラーになることを確かめる]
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
            load_palettes(&file),
            Err(PaletteStoreError::InvalidFile(_))
        ));
    }

    /// {
    ///   責務: [default_path_uses_config_folder: 既定の場所がdot_editorフォルダのpalettes.jsonであることを検証する]
    ///   処理: [HOMEが決まっている環境で、末尾の部品を確かめる（Windowsでは別の既定の場所）]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    /// }
    #[test]
    fn default_path_uses_config_folder() {
        if let Some(path) = default_palette_path() {
            assert!(path.ends_with(Path::new("dot_editor").join(FILE_NAME)));
        }
    }
}
