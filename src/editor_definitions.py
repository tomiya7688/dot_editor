"""作品画面で使う定数・履歴の値・メニュー構造・純粋な補助関数。dot_editor から再 export する。"""

import tkinter as tk
from typing import NamedTuple


# 取り消し履歴の件数の上限（件）。バックエンドと同じ50件に揃える（設計 H2）。
HISTORY_LIMIT = 50


# 取り消し履歴の合計バイトの既定の上限（256 MiB）。作品の画素の上限とは別に持つ（設計 H1・H5）。
DEFAULT_HISTORY_LIMIT_BYTES = 256 * 1024 * 1024


# {
#   責務: [HistorySnapshot: 取り消し・やり直し用に、ある時点の作品の参照と版番号を保持する]
#   フィールド: [
#     state: 作品の参照状態（LayeredPixelCanvas._stateの結果。不変として扱う）,
#     width: その時点の論理解像度の横幅,
#     height: その時点の論理解像度の縦幅,
#     version: その時点の版番号（未保存の判定に使う）,
#     size: この履歴が使う大きさ（編集で新しく作られたパッチの画像バイト数）
#   ]
#   補足: [直列化しないため、保存形式の作品データは作らない。履歴の合計の計算に size を使う]
# }
class HistorySnapshot(NamedTuple):
    state: object
    width: int
    height: int
    version: int
    size: int


# 選択セルがないと実行しても何も起きないため、無効にするメニュー動作。
CELL_MENU_ACTIONS = (
    "split_selected_cell",
    "collapse_selected_cell",
    "discard_selected_detail",
)


# 画面下に常に見える、ファイル操作と元に戻す・やり直すのボタン（ラベル, メソッド名）。
TOOLBAR_ACTIONS = (
    ("新規作品", "new_project"),
    ("作品をリセット", "reset_canvas"),
    ("開く", "load_project"),
    ("保存", "save_project"),
    ("別名保存", "save_project_as"),
    ("PNG書き出し", "save_image"),
    ("元に戻す", "undo"),
    ("やり直す", "redo"),
)


# キーボード操作の正本。READMEの操作表と一致することをテストで確認する。
KEY_BINDINGS = (
    ("Alt", "メニューバーに入る"),
    ("F6", "キャンバスとサイドバーを切り替える"),
    ("Shift+F6", "逆向きに切り替える"),
    ("Ctrl+Z", "元に戻す"),
    ("Ctrl+Y", "やり直す"),
    ("Ctrl+ホイール", "拡大・縮小"),
    ("矢印キー", "キャンバスでセルカーソルを動かす"),
    ("Space", "カーソル位置にツールを適用（ブラシと消しゴムは押している間、動かした経路を描く）"),
    ("Enter", "分割済みセルの子セルのモードに入る"),
    ("Esc", "子セルのモードを抜ける"),
)


# {
#   責務: [choose_restore_target: ダイアログを閉じた後にフォーカスを戻す先を決める]
#   処理: [
#     1: 保存した要素、近い要素、最後の既定の順に候補を見る
#     2: 使用可能と判定された最初の候補を返す
#   ]
#   引数: [saved: ダイアログを開く前の要素, neighbors: 代わりの要素, fallback: 最後の既定, is_usable: 使用可否を返す関数]
#   戻り値: [フォーカスを戻す要素。候補がなければNone]
# }
def choose_restore_target(saved, neighbors, fallback, is_usable):
    for candidate in (saved, *neighbors, fallback):
        if candidate is not None and is_usable(candidate):
            return candidate
    return None


# {
#   責務: [widget_exists: Tkの部品がまだ存在して使えるかを調べる]
#   処理: [
#     1: 部品の存在を問い合わせる
#     2: 破棄済みでエラーになる場合は存在しないとみなす
#   ]
#   引数: [widget: 調べるTkの部品]
#   戻り値: [使用できれば真]
# }
def widget_exists(widget):
    try:
        return bool(widget.winfo_exists())
    except tk.TclError:
        return False


# {
#   責務: [menu_spec: メニューバーと各操作項目の構造を一元定義する]
#   処理: [ファイル・編集・描画・レイヤー・色・表示メニューをアクセスキーと操作名付きで返す。書き出し先名があればファイルメニューへ「書き出して終了」を足す]
#   引数: [export_name: --export指定時の書き出し先のファイル名。省略時は「書き出して終了」を出さない]
#   戻り値: [メニュー階層を表すタプル]
# }
def menu_spec(export_name=None):
    export_entries = (
        (
            ("separator",),
            ("command", f"{export_name} へ書き出して終了", "X", "export_and_exit"),
        )
        if export_name
        else ()
    )
    return (
        (
            "ファイル (F)",
            "F",
            (
                ("command", "新規作品", "N", "new_project"),
                ("command", "画像を読み込む", "I", "import_image"),
                ("command", "プロジェクトを読み込む", "O", "load_project"),
                ("command", "プロジェクトを保存", "S", "save_project"),
                ("command", "名前を付けて保存", "A", "save_project_as"),
                ("command", "PNGを保存", "P", "save_image"),
                ("separator",),
                ("command", "作品をリセット", "R", "reset_canvas"),
                *export_entries,
            ),
        ),
        (
            "編集 (E)",
            "E",
            (
                ("command", "元に戻す", "U", "undo", "Ctrl+Z"),
                ("command", "やり直す", "R", "redo", "Ctrl+Y"),
            ),
        ),
        (
            "描画 (T)",
            "T",
            (
                (
                    "cascade",
                    "描画ツール",
                    "T",
                    (
                        ("command", "ブラシ (B)", "B", "activate_brush"),
                        ("command", "塗りつぶし (F)", "F", "activate_fill"),
                        ("command", "消しゴム (E)", "E", "activate_eraser"),
                        ("command", "スポイト (P)", "P", "activate_eyedropper"),
                    ),
                ),
                ("command", "選択セルを4分割", "S", "split_selected_cell"),
                ("command", "選択セルを折りたたむ", "C", "collapse_selected_cell"),
                ("command", "選択セルの細部を破棄", "D", "discard_selected_detail"),
            ),
        ),
        (
            "レイヤー (L)",
            "L",
            (
                ("layer-list", "レイヤーを選択", "S"),
                ("command", "追加", "A", "add_layer"),
                ("command", "削除", "R", "remove_layer"),
                ("command", "上へ移動", "U", "move_layer_up"),
                ("command", "下へ移動", "D", "move_layer_down"),
                ("command", "表示切替", "V", "toggle_layer_visibility"),
                ("command", "名称変更", "N", "rename_layer"),
            ),
        ),
        (
            "色 (C)",
            "C",
            (
                ("palette", "パレット色", "P"),
                ("command", "任意の色を選ぶ", "C", "choose_color"),
            ),
        ),
        (
            "表示 (V)",
            "V",
            (
                ("radio", "細部を保持", "P", "detail_policy", "preserve"),
                ("radio", "細部を破棄", "D", "detail_policy", "discard"),
                ("command", "論理解像度を変更", "R", "change_size"),
                ("command", "表示サイズを変更", "C", "change_canvas_size"),
                ("command", "解像度アップ", "U", "upscale_resolution"),
                ("command", "ズームイン", "I", "zoom_in"),
                ("command", "ズームアウト", "O", "zoom_out"),
            ),
        ),
        (
            "ヘルプ (H)",
            "H",
            (
                ("command", "基本操作", "B", "help_basic"),
                ("command", "キーボード", "K", "help_keyboard"),
                ("command", "CLIコマンド表", "C", "help_commands"),
                ("command", "バージョン情報", "V", "help_about"),
            ),
        ),
    )
