"""FilesMixin を持つ、PixelEditor の一部（作品とPNGの読み込み・保存、未保存の確認、終了時の処理を受け持つ）。"""

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog


import recent_files
from pixel_backend import PixelCanvas
from pixel_commands import PixelCommandAPI
from pixel_layers import LayeredPixelCanvas


# {
#   責務: [作品とPNGの読み込み・保存、未保存の確認、終了時の処理を受け持つ]
#   フィールド: [なし。PixelEditorの属性を使う]
#   補足: [PixelEditorへ継承させる部品。メソッドの本文は移動前のdot_editor.pyと同じ]
# }
class FilesMixin:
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
