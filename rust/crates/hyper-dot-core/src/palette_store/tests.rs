//! テスト（ファイルサイズ規約のため本体から分離）。

use super::*;
use std::time::{SystemTime, UNIX_EPOCH};

/// 見本の共通ファイル（Python版のテストも同じファイルを読む）。
const SHARED_SAMPLE: &str = include_str!("../../../../../shared/palettes_sample.json");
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
