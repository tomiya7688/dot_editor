"""解像度のCLI・GUI連携とフィールド制限の回帰テスト。"""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from pixel_backend import PixelCanvas
from pixel_cli import load_project, save_project
from pixel_layers import LayeredPixelCanvas
from resolution_field import ResolutionField
from tests.resolution_support import ResolutionSupportMixin, setUpModule, tearDownModule  # noqa: F401


# {
#   責務: [ResolutionFieldTests: CLI・GUI連携、表示・圧縮・フィールド制限の回帰動作を検証する]
#   フィールド: [なし、各テストが一時ファイル・Canvas・GUIモックを個別に作る]
# }
class ResolutionFieldTests(ResolutionSupportMixin, unittest.TestCase):
    # {
    #   責務: [test_cli_complete_non_interactive_scenario: CLIでの作成・編集・解像度変更・局所破棄・PNG出力を通しで検証する]
    #   処理: [レイヤー付き作品を一時作成して複数操作を行い、JSON標本・元解像度状態・指定サイズPNGを照合する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、CLIの編集結果または出力画像が期待と異なればassertionで失敗する]
    # }
    def test_cli_complete_non_interactive_scenario(self):
        with tempfile.TemporaryDirectory() as d:
            path, output = Path(d) / "art.json", Path(d) / "out.png"
            self.cli("new", "--size", 16, "--layered", "--output", path)
            for x, y, color in ((2, 2, "#FF0000"), (3, 3, "#0000FF"), (14, 14, "#00FF00")):
                self.cli("edit", "--project", path, "--paint", x, y, color)
            before = load_project(path).to_source()
            self.cli("edit", "--project", path, "--resolution", 7, 7)
            self.cli("edit", "--project", path, "--resolution", 23, 17)
            report = json.loads(self.cli("inspect", "--project", path).stdout)
            self.assertEqual(report["resolution"], [23, 17])
            self.cli("edit", "--project", path, "--resolution", 16, 16)
            self.assertEqual(load_project(path).to_source(), before)
            self.cli("edit", "--project", path, "--resolution", 7, 7)
            self.cli("edit", "--project", path, "--discard-detail", 1, 1)
            self.cli("edit", "--project", path, "--resolution", 16, 16)
            actual = load_project(path)
            self.assertEqual(actual.sample(2, 2), (0, 0, 255, 255))
            self.assertEqual(actual.sample(14, 14), (0, 255, 0, 255))
            self.cli("export", "--project", path, "--output", output, "--resolution", 23, 17)
            with Image.open(output) as image:
                self.assertEqual(image.size, (23, 17))
                self.assertEqual(image.tobytes(), actual.render_resolution(23, 17).tobytes())

    # {
    #   責務: [test_cli_preserve_and_discard_match_backend: CLIの親画素編集がpreserve/discard双方でバックエンドと一致することを検証する]
    #   処理: [各ポリシーの期待Canvasを直接編集し、CLI保存後の完全な保存表現を比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、CLIとバックエンドの結果が異なればassertionで失敗する]
    # }
    def test_cli_preserve_and_discard_match_backend(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "art.json"
            for policy in ("preserve", "discard"):
                model, _ = self.patterned()
                model.set_resolution(7)
                save_project(model, path)
                expected = PixelCanvas.from_source(model.to_source())
                expected.paint(1, 2, (120, 130, 140, 255), detail_policy=policy)
                self.cli(
                    "edit", "--project", path, "--paint", 1, 2, "#78828C", "--detail-policy", policy
                )
                self.assertEqual(load_project(path).to_source(), expected.to_source())

    # {
    #   責務: [test_cli_rectangular_new_and_bounds: CLIの長方形新規作成と上下端の座標検証を確認する]
    #   処理: [3x5を作成して有効画素を塗り、不正x/y座標での拒否後にファイル内容が変わらないことを確認する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、寸法・座標検証・失敗時の保護が異なればassertionで失敗する]
    # }
    def test_cli_rectangular_new_and_bounds(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "art.json"
            self.cli("new", "--resolution", 3, 5, "--output", path)
            self.cli("edit", "--project", path, "--paint", 2, 4, "#123456")
            self.assertEqual(load_project(path).sample(2, 4), (18, 52, 86, 255))
            before = path.read_bytes()
            self.cli("edit", "--project", path, "--paint", 3, 4, "#123456", code=2)
            self.cli("edit", "--project", path, "--paint", 2, 5, "#123456", code=2)
            self.assertEqual(path.read_bytes(), before)

    # {
    #   責務: [test_cli_invalid_following_edit_does_not_save_resolution_change: 編集列の後続操作が失敗した場合に解像度変更を保存しないことを検証する]
    #   処理: [不正な塗りを解像度変更の後へ指定し、元JSONと既存の別出力ファイルが保たれることを確認する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、部分的な解像度保存または出力上書きがあればassertionで失敗する]
    # }
    def test_cli_invalid_following_edit_does_not_save_resolution_change(self):
        with tempfile.TemporaryDirectory() as d:
            path, output = Path(d) / "art.json", Path(d) / "out.json"
            save_project(self.patterned()[0], path)
            before = path.read_bytes()
            output.write_text("keep", encoding="utf-8")
            self.cli(
                "edit",
                "--project",
                path,
                "--resolution",
                7,
                7,
                "--paint",
                7,
                0,
                "#FFFFFF",
                "--output",
                output,
                code=2,
            )
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(output.read_text(), "keep")
            self.cli("edit", "--project", path, "--resolution", 16, 16)
            self.assertEqual(path.read_bytes(), before)

    # {
    #   責務: [test_cli_export_resolution_is_read_only: 指定解像度でのCLI exportがプロジェクトJSONを書き換えないことを検証する]
    #   処理: [保持細部を持つ作品を別寸法へexportし、PNGを元画像と比較してJSON bytesの不変を確認する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、画像または入力ファイルが変化すればassertionで失敗する]
    # }
    def test_cli_export_resolution_is_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            path, output = Path(d) / "art.json", Path(d) / "out.png"
            model, original = self.patterned()
            model.set_resolution(7)
            save_project(model, path)
            before = path.read_bytes()
            self.cli("export", "--project", path, "--resolution", 16, 16, "--output", output)
            with Image.open(output) as image:
                self.assertEqual(image.tobytes(), original.tobytes())
            self.assertEqual(path.read_bytes(), before)

    # {
    #   責務: [test_gui_rectangle_pointer_maps_bottom_right: 長方形GUI Canvasの右下ポインター座標を正しい画素へ対応づけることを検証する]
    #   処理: [右下端を塗り、Canvas外の左右・下端座標では保存状態が変わらないことを確認する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、座標変換または範囲外処理が誤ればassertionで失敗する]
    # }
    def test_gui_rectangle_pointer_maps_bottom_right(self):
        editor = self.fake_editor(LayeredPixelCanvas(23, 17))
        editor.paint_pixel(SimpleNamespace(x=639, y=479))
        self.assertEqual(editor.backend.sample(22, 16), (255, 128, 64, 255))
        before = editor.backend.to_source()
        editor.paint_pixel(SimpleNamespace(x=-1, y=0))
        editor.paint_pixel(SimpleNamespace(x=640, y=480))
        self.assertEqual(editor.backend.to_source(), before)

    # {
    #   責務: [test_gui_pointer_after_zoom_and_pan: ズーム・パン適用後のGUIポインターを元グリッド画素へ対応づけることを検証する]
    #   処理: [座標変換モックに倍率とオフセットを設定し、入力位置が右下セルへ塗られることを確認する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、変換後の対象セルが異なればassertionで失敗する]
    # }
    def test_gui_pointer_after_zoom_and_pan(self):
        editor = self.fake_editor(LayeredPixelCanvas(23, 17))
        editor.zoom_factor = 2
        editor.canvas.canvasx.side_effect = lambda x: x + 1000
        editor.canvas.canvasy.side_effect = lambda y: y + 800
        editor.paint_pixel(SimpleNamespace(x=279, y=159))
        self.assertEqual(editor.backend.sample(22, 16), (255, 128, 64, 255))

    # {
    #   責務: [test_gui_resolution_larger_than_display_does_not_divide_by_zero: 表示サイズより大きな解像度でもGUI座標計算がゼロ除算しないことを検証する]
    #   処理: [1001x17のCanvasを100x100表示へ縮め、右下表示位置への入力が適切なセルへ届くことを確認する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、座標計算が失敗または別セルを編集すればassertionで失敗する]
    # }
    def test_gui_resolution_larger_than_display_does_not_divide_by_zero(self):
        editor = self.fake_editor(LayeredPixelCanvas(1001, 17))
        editor.set_display_size(100, 100)
        editor.paint_pixel(SimpleNamespace(x=99, y=99))
        self.assertEqual(editor.backend.sample(990, 16), (255, 128, 64, 255))

    # {
    #   責務: [test_gui_resolution_roundtrip_and_undo: GUIの解像度変更履歴をUndo/Redoし元画像へ戻せることを検証する]
    #   処理: [複数解像度へ変更して寸法を確認し、Undo/Redoと16x16復帰後の保存状態を比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、GUI寸法または履歴状態が期待と異なればassertionで失敗する]
    # }
    def test_gui_resolution_roundtrip_and_undo(self):
        editor = self.fake_editor()
        editor.backend.active.import_image(self.patterned()[1])
        before = editor.backend.to_source()
        editor.resize_logical_canvas(7)
        editor.resize_logical_canvas(23, 17)
        self.assertEqual((editor.num_pixels_x, editor.num_pixels_y), (23, 17))
        editor.undo()
        self.assertEqual(editor.backend.resolution, (7, 7))
        editor.undo()
        self.assertEqual(editor.backend.to_source(), before)
        editor.redo()
        self.assertEqual(editor.backend.resolution, (7, 7))
        editor.resize_logical_canvas(16)
        self.assertEqual(editor.backend.to_source(), before)

    # {
    #   責務: [test_gui_policy_is_passed_to_backend: GUIで選んだ細部ポリシーを編集バックエンドへ渡すことを検証する]
    #   処理: [preserve/discardごとに期待レイヤーを直接編集し、ポインター塗り後の保存表現を比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、GUIのポリシー伝達結果が異なればassertionで失敗する]
    # }
    def test_gui_policy_is_passed_to_backend(self):
        for policy in ("preserve", "discard"):
            editor = self.fake_editor()
            editor.backend.active.import_image(self.patterned()[1])
            editor.resize_logical_canvas(7)
            editor.detail_policy = SimpleNamespace(get=lambda: policy)
            expected = LayeredPixelCanvas.from_source(editor.backend.to_source())
            expected.paint(1, 1, (255, 128, 64, 255), detail_policy=policy)
            editor.paint_pixel(SimpleNamespace(x=100, y=100))
            self.assertEqual(editor.backend.to_source(), expected.to_source())

    # {
    #   責務: [test_gui_and_cli_project_roundtrip: GUI保存・CLI編集・GUI読込の往復で細分画素を保つことを検証する]
    #   処理: [GUIからJSONを保存しCLIで解像度変更後に読み戻し、元グリッドでの分割状態と半透明子画素を比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、GUI・CLI間で保存互換が崩れればassertionで失敗する]
    # }
    def test_gui_and_cli_project_roundtrip(self):
        from dot_editor import filedialog

        editor = self.fake_editor(LayeredPixelCanvas(23, 17))
        editor.backend.paint(22, 16, (12, 34, 56, 128))
        editor.backend.split_cell(22, 16)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "art.json"
            with patch.object(filedialog, "asksaveasfilename", return_value=str(path)):
                editor.save_project()
            self.assertEqual(load_project(path).to_source(), editor.backend.to_source())
            self.cli("edit", "--project", path, "--resolution", 7, 5)
            with patch.object(filedialog, "askopenfilename", return_value=str(path)):
                editor.load_project()
            self.assertEqual((editor.num_pixels_x, editor.num_pixels_y), (7, 5))
            editor.resize_logical_canvas(23, 17)
            self.assertTrue(editor.backend.is_split(22, 16))
            self.assertEqual(editor.backend.sample(22, 16, (0, 0)), (12, 34, 56, 128))

    # {
    #   責務: [test_display_resize_does_not_change_document_or_history: 表示領域の変更が作品・バックエンド参照・Redo履歴を変えないことを検証する]
    #   処理: [編集済みCanvasの表示寸法を変更し、バックエンド同一性・保存表現・future履歴を照合する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、表示変更で作品または履歴が変化すればassertionで失敗する]
    # }
    def test_display_resize_does_not_change_document_or_history(self):
        editor = self.fake_editor(LayeredPixelCanvas(23, 17))
        editor.backend.paint(3, 2, (12, 34, 56, 255))
        before = editor.backend.to_source()
        backend = editor.backend
        editor.future.append("sentinel")
        editor.set_display_size(800, 300)
        self.assertIs(editor.backend, backend)
        self.assertEqual(editor.backend.to_source(), before)
        self.assertEqual(editor.future, ["sentinel"])

    # {
    #   責務: [test_optional_compaction_is_lossless: 保持タイル上限を小さくした圧縮後も描画結果を保つことを検証する]
    #   処理: [通常Canvasと上限1でdiscard編集したCanvasの37x31描画バイト列を比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、圧縮後の描画が異なればassertionで失敗する]
    # }
    def test_optional_compaction_is_lossless(self):
        model, _ = self.patterned()
        expected, _ = self.patterned()
        expected.paint(1, 1, (12, 34, 56, 255), detail_policy="discard")
        with patch("resolution_field.MAX_TILES", 1):
            model.paint(1, 1, (12, 34, 56, 255), detail_policy="discard")
        self.assertEqual(model.retained_patch_count, 1)
        self.assertEqual(
            model.render_resolution(37, 31).tobytes(), expected.render_resolution(37, 31).tobytes()
        )

    # {
    #   責務: [test_field_rejects_resource_limit_without_partial_mutation: 保持フィールドの予算超過を拒否しCanvasを部分変更しないことを検証する]
    #   処理: [ResolutionFieldの検証処理をValueErrorへ差し替えて描画編集し、例外後の保存状態を比較する]
    #   引数: [self: テスト対象のResolutionTestsケース]
    #   戻り値: [なし、予算超過時に状態が変化すればassertionで失敗する]
    # }
    def test_field_rejects_resource_limit_without_partial_mutation(self):
        model, _ = self.patterned()
        model.set_resolution(7)
        before = model.to_source()
        with patch.object(
            ResolutionField, "_checked", side_effect=ValueError("simulated patch budget")
        ):
            with self.assertRaises(ValueError):
                model.paint(1, 1, (12, 34, 56, 255))
        self.assertEqual(model.to_source(), before)


if __name__ == "__main__":
    unittest.main()
