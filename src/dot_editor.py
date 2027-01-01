import tkinter as tk

# テストと評価が dot_editor.filedialog 等を差し替えるため、ここで残す（再 export）。
from tkinter import filedialog, messagebox, simpledialog  # noqa: F401


import canvas_limits
import palette_store
import ui_prefs
from canvas_cursor import CanvasCursor, cell_bounds
from canvas_limits import CanvasLimitsError
from default_palette import DEFAULT_PALETTE_COLORS
from palette_store import PaletteStoreError
from stroke import StrokeSession
from ui_prefs import UiPrefsError
from pixel_layers import LayeredPixelCanvas

# 定義は editor_definitions に移した。既存の from dot_editor import を壊さないため再 export する。
from editor_definitions import (
    HISTORY_LIMIT as HISTORY_LIMIT,
    DEFAULT_HISTORY_LIMIT_BYTES as DEFAULT_HISTORY_LIMIT_BYTES,
    HistorySnapshot as HistorySnapshot,
    CELL_MENU_ACTIONS as CELL_MENU_ACTIONS,
    TOOLBAR_ACTIONS as TOOLBAR_ACTIONS,
    KEY_BINDINGS as KEY_BINDINGS,
    choose_restore_target as choose_restore_target,
    widget_exists as widget_exists,
    menu_spec as menu_spec,
)
from editor_history import HistoryMixin
from editor_menu import MenuMixin
from editor_panels import PanelsMixin
from editor_focus import FocusMixin
from editor_painting import PaintingMixin
from editor_cursor import CursorMixin
from editor_layers import LayersMixin
from editor_canvas import CanvasMixin
from editor_dialogs import DialogsMixin
from editor_colors import ColorMixin
from editor_help import HelpMixin
from editor_files import FilesMixin
from editor_document import DocumentMixin
from editor_launch import LaunchMixin
import launch_args as launch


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
class PixelEditor(
    LaunchMixin,
    HistoryMixin,
    MenuMixin,
    PanelsMixin,
    FocusMixin,
    PaintingMixin,
    CursorMixin,
    LayersMixin,
    CanvasMixin,
    DialogsMixin,
    ColorMixin,
    HelpMixin,
    FilesMixin,
    DocumentMixin,
):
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
    #   引数: [master: 編集画面を配置するTkウィンドウ, launch_args: 解析済みの起動引数（省略時は従来の起動）]
    #   戻り値: [なし。初期化済みインスタンスを構成する。起動引数の対象が読めなければLaunchArgsErrorを送出する]
    # }
    def __init__(self, master, launch_args=None):
        self.master = master
        # メニュー構築より前に起動引数を持つ（書き出して終了の項目の有無を決めるため）
        self.launch_args = launch_args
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
        if launch_args is not None:
            self.apply_launch_args(launch_args)

    # {
    #   責務: [initialize_canvas_input: 初期表示を整え、キャンバスのマウス入力を登録する]
    #   処理: [
    #     1: キャンバス寸法とレイヤー一覧を現在のモデルに合わせる
    #     2: 描画と中ボタン移動のマウス入力を登録する。ペンの接触・移動・離すは左ボタンと同じ登録を使う
    #     3: 接触していない移動でポインター下のセルの枠を示す（ホバー）入力を登録する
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
        self.canvas.bind("<Motion>", self.on_canvas_hover)
        self.canvas.bind("<Leave>", self.on_canvas_leave)

    # {
    #   責務: [hover_cell_at: ポインター位置の論理セルを求める（選択・作品データは変えない）]
    #   処理: [
    #     1: 表示領域と倍率から画像内の位置を求める（paint_pixelと同じ式）
    #     2: 画像外なら何もせず、画像内なら論理セルの座標を返す
    #   ]
    #   引数: [event: ポインター座標を持つTkイベント]
    #   戻り値: [(x, y)の論理セル。画像外ならNone]
    # }
    def hover_cell_at(self, event):
        viewport_width, viewport_height = self.viewport_size()
        shape = (
            round(self.canvas_width * self.zoom_factor),
            round(self.canvas_height * self.zoom_factor),
        )
        origin_x, origin_y = self.image_origin(viewport_width, viewport_height, *shape)
        image_x = (self.canvas.canvasx(event.x) - origin_x) / self.zoom_factor
        image_y = (self.canvas.canvasy(event.y) - origin_y) / self.zoom_factor
        if not (0 <= image_x < self.canvas_width and 0 <= image_y < self.canvas_height):
            return None
        return (
            int(image_x * self.num_pixels_x / self.canvas_width),
            int(image_y * self.num_pixels_y / self.canvas_height),
        )

    # {
    #   責務: [on_canvas_hover: 接触していない移動で、ポインター下のセルの枠を既存のカーソルと同じ二重の線で示す]
    #   処理: [
    #     1: 前回のホバーの枠を消す
    #     2: 画像内なら、ポインター下の論理セルの外枠を描く（選択セルとカーソルは変えない）
    #   ]
    #   引数: [event: ポインター座標を持つTkイベント]
    #   戻り値: [なし。ホバーの枠だけを更新する。描画は変えない]
    # }
    def on_canvas_hover(self, event):
        self.canvas.delete("hover")
        cell = self.hover_cell_at(event)
        if cell is None:
            return
        shape = (
            max(1, round(self.canvas_width * self.zoom_factor)),
            max(1, round(self.canvas_height * self.zoom_factor)),
        )
        origin = self.image_origin(*self.viewport_size(), *shape)
        left, top, right, bottom = cell_bounds(
            origin, shape, (self.num_pixels_x, self.num_pixels_y), *cell
        )
        self.canvas.create_rectangle(
            left, top, right, bottom, outline="#ffffff", width=1, tags="hover"
        )
        self.canvas.create_rectangle(
            left + 1, top + 1, right - 1, bottom - 1, outline="#000000", width=1, tags="hover"
        )

    # {
    #   責務: [on_canvas_leave: キャンバスからポインターが出たら、ホバーの枠を消す]
    #   処理: [ホバーの枠の表示だけを消し、選択とカーソルは変えない]
    #   引数: [event: Tkのイベント。使わない]
    #   戻り値: [なし。ホバーの枠を消す]
    # }
    def on_canvas_leave(self, event=None):
        self.canvas.delete("hover")

    RELEASE_CONFIRM_MS = 30


# {
#   責務: [main: GUIエディターを起動するかヘッドレス起動確認を実行する]
#   処理: [
#     1: --smoke-test指定時はTkインタープリターとバックエンドの最低限の処理を確認する
#     2: 引数なしはTkウィンドウを作成してPixelEditorを実行する
#     3: 起動引数ありは解析・書き出し先・読込を開始前に確かめ、誤りは終了値2で終了する
#   ]
#   引数: []
#   戻り値: [終了値。引数なしは0、起動引数ありは0（書き出して終了）・2（誤り）・3（書き出さずに閉じた）]
# }
def main():
    import sys

    argv = sys.argv[1:]
    if argv == ["--smoke-test"]:
        # GUIウィンドウを作らず、同梱Tclとバックエンドの基本処理を確認する。
        interpreter = tk.Tcl()
        assert interpreter.eval("expr {2 + 2}") == "4"
        model = LayeredPixelCanvas(2)
        model.paint(0, 0, (255, 0, 0, 255))
        assert model.sample(0, 0) == (255, 0, 0, 255)
        return 0
    if not argv:
        root = tk.Tk()
        editor = PixelEditor(root)
        root.mainloop()
        return 0
    return run_with_launch_args(argv)


# {
#   責務: [report_launch_error: 開始前の誤りをstderrへ出し、結果ファイルにerrorを書く]
#   処理: [理由を標準エラーへ出し、結果ファイルの指定があれば書く（書けなくても終了値は変えない）]
#   引数: [message: 理由, result_path: 結果ファイルのパスまたはNone]
#   戻り値: [終了値2]
# }
def report_launch_error(message, result_path):
    import sys

    print(message, file=sys.stderr)
    if result_path:
        try:
            launch.write_result_file(result_path, "error", message=message)
        except OSError as error:
            print(f"結果ファイルを書けません: {error}", file=sys.stderr)
    return launch.EXIT_ERROR


# {
#   責務: [run_with_launch_args: 起動引数ありのGUIを起動し、終了値を返す]
#   処理: [
#     1: 引数を解析し、書き出し先の既存ファイルを確かめる（誤りは画面を作らず終了値2）
#     2: 作品を読み込んだエディタを実行する。読めなければ終了値2
#     3: 閉じた後、エディタの終了値を返す
#   ]
#   引数: [argv: プログラム名を除いた引数]
#   戻り値: [終了値0・2・3]
# }
def run_with_launch_args(argv):
    try:
        args = launch.parse_launch_args(argv)
        launch.check_export_target(args)
    except launch.LaunchArgsError as error:
        return report_launch_error(str(error), launch.find_result_path(argv))
    root = tk.Tk()
    try:
        editor = PixelEditor(root, launch_args=args)
    except launch.LaunchArgsError as error:
        root.destroy()
        return report_launch_error(str(error), args.result_path)
    root.mainloop()
    return editor.launch_exit_code


if __name__ == "__main__":
    raise SystemExit(main())
