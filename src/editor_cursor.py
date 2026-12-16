"""CursorMixin を持つ、PixelEditor の一部（キャンバスのクリックとセルカーソルの移動・描画・表示範囲への追従を受け持つ）。"""

from canvas_cursor import cell_bounds, scroll_offset


# {
#   責務: [キャンバスのクリックとセルカーソルの移動・描画・表示範囲への追従を受け持つ]
#   フィールド: [なし。PixelEditorの属性を使う]
#   補足: [PixelEditorへ継承させる部品。メソッドの本文は移動前のdot_editor.pyと同じ]
# }
class CursorMixin:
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
