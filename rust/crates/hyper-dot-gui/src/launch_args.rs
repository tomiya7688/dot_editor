//! 起動引数（--open など）の解析と、結果ファイルの内容・終了値。画面（egui）には依存しない。
//! 仕様の正本は docs/design/gui-launch-args.md。

use std::path::{Path, PathBuf};

///  {
///    責務: [MAX_SIDE: --canvas と --export-size の1辺の上限（8Kの設計と同じ）]
///    フィールド: [なし（定数）]
/// }
pub const MAX_SIDE: u32 = 8192;

///  {
///    責務: [MAX_PIXELS: --canvas と --export-size の画素数の上限（8192×8192の33,177,600画素）]
///    フィールド: [なし（定数）]
/// }
pub const MAX_PIXELS: u64 = 33_177_600;

///  {
///    責務: [LaunchArgs: 解析済みの起動引数を表す]
///    フィールド: [
///   open: 開く対象（作品JSONまたは画像）,
///   canvas: 画像を開くときの作品の大きさ（幅, 高さ）。無ければ画像の大きさ,
///   export: 「書き出して終了」の書き出し先,
///   export_size: 書き出しの解像度（幅, 高さ）。無ければ作品の表示中の大きさ,
///   overwrite: 書き出し先の既存ファイルの上書きを許すか,
///   result: 結果ファイルの場所
///   ]
/// }
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LaunchArgs {
    pub open: PathBuf,
    pub canvas: Option<(u32, u32)>,
    pub export: Option<PathBuf>,
    pub export_size: Option<(u32, u32)>,
    pub overwrite: bool,
    pub result: Option<PathBuf>,
}

///  {
///    責務: [LaunchError: 引数の誤りを表す]
///    フィールド: [message: 理由（短い日本語）, result: 誤りの時点で分かった結果ファイルの場所（あれば結果へ error を書く）]
/// }
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LaunchError {
    pub message: String,
    pub result: Option<PathBuf>,
}

///  {
///    責務: [LaunchStatus: 終了の種類（結果ファイルの status と終了値の元）を表す]
///    フィールド: [
///   Exported: 書き出して終了した（書き出し先の表記・幅・高さ）,
///   Cancelled: 書き出さずに閉じた,
///   Error: 誤りで終了した（理由）
///   ]
/// }
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum LaunchStatus {
    Exported {
        output: String,
        width: u32,
        height: u32,
    },
    Cancelled,
    Error(String),
}

///  {
///    責務: [parse_args: 起動引数を読み、誤りを検出する]
///    処理: [未実装]
///    引数: [args: 実行ファイル名を除いた引数の列]
///    戻り値: [引数なしならOk(None)。誤りならLaunchError]
/// }
pub fn parse_args(args: &[String]) -> Result<Option<LaunchArgs>, LaunchError> {
    if args.is_empty() {
        return Ok(None);
    }
    parse_inner(args).map(Some).map_err(|message| LaunchError {
        message,
        result: scan_result(args),
    })
}

///  {
///    責務: [exit_code: 終了の種類から終了値を返す]
///    処理: [未実装]
///    引数: [status: 終了の種類]
///    戻り値: [終了値（0・2・3）]
/// }
pub fn exit_code(status: &LaunchStatus) -> i32 {
    match status {
        LaunchStatus::Exported { .. } => 0,
        LaunchStatus::Error(_) => 2,
        LaunchStatus::Cancelled => 3,
    }
}

///  {
///    責務: [result_json: 結果ファイルの内容（UTF-8のJSON）を作る]
///    処理: [未実装]
///    引数: [status: 終了の種類]
///    戻り値: [JSON文字列]
/// }
pub fn result_json(status: &LaunchStatus) -> String {
    match status {
        LaunchStatus::Exported {
            output,
            width,
            height,
        } => format!(
            "{{\"version\": 1, \"status\": \"exported\", \"output\": {}, \"width\": {width}, \"height\": {height}}}",
            json_string(output)
        ),
        LaunchStatus::Cancelled => {
            "{\"version\": 1, \"status\": \"cancelled\", \"output\": null}".to_owned()
        }
        LaunchStatus::Error(message) => format!(
            "{{\"version\": 1, \"status\": \"error\", \"output\": null, \"message\": {}}}",
            json_string(message)
        ),
    }
}

///  {
///    責務: [check_export_target: 書き出し先の既存ファイルを確かめる]
///    処理: [未実装]
///    引数: [args: 解析済みの起動引数]
///    戻り値: [問題なければOk。既存で上書き不可なら理由]
/// }
pub fn check_export_target(args: &LaunchArgs) -> Result<(), String> {
    match &args.export {
        Some(path) if path.exists() && !args.overwrite => {
            Err("書き出し先が既にあります。--overwriteを付けてください".to_owned())
        }
        _ => Ok(()),
    }
}

///  {
///    責務: [write_result: 結果ファイルを一時ファイル経由で書く]
///    処理: [未実装]
///    引数: [path: 結果ファイル, status: 終了の種類]
///    戻り値: [成功はOk。失敗は理由]
/// }
pub fn write_result(path: &Path, status: &LaunchStatus) -> Result<(), String> {
    crate::session::write_atomically(path, result_json(status).as_bytes())
}

///  {
///    責務: [json_string: 文字列をJSONの文字列リテラルにする]
///    処理: [引用符・円記号・制御文字を逃がし、日本語はそのまま（UTF-8）残す]
///    引数: [text: 元の文字列]
///    戻り値: [引用符つきのJSON文字列]
/// }
fn json_string(text: &str) -> String {
    let mut out = String::from("\"");
    for ch in text.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if u32::from(c) < 0x20 => out.push_str(&format!("\\u{:04x}", u32::from(c))),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

///  {
///    責務: [scan_result: 誤りの引数の中から --result の値だけを拾う]
///    処理: [--result の次が引数名でなければ、そのパスを返す（誤りの結果へ error を書くため）]
///    引数: [args: 引数の列]
///    戻り値: [結果ファイルの場所。分からなければNone]
/// }
fn scan_result(args: &[String]) -> Option<PathBuf> {
    let at = args.iter().position(|arg| arg == "--result")?;
    args.get(at + 1)
        .filter(|value| !value.starts_with("--"))
        .map(PathBuf::from)
}

///  {
///    責務: [take_path: 引数名の次の値（パス）を取り出す]
///    処理: [値が無い・引数名なら誤りにする]
///    引数: [args: 引数の列, at: 引数名の位置, name: 引数名]
///    戻り値: [パス。無ければ理由]
/// }
fn take_path(args: &[String], at: usize, name: &str) -> Result<PathBuf, String> {
    match args.get(at + 1) {
        Some(value) if !value.starts_with("--") => Ok(PathBuf::from(value)),
        _ => Err(format!("{name} にはパスが必要です")),
    }
}

///  {
///    責務: [take_size: 引数名の次の N または W H を読む]
///    処理: [引数名で始まらない最大2個の値を数として読み、1個ならN×Nにする。正の整数・8K以下・画素数の上限内だけを通す]
///    引数: [args: 引数の列, at: 引数名の位置, name: 引数名]
///    戻り値: [(幅, 高さ)と、読んだ値の個数。誤りは理由]
/// }
fn take_size(args: &[String], at: usize, name: &str) -> Result<((u32, u32), usize), String> {
    let values: Vec<&String> = args[at + 1..]
        .iter()
        .take(2)
        .take_while(|value| !value.starts_with("--"))
        .collect();
    let parse = |text: &String| -> Result<u32, String> {
        match text.parse::<u32>() {
            Ok(number) if (1..=MAX_SIDE).contains(&number) => Ok(number),
            _ => Err(format!(
                "{name} の値は1以上{MAX_SIDE}以下の整数にしてください: {text}"
            )),
        }
    };
    let (width, height) = match values.as_slice() {
        [one] => (parse(one)?, parse(one)?),
        [w, h] => (parse(w)?, parse(h)?),
        _ => return Err(format!("{name} には N または W H が必要です")),
    };
    if u64::from(width) * u64::from(height) > MAX_PIXELS {
        return Err(format!(
            "{name} の画素数が上限（{MAX_PIXELS}画素）を超えています"
        ));
    }
    Ok(((width, height), values.len()))
}

///  {
///    責務: [parse_inner: 引数の列を1つずつ読み、組合せを確かめる]
///    処理: [引数名ごとに値を読み、重複・不明な引数・--open なしの組合せを誤りにする]
///    引数: [args: 空でない引数の列]
///    戻り値: [解析結果。誤りは理由]
/// }
fn parse_inner(args: &[String]) -> Result<LaunchArgs, String> {
    let mut open = None;
    let mut canvas = None;
    let mut export = None;
    let mut export_size = None;
    let mut overwrite = false;
    let mut result = None;
    let mut at = 0;
    while at < args.len() {
        let name = args[at].as_str();
        let consumed = match name {
            "--open" => set_once(&mut open, name, take_path(args, at, name)?)?,
            "--export" => set_once(&mut export, name, take_path(args, at, name)?)?,
            "--result" => set_once(&mut result, name, take_path(args, at, name)?)?,
            "--canvas" | "--export-size" => {
                let (size, count) = take_size(args, at, name)?;
                let slot = if name == "--canvas" {
                    &mut canvas
                } else {
                    &mut export_size
                };
                set_once(slot, name, size)?;
                count
            }
            "--overwrite" => {
                if overwrite {
                    return Err("--overwrite が重複しています".to_owned());
                }
                overwrite = true;
                0
            }
            other => return Err(format!("不明な引数です: {other}")),
        };
        at += 1 + consumed;
    }
    let Some(open) = open else {
        return Err("--open が必要です（他の引数は --open と一緒に使います）".to_owned());
    };
    Ok(LaunchArgs {
        open,
        canvas,
        export,
        export_size,
        overwrite,
        result,
    })
}

///  {
///    責務: [set_once: 同じ引数が2回指定されたら誤りにして、値を入れる]
///    処理: [空の入れ物にだけ値を入れる。パス引数の値の個数1を返す（大きさの引数は呼び出し側が個数を数える）]
///    引数: [slot: 入れ物, name: 引数名, value: 値]
///    戻り値: [読んだ値の個数1。重複は理由]
/// }
fn set_once<T>(slot: &mut Option<T>, name: &str, value: T) -> Result<usize, String> {
    if slot.is_some() {
        return Err(format!("{name} が重複しています"));
    }
    *slot = Some(value);
    Ok(1)
}

#[cfg(test)]
mod tests {
    use super::*;

    ///  {
    ///    責務: [args: 文字列の列を引数の列へ変える]
    ///    処理: [各文字列を所有する文字列へ複製して順に集める]
    ///    引数: [items: 文字列の並び]
    ///    戻り値: [引数の列]
    /// }
    fn args(items: &[&str]) -> Vec<String> {
        items.iter().map(|item| (*item).to_owned()).collect()
    }

    ///  {
    ///    責務: [parse_err: 誤りになる引数の理由を取り出す]
    ///    処理: [parse_args に通し、誤りになった結果だけを取り出す]
    ///    引数: [items: 文字列の並び]
    ///    戻り値: [誤りの内容。誤りでなければパニック]
    /// }
    fn parse_err(items: &[&str]) -> LaunchError {
        parse_args(&args(items)).expect_err("誤りになるはず")
    }

    ///  {
    ///    責務: [no_args_is_normal_start: 引数なしは通常の起動になることを確かめる]
    ///    処理: [引数を空で読ませ、通常起動を表す None になるかを比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn no_args_is_normal_start() {
        assert_eq!(parse_args(&[]), Ok(None));
    }

    ///  {
    ///    責務: [parses_full_set: すべての引数が読めることを確かめる]
    ///    処理: [全部の引数を一度に読ませ、各項目の値を比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn parses_full_set() {
        let parsed = parse_args(&args(&[
            "--open",
            "a.png",
            "--canvas",
            "32",
            "16",
            "--export",
            "o.png",
            "--export-size",
            "64",
            "--overwrite",
            "--result",
            "r.json",
        ]))
        .expect("読める")
        .expect("起動引数あり");
        assert_eq!(parsed.open, PathBuf::from("a.png"));
        assert_eq!(parsed.canvas, Some((32, 16)));
        assert_eq!(parsed.export, Some(PathBuf::from("o.png")));
        assert_eq!(parsed.export_size, Some((64, 64)));
        assert!(parsed.overwrite);
        assert_eq!(parsed.result, Some(PathBuf::from("r.json")));
    }

    ///  {
    ///    責務: [open_only_has_defaults: --open だけなら他は既定になることを確かめる]
    ///    処理: [--open だけを読ませ、他の項目が既定値のままかを比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn open_only_has_defaults() {
        let parsed = parse_args(&args(&["--open", "a.json"])).unwrap().unwrap();
        assert_eq!(parsed.canvas, None);
        assert_eq!(parsed.export, None);
        assert_eq!(parsed.export_size, None);
        assert!(!parsed.overwrite);
        assert_eq!(parsed.result, None);
    }

    ///  {
    ///    責務: [options_need_open: --open が無いと他の引数が誤りになることを確かめる]
    ///    処理: [--open の無い組を順に読ませ、誤りの内容に --open が含まれるかを比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn options_need_open() {
        for items in [
            vec!["--export", "o.png"],
            vec!["--export-size", "8"],
            vec!["--overwrite"],
            vec!["--result", "r.json"],
            vec!["--canvas", "8"],
        ] {
            assert!(parse_err(&items).message.contains("--open"), "{items:?}");
        }
    }

    ///  {
    ///    責務: [rejects_bad_values: 不明な引数・値の欠落・不正な値・重複が誤りになることを確かめる]
    ///    処理: [不明な引数・値の欠落・不正な値・重複を順に読ませ、すべて誤りになるかを比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn rejects_bad_values() {
        for items in [
            vec!["--open"],
            vec!["--open", "a.png", "--bogus"],
            vec!["--open", "a.png", "stray"],
            vec!["--open", "a.png", "--canvas"],
            vec!["--open", "a.png", "--canvas", "0"],
            vec!["--open", "a.png", "--canvas", "-3"],
            vec!["--open", "a.png", "--canvas", "x"],
            vec!["--open", "a.png", "--canvas", "8", "8", "8"],
            vec!["--open", "a.png", "--canvas", "8193"],
            vec!["--open", "a.png", "--export-size", "8192", "8192", "8"],
            vec!["--open", "a.png", "--open", "b.png"],
            vec!["--open", "a.png", "--export"],
            vec!["--open", "a.png", "--result"],
            vec!["--open", "a.png", "--overwrite", "--overwrite"],
        ] {
            assert!(parse_args(&args(&items)).is_err(), "{items:?}");
        }
    }

    ///  {
    ///    責務: [pixel_limit_is_enforced: 8Kの画素数の上限が守られることを確かめる]
    ///    処理: [8192 x 4050 は通り、8192 x 4051 は誤りになるかを比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn pixel_limit_is_enforced() {
        let ok = parse_args(&args(&["--open", "a", "--canvas", "8192", "4050"]));
        assert!(ok.is_ok());
        let too_many = parse_args(&args(&["--open", "a", "--canvas", "8192", "4051"]));
        assert!(too_many.is_err());
    }

    ///  {
    ///    責務: [error_keeps_result_path: 誤りでも指定済みの結果ファイルの場所が分かることを確かめる]
    ///    処理: [結果ファイルの指定の後に不明な引数を置いて読ませ、誤りの結果に結果ファイルの場所が残るかを比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn error_keeps_result_path() {
        let error = parse_err(&["--result", "r.json", "--bogus"]);
        assert_eq!(error.result, Some(PathBuf::from("r.json")));
    }

    ///  {
    ///    責務: [exit_codes_match_spec: 終了値が設計書の表どおりであることを確かめる]
    ///    処理: [書き出し済みは0、誤りは2、取消は3を返すかを比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn exit_codes_match_spec() {
        let exported = LaunchStatus::Exported {
            output: "o.png".to_owned(),
            width: 1,
            height: 1,
        };
        assert_eq!(exit_code(&exported), 0);
        assert_eq!(exit_code(&LaunchStatus::Error("x".to_owned())), 2);
        assert_eq!(exit_code(&LaunchStatus::Cancelled), 3);
    }

    ///  {
    ///    責務: [result_json_has_expected_fields: 結果のJSONの内容を確かめる]
    ///    処理: [書き出し済み・取消・誤りの結果を作り、期待するJSONの文字列と比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn result_json_has_expected_fields() {
        let exported = LaunchStatus::Exported {
            output: "sprite_out.png".to_owned(),
            width: 64,
            height: 48,
        };
        assert_eq!(
            result_json(&exported),
            r#"{"version": 1, "status": "exported", "output": "sprite_out.png", "width": 64, "height": 48}"#
        );
        assert_eq!(
            result_json(&LaunchStatus::Cancelled),
            r#"{"version": 1, "status": "cancelled", "output": null}"#
        );
        assert_eq!(
            result_json(&LaunchStatus::Error("読めません \"x\"\n".to_owned())),
            r#"{"version": 1, "status": "error", "output": null, "message": "読めません \"x\"\n"}"#
        );
    }

    ///  {
    ///    責務: [unique_dir: テスト用の空のフォルダを作る]
    ///    処理: [同じ名前のフォルダを消してから空のフォルダを作り直す]
    ///    引数: [name: フォルダ名の一部]
    ///    戻り値: [フォルダのパス]
    /// }
    fn unique_dir(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("hdgui-launch-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).expect("フォルダを作れる");
        dir
    }

    ///  {
    ///    責務: [existing_export_needs_overwrite: 既存の書き出し先は --overwrite が無ければ誤りになることを確かめる]
    ///    処理: [既存・新規・未指定の書き出し先と --overwrite の有無を変えて書き出し先の確認を呼び、結果を比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn existing_export_needs_overwrite() {
        let dir = unique_dir("exists");
        let target = dir.join("o.png");
        std::fs::write(&target, b"x").unwrap();
        let mut launch = LaunchArgs {
            open: PathBuf::from("a.png"),
            canvas: None,
            export: Some(target.clone()),
            export_size: None,
            overwrite: false,
            result: None,
        };
        assert!(check_export_target(&launch).is_err_and(|m| m.contains("--overwrite")));
        launch.overwrite = true;
        assert!(check_export_target(&launch).is_ok());
        launch.overwrite = false;
        launch.export = Some(dir.join("new.png"));
        assert!(check_export_target(&launch).is_ok());
        launch.export = None;
        assert!(check_export_target(&launch).is_ok());
        let _ = std::fs::remove_dir_all(&dir);
    }

    ///  {
    ///    責務: [write_result_replaces_file: 結果ファイルが書かれ、一時ファイルが残らないことを確かめる]
    ///    処理: [既存の結果ファイルを置き換え、一時ファイルが残らないことと、書き込み先のフォルダが無い時の失敗を比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn write_result_replaces_file() {
        let dir = unique_dir("result");
        let path = dir.join("r.json");
        std::fs::write(&path, b"old").unwrap();
        write_result(&path, &LaunchStatus::Cancelled).expect("書ける");
        assert_eq!(
            std::fs::read_to_string(&path).unwrap(),
            result_json(&LaunchStatus::Cancelled)
        );
        assert_eq!(std::fs::read_dir(&dir).unwrap().count(), 1);
        let missing = dir.join("none").join("r.json");
        assert!(write_result(&missing, &LaunchStatus::Cancelled).is_err());
        let _ = std::fs::remove_dir_all(&dir);
    }
}
