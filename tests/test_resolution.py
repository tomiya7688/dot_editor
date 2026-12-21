"""解像度変更・保存形式・CLI・GUIの非破壊性を検証する回帰テスト。"""

from __future__ import annotations

import copy
from fractions import Fraction
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from pixel_backend import PixelCanvas
from pixel_cli import load_project, save_project
from pixel_layers import LayeredPixelCanvas
import dot_art_png
import resolution_field
from resolution_field import ResolutionField, resolution
from tests.resolution_support import ResolutionSupportMixin


# {
#   責務: [ResolutionTests: 解像度変更・細部保持・保存互換の回帰動作を検証する]
#   フィールド: [なし、各テストが一時ファイル・Canvas・GUIモックを個別に作る]
# }
class ResolutionTests(ResolutionSupportMixin, unittest.TestCase):
    # {
    #   責務: [test_arbitrary_resolution_roundtrip: 正方形・長方形・細長い解像度を往復して原画を保つことを検証する]
    #   処理: [複数の解像度へ順に変更し、最終画像のバイト列と保存表現を変更前と比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、原画または保存情報が変化すればassertionで失敗する]
    # }
    def test_arbitrary_resolution_roundtrip(self):
        model, image = self.patterned()
        before = model.to_source()
        for shape in ((7, 7), (23, 17), (1, 31), (31, 1), (16, 16)):
            model.set_resolution(*shape)
        self.assertEqual(model.image.tobytes(), image.tobytes())
        self.assertEqual(model.to_source(), before)

    # {
    #   責務: [test_rectangular_roundtrip: 長方形Canvasの解像度往復で保存表現を保つことを検証する]
    #   処理: [23x17画像を複数の長方形グリッドへ変更して元解像度へ戻し、JSON相当の状態を比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、往復後の保存表現が変化すればassertionで失敗する]
    # }
    def test_rectangular_roundtrip(self):
        model, _ = self.patterned(23, 17)
        before = model.to_source()
        for shape in ((7, 5), (41, 13), (23, 17)):
            model.set_resolution(*shape)
        self.assertEqual(model.to_source(), before)

    # {
    #   責務: [test_downscale_without_data_loss: 1x1表示で標本化されない原画画素を保持することを検証する]
    #   処理: [元画素を1x1へ縮小して細部保持を確認し、16x16へ戻して元色を照合する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、未標本画素や保持フィールドが失われればassertionで失敗する]
    # }
    def test_downscale_without_data_loss(self):
        model = PixelCanvas(16)
        model.paint(0, 0, (255, 0, 0, 255))  # 1x1表示では標本化されない画素に赤色を置く。
        field = model.to_source()["retained_field"]
        model.set_resolution(1)
        self.assertEqual(model.sample(0, 0), (0, 0, 0, 0))
        self.assertTrue(model.has_detail)
        self.assertEqual(model.to_source()["retained_field"], field)
        model.set_resolution(16)
        self.assertEqual(model.sample(0, 0), (255, 0, 0, 255))

    # {
    #   責務: [test_fine_edits_on_unaligned_grid_survive_roundtrip: 23x17の非整列グリッドで行った編集を解像度往復後も保つことを検証する]
    #   処理: [右下セルをdiscard編集し、別解像度を経由して戻した後の保存表現と画素色を比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、非整列位置の編集が失われればassertionで失敗する]
    # }
    def test_fine_edits_on_unaligned_grid_survive_roundtrip(self):
        model, _ = self.patterned()
        model.set_resolution(23, 17)
        self.assertTrue(model.paint(22, 16, (23, 45, 67, 255), detail_policy="discard"))
        before = model.to_source()
        model.set_resolution(7)
        model.set_resolution(16)
        model.set_resolution(23, 17)
        self.assertEqual(model.to_source(), before)
        self.assertEqual(model.sample(22, 16), (23, 45, 67, 255))

    # {
    #   責務: [test_coarse_edit_preserves_detail: 粗いグリッドの親画素編集で対象内だけ色差分を加え細部を保つことを検証する]
    #   処理: [7x7上の1セルを編集後に16x16へ戻し、有理座標で対象内外を分類して全画素を照合する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、対象外画素または保持細部が変化すればassertionで失敗する]
    # }
    def test_coarse_edit_preserves_detail(self):
        model, original = self.patterned()
        model.set_resolution(7)
        base = model.sample(2, 3)
        replacement = (120, 130, 140, 200)
        delta = tuple(n - o for n, o in zip(replacement, base))
        self.assertTrue(model.paint(2, 3, replacement))
        self.assertEqual(model.sample(2, 3), replacement)
        self.assertTrue(model.has_detail_at(2, 3))
        model.set_resolution(16)
        for y in range(16):
            for x in range(16):
                inside = (
                    2 <= Fraction(2 * x + 1, 32) * 7 < 3 and 3 <= Fraction(2 * y + 1, 32) * 7 < 4
                )
                expected = original.getpixel((x, y))
                if inside:
                    expected = tuple(c + d for c, d in zip(expected, delta))
                self.assertEqual(model.sample(x, y), expected, (x, y))

    # {
    #   責務: [test_coarse_edit_retains_unclipped_samples: 保存再読込と連続編集後も未クリップの元画素値を保持することを検証する]
    #   処理: [粗い解像度で色差分を加えJSON往復した後に再編集し、元解像度上の複数標本値を照合する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、差分の累積や未クリップ値が誤ればassertionで失敗する]
    # }
    def test_coarse_edit_retains_unclipped_samples(self):
        image = Image.new("RGBA", (16, 16))
        image.putdata([(240 + x, 80 + y, 100, 255) for y in range(16) for x in range(16)])
        model = PixelCanvas(16)
        model.import_image(image)
        model.set_resolution(7)
        anchor = model.sample(1, 1)
        model.paint(1, 1, (255, 100, 120, 255))
        model = PixelCanvas.from_source(model.to_source())
        model.paint(1, 1, (200, 100, 120, 255))
        self.assertEqual(model.sample(1, 1), (200, 100, 120, 255))
        model.set_resolution(16)
        for x in (2, 3, 4):
            self.assertEqual(model.sample(x, 3)[0], image.getpixel((x, 3))[0] + 200 - anchor[0])

    # {
    #   責務: [test_coarse_edit_discards_detail: discard編集の範囲だけを粗い色へ置き換えることを検証する]
    #   処理: [7x7上の1セルをdiscard編集し16x16へ戻し、有理座標の対象内外で期待画素を比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、編集範囲や対象外原画が期待と異なればassertionで失敗する]
    # }
    def test_coarse_edit_discards_detail(self):
        model, original = self.patterned()
        model.set_resolution(7)
        replacement = (23, 45, 67, 255)
        model.paint(1, 1, replacement, detail_policy="discard")
        self.assertFalse(model.has_detail_at(1, 1))
        model.set_resolution(16)
        for y in range(16):
            for x in range(16):
                inside = (
                    1 <= Fraction(2 * x + 1, 32) * 7 < 2 and 1 <= Fraction(2 * y + 1, 32) * 7 < 2
                )
                self.assertEqual(
                    model.sample(x, y), replacement if inside else original.getpixel((x, y))
                )

    # {
    #   責務: [test_discard_detail_is_local: 矩形細部破棄が対象範囲だけに作用することを検証する]
    #   処理: [高解像度の前後画像を作り、2x1セル範囲内は粗い画像、範囲外は編集前画像と比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、対象範囲外に差があればassertionで失敗する]
    # }
    def test_discard_detail_is_local(self):
        model, _ = self.patterned()
        model.set_resolution(7)
        reference = model.render_resolution(79, 53)
        coarse = model.image
        self.assertEqual(model.discard_detail(1, 2, 2, 1), 2)
        result = model.render_resolution(79, 53)
        for y in range(53):
            for x in range(79):
                gx, gy = Fraction(2 * x + 1, 2 * 79) * 7, Fraction(2 * y + 1, 2 * 53) * 7
                expected = (
                    coarse.getpixel((int(gx), int(gy)))
                    if 1 <= gx < 3 and 2 <= gy < 3
                    else reference.getpixel((x, y))
                )
                self.assertEqual(result.getpixel((x, y)), expected)

    # {
    #   責務: [test_undo_restores_discarded_detail: 細部破棄をUndo/Redoで復元し再破棄がno-opになることを検証する]
    #   処理: [破棄前後の保存状態を記録しUndo/Redo結果と2回目の破棄件数を照合する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、履歴または再実行結果が期待と異なればassertionで失敗する]
    # }
    def test_undo_restores_discarded_detail(self):
        model, _ = self.patterned()
        model.set_resolution(7)
        before = model.to_source()
        model.discard_detail(1, 1, 2, 2)
        after = model.to_source()
        self.assertNotEqual(before, after)
        self.assertTrue(model.undo())
        self.assertEqual(model.to_source(), before)
        self.assertTrue(model.redo())
        self.assertEqual(model.to_source(), after)
        self.assertEqual(model.discard_detail(1, 1, 2, 2), 0)

    # {
    #   責務: [test_global_discard_is_explicit_and_undoable: 解像度変更時に明示したglobal discardと二段階Undoを検証する]
    #   処理: [細部付きCanvasをdiscard縮小して情報消失を確認し、二度Undoして元状態へ戻す]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、discard範囲またはUndo結果が異なればassertionで失敗する]
    # }
    def test_global_discard_is_explicit_and_undoable(self):
        model, image = self.patterned()
        before = model.to_source()
        model.set_resolution(7, detail_policy="discard")
        self.assertFalse(model.has_detail)
        self.assertEqual(model.retained_resolution, (7, 7))
        model.set_resolution(16)
        self.assertNotEqual(model.image.tobytes(), image.tobytes())
        self.assertTrue(model.undo())
        self.assertTrue(model.undo())
        self.assertEqual(model.to_source(), before)

    # {
    #   責務: [test_split_collapse_global_roundtrip: 展開・折りたたみ双方で子画素を異なる解像度往復後も保つことを検証する]
    #   処理: [expanded状態ごとに親子を編集し、グリッド変更とJSON往復後の保存状態・半透明子色を比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、分割状態または子画素色が変化すればassertionで失敗する]
    # }
    def test_split_collapse_global_roundtrip(self):
        for expanded in (False, True):
            with self.subTest(expanded=expanded):
                model = PixelCanvas(4)
                model.paint(1, 1, (255, 0, 0, 255))
                model.split_cell(1, 1)
                model.paint(1, 1, (0, 0, 255, 128), child=(1, 0))
                model.paint(1, 1, (0, 255, 0, 255))
                if not expanded:
                    model.collapse_cell(1, 1)
                before = model.to_source()
                model.set_resolution(7, 3)
                model.set_resolution(23, 17)
                model = PixelCanvas.from_source(model.to_source())
                model.set_resolution(4)
                self.assertEqual(model.to_source(), before)
                self.assertEqual(model.sample(1, 1, (1, 0)), (0, 0, 255, 128))

    # {
    #   責務: [test_split_at_another_grid_restores_its_own_metadata: 別グリッド上の分割編集を元グリッドで正確に復元することを検証する]
    #   処理: [7x7上で分割・子画素編集後に23x17を経由し、7x7へ戻した保存表現を比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、グリッド固有メタデータが変化すればassertionで失敗する]
    # }
    def test_split_at_another_grid_restores_its_own_metadata(self):
        model, _ = self.patterned()
        model.set_resolution(7)
        model.split_cell(3, 2)
        model.paint(3, 2, (12, 34, 56, 255), child=(1, 0), detail_policy="discard")
        before = model.to_source()
        model.set_resolution(23, 17)
        model.set_resolution(7)
        self.assertEqual(model.to_source(), before)

    # {
    #   責務: [test_save_load_preserves_resolution_history: 解像度変更履歴を保存・再読込後に原画へ戻せることを検証する]
    #   処理: [7x7・23x17へ変更したCanvasを保存・再読込し、16x16へ戻した画像を元画像と比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、保存後の原画が一致しなければassertionで失敗する]
    # }
    def test_save_load_preserves_resolution_history(self):
        model, image = self.patterned()
        model.set_resolution(7)
        model.set_resolution(23, 17)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "p.json"
            save_project(model, p)
            restored = load_project(p)
            restored.set_resolution(16)
            self.assertEqual(restored.image.tobytes(), image.tobytes())

    # {
    #   責務: [test_layer_resolution_change_is_atomic_and_undoable: レイヤー一括解像度変更の原子性・履歴・active layerを検証する]
    #   処理: [背景と人物を編集して解像度を変更し、全レイヤー寸法・選択状態・Undo/Redo・元解像度を照合する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、一部レイヤーや履歴だけが変化すればassertionで失敗する]
    # }
    def test_layer_resolution_change_is_atomic_and_undoable(self):
        layers = LayeredPixelCanvas(16)
        layers.paint(1, 1, (12, 34, 56, 255))
        layers.add_layer("人物")
        layers.paint(14, 13, (23, 45, 67, 128))
        before = layers.to_source()
        layers.set_resolution(23, 17)
        self.assertEqual({c.resolution for c in layers.layers.values()}, {(23, 17)})
        self.assertEqual(layers.active_layer, "人物")
        self.assertTrue(layers.undo())
        self.assertEqual(layers.to_source(), before)
        self.assertTrue(layers.redo())
        self.assertEqual(layers.resolution, (23, 17))
        layers.set_resolution(16)
        self.assertEqual(layers.to_source(), before)

    # {
    #   責務: [test_failed_layer_resize_keeps_all_layers_and_history: レイヤー変更途中の例外で全レイヤーと履歴を保つことを検証する]
    #   処理: [2回目のCanvas解像度変更を例外化し、失敗後の保存状態と履歴件数を変更前と比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、部分的なレイヤー更新や履歴変更があればassertionで失敗する]
    # }
    def test_failed_layer_resize_keeps_all_layers_and_history(self):
        layers = LayeredPixelCanvas(16)
        layers.add_layer("人物")
        before = layers.to_source()
        history = len(layers._history)
        original = PixelCanvas.set_resolution
        calls = 0

        # {
        #   責務: [fail_second: 2回目のPixelCanvas解像度変更だけを予算超過例外にする]
        #   処理: [呼出回数を数え、2回目はValueErrorを送出し、それ以外は元の処理へ委譲する]
        #   引数: [canvas: 解像度変更対象、args: 位置引数列、kwargs: キーワード引数辞書]
        #   戻り値: [元処理が返す結果、または2回目の呼出時のValueError]
        # }
        def fail_second(canvas, *args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise ValueError("simulated allocation limit")
            return original(canvas, *args, **kwargs)

        with patch.object(PixelCanvas, "set_resolution", fail_second):
            with self.assertRaises(ValueError):
                layers.set_resolution(7, detail_policy="discard")
        self.assertEqual(layers.to_source(), before)
        self.assertEqual(len(layers._history), history)

    # {
    #   責務: [test_discard_is_local_to_active_layer: 細部破棄がアクティブレイヤー内だけに作用することを検証する]
    #   処理: [背景と人物へ画像を読み込んで解像度を変更し、人物側を破棄した後の背景保存状態を比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、非アクティブレイヤーが変化すればassertionで失敗する]
    # }
    def test_discard_is_local_to_active_layer(self):
        layers = LayeredPixelCanvas(16)
        layers.layers["背景"] = self.patterned()[0]
        layers.add_layer("人物")
        layers.active.import_image(self.patterned()[1])
        layers.set_resolution(7)
        background = layers.layers["背景"].to_source()
        layers.discard_detail(1, 1)
        self.assertEqual(layers.layers["背景"].to_source(), background)

    # {
    #   責務: [test_invalid_resolution_leaves_history_and_future_unchanged: 不正解像度を拒否し画像・Undo・Redo履歴を保つことを検証する]
    #   処理: [型・寸法・安全上限が不正な入力を試し、状態と履歴を照合して同解像度指定のno-opも確認する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、拒否時にCanvasまたは履歴が変化すればassertionで失敗する]
    # }
    def test_invalid_resolution_leaves_history_and_future_unchanged(self):
        model, _ = self.patterned()
        model.paint(0, 0, (11, 22, 33, 255))
        model.undo()
        before = model.to_source()
        history, future = len(model._history), len(model._future)
        for dims in ((0, 1), (-1, 1), (True, 2), (3.0, 2), (8193, 1), (8192, 8192)):
            with self.subTest(dims=dims), self.assertRaises(ValueError):
                model.set_resolution(*dims)
        self.assertEqual(model.to_source(), before)
        self.assertEqual((len(model._history), len(model._future)), (history, future))
        self.assertFalse(model.set_resolution(16))
        self.assertEqual(len(model._future), future)

    # {
    #   責務: [test_same_resolution_discard_is_noop_and_keeps_redo: 同解像度のdiscard指定が変化なしとして履歴とRedoを残すことを検証する]
    #   処理: [画素を描いて1手戻し、同じ解像度のdiscardを単体Canvasと複数層で指定し、戻り値・履歴件数・Redo可否を確認する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、戻り値・履歴・Redoのいずれかが変化すればassertionで失敗する]
    # }
    def test_same_resolution_discard_is_noop_and_keeps_redo(self):
        model = PixelCanvas(16)
        model.paint(1, 1, (12, 34, 56, 255))
        model.paint(2, 2, (23, 45, 67, 255))
        model.undo()
        before = model.to_source()
        history, future = len(model._history), len(model._future)
        self.assertFalse(model.set_resolution(16, detail_policy="discard"))
        self.assertEqual(model.to_source(), before)
        self.assertEqual((len(model._history), len(model._future)), (history, future))
        self.assertTrue(model.redo())

        layers = LayeredPixelCanvas(16)
        layers.paint(1, 1, (12, 34, 56, 255))
        layers.paint(2, 2, (23, 45, 67, 255))
        layers.undo()
        before = layers.to_source()
        history, future = len(layers._history), len(layers._future)
        self.assertFalse(layers.set_resolution(16, detail_policy="discard"))
        self.assertEqual(layers.to_source(), before)
        self.assertEqual((len(layers._history), len(layers._future)), (history, future))
        self.assertTrue(layers.redo())

    # {
    #   責務: [test_safe_dimension_limit_is_not_a_preset_limit: 安全上限内の任意解像度をプリセット外でも受理することを検証する]
    #   処理: [正方形・長方形・極端な縦横比を含む寸法をCanvasへ渡し、解像度が一致することを確認する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、許可寸法が拒否または変換されればassertionで失敗する]
    # }
    def test_safe_dimension_limit_is_not_a_preset_limit(self):
        for dims in ((1, 1), (3, 5), (7, 7), (23, 17), (4096, 1), (1, 4096)):
            with self.subTest(dims=dims):
                self.assertEqual(PixelCanvas(*dims).resolution, dims)

    # {
    #   責務: [test_8k_boundary_table_matches_rust: 8K上限の判定表をRust版と同じ値で確認する]
    #   処理: [
    #     1: 8192×4050・7680×4320は受理し、8192×8192・7680×4321は総画素数で拒否されることを確認する,
    #     2: 辺の超過（8193×1）を拒否することを確認する,
    #     3: Python版の定数がドット絵PNG側と一致することを確認する
    #   ]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、判定が表と異なればassertionで失敗する]
    # }
    def test_8k_boundary_table_matches_rust(self):
        self.assertEqual(resolution(8192, 4050), (8192, 4050))
        self.assertEqual(resolution(7680, 4320), (7680, 4320))
        for dims in ((8192, 8192), (7680, 4321), (8193, 1)):
            with self.subTest(dims=dims), self.assertRaises(ValueError):
                resolution(*dims)
        self.assertEqual(resolution_field.MAX_DIMENSION, 8192)
        self.assertEqual(resolution_field.MAX_PIXELS, 33_177_600)
        self.assertEqual(resolution_field.MAX_STORED_PIXELS, 33_177_600)
        self.assertEqual(dot_art_png.MAX_DIMENSION, resolution_field.MAX_DIMENSION)
        self.assertEqual(dot_art_png.MAX_PIXELS, resolution_field.MAX_PIXELS)

    # {
    #   責務: [test_rgba_roundtrip_including_hidden_transparent_rgb: 透明画素内RGBと部分アルファを含むRGBAデータの往復保持を検証する]
    #   処理: [異なるアルファ値で画素を編集し縮小・復元後の保存表現を元データと比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、透明画素RGBやアルファ値が失われればassertionで失敗する]
    # }
    def test_rgba_roundtrip_including_hidden_transparent_rgb(self):
        model = PixelCanvas(3, 2)
        for x, c in enumerate(((1, 2, 3, 0), (4, 5, 6, 128), (7, 8, 9, 255))):
            model.paint(x, 1, c)
        restored = PixelCanvas.from_source(model.to_source())
        restored.set_resolution(1)
        restored.set_resolution(3, 2)
        self.assertEqual(restored.to_source(), model.to_source())

    # {
    #   責務: [test_legacy_project_migrates_and_retains_children: 旧形式プロジェクトの移行後も折りたたみ子画素を保持することを検証する]
    #   処理: [旧JSONを読み込み解像度変更・新形式JSON往復を行い、折りたたみ状態と青い子画素を確認する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、旧形式の子画素または展開状態が失われればassertionで失敗する]
    # }
    def test_legacy_project_migrates_and_retains_children(self):
        old = {
            "canvas_size": 2,
            "pixels": [["#FF0000", None], [None, None]],
            "refined_cells": [
                {
                    "x": 0,
                    "y": 0,
                    "expanded": False,
                    "children": [["#FF0000", "#0000FF"], [None, "#FF0000"]],
                }
            ],
        }
        model = PixelCanvas.from_source(old)
        model.set_resolution(7, 3)
        model = PixelCanvas.from_source(model.to_source())
        model.set_resolution(2)
        self.assertFalse(model.is_split(0, 0))
        self.assertEqual(model.sample(0, 0, (1, 0)), (0, 0, 255, 255))

    # {
    #   責務: [test_invalid_v2_is_rejected: version 2形式の不正バージョン・寸法・画素・保持タイルを拒否することを検証する]
    #   処理: [正常な保存表現の複製へ各不正値を設定し、すべてPixelCanvas読込時にValueErrorとなることを確認する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、不正データのいずれかを受理すればassertionで失敗する]
    # }
    def test_invalid_v2_is_rejected(self):
        model, _ = self.patterned()
        source = model.to_source()
        variants = []
        value = copy.deepcopy(source)
        value["version"] = 99
        variants.append(value)
        value = copy.deepcopy(source)
        value["resolution"] = [True, 16]
        variants.append(value)
        value = copy.deepcopy(source)
        value["pixels"][0][0] = None
        variants.append(value)
        value = copy.deepcopy(source)
        value["retained_field"][0]["offset"][0] = 1_000_001
        variants.append(value)
        value = copy.deepcopy(source)
        value["retained_field"][0]["clip"][0] = [0, 0]
        variants.append(value)
        value = copy.deepcopy(source)
        value["retained_field"].append(value["retained_field"][0])
        variants.append(value)
        for value in variants:
            with self.subTest(value=value.get("version")), self.assertRaises(ValueError):
                PixelCanvas.from_source(value)

    # {
    #   責務: [test_overlapping_patches_with_equal_total_area_rejected: 総面積が一致しても重なる保持パッチを拒否することを検証する]
    #   処理: [保持タイルのclipとextentを重複形状に複製し、ResolutionField読込がValueErrorとなることを確認する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、重複タイルを受理すればassertionで失敗する]
    # }
    def test_overlapping_patches_with_equal_total_area_rejected(self):
        model = PixelCanvas(2)
        model.paint(0, 0, (1, 2, 3, 255))
        source = model.to_source()
        tile = copy.deepcopy(source["retained_field"][0])
        tile["clip"] = [[0, 1], [0, 1], [1, 1], [1, 2]]
        tile["extent"] = copy.deepcopy(tile["clip"])
        with self.assertRaises(ValueError):
            ResolutionField.from_source([tile, tile])
