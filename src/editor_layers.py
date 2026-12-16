"""LayersMixin を持つ、PixelEditor の一部（レイヤーの追加・削除・改名・並べ替え・表示切替を受け持つ）。"""

import tkinter as tk
from tkinter import simpledialog


# {
#   責務: [レイヤーの追加・削除・改名・並べ替え・表示切替を受け持つ]
#   フィールド: [なし。PixelEditorの属性を使う]
#   補足: [PixelEditorへ継承させる部品。メソッドの本文は移動前のdot_editor.pyと同じ]
# }
class LayersMixin:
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
