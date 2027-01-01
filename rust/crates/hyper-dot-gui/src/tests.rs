use std::cell::RefCell;
use std::path::{Path, PathBuf};
use std::rc::Rc;

use eframe::egui::{self, Color32};
use hyper_dot_core::palette_store::{PaletteStoreError, SavedPalette};
use hyper_dot_core::resolution::Resolution;
use hyper_dot_core::ui_prefs::{self, GroupsOpen};

use crate::alt_keys::{self, ALT_KEY_TABLE};
use crate::app_discard::{DiscardAction, DiscardChoice, discard_allowed, needs_confirm};
use crate::app_settings::{current_color_label, group_summary, initial_groups_open};
use crate::default_palette::DEFAULT_PALETTE;
use crate::file_store::{DesktopStore, PaletteStore, WorkStore};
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
pub(crate) fn test_app() -> GuiApp {
    let resolution = Resolution::new(DEFAULT_SIZE, DEFAULT_SIZE).expect("既定の解像度は正");
    GuiApp {
        session: Session::new(resolution).expect("既定の作品は作れる"),
        color: Color32::from_rgb(20, 20, 20),
        tool: crate::app_tool::Tool::Brush,
        path: "art.json".to_owned(),
        png_path: "art.png".to_owned(),
        message: String::new(),
        resize_width: resolution.width(),
        resize_height: resolution.height(),
        shown_resolution: resolution,
        palette: DEFAULT_PALETTE.to_vec(),
        palette_name: None,
        saved_palettes: Vec::new(),
        works: Box::new(DesktopStore),
        palettes: Box::new(DesktopStore),
        palette_file: None,
        palette_name_input: String::new(),
        palette_choice: 0,
        palette_confirm: PaletteConfirm::Nothing,
        discard_confirm: None,
        image_path: "image.png".to_owned(),
        layer_name_input: String::new(),
        color_dialog: None,
        canvas_limit: None,
        limits_file: None,
        groups_open: GroupsOpen::default(),
        groups_file: None,
        alt_fired: None,
        alt_targets: Vec::new(),
        menu: crate::menu_model::MenuState::default(),
        launch: None,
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

///  {
///    責務: [confirm_only_when_dirty: 未保存の変更があるときだけ確認が必要になることを確かめる]
///    処理: [needs_confirm に真と偽を渡して比べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn confirm_only_when_dirty() {
    assert!(needs_confirm(true));
    assert!(!needs_confirm(false));
}

///  {
///    責務: [discard_choice_rules: 保存・破棄・キャンセルの選択ごとの続行の判定を確かめる]
///    処理: [保存は保存の成否に従い、破棄は続行し、キャンセルは保存の成否によらず続行しない]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn discard_choice_rules() {
    assert!(discard_allowed(DiscardChoice::Save, true));
    assert!(!discard_allowed(DiscardChoice::Save, false));
    assert!(discard_allowed(DiscardChoice::Discard, false));
    assert!(!discard_allowed(DiscardChoice::Cancel, true));
}

///  {
///    責務: [session_dirty_tracks_edits: 編集で未保存になり、保存・新規で戻ることを確かめる]
///    処理: [塗る→未保存、保存→保存済み、塗る→未保存、空の作品へ作り直す→保存済みを順に調べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn session_dirty_tracks_edits() {
    let mut app = test_app();
    assert!(!app.session.is_dirty());
    app.session.paint(0, 0, [1, 2, 3, 255]).unwrap();
    assert!(app.session.is_dirty());
    let path = std::env::temp_dir().join(format!("hdgui-dirty-{}.json", std::process::id()));
    app.session.save(&path).unwrap();
    let _ = std::fs::remove_file(&path);
    assert!(!app.session.is_dirty());
    app.session.paint(1, 1, [1, 2, 3, 255]).unwrap();
    assert!(app.session.is_dirty());
    let fresh = app.session.blank_like().unwrap();
    assert!(!fresh.is_dirty());
    assert_eq!(fresh.resolution(), app.session.resolution());
    assert!(fresh.path().is_none());
}

///  {
///    責務: [new_project_clean_runs_now: 未保存でなければ確認なしに空の作品になることを確かめる]
///    処理: [保存済みの状態で request_discard を呼び、確認待ちにならず作品が空になることを調べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn new_project_clean_runs_now() {
    let mut app = test_app();
    app.request_discard(DiscardAction::NewProject);
    assert!(app.discard_confirm.is_none());
    assert!(!app.session.can_undo());
}

///  {
///    責務: [new_project_dirty_asks_and_cancel_keeps: 未保存なら確認を出し、キャンセルで作品を保つことを確かめる]
///    処理: [塗ってから request_discard を呼び、確認待ちになること、キャンセルで作品・確認が元のままになることを調べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn new_project_dirty_asks_and_cancel_keeps() {
    let mut app = test_app();
    app.session.paint(0, 0, [1, 2, 3, 255]).unwrap();
    app.request_discard(DiscardAction::NewProject);
    assert_eq!(app.discard_confirm, Some(DiscardAction::NewProject));
    assert!(app.session.can_undo());
    app.apply_discard_choice(DiscardChoice::Cancel);
    assert!(app.discard_confirm.is_none());
    assert!(app.session.can_undo());
    assert!(app.session.is_dirty());
}

///  {
///    責務: [new_project_discard_resets: 破棄を選ぶと空の作品になることを確かめる]
///    処理: [塗ってから確認を出し、破棄を選んで、履歴が消え保存済みになることを調べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn new_project_discard_resets() {
    let mut app = test_app();
    app.session.paint(0, 0, [1, 2, 3, 255]).unwrap();
    app.request_discard(DiscardAction::NewProject);
    app.apply_discard_choice(DiscardChoice::Discard);
    assert!(app.discard_confirm.is_none());
    assert!(!app.session.can_undo());
    assert!(!app.session.is_dirty());
}

///  {
///    責務: [new_project_save_failure_keeps_work: 保存に失敗したら新規作品にならず作品を保つことを確かめる]
///    処理: [保存先をフォルダにして保存を選び、作品が残り未保存のままで確認も閉じることを調べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn new_project_save_failure_keeps_work() {
    let mut app = test_app();
    app.path = std::env::temp_dir().to_string_lossy().into_owned();
    app.session.paint(0, 0, [1, 2, 3, 255]).unwrap();
    app.request_discard(DiscardAction::NewProject);
    app.apply_discard_choice(DiscardChoice::Save);
    assert!(app.session.can_undo());
    assert!(app.session.is_dirty());
    assert!(app.message.contains("保存できません"));
}

///  {
///    責務: [import_image_adds_top_layer: 画像の読込が最上位の通常レイヤーを足し、失敗は作品を変えないことを確かめる]
///    処理: [PNGを書いて読み込み、レイヤーと未保存を確かめる。壊れた入力は画面へ出て作品が変わらない]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn import_image_adds_top_layer() {
    let mut app = test_app();
    let mut raster = hyper_dot_core::raster::Raster::new(app.session.resolution()).unwrap();
    raster.paint(0, 0, [9, 8, 7, 255]);
    let path = std::env::temp_dir().join(format!("hdgui-import-{}.png", std::process::id()));
    std::fs::write(&path, raster.to_png().unwrap()).unwrap();
    app.image_path = path.to_string_lossy().into_owned();
    app.import_image();
    assert!(app.session.is_dirty(), "{}", app.message);
    assert_eq!(
        app.session.composite().unwrap().sample(0, 0).unwrap(),
        [9, 8, 7, 255]
    );
    std::fs::write(&path, b"broken").unwrap();
    let mut other = test_app();
    other.image_path = path.to_string_lossy().into_owned();
    other.import_image();
    let _ = std::fs::remove_file(&path);
    assert!(!other.session.is_dirty());
    assert!(
        other.message.contains("読み込めません"),
        "{}",
        other.message
    );
}

///  {
///    責務: [FakeWorks: 作品の差し替え口の試験用実装。保存を呼ばれた保存先を記録し、失敗を指定できる]
///    フィールド: [
///   saved: 保存を呼ばれた保存先の記録（テストと共有する）,
///   fail: 読み書きを失敗させる理由（Noneなら成功する）
///   ]
/// }
struct FakeWorks {
    saved: Rc<RefCell<Vec<PathBuf>>>,
    fail: Option<String>,
}

impl WorkStore for FakeWorks {
    ///  {
    ///    責務: [load_work: 失敗が指定されていれば失敗し、無ければ既定の大きさの新しい作品を返す]
    ///    処理: [failがSomeならErr、Noneなら既定の解像度でSessionを作る]
    ///    引数: [_path: 読込元（試験用では使わない）]
    ///    戻り値: [作品、または失敗の説明]
    /// }
    fn load_work(&self, _path: &Path) -> Result<Session, String> {
        match &self.fail {
            Some(error) => Err(error.clone()),
            None => {
                Session::new(Resolution::new(DEFAULT_SIZE, DEFAULT_SIZE).expect("既定の解像度は正"))
            }
        }
    }

    ///  {
    ///    責務: [save_work: 保存先を記録し、失敗が指定されていれば失敗する]
    ///    処理: [pathを記録してからfailを見る。作品（session）は変えない]
    ///    引数: [_session: 保存する作品（試験用では使わない）, path: 保存先]
    ///    戻り値: [成功はOk(())、指定された失敗は説明の文字列]
    /// }
    fn save_work(&self, _session: &mut Session, path: &Path) -> Result<(), String> {
        self.saved.borrow_mut().push(path.to_path_buf());
        match &self.fail {
            Some(error) => Err(error.clone()),
            None => Ok(()),
        }
    }
}

///  {
///    責務: [FakePalettes: パレットの差し替え口の試験用実装。メモリ上の一覧で保存・削除の規則を真似する]
///    フィールド: [items: 保存済みパレットの一覧（テストと共有する）]
/// }
struct FakePalettes {
    items: Rc<RefCell<Vec<SavedPalette>>>,
}

impl PaletteStore for FakePalettes {
    ///  {
    ///    責務: [load_palettes: メモリ上の一覧を返す]
    ///    処理: [一覧を複製して返す]
    ///    引数: [_path: 保存先（試験用では使わない）]
    ///    戻り値: [保存済みパレットの一覧]
    /// }
    fn load_palettes(&self, _path: &Path) -> Result<Vec<SavedPalette>, PaletteStoreError> {
        Ok(self.items.borrow().clone())
    }

    ///  {
    ///    責務: [save_palette: 同名がなければ追加し、同名があれば置き換えを求められた時だけ置き換える]
    ///    処理: [同名を探し、無ければ追加、あってreplaceが偽ならNameExists、真なら置き換える]
    ///    引数: [_path: 保存先, name: 名前, colors: 色の並び, replace: 同名を置き換えるなら真]
    ///    戻り値: [成功は Ok(())、同名の拒否は NameExists]
    /// }
    fn save_palette(
        &self,
        _path: &Path,
        name: &str,
        colors: &[[u8; 3]],
        replace: bool,
    ) -> Result<(), PaletteStoreError> {
        let mut items = self.items.borrow_mut();
        let saved = SavedPalette {
            name: name.to_owned(),
            colors: colors.to_vec(),
        };
        match items.iter().position(|item| item.name == name) {
            Some(index) if replace => {
                items[index] = saved;
                Ok(())
            }
            Some(_) => Err(PaletteStoreError::NameExists(name.to_owned())),
            None => {
                items.push(saved);
                Ok(())
            }
        }
    }

    ///  {
    ///    責務: [delete_palette: 同名の1件を一覧から消す]
    ///    処理: [同名を除き、消えた数が0ならNotFoundにする]
    ///    引数: [_path: 保存先, name: 消すパレットの名前]
    ///    戻り値: [成功は Ok(())、無ければ NotFound]
    /// }
    fn delete_palette(&self, _path: &Path, name: &str) -> Result<(), PaletteStoreError> {
        let mut items = self.items.borrow_mut();
        let before = items.len();
        items.retain(|item| item.name != name);
        if items.len() == before {
            Err(PaletteStoreError::NotFound(name.to_owned()))
        } else {
            Ok(())
        }
    }
}

///  {
///    責務: [save_goes_through_work_store: 保存が作品の差し替え口へ保存先を渡すことを確かめる]
///    処理: [記録つきの試験用実装を入れて保存し、保存先の記録と案内の文を調べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn save_goes_through_work_store() {
    let saved = Rc::new(RefCell::new(Vec::new()));
    let mut app = test_app();
    app.works = Box::new(FakeWorks {
        saved: Rc::clone(&saved),
        fail: None,
    });
    app.path = "art.json".to_owned();
    assert!(app.save());
    assert_eq!(saved.borrow().as_slice(), [PathBuf::from("art.json")]);
    assert!(app.message.starts_with("保存しました"), "{}", app.message);
}

///  {
///    責務: [save_failure_through_work_store_keeps_work_dirty: 差し替え口が失敗したら作品は未保存のまま残ることを確かめる]
///    処理: [描画して未保存にし、失敗する試験用実装で保存して、未保存と案内の文を調べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn save_failure_through_work_store_keeps_work_dirty() {
    let mut app = test_app();
    app.works = Box::new(FakeWorks {
        saved: Rc::new(RefCell::new(Vec::new())),
        fail: Some("書けません".to_owned()),
    });
    app.session.paint(0, 0, [1, 2, 3, 255]).unwrap();
    assert!(!app.save());
    assert!(app.session.is_dirty());
    assert!(app.message.contains("保存できません"), "{}", app.message);
}

///  {
///    責務: [load_through_work_store_replaces_or_keeps: 読込は成功時だけ作品を置き換え、失敗時は作品を変えないことを確かめる]
///    処理: [成功する試験用実装で読み、未保存が消えることを見る。失敗する実装で読み、未保存が残ることを見る]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn load_through_work_store_replaces_or_keeps() {
    let mut app = test_app();
    app.works = Box::new(FakeWorks {
        saved: Rc::new(RefCell::new(Vec::new())),
        fail: None,
    });
    app.session.paint(0, 0, [1, 2, 3, 255]).unwrap();
    app.load();
    assert!(!app.session.is_dirty(), "{}", app.message);
    assert!(app.message.starts_with("読み込みました"), "{}", app.message);

    app.works = Box::new(FakeWorks {
        saved: Rc::new(RefCell::new(Vec::new())),
        fail: Some("壊れています".to_owned()),
    });
    app.session.paint(0, 0, [1, 2, 3, 255]).unwrap();
    app.load();
    assert!(app.session.is_dirty());
    assert!(app.message.contains("読み込めません"), "{}", app.message);
}

///  {
///    責務: [load_dirty_asks_before_replacing: 未保存なら読込が確認を求め、確認なしでは作品が変わらないことを確かめる]
///    処理: [塗ってからメニューの読込を呼び、確認待ちで作品が残ること、キャンセルで元のまま、破棄で読み込むことを順に調べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn load_dirty_asks_before_replacing() {
    let mut app = test_app();
    app.works = Box::new(FakeWorks {
        saved: Rc::new(RefCell::new(Vec::new())),
        fail: None,
    });
    app.session.paint(0, 0, [1, 2, 3, 255]).unwrap();
    app.run_menu_command(crate::menu_model::MenuCommand::Load);
    assert!(app.discard_confirm.is_some());
    assert!(app.session.can_undo());
    app.apply_discard_choice(DiscardChoice::Cancel);
    assert!(app.discard_confirm.is_none());
    assert!(app.session.can_undo());
    assert!(app.session.is_dirty());
    app.run_menu_command(crate::menu_model::MenuCommand::Load);
    app.apply_discard_choice(DiscardChoice::Discard);
    assert!(!app.session.can_undo());
    assert!(app.message.starts_with("読み込みました"), "{}", app.message);
}

///  {
///    責務: [load_save_choice_never_overwrites_source: 読込前の保存は現在の保存先へ書き、読込元と同じなら保存も読込もしないことを確かめる]
///    処理: [保存先が無い時は拒否され作品が残ること、別の保存先がある時はそこへ保存してから読み込むことを順に調べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn load_save_choice_never_overwrites_source() {
    let mut app = test_app();
    let saved = Rc::new(RefCell::new(Vec::new()));
    app.works = Box::new(FakeWorks {
        saved: saved.clone(),
        fail: None,
    });
    app.session.paint(0, 0, [1, 2, 3, 255]).unwrap();
    app.request_discard(DiscardAction::LoadProject);
    app.apply_discard_choice(DiscardChoice::Save);
    assert!(saved.borrow().is_empty());
    assert!(app.session.can_undo());
    assert!(app.message.contains("保存できません"), "{}", app.message);
    // 拒否は保存の失敗なので、確認待ちに戻る
    assert_eq!(app.discard_confirm, Some(DiscardAction::LoadProject));

    let current = std::env::temp_dir().join(format!("hdgui-load-{}.json", std::process::id()));
    app.session.save(&current).unwrap();
    let _ = std::fs::remove_file(&current);
    app.session.paint(1, 1, [1, 2, 3, 255]).unwrap();
    app.request_discard(DiscardAction::LoadProject);
    app.apply_discard_choice(DiscardChoice::Save);
    assert_eq!(saved.borrow().len(), 1);
    assert!(!app.session.can_undo());
    assert!(app.message.starts_with("読み込みました"), "{}", app.message);
}

///  {
///    責務: [palettes_load_through_palette_store: パレットの読込が差し替え口の一覧を映すことを確かめる]
///    処理: [1件入った試験用実装を入れて一覧を読み直し、名前が映ることを調べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn palettes_load_through_palette_store() {
    let items = Rc::new(RefCell::new(vec![SavedPalette {
        name: "mine".to_owned(),
        colors: vec![[1, 2, 3]],
    }]));
    let mut app = test_app();
    app.palettes = Box::new(FakePalettes {
        items: Rc::clone(&items),
    });
    app.palette_file = Some(PathBuf::from("palettes.json"));
    assert!(app.reload_saved_palettes().is_ok());
    assert_eq!(app.saved_palettes.len(), 1);
    assert_eq!(app.saved_palettes[0].name, "mine");
}

///  {
///    責務: [palette_save_conflict_asks_through_store: 同名の保存は差し替え口の拒否を受けて上書きの確認に入ることを確かめる]
///    処理: [同名が入った試験用実装に同名で保存し、確認待ちの種類と一覧が変わらないことを調べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn palette_save_conflict_asks_through_store() {
    let items = Rc::new(RefCell::new(vec![SavedPalette {
        name: "mine".to_owned(),
        colors: vec![[1, 2, 3]],
    }]));
    let mut app = test_app();
    app.palettes = Box::new(FakePalettes {
        items: Rc::clone(&items),
    });
    app.palette_file = Some(PathBuf::from("palettes.json"));
    app.palette_name_input = "mine".to_owned();
    app.save_palette(false);
    assert!(matches!(
        &app.palette_confirm,
        PaletteConfirm::Overwrite(name) if name == "mine"
    ));
    assert_eq!(items.borrow().len(), 1);
}

///  {
///    責務: [palette_save_and_delete_go_through_store: 保存と削除が差し替え口を通ることを確かめる]
///    処理: [空の試験用実装に保存して1件になることを見て、削除して空に戻ることを見る]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn palette_save_and_delete_go_through_store() {
    let items = Rc::new(RefCell::new(Vec::new()));
    let mut app = test_app();
    app.palettes = Box::new(FakePalettes {
        items: Rc::clone(&items),
    });
    app.palette_file = Some(PathBuf::from("palettes.json"));
    app.palette_name_input = "new".to_owned();
    app.save_palette(false);
    assert_eq!(items.borrow().len(), 1, "{}", app.message);
    app.delete_saved_palette("new");
    assert!(items.borrow().is_empty());
    assert!(
        app.message.starts_with("パレットを削除しました"),
        "{}",
        app.message
    );
}

///  {
///    責務: [fill_tool_applies_once_via_apply_at: 塗りつぶしツールでのクリックが領域を塗り、消去は従来どおり動くことを確かめる]
///    処理: [ツールを塗りつぶしにして画面座標を適用し、全画素が塗られること、右クリック相当の消去が1画素だけ消すことを調べる]
///    引数: []
///    戻り値: [なし。失敗はテストの失敗]
/// }
#[test]
fn fill_tool_applies_once_via_apply_at() {
    let mut app = test_app();
    app.tool = crate::app_tool::Tool::Fill;
    let origin = egui::pos2(0.0, 0.0);
    app.apply_at(egui::pos2(30.0, 30.0), origin, false);
    let image = app.session.composite().unwrap();
    assert_eq!(image.sample(15, 15).unwrap(), [20, 20, 20, 255]);
    app.apply_at(egui::pos2(30.0, 30.0), origin, true);
    let image = app.session.composite().unwrap();
    assert_eq!(image.sample(1, 1).unwrap()[3], 0);
    assert_eq!(image.sample(2, 2).unwrap()[3], 255);
}
