"""DocumentMixin を持つ、PixelEditor の一部（作品の解像度・セルの分割と統合・作品サイズの変更を受け持つ）。"""

from tkinter import messagebox, simpledialog


from pixel_backend import PixelCanvas
from resolution_field import halved_resolution


# {
#   責務: [作品の解像度・セルの分割と統合・作品サイズの変更を受け持つ]
#   フィールド: [なし。PixelEditorの属性を使う]
#   補足: [PixelEditorへ継承させる部品。メソッドの本文は移動前のdot_editor.pyと同じ]
# }
class DocumentMixin:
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
