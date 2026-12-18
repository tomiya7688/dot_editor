"""ColorMixin を持つ、PixelEditor の一部（描画色の選択と、パレットの表示・保存・読込・削除を受け持つ）。"""

import tkinter as tk
from tkinter import messagebox, simpledialog


import palette_store
from color_dialog import ask_color
from color_model import RgbColor
from default_palette import DEFAULT_PALETTE_COLORS
from palette_store import PaletteStoreError


# {
#   責務: [描画色の選択と、パレットの表示・保存・読込・削除を受け持つ]
#   フィールド: [なし。PixelEditorの属性を使う]
#   補足: [PixelEditorへ継承させる部品。メソッドの本文は移動前のdot_editor.pyと同じ]
# }
class ColorMixin:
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
            self.set_current_color(color.as_tuple())

    # {
    #   責務: [set_current_color: 現在色を設定し、色グループの要約を現在の色へ合わせる]
    #   処理: [現在色を指定値に置き換え、refresh_group_summary("color") で要約欄を更新する]
    #   引数: [color: RGBまたはRGBA色のタプル]
    #   戻り値: [なし。現在色と要約欄の文字を更新する]
    # }
    def set_current_color(self, color):
        self.current_color = color
        self.refresh_group_summary("color")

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
        self.set_current_color(color)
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
    #   責務: [hex_to_rgb: 16進色表記をRGB成分へ変換する]
    #   処理: [先頭の#を除き、2桁ずつ整数として読み取る]
    #   引数: [hex_color: rrggbbまたは#rrggbb形式の色]
    #   戻り値: [赤・緑・青の整数タプル]
    # }
    def hex_to_rgb(self, hex_color):
        hex_color = hex_color.lstrip("#")
        return tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4))
