//! Altキーのアクセスキーの共通規則（キーの表・予約キー・重複検査・印の表示条件・Alt＋文字の取り出し）。
//! 表の内容は `src/alt_keys.py` の ALT_KEY_TABLE と同じにし、テストで比較する。

use eframe::egui;

///  {
///    責務: [ALT_KEY_TABLE: 部品の属性名と、Alt＋文字で押すアクセスキーの対応の正本（Python版と同じ内容）]
///    処理: [Python版 src/alt_keys.py の ALT_KEY_TABLE と同じ順・同じ値で並べる]
///    フィールド: [組の先頭は属性名、2番目はアクセスキー（英字1文字または数字1文字）]
///    副作用: [なし]
///    エラー: [なし]
///    補足: [Rust版のGUIが持つ部品のうち、この表にある名前だけに印を出す（一覧は main.rs の RUST_ALT_TARGETS）]
/// }
pub const ALT_KEY_TABLE: &[(&str, &str)] = &[
    ("brush_button", "B"),
    ("fill_button", "I"),
    ("eraser_button", "X"),
    ("eyedropper_button", "P"),
    ("color_button", "K"),
    ("palette_save_button", "S"),
    ("palette_load_button", "O"),
    ("palette_delete_button", "M"),
    ("add_layer_button", "A"),
    ("remove_layer_button", "R"),
    ("move_layer_up_button", "U"),
    ("move_layer_down_button", "D"),
    ("layer_visibility_button", "Y"),
    ("rename_layer_button", "N"),
    ("size_button", "G"),
    ("upscale_button", "J"),
    ("halve_button", "Q"),
    ("zoom_out_button", "W"),
    ("zoom_in_button", "Z"),
    ("detail_toggle_button", "1"),
    ("undo_button", "2"),
    ("redo_button", "3"),
    ("import_button", "4"),
    ("save_button", "5"),
    ("new_project_button", "6"),
    ("save_project_button", "7"),
    ("save_project_as_button", "8"),
    ("load_project_button", "9"),
    ("reset_button", "0"),
];

///  {
///    責務: [RESERVED_ALT_KEY_COMBOS: 割り当てを禁じるOS・アプリ既定の組み合わせ（Python版と同じ内容）]
///    処理: [Alt+F4・Alt+Tab・Alt+Space・F10を、小文字の表記で保持する]
///    フィールド: [要素は「alt+キー名」または単独キー名の文字列]
///    副作用: [なし]
///    エラー: [なし]
///    補足: [キー名の比較は大文字小文字を区別しない（検査時に小文字へ直す）]
/// }
pub const RESERVED_ALT_KEY_COMBOS: &[&str] = &["alt+f4", "alt+tab", "alt+space", "f10"];

///  {
///    責務: [normalize_access_key: アクセスキーを比較用の1文字（小文字）へ正規化する]
///    処理: [
///      1: 英字または数字の1文字かを確かめる
///      2: 英字は小文字にして返す
///    ]
///    引数: [key: 検査するアクセスキー]
///    戻り値: [小文字化した1文字。英数字1文字でなければNone]
///    エラー: [なし（不正な形式はNoneで表す）]
/// }
pub fn normalize_access_key(key: &str) -> Option<char> {
    let mut chars = key.chars();
    match (chars.next(), chars.next()) {
        (Some(c), None) if c.is_ascii_alphanumeric() => Some(c.to_ascii_lowercase()),
        _ => None,
    }
}

///  {
///    責務: [find_duplicate_keys: 同じアクセスキーを複数の部品が使っているかを調べる]
///    処理: [
///      1: 各組のキーを正規化して出現回数を数える
///      2: 2回以上出るキーを並べて返す
///    ]
///    引数: [entries: 属性名とキーの組の列]
///    戻り値: [重複しているキーのソート済みリスト。重複がなければ空リスト]
///    エラー: [なし（英数字1文字でないキーは数えない）]
/// }
pub fn find_duplicate_keys(entries: &[(&str, &str)]) -> Vec<char> {
    let mut keys: Vec<char> = entries
        .iter()
        .filter_map(|(_name, key)| normalize_access_key(key))
        .collect();
    keys.sort_unstable();
    let mut duplicates = Vec::new();
    for pair in keys.windows(2) {
        if pair[0] == pair[1] && duplicates.last() != Some(&pair[0]) {
            duplicates.push(pair[0]);
        }
    }
    duplicates
}

///  {
///    責務: [validate_alt_key_table: アクセスキー表が規則を満たすかを検査する]
///    処理: [
///      1: 予約キーと同じ割当でないことを確かめる
///      2: 各キーが英数字1文字であることを確かめる
///      3: 表内に重複がないことを確かめる
///    ]
///    引数: [entries: 属性名とキーの組の列]
///    戻り値: [成功なら空の結果、規則を破る場合は説明の文字列]
///    エラー: [予約キーの割当、不正なキー、重複があればErr]
///    補足: [Python版にあるメニューバーとの衝突検査は、Rust版にメニューバーがないため持たない]
/// }
pub fn validate_alt_key_table(entries: &[(&str, &str)]) -> Result<(), String> {
    for (name, key) in entries {
        // 予約の判定は整形前の表記で行い、F10やF4が形式エラーに紛れないようにする。
        let raw = key.to_lowercase();
        let combo = format!("alt+{raw}");
        if RESERVED_ALT_KEY_COMBOS.contains(&raw.as_str())
            || RESERVED_ALT_KEY_COMBOS.contains(&combo.as_str())
        {
            return Err(format!("reserved key assigned to {name}: {key}"));
        }
        if normalize_access_key(key).is_none() {
            return Err(format!(
                "access key must be one ASCII letter or digit: {key:?}"
            ));
        }
    }
    let duplicates = find_duplicate_keys(entries);
    if duplicates.is_empty() {
        Ok(())
    } else {
        Err(format!("duplicate access keys: {duplicates:?}"))
    }
}

///  {
///    責務: [alt_key_for: 部品の属性名から、そのアクセスキーを引く]
///    処理: [表を順に見て、属性名に一致する組のキーを正規化して返す]
///    引数: [name: 部品の属性名, entries: 属性名とキーの組の列]
///    戻り値: [正規化したアクセスキー。表にない場合はNone]
///    エラー: [なし]
/// }
pub fn alt_key_for(name: &str, entries: &[(&str, &str)]) -> Option<char> {
    entries
        .iter()
        .find(|(entry_name, _key)| *entry_name == name)
        .and_then(|(_name, key)| normalize_access_key(key))
}

///  {
///    責務: [hints_visible: アクセスキーの印を今のフレームに出すかを決める]
///    処理: [Altが押されていて、窓がフォーカスを持ち、メニュー・選択欄の開いたものと確認段が無い時だけ真にする]
///    引数: [alt_down: Altを押しているか, focused: 窓がフォーカスを持つか, popup_open: 開いているポップアップがあるか, dialog_open: 確認待ちの段があるか]
///    戻り値: [印を出すなら真]
///    エラー: [なし]
/// }
pub fn hints_visible(alt_down: bool, focused: bool, popup_open: bool, dialog_open: bool) -> bool {
    alt_down && focused && !popup_open && !dialog_open
}

///  {
///    責務: [egui_key_for: アクセスキーの文字をeguiのキーへ変換する]
///    処理: [英数字を大文字にして、egui の名前からキーを引く]
///    引数: [key: アクセスキーの1文字]
///    戻り値: [対応するキー。無ければNone]
///    エラー: [なし]
/// }
pub fn egui_key_for(key: char) -> Option<egui::Key> {
    egui::Key::from_name(&key.to_ascii_uppercase().to_string())
}

///  {
///    責務: [take_alt_key: Alt＋文字の押下を1つ取り出し、処理したキーを消費する]
///    処理: [
///      1: Altが押され、利用できるキーに当たる押下の入力を探す
///      2: 当たった入力を取り除く（押しっぱなしの繰り返しは取り除くが実行はしない）
///      3: 実行できる最初の押下の文字を返す。対応する文字入力も取り除く
///    ]
///    引数: [input: 入力の状態（消費するため可変）, available: 今の画面で印が出ている部品のアクセスキー]
///    戻り値: [実行するアクセスキー。無ければNone]
///    エラー: [なし]
/// }
pub fn take_alt_key(input: &mut egui::InputState, available: &[char]) -> Option<char> {
    let mut fired: Option<char> = None;
    let mut index = 0;
    while index < input.events.len() {
        let hit = match &input.events[index] {
            egui::Event::Key {
                key,
                pressed: true,
                repeat,
                modifiers,
                ..
            } if modifiers.alt && !modifiers.ctrl && !modifiers.command => available
                .iter()
                .copied()
                .find(|candidate| egui_key_for(*candidate) == Some(*key))
                .map(|candidate| (candidate, *repeat)),
            _ => None,
        };
        match hit {
            Some((candidate, repeat)) => {
                input.events.remove(index);
                if !repeat && fired.is_none() {
                    fired = Some(candidate);
                }
            }
            None => index += 1,
        }
    }
    if let Some(candidate) = fired {
        let text = candidate.to_ascii_uppercase().to_string();
        input.events.retain(
            |event| !matches!(event, egui::Event::Text(typed) if typed.eq_ignore_ascii_case(&text)),
        );
    }
    fired
}

///  {
///    責務: [draw_hint: 部品の右上にアクセスキーの印（大文字・下線付き）を重ねて描く]
///    処理: [大文字の文字を黄色の小さな札に描き、下端に下線を引く。部品の配置は変えない]
///    引数: [painter: 印を描く描画先（部品の上の層）, anchor: 印を付ける部品の矩形, key: アクセスキーの1文字]
///    戻り値: [なし]
///    エラー: [なし]
///    副作用: [描画先へ図形を追加する]
/// }
pub fn draw_hint(painter: &egui::Painter, anchor: egui::Rect, key: char) {
    // Python版の印と同じ配色（黄色の札に濃い文字）
    let fill = egui::Color32::from_rgb(255, 209, 102);
    let text_color = egui::Color32::from_rgb(11, 15, 20);
    let galley = painter.layout_no_wrap(
        key.to_ascii_uppercase().to_string(),
        egui::FontId::proportional(11.0),
        text_color,
    );
    let size = galley.size() + egui::vec2(4.0, 0.0);
    let min = egui::pos2(anchor.right() - size.x, anchor.top());
    let hint = egui::Rect::from_min_size(min, size);
    painter.rect_filled(hint, 2.0, fill);
    painter.galley(min + egui::vec2(2.0, 0.0), galley, text_color);
    // 下線は札の下端の少し上に引く
    let line_y = hint.bottom() - 1.0;
    painter.line_segment(
        [
            egui::pos2(hint.left() + 2.0, line_y),
            egui::pos2(hint.right() - 2.0, line_y),
        ],
        egui::Stroke::new(1.0, text_color),
    );
}

#[cfg(test)]
mod tests {
    use super::*;

    // Python版の表（src/alt_keys.py）。比較のため、同じファイルを読んで組を取り出す。
    const PYTHON_ALT_KEYS: &str = include_str!("../../../../src/alt_keys.py");

    ///  {
    ///    責務: [python_table: Python版の ALT_KEY_TABLE を属性名とキーの組として読み出す]
    ///    処理: [ALT_KEY_TABLE = ( の行から ) の行までを読み、("名前", "キー"), の形の行を取り出す]
    ///    引数: []
    ///    戻り値: [Python版の組の列]
    ///    エラー: [表の行の形が読めない場合はパニックする（テストの失敗として扱う）]
    /// }
    fn python_table() -> Vec<(String, String)> {
        let mut in_table = false;
        let mut entries = Vec::new();
        for line in PYTHON_ALT_KEYS.lines() {
            let trimmed = line.trim();
            if trimmed == "ALT_KEY_TABLE = (" {
                in_table = true;
                continue;
            }
            if !in_table {
                continue;
            }
            if trimmed == ")" {
                break;
            }
            let inner = trimmed
                .strip_prefix('(')
                .and_then(|rest| rest.strip_suffix("),"))
                .expect("Python版の表の行の形");
            let (name, key) = inner.split_once(", ").expect("名前とキーの区切り");
            let name = name.trim_matches('"');
            let key = key.trim_matches('"');
            entries.push((name.to_owned(), key.to_owned()));
        }
        entries
    }

    ///  {
    ///    責務: [table_has_no_duplicates: 表に同じアクセスキーが2回ないことを確かめる]
    ///    処理: [重複の検査結果が空であり、表全体の検査が通ることを確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [重複があればテストが失敗する]
    /// }
    #[test]
    fn table_has_no_duplicates() {
        assert_eq!(find_duplicate_keys(ALT_KEY_TABLE), Vec::<char>::new());
        assert_eq!(validate_alt_key_table(ALT_KEY_TABLE), Ok(()));
    }

    ///  {
    ///    責務: [table_avoids_reserved_keys: 表が予約キーを使っていないことを確かめる]
    ///    処理: [各キーを小文字にし、単独とAlt付きの表記が予約に無いことを確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [予約キーを使っていればテストが失敗する]
    /// }
    #[test]
    fn table_avoids_reserved_keys() {
        for (name, key) in ALT_KEY_TABLE {
            let raw = key.to_lowercase();
            assert!(!RESERVED_ALT_KEY_COMBOS.contains(&raw.as_str()), "{name}");
            assert!(
                !RESERVED_ALT_KEY_COMBOS.contains(&format!("alt+{raw}").as_str()),
                "{name}"
            );
        }
        for reserved in ["F10", "F4", "Tab", "Space"] {
            assert!(validate_alt_key_table(&[("probe", reserved)]).is_err());
        }
    }

    ///  {
    ///    責務: [table_matches_python: Rust版の表がPython版の表と同じ順・同じ内容であることを確かめる]
    ///    処理: [src/alt_keys.py の表を読み、Rust版の表と属性名・キーを1件ずつ比べる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [件数や内容が違えばテストが失敗する]
    /// }
    #[test]
    fn table_matches_python() {
        let python = python_table();
        let rust: Vec<(String, String)> = ALT_KEY_TABLE
            .iter()
            .map(|(name, key)| ((*name).to_owned(), (*key).to_owned()))
            .collect();
        assert_eq!(rust.len(), 29);
        assert_eq!(rust, python);
    }

    ///  {
    ///    責務: [every_key_is_usable: 表の全キーが1文字の英数字で、egui のキーに変換できることを確かめる]
    ///    処理: [正規化と egui_key_for が全キーで値を返すことを確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [変換できないキーがあればテストが失敗する]
    /// }
    #[test]
    fn every_key_is_usable() {
        for (name, key) in ALT_KEY_TABLE {
            let normalized = normalize_access_key(key);
            assert!(normalized.is_some(), "{name}");
            let c = normalized.expect("直前で確かめた");
            assert!(egui_key_for(c).is_some(), "{name}: {c}");
        }
        assert_eq!(normalize_access_key("F10"), None);
        assert_eq!(normalize_access_key("ab"), None);
        assert_eq!(normalize_access_key("あ"), None);
    }

    ///  {
    ///    責務: [duplicate_is_detected: 重複がある表を見つけられることを確かめる]
    ///    処理: [大文字と小文字だけが違う同じキーを重複として数える]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [重複を見逃せばテストが失敗する]
    /// }
    #[test]
    fn duplicate_is_detected() {
        let entries = [("a", "B"), ("b", "b"), ("c", "C")];
        assert_eq!(find_duplicate_keys(&entries), vec!['b']);
        assert!(validate_alt_key_table(&entries).is_err());
    }

    ///  {
    ///    責務: [alt_key_for_finds_names: 属性名からキーを引けることを確かめる]
    ///    処理: [表にある名前は正規化したキーを返し、無い名前はNoneを返す]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [引けなければテストが失敗する]
    /// }
    #[test]
    fn alt_key_for_finds_names() {
        assert_eq!(alt_key_for("undo_button", ALT_KEY_TABLE), Some('2'));
        assert_eq!(alt_key_for("color_button", ALT_KEY_TABLE), Some('k'));
        assert_eq!(alt_key_for("no_such_button", ALT_KEY_TABLE), None);
    }

    ///  {
    ///    責務: [hints_hidden_during_menu_and_dialog: 印の表示条件（Alt・フォーカス・メニュー・確認段）を確かめる]
    ///    処理: [Altを押している時だけ真になり、フォーカス喪失・ポップアップ・確認段のどれかで偽になることを確かめる]
    ///    引数: []
    ///    戻り値: [なし。失敗はテストの失敗]
    ///    エラー: [条件と違えばテストが失敗する]
    /// }
    #[test]
    fn hints_hidden_during_menu_and_dialog() {
        assert!(hints_visible(true, true, false, false));
        assert!(!hints_visible(false, true, false, false));
        assert!(!hints_visible(true, false, false, false));
        assert!(!hints_visible(true, true, true, false));
        assert!(!hints_visible(true, true, false, true));
    }
}
