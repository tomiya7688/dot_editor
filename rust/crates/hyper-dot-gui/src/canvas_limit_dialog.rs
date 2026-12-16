//! 作品の合計画素数の上限（MiB）を変える小さな窓。入力の検証・保存の結果は CanvasLimitState（画面に依存しない）に置き、テストで確かめる。
//! 保存は canvas_limits.json へ save_canvas_limits で書く。壊れたファイルは上書きせず、理由を窓の中に出す（窓は閉じない）。
//! 画面の描画は show が行う。窓の作りは color_dialog.rs と同じにする。

use std::path::Path;

use eframe::egui::{self, Color32};
use hyper_dot_core::canvas_limits::{
    CanvasLimits, CanvasLimitsError, DEFAULT_MAX_MEMORY_MIB, MAX_MAX_MEMORY_MIB,
    MIN_MAX_MEMORY_MIB, save_canvas_limits,
};

/// {
///   責務: [DIALOG_TITLE: 作品の上限の窓の題名]
///   処理: [固定の文字列を保持する]
///   フィールド: [日本語の題名]
///   副作用: [なし]
///   エラー: [なし]
///   補足: [Python版の窓の題名（作品の上限（合計画素数））と同じ]
/// }
pub const DIALOG_TITLE: &str = "作品の上限（合計画素数）";

/// {
///   責務: [ERROR_COLOR: 理由（失敗・壊れている旨）を出す赤い文字の色]
///   処理: [固定の色を保持する]
///   フィールド: [赤い文字の色]
///   副作用: [なし]
///   エラー: [なし]
///   補足: [Python版の赤字（#b00020）と同じ]
/// }
const ERROR_COLOR: Color32 = Color32::from_rgb(0xb0, 0x00, 0x20);

/// {
///   責務: [LimitEvent: 窓が閉じる理由を伝える]
///   フィールド: [
///     Saved: 保存に成功した上限（呼び出し側は作品の上限へ反映する）,
///     Cancelled: キャンセル・×・Escで変更なし
///   ]
///   副作用: [なし]
///   エラー: [なし]
/// }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LimitEvent {
    Saved(CanvasLimits),
    Cancelled,
}

/// {
///   責務: [CanvasLimitState: 窓の入力欄の文字・注意の文・失敗の理由を保持する]
///   フィールド: [
///     text: 入力欄の文字,
///     notice: 窓を開いた時の注意（設定ファイルが壊れている旨。無ければNone）,
///     error: 直近の保存の失敗の理由（無ければNone）
///   ]
///   副作用: [なし（値の変更だけを行う。窓は show が描く）]
///   エラー: [なし（失敗は error に記録する）]
///   補足: [保存は save を通す。失敗しても閉じる判断は呼び出し側が行う]
/// }
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CanvasLimitState {
    text: String,
    notice: Option<String>,
    error: Option<String>,
}

impl CanvasLimitState {
    /// {
    ///   責務: [new: 現在の上限を入力欄に入れた状態を作る]
    ///   処理: [現在のMiB値を文字にして入力欄に入れ、注意の文を受け取る。理由はまだ無い]
    ///   引数: [
    ///     current_mib: 現在の上限（MiB）,
    ///     notice: 窓を開いた時の注意（無ければNone）
    ///   ]
    ///   戻り値: [作った状態]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    pub fn new(current_mib: u64, notice: Option<String>) -> Self {
        Self {
            text: current_mib.to_string(),
            notice,
            error: None,
        }
    }

    /// {
    ///   責務: [text: 入力欄の文字を返す]
    ///   処理: [保持している文字を借りて返す]
    ///   引数: [self: 対象の状態]
    ///   戻り値: [入力欄の文字]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    pub fn text(&self) -> &str {
        &self.text
    }

    /// {
    ///   責務: [notice: 窓を開いた時の注意の文を返す]
    ///   処理: [注意があれば借りて返す]
    ///   引数: [self: 対象の状態]
    ///   戻り値: [注意の文。無ければNone]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    pub fn notice(&self) -> Option<&str> {
        self.notice.as_deref()
    }

    /// {
    ///   責務: [error: 直近の保存の失敗の理由を返す]
    ///   処理: [理由があれば借りて返す]
    ///   引数: [self: 対象の状態]
    ///   戻り値: [失敗の理由。無ければNone]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    pub fn error(&self) -> Option<&str> {
        self.error.as_deref()
    }

    /// {
    ///   責務: [type_text: 入力欄の文字を置き換える]
    ///   処理: [文字だけを入れ替える。直近の理由は次の保存まで残す（Python版と同じ）]
    ///   引数: [self: 対象の状態, text: 入力欄の新しい文字]
    ///   戻り値: [なし]
    ///   副作用: [入力欄の文字を変える（保存はしない）]
    ///   エラー: [なし]
    /// }
    pub fn type_text(&mut self, text: String) {
        self.text = text;
    }

    /// {
    ///   責務: [save: 入力を検証して保存し、成功なら確定した上限を返す]
    ///   処理: [
    ///     1: 入力を範囲と整数として検証し、失敗なら理由を入れて何も書かない
    ///     2: 保存先が無ければ理由を入れて何も書かない
    ///     3: save_canvas_limits で書く。失敗（壊れたファイルを含む）は理由を入れ、既存のファイルは変えない
    ///     4: 成功なら理由を消し、確定した上限を返す
    ///   ]
    ///   引数: [self: 対象の状態, path: 保存先の設定ファイル（決まらない時はNone）]
    ///   戻り値: [保存に成功した上限。失敗ならNone（理由は error に入る）]
    ///   副作用: [成功時と失敗時に error を変える。成功時だけ設定ファイルを書く]
    ///   エラー: [なし（失敗は error に記録する）]
    /// }
    pub fn save(&mut self, path: Option<&Path>) -> Option<CanvasLimits> {
        let limits = match parse_mib_text(&self.text) {
            Ok(limits) => limits,
            Err(message) => {
                self.error = Some(message);
                return None;
            }
        };
        let Some(path) = path else {
            self.error = Some(no_path_message());
            return None;
        };
        match save_canvas_limits(path, &limits) {
            Ok(()) => {
                self.error = None;
                Some(limits)
            }
            Err(error) => {
                self.error = Some(save_failed_message(&error));
                None
            }
        }
    }
}

/// {
///   責務: [parse_mib_text: 入力欄の文字を上限（MiB）として検証する]
///   処理: [
///     1: 前後の空白を除き、数字だけか確かめる（数字以外・空は理由を返す）
///     2: 桁あふれは範囲外として扱う
///     3: CanvasLimits::new で範囲（128〜16384）を検証する
///   ]
///   引数: [text: 入力欄の文字]
///   戻り値: [検証できた上限。失敗なら利用者に出す理由の文]
///   副作用: [なし]
///   エラー: [数字以外・範囲外は Err（理由の文）]
/// }
pub fn parse_mib_text(text: &str) -> Result<CanvasLimits, String> {
    let clean = text.trim();
    if clean.is_empty() || !clean.bytes().all(|byte| byte.is_ascii_digit()) {
        return Err(format!(
            "作品の合計画素数の上限（MiB）は{MIN_MAX_MEMORY_MIB}から{MAX_MAX_MEMORY_MIB}の整数で入力してください: {clean}"
        ));
    }
    // 桁があふれる値は範囲外として扱う（u64::MAXは必ず範囲外になる）
    let value = clean.parse::<u64>().unwrap_or(u64::MAX);
    CanvasLimits::new(value).map_err(|error| error.to_string())
}

/// {
///   責務: [no_path_message: 保存先が決まらない時の理由の文を作る]
///   処理: [保存していないことと理由を1文にする]
///   引数: []
///   戻り値: [説明の文]
///   副作用: [なし]
///   エラー: [なし]
/// }
fn no_path_message() -> String {
    "設定フォルダが決まらないため、保存していません".to_owned()
}

/// {
///   責務: [save_failed_message: 保存の失敗を、既存のファイルを変えていない旨と理由の文にする]
///   処理: [失敗の詳細の文の前に、既存のファイルを変えていないことを添える]
///   引数: [error: save_canvas_limits の失敗]
///   戻り値: [説明の文]
///   副作用: [なし]
///   エラー: [なし]
/// }
fn save_failed_message(error: &CanvasLimitsError) -> String {
    format!("保存できません（既存のファイルは変えていません）: {error}")
}

/// {
///   責務: [saved_message: 保存に成功した時に画面下部へ出す文を作る]
///   処理: [確定した上限のMiBを1文に入れる]
///   引数: [limits: 保存した上限]
///   戻り値: [説明の文]
///   副作用: [なし]
///   エラー: [なし]
/// }
pub fn saved_message(limits: CanvasLimits) -> String {
    format!("作品の上限を{}MiBにしました", limits.max_memory_mib())
}

/// {
///   責務: [default_hint: 既定の値の注記の文を作る]
///   処理: [既定のMiB値を文にする]
///   引数: []
///   戻り値: [注記の文]
///   副作用: [なし]
///   エラー: [なし]
/// }
fn default_hint() -> String {
    format!("既定は{DEFAULT_MAX_MEMORY_MIB} MiB")
}

/// {
///   責務: [show: 作品の上限の窓を描き、閉じる理由があれば返す]
///   処理: [
///     1: 窓を描き、中身（説明・入力欄・注意・理由・保存とキャンセル）を置く
///     2: 窓の×が押された時とEscの時はキャンセルとする（変更しない）
///   ]
///   引数: [
///     ctx: 画面全体のコンテキスト,
///     state: 窓の状態（変更される）,
///     path: 保存先の設定ファイル（決まらない時はNone）
///   ]
///   戻り値: [保存成功かキャンセルで閉じる時は Some、開いたままは None]
///   副作用: [窓を描く。保存成功時は設定ファイルを書く。状態を変えることがある]
///   エラー: [なし（失敗は窓の中に出す）]
/// }
pub fn show(
    ctx: &egui::Context,
    state: &mut CanvasLimitState,
    path: Option<&Path>,
) -> Option<LimitEvent> {
    let mut event = None;
    let mut open = true;
    let _response = egui::Window::new(DIALOG_TITLE)
        .collapsible(false)
        .resizable(false)
        .open(&mut open)
        .show(ctx, |ui| {
            event = window_body(ui, state, path);
        });
    if !open {
        return Some(LimitEvent::Cancelled);
    }
    if event.is_none() && ctx.input(|input| input.key_pressed(egui::Key::Escape)) {
        return Some(LimitEvent::Cancelled);
    }
    event
}

/// {
///   責務: [window_body: 窓の中身を描き、押された操作の結果を返す]
///   処理: [
///     1: 説明・注意・入力欄を描く。入力欄でEnterが押されたら保存と同じ扱いにする
///     2: 直近の理由があれば赤字で出す
///     3: 保存（成功なら閉じる）とキャンセルのボタンを置く
///   ]
///   引数: [ui: 窓の描画先, state: 窓の状態（変更される）, path: 保存先の設定ファイル]
///   戻り値: [閉じる時は Some、開いたままは None]
///   副作用: [部品を描き、保存の操作があれば設定ファイルを書く]
///   エラー: [なし]
/// }
fn window_body(
    ui: &mut egui::Ui,
    state: &mut CanvasLimitState,
    path: Option<&Path>,
) -> Option<LimitEvent> {
    ui.label(format!(
        "保持している全レイヤーの合計の上限（MiB）。{MIN_MAX_MEMORY_MIB}〜{MAX_MAX_MEMORY_MIB}の整数で入力します（{}）。",
        default_hint()
    ));
    if let Some(notice) = state.notice() {
        ui.label(egui::RichText::new(notice).color(ERROR_COLOR));
    }
    let mut text = state.text().to_owned();
    let response = ui.add(egui::TextEdit::singleline(&mut text).desired_width(120.0));
    if response.changed() {
        state.type_text(text);
    }
    // 入力欄でEnterを押したら、保存ボタンと同じ扱いにする
    let enter = response.lost_focus() && ui.input(|input| input.key_pressed(egui::Key::Enter));
    if let Some(error) = state.error() {
        ui.label(egui::RichText::new(error).color(ERROR_COLOR));
    }
    let mut event = None;
    ui.horizontal(|ui| {
        if (ui.button("保存").clicked() || enter)
            && let Some(limits) = state.save(path)
        {
            event = Some(LimitEvent::Saved(limits));
        }
        if ui.button("キャンセル").clicked() {
            event = Some(LimitEvent::Cancelled);
        }
    });
    event
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;
    use std::time::{SystemTime, UNIX_EPOCH};

    use hyper_dot_core::canvas_limits::{FILE_NAME, read_canvas_limits};

    /// {
    ///   責務: [TempDir: テストごとの一時フォルダを作り、終わったら消す]
    ///   フィールド: [path: 作ったフォルダのパス]
    ///   副作用: [作成時にフォルダを作り、破棄時に中身ごと消す]
    ///   エラー: [作れない時はpanicする（テスト専用）]
    /// }
    struct TempDir {
        path: std::path::PathBuf,
    }

    impl TempDir {
        /// {
        ///   責務: [new: 一意な名前の一時フォルダを作る]
        ///   処理: [OSの一時フォルダの下に、プロセスIDと時刻で名前を決めて作る]
        ///   引数: [label: 名前に入れる目印]
        ///   戻り値: [作った一時フォルダ]
        ///   副作用: [フォルダを作る]
        ///   エラー: [作れない時はpanicする]
        /// }
        fn new(label: &str) -> Self {
            let nanos = SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .map_or(0, |duration| duration.as_nanos());
            let path = std::env::temp_dir().join(format!(
                "hyper-dot-limit-dialog-{label}-{}-{nanos}",
                std::process::id()
            ));
            fs::create_dir_all(&path).expect("テスト用フォルダを作れる");
            Self { path }
        }

        /// {
        ///   責務: [file: フォルダの中のcanvas_limits.jsonのパスを返す]
        ///   処理: [フォルダとファイル名を連結する]
        ///   引数: [self: 一時フォルダ]
        ///   戻り値: [設定ファイルのパス]
        ///   副作用: [なし]
        ///   エラー: [なし]
        /// }
        fn file(&self) -> std::path::PathBuf {
            self.path.join(FILE_NAME)
        }
    }

    impl Drop for TempDir {
        /// {
        ///   責務: [drop: 一時フォルダを中身ごと消す]
        ///   処理: [再帰的に削除し、失敗は無視する]
        ///   引数: [self: 破棄する一時フォルダ]
        ///   戻り値: [なし]
        ///   副作用: [フォルダを消す]
        ///   エラー: [なし]
        /// }
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.path);
        }
    }

    /// {
    ///   責務: [new_shows_current_value: 窓を開いた時の入力欄が現在の値と注意を映すことを確かめる]
    ///   処理: [現在の値と注意を与えて作り、入力欄の文字と注意を見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn new_shows_current_value() {
        let state = CanvasLimitState::new(DEFAULT_MAX_MEMORY_MIB, None);
        assert_eq!(state.text(), "4160");
        assert_eq!(state.notice(), None);
        assert_eq!(state.error(), None);
        let broken = CanvasLimitState::new(4160, Some("壊れています".to_owned()));
        assert_eq!(broken.notice(), Some("壊れています"));
    }

    /// {
    ///   責務: [parse_accepts_range_and_trims: 範囲内の整数と前後の空白を受け入れ、範囲の両端を確かめる]
    ///   処理: [128・16384・空白つきの4160を受理し、範囲外の両端を拒否する]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn parse_accepts_range_and_trims() {
        assert_eq!(parse_mib_text("128").expect("下限").max_memory_mib(), 128);
        assert_eq!(
            parse_mib_text("16384").expect("上限").max_memory_mib(),
            16_384
        );
        assert_eq!(
            parse_mib_text("  4160 ")
                .expect("空白は除く")
                .max_memory_mib(),
            4160
        );
        assert!(parse_mib_text("127").is_err());
        assert!(parse_mib_text("16385").is_err());
    }

    /// {
    ///   責務: [parse_rejects_non_digits_with_reason: 数字でない・空の入力を理由つきで拒否することを確かめる]
    ///   処理: [空・文字・符号・小数・桁あふれを与え、拒否と理由の文の内容を見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn parse_rejects_non_digits_with_reason() {
        for text in ["", "   ", "abc", "-1", "+200", "4160.5", "4 160"] {
            let message = parse_mib_text(text).expect_err("数字以外は拒否する");
            assert!(message.contains("整数で入力してください"), "{message}");
        }
        let overflow = parse_mib_text("99999999999999999999999").expect_err("桁あふれは範囲外");
        assert!(overflow.contains("128から16384"), "{overflow}");
        let range = parse_mib_text("16385").expect_err("範囲外");
        assert!(range.contains("128から16384"), "{range}");
    }

    /// {
    ///   責務: [save_success_writes_and_reports: 保存に成功すると設定ファイルが書かれ、理由が消えることを確かめる]
    ///   処理: [一時フォルダへ8192を保存し、戻り値・読み直した値・成功の文を見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [一時フォルダを作り、終わると消す]
    ///   エラー: [なし]
    /// }
    #[test]
    fn save_success_writes_and_reports() {
        let dir = TempDir::new("ok");
        let file = dir.file();
        let mut state = CanvasLimitState::new(4160, None);
        state.type_text("8192".to_owned());
        let limits = state.save(Some(&file)).expect("保存できる");
        assert_eq!(limits.max_memory_mib(), 8192);
        assert_eq!(state.error(), None);
        assert_eq!(read_canvas_limits(&file).expect("読める"), limits);
        assert_eq!(saved_message(limits), "作品の上限を8192MiBにしました");
    }

    /// {
    ///   責務: [save_without_path_reports_reason: 保存先が無い時は書かずに理由を出すことを確かめる]
    ///   処理: [保存先をNoneにして保存し、戻り値と理由の文を見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn save_without_path_reports_reason() {
        let mut state = CanvasLimitState::new(4160, None);
        assert_eq!(state.save(None), None);
        assert_eq!(state.error(), Some(no_path_message().as_str()));
        assert!(
            state
                .error()
                .is_some_and(|text| text.contains("保存していません"))
        );
    }

    /// {
    ///   責務: [save_invalid_input_writes_nothing: 数字でない入力は理由を出し、設定ファイルを作らないことを確かめる]
    ///   処理: [数字でない入力で保存し、戻り値・理由・ファイルの有無を見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [一時フォルダを作り、終わると消す]
    ///   エラー: [なし]
    /// }
    #[test]
    fn save_invalid_input_writes_nothing() {
        let dir = TempDir::new("invalid");
        let file = dir.file();
        let mut state = CanvasLimitState::new(4160, None);
        state.type_text("たくさん".to_owned());
        assert_eq!(state.save(Some(&file)), None);
        assert!(
            state
                .error()
                .is_some_and(|text| text.contains("整数で入力してください"))
        );
        assert!(!file.exists());
    }

    /// {
    ///   責務: [save_broken_file_is_kept_and_reported: 壊れた設定ファイルを上書きせず、理由を出すことを確かめる]
    ///   処理: [壊れた内容のファイルへ保存し、戻り値・理由・ファイルの内容が変わらないことを見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [一時フォルダを作り、終わると消す]
    ///   エラー: [なし]
    /// }
    #[test]
    fn save_broken_file_is_kept_and_reported() {
        let dir = TempDir::new("broken");
        let file = dir.file();
        let broken = r#"{"format": "dot-editor-limits", "version": 1, "max_memory_mib": 1}"#;
        fs::write(&file, broken).expect("テストファイルを書ける");
        let mut state = CanvasLimitState::new(4160, Some("壊れています".to_owned()));
        assert_eq!(state.save(Some(&file)), None);
        let error = state.error().expect("理由がある");
        assert!(
            error.starts_with("保存できません（既存のファイルは変えていません）"),
            "{error}"
        );
        assert_eq!(fs::read_to_string(&file).expect("読める"), broken);
    }

    /// {
    ///   責務: [error_message_keeps_existing_wording: 失敗の文が既存の上限エラーの文を含むことを確かめる]
    ///   処理: [壊れた値のエラーを文にし、詳細の文が含まれることを見る]
    ///   引数: []
    ///   戻り値: [なし、不一致があればassertionで失敗する]
    ///   副作用: [なし]
    ///   エラー: [なし]
    /// }
    #[test]
    fn error_message_keeps_existing_wording() {
        let error = CanvasLimitsError::InvalidFile("テスト".to_owned());
        assert!(save_failed_message(&error).ends_with("上限の設定ファイルが壊れています: テスト"));
    }
}
