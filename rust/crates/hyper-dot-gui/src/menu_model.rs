//! メニューバーの項目の表（Python版 src/editor_definitions.py の menu_spec と同じ文字）と、メニューのキー操作の状態（開閉・Altの単独押し・文字の判定）。
//! 画面（egui）に依存せず、キーの列を順に与えて状態を進める。

use std::fmt;

///  {
///    責務: [MenuTitle: メニューバーの見出し（ファイル・編集・レイヤー）を表す]
///    フィールド: [File: ファイル (F)、Edit: 編集 (E)、Layer: レイヤー (L)]
///    副作用: [なし]
///    エラー: [なし]
///    補足: [見出しの文字 F・E・L は1段の Alt 表に入れない（alt_keys.rs のテストで確かめる）]
/// }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MenuTitle {
    File,
    Edit,
    Layer,
}

///  {
///    責務: [MenuCommand: メニュー項目が呼ぶ既存の処理]
///    フィールド: [
///   NewProject: 新規作品（未保存の確認のうえ、空の作品にする）,
///   ImportImage: 画像を読み込む（通常のレイヤーとして最上位へ追加）,
///   Load: 読込（作品の読み込み）,
///   Save: 保存（作品の保存）,
///   SaveAs: 名前を付けて保存（保存先のパス欄を使う既存の保存を呼ぶ）,
///   ExportPng: PNG書き出し,
///   ExportAndQuit: 書き出して終了（--export つきの起動の時だけ出す。キーは X）,
///   Undo: 元に戻す（取り消し）,
///   Redo: やり直す,
///   AddLayer: レイヤーを追加,
///   RemoveLayer: 選択中のレイヤーを削除,
///   MoveLayerUp: 選択中のレイヤーを上へ移動,
///   MoveLayerDown: 選択中のレイヤーを下へ移動,
///   RenameLayer: 選択中のレイヤーの名称変更
///   ]
///    副作用: [なし（実際の処理は app_menu.rs が既存のメソッドを呼ぶ）]
///    エラー: [なし]
/// }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MenuCommand {
    NewProject,
    ImportImage,
    Load,
    Save,
    SaveAs,
    ExportPng,
    ExportAndQuit,
    Undo,
    Redo,
    AddLayer,
    RemoveLayer,
    MoveLayerUp,
    MoveLayerDown,
    RenameLayer,
}

///  {
///    責務: [MenuItem: メニューの1項目（表示名・押す文字・呼ぶ処理）を表す]
///    フィールド: [
///   label: 項目の表示名（Python版と同じ）,
///   key: 項目を選ぶ文字（英字1文字、大文字で書く）,
///   command: 項目が呼ぶ処理
///   ]
///    副作用: [なし]
///    エラー: [なし]
/// }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct MenuItem {
    pub label: &'static str,
    pub key: char,
    pub command: MenuCommand,
}

///  {
///    責務: [MenuGroup: メニューバーの1つの見出しとその項目を表す]
///    フィールド: [
///   title: 見出しの種類,
///   label: 見出しの表示名,
///   key: 見出しを開く文字（Alt のあとに押す、または単独で押す）,
///   items: 見出しの中の項目（上から順）
///   ]
///    副作用: [なし]
///    エラー: [なし]
/// }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct MenuGroup {
    pub title: MenuTitle,
    pub label: &'static str,
    pub key: char,
    pub items: &'static [MenuItem],
}

// ファイル (F) の項目。Rust版にない処理（最近使った作品・作品をリセット）は含めない。
const FILE_ITEMS: &[MenuItem] = &[
    MenuItem {
        label: "新規作品",
        key: 'N',
        command: MenuCommand::NewProject,
    },
    MenuItem {
        label: "画像を読み込む",
        key: 'I',
        command: MenuCommand::ImportImage,
    },
    MenuItem {
        label: "プロジェクトを読み込む",
        key: 'O',
        command: MenuCommand::Load,
    },
    MenuItem {
        label: "プロジェクトを保存",
        key: 'S',
        command: MenuCommand::Save,
    },
    MenuItem {
        label: "名前を付けて保存",
        key: 'A',
        command: MenuCommand::SaveAs,
    },
    MenuItem {
        label: "PNGを保存",
        key: 'P',
        command: MenuCommand::ExportPng,
    },
];

// 編集 (E) の項目
const EDIT_ITEMS: &[MenuItem] = &[
    MenuItem {
        label: "元に戻す",
        key: 'U',
        command: MenuCommand::Undo,
    },
    MenuItem {
        label: "やり直す",
        key: 'R',
        command: MenuCommand::Redo,
    },
];

// レイヤー (L) の項目。選択と表示切替は1段（一覧のクリックと Alt＋Y）のため含めない
const LAYER_ITEMS: &[MenuItem] = &[
    MenuItem {
        label: "追加",
        key: 'A',
        command: MenuCommand::AddLayer,
    },
    MenuItem {
        label: "削除",
        key: 'R',
        command: MenuCommand::RemoveLayer,
    },
    MenuItem {
        label: "上へ移動",
        key: 'U',
        command: MenuCommand::MoveLayerUp,
    },
    MenuItem {
        label: "下へ移動",
        key: 'D',
        command: MenuCommand::MoveLayerDown,
    },
    MenuItem {
        label: "名称変更",
        key: 'N',
        command: MenuCommand::RenameLayer,
    },
];

///  {
///    責務: [EXPORT_QUIT_KEY: 「書き出して終了」を選ぶ文字（Alt＋F のあと X。Python版と同じ）]
///    フィールド: [なし（定数）]
/// }
pub const EXPORT_QUIT_KEY: char = 'X';

///  {
///    責務: [MENU_GROUPS: メニューバーの見出しと項目の正本（Python版の menu_spec と同じ文字）]
///    処理: [ファイル (F)、編集 (E)、レイヤー (L) の順に並べる]
///    フィールド: [各要素は MenuGroup]
///    副作用: [なし]
///    エラー: [なし]
///    補足: [Python版と文字が一致することを tests で確かめる。Rust版にない項目は含めない]
/// }
pub const MENU_GROUPS: &[MenuGroup] = &[
    MenuGroup {
        title: MenuTitle::File,
        label: "ファイル",
        key: 'F',
        items: FILE_ITEMS,
    },
    MenuGroup {
        title: MenuTitle::Edit,
        label: "編集",
        key: 'E',
        items: EDIT_ITEMS,
    },
    MenuGroup {
        title: MenuTitle::Layer,
        label: "レイヤー",
        key: 'L',
        items: LAYER_ITEMS,
    },
];

///  {
///    責務: [group_for: 見出しの種類から、その見出しの項目の組を引く]
///    処理: [MENU_GROUPS を先頭から見て、見出しの種類が一致する組を返す]
///    引数: [title: 見出しの種類]
///    戻り値: [見出しの組。表にない種類はありえないが、無ければ先頭の組]
///    エラー: [なし]
/// }
pub fn group_for(title: MenuTitle) -> &'static MenuGroup {
    MENU_GROUPS
        .iter()
        .find(|group| group.title == title)
        .unwrap_or(&MENU_GROUPS[0])
}

///  {
///    責務: [title_for_key: 押した文字から、開く見出しを引く]
///    処理: [大文字小文字を区別せず、見出しの文字と比べる]
///    引数: [key: 押した英字1文字]
///    戻り値: [一致する見出し。無ければNone]
///    エラー: [なし]
/// }
pub fn title_for_key(key: char) -> Option<MenuTitle> {
    MENU_GROUPS
        .iter()
        .find(|group| group.key.eq_ignore_ascii_case(&key))
        .map(|group| group.title)
}

///  {
///    責務: [Step: 1つの文字の押下に対するメニューの結果を表す]
///    フィールド: [
///   Ignored: メニューに関係しない（そのまま文字入力などへ渡す）,
///   Consumed: メニューが使った（文字入力などへ渡さない）,
///   Run: 項目を実行する処理（使った扱いで、メニューは閉じる）
///   ]
///    副作用: [なし]
///    エラー: [なし]
/// }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Step {
    Ignored,
    Consumed,
    Run(MenuCommand),
}

///  {
///    責務: [MenuState: メニューバーの開閉と、Altの単独押し・Alt＋文字の状態を保持する]
///    フィールド: [
///   open: 開いている見出し（閉じていればNone）,
///   bar: メニューバーの操作を待っている状態（Altを離した後など。見出しの印を出す）,
///   alt_down: Altを押しているか（押している間は見出しの印を出す）,
///   alt_chord: Altを押している間に別の文字が押されたか（押されていれば離しても単独押しにしない）,
///   export_quit: 「書き出して終了」の項目（ファイル メニューの X）を出しているか
///   ]
///    副作用: [なし]
///    エラー: [なし]
/// }
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]
pub struct MenuState {
    open: Option<MenuTitle>,
    bar: bool,
    alt_down: bool,
    alt_chord: bool,
    export_quit: bool,
}

impl fmt::Display for MenuState {
    ///  {
    ///    責務: [fmt: 状態を確認しやすい文字列にする（テストの失敗時の表示用）]
    ///    処理: [開いている見出しと bar の有無を並べる]
    ///    引数: [f: 書式の出力先]
    ///    戻り値: [書式の結果]
    ///    エラー: [なし]
    /// }
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "open={:?} bar={}", self.open, self.bar)
    }
}

impl MenuState {
    ///  {
    ///    責務: [enable_export_quit: ファイル メニューに「書き出して終了」（X）を出す]
    ///    処理: [フラグを立てる。--export つきの起動の時だけ呼ぶ]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [なし]
    /// }
    pub fn enable_export_quit(&mut self) {
        self.export_quit = true;
    }

    ///  {
    ///    責務: [open: 今開いている見出しを返す]
    ///    処理: [保持している開いた見出しをそのまま返す]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [開いている見出し。閉じていればNone]
    ///    エラー: [なし]
    /// }
    pub fn open(&self) -> Option<MenuTitle> {
        self.open
    }

    ///  {
    ///    責務: [is_active: メニューの操作の途中か（開いている、または待ちの状態か）を返す]
    ///    処理: [開いている見出しか bar の有無を調べる]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [途中なら真]
    ///    エラー: [なし]
    /// }
    pub fn is_active(&self) -> bool {
        self.open.is_some() || self.bar
    }

    ///  {
    ///    責務: [shows_hints: 見出しの文字（印）を今のフレームに出すかを返す]
    ///    処理: [Altを押している間、または操作の待ちの状態の間は出す]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [出すなら真]
    ///    エラー: [なし]
    /// }
    pub fn shows_hints(&self) -> bool {
        self.alt_down || self.bar
    }

    ///  {
    ///    責務: [set_alt: Altの押下の変化を取り込む]
    ///    処理: [
    ///      1: Altを押した時は同時押しの記録を消す
    ///      2: Altを離した時に別の文字がなければ単独押しとし、メニューバーの待ちの状態を切り替える
    ///    ]
    ///    引数: [self: 現在の状態, down: 今Altを押しているか]
    ///    戻り値: [なし]
    ///    エラー: [なし]
    /// }
    pub fn set_alt(&mut self, down: bool) {
        if down && !self.alt_down {
            self.alt_chord = false;
        }
        if !down && self.alt_down && !self.alt_chord {
            self.toggle_bar();
        }
        self.alt_down = down;
    }

    ///  {
    ///    責務: [toggle_bar: Altの単独押しでメニューバーの待ちの状態を切り替える]
    ///    処理: [操作の途中なら閉じ、そうでなければ待ちの状態にする]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [なし]
    ///    エラー: [なし]
    /// }
    fn toggle_bar(&mut self) {
        if self.is_active() {
            self.close();
        } else {
            self.bar = true;
        }
    }

    ///  {
    ///    責務: [mark_chord: Altを押している間に別のキーが押されたことを記録する]
    ///    処理: [同時押しの記録を真にする（離した時に単独押しとして扱わないため）]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [なし]
    ///    エラー: [なし]
    /// }
    pub fn mark_chord(&mut self) {
        self.alt_chord = true;
    }

    ///  {
    ///    責務: [alt_letter: Alt＋文字で見出しを開けるかを判定し、開く]
    ///    処理: [同時押しとして記録し、F・E・L なら見出しを開いて待ちの状態にする]
    ///    引数: [self: 現在の状態, key: Altと一緒に押した英字1文字]
    ///    戻り値: [見出しを開いたら真（文字は使った扱い）。それ以外は偽]
    ///    エラー: [なし]
    /// }
    pub fn alt_letter(&mut self, key: char) -> bool {
        self.mark_chord();
        match title_for_key(key) {
            Some(title) => {
                self.open = Some(title);
                self.bar = true;
                true
            }
            None => false,
        }
    }

    ///  {
    ///    責務: [plain_letter: Altなしで押した英字を、メニューの操作として処理する]
    ///    処理: [
    ///      1: 開いている時は、見出しの文字なら切り替え、項目の文字なら実行して閉じ、それ以外は使うだけにする
    ///      2: 待ちの状態の時は、見出しの文字なら開き、それ以外は待ちを終えて文字をそのまま渡す
    ///      3: 操作の途中でなければ何もしない
    ///    ]
    ///    引数: [self: 現在の状態, key: 押した英字1文字]
    ///    戻り値: [メニューの結果（Ignored・Consumed・項目の実行）]
    ///    エラー: [なし]
    /// }
    pub fn plain_letter(&mut self, key: char) -> Step {
        if let Some(title) = self.open {
            if let Some(next) = title_for_key(key) {
                self.open = Some(next);
                return Step::Consumed;
            }
            if title == MenuTitle::File
                && self.export_quit
                && key.eq_ignore_ascii_case(&EXPORT_QUIT_KEY)
            {
                self.close();
                return Step::Run(MenuCommand::ExportAndQuit);
            }
            let item = group_for(title)
                .items
                .iter()
                .find(|item| item.key.eq_ignore_ascii_case(&key));
            return match item {
                Some(item) => {
                    let command = item.command;
                    self.close();
                    Step::Run(command)
                }
                None => Step::Consumed,
            };
        }
        if self.bar {
            if let Some(title) = title_for_key(key) {
                self.open = Some(title);
                return Step::Consumed;
            }
            self.bar = false;
        }
        Step::Ignored
    }

    ///  {
    ///    責務: [escape: Escで操作の途中を抜ける]
    ///    処理: [操作の途中なら閉じて使った扱いにする。途中でなければ何もしない]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [閉じたら真]
    ///    エラー: [なし]
    /// }
    pub fn escape(&mut self) -> bool {
        if self.is_active() {
            self.close();
            true
        } else {
            false
        }
    }

    ///  {
    ///    責務: [other_key: 文字以外の押下（矢印やCtrl併用など）で待ちの状態を終える]
    ///    処理: [見出しが開いていなければ待ちの状態を終える。開いている時は何もしない]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [なし]
    ///    エラー: [なし]
    /// }
    pub fn other_key(&mut self) {
        if self.open.is_none() {
            self.bar = false;
        }
    }

    ///  {
    ///    責務: [click_title: 見出しのクリックで開閉を切り替える]
    ///    処理: [同じ見出しが開いていれば閉じ、違えば開く。待ちの状態は終える]
    ///    引数: [self: 現在の状態, title: 押された見出し]
    ///    戻り値: [なし]
    ///    エラー: [なし]
    /// }
    pub fn click_title(&mut self, title: MenuTitle) {
        if self.open == Some(title) {
            self.close();
        } else {
            self.open = Some(title);
            self.bar = false;
        }
    }

    ///  {
    ///    責務: [close: メニューを閉じて待ちの状態も終える]
    ///    処理: [開いている見出しと bar を消す（Altの同時押しの記録は残す）]
    ///    引数: [self: 現在の状態]
    ///    戻り値: [なし]
    ///    エラー: [なし]
    /// }
    pub fn close(&mut self) {
        self.open = None;
        self.bar = false;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // Python版の文字を比べるため、同じファイルを読む
    const PYTHON_DEFINITIONS: &str = include_str!("../../../../src/editor_definitions.py");

    ///  {
    ///    責務: [labels_match_python: 見出しと項目の表示名・文字がPython版の menu_spec と一致することを確かめる]
    ///    処理: [Python版のソースに「表示名」「文字」の並びがあることを、見出しと各項目について調べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [Python版と違えばテストが失敗する]
    /// }
    #[test]
    fn labels_match_python() {
        for group in MENU_GROUPS {
            let title = format!("\"{} ({})\"", group.label, group.key);
            assert!(PYTHON_DEFINITIONS.contains(&title), "{title}");
            for item in group.items {
                let pair = format!("\"{}\", \"{}\"", item.label, item.key);
                assert!(PYTHON_DEFINITIONS.contains(&pair), "{pair}");
            }
        }
    }

    ///  {
    ///    責務: [menu_letters_are_not_in_alt_table: 見出しの文字 F と E が1段の Alt 表に無いことを確かめる]
    ///    処理: [ALT_KEY_TABLE の各キーが見出しの文字と重ならないことを調べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [重なれば失敗する]
    /// }
    #[test]
    fn menu_letters_are_not_in_alt_table() {
        for group in MENU_GROUPS {
            for (name, key) in crate::alt_keys::ALT_KEY_TABLE {
                assert!(!key.eq_ignore_ascii_case(&group.key.to_string()), "{name}");
            }
        }
    }

    ///  {
    ///    責務: [item_keys_are_unique: 同じ見出しの中で項目の文字が重ならないことを確かめる]
    ///    処理: [各見出しの項目の文字を並べ、重複がないかを調べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [重複があれば失敗する]
    /// }
    #[test]
    fn item_keys_are_unique() {
        for group in MENU_GROUPS {
            let mut keys: Vec<char> = group.items.iter().map(|item| item.key).collect();
            keys.sort_unstable();
            let before = keys.len();
            keys.dedup();
            assert_eq!(before, keys.len(), "{}", group.label);
        }
    }

    ///  {
    ///    責務: [file_group_has_save_as_and_reset: ファイル (F) に 名前を付けて保存 (A) が入っていることを確かめる]
    ///    処理: [ファイルの項目の表に表示名・文字・処理の組があるかを調べ、Alt＋Fで開き、Aで実行できることを確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [違えばテストが失敗する]
    /// }
    #[test]
    fn file_group_has_save_as() {
        let file = group_for(MenuTitle::File);
        assert!(file.items.contains(&MenuItem {
            label: "名前を付けて保存",
            key: 'A',
            command: MenuCommand::SaveAs,
        }));
        let mut state = MenuState::default();
        assert!(state.alt_letter('F'));
        assert_eq!(state.plain_letter('a'), Step::Run(MenuCommand::SaveAs));
    }

    ///  {
    ///    責務: [file_group_has_new_and_import: ファイル (F) の先頭に 新規作品 (N)・画像を読み込む (I) があり、押す文字で実行できることを確かめる]
    ///    処理: [項目の表と、Alt＋F のあとの N・I の実行を調べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [違えばテストが失敗する]
    /// }
    #[test]
    fn file_group_has_new_and_import() {
        let file = group_for(MenuTitle::File);
        assert_eq!(file.items[0].label, "新規作品");
        assert_eq!(file.items[0].key, 'N');
        assert_eq!(file.items[0].command, MenuCommand::NewProject);
        assert_eq!(file.items[1].label, "画像を読み込む");
        assert_eq!(file.items[1].key, 'I');
        assert_eq!(file.items[1].command, MenuCommand::ImportImage);
        let mut state = MenuState::default();
        assert!(state.alt_letter('F'));
        assert_eq!(state.plain_letter('n'), Step::Run(MenuCommand::NewProject));
        assert!(state.alt_letter('F'));
        assert_eq!(state.plain_letter('i'), Step::Run(MenuCommand::ImportImage));
    }

    ///  {
    ///    責務: [alt_tap_opens_bar_then_letter_runs: Altの単独押しのあと、F・Eと項目の文字で実行できることを確かめる]
    ///    処理: [Altを押して離し、Fで開き、Oで読込を実行して閉じることを順に確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [違えばテストが失敗する]
    /// }
    #[test]
    fn alt_tap_opens_bar_then_letter_runs() {
        let mut state = MenuState::default();
        state.set_alt(true);
        assert!(state.shows_hints());
        state.set_alt(false);
        assert!(state.is_active());
        assert_eq!(state.plain_letter('F'), Step::Consumed);
        assert_eq!(state.open(), Some(MenuTitle::File));
        assert_eq!(state.plain_letter('o'), Step::Run(MenuCommand::Load));
        assert!(!state.is_active(), "{state}");
    }

    ///  {
    ///    責務: [alt_chord_is_not_a_tap: Alt＋Eの同時押しは離しても単独押しにならず、編集を開いたままになることを確かめる]
    ///    処理: [Alt＋Eを押して離した後も編集が開いていることを確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [違えばテストが失敗する]
    /// }
    #[test]
    fn alt_chord_is_not_a_tap() {
        let mut state = MenuState::default();
        state.set_alt(true);
        assert!(state.alt_letter('E'));
        state.set_alt(false);
        assert_eq!(state.open(), Some(MenuTitle::Edit), "{state}");
    }

    ///  {
    ///    責務: [escape_and_other_keys_leave_bar: Escと関係ないキーで操作の途中を抜けることを確かめる]
    ///    処理: [待ちの状態から、関係ない文字で抜けること、Escで閉じることを確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [違えばテストが失敗する]
    /// }
    #[test]
    fn escape_and_other_keys_leave_bar() {
        let mut state = MenuState::default();
        state.set_alt(true);
        state.set_alt(false);
        assert_eq!(state.plain_letter('X'), Step::Ignored);
        assert!(!state.is_active());
        state.set_alt(true);
        state.set_alt(false);
        state.plain_letter('E');
        assert!(state.escape());
        assert!(!state.is_active());
        assert!(!state.escape());
    }

    ///  {
    ///    責務: [tap_again_closes: 開いている時にもう一度Altを単独で押すと閉じることを確かめる]
    ///    処理: [Altを単独で押して離すと、開いている見出しが閉じることを確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [閉じなければテストが失敗する]
    /// }
    #[test]
    fn tap_again_closes() {
        let mut state = MenuState::default();
        state.set_alt(true);
        state.set_alt(false);
        state.plain_letter('F');
        state.set_alt(true);
        state.set_alt(false);
        assert!(!state.is_active(), "{state}");
    }

    ///  {
    ///    責務: [export_quit_key_runs_only_when_enabled: ファイル メニューの X が、有効な時だけ「書き出して終了」を実行することを確かめる]
    ///    処理: [ファイル メニューのXを押し、無効時は消費されず、有効化後は書き出して終了が実行されることを比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    /// }
    #[test]
    fn export_quit_key_runs_only_when_enabled() {
        let mut state = MenuState::default();
        assert!(state.alt_letter('F'));
        assert_eq!(state.plain_letter('X'), Step::Consumed);
        state.enable_export_quit();
        assert!(state.alt_letter('F'));
        assert_eq!(
            state.plain_letter('x'),
            Step::Run(MenuCommand::ExportAndQuit)
        );
        assert!(!state.is_active());
        assert!(state.alt_letter('E'));
        assert_eq!(state.plain_letter('X'), Step::Consumed);
    }
}
