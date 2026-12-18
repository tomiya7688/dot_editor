use eframe::egui::{self, Color32};
use hyper_dot_core::resolution::Resolution;
use hyper_dot_core::ui_prefs::{self, GroupsOpen};

use crate::alt_keys::{self, ALT_KEY_TABLE};
use crate::app_settings::{current_color_label, group_summary, initial_groups_open};
use crate::default_palette::DEFAULT_PALETTE;
use crate::session::Session;
use crate::{
    DEFAULT_SIZE, GuiApp, PaletteConfirm, RUST_ALT_TARGETS, WINDOW_INNER_SIZE,
    WINDOW_MIN_INNER_SIZE,
};

///  {
///    責務: [rust_targets_are_in_table: Rust版の印の対象がすべて表の部品名であることを確かめる]
///    処理: [RUST_ALT_TARGETS の各名前が ALT_KEY_TABLE から引けることを確かめる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
///    エラー: [表にない名前があればテストが失敗する]
/// }
#[test]
fn rust_targets_are_in_table() {
    for name in RUST_ALT_TARGETS {
        assert!(
            alt_keys::alt_key_for(name, ALT_KEY_TABLE).is_some(),
            "{name} は表にありません"
        );
    }
}

// Python版の窓の設定（src/dot_editor.py）。窓の初期と最低の大きさを比べるために読む。
const PYTHON_APP: &str = include_str!("../../../../src/dot_editor.py");

///  {
///    責務: [python_window_sizes: Python版の geometry と minsize の数字を読み出す]
///    処理: [geometry("幅x高さ") と minsize(幅, 高さ) の行から数字を取り、窓の初期と最低の組にする]
///    引数: []
///    戻り値: [(初期の幅と高さ, 最低の幅と高さ) の組]
///    エラー: [行が見つからない・数字が読めない場合はパニックする（テストの失敗として扱う）]
/// }
fn python_window_sizes() -> ([f32; 2], [f32; 2]) {
    let geometry_line = PYTHON_APP
        .lines()
        .find(|line| line.contains(".geometry(\""))
        .expect("Python版の geometry の行");
    let geometry = geometry_line
        .split_once(".geometry(\"")
        .and_then(|(_, rest)| rest.split_once('"'))
        .map(|(size, _)| size)
        .expect("geometry の文字列");
    let (width, height) = geometry.split_once('x').expect("geometry の幅x高さ");
    let minsize_line = PYTHON_APP
        .lines()
        .find(|line| line.contains(".minsize("))
        .expect("Python版の minsize の行");
    let minsize = minsize_line
        .split_once(".minsize(")
        .and_then(|(_, rest)| rest.split_once(')'))
        .map(|(args, _)| args)
        .expect("minsize の引数");
    let (min_width, min_height) = minsize.split_once(',').expect("minsize の幅, 高さ");
    let parse = |text: &str| text.trim().parse::<f32>().expect("数字");
    (
        [parse(width), parse(height)],
        [parse(min_width), parse(min_height)],
    )
}

///  {
///    責務: [window_sizes_match_python: 窓の初期と最低の大きさがPython版と同じかを確かめる]
///    処理: [WINDOW_INNER_SIZE と WINDOW_MIN_INNER_SIZE を python_window_sizes の値と比べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
///    エラー: [値が違えばテストが失敗する]
/// }
#[test]
fn window_sizes_match_python() {
    let (initial, minimum) = python_window_sizes();
    assert_eq!(WINDOW_INNER_SIZE, initial);
    assert_eq!(WINDOW_MIN_INNER_SIZE, minimum);
}

///  {
///    責務: [rust_targets_have_no_duplicate_keys: Rust版の印の対象の中でアクセスキーが重ならないことを確かめる]
///    処理: [表から対象の組だけを取り出し、重複の検査結果が空であることを確かめる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
///    エラー: [重複があればテストが失敗する]
/// }
#[test]
fn rust_targets_have_no_duplicate_keys() {
    let entries: Vec<(&str, &str)> = ALT_KEY_TABLE
        .iter()
        .copied()
        .filter(|(name, _key)| RUST_ALT_TARGETS.contains(name))
        .collect();
    assert_eq!(entries.len(), RUST_ALT_TARGETS.len());
    assert!(alt_keys::find_duplicate_keys(&entries).is_empty());
}

///  {
///    責務: [summary_follows_python_mapping: 要約の文言がグループIDと元の表示文字の対応どおりかを確かめる]
///    処理: [色は現在の色の文字、表示と細部は画素数、元の表示が無いグループは空、を確かめる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
///    エラー: [対応が違えばテストが失敗する]
/// }
#[test]
fn summary_follows_python_mapping() {
    let color = "現在: #ff0000";
    let resolution = "画素数: 16 × 16";
    assert_eq!(group_summary("color", color, resolution), color);
    assert_eq!(group_summary("view", color, resolution), resolution);
    assert_eq!(group_summary("detail", color, resolution), resolution);
    for id in ["tools", "layer", "file"] {
        assert_eq!(group_summary(id, color, resolution), "", "{id}");
    }
}

///  {
///    責務: [color_label_is_hex_of_current_color: 現在の色の表示文字が「現在: #rrggbb」になることを確かめる]
///    処理: [赤と、各成分が1桁を含む色の2つで変換結果を比べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
///    エラー: [変換結果が違えばテストが失敗する]
/// }
#[test]
fn color_label_is_hex_of_current_color() {
    assert_eq!(
        current_color_label(Color32::from_rgb(255, 0, 0)),
        "現在: #ff0000"
    );
    assert_eq!(
        current_color_label(Color32::from_rgb(1, 2, 3)),
        "現在: #010203"
    );
}

///  {
///    責務: [initial_open_states_follow_saved_file: 起動時の開閉が画面設定ファイルの内容と既定に結びつくことを確かめる]
///    処理: [保存先が無い時と、保存した後の読込、壊れたファイルの時を順に確かめる。一時フォルダは最後に消す]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
///    エラー: [結びつきが違えばテストが失敗する]
/// }
#[test]
fn initial_open_states_follow_saved_file() {
    use std::fs;

    assert_eq!(initial_groups_open(None), GroupsOpen::default());
    let dir = std::env::temp_dir().join(format!(
        "hyper-dot-gui-prefs-{}-{}",
        std::process::id(),
        line!()
    ));
    fs::create_dir_all(&dir).expect("テスト用フォルダを作れる");
    let file = dir.join("ui_prefs.json");
    assert_eq!(initial_groups_open(Some(&file)), GroupsOpen::default());
    let saved = GroupsOpen {
        view: true,
        detail: false,
        ..GroupsOpen::default()
    };
    ui_prefs::save_ui_prefs(&file, &saved).expect("保存できる");
    assert_eq!(initial_groups_open(Some(&file)), saved);
    fs::write(&file, "{broken").expect("壊れた内容を書ける");
    assert_eq!(initial_groups_open(Some(&file)), GroupsOpen::default());
    assert_eq!(fs::read_to_string(&file).expect("読める"), "{broken");
    let _ = fs::remove_dir_all(&dir);
}

///  {
///    責務: [test_app: ファイルを読まず、テスト用の既定の状態のGuiAppを作る]
///    処理: [既定の解像度の作品と空の状態を組み立てる（保存済みパレットや画面設定は読まない）]
///    引数: []
///    戻り値: [テスト用のGuiApp]
///    エラー: [既定の解像度が作れなければパニックする（テストの失敗）]
/// }
fn test_app() -> GuiApp {
    let resolution = Resolution::new(DEFAULT_SIZE, DEFAULT_SIZE).expect("既定の解像度は正");
    GuiApp {
        session: Session::new(resolution).expect("既定の作品は作れる"),
        color: Color32::from_rgb(20, 20, 20),
        path: "art.json".to_owned(),
        png_path: "art.png".to_owned(),
        message: String::new(),
        resize_width: resolution.width(),
        resize_height: resolution.height(),
        shown_resolution: resolution,
        palette: DEFAULT_PALETTE.to_vec(),
        palette_name: None,
        saved_palettes: Vec::new(),
        palette_file: None,
        palette_name_input: String::new(),
        palette_choice: 0,
        palette_confirm: PaletteConfirm::Nothing,
        color_dialog: None,
        canvas_limit: None,
        limits_file: None,
        groups_open: GroupsOpen::default(),
        groups_file: None,
        alt_fired: None,
        alt_targets: Vec::new(),
        menu: crate::menu_model::MenuState::default(),
    }
}

///  {
///    責務: [alt_context: 窓がフォーカスを持ち Altを押した状態の文脈に、押下の入力を入れて作る]
///    処理: [既定の文脈を作り、フォーカス・Alt・入力の列を設定する（描画はしない）]
///    引数: [keys: 押されたキーの列（Alt付きの押下として入れる）]
///    戻り値: [入力を持つ描画の文脈]
///    エラー: [なし]
/// }
fn alt_context(keys: &[egui::Key]) -> egui::Context {
    let events = keys
        .iter()
        .map(|key| egui::Event::Key {
            key: *key,
            physical_key: Some(*key),
            pressed: true,
            repeat: false,
            modifiers: egui::Modifiers::ALT,
        })
        .collect();
    let ctx = egui::Context::default();
    ctx.input_mut(|input| {
        input.focused = true;
        input.modifiers = egui::Modifiers::ALT;
        input.events = events;
    });
    ctx
}

///  {
///    責務: [closed_group_key_is_not_consumed: 前のフレームに描かれなかった部品（閉じたグループの中）のAlt＋キーを消費しないことを確かめる]
///    処理: [色ボタンだけが描かれた状態で、Alt＋B（ブラシの印）を押す。ブラシは描かれていない部品なので、入力が残ることを確かめる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
///    エラー: [キーが消費されたり実行されたりすれば、テストが失敗する]
/// }
#[test]
fn closed_group_key_is_not_consumed() {
    let mut app = test_app();
    app.alt_targets = vec![("color_button", egui::Rect::ZERO)];
    let ctx = alt_context(&[egui::Key::B]);
    assert!(app.begin_alt_frame(&ctx));
    assert_eq!(app.alt_fired, None);
    assert_eq!(ctx.input(|input| input.events.len()), 1);
}

///  {
///    責務: [open_group_key_still_fires: 描かれた部品のAlt＋キーは従来どおり実行されることを確かめる]
///    処理: [色ボタンが描かれた状態で、Alt＋Kを押す。Kで実行され、入力は取り除かれることを確かめる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
///    エラー: [実行されなければ、テストが失敗する]
/// }
#[test]
fn open_group_key_still_fires() {
    let mut app = test_app();
    app.alt_targets = vec![("color_button", egui::Rect::ZERO)];
    let ctx = alt_context(&[egui::Key::K]);
    assert!(app.begin_alt_frame(&ctx));
    assert_eq!(app.alt_fired, Some('k'));
    assert_eq!(ctx.input(|input| input.events.len()), 0);
}

///  {
///    責務: [hidden_hints_do_not_consume: 印が出ていない時（確認段の表示中）はキーを消費しないことを確かめる]
///    処理: [確認段を出した状態で、描かれた部品のAlt＋Kを押す。印は出ず、入力が残ることを確かめる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
///    エラー: [キーが消費されれば、テストが失敗する]
/// }
#[test]
fn hidden_hints_do_not_consume() {
    let mut app = test_app();
    app.alt_targets = vec![("color_button", egui::Rect::ZERO)];
    app.palette_confirm = PaletteConfirm::Delete("x".to_owned());
    let ctx = alt_context(&[egui::Key::K]);
    assert!(!app.begin_alt_frame(&ctx));
    assert_eq!(app.alt_fired, None);
    assert_eq!(ctx.input(|input| input.events.len()), 1);
}
