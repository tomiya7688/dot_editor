"""PaintingMixin を持つ、PixelEditor の一部（描画ツールの選択と、キャンバス上の描画・塗りつぶし・中ボタン移動を受け持つ）。"""

import tkinter as tk


# {
#   責務: [描画ツールの選択と、キャンバス上の描画・塗りつぶし・中ボタン移動を受け持つ]
#   フィールド: [なし。PixelEditorの属性を使う]
#   補足: [PixelEditorへ継承させる部品。メソッドの本文は移動前のdot_editor.pyと同じ]
# }
class PaintingMixin:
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
    #   責務: [activate_fill: 塗りつぶしツールを選択する]
    #   処理: [共通ツール切替処理へfillを渡す]
    #   引数: []
    #   戻り値: [なし。ツール状態とボタン表示を更新する]
    # }
    def activate_fill(self):
        self.set_tool("fill")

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
            self.set_current_color(self.commands.sample(x, y, child=child)[:3])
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
