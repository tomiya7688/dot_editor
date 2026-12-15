"""Any-color dialog: four switchable modes (palette, HSV, RGB, color code) that share one color."""

from __future__ import annotations

import tkinter as tk

from color_model import (
    ColorCodeError,
    RgbColor,
    format_hex,
    hsv_to_rgb,
    parse_hex,
    rgb_to_hsv,
)
from default_palette import DEFAULT_PALETTE_COLORS

DIALOG_TITLE = "任意の色を選ぶ"
# 方式の並び（キー, 切替ボタンの文字）。設計書の (a)〜(d) の順
MODES = (
    ("palette", "代表的な色"),
    ("hsv", "色相・彩度・明度"),
    ("rgb", "RGB"),
    ("code", "カラーコード"),
)
PALETTE_COLUMNS = 8
HUE_RANGE = 360
PERCENT_RANGE = 100
CHANNEL_RANGE = 255
ERROR_BORDER = "red"
LUMINANCE_THRESHOLD = 128


# {
#   責務: [_text_color: 背景色の明るさに合わせて、文字色を黒か白にする]
#   処理: [輝度を近似（0.299R+0.587G+0.114B）し、明るければ黒、暗ければ白を返す]
#   引数: [color: 背景色のRgbColor]
#   戻り値: ["black" または "white"]
#   副作用: [なし]
#   エラー: [なし]
# }
def _text_color(color):
    luminance = 0.299 * color.r + 0.587 * color.g + 0.114 * color.b
    return "black" if luminance > LUMINANCE_THRESHOLD else "white"


# {
#   責務: [_code_error_message: カラーコードの入力を確かめ、不正なら利用者向けの説明を返す]
#   処理: [空欄は不正としない。空でなければ parse_hex で解析し、失敗の説明を返す]
#   引数: [text: 入力欄の文字列]
#   戻り値: [不正な時は説明の文字列、正しい時と空欄の時は None]
#   副作用: [なし]
#   エラー: [なし（解析の失敗は戻り値で返す）]
# }
def _code_error_message(text):
    if not text.strip():
        return None
    try:
        parse_hex(text)
    except ColorCodeError as error:
        return error.message
    return None


# {
#   責務: [ColorDialog: 4方式を切り替えられる色選びの窓を作り、1つの色を4方式で共有する]
#   フィールド: [
#     result: OKで確定したRgbColor（キャンセル・閉じるの時はNone）,
#     window: ダイアログのTkの窓,
#     mode: 今の方式の名前を持つStringVar,
#     frames: 方式の名前から、その欄のTkフレームへの対応,
#     rgb_vars: RGBのスライダー用のIntVar（赤・緑・青）,
#     rgb_texts: RGBの数値入力用のStringVar（赤・緑・青）,
#     hsv_vars: 色相・彩度・明度のスライダー用のIntVar,
#     code_var: カラーコードの入力用のStringVar,
#     _rgb: 4方式が共有する現在の色,
#     _hsv: 色相・彩度・明度の保持値（色相を丸めないための値）,
#     _code_error: 入力中のカラーコードの説明（正しい時はNone）,
#     _syncing: 表示を更新している間の再入防止の印,
#     _closed: 窓を閉じたあとの印（閉じた後の通知を無視する）
#   ]
#   副作用: [Tkの窓を作る。OK・キャンセルで窓を閉じる]
#   エラー: [parent が有効なTkの窓でなければ tk.TclError]
#   補足: [窓は表示の部品だけを作る。待機は ask_color が行い、テストは直接メソッドを呼ぶ]
# }
class ColorDialog:
    # {
    #   責務: [__init__: 窓と4方式の欄を作り、初期色を全方式へ反映する]
    #   処理: [
    #     1: 窓と方式切替の欄を作り、4方式の欄を作る
    #     2: 共通の現在色表示とOK・キャンセルを作る
    #     3: 「代表的な色」の方式を選び、全部品を初期色で更新する
    #   ]
    #   引数: [parent: 親のTkの窓（Noneなら既定の窓）, initial: 初期色のRgbColor]
    #   戻り値: [なし]
    #   副作用: [Tkの窓と部品を作る]
    # }
    def __init__(self, parent, initial):
        self.result = None
        self._rgb = initial
        self._hsv = rgb_to_hsv(initial)
        self._code_error = None
        self._syncing = False
        self._closed = False
        self.window = tk.Toplevel(parent)
        self.window.title(DIALOG_TITLE)
        if parent is not None:
            self.window.transient(parent)
        self.mode = tk.StringVar(master=self.window, value="palette")
        self.frames = {}
        self.rgb_vars = []
        self.rgb_texts = []
        self.hsv_vars = []
        self._build_switch()
        self._build_palette_frame()
        self._build_hsv_frame()
        self._build_rgb_frame()
        self._build_code_frame()
        self._build_preview()
        self._build_footer()
        self.window.protocol("WM_DELETE_WINDOW", self.cancel)
        self.window.bind("<Escape>", lambda _event: self.cancel())
        self.select_mode("palette")

    # {
    #   責務: [_build_switch: 4方式の切替ボタンを窓の上部に並べる]
    #   処理: [方式ごとにボタンを作り、押すと select_mode を呼ぶ]
    #   引数: []
    #   戻り値: [なし]
    #   副作用: [窓の最上段に部品を置く]
    # }
    def _build_switch(self):
        row = tk.Frame(self.window)
        row.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        for name, label in MODES:
            tk.Radiobutton(
                row,
                text=label,
                variable=self.mode,
                value=name,
                indicatoron=False,
                command=lambda picked=name: self.select_mode(picked),
            ).pack(side="left", padx=2)

    # {
    #   責務: [_new_frame: 方式ごとの欄を作って登録する]
    #   処理: [窓の中に空のフレームを作り、名前を付けて frames へ入れる]
    #   引数: [name: 方式の名前]
    #   戻り値: [作ったTkフレーム]
    #   副作用: [frames へ登録する]
    # }
    def _new_frame(self, name):
        frame = tk.Frame(self.window, padx=8, pady=4)
        self.frames[name] = frame
        return frame

    # {
    #   責務: [_build_palette_frame: 代表的な色の見本をグリッドで並べる]
    #   処理: [既定パレットの各色をボタンにし、8色ごとに行を分けて並べる。押すと pick_palette を呼ぶ]
    #   引数: []
    #   戻り値: [なし]
    #   副作用: [代表的な色の欄に見本のボタンを置く]
    # }
    def _build_palette_frame(self):
        frame = self._new_frame("palette")
        for index, rgb in enumerate(DEFAULT_PALETTE_COLORS):
            hex_text = format_hex(RgbColor(*rgb))
            tk.Button(
                frame,
                bg=hex_text,
                activebackground=hex_text,
                width=4,
                command=lambda picked=index: self.pick_palette(picked),
            ).grid(
                row=index // PALETTE_COLUMNS,
                column=index % PALETTE_COLUMNS,
                padx=2,
                pady=2,
            )

    # {
    #   責務: [_build_hsv_frame: 色相・彩度・明度のスライダーを作る]
    #   処理: [3本のスライダーを作り、動かすと on_hsv_scale を呼ぶ]
    #   引数: []
    #   戻り値: [なし]
    #   副作用: [色相・彩度・明度の欄に部品を置く]
    # }
    def _build_hsv_frame(self):
        frame = self._new_frame("hsv")
        ranges = (("色相", HUE_RANGE), ("彩度", PERCENT_RANGE), ("明度", PERCENT_RANGE))
        for index, (label, upper) in enumerate(ranges):
            row = tk.Frame(frame)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=f"{label}（0〜{upper}）", width=14, anchor="w").pack(side="left")
            var = tk.IntVar(master=self.window, value=0)
            tk.Scale(
                row,
                from_=0,
                to=upper,
                orient="horizontal",
                length=260,
                variable=var,
                command=lambda _value, picked=index: self.on_hsv_scale(picked),
            ).pack(side="left")
            self.hsv_vars.append(var)

    # {
    #   責務: [_build_rgb_frame: 赤・緑・青のスライダーと数値入力を作る]
    #   処理: [成分ごとにスライダーと入力欄を作り、動かすか入力を確定した時に通知する]
    #   引数: []
    #   戻り値: [なし]
    #   副作用: [RGBの欄に部品を置く]
    #   補足: [数値入力は Enter と欄を離れた時に確定し、入力中は色を変えない]
    # }
    def _build_rgb_frame(self):
        frame = self._new_frame("rgb")
        for index, label in enumerate(("赤", "緑", "青")):
            row = tk.Frame(frame)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=label, width=3, anchor="w").pack(side="left")
            var = tk.IntVar(master=self.window, value=0)
            tk.Scale(
                row,
                from_=0,
                to=CHANNEL_RANGE,
                orient="horizontal",
                length=260,
                variable=var,
                showvalue=False,
                command=lambda _value, picked=index: self.on_rgb_scale(picked),
            ).pack(side="left")
            self.rgb_vars.append(var)
            text = tk.StringVar(master=self.window, value="0")
            entry = tk.Entry(row, textvariable=text, width=5)
            entry.pack(side="left", padx=4)
            entry.bind("<Return>", lambda _event, picked=index: self.on_rgb_entry(picked))
            entry.bind("<FocusOut>", lambda _event, picked=index: self.on_rgb_entry(picked))
            self.rgb_texts.append(text)

    # {
    #   責務: [_build_code_frame: カラーコードの入力欄と不正時の説明を作る]
    #   処理: [入力欄を作り、入力のたびに形式を確かめる。Enter と欄を離れた時は確定を試す]
    #   引数: []
    #   戻り値: [なし]
    #   副作用: [カラーコードの欄に部品を置き、入力の変更を監視する]
    #   補足: [入力中は色を変えず、確定できる形式の時だけ commit_code_text で反映する]
    # }
    def _build_code_frame(self):
        frame = self._new_frame("code")
        tk.Label(frame, text="カラーコード（#RRGGBB）").grid(row=0, column=0, sticky="w")
        self.code_var = tk.StringVar(master=self.window)
        self.code_entry = tk.Entry(
            frame, textvariable=self.code_var, width=12, highlightthickness=2
        )
        self.code_entry.grid(row=0, column=1, padx=6, pady=2)
        self._default_border = self.code_entry.cget("highlightbackground")
        self._default_focus_border = self.code_entry.cget("highlightcolor")
        self.code_message = tk.Label(frame, text="", fg=ERROR_BORDER, anchor="w")
        self.code_message.grid(row=1, column=0, columnspan=2, sticky="w")
        self.code_var.trace_add("write", lambda *_args: self.on_code_typed())
        self.code_entry.bind("<Return>", lambda _event: self.commit_code_text())
        self.code_entry.bind("<FocusOut>", lambda _event: self.commit_code_text())

    # {
    #   責務: [_build_preview: 共通の現在色の見本と文字を窓の中段へ置く]
    #   処理: [見本のラベルを作り、refresh で色と文字を更新する]
    #   引数: []
    #   戻り値: [なし]
    #   副作用: [窓に見本のラベルを置く]
    # }
    def _build_preview(self):
        self.preview = tk.Label(self.window, width=28, height=2, relief="sunken")
        self.preview.grid(row=2, column=0, sticky="ew", padx=8, pady=4)

    # {
    #   責務: [_build_footer: OK・キャンセルのボタンを窓の下段に置く]
    #   処理: [OKは ok、キャンセルは cancel を呼ぶボタンを作る]
    #   引数: []
    #   戻り値: [なし]
    #   副作用: [窓の最下段に部品を置く]
    # }
    def _build_footer(self):
        footer = tk.Frame(self.window)
        footer.grid(row=3, column=0, sticky="e", padx=8, pady=(4, 8))
        tk.Button(footer, text="OK", width=10, command=self.ok).pack(side="left", padx=4)
        tk.Button(footer, text="キャンセル", width=10, command=self.cancel).pack(side="left")

    # {
    #   責務: [select_mode: 押された方式の欄だけを見せ、色を全方式へ反映する]
    #   処理: [
    #     1: カラーコードの欄から離れる時は、確定できる入力だけ反映する（不正なら離れない）
    #     2: 選んだ方式の欄だけを表示する
    #     3: 全部品を共有の色で更新する
    #   ]
    #   引数: [name: 方式の名前（palette・hsv・rgb・code のどれか）]
    #   戻り値: [なし]
    #   副作用: [表示する欄を切り替え、入力中の不正な値は表示を戻さずに残す]
    #   エラー: [未知の方式名は ValueError]
    # }
    def select_mode(self, name):
        if name not in self.frames:
            raise ValueError(f"未知の方式です: {name}")
        if self.mode.get() == "code" and name != "code" and not self.commit_code_text():
            self.mode.set("code")
            return
        self.mode.set(name)
        for key, frame in self.frames.items():
            if key == name:
                frame.grid(row=1, column=0, sticky="nsew")
            else:
                frame.grid_remove()
        self.refresh()

    # {
    #   責務: [set_color: 4方式が共有する色を変え、全方式の表示を更新する]
    #   処理: [色と色相・彩度・明度を保持し、カラーコードの入力中の表示は残さず更新する]
    #   引数: [color: 新しい色のRgbColor]
    #   戻り値: [なし]
    #   副作用: [全部品の表示を更新する]
    # }
    def set_color(self, color):
        self._store(color)
        self.refresh()

    # {
    #   責務: [set_rgb_channels: RGBの三つの成分から色を変える（RGBの欄の操作）]
    #   処理: [RgbColor を作り、set_color で全方式へ反映する]
    #   引数: [r: 赤, g: 緑, b: 青（いずれも0〜255の整数）]
    #   戻り値: [なし]
    #   副作用: [全部品の表示を更新する]
    #   エラー: [範囲外の値は ValueError]
    # }
    def set_rgb_channels(self, r, g, b):
        self.set_color(RgbColor(r, g, b))

    # {
    #   責務: [set_hsv_values: 色相・彩度・明度から色を変える（色相・彩度・明度の欄の操作）]
    #   処理: [hsv_to_rgb で色を作り、色相を保持したまま全方式へ反映する]
    #   引数: [h: 色相0〜360, s: 彩度0〜100, v: 明度0〜100]
    #   戻り値: [なし]
    #   副作用: [全部品の表示を更新する]
    #   エラー: [範囲外の値は ValueError]
    #   補足: [彩度0の時も色相を保持し、スライダーの位置を変えないようにする]
    # }
    def set_hsv_values(self, h, s, v):
        color = hsv_to_rgb(h, s, v)
        self._store(color, hsv=(float(h), float(s), float(v)))
        self.refresh()

    # {
    #   責務: [pick_palette: 代表的な色の見本を選んで、その色を現在の色にする]
    #   処理: [既定パレットの番号の色を RgbColor にして set_color へ渡す]
    #   引数: [index: DEFAULT_PALETTE_COLORS の番号（0始まり）]
    #   戻り値: [なし]
    #   副作用: [全部品の表示を更新する]
    #   エラー: [範囲外の番号は IndexError]
    # }
    def pick_palette(self, index):
        self.set_color(RgbColor(*DEFAULT_PALETTE_COLORS[index]))

    # {
    #   責務: [on_rgb_scale: RGBのスライダーを動かした時の値を色へ反映する]
    #   処理: [three IntVar の値から RgbColor を作り set_rgb_channels へ渡す]
    #   引数: [index: 動かした成分の番号（0=赤・1=緑・2=青）]
    #   戻り値: [なし]
    #   副作用: [全部品の表示を更新する]
    #   補足: [index は表示の対応を見るためのもので、値は3つとも読み直す]
    # }
    def on_rgb_scale(self, index):
        if self._closed:
            return
        self.set_rgb_channels(*(var.get() for var in self.rgb_vars))

    # {
    #   責務: [on_rgb_entry: RGBの数値入力を確定し、不正なら元の値へ戻す]
    #   処理: [
    #     1: 入力を整数にし、0〜255の範囲か確かめる
    #     2: 正しければその成分だけを変えて反映する
    #     3: 不正なら refresh で入力欄を元の値に戻す
    #   ]
    #   引数: [index: 入力した成分の番号（0=赤・1=緑・2=青）]
    #   戻り値: [なし]
    #   副作用: [色を変えるか、入力欄を戻す]
    # }
    def on_rgb_entry(self, index):
        if self._closed:
            return
        channels = list(self._rgb.as_tuple())
        try:
            value = int(self.rgb_texts[index].get().strip())
        except ValueError:
            self.refresh()
            return
        if not 0 <= value <= CHANNEL_RANGE:
            self.refresh()
            return
        channels[index] = value
        self.set_rgb_channels(*channels)

    # {
    #   責務: [on_hsv_scale: 色相・彩度・明度のスライダーを動かした時の値を色へ反映する]
    #   処理: [動かした成分だけを変え、保持している色相の小数を残して set_hsv_values へ渡す]
    #   引数: [index: 動かした成分の番号（0=色相・1=彩度・2=明度）]
    #   戻り値: [なし]
    #   副作用: [全部品の表示を更新する]
    # }
    def on_hsv_scale(self, index):
        if self._closed:
            return
        values = list(self._hsv)
        values[index] = float(self.hsv_vars[index].get())
        self.set_hsv_values(*values)

    # {
    #   責務: [on_code_typed: カラーコードの入力のたびに形式を確かめて表示だけ変える]
    #   処理: [入力の形式を調べ、不正なら説明を保持して表示を赤くする。色は変えない]
    #   引数: []
    #   戻り値: [なし]
    #   副作用: [入力欄の枠と説明の表示を変える]
    #   補足: [入力の途中で色を変えないため、確定は commit_code_text に任せる]
    # }
    def on_code_typed(self):
        if self._syncing or self._closed:
            return
        self._code_error = _code_error_message(self.code_var.get())
        self._update_code_view()

    # {
    #   責務: [commit_code_text: 形式の正しいカラーコードを色として確定する]
    #   処理: [
    #     1: 空欄なら何もせず True（元の色のまま扱う）
    #     2: 不正なら説明を表示して False
    #     3: 正しければ色を保持して全方式へ反映し True
    #   ]
    #   引数: []
    #   戻り値: [確定できた（または空欄）なら True、不正なら False]
    #   副作用: [色と表示を変えることがある]
    #   補足: [Enter・欄を離れた時と OK の時に呼ぶ。不正な入力では OK を通さない]
    # }
    def commit_code_text(self):
        if self._closed:
            return True
        text = self.code_var.get()
        if not text.strip():
            self._code_error = None
            self._update_code_view()
            return True
        try:
            color = parse_hex(text)
        except ColorCodeError as error:
            self._code_error = error.message
            self._update_code_view()
            return False
        self._store(color)
        self.refresh(keep_code_text=True)
        return True

    # {
    #   責務: [refresh: 共有の色を全方式の部品へ表示する]
    #   処理: [
    #     1: RGBのスライダーと入力欄、色相・彩度・明度のスライダーを更新する
    #     2: カラーコードの入力欄（入力中のものは残す）と不正時の説明を更新する
    #     3: 共通の現在色の見本を更新する
    #   ]
    #   引数: [keep_code_text: Trueなら入力中のカラーコードの文字を残す]
    #   戻り値: [なし]
    #   副作用: [全部品の表示を変える（再入を防ぐため _syncing を立てる）]
    # }
    def refresh(self, keep_code_text=False):
        if self._closed:
            return
        self._syncing = True
        try:
            channels = self._rgb.as_tuple()
            for var, text, value in zip(self.rgb_vars, self.rgb_texts, channels):
                var.set(value)
                text.set(str(value))
            for var, value in zip(self.hsv_vars, self._hsv):
                var.set(round(value))
            if not keep_code_text:
                self._code_error = None
                self.code_var.set(format_hex(self._rgb))
            self._update_code_view()
            hex_text = format_hex(self._rgb)
            self.preview.configure(
                text=f"現在の色 {hex_text}", bg=hex_text, fg=_text_color(self._rgb)
            )
        finally:
            self._syncing = False

    # {
    #   責務: [_update_code_view: カラーコードの入力欄の枠と説明を現在の状態に合わせる]
    #   処理: [不正なら枠と説明を赤くし、正しければ標準の枠と空の説明にする]
    #   引数: []
    #   戻り値: [なし]
    #   副作用: [入力欄と説明の表示を変える]
    # }
    def _update_code_view(self):
        if self._code_error is None:
            self.code_entry.configure(
                highlightbackground=self._default_border,
                highlightcolor=self._default_focus_border,
            )
            self.code_message.configure(text="")
        else:
            self.code_entry.configure(highlightbackground=ERROR_BORDER, highlightcolor=ERROR_BORDER)
            self.code_message.configure(text=self._code_error)

    # {
    #   責務: [_store: 共有の色と色相・彩度・明度の保持値を変える（表示はしない）]
    #   処理: [色を保持し、色相などが与えられなければ色から計算し、入力エラーを消す]
    #   引数: [color: 新しいRgbColor, hsv: 与える色相・彩度・明度の組（省略可）]
    #   戻り値: [なし]
    #   副作用: [_rgb・_hsv・_code_error を変える]
    # }
    def _store(self, color, hsv=None):
        self._rgb = color
        self._hsv = hsv if hsv is not None else rgb_to_hsv(color)
        self._code_error = None

    # {
    #   責務: [ok: 入力を確定して窓を閉じ、選んだ色を結果にする]
    #   処理: [カラーコードの未確定の入力を確定しようとし、不正なら閉じずに戻る。正しければ結果を入れて閉じる]
    #   引数: []
    #   戻り値: [なし。結果は result に入る]
    #   副作用: [窓を閉じる（不正な入力の時は閉じない）]
    # }
    def ok(self):
        if self._closed:
            return
        if not self.commit_code_text():
            return
        self.result = self._rgb
        self._close()

    # {
    #   責務: [cancel: 何も確定せず窓を閉じる]
    #   処理: [結果を None のままにして窓を閉じる]
    #   引数: []
    #   戻り値: [なし]
    #   副作用: [窓を閉じる。現在の色は変えない]
    # }
    def cancel(self):
        if self._closed:
            return
        self.result = None
        self._close()

    # {
    #   責務: [_close: 窓を閉じて、閉じた後の通知を無視する印を付ける]
    #   処理: [_closed を立ててから窓を破棄する]
    #   引数: []
    #   戻り値: [なし]
    #   副作用: [Tkの窓を破棄する]
    # }
    def _close(self):
        self._closed = True
        self.window.destroy()


# {
#   責務: [ask_color: 任意の色のダイアログを開き、OKで選んだ色を返す]
#   処理: [
#     1: 初期色で ColorDialog を作り、できれば入力を窓に集める
#     2: 窓が閉じるまで待つ
#     3: 結果（OKならRgbColor、キャンセルならNone）を返す
#   ]
#   引数: [initial: 初期色のRgbColor, parent: 親のTkの窓（省略時は既定の窓）]
#   戻り値: [選んだRgbColor。キャンセル時はNone]
#   副作用: [モーダルの窓を開き、閉じるまで呼び出し元の処理を止める]
#   エラー: [Tkの窓を作れない時は tk.TclError]
#   補足: [入力の集中（grab）は取れない時もあるので、取れなくても続ける]
# }
def ask_color(initial, parent=None):
    dialog = ColorDialog(parent, initial)
    try:
        dialog.window.grab_set()
    except tk.TclError:
        pass
    dialog.window.wait_window()
    return dialog.result
