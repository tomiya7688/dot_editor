"""Check that pen input (contact, move, release, hover) matches the left mouse button (real Tk window, xvfb-run for headless runs)."""

import tkinter as tk
import unittest

from dot_editor import PixelEditor


RED = (255, 0, 0)


# {
#   責務: [event_at: 論理セルの中心に当たるTkイベント座標を求める（実際の表示位置から逆算する）]
#   処理: [
#     1: 表示倍率と表示領域から、画像の左上位置と1セルの幅を求める（paint_pixelと同じ式）
#     2: キャンバス座標の表示位置の補正を引き、セル中心のウィンドウ上の座標を返す
#   ]
#   引数: [editor: 実際のキャンバスを持つ編集部, cell_x: 横の論理セル, cell_y: 縦の論理セル]
#   戻り値: [(x, y)のウィンドウ座標]
# }
def event_at(editor, cell_x, cell_y):
    shape = (
        round(editor.canvas_width * editor.zoom_factor),
        round(editor.canvas_height * editor.zoom_factor),
    )
    origin_x, origin_y = editor.image_origin(*editor.viewport_size(), *shape)
    cell_w = shape[0] / editor.num_pixels_x
    cell_h = shape[1] / editor.num_pixels_y
    shift_x = editor.canvas.canvasx(0)
    shift_y = editor.canvas.canvasy(0)
    x = origin_x + (cell_x + 0.5) * cell_w - shift_x
    y = origin_y + (cell_y + 0.5) * cell_h - shift_y
    return round(x), round(y)


# {
#   責務: [PenInputTests: ペンの接触・移動・離す・ホバーが左ボタンと同じ結果になることを検証する]
#   フィールド: [root: 検査用のTkルート, editor: 実際のキャンバスを持つ編集部]
# }
class PenInputTests(unittest.TestCase):
    # {
    #   責務: [setUp: 実際のTk窓の編集部を用意し、描く色を赤にする]
    #   処理: [
    #     1: Tkを開けなければテストを飛ばす
    #     2: 編集部を作り、表示を確定させてから描く色を赤にする
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし。後始末はtearDownで行う]
    # }
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tkを開けません: {error}")
        self.addCleanup(self.root.destroy)
        self.editor = PixelEditor(self.root)
        self.root.update()
        self.editor.set_current_color(RED)

    # {
    #   責務: [test_pen_drag_is_one_undo_step_like_mouse: 接触・移動・離すが左ボタンのドラッグと同じく1回の取り消しになることを検証する]
    #   処理: [
    #     1: 押して2セルへ動かし、離す前は履歴が増えていないことを確認する
    #     2: 離すと履歴が1件になり、通ったセルが赤く塗られ、取り消しで元に戻ることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_pen_drag_is_one_undo_step_like_mouse(self):
        editor = self.editor
        canvas = editor.canvas
        first, second = event_at(editor, 0, 0), event_at(editor, 1, 0)
        canvas.event_generate("<Button-1>", x=first[0], y=first[1])
        canvas.event_generate("<B1-Motion>", x=second[0], y=second[1])
        self.root.update()
        self.assertEqual(len(editor.history), 0)
        canvas.event_generate("<ButtonRelease-1>", x=second[0], y=second[1])
        self.root.update()
        self.assertEqual(len(editor.history), 1)
        self.assertEqual(editor.commands.sample(0, 0)[:3], RED)
        self.assertEqual(editor.commands.sample(1, 0)[:3], RED)
        editor.undo()
        self.assertNotEqual(editor.commands.sample(0, 0)[:3], RED)
        self.assertNotEqual(editor.commands.sample(1, 0)[:3], RED)

    # {
    #   責務: [test_pen_touch_outside_image_is_ignored: キャンバスの画像の外での接触は、既存のマウスと同じく何もしないことを検証する]
    #   処理: [
    #     1: 画像の外の位置で左ボタンを押して離す
    #     2: 作品も履歴も変わらないことを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_pen_touch_outside_image_is_ignored(self):
        editor = self.editor
        canvas = editor.canvas
        canvas.event_generate("<Button-1>", x=2, y=2)
        canvas.event_generate("<ButtonRelease-1>", x=2, y=2)
        self.root.update()
        self.assertEqual(len(editor.history), 0)
        self.assertNotEqual(editor.commands.sample(0, 0)[:3], RED)

    # {
    #   責務: [test_hover_shows_frame_without_editing: 接触していない移動で枠が出て、選択と作品は変わらないことを検証する]
    #   処理: [
    #     1: 画像内の位置へ動かすと、その位置を含む枠が2本描かれ、選択と履歴は変わらないことを確認する
    #     2: 画像の外へ動かすと枠が消え、キャンバスから出ると消えたままになることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致なら失敗]
    # }
    def test_hover_shows_frame_without_editing(self):
        editor = self.editor
        canvas = editor.canvas
        x, y = event_at(editor, 1, 0)
        canvas.event_generate("<Motion>", x=x, y=y)
        self.root.update()
        items = canvas.find_withtag("hover")
        self.assertEqual(len(items), 2)
        left, top, right, bottom = canvas.coords(items[0])
        self.assertTrue(left <= x <= right and top <= y <= bottom)
        self.assertIsNone(editor.selected_cell)
        self.assertEqual(len(editor.history), 0)
        self.assertNotEqual(editor.commands.sample(1, 0)[:3], RED)

        canvas.event_generate("<Motion>", x=2, y=2)
        self.root.update()
        self.assertEqual(canvas.find_withtag("hover"), ())

        canvas.event_generate("<Motion>", x=x, y=y)
        self.root.update()
        self.assertEqual(len(canvas.find_withtag("hover")), 2)
        canvas.event_generate("<Leave>", x=x, y=y)
        self.root.update()
        self.assertEqual(canvas.find_withtag("hover"), ())


if __name__ == "__main__":
    unittest.main()
