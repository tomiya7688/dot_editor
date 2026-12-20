"""DialogsMixin を持つ、PixelEditor の一部（作品の画素上限の設定と、ダイアログの実行・エラー表示を受け持つ）。"""

import tkinter as tk
from tkinter import messagebox


import canvas_limits
from canvas_limits import CanvasLimitsError
from new_project_size import parse_new_size
from pixel_commands import PixelCommandAPI
from ratio_presets import RATIO_PRESETS


# {
#   責務: [作品の画素上限の設定と、ダイアログの実行・エラー表示を受け持つ]
#   フィールド: [なし。PixelEditorの属性を使う]
#   補足: [PixelEditorへ継承させる部品。メソッドの本文は移動前のdot_editor.pyと同じ]
# }
class DialogsMixin:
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
    #   責務: [ask_new_project_size: 新規作品の幅・高さを入力する画面を開き、確定した大きさを返す]
    #   処理: [
    #     1: 幅・高さの入力欄と、比率ボタン（押すと表の値を入れる）を並べる
    #     2: 作成ボタンで parse_new_size により検査し、失敗なら入力欄の下に理由を出して閉じない
    #     3: キャンセルや閉じる操作では何も返さない
    #   ]
    #   引数: [self: 現在の画面の状態]
    #   戻り値: [(幅, 高さ)。キャンセル時はNone。親画面が無い（画面なしの実行）ときは現在の解像度]
    # }
    def ask_new_project_size(self):
        master = getattr(self, "master", None)
        if master is None:
            return self.backend.resolution
        self.cancel_stroke()
        result = []
        window = tk.Toplevel(master)
        window.title("新規作品")
        window.transient(master)
        width_var = tk.StringVar(master=window, value=str(self.backend.width))
        height_var = tk.StringVar(master=window, value=str(self.backend.height))
        fields = tk.Frame(window)
        fields.pack(padx=12, pady=(12, 4))
        tk.Label(fields, text="幅").grid(row=0, column=0)
        width_entry = tk.Entry(fields, textvariable=width_var, width=8)
        width_entry.grid(row=0, column=1, padx=4)
        tk.Label(fields, text="高さ").grid(row=0, column=2)
        tk.Entry(fields, textvariable=height_var, width=8).grid(row=0, column=3, padx=4)
        presets = tk.Frame(window)
        presets.pack(padx=12, pady=4)
        message = tk.Label(
            window, text="", fg="#b00020", anchor="w", justify="left", wraplength=320
        )
        message.pack(fill="x", padx=12, pady=4)

        # {
        #   責務: [fill: 比率ボタンの値を幅・高さの入力欄へ入れる]
        #   処理: [幅と高さの変数へ表の値を入れ、前のエラー表示を消す]
        #   引数: [preset: RatioPreset]
        #   戻り値: [なし]
        # }
        def fill(preset):
            width_var.set(str(preset.width))
            height_var.set(str(preset.height))
            message.config(text="")

        for preset in RATIO_PRESETS:
            tk.Button(presets, text=preset.label, command=lambda preset=preset: fill(preset)).pack(
                side="left", padx=2
            )
        buttons = tk.Frame(window)
        buttons.pack(fill="x", padx=12, pady=(4, 12))

        # {
        #   責務: [create: 入力を検査し、通れば結果を保存して閉じる]
        #   処理: [parse_new_sizeで検査し、失敗なら理由を表示、成功なら結果を保存して閉じる]
        #   引数: [event: Enterキーのイベント（ボタンではNone）]
        #   戻り値: [なし。失敗時は理由を表示して閉じない]
        # }
        def create(event=None):
            width, height, reason = parse_new_size(width_var.get(), height_var.get())
            if reason:
                message.config(text=reason)
                return
            result.append((width, height))
            window.destroy()

        tk.Button(buttons, text="作成", command=create).pack(side="right")
        tk.Button(buttons, text="キャンセル", command=window.destroy).pack(
            side="right", padx=(0, 8)
        )
        window.bind("<Return>", create)
        window.bind("<Escape>", lambda event: window.destroy())
        window.new_project_controls = (width_var, height_var, fill, create)
        width_entry.focus_set()
        window.grab_set()
        master.wait_window(window)
        return result[0] if result else None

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
    #   責務: [report_error: 操作失敗を利用者へ通知する]
    #   処理: [メインウィンドウが初期化済みの場合にエラーダイアログを表示する]
    #   引数: [error: 表示する例外またはエラー内容]
    #   戻り値: [なし。ウィンドウ未初期化時は何もしない]
    # }
    def report_error(self, error):
        if hasattr(self, "master"):
            self.run_dialog(messagebox.showerror, "操作できません", str(error), parent=self.master)
