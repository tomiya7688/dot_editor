"""Altキーのアクセスキーの共通規則（キーの表・重複検査・予約キー）。

Python版とテストが同じ表を使うため、表はこのモジュールの1か所だけに置く。
"""

# {
#   責務: [ALT_KEY_TABLE: 部品の属性名と、Alt+文字で押すアクセスキーの対応の正本]
#   処理: [部品の属性名とキーの組を並べ、同じキーの重複を検査できる形で保持する]
#   フィールド: [組の先頭は属性名、2番目はアクセスキー（英字1文字または数字1文字）]
#   補足: [メニューバーのアクセスキー（F・E・T など）とは validate_alt_key_table で別に検査する]
# }
ALT_KEY_TABLE = (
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
)

# {
#   責務: [RESERVED_ALT_KEY_COMBOS: 割り当てを禁じるOS・アプリ既定の組み合わせ]
#   処理: [Alt+F4・Alt+Tab・Alt+Space・F10を、正規化した表記で保持する]
#   フィールド: [要素は「Alt+キー名」または単独キー名の文字列]
#   補足: [キー名の比較は大文字小文字を区別しない]
# }
RESERVED_ALT_KEY_COMBOS = frozenset({"alt+f4", "alt+tab", "alt+space", "f10"})


# {
#   責務: [normalize_access_key: アクセスキーを比較用の1文字へ正規化する]
#   処理: [
#     1: 英字または数字の1文字かを確かめる
#     2: 大文字小文字を区別せず比較できるよう小文字にする
#   ]
#   引数: [key: 検査するアクセスキー]
#   戻り値: [小文字化した1文字]
#   エラー: [英数字1文字でなければValueError]
# }
def normalize_access_key(key):
    if not isinstance(key, str) or len(key) != 1 or not key.isascii() or not key.isalnum():
        raise ValueError(f"access key must be one ASCII letter or digit: {key!r}")
    return key.lower()


# {
#   責務: [find_duplicate_keys: 同じアクセスキーを複数の部品が使っているかを調べる]
#   処理: [
#     1: 各組のキーを正規化して出現回数を数える
#     2: 2回以上出るキーを並べて返す
#   ]
#   引数: [entries: 属性名とキーの組の列]
#   戻り値: [重複しているキーのソート済みリスト。重複がなければ空リスト]
# }
def find_duplicate_keys(entries):
    counts = {}
    for _name, key in entries:
        normalized = normalize_access_key(key)
        counts[normalized] = counts.get(normalized, 0) + 1
    return sorted(key for key, count in counts.items() if count > 1)


# {
#   責務: [validate_alt_key_table: アクセスキー表が規則を満たすかを検査する]
#   処理: [
#     1: 各キーが英数字1文字であることを確かめる
#     2: 予約キーと同じでないことを確かめる
#     3: 表内の重複と、メニューバーのアクセスキーとの重複がないことを確かめる
#   ]
#   引数: [entries: 属性名とキーの組の列, menu_keys: メニューバーのアクセスキーの列]
#   戻り値: [なし。規則を破る場合はValueErrorを送出する]
#   エラー: [不正なキー、予約キーの割当、重複があればValueError]
# }
def validate_alt_key_table(entries, menu_keys):
    menu_normalized = {normalize_access_key(key) for key in menu_keys}
    for name, key in entries:
        # 予約の判定は整形前の表記で行い、F10やF4が形式エラーに紛れないようにする。
        raw = str(key).casefold()
        if raw in RESERVED_ALT_KEY_COMBOS or f"alt+{raw}" in RESERVED_ALT_KEY_COMBOS:
            raise ValueError(f"reserved key assigned to {name}: {key}")
        normalize_access_key(key)
    duplicates = find_duplicate_keys(entries)
    if duplicates:
        raise ValueError(f"duplicate access keys: {duplicates}")
    clashes = sorted(normalize_access_key(key) for _name, key in entries)
    clashes = [key for key in clashes if key in menu_normalized]
    if clashes:
        raise ValueError(f"access keys clash with menu bar: {sorted(set(clashes))}")


# {
#   責務: [alt_key_for: 部品の属性名から、そのアクセスキーを引く]
#   処理: [表を順に見て、属性名に一致する組のキーを正規化して返す]
#   引数: [name: 部品の属性名, entries: 属性名とキーの組の列]
#   戻り値: [正規化したアクセスキー。表にない場合はNone]
# }
def alt_key_for(name, entries):
    for entry_name, key in entries:
        if entry_name == name:
            return normalize_access_key(key)
    return None
