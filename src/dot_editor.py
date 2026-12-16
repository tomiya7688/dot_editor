import tkinter as tk

# テストと評価が dot_editor.filedialog 等を差し替えるため、ここで残す（再 export）。
from tkinter import filedialog, messagebox, simpledialog  # noqa: F401


import canvas_limits
import palette_store
import ui_prefs
from canvas_cursor import CanvasCursor
from canvas_limits import CanvasLimitsError
from default_palette import DEFAULT_PALETTE_COLORS
from palette_store import PaletteStoreError
from stroke import StrokeSession
from ui_prefs import UiPrefsError
from pixel_backend import PixelCanvas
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
from resolution_field import halved_resolution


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
