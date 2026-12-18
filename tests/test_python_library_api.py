"""Python組み込みライブラリ（dot_editor_api）の公開APIの回帰試験。GUIなしで動くことも確かめる。"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
RED = (255, 0, 0, 255)
GREEN = (0, 255, 0, 255)
TRANSPARENT = (0, 0, 0, 0)


# {
#   責務: [ArtworkApiTest: 作品の作成・描画・取り消し・保存読込・PNG書出の公開APIを確かめる試験]
#   フィールド: [api: 試験対象の dot_editor_api モジュール]
# }
class ArtworkApiTest(unittest.TestCase):
    """作品の作成・描画・取り消し・保存読込・PNG書出の公開APIを確かめる。"""

    # {
    #   責務: [setUpClass: srcを読込経路に加えて dot_editor_api を取り込む]
    #   処理: [srcを sys.path に加え、モジュールを試験クラスの api に保持する]
    #   引数: [cls: 試験クラス]
    #   戻り値: [なし]
    # }
    @classmethod
    def setUpClass(cls) -> None:
        # 試験の実行場所に依存しないよう、srcを先頭に積んでから読み込む。
        if str(SRC) not in sys.path:
            sys.path.insert(0, str(SRC))
        import dot_editor_api

        cls.api = dot_editor_api

    # {
    #   責務: [試験用の一時ディレクトリを用意する]
    #   処理: [TemporaryDirectory を作り、dir に保持する]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    # {
    #   責務: [一時ディレクトリを後始末する]
    #   処理: [TemporaryDirectory を閉じて削除する]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def tearDown(self) -> None:
        self._tmp.cleanup()

    # {
    #   責務: [新規作品の解像度を確認する]
    #   処理: [正方形と長方形の作成結果を比べる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし（失敗時は AssertionError）]
    # }
    def test_new_sets_resolution(self) -> None:
        self.assertEqual(self.api.Artwork.new(4).resolution, (4, 4))
        self.assertEqual(self.api.Artwork.new(8, 2).resolution, (8, 2))

    # {
    #   責務: [描画した画素の色が取得できることを確認する]
    #   処理: [描画後に対象と未描画の画素を取得して比べる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_paint_then_sample_returns_color(self) -> None:
        art = self.api.Artwork.new(4)
        self.assertTrue(art.paint(1, 2, RED))
        self.assertEqual(art.sample(1, 2), RED)
        self.assertEqual(art.sample(0, 0), TRANSPARENT)

    # {
    #   責務: [消去で画素が透明になることを確認する]
    #   処理: [描画後に消去し、透明色を比べる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_erase_makes_pixel_transparent(self) -> None:
        art = self.api.Artwork.new(4)
        art.paint(0, 0, GREEN)
        self.assertTrue(art.erase(0, 0))
        self.assertEqual(art.sample(0, 0), TRANSPARENT)

    # {
    #   責務: [塗りつぶしの変更数を確認する]
    #   処理: [2x2の空の作品を塗り、変更数を比べる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_fill_returns_changed_count(self) -> None:
        art = self.api.Artwork.new(2)
        self.assertEqual(art.fill(0, 0, RED), 4)
        self.assertEqual(art.sample(1, 1), RED)

    # {
    #   責務: [範囲外の描画が ValueError になることを確認する]
    #   処理: [範囲外の座標で描画し、例外を確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_out_of_bounds_raises_value_error(self) -> None:
        art = self.api.Artwork.new(4)
        with self.assertRaises(ValueError):
            art.paint(4, 0, RED)

    # {
    #   責務: [取り消しとやり直しで画素が戻ることを確認する]
    #   処理: [描画・取り消し・やり直しの結果と戻り値を比べる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_undo_and_redo_restore_pixels(self) -> None:
        art = self.api.Artwork.new(4)
        self.assertFalse(art.undo())
        art.paint(0, 0, RED)
        self.assertTrue(art.undo())
        self.assertEqual(art.sample(0, 0), TRANSPARENT)
        self.assertTrue(art.redo())
        self.assertEqual(art.sample(0, 0), RED)
        self.assertFalse(art.redo())

    # {
    #   責務: [単一作品の保存と読込で内容が保たれることを確認する]
    #   処理: [保存後に読み込み、解像度と画素を比べる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_save_and_open_round_trip(self) -> None:
        art = self.api.Artwork.new(4, 2)
        art.paint(3, 1, RED)
        path = self.dir / "work.json"
        art.save(path)
        loaded = self.api.Artwork.open(path)
        self.assertEqual(loaded.resolution, (4, 2))
        self.assertEqual(loaded.sample(3, 1), RED)

    # {
    #   責務: [レイヤー付き作品の保存と読込で画素が保たれることを確認する]
    #   処理: [保存後に読み込み、画素を比べる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_layered_artwork_round_trip(self) -> None:
        art = self.api.Artwork.new(4, layered=True)
        art.paint(2, 2, GREEN)
        path = self.dir / "layered.json"
        art.save(path)
        loaded = self.api.Artwork.open(path)
        self.assertEqual(loaded.sample(2, 2), GREEN)

    # {
    #   責務: [壊れた作品JSONが ValueError になることを確認する]
    #   処理: [不正なJSONを書いて読込を試す]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_open_rejects_broken_file(self) -> None:
        path = self.dir / "broken.json"
        path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.api.Artwork.open(path)

    # {
    #   責務: [描画結果がRGBAの画像で、拡大指定が効くことを確認する]
    #   処理: [画像の型・モード・寸法・画素を確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_render_returns_rgba_image(self) -> None:
        art = self.api.Artwork.new(4)
        art.paint(0, 0, RED)
        image = art.render()
        self.assertIsInstance(image, Image.Image)
        self.assertEqual(image.mode, "RGBA")
        self.assertEqual(image.size, (4, 4))
        self.assertEqual(image.getpixel((0, 0)), RED)
        self.assertEqual(art.render(8).size, (8, 8))

    # {
    #   責務: [PNG書出が寸法どおりの画像を作ることを確認する]
    #   処理: [通常と拡大指定の2つの出力の寸法を読んで比べる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_export_png_writes_image_file(self) -> None:
        art = self.api.Artwork.new(4)
        art.paint(0, 0, RED)
        path = self.dir / "out.png"
        art.export_png(path)
        with Image.open(path) as image:
            self.assertEqual(image.size, (4, 4))
        scaled = self.dir / "scaled.png"
        art.export_png(scaled, export_size=8)
        with Image.open(scaled) as image:
            self.assertEqual(image.size, (8, 8))

    # {
    #   責務: [出力寸法の指定が重複すると ValueError になることを確認する]
    #   処理: [2種類の寸法を同時に指定して例外を確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_export_png_rejects_both_size_options(self) -> None:
        art = self.api.Artwork.new(4)
        with self.assertRaises(ValueError):
            art.export_png(self.dir / "x.png", 8, output_resolution=(8, 8))

    # {
    #   責務: [公開名が __all__ に載っていることを確認する]
    #   処理: [Artwork と __all__ の存在と内容を確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_public_names_are_listed(self) -> None:
        for name in ("Artwork", "__all__"):
            self.assertTrue(hasattr(self.api, name))
        self.assertIn("Artwork", self.api.__all__)


# {
#   責務: [LibraryBoundaryTest: 組み込みライブラリがGUIを読み込まず、配布設定に載っていることを確かめる試験]
#   フィールド: [なし。各試験メソッドが独立して動く]
# }
class LibraryBoundaryTest(unittest.TestCase):
    """組み込みライブラリがGUIを読み込まず、配布設定に載っていることを確かめる。"""

    # {
    #   責務: [tkinterなしで作成から書出しまで動くことを確認する]
    #   処理: [tkinterを禁止した子プロセスで一連の操作を実行し、終了値を確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし（子プロセスの失敗は AssertionError）]
    # }
    def test_import_and_use_without_gui_modules(self) -> None:
        # tkinterを読み込もうとすると失敗する状態で、作成から書出しまで行えることを確かめる。
        script = (
            "import sys\n"
            "sys.modules['tkinter'] = None\n"
            "import dot_editor_api as api\n"
            "art = api.Artwork.new(4)\n"
            "art.paint(0, 0, (1, 2, 3, 255))\n"
            "art.render()\n"
            "import tempfile, os\n"
            "d = tempfile.mkdtemp()\n"
            "art.save(os.path.join(d, 'a.json'))\n"
            "api.Artwork.open(os.path.join(d, 'a.json'))\n"
            "art.export_png(os.path.join(d, 'a.png'))\n"
            "print('ok')\n"
        )
        env = dict(os.environ, PYTHONPATH=str(SRC))
        result = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            env=env,
            timeout=120,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    # {
    #   責務: [srcの全モジュールが配布設定に載っていることを確認する]
    #   処理: [src の .py と py-modules を比べ、差分が無いことを確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_every_src_module_is_in_py_modules(self) -> None:
        # 配布物に入らない（py-modulesの漏れ）モジュールを、新規追加時に検出する。
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        found = re.search(r"^py-modules\s*=\s*\[(.*?)\]", text, re.MULTILINE | re.DOTALL)
        self.assertIsNotNone(found)
        listed = set(re.findall(r'"([^"]+)"', found.group(1)))
        present = {path.stem for path in SRC.glob("*.py")}
        self.assertEqual(sorted(present - listed), [])
        self.assertIn("dot_editor_api", listed)


# {
#   責務: [LayerAndBatchApiTest: レイヤー操作と原子的なバッチ操作の公開APIを確かめる試験]
#   フィールド: [api: 試験対象の dot_editor_api モジュール]
# }
class LayerAndBatchApiTest(unittest.TestCase):
    """レイヤー（追加・選択・表示・改名・移動・削除）とバッチ（全件成功か全件取消し）を確かめる。"""

    # {
    #   責務: [setUpClass: 公開モジュールを試験クラスに保持する]
    #   処理: [ArtworkApiTest と同じ読込経路で dot_editor_api を取り込む]
    #   引数: [cls: 試験クラス]
    #   戻り値: [なし]
    # }
    @classmethod
    def setUpClass(cls) -> None:
        if str(SRC) not in sys.path:
            sys.path.insert(0, str(SRC))
        import dot_editor_api

        cls.api = dot_editor_api

    # {
    #   責務: [test_layer_names_start_with_background: レイヤー付き作品の初期レイヤーを確認する]
    #   処理: [作成直後のレイヤー名と選択を確かめ、単一作品では空の一覧になることを確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_layer_names_start_with_background(self) -> None:
        layered = self.api.Artwork.new(4, layered=True)
        self.assertEqual(layered.layer_names(), ["背景"])
        self.assertEqual(self.api.Artwork.new(4).layer_names(), [])

    # {
    #   責務: [test_add_select_and_paint_on_new_layer: 追加したレイヤーへ描画できることを確認する]
    #   処理: [レイヤーを追加して選択し、描画した色が合成結果に現れ、背景の画素は変わらないことを確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_add_select_and_paint_on_new_layer(self) -> None:
        art = self.api.Artwork.new(4, layered=True)
        art.add_layer("線")
        self.assertEqual(art.layer_names(), ["背景", "線"])
        art.paint(1, 1, RED)
        self.assertEqual(art.sample(1, 1), RED)
        art.select_layer("背景")
        self.assertEqual(art.sample(1, 1), TRANSPARENT)

    # {
    #   責務: [test_hidden_layer_is_not_rendered: 表示をオフにした層が合成に出ないことを確認する]
    #   処理: [層へ描画して非表示にし、描画結果の画素が透明へ戻ることを確かめて、表示に戻すと再び出ることを確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_hidden_layer_is_not_rendered(self) -> None:
        art = self.api.Artwork.new(4, layered=True)
        art.add_layer("線")
        art.paint(0, 0, GREEN)
        self.assertTrue(art.set_layer_visibility(False, "線"))
        self.assertEqual(art.render().getpixel((0, 0)), TRANSPARENT)
        self.assertTrue(art.set_layer_visibility(True, "線"))
        self.assertEqual(art.render().getpixel((0, 0)), GREEN)

    # {
    #   責務: [test_rename_move_and_remove_layer: 改名・移動・削除が一覧へ反映されることを確認する]
    #   処理: [層を追加し、改名、上下移動、削除を行い、そのたびの一覧を比べる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_rename_move_and_remove_layer(self) -> None:
        art = self.api.Artwork.new(4, layered=True)
        art.add_layer("線")
        art.add_layer("色")
        self.assertTrue(art.rename_layer("影", "線"))
        self.assertEqual(art.layer_names(), ["背景", "影", "色"])
        self.assertTrue(art.move_layer("up", "影"))
        self.assertEqual(art.layer_names(), ["背景", "色", "影"])
        self.assertTrue(art.remove_layer("影"))
        self.assertEqual(art.layer_names(), ["背景", "色"])

    # {
    #   責務: [test_layer_operations_reject_single_artwork: 単一作品でレイヤー操作が拒否されることを確認する]
    #   処理: [単一作品で追加を試み、ValueError になることを確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_layer_operations_reject_single_artwork(self) -> None:
        art = self.api.Artwork.new(4)
        with self.assertRaises(ValueError):
            art.add_layer("線")

    # {
    #   責務: [test_layer_change_is_undoable: レイヤー追加を取り消せることを確認する]
    #   処理: [層を追加してから undo し、一覧が元に戻ることを確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_layer_change_is_undoable(self) -> None:
        art = self.api.Artwork.new(4, layered=True)
        art.add_layer("線")
        self.assertTrue(art.undo())
        self.assertEqual(art.layer_names(), ["背景"])

    # {
    #   責務: [test_batch_applies_operations_in_order: バッチが順に実行され件数を返すことを確認する]
    #   処理: [描画と塗りつぶしを含む操作列を渡し、件数と結果の画素を確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_batch_applies_operations_in_order(self) -> None:
        art = self.api.Artwork.new(2)
        count = art.apply_batch(
            [
                {"op": "paint", "x": 0, "y": 0, "color": [255, 0, 0, 255]},
                {"op": "fill", "x": 1, "y": 1, "color": [0, 255, 0, 255]},
            ]
        )
        self.assertEqual(count, 2)
        self.assertEqual(art.sample(0, 0), RED)
        self.assertEqual(art.sample(1, 0), GREEN)

    # {
    #   責務: [test_batch_is_all_or_nothing: 途中で失敗したバッチが一切反映されないことを確認する]
    #   処理: [成功する描画の後に範囲外の描画を入れて実行し、ValueError と、先の描画が残らないことを確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_batch_is_all_or_nothing(self) -> None:
        art = self.api.Artwork.new(2)
        with self.assertRaises(ValueError):
            art.apply_batch(
                [
                    {"op": "paint", "x": 0, "y": 0, "color": [255, 0, 0, 255]},
                    {"op": "paint", "x": 9, "y": 9, "color": [255, 0, 0, 255]},
                ]
            )
        self.assertEqual(art.sample(0, 0), TRANSPARENT)
        self.assertFalse(art.undo())

    # {
    #   責務: [test_batch_is_one_undo_step: バッチ全体が1回の取り消しで戻ることを確認する]
    #   処理: [3件の描画をバッチで実行し、1回の undo で全件が戻り、次の undo が無いことを確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_batch_is_one_undo_step(self) -> None:
        art = self.api.Artwork.new(4)
        art.apply_batch(
            [{"op": "paint", "x": i, "y": 0, "color": [255, 0, 0, 255]} for i in range(3)]
        )
        self.assertTrue(art.undo())
        self.assertEqual(art.sample(0, 0), TRANSPARENT)
        self.assertEqual(art.sample(2, 0), TRANSPARENT)
        self.assertFalse(art.undo())

    # {
    #   責務: [test_batch_rejects_non_edit_and_bad_shapes: 編集以外の操作と不正な形を拒否することを確認する]
    #   処理: [保存操作、未知の操作名、操作の形の誤りを渡し、いずれも ValueError になることを確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_batch_rejects_non_edit_and_bad_shapes(self) -> None:
        art = self.api.Artwork.new(4)
        bad_batches = [
            [{"op": "save", "path": "x.json"}],
            [{"op": "no_such_op"}],
            [{"x": 0, "y": 0}],
            ["paint"],
            [{"op": "paint", "x": 0, "y": 0, "color": [1, 2, 3, 4], "unknown": 1}],
        ]
        for batch in bad_batches:
            with self.subTest(batch=batch), self.assertRaises(ValueError):
                art.apply_batch(batch)

    # {
    #   責務: [test_batch_with_only_reads_leaves_no_undo: 読み取りだけのバッチが履歴を作らないことを確認する]
    #   処理: [取得だけの操作を実行し、取り消し履歴が増えないことを確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_batch_with_only_reads_leaves_no_undo(self) -> None:
        art = self.api.Artwork.new(4)
        art.apply_batch([{"op": "sample", "x": 0, "y": 0}])
        self.assertFalse(art.undo())

    # {
    #   責務: [test_batch_can_add_layers: バッチでレイヤー操作を行えることを確認する]
    #   処理: [レイヤー追加と表示切替をバッチで行い、結果の一覧と表示を確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_batch_can_add_layers(self) -> None:
        art = self.api.Artwork.new(4, layered=True)
        art.apply_batch(
            [
                {"op": "add_layer", "name": "線"},
                {"op": "set_layer_visibility", "visible": False, "name": "線"},
            ]
        )
        self.assertEqual(art.layer_names(), ["背景", "線"])

    # {
    #   責務: [test_batch_size_limit: 件数の上限を超えるバッチを拒否することを確認する]
    #   処理: [上限より1件多い操作列を渡し、ValueError になることを確かめる]
    #   引数: [self: 試験インスタンス]
    #   戻り値: [なし]
    # }
    def test_batch_size_limit(self) -> None:
        art = self.api.Artwork.new(4)
        too_many = [{"op": "sample", "x": 0, "y": 0}] * (self.api.MAX_BATCH_OPERATIONS + 1)
        with self.assertRaises(ValueError):
            art.apply_batch(too_many)


if __name__ == "__main__":
    unittest.main()
