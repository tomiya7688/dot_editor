import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog
from typing import NamedTuple

from PIL import Image, ImageTk

import canvas_limits
import help_content
import palette_store
import recent_files
import ui_prefs
from alt_keys import ALT_KEY_TABLE, validate_alt_key_table
from canvas_cursor import CanvasCursor, cell_bounds, scroll_offset
from canvas_limits import CanvasLimitsError
from color_dialog import ask_color
from color_model import RgbColor
from default_palette import DEFAULT_PALETTE_COLORS
from palette_store import PaletteStoreError
from stroke import StrokeSession
from ui_prefs import UiPrefsError
from pixel_backend import PixelCanvas
from pixel_commands import PixelCommandAPI
from pixel_layers import LayeredPixelCanvas, created_patch_bytes
from resolution_field import halved_resolution, resolution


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
#   処理: [ファイル・編集・描画・レイヤー・色・表示メニューをアクセスキーと操作名付きで返す]
#   引数: []
#   戻り値: [メニュー階層を表すタプル]
# }
def menu_spec():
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
                ("recent", "最近使った作品", "E"),
                ("command", "PNGを保存", "P", "save_image"),
                ("separator",),
                ("command", "作品をリセット", "R", "reset_canvas"),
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


# {
#   責務: [PixelEditor: ドット絵編集画面とGUI操作を管理する]
#   フィールド: [
#     master: Tkメインウィンドウ
#     backend: レイヤー付き作品データ
#     canvas: 描画画像とグリッドを表示するキャンバス
#     canvas_width、canvas_height: 表示領域の幅と高さ
#     num_pixels_x、num_pixels_y: 論理解像度
#     current_color、tool、detail_policy: 描画色・選択ツール・細部処理方針
#     selected_cell: 選択中の論理セル
#     history、future: Undo/Redo用の作品スナップショット
#     zoom_factor: 表示倍率
#     pixel_size、pixel_size_y、display_pixel_size: 論理画素の表示寸法
#     sidebar_focus_targets、sidebar_frame、sidebar_viewport: スクロール可能なサイドバーとフォーカス対象
#     image、photo: 合成画像とTk表示用画像
#     menu_bar、editor_menus、layer_select_menu、palette_menu: メニュー部品
#     tool_buttons、brush_button、fill_button、eraser_button、eyedropper_button: 描画ツールUI
#     split_button、collapse_button、discard_button、tool_status_label: 分割操作とツール状態UI
#     sidebar_groups、group_open_states、ui_prefs_error: 右側グループの部品・開閉状態・設定ファイルの読込問題
#     max_memory_mib、canvas_limit_error: 作品の合計画素数の上限（MiB）と、上限の設定ファイルの読込問題
#     detail_toggle_button、detail_summary_label、detail_body、detail_panel_open、detail_panel_widgets: 細部・解像度の展開欄
#     color_button、palette_colors、palette_buttons: 色選択UI
#     palette_name、palette_file_error、palette_frame、palette_name_label: 現在のパレット名と起動時の読込問題・見本欄
#     palette_save_button、palette_load_button、palette_delete_button: パレットの保存・読込・削除UI
#     layer_list、layer_menu_selection、_layer_names、add_layer_button、remove_layer_button: レイヤー一覧と追加・削除UI
#     move_layer_up_button、move_layer_down_button、layer_visibility_button、rename_layer_button: レイヤー操作UI
#     resolution_label、size_button、canvas_size_button、upscale_button、halve_button、halve_note_label: 解像度・表示寸法UI
#     zoom_in_button、zoom_out_button: 表示倍率UI
#     undo_button、redo_button、import_button、save_button、
#     save_project_button、load_project_button、reset_button: ファイル・履歴操作UI
#   ]
# }
class PixelEditor:
    # 版番号と履歴の既定値。__init__を通らない生成（検査用）でも未保存の判定と履歴が動くように、クラスにも置く。
    version_seq = 0
    doc_version = 0
    saved_version = None
    history_limit_bytes = DEFAULT_HISTORY_LIMIT_BYTES

    # {
    #   責務: [__init__: 編集画面の初期状態とGUI部品を構築する]
    #   処理: [
    #     1: ウィンドウ・作品モデル・描画キャンバスを初期化する
    #     2: サイドバー、フォーカス移動、ショートカット、メニューを登録する
    #   ]
    #   引数: [master: 編集画面を配置するTkウィンドウ]
    #   戻り値: [なし。初期化済みインスタンスを構成する]
    # }
    def __init__(self, master):
        self.master = master
        self.master.title("ドット絵エディタ")
        self.master.configure(bg="#0b0f14")
        self.master.geometry("1040x740")
        self.master.minsize(900, 640)
        self.master.grid_columnconfigure(0, weight=1)
        self.master.grid_rowconfigure(0, weight=1)
        self.canvas_width = self.canvas_height = 640
        self.num_pixels_x = self.num_pixels_y = 2
        self.current_color = (255, 255, 255)
        self.selected_cell = None
        self.cursor = CanvasCursor()
        self.stroke = StrokeSession()
        self.release_job = None
        self.transaction_before = None
        self.transaction_changed = False
        self.tool = "brush"
        self.palette_colors = list(DEFAULT_PALETTE_COLORS)
        # 保存済みパレットの名前（Noneは標準パレット）と、起動時に読めなかった理由（空なら問題なし）。
        self.palette_name = None
        self.palette_file_error = ""
        try:
            palette_store.load_palettes()
        except PaletteStoreError as error:
            self.palette_file_error = error.message
        # 右側のグループの開閉（固定ID→開いているならTrue）。読めない時は既定の開閉で起動し、ファイルは書き換えない。
        self.group_open_states = dict(ui_prefs.DEFAULT_GROUPS_OPEN)
        self.ui_prefs_error = ""
        try:
            self.group_open_states = ui_prefs.load_ui_prefs()
        except UiPrefsError as error:
            self.ui_prefs_error = error.message
        self.history, self.future = [], []
        # 版番号: 作品を変えるたびに新しく振る整数。保存時点の版番号と比べて未保存を判定する（設計 H9）。
        self.version_seq = 0
        self.doc_version = 0
        self.saved_version = None
        # 取り消し履歴の合計バイトの上限。作品の画素の上限とは別に持つ（設計 H1）。
        self.history_limit_bytes = DEFAULT_HISTORY_LIMIT_BYTES
        # 作品の合計画素数の上限（MiB）。読めない時は既定値で起動し、理由を残す（画面設定と同じく設定ファイルは書き換えない）。
        self.max_memory_mib = canvas_limits.DEFAULT_MAX_MEMORY_MIB
        self.canvas_limit_error = ""
        try:
            self.max_memory_mib = canvas_limits.read_canvas_limits()
        except CanvasLimitsError as error:
            self.canvas_limit_error = error.message
        self.backend = self.apply_pixel_budget(LayeredPixelCanvas(2))
        self.zoom_factor = 1.0
        self.detail_policy = tk.StringVar(master=master, value="preserve")
        self.layer_menu_selection = tk.StringVar(master=master, value=self.backend.active_layer)
        self.canvas = tk.Canvas(
            master,
            bg="#111820",
            highlightthickness=2,
            highlightbackground="#3b4654",
            highlightcolor="#80d4ff",
            takefocus=1,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.canvas.bind("<Configure>", self.on_canvas_configure, add="+")
        self.canvas.bind("<Control-MouseWheel>", self.zoom_with_wheel)
        self.build_toolbar()
        self.build_sidebar()
        self.bind_focus_region_navigation()
        self.bind_global_shortcuts()
        self.build_menu_bar()
        self.register_alt_targets()
        self.bind_alt_access_keys()
        self.initialize_canvas_input()
        # 保存先は未設定(無題)で始める
        self.current_path = None
        self.mark_saved()
        self.master.protocol("WM_DELETE_WINDOW", self.on_close)

    # {
    #   責務: [initialize_canvas_input: 初期表示を整え、キャンバスのマウス入力を登録する]
    #   処理: [
    #     1: キャンバス寸法とレイヤー一覧を現在のモデルに合わせる
    #     2: 描画と中ボタン移動のマウス入力を登録する
    #   ]
    #   引数: []
    #   戻り値: [なし。メニューを開かなくても起動直後から入力が有効になる]
    # }
    def initialize_canvas_input(self):
        self.update_canvas_size()
        self.refresh_layer_list()
        self.canvas.bind("<Button-1>", self.on_canvas_press)
        for key, step in (("Left", (-1, 0)), ("Right", (1, 0)), ("Up", (0, -1)), ("Down", (0, 1))):
            self.canvas.bind(f"<{key}>", lambda event, step=step: self.move_cursor(*step))
        self.canvas.bind("<KeyPress-space>", self.on_space_down)
        self.canvas.bind("<KeyRelease-space>", self.on_space_up)
        self.canvas.bind("<FocusOut>", self.cancel_stroke)
        self.canvas.bind("<Return>", lambda event: self.enter_child_cell())
        self.canvas.bind("<Escape>", lambda event: self.leave_child_cell())
        self.canvas.bind("<B1-Motion>", self.paint_pixel)
        self.canvas.bind("<ButtonRelease-1>", self.on_canvas_release)
        self.canvas.bind("<ButtonPress-2>", self.begin_pan)
        self.canvas.bind("<B2-Motion>", self.pan_canvas)

    RELEASE_CONFIRM_MS = 30

    # {
    #   責務: [access_label: メニュー表示名へアクセスキーと下線位置を反映する]
    #   処理: [
    #     1: 表示名から大文字小文字を区別せずキー位置を探す
    #     2: 見つからなければ括弧付きキーを追加して位置を求める
    #   ]
    #   引数: [label: メニュー項目名, access_key: アクセスキー]
    #   戻り値: [表示名と下線位置の組]
    # }
    @staticmethod
    def access_label(label, access_key):
        position = label.casefold().find(access_key.casefold())
        if position < 0:
            label = f"{label} ({access_key.upper()})"
            position = label.casefold().rfind(access_key.casefold())
        return label, position

    # {
    #   責務: [add_access_key: アクセスキー付きのコマンド項目をメニューへ追加する]
    #   処理: [表示名と下線位置を求め、追加オプションとともにcommand項目へ渡す]
    #   引数: [cls: PixelEditor型, menu: 追加先メニュー, label: 項目名, access_key: アクセスキー, options: Tkメニューへ渡す追加設定]
    #   戻り値: [なし。指定メニューを更新する]
    # }
    @classmethod
    def add_access_key(cls, menu, label, access_key, **options):
        label, position = cls.access_label(label, access_key)
        menu.add_command(label=label, underline=position, **options)

    # {
    #   責務: [build_menu_bar: 定義済み構造からメニューバーを構築する]
    #   処理: [
    #     1: メニュー状態と遅延生成メニューの参照を初期化する
    #     2: menu_specの各階層をTkメニューに変換してウィンドウへ設定する
    #   ]
    #   引数: []
    #   戻り値: [なし。selfのメニュー部品を初期化する]
    # }
    def build_menu_bar(self):
        self.menu_bar = tk.Menu(self.master, tearoff=False)
        self.editor_menus = {}
        self.menu_command_entries = {}
        self.layer_select_menu = None
        self.palette_menu = None
        for label, access_key, entries in menu_spec():
            visible_label, underline = self.access_label(label, access_key)
            menu = tk.Menu(self.menu_bar, tearoff=False, postcommand=self.update_menu_state)
            self.populate_menu(menu, entries)
            self.editor_menus[label] = menu
            self.menu_bar.add_cascade(label=visible_label, menu=menu, underline=underline)
        self.master.configure(menu=self.menu_bar)

    # {
    #   責務: [populate_menu: メニュー定義の各項目をTkメニューへ展開する]
    #   処理: [
    #     1: separator、command、cascade、radio項目を種類別に生成する
    #     2: レイヤー・パレット項目は選択時に内容を更新するコールバックを結ぶ
    #     3: 未知の項目種類はValueErrorで拒否する
    #   ]
    #   引数: [menu: 項目を追加するTkメニュー, entries: 展開するメニュー定義]
    #   戻り値: [なし。指定メニューと遅延生成メニュー参照を更新する]
    # }
    def populate_menu(self, menu, entries):
        for entry in entries:
            kind = entry[0]
            if kind == "separator":
                menu.add_separator()
            elif kind == "command":
                _, label, access_key, action, *accelerator = entry
                self.add_access_key(
                    menu,
                    label,
                    access_key,
                    command=getattr(self, action),
                    accelerator=accelerator[0] if accelerator else "",
                )
                self.menu_command_entries[action] = (menu, menu.index(tk.END))
            elif kind == "cascade":
                _, label, access_key, children = entry
                submenu = tk.Menu(menu, tearoff=False, postcommand=self.update_menu_state)
                self.populate_menu(submenu, children)
                visible_label, underline = self.access_label(label, access_key)
                menu.add_cascade(label=visible_label, underline=underline, menu=submenu)
            elif kind == "radio":
                _, label, access_key, variable_name, value = entry
                variable = getattr(self, variable_name)
                visible_label, underline = self.access_label(label, access_key)
                menu.add_radiobutton(
                    label=visible_label,
                    underline=underline,
                    variable=variable,
                    value=value,
                )
            elif kind == "layer-list":
                _, label, access_key = entry
                submenu = tk.Menu(menu, tearoff=False)
                # ループで submenu が上書きされるため、既定引数で今のメニューを束縛する。
                submenu.configure(
                    postcommand=lambda target=submenu: self.populate_layer_menu(target)
                )
                visible_label, underline = self.access_label(label, access_key)
                menu.add_cascade(
                    label=visible_label,
                    underline=underline,
                    menu=submenu,
                )
                self.layer_select_menu = submenu
            elif kind == "palette":
                _, label, access_key = entry
                submenu = tk.Menu(menu, tearoff=False)
                # ループで submenu が上書きされるため、既定引数で今のメニューを束縛する。
                submenu.configure(
                    postcommand=lambda target=submenu: self.populate_palette_menu(target)
                )
                visible_label, underline = self.access_label(label, access_key)
                menu.add_cascade(
                    label=visible_label,
                    underline=underline,
                    menu=submenu,
                )
                self.palette_menu = submenu
            elif kind == "recent":
                _, label, access_key = entry
                submenu = tk.Menu(menu, tearoff=False)
                # ループで submenu が上書きされるため、既定引数で今のメニューを束縛する。
                submenu.configure(
                    postcommand=lambda target=submenu: self.populate_recent_menu(target)
                )
                visible_label, underline = self.access_label(label, access_key)
                menu.add_cascade(
                    label=visible_label,
                    underline=underline,
                    menu=submenu,
                )
            else:
                raise ValueError(f"unknown menu entry type: {kind}")

    # {
    #   責務: [update_menu_state: 操作対象がないメニュー項目を無効化する]
    #   処理: [履歴・レイヤー数・選択セルの有無を確認し、動作名で各項目の状態を設定する]
    #   引数: []
    #   戻り値: [なし。既存メニューの有効状態を更新する]
    # }
    def update_menu_state(self):
        self.set_menu_command_state("undo", bool(self.history))
        self.set_menu_command_state("redo", bool(self.future))
        self.set_menu_command_state("remove_layer", len(self.backend.layers) > 1)
        has_cell = self.selected_cell is not None
        for action in CELL_MENU_ACTIONS:
            self.set_menu_command_state(action, has_cell)

    # {
    #   責務: [set_menu_command_state: 動作名で指定したメニュー項目の有効状態を設定する]
    #   処理: [
    #     1: 動作名から登録済みのメニューと項目位置を引く
    #     2: 未登録なら何もせず、登録済みなら有効または無効にする
    #   ]
    #   引数: [action: メニュー定義の動作名, enabled: 実行可能なら真]
    #   戻り値: [なし。項目の状態を更新する]
    # }
    def set_menu_command_state(self, action, enabled):
        entry = self.menu_command_entries.get(action)
        if entry is not None:
            menu, index = entry
            menu.entryconfigure(index, state="normal" if enabled else "disabled")

    # {
    #   責務: [populate_layer_menu: 現在のレイヤー一覧を選択メニューへ反映する]
    #   処理: [
    #     1: 古い項目を消して各レイヤーのラジオ項目を追加する
    #     2: 選択時のレイヤー切り替え処理を登録する
    #     3: 選択値をバックエンドのアクティブレイヤーに同期する
    #   ]
    #   引数: [menu: レイヤー項目を表示するTkメニュー]
    #   戻り値: [なし。メニュー内容と選択値を更新する]
    # }
    def populate_layer_menu(self, menu):
        menu.delete(0, tk.END)
        for name in self.backend.layers:
            menu.add_radiobutton(
                label=name,
                variable=self.layer_menu_selection,
                value=name,
                command=lambda selected=name: self.select_layer_from_menu(selected),
            )
        self.layer_menu_selection.set(self.backend.active_layer)

    # {
    #   責務: [select_layer_from_menu: メニューで指定したレイヤーを選択する]
    #   処理: [
    #     1: 存在しないレイヤー名を無視する
    #     2: 共有Command APIで選択し、一覧・合成画像・グリッドを更新する
    #   ]
    #   引数: [name: 選択するレイヤー名]
    #   戻り値: [なし。選択と画面表示を更新する]
    # }
    def select_layer_from_menu(self, name):
        if name not in self.backend.layers:
            return
        # 選択の変更は履歴に積まないが、作品の状態（選択中の層）が変わるため版番号を新しくする。
        if self.backend.active_layer != name:
            self._mark_changed()
        self.commands.select_layer(name)
        self.refresh_layer_list()
        self.refresh_composite()
        self.create_grid()
        self.update_canvas()

    # {
    #   責務: [populate_palette_menu: 色パレットを数字キー付きメニューに展開する]
    #   処理: [各色の番号と16進色を表示し、選択時にその色へ切り替える]
    #   引数: [menu: パレット項目を表示するTkメニュー]
    #   戻り値: [なし。メニュー内容を更新する]
    # }
    def populate_palette_menu(self, menu):
        menu.delete(0, tk.END)
        for index, color in enumerate(self.palette_colors, start=1):
            label = f"Color {index} (#{self.rgb_to_hex(color)[1:]})"
            self.add_access_key(
                menu,
                label,
                str(index),
                command=lambda selected=color: self.set_palette_color(selected),
            )

    # {
    #   責務: [build_sidebar: 描画・色・レイヤー・表示・ファイル操作欄を作る]
    #   処理: [
    #     1: スクロール可能なサイドバーとフォーカス対象一覧を用意する
    #     2: ツール・パレット・レイヤー・解像度・ファイル操作UIを配置する
    #     3: UI状態を作品モデルに同期する
    #   ]
    #   引数: []
    #   戻り値: [なし。サイドバー部品をselfへ登録する]
    # }
    def build_sidebar(self):
        # 解像度や細部の操作欄がファイル操作を隠さないようスクロール可能にする。
        self.sidebar_focus_targets = []
        frame = tk.Frame(self.master, bg="#0b0f14")
        frame.grid(row=0, column=1, padx=10, pady=10, sticky="ns")
        viewport = tk.Canvas(frame, bg="#0b0f14", width=240, height=640, highlightthickness=0)
        self.sidebar_viewport = viewport
        scrollbar = tk.Scrollbar(frame, orient="vertical", command=viewport.yview)
        viewport.configure(yscrollcommand=scrollbar.set)
        viewport.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        sidebar = tk.Frame(viewport, bg="#0b0f14")
        self.sidebar_frame = sidebar
        window = viewport.create_window((0, 0), window=sidebar, anchor="nw", width=240)
        sidebar.bind(
            "<Configure>", lambda event: viewport.configure(scrollregion=viewport.bbox("all"))
        )
        viewport.bind(
            "<Configure>", lambda event: viewport.itemconfigure(window, width=event.width)
        )
        tool_group = self.create_toolbar_group(sidebar, "描画ツール", "tools")
        tool_grid = tk.Frame(tool_group, bg="#101820")
        tool_grid.pack(fill="x", padx=6, pady=(0, 6))
        self.tool_buttons = {}
        tools = [
            ("brush", "ブラシ", "brush_button"),
            ("fill", "塗りつぶし", "fill_button"),
            ("eraser", "消しゴム", "eraser_button"),
            ("picker", "スポイト", "eyedropper_button"),
        ]
        for index, (name, title, attr) in enumerate(tools):
            button = self.make_toolbar_button(
                tool_grid, title, lambda name=name: self.set_tool(name), False
            )
            button.grid(row=index // 2, column=index % 2, padx=2, pady=2, sticky="ew")
            tool_grid.grid_columnconfigure(index % 2, weight=1)
            self.tool_buttons[name] = button
            setattr(self, attr, button)
        self.tool_status_label = tk.Label(tool_group, bg="#101820", fg="#a9c7df", anchor="w")
        self.tool_status_label.pack(fill="x", padx=8, pady=(2, 6))
        color_group = self.create_toolbar_group(sidebar, "色", "color")
        self.color_button = self.make_toolbar_button(color_group, "色を選ぶ", self.choose_color)
        self.palette_frame = tk.Frame(color_group, bg="#101820")
        self.palette_frame.pack(padx=6, pady=(0, 6))
        self.palette_buttons = []
        self.build_palette_buttons()
        self.palette_name_label = tk.Label(color_group, bg="#101820", fg="#a9c7df", anchor="w")
        self.palette_name_label.pack(fill="x", padx=8, pady=(0, 2))
        palette_actions = tk.Frame(color_group, bg="#101820")
        palette_actions.pack(fill="x", padx=6, pady=(0, 6))
        self.palette_save_button = self.make_toolbar_button(
            palette_actions, "保存", self.save_palette_action, False
        )
        self.palette_load_button = self.make_toolbar_button(
            palette_actions, "読込", self.load_palette_menu, False
        )
        self.palette_delete_button = self.make_toolbar_button(
            palette_actions, "削除", self.delete_palette_menu, False
        )
        for column, button in enumerate(
            (self.palette_save_button, self.palette_load_button, self.palette_delete_button)
        ):
            button.grid(row=0, column=column, padx=2, pady=2, sticky="ew")
            palette_actions.grid_columnconfigure(column, weight=1)
        self.refresh_palette_label()
        layer_group = self.create_toolbar_group(sidebar, "レイヤー", "layer")
        self.layer_list = tk.Listbox(
            layer_group,
            height=4,
            width=20,
            bg="#111820",
            fg="#f0f3f6",
            selectbackground="#3f6685",
            highlightthickness=0,
            exportselection=False,
        )
        self.register_sidebar_focus_target(self.layer_list)
        self.layer_list.pack(fill="x", padx=6, pady=(0, 4))
        self.layer_list.bind("<<ListboxSelect>>", self.select_layer)
        self.add_layer_button = self.make_toolbar_button(layer_group, "追加", self.add_layer)
        self.remove_layer_button = self.make_toolbar_button(layer_group, "削除", self.remove_layer)
        self.move_layer_up_button = self.make_toolbar_button(
            layer_group, "上へ", lambda: self.move_layer("up")
        )
        self.move_layer_down_button = self.make_toolbar_button(
            layer_group, "下へ", lambda: self.move_layer("down")
        )
        self.layer_visibility_button = self.make_toolbar_button(
            layer_group, "表示切替", self.toggle_layer_visibility
        )
        self.rename_layer_button = self.make_toolbar_button(
            layer_group, "名称変更", self.rename_layer
        )
        view_group = self.create_toolbar_group(sidebar, "表示", "view")
        self.resolution_label = tk.Label(view_group, bg="#101820", fg="#a9c7df", anchor="w")
        self.resolution_label.pack(fill="x", padx=8)
        # 画素数の増減は細部欄を開かずに使えるよう、常に見える表示欄へ置く。
        self.size_button = self.make_toolbar_button(
            view_group, "論理解像度を変更", self.change_size
        )
        self.upscale_button = self.make_toolbar_button(
            view_group, "解像度アップ", self.upscale_resolution
        )
        self.halve_button = self.make_toolbar_button(
            view_group, "解像度を半分に", self.halve_resolution
        )
        self.halve_note_label = tk.Label(
            view_group,
            text="縦横を2で割り切り捨て（最小1）。奇数の辺は1画素ずれます",
            bg="#101820",
            fg="#a9c7df",
            anchor="w",
            justify="left",
            wraplength=220,
        )
        self.halve_note_label.pack(fill="x", padx=8, pady=(0, 2))
        self.zoom_out_button = self.make_toolbar_button(view_group, "ズーム−", self.zoom_out)
        self.zoom_in_button = self.make_toolbar_button(view_group, "ズーム＋", self.zoom_in)
        self.build_detail_panel(sidebar)
        file_group = self.create_toolbar_group(sidebar, "ファイル・編集", "file")
        buttons = [
            ("undo_button", "元に戻す", self.undo),
            ("redo_button", "やり直す", self.redo),
            ("import_button", "画像を読み込む", self.import_image),
            ("save_button", "PNG保存", self.save_image),
            ("new_project_button", "新規作品", self.new_project),
            ("save_project_button", "プロジェクト保存", self.save_project),
            ("save_project_as_button", "名前を付けて保存", self.save_project_as),
            ("load_project_button", "プロジェクト読込", self.load_project),
            ("reset_button", "作品をリセット", self.reset_canvas),
            ("canvas_limit_button", "作品の上限", self.open_canvas_limit_dialog),
        ]
        for attr, title, command in buttons:
            setattr(self, attr, self.make_toolbar_button(file_group, title, command))
        self.refresh_tool_state()
        self.refresh_group_summaries()

    # {
    #   責務: [build_detail_panel: 細部・解像度の展開式まとまりを作る]
    #   処理: [
    #     1: 常に見える見出し行(開閉ボタンと現在の保持/破棄・解像度の要約)を作る
    #     2: セル分割・折りたたみ・細部破棄・保持/破棄方針・表示サイズ変更を本体欄へ置く（画素数の増減は表示欄へ置く）
    #     3: 既定は閉じた状態にして要約を更新する
    #   ]
    #   引数: [sidebar: 区画を置くサイドバー]
    #   戻り値: [なし。detail_toggle_button・detail_summary_label・detail_bodyなどをselfへ登録する]
    # }
    def build_detail_panel(self, sidebar):
        body = self.create_toolbar_group(sidebar, "細部・解像度", "detail")
        group = self.sidebar_groups["detail"]
        # 既存の参照名（見出しの開閉ボタン・要約・本体欄）を共通部品の各部へ向ける。
        self.detail_toggle_button = group["header"]
        self.detail_summary_label = group["summary"]
        self.detail_body = body
        start = len(self.sidebar_focus_targets)
        self.split_button = self.make_toolbar_button(
            body, "選択セルを4分割", self.split_selected_cell
        )
        self.collapse_button = self.make_toolbar_button(
            body, "選択セルを折りたたむ", self.collapse_selected_cell
        )
        self.discard_button = self.make_toolbar_button(
            body, "選択セルの細部を破棄", self.discard_selected_detail
        )
        for value, title in (("preserve", "細部を保持（既定）"), ("discard", "細部を破棄して編集")):
            button = tk.Radiobutton(
                body,
                text=title,
                variable=self.detail_policy,
                value=value,
                bg="#101820",
                fg="#f0f3f6",
                selectcolor="#17212b",
                anchor="w",
            )
            self.register_sidebar_focus_target(button)
            button.pack(fill="x")
        self.canvas_size_button = self.make_toolbar_button(
            body, "表示サイズを変更", self.change_canvas_size
        )
        # 閉じている間はTab/F6の移動先から外すため、本体欄の部品を記録する。
        self.detail_panel_widgets = list(self.sidebar_focus_targets[start:])
        self.detail_policy.trace_add("write", lambda *_args: self.refresh_detail_summary())
        self.refresh_detail_summary()

    # {
    #   責務: [toggle_detail_panel: 細部・解像度欄を開閉する]
    #   処理: [共通の開閉切替（toggle_group）へ委ねる。保存も共通の処理に任せる]
    #   引数: []
    #   戻り値: [なし。表示状態と保存済みの開閉だけを変え、作品・履歴は変えない]
    # }
    def toggle_detail_panel(self):
        self.toggle_group("detail")

    # {
    #   責務: [set_detail_panel_open: 細部・解像度欄の開閉を設定する]
    #   処理: [共通の開閉設定（set_group_open）へ委ねる。保存はしない]
    #   引数: [opened: 開く場合True]
    #   戻り値: [なし。表示状態だけを変える]
    # }
    def set_detail_panel_open(self, opened):
        self.set_group_open("detail", opened)

    # {
    #   責務: [sidebar_group_registry: 右側のグループの部品と開閉状態の登録簿を返す]
    #   処理: [未作成ならサイドバーのグループ登録簿を空で作って返す]
    #   引数: []
    #   戻り値: [グループIDから部品の辞書（title・group・header・summary・body・open）への辞書]
    # }
    def sidebar_group_registry(self):
        if not hasattr(self, "sidebar_groups"):
            self.sidebar_groups = {}
        return self.sidebar_groups

    # {
    #   責務: [group_header_text: 見出しの開閉記号と名前を作る]
    #   処理: [開いていれば▼、閉じていれば▶を名前の前に付ける]
    #   引数: [title: グループの表示名, opened: 開いているならTrue]
    #   戻り値: [見出しの文字列]
    # }
    @staticmethod
    def group_header_text(title, opened):
        return f"{'▼' if opened else '▶'} {title}"

    # {
    #   責務: [set_group_open: 右側のグループの中身を開閉し、見出しの記号を合わせる]
    #   処理: [
    #     1: 中身の枠をpack（開く）またはpack_forget（閉じる）で入れ替える。窓の大きさは変えない
    #     2: 見出しの▶・▼と、そのグループの要約を更新する
    #     3: 細部・解像度なら既存の開閉の状態も合わせる
    #   ]
    #   引数: [group_id: グループの固定ID, opened: 開く場合True]
    #   戻り値: [なし。表示状態だけを変える（保存はtoggle_groupが行う）]
    # }
    def set_group_open(self, group_id, opened):
        group = self.sidebar_group_registry().get(group_id)
        if group is None:
            return
        group["open"] = bool(opened)
        if group["open"]:
            group["body"].pack(fill="x", padx=4, pady=(0, 2))
        else:
            group["body"].pack_forget()
        group["header"].configure(text=self.group_header_text(group["title"], group["open"]))
        if group_id == "detail":
            self.detail_panel_open = group["open"]
        self.refresh_group_summary(group_id)

    # {
    #   責務: [toggle_group: 右側のグループを開閉し、利用者の設定ファイルへ保存する]
    #   処理: [
    #     1: 現在の開閉を反転して表示へ反映する
    #     2: 全グループの開閉を画面設定ファイルへ保存する
    #     3: 保存に失敗したら、表示の変更はそのままで、既存と同じ失敗のダイアログを出す
    #   ]
    #   引数: [group_id: グループの固定ID]
    #   戻り値: [なし。作品・履歴・保存内容は変えない（画面設定ファイルだけを書く）]
    #   エラー: [保存できない時はダイアログで知らせ、例外は外へ出さない]
    # }
    def toggle_group(self, group_id):
        group = self.sidebar_group_registry().get(group_id)
        if group is None:
            return
        self.set_group_open(group_id, not group["open"])
        self.save_group_states()

    # {
    #   責務: [save_group_states: 全グループの開閉を画面設定ファイルへ保存する]
    #   処理: [登録済みグループの開閉を集め、ui_prefsで検証と原子的な書き込みをする]
    #   引数: []
    #   戻り値: [なし。失敗時はダイアログを出し、既存の設定ファイルは変えない]
    # }
    def save_group_states(self):
        states = {
            group_id: group["open"] for group_id, group in self.sidebar_group_registry().items()
        }
        try:
            ui_prefs.save_ui_prefs(states)
        except UiPrefsError as error:
            self.run_dialog(messagebox.showerror, "表示の設定を保存できません", error.message)

    # {
    #   責務: [group_summary_text: 閉じていても分かる要約を既存の表示欄の文言から作る]
    #   処理: [グループごとに、既に画面へ出している文言（描画ツール・色・レイヤー・表示・細部）を読む。新しい値は作らない]
    #   引数: [group_id: グループの固定ID]
    #   戻り値: [要約の1行。部品がまだ無ければ空文字]
    # }
    def group_summary_text(self, group_id):
        if group_id == "tools":
            return self.label_text("tool_status_label")
        if group_id == "color":
            return self.label_text("palette_name_label")
        if group_id == "layer":
            backend = getattr(self, "backend", None)
            return f"選択: {backend.active_layer}" if backend is not None else ""
        if group_id == "view":
            return self.label_text("resolution_label")
        if group_id == "detail":
            return self.label_text("detail_summary_label")
        return ""

    # {
    #   責務: [label_text: 名前で登録された表示欄の現在の文字を読む]
    #   処理: [属性が無ければ空文字、あれば文字の設定値を返す]
    #   引数: [attribute: 表示欄の属性名]
    #   戻り値: [表示欄の文字列]
    # }
    def label_text(self, attribute):
        label = getattr(self, attribute, None)
        if label is None:
            return ""
        return str(label.cget("text"))

    # {
    #   責務: [refresh_group_summary: 1つのグループの見出しの要約を更新する]
    #   処理: [要約の文言を作り、要約欄に設定する。要約欄が無ければ何もしない]
    #   引数: [group_id: グループの固定ID]
    #   戻り値: [なし。要約欄の文字だけを変える]
    # }
    def refresh_group_summary(self, group_id):
        group = self.sidebar_group_registry().get(group_id)
        if group is None:
            return
        group["summary"].configure(text=self.group_summary_text(group_id))

    # {
    #   責務: [refresh_group_summaries: 全グループの見出しの要約を更新する]
    #   処理: [登録済みの各グループについて refresh_group_summary を呼ぶ]
    #   引数: []
    #   戻り値: [なし。要約欄の文字だけを変える]
    # }
    def refresh_group_summaries(self):
        for group_id in list(self.sidebar_group_registry()):
            self.refresh_group_summary(group_id)

    # {
    #   責務: [refresh_detail_summary: 閉じていても分かる細部方針と解像度の要約を更新する]
    #   処理: [
    #     1: 保持/破棄の現在方針と論理解像度を1行にまとめる
    #     2: 破棄方針のときは注意を示す文言と色にする
    #   ]
    #   引数: []
    #   戻り値: [なし。要約ラベルがなければ何もしない]
    # }
    def refresh_detail_summary(self):
        label = getattr(self, "detail_summary_label", None)
        if label is None:
            return
        discarding = self.current_detail_policy() == "discard"
        policy = "細部を破棄（注意）" if discarding else "細部を保持"
        label.configure(
            text=f"{policy} / {self.num_pixels_x}×{self.num_pixels_y}",
            fg="#ffb86b" if discarding else "#a9c7df",
        )

    # {
    #   責務: [is_sidebar_target_available: サイドバー部品が今キーボード移動の対象になれるか判定する]
    #   処理: [閉じた細部・解像度欄の中の部品を除外する]
    #   引数: [widget: 判定する部品]
    #   戻り値: [移動先にできる場合True]
    # }
    def is_sidebar_target_available(self, widget):
        # 閉じたグループの中身（どの階層の親でも）は移動先から外す。
        current = widget
        while current is not None:
            for group in self.sidebar_group_registry().values():
                if current is group["body"] and not group["open"]:
                    return False
            current = getattr(current, "master", None)
        if getattr(self, "detail_panel_open", True):
            return True
        return widget not in getattr(self, "detail_panel_widgets", ())

    # {
    #   責務: [create_toolbar_group: 見出し付きの折りたたみ可能なツールバー区画を作成する]
    #   処理: [
    #     1: 枠と、▶・▼付きの見出しボタン、要約の1行、中身の枠を作る
    #     2: 保存済みの開閉（既定を含む）を反映し、登録簿に記録する
    #     3: 中身の枠へ部品を置けるよう返す
    #   ]
    #   引数: [parent: 区画の親ウィジェット, title: 区画見出し, group_id: グループの固定ID]
    #   戻り値: [中身を置く枠のウィジェット（閉じていてもこの枠の子は同じ）]
    # }
    def create_toolbar_group(self, parent, title, group_id):
        group = tk.Frame(parent, bg="#101820", bd=1, relief="solid", padx=2, pady=4)
        group.pack(fill="x", pady=(0, 8))
        header = self.make_toolbar_button(
            group, "", lambda gid=group_id: self.toggle_group(gid), use_pack=False
        )
        header.pack(fill="x", padx=4, pady=(2, 2))
        summary = tk.Label(group, bg="#101820", fg="#a9c7df", anchor="w")
        summary.pack(fill="x", padx=8, pady=(0, 2))
        body = tk.Frame(group, bg="#101820")
        self.sidebar_group_registry()[group_id] = {
            "title": title,
            "group": group,
            "header": header,
            "summary": summary,
            "body": body,
            "open": False,
        }
        groups_open = getattr(self, "group_open_states", ui_prefs.DEFAULT_GROUPS_OPEN)
        self.set_group_open(group_id, groups_open.get(group_id, False))
        return body

    # {
    #   責務: [make_toolbar_button: サイドバー用ボタンを作成して配置する]
    #   処理: [
    #     1: 配色と操作コマンドを指定したボタンを作成する
    #     2: キーボードフォーカス対象へ登録し、必要ならpack配置する
    #   ]
    #   引数: [parent: ボタンの親ウィジェット, text: 表示文字列, command: 実行コールバック, use_pack: pack配置するか]
    #   戻り値: [作成したボタンウィジェット]
    # }
    def make_toolbar_button(self, parent, text, command, use_pack=True):
        button = tk.Button(
            parent,
            text=text,
            command=command,
            bg="#17212b",
            fg="#f0f3f6",
            activebackground="#263747",
            activeforeground="#ffffff",
            relief="flat",
        )
        self.register_sidebar_focus_target(button)
        if use_pack:
            button.pack(fill="x", padx=6, pady=2)
        return button

    # {
    #   責務: [register_sidebar_focus_target: サイドバー部品をキーボード操作対象に登録する]
    #   処理: [
    #     1: Tab移動と視認できるフォーカス枠を設定する
    #     2: フォーカス時のスクロール処理を追加して対象一覧へ保存する
    #   ]
    #   引数: [widget: 登録するサイドバー部品]
    #   戻り値: [登録した同じウィジェット]
    # }
    def register_sidebar_focus_target(self, widget):
        widget.configure(
            takefocus=1,
            highlightthickness=2,
            highlightbackground="#253443",
            highlightcolor="#80d4ff",
        )
        widget.bind(
            "<FocusIn>",
            lambda _event, target=widget: self.on_sidebar_focus(target),
            add="+",
        )
        self.sidebar_focus_targets.append(widget)
        return widget

    # {
    #   責務: [bind_focus_region_navigation: キャンバスとサイドバー間のフォーカス移動を結ぶ]
    #   処理: [F6とShift+F6を順方向・逆方向の領域移動コールバックへ割り当てる]
    #   引数: []
    #   戻り値: [なし。メインウィンドウへイベントを登録する]
    # }
    def bind_focus_region_navigation(self):
        self.master.bind(
            "<F6>",
            lambda event: self.focus_adjacent_region(event, reverse=False),
            add="+",
        )
        self.master.bind(
            "<Shift-F6>",
            lambda event: self.focus_adjacent_region(event, reverse=True),
            add="+",
        )

    # {
    #   責務: [bind_global_shortcuts: Undo/Redoのグローバルショートカットを登録する]
    #   処理: [Ctrl+ZとCtrl+Yをフォーカス状態を考慮するハンドラーへ結び付ける]
    #   引数: []
    #   戻り値: [なし。メインウィンドウへイベントを登録する]
    # }
    def bind_global_shortcuts(self):
        self.master.bind("<Control-z>", self.handle_undo_shortcut, add="+")
        self.master.bind("<Control-y>", self.handle_redo_shortcut, add="+")

    # {
    #   責務: [register_alt_targets: 表にあるアクセスキーを、対応するサイドバー部品へ登録する]
    #   処理: [
    #     1: メニューバーのアクセスキーと表の規則（予約・重複）を検査する
    #     2: 表の属性名に対応する部品ごとに、印となるラベルを作る（まだ配置しない）
    #   ]
    #   引数: []
    #   戻り値: [なし。alt_hint_targetsに（属性名、キー、部品、ラベル）を保存する]
    #   エラー: [表の規則に違反する場合はValueError]
    # }
    def register_alt_targets(self):
        menu_keys = [access for _label, access, _entries in menu_spec()]
        validate_alt_key_table(ALT_KEY_TABLE, menu_keys)
        self.alt_hint_targets = []
        for name, key in ALT_KEY_TABLE:
            widget = getattr(self, name)
            # 印は部品の親に作り、place の in_ で部品の上へ重ねる（部品の配置は動かさない）。
            label = tk.Label(
                widget.master,
                text=key.upper(),
                underline=0,
                bg="#ffd166",
                fg="#0b0f14",
                bd=0,
                padx=2,
                pady=0,
            )
            self.alt_hint_targets.append((name, key.casefold(), widget, label))

    # {
    #   責務: [bind_alt_access_keys: Altの押下・解放とAlt＋文字の処理をルートへ登録する]
    #   処理: [
    #     1: 押したままの繰り返しを無視するための押下状態を初期化する
    #     2: 左右のAltの押下と解放をbind_allで見る
    #     3: Alt＋文字は既存の割当を残すよう追加で登録する
    #     4: 窓のフォーカスを失った時は印を消す
    #   ]
    #   引数: []
    #   戻り値: [なし。ルートウィンドウへイベントを登録する]
    # }
    def bind_alt_access_keys(self):
        self.alt_held = False
        self.master.bind_all("<KeyPress-Alt_L>", self.on_alt_press, add="+")
        self.master.bind_all("<KeyPress-Alt_R>", self.on_alt_press, add="+")
        self.master.bind_all("<KeyRelease-Alt_L>", self.on_alt_release, add="+")
        self.master.bind_all("<KeyRelease-Alt_R>", self.on_alt_release, add="+")
        self.master.bind_all("<Alt-KeyPress>", self.on_alt_letter, add="+")
        self.master.bind("<FocusOut>", self.cancel_alt_hints, add="+")

    # {
    #   責務: [on_alt_press: Altの押下で操作できる部品に印を出す]
    #   処理: [
    #     1: 押したままの繰り返しは既に押下中なので無視する
    #     2: 押下状態にして印を出す
    #   ]
    #   引数: [_event: Tkの押下イベント（使わない）]
    #   戻り値: [なし。印の表示を更新する]
    # }
    def on_alt_press(self, _event=None):
        if self.alt_held:
            return
        self.alt_held = True
        self.show_alt_hints()

    # {
    #   責務: [on_alt_release: Altを離したら印を消す]
    #   処理: [押下状態を解除し、すべての印を隠す]
    #   引数: [_event: Tkの解放イベント（使わない）]
    #   戻り値: [なし。印の表示を更新する]
    # }
    def on_alt_release(self, _event=None):
        self.alt_held = False
        self.hide_alt_hints()

    # {
    #   責務: [cancel_alt_hints: フォーカス喪失時にAltの押下状態と印を取り消す]
    #   処理: [押下状態を解除し、印を隠す（解放の通知が届かない場合に備える）]
    #   引数: [_event: Tkのフォーカスイベント（使わない）]
    #   戻り値: [なし。印の表示を更新する]
    # }
    def cancel_alt_hints(self, _event=None):
        self.alt_held = False
        self.hide_alt_hints()

    # {
    #   責務: [show_alt_hints: 操作できる部品の上にアクセスキーの印を重ねて表示する]
    #   処理: [
    #     1: 別の窓やメニューが操作を受けている時は出さない
    #     2: 表示中で操作できる部品だけ、右上に印を配置する
    #   ]
    #   引数: []
    #   戻り値: [なし。印のラベルを配置する]
    # }
    def show_alt_hints(self):
        if self.master.grab_current() is not None:
            return
        for _name, _key, widget, label in self.alt_hint_targets:
            if self.is_alt_target_operable(widget):
                label.place(in_=widget, relx=1.0, x=-2, y=2, anchor="ne")
                label.lift()

    # {
    #   責務: [hide_alt_hints: すべてのアクセスキーの印を隠す]
    #   処理: [存在する印のラベルを配置から外す]
    #   引数: []
    #   戻り値: [なし。印を画面から消す]
    # }
    def hide_alt_hints(self):
        for _name, _key, _widget, label in self.alt_hint_targets:
            if widget_exists(label):
                label.place_forget()

    # {
    #   責務: [is_alt_target_operable: 部品が印を出して実行できる状態かを判定する]
    #   処理: [
    #     1: 部品が存在し、画面に表示されていることを確かめる（閉じた欄の中は除く）
    #     2: 使用不可（disabled）でないことを確かめる
    #   ]
    #   引数: [widget: 判定するサイドバー部品]
    #   戻り値: [印を出して実行できれば真]
    # }
    @staticmethod
    def is_alt_target_operable(widget):
        if not widget_exists(widget) or not widget.winfo_ismapped():
            return False
        try:
            return str(widget.cget("state")) != "disabled"
        except tk.TclError:
            return True

    # {
    #   責務: [on_alt_letter: Alt＋文字で対応する部品を実行する]
    #   処理: [
    #     1: Altを押している間で、メニュー・ダイアログが操作中でなければ対象を探す
    #     2: 一致し操作できる部品を押下し、既定の処理を止める
    #     3: 一致しなければ既存の処理へ任せる
    #   ]
    #   引数: [event: 押された文字キーのTkイベント]
    #   戻り値: [処理した場合は"break"、それ以外はNone]
    # }
    def on_alt_letter(self, event):
        if not self.alt_held or self.master.grab_current() is not None:
            return None
        pressed = str(event.keysym).casefold()
        for _name, key, widget, _label in self.alt_hint_targets:
            if key == pressed and self.is_alt_target_operable(widget):
                widget.invoke()
                return "break"
        return None

    # {
    #   責務: [is_main_window_widget: ウィジェットが編集ウィンドウ配下か判定する]
    #   処理: [トップレベル取得を試み、破棄済み・非Tk対象の例外はFalseにする]
    #   引数: [widget: 所属を調べるウィジェットまたはNone]
    #   戻り値: [編集ウィンドウ配下ならTrue、それ以外はFalse]
    # }
    def is_main_window_widget(self, widget):
        if widget is None:
            return False
        try:
            return widget.winfo_toplevel() is self.master
        except (AttributeError, tk.TclError):
            return False

    # {
    #   責務: [is_text_input_widget: ウィジェットが文字入力部品か判定する]
    #   処理: [
    #     1: Noneやウィジェット情報取得エラーをFalseにする
    #     2: 入力欄として扱うTkクラス名の一覧と照合する
    #   ]
    #   引数: [widget: 種類を調べるウィジェットまたはNone]
    #   戻り値: [文字入力部品ならTrue、それ以外はFalse]
    # }
    @staticmethod
    def is_text_input_widget(widget):
        if widget is None:
            return False
        try:
            widget_class = widget.winfo_class().casefold()
        except (AttributeError, tk.TclError):
            return False
        return widget_class in {
            "entry",
            "text",
            "spinbox",
            "tentry",
            "tspinbox",
            "tcombobox",
        }

    # {
    #   責務: [handle_undo_shortcut: Ctrl+Zを安全なフォーカス領域で実行する]
    #   処理: [
    #     1: 入力欄や別ウィンドウのフォーカス中は何もしない
    #     2: 編集画面内ならUndoを実行してTkの既定処理を止める
    #   ]
    #   引数: [_event: Tkイベント。未指定でも呼び出せる]
    #   戻り値: [イベント抑止時は"break"、対象外ならNone]
    # }
    def handle_undo_shortcut(self, _event=None):
        focused = self.master.focus_get()
        if not self.is_main_window_widget(focused) or self.is_text_input_widget(focused):
            return None
        self.undo()
        return "break"

    # {
    #   責務: [handle_redo_shortcut: Ctrl+Yを安全なフォーカス領域で実行する]
    #   処理: [
    #     1: 入力欄や別ウィンドウのフォーカス中は何もしない
    #     2: 編集画面内ならRedoを実行してTkの既定処理を止める
    #   ]
    #   引数: [_event: Tkイベント。未指定でも呼び出せる]
    #   戻り値: [イベント抑止時は"break"、対象外ならNone]
    # }
    def handle_redo_shortcut(self, _event=None):
        focused = self.master.focus_get()
        if not self.is_main_window_widget(focused) or self.is_text_input_widget(focused):
            return None
        self.redo()
        return "break"

    # {
    #   責務: [is_sidebar_widget: ウィジェットがサイドバー配下か判定する]
    #   処理: [親ウィジェットをたどり、サイドバーフレームとの同一性を確認する]
    #   引数: [widget: 所属を調べるウィジェットまたはNone]
    #   戻り値: [サイドバー配下ならTrue、それ以外はFalse]
    # }
    def is_sidebar_widget(self, widget):
        while widget is not None:
            if widget is self.sidebar_frame:
                return True
            widget = getattr(widget, "master", None)
        return False

    # {
    #   責務: [focus_adjacent_region: キャンバスとサイドバーの間でフォーカスを移す]
    #   処理: [
    #     1: 編集ウィンドウ以外にフォーカスがあればイベントを処理しない
    #     2: 現在領域に応じてキャンバスまたはサイドバーへ移動する
    #   ]
    #   引数: [_event: Tkイベント, reverse: サイドバーを逆順に検索するか]
    #   戻り値: [移動を処理した場合は"break"、対象外ならNone]
    # }
    def focus_adjacent_region(self, _event=None, reverse=False):
        focused = self.master.focus_get()
        if not self.is_main_window_widget(focused):
            return None
        if self.is_sidebar_widget(focused):
            self.canvas.focus_set()
        else:
            self.focus_sidebar(reverse=reverse)
        return "break"

    # {
    #   責務: [focus_sidebar: 使用可能なサイドバー部品へフォーカスする]
    #   処理: [
    #     1: 指定方向でフォーカス対象を順に確認する
    #     2: 存在し無効化されていない最初の対象へフォーカスを設定する
    #   ]
    #   引数: [reverse: 逆順で対象を探すか]
    #   戻り値: [対象へ移動できた場合はTrue、候補がなければFalse]
    # }
    def focus_sidebar(self, reverse=False):
        targets = reversed(self.sidebar_focus_targets) if reverse else self.sidebar_focus_targets
        for widget in targets:
            if (
                self.is_sidebar_target_available(widget)
                and widget.winfo_exists()
                and widget.cget("state") != tk.DISABLED
            ):
                widget.focus_set()
                return True
        return False

    # {
    #   責務: [on_sidebar_focus: フォーカス対象を表示範囲へ収める処理を予約する]
    #   処理: [Tkのアイドル処理後に対象ウィジェットのスクロール調整を呼び出す]
    #   引数: [widget: フォーカスを受けたサイドバー部品]
    #   戻り値: [なし。Tkのアイドルコールバックを登録する]
    # }
    def on_sidebar_focus(self, widget):
        self.master.after_idle(lambda target=widget: self.scroll_sidebar_focus_into_view(target))

    # {
    #   責務: [scroll_sidebar_focus_into_view: フォーカス対象が見えるようサイドバーをスクロールする]
    #   処理: [
    #     1: 対象と表示領域の座標・高さを取得する
    #     2: 対象が表示外なら必要な位置へ移動する
    #     3: 遅延処理中に部品が破棄された場合は安全に終了する
    #   ]
    #   引数: [widget: 表示範囲へ収める対象部品]
    #   戻り値: [なし。必要な場合のみ表示領域を更新する]
    # }
    def scroll_sidebar_focus_into_view(self, widget):
        viewport = self.sidebar_viewport
        try:
            region = viewport.bbox("all")
            if region is None:
                return
            region_top, region_bottom = region[1], region[3]
            content_height = max(1, region_bottom - region_top)
            viewport_height = viewport.winfo_height()
            view_top = viewport.canvasy(0)
            view_bottom = viewport.canvasy(viewport_height)
            widget_y = widget.winfo_rooty() - viewport.winfo_rooty()
            widget_top = viewport.canvasy(widget_y)
            widget_bottom = widget_top + widget.winfo_height()
            if widget_top < view_top:
                target_top = widget_top
            elif widget_bottom > view_bottom:
                target_top = max(region_top, widget_bottom - viewport_height)
            else:
                return
            fraction = (target_top - region_top) / content_height
            viewport.yview_moveto(max(0.0, min(1.0, fraction)))
        except tk.TclError:
            # 遅延FocusInコールバックの実行前に対象部品が破棄される場合がある。
            return

    # {
    #   責務: [set_tool: 描画ツールを検証して選択する]
    #   処理: [許可されたツール名だけを受け入れ、選択状態を表示へ反映する]
    #   引数: [tool: brush・fill・eraser・pickerのいずれか]
    #   戻り値: [なし。無効な名前はValueErrorになる]
    # }
    def set_tool(self, tool):
        if tool not in {"brush", "fill", "eraser", "picker"}:
            raise ValueError(f"unknown tool: {tool}")
        self.tool = tool
        self.refresh_tool_state()

    # {
    #   責務: [activate_brush: ブラシツールを選択する]
    #   処理: [共通ツール切替処理へbrushを渡す]
    #   引数: []
    #   戻り値: [なし。ツール状態とボタン表示を更新する]
    # }
    def activate_brush(self):
        self.set_tool("brush")

    # {
    #   責務: [move_layer_up: 選択レイヤーを上へ移動する]
    #   処理: [共通レイヤー移動処理へup方向を渡す]
    #   引数: []
    #   戻り値: [なし。編集結果は共通編集処理で反映する]
    # }
    def move_layer_up(self):
        self.move_layer("up")

    # {
    #   責務: [move_layer_down: 選択レイヤーを下へ移動する]
    #   処理: [共通レイヤー移動処理へdown方向を渡す]
    #   引数: []
    #   戻り値: [なし。編集結果は共通編集処理で反映する]
    # }
    def move_layer_down(self):
        self.move_layer("down")

    # {
    #   責務: [refresh_tool_state: 選択ツールと状態表示を画面へ反映する]
    #   処理: [各ツールボタンの配色・押下状態と、現在ツール名を設定する]
    #   引数: []
    #   戻り値: [なし。存在するツールUIだけを更新する]
    # }
    def refresh_tool_state(self):
        names = {
            "brush": "ブラシ",
            "fill": "塗りつぶし",
            "eraser": "消しゴム",
            "picker": "スポイト",
        }
        for name, button in getattr(self, "tool_buttons", {}).items():
            selected = name == self.tool
            button.configure(
                bg="#3f6685" if selected else "#17212b", relief="sunken" if selected else "flat"
            )
        label = getattr(self, "tool_status_label", None)
        if label is not None:
            label.configure(text=f"現在: {names[self.tool]}")
        self.refresh_group_summaries()

    # {
    #   責務: [current_detail_policy: 現在選択されている細部処理方針を取得する]
    #   処理: [方針変数があれば値を読み、未初期化なら既定のpreserveを返す]
    #   引数: []
    #   戻り値: [preserveまたはdiscard]
    # }
    def current_detail_policy(self):
        variable = getattr(self, "detail_policy", None)
        return variable.get() if variable is not None else "preserve"

    # {
    #   責務: [commands: 現在の作品バックエンドを操作する共有APIを返す]
    #   処理: [現在のLayeredPixelCanvasを包むPixelCommandAPIを生成する]
    #   引数: []
    #   戻り値: [バックエンドを共有するPixelCommandAPI]
    # }
    @property
    def commands(self):
        return PixelCommandAPI(self.backend)

    # {
    #   責務: [pixel_budget: 現在の設定から合計画素数の上限（画素数）を求める]
    #   処理: [設定されたMiB値を画素数に換算する]
    #   引数: [self: 現在の画面の状態]
    #   戻り値: [合計画素数の上限（画素数）]
    # }
    def pixel_budget(self):
        mib = getattr(self, "max_memory_mib", canvas_limits.DEFAULT_MAX_MEMORY_MIB)
        return canvas_limits.max_pixels_for_mib(mib)

    # {
    #   責務: [apply_pixel_budget: 作品モデルへ現在の合計画素数の上限を設定する]
    #   処理: [作品の上限（max_pixels）に現在の設定の画素数を入れ、同じ作品を返す]
    #   引数: [
    #     self: 現在の画面の状態,
    #     backend: 上限を入れる作品モデル（LayeredPixelCanvas）
    #   ]
    #   戻り値: [上限を設定した同じ作品モデル]
    # }
    def apply_pixel_budget(self, backend):
        backend.max_pixels = self.pixel_budget()
        return backend

    # {
    #   責務: [apply_canvas_limit_text: 入力された上限（MiB）を検証して設定ファイルへ保存し、画面へ反映する]
    #   処理: [
    #     1: 入力を128〜16384の整数として検証する（範囲外・数字以外は理由の文を返す）
    #     2: canvas_limits.json へ保存する（壊れたファイルは上書きせず、理由の文を返す）
    #     3: 成功したら現在の上限を更新し、開いている作品にも反映する（下げても作品は閉じない）
    #   ]
    #   引数: [text: 入力欄の文字の列]
    #   戻り値: [成功時は空文字、失敗時は利用者に出す理由の文]
    # }
    def apply_canvas_limit_text(self, text):
        try:
            mib = canvas_limits.parse_mib_text(text)
            canvas_limits.save_canvas_limits(mib)
        except CanvasLimitsError as error:
            return error.message
        self.max_memory_mib = mib
        self.canvas_limit_error = ""
        self.apply_pixel_budget(self.backend)
        return ""

    # {
    #   責務: [open_canvas_limit_dialog: 作品の合計画素数の上限（MiB）を変える小さな設定画面を開く]
    #   処理: [
    #     1: 現在の値と範囲を示す入力欄を作る（起動時に読めなかった理由があれば赤く示す）
    #     2: 保存は apply_canvas_limit_text で検証し、失敗したら理由を画面に出して閉じない
    #     3: キャンセルで何も変えずに閉じる
    #   ]
    #   引数: [self: 現在の画面の状態]
    #   戻り値: [なし。確定時だけ設定ファイルと上限を変える]
    # }
    def open_canvas_limit_dialog(self):
        master = getattr(self, "master", None)
        if master is None:
            return
        window = tk.Toplevel(master)
        window.title("作品の上限（合計画素数）")
        window.transient(master)
        tk.Label(
            window,
            text=(
                f"保持している全レイヤーの合計の上限（MiB）。"
                f"{canvas_limits.MIN_MAX_MEMORY_MIB}〜{canvas_limits.MAX_MAX_MEMORY_MIB}の整数で入力します"
                f"（既定 {canvas_limits.DEFAULT_MAX_MEMORY_MIB}）。"
            ),
            anchor="w",
            justify="left",
            wraplength=360,
        ).pack(fill="x", padx=12, pady=(12, 4))
        variable = tk.StringVar(master=window, value=str(self.max_memory_mib))
        entry = tk.Entry(window, textvariable=variable, width=12)
        entry.pack(padx=12, pady=4)
        message = tk.Label(
            window,
            text=getattr(self, "canvas_limit_error", ""),
            fg="#b00020",
            anchor="w",
            justify="left",
            wraplength=360,
        )
        message.pack(fill="x", padx=12, pady=4)
        buttons = tk.Frame(window)
        buttons.pack(fill="x", padx=12, pady=(4, 12))

        # 保存は検証を通ったときだけ閉じる。失敗した理由は同じ画面に出す。
        # {
        #   責務: [save: 入力欄の値を検証して保存し、成功したら設定画面を閉じる]
        #   処理: [apply_canvas_limit_textへ入力を渡し、理由があれば表示だけ更新して閉じない]
        #   引数: [event: Enterキーのイベント（ボタンからの呼び出しではNone）]
        #   戻り値: [なし]
        # }
        def save(event=None):
            reason = self.apply_canvas_limit_text(variable.get())
            if reason:
                message.config(text=reason)
                return
            window.destroy()

        tk.Button(buttons, text="保存", command=save).pack(side="right")
        tk.Button(buttons, text="キャンセル", command=window.destroy).pack(
            side="right", padx=(0, 8)
        )
        entry.bind("<Return>", save)
        entry.focus_set()

    # {
    #   責務: [run_dialog: ダイアログを親付きで開き、閉じた後にフォーカスを元へ戻す]
    #   処理: [
    #     1: 開く前のフォーカス要素を保存し、parentを必ず指定する
    #     2: ダイアログを実行する
    #     3: 終了後、保存した要素が使えなければキャンバスへフォーカスを戻す
    #   ]
    #   引数: [dialog: ダイアログを開く関数, args: 位置引数, kwargs: キー引数]
    #   戻り値: [ダイアログの戻り値]
    # }
    def run_dialog(self, dialog, *args, **kwargs):
        self.cancel_stroke()
        master = getattr(self, "master", None)
        if master is None:
            return dialog(*args, **kwargs)
        try:
            saved = master.focus_get()
        except (KeyError, tk.TclError):
            saved = None
        kwargs.setdefault("parent", master)
        try:
            return dialog(*args, **kwargs)
        finally:
            self.restore_focus(saved)

    # {
    #   責務: [restore_focus: 保存した要素、なければキャンバスへフォーカスを戻す]
    #   処理: [
    #     1: 保存した要素とキャンバスのうち使用可能な方を決める
    #     2: 決まった要素へフォーカスを設定し、失敗してもダイアログの結果を妨げない
    #   ]
    #   引数: [saved: ダイアログを開く前のフォーカス要素]
    #   戻り値: [なし。フォーカスを設定する]
    # }
    def restore_focus(self, saved):
        canvas = getattr(self, "canvas", None)
        target = choose_restore_target(saved, (), canvas, widget_exists)
        if target is not None:
            try:
                target.focus_set()
            except tk.TclError:
                pass

    # {
    #   責務: [report_error: 操作失敗を利用者へ通知する]
    #   処理: [メインウィンドウが初期化済みの場合にエラーダイアログを表示する]
    #   引数: [error: 表示する例外またはエラー内容]
    #   戻り値: [なし。ウィンドウ未初期化時は何もしない]
    # }
    def report_error(self, error):
        if hasattr(self, "master"):
            self.run_dialog(messagebox.showerror, "操作できません", str(error), parent=self.master)

    # {
    #   責務: [refresh_composite: レイヤー合成結果から表示用画像を作り直す]
    #   処理: [バックエンドの合成画像を表示キャンバス寸法へ最近傍拡大する]
    #   引数: []
    #   戻り値: [なし。self.imageを更新する]
    # }
    def refresh_composite(self):
        self.image = self.backend.composite().resize(
            (self.canvas_width, self.canvas_height), Image.Resampling.NEAREST
        )

    # {
    #   責務: [refresh_layer_list: レイヤー一覧と選択状態を画面へ反映する]
    #   処理: [
    #     1: 一覧ウィジェット未作成なら終了する
    #     2: 表示状態付きの名前一覧を作り、アクティブレイヤーを選択する
    #   ]
    #   引数: []
    #   戻り値: [なし。リストと内部表示名一覧を更新する]
    # }
    def refresh_layer_list(self):
        if not hasattr(self, "layer_list"):
            return
        self.layer_list.delete(0, tk.END)
        names = list(self.backend.layers)
        self._layer_names = names
        for name in names:
            marker = "表示" if self.backend.layer_visibility.get(name, True) else "非表示"
            self.layer_list.insert(tk.END, f"[{marker}] {name}")
        if self.backend.active_layer in names:
            self.layer_list.selection_set(names.index(self.backend.active_layer))
        self.refresh_group_summaries()

    # {
    #   責務: [_finish_edit: 成功した編集をUndo履歴へ確定し、画面を同期する]
    #   処理: [
    #     1: 編集前の参照を取り消し履歴へ確定する（件数と合計の上限を守る）
    #     2: 論理解像度、レイヤー一覧、表示キャンバスを再同期する
    #   ]
    #   引数: [before: 編集前の作品スナップショット（make_snapshotの結果）]
    #   戻り値: [なし。履歴と画面状態を更新する]
    # }
    def _finish_edit(self, before):
        self._commit_history(before)
        self.num_pixels_x, self.num_pixels_y = self.backend.resolution
        self.refresh_layer_list()
        self.update_canvas_size()
        self.refresh_title()

    # {
    #   責務: [perform_edit: 編集コマンドを実行し成功時だけ履歴へ記録する]
    #   処理: [
    #     1: 実行前スナップショットを取得する
    #     2: 編集エラーを通知して失敗として返す
    #     3: 状態が変わった場合に編集を確定する
    #   ]
    #   引数: [command: 呼び出す編集操作, args: 操作の位置引数, kwargs: 操作の名前付き引数]
    #   戻り値: [作品が変化した場合はTrue、それ以外はFalse]
    # }
    def perform_edit(self, command, *args, **kwargs):
        if getattr(self, "transaction_before", None) is not None:
            try:
                changed = command(*args, **kwargs)
            except (ValueError, IndexError, KeyError, OSError) as error:
                self.report_error(error)
                return False
            if changed:
                self.transaction_changed = True
                self.refresh_composite()
                self.update_canvas()
            return bool(changed)
        before = self.make_snapshot()
        try:
            changed = command(*args, **kwargs)
        except (ValueError, IndexError, KeyError, OSError) as error:
            self.report_error(error)
            return False
        if changed:
            self._finish_edit(before)
        return bool(changed)

    # {
    #   責務: [add_layer: 利用者が指定した名前でレイヤーを追加する]
    #   処理: [
    #     1: レイヤー名入力を求め、キャンセルや空欄なら終了する
    #     2: 共有APIで追加し、入力不正を通知する
    #     3: 追加できた場合にUndo可能な編集として確定する
    #   ]
    #   引数: []
    #   戻り値: [なし。成功時は作品・履歴・表示を更新する]
    # }
    def add_layer(self):
        name = self.run_dialog(simpledialog.askstring, "レイヤー追加", "レイヤー名")
        if not name:
            return
        before = self.make_snapshot()
        try:
            changed = self.commands.add_layer(name)
        except ValueError as error:
            self.report_error(error)
            return
        if changed:
            self._finish_edit(before)

    # {
    #   責務: [remove_layer: アクティブレイヤーを削除する]
    #   処理: [スナップショットを保持して削除し、失敗を通知、成功時は編集を確定する]
    #   引数: []
    #   戻り値: [なし。削除可能な場合に作品と画面を更新する]
    # }
    def remove_layer(self):
        before = self.make_snapshot()
        try:
            changed = self.commands.remove_layer()
        except (KeyError, ValueError) as error:
            self.report_error(error)
            return
        if changed:
            self._finish_edit(before)

    # {
    #   責務: [rename_layer: アクティブレイヤーの名称を変更する]
    #   処理: [現在名を初期値として入力を求め、キャンセル以外を共通編集処理へ渡す]
    #   引数: []
    #   戻り値: [なし。成功時はUndo可能な編集として反映する]
    # }
    def rename_layer(self):
        current = self.backend.active_layer
        new_name = self.run_dialog(
            simpledialog.askstring,
            "レイヤー名称変更",
            "新しいレイヤー名",
            initialvalue=current,
            parent=self.master,
        )
        if new_name is not None:
            self.perform_edit(self.commands.rename_layer, new_name)

    # {
    #   責務: [move_layer: アクティブレイヤーを指定方向へ移動する]
    #   処理: [共有Command APIのレイヤー移動を共通編集処理経由で実行する]
    #   引数: [direction: upまたはdownの移動方向]
    #   戻り値: [なし。成功時は履歴と表示を更新する]
    # }
    def move_layer(self, direction):
        self.perform_edit(self.commands.move_layer, direction)

    # {
    #   責務: [toggle_layer_visibility: アクティブレイヤーの表示状態を切り替える]
    #   処理: [現在値を反転して共通編集処理から可視状態変更を実行する]
    #   引数: []
    #   戻り値: [なし。成功時は履歴と合成表示を更新する]
    # }
    def toggle_layer_visibility(self):
        current = self.backend.is_layer_visible()
        self.perform_edit(self.commands.set_layer_visibility, not current)

    # {
    #   責務: [select_layer: リスト選択をバックエンドのアクティブレイヤーへ反映する]
    #   処理: [選択行があれば名前を共有APIへ渡し、合成画像・グリッドを描き直す]
    #   引数: [_event: Tkの選択変更イベント。未指定でも呼び出せる]
    #   戻り値: [なし。選択がある場合に作品表示を更新する]
    # }
    def select_layer(self, _event=None):
        selection = self.layer_list.curselection()
        if selection:
            name = self._layer_names[selection[0]]
            # 選択の変更は履歴に積まないが、作品の状態（選択中の層）が変わるため版番号を新しくする。
            if self.backend.active_layer != name:
                self._mark_changed()
            self.commands.select_layer(name)
            self.refresh_composite()
            self.create_grid()
            self.update_canvas()

    # {
    #   責務: [image_origin: 表示領域内における画像の左上位置を求める]
    #   処理: [画像が収まる軸は中央寄せし、はみ出す軸は原点を0にする]
    #   引数: [viewport_width: 表示領域幅, viewport_height: 表示領域高さ, image_width: 画像幅, image_height: 画像高さ]
    #   戻り値: [画像左上のx・y座標]
    # }
    @staticmethod
    def image_origin(viewport_width, viewport_height, image_width, image_height):
        return (
            max(0, (viewport_width - image_width) // 2),
            max(0, (viewport_height - image_height) // 2),
        )

    # {
    #   責務: [viewport_size: キャンバスの実表示領域寸法を取得する]
    #   処理: [
    #     1: 表示寸法の代替値を現在の表示キャンバスと倍率から求める
    #     2: Tkの実寸を安全に取得し、未確定・不正値は代替値にする
    #   ]
    #   引数: []
    #   戻り値: [幅と高さの組。各値は1以上]
    # }
    def viewport_size(self):
        requested = (
            max(1, min(self.canvas_width, round(self.canvas_width * self.zoom_factor))),
            max(1, min(self.canvas_height, round(self.canvas_height * self.zoom_factor))),
        )
        measure = getattr(self.canvas, "winfo_width", None)
        try:
            width = int(measure()) if callable(measure) else 0
        except (TypeError, ValueError):
            width = 0
        measure = getattr(self.canvas, "winfo_height", None)
        try:
            height = int(measure()) if callable(measure) else 0
        except (TypeError, ValueError):
            height = 0
        return (
            width if width and width > 1 else requested[0],
            height if height and height > 1 else requested[1],
        )

    # {
    #   責務: [on_canvas_configure: キャンバス寸法変更後の表示領域を再計算する]
    #   処理: [画像が存在する場合にスクロール範囲を更新し、グリッドと画像を描き直す]
    #   引数: [_event: TkのConfigureイベント。未指定でも呼び出せる]
    #   戻り値: [なし。画像未生成時は何もしない]
    # }
    def on_canvas_configure(self, _event=None):
        if not hasattr(self, "image"):
            return
        viewport_width, viewport_height = self.viewport_size()
        content_width = max(1, round(self.canvas_width * self.zoom_factor))
        content_height = max(1, round(self.canvas_height * self.zoom_factor))
        self.canvas.configure(
            scrollregion=(
                0,
                0,
                max(viewport_width, content_width),
                max(viewport_height, content_height),
            )
        )
        self.create_grid()
        self.update_canvas()

    # {
    #   責務: [zoom_with_wheel: Ctrl+マウスホイールで表示倍率を変更する]
    #   処理: [ホイール方向に応じて拡大または縮小する]
    #   引数: [event: ホイール移動量を持つTkイベント]
    #   戻り値: [Tkの既定処理を抑止する"break"]
    # }
    def zoom_with_wheel(self, event):
        if event.delta > 0:
            self.zoom_in()
        elif event.delta < 0:
            self.zoom_out()
        return "break"

    # {
    #   責務: [update_canvas_size: 作品を維持したまま表示寸法と画像を更新する]
    #   処理: [
    #     1: 論理解像度と倍率から表示画素寸法を計算する
    #     2: キャンバス寸法・スクロール領域・解像度ラベルを更新する
    #     3: 合成画像・グリッド・描画画像を再生成する
    #   ]
    #   引数: []
    #   戻り値: [なし。作品データとUndo/Redo履歴は変更しない]
    # }
    def update_canvas_size(self):
        self.pixel_size = self.canvas_width / self.num_pixels_x
        self.pixel_size_y = self.canvas_height / self.num_pixels_y
        self.display_pixel_size = self.pixel_size * self.zoom_factor
        width = max(1, round(self.canvas_width * self.zoom_factor))
        height = max(1, round(self.canvas_height * self.zoom_factor))
        self.canvas.config(
            width=min(self.canvas_width, width), height=min(self.canvas_height, height)
        )
        viewport_width, viewport_height = self.viewport_size()
        self.canvas.configure(
            scrollregion=(0, 0, max(viewport_width, width), max(viewport_height, height))
        )
        label = getattr(self, "resolution_label", None)
        if label is not None:
            label.configure(
                text=f"解像度: {self.num_pixels_x} × {self.num_pixels_y}"
                f"　表示: {round(self.zoom_factor * 100)}%"
            )
        self.refresh_group_summaries()
        self.refresh_detail_summary()
        self.refresh_composite()
        self.create_grid()
        self.update_canvas()

    # {
    #   責務: [set_display_size: 表示領域の幅と高さを検証して変更する]
    #   処理: [正の整数だけを受け入れ、寸法を設定後に表示を更新する]
    #   引数: [width: 表示領域幅, height: 表示領域高さ]
    #   戻り値: [なし。不正値はValueErrorになる]
    # }
    def set_display_size(self, width, height):
        if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
            raise ValueError("display size must be positive integers")
        self.canvas_width, self.canvas_height = width, height
        self.update_canvas_size()

    # {
    #   責務: [reset_canvas_model: 空のレイヤー付き作品へ初期化する]
    #   処理: [
    #     1: 省略時は現在解像度を使い、指定値は正規化する
    #     2: 新しい作品を作り、選択セルとUndo/Redo履歴を消去する
    #     3: レイヤー一覧と表示を更新する
    #   ]
    #   引数: [size: 横幅または解像度指定, height: 任意の縦幅]
    #   戻り値: [なし。作品モデルを新規作成する]
    # }
    def reset_canvas_model(self, size=None, height=None):
        shape = self.backend.resolution if size is None else resolution(size, height)
        self.backend = self.apply_pixel_budget(PixelCommandAPI.new(*shape, layered=True).canvas)
        self.num_pixels_x, self.num_pixels_y = shape
        self.cancel_stroke()
        self.selected_cell = None
        self.history.clear()
        self.future.clear()
        # 履歴にない作品の差し替えなので、保存時点と違う版番号にする。
        self._mark_changed()
        self.refresh_layer_list()
        self.update_canvas_size()

    # {
    #   責務: [resize_logical_canvas: 作品の論理解像度を変更する]
    #   処理: [解像度を正規化し、指定方針で共通編集処理へ渡して必要ならセル選択を解除する]
    #   引数: [size: 横幅または解像度指定, height: 任意の縦幅, detail_policy: 細部の保持・破棄方針]
    #   戻り値: [解像度が変更された場合はTrue、それ以外はFalse]
    # }
    def resize_logical_canvas(self, size, height=None, detail_policy="preserve"):
        target = resolution(size, height)
        changed = self.perform_edit(
            self.commands.set_resolution, *target, detail_policy=detail_policy
        )
        if changed:
            self.selected_cell = None
        return changed

    # {
    #   責務: [create_grid: 表示倍率と論理解像度に合わせた格子線を描く]
    #   処理: [
    #     1: 既存グリッドを消して表示寸法と原点を求める
    #     2: 表示間隔が2画素以上の縦線・横線だけをキャンバスへ描く
    #   ]
    #   引数: []
    #   戻り値: [なし。キャンバス上のgrid項目を更新する]
    # }
    def create_grid(self):
        self.canvas.delete("grid")
        width = max(1, round(self.canvas_width * self.zoom_factor))
        height = max(1, round(self.canvas_height * self.zoom_factor))
        # 画面上で2表示画素未満になる格子線は省き、ポインター座標は正確な比率で換算する。
        viewport_width, viewport_height = self.viewport_size()
        origin_x, origin_y = self.image_origin(viewport_width, viewport_height, width, height)
        if width / self.num_pixels_x >= 2:
            for x in range(self.num_pixels_x + 1):
                px = origin_x + x * width / self.num_pixels_x
                self.canvas.create_line(
                    px,
                    origin_y,
                    px,
                    origin_y + height,
                    fill="#303945",
                    tags="grid",
                )
        if height / self.num_pixels_y >= 2:
            for y in range(self.num_pixels_y + 1):
                py = origin_y + y * height / self.num_pixels_y
                self.canvas.create_line(
                    origin_x,
                    py,
                    origin_x + width,
                    py,
                    fill="#303945",
                    tags="grid",
                )

    # {
    #   責務: [set_zoom: 表示倍率を許可範囲へ収めて設定する]
    #   処理: [倍率を0.5〜4.0に制限し、表示寸法と画像を更新する]
    #   引数: [factor: 設定する表示倍率]
    #   戻り値: [なし。self.zoom_factorとキャンバス表示を更新する]
    # }
    def set_zoom(self, factor):
        self.zoom_factor = max(0.5, min(4.0, float(factor)))
        self.update_canvas_size()

    # {
    #   責務: [zoom_in: 表示倍率を1.25倍にする]
    #   処理: [現在倍率を拡大率として共通倍率設定へ渡す]
    #   引数: []
    #   戻り値: [なし。上限を超える場合はset_zoomが制限する]
    # }
    def zoom_in(self):
        self.set_zoom(self.zoom_factor * 1.25)

    # {
    #   責務: [zoom_out: 表示倍率を1.25分の1にする]
    #   処理: [現在倍率を縮小率として共通倍率設定へ渡す]
    #   引数: []
    #   戻り値: [なし。下限を下回る場合はset_zoomが制限する]
    # }
    def zoom_out(self):
        self.set_zoom(self.zoom_factor / 1.25)

    # {
    #   責務: [choose_color: 任意の色のダイアログ（4方式の切替）から現在色を設定する]
    #   処理: [現在色を初期値にしてダイアログを開き、OKで選んだ色だけを現在色として保存する]
    #   引数: []
    #   戻り値: [なし。キャンセル時は現在色を維持する]
    # }
    def choose_color(self):
        initial = RgbColor(*self.current_color[:3])
        color = self.run_dialog(ask_color, initial)
        if color is not None:
            self.current_color = color.as_tuple()

    # {
    #   責務: [rgb_to_hex: RGB色をHTML形式の16進表記へ変換する]
    #   処理: [先頭3成分を2桁ずつの16進数として連結する]
    #   引数: [color: RGBまたはRGBA色]
    #   戻り値: [#rrggbb形式の文字列]
    # }
    def rgb_to_hex(self, color):
        return "#%02x%02x%02x" % tuple(color[:3])

    # {
    #   責務: [set_palette_color: パレット色を選んでブラシへ切り替える]
    #   処理: [現在色を指定値に設定し、ブラシツールを選択する]
    #   引数: [color: パレットから選ばれたRGB色]
    #   戻り値: [なし。色とツール状態を更新する]
    # }
    def set_palette_color(self, color):
        self.current_color = color
        self.set_tool("brush")

    # {
    #   責務: [build_palette_buttons: 現在のパレットの色を見本ボタンとして並べ直す]
    #   処理: [
    #     1: 既存の見本ボタンを消し、フォーカス対象からも外す
    #     2: 現在のパレットの色ごとにボタンを作り、押されたら色を選んでブラシへ切り替える
    #   ]
    #   引数: [self: 色欄を持つ編集部]
    #   戻り値: [なし。palette_buttonsを作り直す]
    # }
    def build_palette_buttons(self):
        old_buttons = self.palette_buttons
        for button in old_buttons:
            button.destroy()
        self.sidebar_focus_targets = [
            target for target in self.sidebar_focus_targets if target not in old_buttons
        ]
        self.palette_buttons = []
        for index, color in enumerate(self.palette_colors):
            button = tk.Button(
                self.palette_frame,
                width=2,
                height=1,
                bg=self.rgb_to_hex(color),
                relief="flat",
                command=lambda color=color: self.set_palette_color(color),
            )
            self.register_sidebar_focus_target(button)
            button.grid(row=index // 4, column=index % 4, padx=1, pady=1)
            self.palette_buttons.append(button)

    # {
    #   責務: [refresh_palette_label: 今使っているパレットの名前と起動時の読込問題を色欄に表示する]
    #   処理: [名前が無ければ標準と表示し、読めなかった理由があれば標準で動いていることを添える]
    #   引数: [self: 色欄を持つ編集部]
    #   戻り値: [なし。palette_name_labelの文字を更新する]
    # }
    def refresh_palette_label(self):
        text = f"パレット: {self.palette_name or '標準'}"
        if self.palette_file_error:
            text += "（保存済みを読めないため標準で動作中）"
        self.palette_name_label.configure(text=text)
        self.refresh_group_summaries()

    # {
    #   責務: [apply_palette: 指定したパレットを現在のパレットとして見本ボタンに反映する]
    #   処理: [名前と色を入れ替え、見本ボタンと表示を作り直す。描画色は変えない]
    #   引数: [name: パレット名（標準はNone）, colors: RGBの三つ組の並び]
    #   戻り値: [なし。パレットの状態と表示を更新する]
    # }
    def apply_palette(self, name, colors):
        self.palette_name = name
        self.palette_colors = list(colors)
        self.build_palette_buttons()
        self.refresh_palette_label()

    # {
    #   責務: [save_palette_action: 現在のパレットに名前を付けて保存する]
    #   処理: [
    #     1: 名前を入力させ、現在のパレットに現在の描画色を足した色の並びを作る（上限の64色まで）
    #     2: 保存し、同名があれば上書きするか確認する。失敗は理由を表示して何も変えない
    #     3: 保存できたら、そのパレットを現在のパレットにする
    #   ]
    #   引数: [self: 編集部]
    #   戻り値: [なし。キャンセル時は何もしない]
    # }
    def save_palette_action(self):
        entered = self.run_dialog(
            simpledialog.askstring, "パレットの保存", "パレット名（1〜40文字）"
        )
        if entered is None:
            return
        name = entered.strip()
        colors = list(self.palette_colors)
        current = tuple(self.current_color[:3])
        if current not in colors and len(colors) < palette_store.MAX_COLORS:
            colors.append(current)
        try:
            palette_store.save_palette(name, colors)
        except PaletteStoreError as error:
            if error.reason != "name_exists":
                self.run_dialog(messagebox.showerror, "パレットを保存できません", error.message)
                return
            overwrite = self.run_dialog(
                messagebox.askyesno,
                "上書きしますか",
                f"同じ名前のパレットがあります: {name}\n上書きしますか？",
                default=messagebox.NO,
            )
            if not overwrite:
                return
            try:
                palette_store.save_palette(name, colors, replace=True)
            except PaletteStoreError as again:
                self.run_dialog(messagebox.showerror, "パレットを保存できません", again.message)
                return
        self.apply_palette(name, colors)

    # {
    #   責務: [popup_under: 色欄のボタンの真下にメニューを開く]
    #   処理: [ボタンの画面上の位置を求めてメニューを表示し、終わったら握りを解く]
    #   引数: [menu: 表示するTkメニュー, widget: 基準にするボタン]
    #   戻り値: [なし]
    # }
    def popup_under(self, menu, widget):
        try:
            menu.tk_popup(widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height())
        finally:
            menu.grab_release()

    # {
    #   責務: [read_saved_palettes: 保存済みパレットを読み、読めなければ理由を表示して空の一覧にする]
    #   処理: [パレットファイルを読み、失敗時は理由を出して空の一覧を返す（ファイルは変えない）]
    #   引数: [self: 編集部]
    #   戻り値: [SavedPaletteの並び。読めない時は空]
    # }
    def read_saved_palettes(self):
        try:
            return palette_store.load_palettes()
        except PaletteStoreError as error:
            self.run_dialog(
                messagebox.showerror,
                "パレットを読めません",
                f"{error.message}\n保存済みのパレットは使えません。ファイルは変更していません。",
            )
            return []

    # {
    #   責務: [load_palette_menu: 保存済みパレットの一覧から選んで切り替える]
    #   処理: [標準へ戻す項目と保存済みの名前を並べたメニューを色欄の下に開く]
    #   引数: [self: 編集部]
    #   戻り値: [なし。選ばれたパレットを現在のパレットにする]
    # }
    def load_palette_menu(self):
        menu = tk.Menu(self.master, tearoff=0)
        menu.add_command(
            label="標準パレットへ戻す",
            command=lambda: self.apply_palette(None, DEFAULT_PALETTE_COLORS),
        )
        for palette in self.read_saved_palettes():
            menu.add_command(
                label=palette.name,
                command=lambda selected=palette: self.apply_palette(selected.name, selected.colors),
            )
        self.popup_under(menu, self.palette_load_button)

    # {
    #   責務: [delete_palette_menu: 保存済みパレットの一覧から消すものを選ぶ]
    #   処理: [保存済みが無ければ知らせ、あれば名前の一覧のメニューを色欄の下に開く]
    #   引数: [self: 編集部]
    #   戻り値: [なし。選ばれた名前の削除は確認のあとに行う]
    # }
    def delete_palette_menu(self):
        saved = self.read_saved_palettes()
        if not saved:
            self.run_dialog(messagebox.showinfo, "削除", "削除できる保存済みパレットがありません")
            return
        menu = tk.Menu(self.master, tearoff=0)
        for palette in saved:
            menu.add_command(
                label=palette.name,
                command=lambda name=palette.name: self.delete_palette_action(name),
            )
        self.popup_under(menu, self.palette_delete_button)

    # {
    #   責務: [delete_palette_action: 確認のあと保存済みパレットを1件消す]
    #   処理: [
    #     1: 削除してよいか確認する（取り消せないことを示す）
    #     2: 削除し、今使っていたパレットなら標準パレットへ戻す。失敗は理由を表示する
    #   ]
    #   引数: [name: 削除するパレットの名前]
    #   戻り値: [なし。キャンセル時は何も変えない]
    # }
    def delete_palette_action(self, name):
        confirmed = self.run_dialog(
            messagebox.askyesno,
            "パレットの削除",
            f"パレット「{name}」を削除しますか？\n（元に戻せません）",
            default=messagebox.NO,
        )
        if not confirmed:
            return
        try:
            palette_store.delete_palette(name)
        except PaletteStoreError as error:
            self.run_dialog(messagebox.showerror, "パレットを削除できません", error.message)
            return
        if self.palette_name == name:
            self.apply_palette(None, DEFAULT_PALETTE_COLORS)
        else:
            self.refresh_palette_label()

    # {
    #   責務: [activate_fill: 塗りつぶしツールを選択する]
    #   処理: [共通ツール切替処理へfillを渡す]
    #   引数: []
    #   戻り値: [なし。ツール状態とボタン表示を更新する]
    # }
    def activate_fill(self):
        self.set_tool("fill")

    # {
    #   責務: [hex_to_rgb: 16進色表記をRGB成分へ変換する]
    #   処理: [先頭の#を除き、2桁ずつ整数として読み取る]
    #   引数: [hex_color: rrggbbまたは#rrggbb形式の色]
    #   戻り値: [赤・緑・青の整数タプル]
    # }
    def hex_to_rgb(self, hex_color):
        hex_color = hex_color.lstrip("#")
        return tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4))

    # {
    #   責務: [begin_pan: キャンバスのパン操作開始位置を記録する]
    #   処理: [マウス位置をTkキャンバスのscan基準として記録する]
    #   引数: [event: パン開始位置を持つTkイベント]
    #   戻り値: [なし。キャンバスの走査基準を更新する]
    # }
    def begin_pan(self, event):
        self.canvas.scan_mark(event.x, event.y)

    # {
    #   責務: [pan_canvas: ドラッグ量に応じてキャンバスを移動する]
    #   処理: [Tkキャンバスのscan_dragtoへ現在ポインター位置を渡す]
    #   引数: [event: ドラッグ中のポインター位置を持つTkイベント]
    #   戻り値: [なし。キャンバスの表示位置を更新する]
    # }
    def pan_canvas(self, event):
        self.canvas.scan_dragto(event.x, event.y, gain=1)

    # {
    #   責務: [_child_coordinate: 分割セル内の子画素座標を求める]
    #   処理: [
    #     1: 指定親セルが分割済みか共有APIで確認する
    #     2: 表示位置と論理解像度から子座標を算出し0〜1へ制限する
    #   ]
    #   引数: [x: 親セルの横位置, y: 親セルの縦位置, image_x: 画像内の横座標, image_y: 画像内の縦座標]
    #   戻り値: [子画素のx・y座標。未分割ならNone]
    # }
    def _child_coordinate(self, x, y, image_x, image_y):
        if not self.commands.is_split(x, y):
            return None
        cx = int(2 * (image_x * self.num_pixels_x / self.canvas_width - x))
        cy = int(2 * (image_y * self.num_pixels_y / self.canvas_height - y))
        return min(1, max(0, cx)), min(1, max(0, cy))

    # {
    #   責務: [paint_pixel: ポインター位置に応じて選択・採色・編集を行う]
    #   処理: [
    #     1: 表示領域と倍率から画像内位置・論理セル・子画素を求める
    #     2: 画像外なら終了し、画像内なら選択セルを更新する
    #     3: スポイト・塗りつぶし・消しゴム・ブラシを選択状態に応じて実行する
    #   ]
    #   引数: [event: ポインター座標を持つTkイベント]
    #   戻り値: [なし。選択色または作品データと表示を更新する]
    # }
    def paint_pixel(self, event):
        viewport_width, viewport_height = self.viewport_size()
        shape = (
            round(self.canvas_width * self.zoom_factor),
            round(self.canvas_height * self.zoom_factor),
        )
        origin_x, origin_y = self.image_origin(viewport_width, viewport_height, *shape)
        image_x = (self.canvas.canvasx(event.x) - origin_x) / self.zoom_factor
        image_y = (self.canvas.canvasy(event.y) - origin_y) / self.zoom_factor
        if not (0 <= image_x < self.canvas_width and 0 <= image_y < self.canvas_height):
            return
        x = int(image_x * self.num_pixels_x / self.canvas_width)
        y = int(image_y * self.num_pixels_y / self.canvas_height)
        self.select_cell(x, y)
        child = self._child_coordinate(x, y, image_x, image_y)
        self.apply_tool_at(x, y, child)

    # {
    #   責務: [apply_tool_at: 現在のツールを指定セルまたは子セルへ適用する]
    #   処理: [
    #     1: スポイトは色を読み取り、ブラシへ戻す
    #     2: 塗りつぶしは塗って、ブラシへ戻す
    #     3: 消しゴムとブラシは細部の方針に従って編集する
    #   ]
    #   引数: [x: 横の論理セル, y: 縦の論理セル, child: 子セル(cx, cy)またはNone]
    #   戻り値: [なし。選択色または作品データと表示を更新する]
    # }
    def apply_tool_at(self, x, y, child):
        if self.tool == "picker":
            self.current_color = self.commands.sample(x, y, child=child)[:3]
            self.set_tool("brush")
            return
        color = tuple(self.current_color[:3]) + (255,)
        policy = self.current_detail_policy()
        if self.tool == "fill":
            self.perform_edit(self.commands.fill, x, y, color, detail_policy=policy)
            self.set_tool("brush")
        else:
            command = self.commands.erase if self.tool == "eraser" else self.commands.paint
            self.perform_edit(
                command,
                x,
                y,
                **(
                    {"child": child, "detail_policy": policy}
                    if self.tool == "eraser"
                    else {"color": color, "child": child, "detail_policy": policy}
                ),
            )

    # {
    #   責務: [begin_edit_transaction: 複数の編集を1回の取り消しにまとめ始める]
    #   処理: [すでに開始していなければ、開始前の状態を保存して変更なしにする]
    #   引数: []
    #   戻り値: [なし]
    # }
    def begin_edit_transaction(self):
        if getattr(self, "transaction_before", None) is None:
            self.transaction_before = self.make_snapshot()
            self.transaction_changed = False

    # {
    #   責務: [end_edit_transaction: まとめた編集を、変更があれば1件の履歴にして終える]
    #   処理: [
    #     1: 開始していなければ何もしない
    #     2: 変更があれば開始前の状態を1件だけ履歴へ積み、やり直し履歴を消す
    #     3: 一覧と表示を現在の作品に合わせる
    #   ]
    #   引数: []
    #   戻り値: [なし。履歴と表示を更新する]
    # }
    def end_edit_transaction(self):
        before = getattr(self, "transaction_before", None)
        if before is None:
            return
        changed = self.transaction_changed
        self.transaction_before = None
        self.transaction_changed = False
        if changed:
            self._commit_history(before)
            self.num_pixels_x, self.num_pixels_y = self.backend.resolution
            self.refresh_layer_list()
            self.update_canvas_size()
            self.refresh_title()

    # {
    #   責務: [on_space_down: Spaceでツールを適用し、ブラシと消しゴムはストロークを始める]
    #   処理: [
    #     1: キーリピートによる再押下は、離したとみなす確認を取り消すだけにする
    #     2: 選択セルがなければ左上から始め、現在のセルまたは子セルへ適用する
    #     3: ブラシと消しゴムは編集を1回の取り消しにまとめる
    #   ]
    #   引数: [event: Tkのキーイベント]
    #   戻り値: ["break"。Tkの既定処理へ渡さない]
    # }
    def on_space_down(self, event=None):
        job = getattr(self, "release_job", None)
        if job is not None:
            self.master.after_cancel(job)
            self.release_job = None
        if self.stroke.active:
            return "break"
        if self.selected_cell is None:
            self.select_cell(0, 0)
        self.cursor.place_keeping_child(*self.selected_cell)
        (cell,) = self.stroke.begin(self.selected_cell)
        if self.tool in ("brush", "eraser"):
            self.begin_edit_transaction()
        self.apply_tool_at(*cell, self.cursor.child)
        return "break"

    # {
    #   責務: [on_space_up: Spaceを離した可能性を、短い確認時間の後に確定する]
    #   処理: [すぐ確定せず、同じキーが再び押されなければ終了する予約をする]
    #   引数: [event: Tkのキーイベント]
    #   戻り値: ["break"。Tkの既定処理へ渡さない]
    # }
    def on_space_up(self, event=None):
        if self.stroke.active and getattr(self, "release_job", None) is None:
            self.release_job = self.master.after(self.RELEASE_CONFIRM_MS, self.cancel_stroke)
        return "break"

    # {
    #   責務: [cancel_stroke: ストロークを終え、まとめた編集を確定する]
    #   処理: [
    #     1: 予約中の確認時間を取り消す
    #     2: ストロークの状態を解除する
    #     3: 描いた分を1回の取り消しとして確定する
    #   ]
    #   引数: [event: Tkのイベント。使わない]
    #   戻り値: [なし。ストローク状態と履歴を更新する]
    # }
    def cancel_stroke(self, event=None):
        job = getattr(self, "release_job", None)
        if job is not None:
            self.release_job = None
            try:
                self.master.after_cancel(job)
            except tk.TclError:
                pass
        stroke = getattr(self, "stroke", None)
        if stroke is not None:
            stroke.end()
        self.end_edit_transaction()

    # {
    #   責務: [extend_stroke: ストローク中にカーソルが動いた先まで描く]
    #   処理: [
    #     1: ブラシと消しゴムのストローク中でなければ何もしない
    #     2: 親セルでは前のセルから経路を補間し、子セルでは現在の子セルだけを描く
    #   ]
    #   引数: []
    #   戻り値: [なし。作品と表示を更新する]
    # }
    def extend_stroke(self):
        if not self.stroke.active or self.tool not in ("brush", "eraser"):
            return
        if self.cursor.child is not None:
            self.stroke.last = (self.cursor.x, self.cursor.y)
            self.apply_tool_at(self.cursor.x, self.cursor.y, self.cursor.child)
            return
        for x, y in self.stroke.extend((self.cursor.x, self.cursor.y)):
            self.apply_tool_at(x, y, None)

    # {
    #   責務: [help_basic: 基本操作のヘルプを開く]
    #   処理: [基本操作の文章を読み取り専用の窓に表示する]
    #   引数: []
    #   戻り値: [なし。ヘルプ窓を開く]
    # }
    def help_basic(self):
        self.show_help("基本操作", help_content.basic_text())

    # {
    #   責務: [help_keyboard: キーボード操作のヘルプを開く]
    #   処理: [キー割当表から作った文章を表示する]
    #   引数: []
    #   戻り値: [なし。ヘルプ窓を開く]
    # }
    def help_keyboard(self):
        self.show_help("キーボード", help_content.keyboard_text(KEY_BINDINGS))

    # {
    #   責務: [help_commands: CLIコマンド表の検索付きヘルプを開く]
    #   処理: [
    #     1: この版のCLI定義を読み、読めなければ理由の文章を表示して終える
    #     2: 読めた場合はカテゴリ選択・キーワード検索・詳細表示つきの窓を開く
    #   ]
    #   引数: []
    #   戻り値: [なし。ヘルプ窓を開く。作品・履歴・保存状態は変えない]
    # }
    def help_commands(self):
        catalog, error = help_content.load_catalog()
        if catalog is None:
            self.show_help("CLIコマンド表", error)
        else:
            self.show_command_help(catalog)

    # {
    #   責務: [show_command_help: カテゴリ・キーワード検索つきのコマンドヘルプ窓を開く]
    #   処理: [
    #     1: 開く前のフォーカス要素を保存し、前のヘルプ窓があれば閉じる
    #     2: 検索欄・カテゴリ選択・結果一覧・詳細欄を標準部品で組み立てる
    #     3: 検索語やカテゴリが変わるたびに一覧と詳細を更新する
    #     4: Escで閉じ、保存した要素へフォーカスを戻す
    #   ]
    #   引数: [catalog: schema v1のコマンドカタログ]
    #   戻り値: [なし。窓の部品をhelp_viewに登録する。作品・履歴・保存状態は変えない]
    # }
    def show_command_help(self, catalog):
        try:
            saved = self.master.focus_get()
        except (KeyError, tk.TclError):
            saved = None
        previous = getattr(self, "help_window", None)
        if previous is not None and widget_exists(previous):
            previous.destroy()
        window = tk.Toplevel(self.master)
        window.title("CLIコマンド表")
        window.transient(self.master)
        query = tk.StringVar(master=window)
        category = tk.StringVar(master=window, value=help_content.ALL_CATEGORY)
        top = tk.Frame(window)
        top.pack(fill="x", padx=8, pady=(8, 2))
        tk.Label(top, text="検索:").pack(side="left")
        entry = tk.Entry(top, textvariable=query, width=40)
        entry.pack(side="left", padx=4)
        category_row = tk.Frame(window)
        category_row.pack(fill="x", padx=8)
        for name in help_content.help_categories(catalog):
            tk.Radiobutton(category_row, text=name, variable=category, value=name).pack(
                side="left", padx=2
            )
        status = tk.Label(window, anchor="w")
        status.pack(fill="x", padx=8)
        panes = tk.Frame(window)
        panes.pack(fill="both", expand=True, padx=8, pady=(2, 8))
        list_scroll = tk.Scrollbar(panes, orient="vertical")
        results = tk.Listbox(
            panes, width=34, height=18, exportselection=False, yscrollcommand=list_scroll.set
        )
        list_scroll.configure(command=results.yview)
        list_scroll.pack(side="left", fill="y")
        results.pack(side="left", fill="y")
        detail_scroll = tk.Scrollbar(panes, orient="vertical")
        detail = tk.Text(
            panes,
            wrap="word",
            width=64,
            height=18,
            padx=8,
            pady=6,
            yscrollcommand=detail_scroll.set,
        )
        detail_scroll.configure(command=detail.yview)
        detail_scroll.pack(side="right", fill="y")
        detail.pack(side="left", fill="both", expand=True)
        found = []

        # {
        #   責務: [refresh: 検索語とカテゴリに合う結果を一覧へ入れ直す]
        #   処理: [条件で絞り込み、件数または該当なしを表示し、先頭の詳細を出す]
        #   引数: [_args: 変数変更通知の引数。使わない]
        #   戻り値: [なし。一覧・状態欄・詳細欄だけを更新する]
        # }
        def refresh(*_args):
            found[:] = help_content.search_commands(catalog, query.get(), category.get())
            results.delete(0, "end")
            for command in found:
                results.insert("end", help_content.command_list_label(command))
            if found:
                status.configure(text=f"{len(found)}件が見つかりました")
                results.selection_set(0)
                show_detail()
            else:
                status.configure(text="該当するコマンドはありません")
                set_detail("検索語やカテゴリを変えてください。")

        # {
        #   責務: [set_detail: 詳細欄の文章を読み取り専用のまま差し替える]
        #   処理: [一時的に編集可能にして入れ替え、すぐ読み取り専用に戻す]
        #   引数: [text: 表示する文章]
        #   戻り値: [なし。詳細欄だけを更新する]
        # }
        def set_detail(text):
            detail.configure(state="normal")
            detail.delete("1.0", "end")
            detail.insert("1.0", text)
            detail.configure(state="disabled")

        # {
        #   責務: [show_detail: 選択中のコマンドの詳細を表示する]
        #   処理: [一覧の選択位置から対応するコマンドの詳細文を作って表示する]
        #   引数: [_event: 選択変更イベント。使わない]
        #   戻り値: [なし。選択がなければ何もしない]
        # }
        def show_detail(_event=None):
            selection = results.curselection()
            if selection:
                set_detail(help_content.command_detail_text(found[selection[0]]))

        query.trace_add("write", refresh)
        category.trace_add("write", refresh)
        results.bind("<<ListboxSelect>>", show_detail)
        entry.bind("<Down>", lambda event: (results.focus_set(), "break")[1])
        window.bind("<Escape>", lambda event: self.close_help(saved))
        window.protocol("WM_DELETE_WINDOW", lambda: self.close_help(saved))
        refresh()
        self.help_window = window
        self.help_view = {
            "entry": entry,
            "query": query,
            "category": category,
            "results": results,
            "detail": detail,
            "status": status,
            "found": found,
        }
        entry.focus_set()

    # {
    #   責務: [help_about: バージョン情報を開く]
    #   処理: [版を求めて文章を表示する]
    #   引数: []
    #   戻り値: [なし。ヘルプ窓を開く]
    # }
    def help_about(self):
        from command_catalog import cli_version

        self.show_help("バージョン情報", help_content.about_text(cli_version()))

    # {
    #   責務: [show_help: 読み取り専用のヘルプ窓を開く]
    #   処理: [
    #     1: 開く前のフォーカス要素を保存し、前のヘルプ窓があれば閉じる
    #     2: 文章とスクロールバーの付いた読み取り専用の窓を作る
    #     3: Escまたは閉じるで保存した要素へフォーカスを戻す
    #   ]
    #   引数: [title: 窓の題名, text: 表示する文章]
    #   戻り値: [なし。作品・履歴・保存状態は変えない]
    # }
    def show_help(self, title, text):
        try:
            saved = self.master.focus_get()
        except (KeyError, tk.TclError):
            saved = None
        previous = getattr(self, "help_window", None)
        if previous is not None and widget_exists(previous):
            previous.destroy()
        window = tk.Toplevel(self.master)
        window.title(title)
        window.transient(self.master)
        scrollbar = tk.Scrollbar(window, orient="vertical")
        body = tk.Text(
            window, wrap="word", width=88, height=30, padx=10, pady=8, yscrollcommand=scrollbar.set
        )
        scrollbar.configure(command=body.yview)
        scrollbar.pack(side="right", fill="y")
        body.pack(side="left", fill="both", expand=True)
        body.insert("1.0", text)
        body.configure(state="disabled")
        window.bind("<Escape>", lambda event: self.close_help(saved))
        window.protocol("WM_DELETE_WINDOW", lambda: self.close_help(saved))
        self.help_window = window
        body.focus_set()

    # {
    #   責務: [close_help: ヘルプ窓を閉じ、開く前のフォーカスへ戻す]
    #   処理: [窓を壊し、保存した要素が使えればフォーカスを戻す]
    #   引数: [saved: ヘルプを開く前にフォーカスのあった要素]
    #   戻り値: [なし]
    # }
    def close_help(self, saved):
        window = getattr(self, "help_window", None)
        self.help_window = None
        if window is not None and widget_exists(window):
            window.destroy()
        self.restore_focus(saved)

    # {
    #   責務: [on_canvas_press: キャンバスにフォーカスを移してから通常の描画処理を行う]
    #   処理: [
    #     1: キーボード操作が届くようキャンバスへフォーカスを設定する
    #     2: 離し損ねた前のドラッグがあれば確定し、ブラシと消しゴムは離すまでを1回の取り消しにまとめ始める
    #     3: マウス位置のセルを選択・編集する
    #   ]
    #   引数: [event: ポインター座標を持つTkイベント]
    #   戻り値: [なし。フォーカスと作品表示を更新する]
    # }
    def on_canvas_press(self, event):
        self.canvas.focus_set()
        self.end_edit_transaction()
        if self.tool in ("brush", "eraser"):
            self.begin_edit_transaction()
        self.paint_pixel(event)

    # {
    #   責務: [on_canvas_release: マウスのボタンを離したら、ドラッグ全体を1回の取り消しとして確定する]
    #   処理: [押してから離すまでの編集を、変更があれば1件の履歴にして終える]
    #   引数: [event: Tkのイベント。使わない]
    #   戻り値: [なし。履歴と表示を更新する]
    # }
    def on_canvas_release(self, event=None):
        self.end_edit_transaction()

    # {
    #   責務: [select_cell: セルを選択し、キーボードカーソルと枠を同じ位置へ合わせる]
    #   処理: [
    #     1: 選択セルを記録する
    #     2: カーソルが使える場合は親セルへ置き、枠を描き直す
    #   ]
    #   引数: [x: 横の論理セル, y: 縦の論理セル]
    #   戻り値: [なし。選択状態と枠を更新する]
    # }
    def select_cell(self, x, y):
        self.selected_cell = (x, y)
        cursor = getattr(self, "cursor", None)
        if cursor is not None:
            cursor.place(x, y)
            self.draw_cursor()

    # {
    #   責務: [move_cursor: 矢印キーでセルカーソルを動かし表示に追従させる]
    #   処理: [
    #     1: 選択セルがなければ左上のセルから始める
    #     2: 位置を動かして選択セルへ反映し、カーソルを描き直す
    #     3: 動かした先が見えるようキャンバスをスクロールする
    #   ]
    #   引数: [dx: 横の移動量, dy: 縦の移動量]
    #   戻り値: ["break"。Tkの既定処理へ渡さない]
    # }
    def move_cursor(self, dx, dy):
        if self.selected_cell is None:
            self.cursor.place(0, 0)
            self.selected_cell = (0, 0)
        else:
            self.cursor.place_keeping_child(*self.selected_cell)
            self.cursor.move(dx, dy, self.num_pixels_x, self.num_pixels_y)
            self.selected_cell = (self.cursor.x, self.cursor.y)
        self.extend_stroke()
        self.scroll_cursor_into_view(self.draw_cursor())
        return "break"

    # {
    #   責務: [enter_child_cell: 分割済みセルで子セルのモードに入る]
    #   処理: [
    #     1: 選択セルがあるときだけ、分割済みか確認して入る
    #     2: 入れたらカーソルを子セルの大きさで描き直す
    #   ]
    #   引数: []
    #   戻り値: ["break"。Tkの既定処理へ渡さない]
    # }
    def enter_child_cell(self):
        if self.selected_cell is not None:
            self.cursor.place_keeping_child(*self.selected_cell)
            if self.cursor.enter_child(self.commands.is_split):
                self.scroll_cursor_into_view(self.draw_cursor())
        return "break"

    # {
    #   責務: [leave_child_cell: 子セルのモードを抜けて親セルのカーソルへ戻す]
    #   処理: [抜けられたらカーソルを親セルの大きさで描き直す]
    #   引数: []
    #   戻り値: ["break"。Tkの既定処理へ渡さない]
    # }
    def leave_child_cell(self):
        if self.cursor.leave_child():
            self.scroll_cursor_into_view(self.draw_cursor())
        return "break"

    # {
    #   責務: [draw_cursor: 選択セルまたは子セルの外枠を二重の輪郭で描く]
    #   処理: [
    #     1: 古いカーソルを消し、選択セルがなければ子セルのモードも解除する
    #     2: 解像度や分割の変化に合わせて位置を範囲内へ補正する
    #     3: 明暗の二重の枠を描き、作品の上に重ねる
    #   ]
    #   引数: []
    #   戻り値: [描いた外枠（左、上、右、下）。描かなければNone]
    # }
    def draw_cursor(self):
        cursor = getattr(self, "cursor", None)
        if cursor is None:
            return None
        self.canvas.delete("cursor")
        if self.selected_cell is None:
            cursor.child = None
            return None
        cursor.x, cursor.y = self.selected_cell
        cursor.clamp(self.num_pixels_x, self.num_pixels_y, self.commands.is_split)
        self.selected_cell = (cursor.x, cursor.y)
        shape = (
            max(1, round(self.canvas_width * self.zoom_factor)),
            max(1, round(self.canvas_height * self.zoom_factor)),
        )
        origin = self.image_origin(*self.viewport_size(), *shape)
        bounds = cell_bounds(
            origin,
            shape,
            (self.num_pixels_x, self.num_pixels_y),
            cursor.x,
            cursor.y,
            cursor.child,
        )
        left, top, right, bottom = bounds
        self.canvas.create_rectangle(
            left, top, right, bottom, outline="#ffffff", width=1, tags="cursor"
        )
        self.canvas.create_rectangle(
            left + 1, top + 1, right - 1, bottom - 1, outline="#000000", width=1, tags="cursor"
        )
        self.canvas.tag_raise("cursor")
        return bounds

    # {
    #   責務: [scroll_cursor_into_view: カーソルが表示範囲外なら最小量だけスクロールする]
    #   処理: [
    #     1: 表示範囲とスクロール領域の全体寸法を取得する
    #     2: 横と縦それぞれで必要なスクロール量を求めて移動する
    #   ]
    #   引数: [bounds: カーソルの外枠（左、上、右、下）。Noneなら何もしない]
    #   戻り値: [なし。必要なら表示位置を動かす]
    # }
    def scroll_cursor_into_view(self, bounds):
        if bounds is None:
            return
        try:
            region = [float(value) for value in str(self.canvas.cget("scrollregion")).split()]
        except ValueError:
            return
        if len(region) != 4:
            return
        left, top, right, bottom = bounds
        offset_x = scroll_offset(
            left, right, self.canvas.canvasx(0), self.canvas.canvasx(self.canvas.winfo_width())
        )
        offset_y = scroll_offset(
            top, bottom, self.canvas.canvasy(0), self.canvas.canvasy(self.canvas.winfo_height())
        )
        if offset_x is not None and region[2] > 0:
            self.canvas.xview_moveto(max(0.0, offset_x) / region[2])
        if offset_y is not None and region[3] > 0:
            self.canvas.yview_moveto(max(0.0, offset_y) / region[3])

    # {
    #   責務: [activate_eyedropper: スポイトツールを選択する]
    #   処理: [共通ツール切替処理へpickerを渡す]
    #   引数: []
    #   戻り値: [なし。ツール状態とボタン表示を更新する]
    # }
    def activate_eyedropper(self):
        self.set_tool("picker")

    # {
    #   責務: [activate_eraser: 消しゴムツールを選択する]
    #   処理: [共通ツール切替処理へeraserを渡す]
    #   引数: []
    #   戻り値: [なし。ツール状態とボタン表示を更新する]
    # }
    def activate_eraser(self):
        self.set_tool("eraser")

    # {
    #   責務: [make_snapshot: 現在の作品の参照状態を、版番号つきの履歴の1件として取得する]
    #   処理: [
    #     1: バックエンドの参照状態（直列化しない）と論理解像度・版番号を組にする
    #     2: 大きさは編集後に決まるため、ここでは引数の値を入れる
    #   ]
    #   引数: [size: この履歴が使う大きさ（バイト）。編集前の取得では0、取り消し・やり直しの退避では履歴の大きさを渡す]
    #   戻り値: [HistorySnapshot（参照状態・横解像度・縦解像度・版番号・大きさ）]
    #   補足: [作品全体のJSON化をしないため、画素数に比例する直列化の時間はかからない]
    # }
    def make_snapshot(self, size=0):
        return HistorySnapshot(
            self.backend._state(),
            self.num_pixels_x,
            self.num_pixels_y,
            self.doc_version,
            size,
        )

    # {
    #   責務: [restore_snapshot: 履歴の1件から作品の参照状態を戻す]
    #   処理: [
    #     1: バックエンドの参照状態を戻す（上限設定は同じ作品に残す）
    #     2: 論理解像度と版番号を戻し、選択セルを解除して一覧と表示を更新する
    #   ]
    #   引数: [snapshot: 作品の参照状態・解像度・版番号を含む履歴の1件]
    #   戻り値: [なし。作品モデルとGUI表示を復元する]
    # }
    def restore_snapshot(self, snapshot):
        self.backend._restore(snapshot.state)
        self.num_pixels_x, self.num_pixels_y = snapshot.width, snapshot.height
        self.doc_version = snapshot.version
        self.selected_cell = None
        self.refresh_layer_list()
        self.update_canvas_size()

    # {
    #   責務: [_next_version: 新しい版番号を振る]
    #   処理: [版番号の採番を1つ進め、その値を返す（同じ番号を二度使わない）]
    #   引数: []
    #   戻り値: [新しい版番号]
    # }
    def _next_version(self):
        self.version_seq += 1
        return self.version_seq

    # {
    #   責務: [_mark_changed: 履歴に積まない作品の変化があったとき、現在の版番号を新しくする]
    #   処理: [新しい版番号を現在の版番号にする。保存時点と違う番号になるため未保存として扱われる]
    #   引数: []
    #   戻り値: [なし。版番号だけを更新する]
    # }
    def _mark_changed(self):
        self.doc_version = self._next_version()

    # {
    #   責務: [_history_total: 取り消し・やり直しの履歴が使う大きさの合計を返す]
    #   処理: [両方の列の各件の大きさを足す]
    #   引数: []
    #   戻り値: [合計のバイト数]
    # }
    def _history_total(self):
        return sum(entry.size for entry in self.history) + sum(entry.size for entry in self.future)

    # {
    #   責務: [_trim_history: 件数と合計の上限を超えた履歴を、古い順に捨てる]
    #   処理: [
    #     1: 件数が上限を超える間、取り消し履歴の最も古い件を捨てる
    #     2: 合計が上限を超える間、取り消し履歴の古い件から、なければやり直しの最も遠い件を捨てる
    #   ]
    #   引数: []
    #   戻り値: [なし。上限以内になるまで履歴を削る]
    # }
    def _trim_history(self):
        while len(self.history) > HISTORY_LIMIT:
            del self.history[0]
        while self._history_total() > self.history_limit_bytes:
            if self.history:
                del self.history[0]
            elif self.future:
                del self.future[0]
            else:
                break

    # {
    #   責務: [set_history_limit_bytes: 取り消し履歴の合計バイトの上限を変え、超えた分を直ちに捨てる]
    #   処理: [
    #     1: 正の整数かを検証する（不正なら何も変えない）
    #     2: 上限を入れ替え、上限を超えた履歴を古い順に捨てる（上げた時は捨てない）
    #   ]
    #   引数: [limit: 合計バイトの上限（正の整数）]
    #   戻り値: [なし。履歴の上限と履歴の内容を更新する]
    #   エラー: [ValueError（正の整数でない場合）]
    # }
    def set_history_limit_bytes(self, limit):
        if type(limit) is not int or limit <= 0:
            raise ValueError("history limit must be a positive integer")
        self.history_limit_bytes = limit
        self._trim_history()

    # {
    #   責務: [_commit_history: 作品を変えた編集を、編集前の参照を1件として取り消し履歴へ確定する]
    #   処理: [
    #     1: 編集後の参照状態から、編集で新しく作られたパッチの画像バイト数を求め、版番号を新しくする
    #     2: やり直し履歴を消す
    #     3: 1件だけで合計の上限を超えるなら、取り消し履歴を全部捨てて記録せず、利用者へ知らせる
    #     4: 1件を追加して、件数と合計の上限を守るように古い件を捨てる
    #   ]
    #   引数: [before: 編集前の作品スナップショット（make_snapshotの結果）]
    #   戻り値: [なし。取り消し履歴と版番号を更新する]
    #   副作用: [全部捨てた時は、取り消せないことを表示する（窓がある時だけ）]
    #   補足: [それまでの履歴を残すと、記録しなかった操作があとで取り消しの結果を狂わせるため全部捨てる（設計 H3）]
    # }
    def _commit_history(self, before):
        size = created_patch_bytes(before.state, self.backend._state())
        self.future.clear()
        self._mark_changed()
        if size > self.history_limit_bytes:
            self.history.clear()
            if hasattr(self, "master"):
                self.run_dialog(
                    messagebox.showinfo,
                    "取り消し履歴",
                    "この操作は大きいため、それまでの取り消し履歴を消しました。この操作は取り消せません。",
                    parent=self.master,
                )
            return
        self.history.append(before._replace(size=size))
        self._trim_history()

    # {
    #   責務: [undo: 直前の編集を取り消す]
    #   処理: [
    #     1: Undo履歴があれば、現在の参照状態をRedo側へ退避する（大きさは同じ編集の値を引き継ぐ）
    #     2: 直前の参照状態と版番号を戻す
    #   ]
    #   引数: []
    #   戻り値: [なし。履歴がない場合は何もしない]
    # }
    def undo(self):
        self.cancel_stroke()
        if self.history:
            entry = self.history.pop()
            self.future.append(self.make_snapshot(size=entry.size))
            self.restore_snapshot(entry)
        self.refresh_title(exact=True)

    # {
    #   責務: [redo: 取り消した編集を再適用する]
    #   処理: [
    #     1: Redo履歴があれば、現在の参照状態をUndo側へ退避する（大きさは同じ編集の値を引き継ぐ）
    #     2: 次の参照状態と版番号を戻す
    #   ]
    #   引数: []
    #   戻り値: [なし。履歴がない場合は何もしない]
    # }
    def redo(self):
        self.cancel_stroke()
        if self.future:
            entry = self.future.pop()
            self.history.append(self.make_snapshot(size=entry.size))
            self.restore_snapshot(entry)
        self.refresh_title(exact=True)

    # {
    #   責務: [update_canvas: 合成画像を倍率付きでキャンバスへ描画する]
    #   処理: [
    #     1: 最近傍補間で表示倍率の画像を生成する
    #     2: 中央寄せ位置に画像項目を再作成し、グリッドより背面へ置く
    #   ]
    #   引数: []
    #   戻り値: [なし。Tk画像参照を保持して表示を更新する]
    # }
    def update_canvas(self):
        shape = (
            max(1, round(self.canvas_width * self.zoom_factor)),
            max(1, round(self.canvas_height * self.zoom_factor)),
        )
        self.photo = ImageTk.PhotoImage(self.image.resize(shape, Image.Resampling.NEAREST))
        viewport_width, viewport_height = self.viewport_size()
        origin = self.image_origin(viewport_width, viewport_height, *shape)
        self.canvas.delete("artwork")
        self.canvas.create_image(*origin, anchor="nw", image=self.photo, tags="artwork")
        self.canvas.tag_lower("artwork")
        self.canvas.image = self.photo
        self.draw_cursor()

    # {
    #   責務: [import_image: 画像ファイルを選んで作品へ読み込む]
    #   処理: [
    #     1: 対応画像ファイルの選択ダイアログを開く
    #     2: 選択された場合に共有APIの画像読み込みを編集処理として実行する
    #   ]
    #   引数: []
    #   戻り値: [なし。キャンセル時は作品を変更しない]
    # }
    def import_image(self):
        path = self.run_dialog(
            filedialog.askopenfilename,
            filetypes=[
                ("画像ファイル", "*.png;*.jpg;*.jpeg;*.bmp;*.gif;*.webp"),
                ("すべて", "*.*"),
            ],
        )
        if not path:
            return
        self.perform_edit(self.commands.import_image, path)

    # {
    #   責務: [build_toolbar: キャンバスの下に、常に見えるファイル操作のボタン列を作る]
    #   処理: [
    #     1: キャンバスの下の1行に枠を置く（スクロールするサイドバーとは別で、画面外へ隠れない）
    #     2: 割当表の各項目をボタンにし、既存のメニューと同じ操作を呼ぶ
    #   ]
    #   引数: []
    #   戻り値: [なし。ボタン列をselfへ登録する]
    # }
    def build_toolbar(self):
        self.toolbar = tk.Frame(self.master, bg="#0b0f14")
        self.toolbar.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 8))
        for index, (label, action) in enumerate(TOOLBAR_ACTIONS):
            button = tk.Button(
                self.toolbar,
                text=label,
                command=getattr(self, action),
                bg="#17212b",
                fg="#f0f3f6",
                activebackground="#263747",
                activeforeground="#ffffff",
                relief="flat",
                padx=10,
            )
            button.grid(row=0, column=index, padx=(0, 6), pady=2)

    # {
    #   責務: [mark_saved: 現在の作品を「保存済みの基準」として記録する]
    #   処理: [現在の版番号を保存時点の版番号として記録し、題名を更新する]
    #   引数: []
    #   戻り値: [なし。以降のis_dirtyはこの版番号と比べる]
    #   補足: [作品データ（JSON version 2）は作らない。直列化をしないため版番号だけを持つ]
    # }
    def mark_saved(self):
        self.saved_version = self.doc_version
        self.refresh_title()

    # {
    #   責務: [refresh_title: 未保存の変更の有無をウィンドウの題名の先頭の「*」で示す]
    #   処理: [未保存の判定（版番号の比較）で「*」を付けるか決め、題名を更新する]
    #   引数: [exact: 互換のため残す。版番号の比較は常に正確なので結果は変わらない]
    #   戻り値: [なし。題名を更新する。窓が無ければ何もしない]
    # }
    def refresh_title(self, exact=False):
        master = getattr(self, "master", None)
        if master is None or not hasattr(master, "title"):
            return
        master.title(("*" if self.is_dirty() else "") + "ドット絵エディタ")

    # {
    #   責務: [is_dirty: 保存時点の版番号と比べて、作品が保存後に変わったかを返す]
    #   処理: [
    #     1: 保存時点の版番号が無ければ（未保存の基準がなければ）変わっていないとみなす
    #     2: 現在の版番号が保存時点と違えば変わったとみなす（戻った時は同じ番号に戻る）
    #   ]
    #   引数: []
    #   戻り値: [未保存の変更があれば真]
    #   補足: [作品の直列化をしない（設計 H9・5章）。版番号は作品を変えるたびに新しく振るため、安全側に判定する]
    # }
    def is_dirty(self):
        saved = getattr(self, "saved_version", None)
        return saved is not None and self.doc_version != saved

    # {
    #   責務: [confirm_discard: 未保存の変更を失う操作の前に、保存・破棄・取消を確認する]
    #   処理: [
    #     1: 未保存の変更が無ければ確認せずに続行する
    #     2: 「保存・破棄・キャンセル」を、初期選択をキャンセルにして尋ねる
    #     3: 保存を選んだ場合は保存し、保存できなければ続行しない
    #   ]
    #   引数: [what: これから行う操作の名前（確認文に使う）]
    #   戻り値: [続行してよければ真、キャンセルや保存失敗なら偽（作品・履歴・パスは元のまま）]
    # }
    def confirm_discard(self, what):
        if not self.is_dirty():
            return True
        answer = self.run_dialog(
            messagebox.askyesnocancel,
            "未保存の変更",
            f"保存されていない変更があります。{what}の前に保存しますか？\n"
            "「いいえ」を選ぶと、変更を捨てて続けます。",
            default=messagebox.CANCEL,
        )
        if answer is None:
            return False
        if answer:
            return bool(self.save_project())
        return True

    # {
    #   責務: [on_close: ウィンドウを閉じる操作で、未保存の変更を確認してから終了する]
    #   処理: [確認で続行が選ばれたときだけ、ウィンドウを閉じる]
    #   引数: []
    #   戻り値: [なし。キャンセルされたら作品もウィンドウもそのまま]
    # }
    def on_close(self):
        if self.confirm_discard("終了"):
            self.master.destroy()

    # {
    #   責務: [write_project: 指定のパスへ作品をJSONで保存し、確定した場合だけ基準・現在パス・最近の一覧を更新する]
    #   処理: [
    #     1: 共有APIで保存し、I/O・形式エラーは通知して偽を返す
    #     2: 保存できたときだけ保存済みの基準・現在のパス・最近の一覧を更新する
    #   ]
    #   引数: [path: 保存先のパス]
    #   戻り値: [保存できたら真。失敗時は基準・現在のパスを変えず偽]
    # }
    def write_project(self, path):
        try:
            self.commands.save(Path(path))
        except (OSError, ValueError) as error:
            self.report_error(error)
            return False
        self.current_path = str(path)
        self.mark_saved()
        recent_files.remember(path)
        return True

    # {
    #   責務: [save_project: 現在の作品を保存する。保存先が決まっていれば上書き、未定なら名前を付けて保存へ進む]
    #   処理: [現在のパスがあればダイアログなしで保存し、無ければ名前を付けて保存と同じ流れにする]
    #   引数: []
    #   戻り値: [保存できたら真。キャンセルや保存失敗なら偽で、保存済みの基準は変えない]
    # }
    def save_project(self):
        path = getattr(self, "current_path", None)
        if path:
            return self.write_project(path)
        return self.save_project_as()

    # {
    #   責務: [save_project_as: 保存先を選び直して作品をJSONプロジェクトとして保存する]
    #   処理: [
    #     1: JSON保存先を選択する（選ばなければ何もしない）
    #     2: 選択された場合に保存し、確定したら現在のパスを新しい保存先にする
    #   ]
    #   引数: []
    #   戻り値: [保存できたら真。キャンセルや保存失敗なら偽で、現在のパスも基準も変えない]
    # }
    def save_project_as(self):
        path = self.run_dialog(
            filedialog.asksaveasfilename,
            defaultextension=".json",
            filetypes=[("JSON project", "*.json")],
        )
        if not path:
            return False
        return self.write_project(path)

    # {
    #   責務: [new_project: 未保存の確認のうえ、保存先の無い空の新しい作品を作る]
    #   処理: [
    #     1: 未保存の変更があれば保存・破棄・キャンセルを確認する
    #     2: 続行できるときだけ、現在の解像度の空の作品を作り、現在のパスを空にする
    #     3: 新しい作品を保存済みの基準にする（リセットと違い、確認は未保存の変更に対してだけ）
    #   ]
    #   引数: []
    #   戻り値: [作成したら真。キャンセルや保存失敗なら偽で、作品・履歴・パスは元のまま]
    # }
    def new_project(self):
        if not self.confirm_discard("新規作品"):
            return False
        # 表示更新が途中で失敗しても前の保存先を上書きしないよう、先に保存先を外す
        self.current_path = None
        self.reset_canvas_model()
        self.mark_saved()
        return True

    # {
    #   責務: [populate_recent_menu: 最近使った作品の一覧をメニューへ反映する]
    #   処理: [
    #     1: 古い項目を消し、設定フォルダの一覧から項目を作る
    #     2: 一覧が空なら、選べない説明の項目を1つ置く
    #   ]
    #   引数: [menu: 項目を表示するTkメニュー]
    #   戻り値: [なし。メニュー内容を更新する]
    # }
    def populate_recent_menu(self, menu):
        menu.delete(0, tk.END)
        paths = recent_files.load_recent()
        if not paths:
            menu.add_command(label="（まだありません）", state="disabled")
            return
        for index, path in enumerate(paths, start=1):
            menu.add_command(
                label=f"{index}  {Path(path).name}　{path}",
                command=lambda selected=path: self.open_recent(selected),
            )

    # {
    #   責務: [open_recent: 最近使った作品を、保存確認のうえで開く]
    #   処理: [未保存の変更を確認し、続行できるときだけ指定の作品を読み込む]
    #   引数: [path: 開く作品のパス]
    #   戻り値: [なし。キャンセルや読み込み失敗では既存の作品を維持する]
    # }
    def open_recent(self, path):
        if not self.confirm_discard("別の作品を開く"):
            return
        self.open_project_path(path)

    # {
    #   責務: [load_project: JSONプロジェクトを検証後に作品へ読み込む]
    #   処理: [
    #     1: 読込先を選び、共有APIで一時的にプロジェクトを読み込む
    #     2: 単一キャンバス形式は背景レイヤーへ包む
    #     3: 失敗時は既存状態を保って通知し、成功後に作品・履歴・表示を置き換える
    #   ]
    #   引数: []
    #   戻り値: [なし。キャンセルまたは検証失敗時は既存作品を維持する]
    # }
    def load_project(self):
        if not self.confirm_discard("別の作品を開く"):
            return
        path = self.run_dialog(
            filedialog.askopenfilename, filetypes=[("JSON project", "*.json"), ("All files", "*.*")]
        )
        if not path:
            return
        self.open_project_path(path)

    # {
    #   責務: [open_project_path: 指定のJSONプロジェクトを検証して作品へ読み込む]
    #   処理: [
    #     1: 共有APIで一時的に読み込み、単一キャンバス形式は背景レイヤーへ包む
    #     2: 失敗時は既存状態を保って通知し、最近の一覧から外す（ファイルは削除しない）
    #     3: 成功後に作品・履歴・表示を置き換え、保存済みの基準を更新し、最近の一覧へ加える
    #   ]
    #   引数: [path: 読み込むプロジェクトのパス]
    #   戻り値: [読み込めたら真。失敗時は既存の作品を維持して偽]
    # }
    def open_project_path(self, path):
        try:
            loaded = PixelCommandAPI.load(Path(path), max_pixels=self.pixel_budget()).canvas
            if isinstance(loaded, PixelCanvas):
                layered = self.apply_pixel_budget(LayeredPixelCanvas(*loaded.resolution))
                layered.layers = {"背景": loaded}
                loaded = layered
        except (OSError, UnicodeError, ValueError, TypeError, KeyError) as error:
            self.report_error(error)
            recent_files.forget(path)
            return False
        self.backend = loaded
        # 作品を置き換えた直後に保存先も切り替え、表示更新の失敗で食い違わないようにする
        self.current_path = str(path)
        self.num_pixels_x, self.num_pixels_y = loaded.resolution
        self.selected_cell = None
        self.history.clear()
        self.future.clear()
        self.refresh_layer_list()
        self.update_canvas_size()
        self.mark_saved()
        recent_files.remember(path)
        return True

    # {
    #   責務: [save_image: 現在の合成画像をPNG・BMP・JPEG・GIF・WebPのいずれかで書き出す]
    #   処理: [
    #     1: 5形式から保存先を選択する（既定はPNG。形式は拡張子で決まる）
    #     2: 保存先が.webpのときだけ非可逆で保存するかを聞く（いいえ・閉じるは可逆）
    #     3: 非可逆なら品質（1〜100、既定80）を聞く。範囲外は入力欄が再入力させ、キャンセルなら保存を中止する
    #     4: 共有APIで出力し、I/O・値エラー（GIFで表せない画像など）を通知する
    #   ]
    #   引数: []
    #   戻り値: [なし。ダイアログをキャンセルした場合は出力しない]
    # }
    def save_image(self):
        path = self.run_dialog(
            filedialog.asksaveasfilename,
            defaultextension=".png",
            filetypes=[
                ("PNG files", "*.png"),
                ("BMP files", "*.bmp"),
                ("JPEG files", "*.jpg *.jpeg"),
                ("GIF files", "*.gif"),
                ("WebP files", "*.webp"),
            ],
        )
        if not path:
            return
        lossy = False
        quality = None
        # WebPだけ、非可逆と品質を追加で確認する（他の形式では聞かない）
        if Path(path).suffix.lower() == ".webp":
            lossy = bool(
                self.run_dialog(
                    messagebox.askyesno,
                    "WebPの保存",
                    "非可逆（有損）で保存しますか？\n「いいえ」なら可逆で保存します。",
                    default=messagebox.NO,
                )
            )
            if lossy:
                quality = self.run_dialog(
                    simpledialog.askinteger,
                    "WebPの品質",
                    "品質（1〜100）",
                    initialvalue=80,
                    minvalue=1,
                    maxvalue=100,
                )
                # 品質入力のキャンセルは保存の中止として扱う
                if quality is None:
                    return
        try:
            self.commands.export_png(path, lossy=lossy, quality=quality)
        except (OSError, ValueError) as error:
            self.report_error(error)

    # {
    #   責務: [reset_canvas: 確認後に作品と編集履歴をリセットする]
    #   処理: [元に戻せないことを確認し、承認された場合だけ空の作品へ初期化する]
    #   引数: []
    #   戻り値: [なし。拒否・キャンセル時は現在状態を維持する]
    # }
    def reset_canvas(self):
        if not self.run_dialog(
            messagebox.askyesno,
            "作品をリセット",
            "すべてのレイヤー・描画・Undo/Redo履歴を消去します。\n"
            "この操作は元に戻せません。リセットしますか？",
            default=messagebox.NO,
        ):
            return
        # リセット後や途中失敗時に前の保存先を上書きしないよう、先に保存先を未定にする
        self.current_path = None
        self.reset_canvas_model()
        self.mark_saved()

    # {
    #   責務: [upscale_resolution: 細部処理方針を適用して論理解像度を上げる]
    #   処理: [
    #     1: 現在の保持・破棄方針で共有APIの解像度アップを実行する
    #     2: 成功時に選択セルを解除し、値エラーを利用者へ通知する
    #   ]
    #   引数: []
    #   戻り値: [なし。作品が変化した場合は編集履歴と表示を更新する]
    # }
    def upscale_resolution(self):
        try:
            changed = self.perform_edit(
                self.commands.upscale, detail_policy=self.current_detail_policy()
            )
            if changed:
                self.selected_cell = None
        except ValueError as error:
            self.report_error(error)

    # {
    #   責務: [halve_resolution: 論理解像度の縦横を半分（切り捨て・最小1）にする]
    #   処理: [
    #     1: 現在の解像度から半分の寸法を求める（奇数の辺は1画素ずれる）
    #     2: 現在の保持・破棄方針で既存の解像度変更処理へ渡す
    #     3: 寸法の検証で失敗した場合は値エラーを利用者へ通知する
    #   ]
    #   引数: []
    #   戻り値: [なし。解像度が変わった場合は編集履歴と表示を更新する]
    # }
    def halve_resolution(self):
        try:
            width, height = halved_resolution(self.backend.width, self.backend.height)
            self.resize_logical_canvas(width, height, self.current_detail_policy())
        except ValueError as error:
            self.report_error(error)

    # {
    #   責務: [split_selected_cell: 選択中の論理セルを4分割する]
    #   処理: [選択セルがある場合に共通編集処理で分割コマンドを実行する]
    #   引数: []
    #   戻り値: [なし。選択セルがない場合は何もしない]
    # }
    def split_selected_cell(self):
        if self.selected_cell is not None:
            self.perform_edit(self.commands.split, *self.selected_cell)

    # {
    #   責務: [collapse_selected_cell: 選択中の分割セルを折りたたむ]
    #   処理: [選択セルがある場合に細部方針を付けて共通編集処理を実行する]
    #   引数: []
    #   戻り値: [なし。選択セルがない場合は何もしない]
    # }
    def collapse_selected_cell(self):
        if self.selected_cell is not None:
            self.perform_edit(
                self.commands.collapse,
                *self.selected_cell,
                detail_policy=self.current_detail_policy(),
            )

    # {
    #   責務: [discard_selected_detail: 選択中のセルが保持する細部を破棄する]
    #   処理: [選択セルがある場合に細部破棄を共通編集処理から実行する]
    #   引数: []
    #   戻り値: [なし。選択セルがない場合は何もしない]
    # }
    def discard_selected_detail(self):
        if self.selected_cell is not None:
            self.perform_edit(self.commands.discard_detail, *self.selected_cell)

    # {
    #   責務: [change_size: 利用者入力に基づいて作品の論理解像度を変更する]
    #   処理: [
    #     1: 横幅と高さを上限付きで入力させ、キャンセル時は終了する
    #     2: 細部破棄を選んだ場合は全レイヤーへの適用を確認する
    #     3: 共通解像度変更処理を実行し、値エラーを通知する
    #   ]
    #   引数: []
    #   戻り値: [なし。確認拒否や入力キャンセル時は作品を変更しない]
    # }
    def change_size(self):
        width = self.run_dialog(
            simpledialog.askinteger,
            "論理解像度",
            "横のセル数",
            initialvalue=self.backend.width,
            minvalue=1,
            maxvalue=PixelCanvas.MAX_DIMENSION,
        )
        if width is None:
            return
        height = self.run_dialog(
            simpledialog.askinteger,
            "論理解像度",
            "縦のセル数",
            initialvalue=self.backend.height,
            minvalue=1,
            maxvalue=PixelCanvas.MAX_DIMENSION,
        )
        if height is None:
            return
        policy = self.current_detail_policy()
        if policy == "discard" and not self.run_dialog(
            messagebox.askyesno,
            "細部を破棄",
            "全レイヤーの細部を新しい解像度に統合しますか？",
            default=messagebox.NO,
        ):
            return
        try:
            self.resize_logical_canvas(width, height, policy)
        except ValueError as error:
            self.report_error(error)

    # {
    #   責務: [change_canvas_size: 表示キャンバスの幅と高さを変更する]
    #   処理: [幅・高さを個別に入力させ、揃った場合に表示寸法だけを更新する]
    #   引数: []
    #   戻り値: [なし。作品モデルと編集履歴は変更しない]
    # }
    def change_canvas_size(self):
        width = self.run_dialog(
            simpledialog.askinteger,
            "キャンバス幅",
            "表示の横幅（ピクセル）",
            minvalue=100,
            maxvalue=5000,
        )
        if width is None:
            return
        height = self.run_dialog(
            simpledialog.askinteger,
            "キャンバス高さ",
            "表示の縦幅（ピクセル）",
            minvalue=100,
            maxvalue=5000,
        )
        if height is not None:
            self.set_display_size(width, height)


# {
#   責務: [main: GUIエディターを起動するかヘッドレス起動確認を実行する]
#   処理: [
#     1: --smoke-test指定時はTkインタープリターとバックエンドの最低限の処理を確認する
#     2: 通常時はTkウィンドウを作成してPixelEditorを実行する
#   ]
#   引数: []
#   戻り値: [正常終了コード0]
# }
def main():
    import sys

    if sys.argv[1:] == ["--smoke-test"]:
        # GUIウィンドウを作らず、同梱Tclとバックエンドの基本処理を確認する。
        interpreter = tk.Tcl()
        assert interpreter.eval("expr {2 + 2}") == "4"
        model = LayeredPixelCanvas(2)
        model.paint(0, 0, (255, 0, 0, 255))
        assert model.sample(0, 0) == (255, 0, 0, 255)
        return 0
    root = tk.Tk()
    editor = PixelEditor(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
