"""解像度テストの共通処理（設定フォルダの退避・CLI実行・エディタ生成）。"""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import Mock

from PIL import Image

from pixel_backend import PixelCanvas
from pixel_layers import LayeredPixelCanvas

ROOT = Path(__file__).resolve().parents[1] / "src"


_CONFIG = None


# {
#   責務: [setUpModule: このテストが本物の設定フォルダへ書かないよう、一時フォルダへ向ける]
#   処理: [最近使った作品の設定フォルダを、このモジュールの間だけ一時フォルダにする]
#   引数: []
#   戻り値: [なし]
# }
def setUpModule():
    global _CONFIG
    _CONFIG = tempfile.TemporaryDirectory()
    os.environ["HYPER_DOT_EDITOR_CONFIG_DIR"] = _CONFIG.name


# {
#   責務: [tearDownModule: 設定フォルダの向け先を元に戻し、一時フォルダを消す]
#   処理: [環境変数を外し、一時フォルダを片付ける]
#   引数: []
#   戻り値: [なし]
# }
def tearDownModule():
    os.environ.pop("HYPER_DOT_EDITOR_CONFIG_DIR", None)
    _CONFIG.cleanup()


# {
#   責務: [ResolutionSupportMixin: 解像度テストで共通に使う画像生成・CLI実行・エディタ生成を提供する]
#   フィールド: [なし、各メソッドは呼び出し元のテストケースのself上で動作する]
# }
class ResolutionSupportMixin:
    # {
    #   責務: [patterned: 比較用のRGBAパターン画像をPixelCanvasへ読み込む]
    #   処理: [指定寸法に座標依存の色とアルファ値を持つ画像を生成し、Canvasへ取り込む]
    #   引数: [self: テストケース、width: 画像幅、height: 画像高さ。省略時はwidthと同じ]
    #   戻り値: [画像を読み込んだPixelCanvasと元のPillow Image]
    # }
    def patterned(self, width=16, height=None):
        height = width if height is None else height
        image = Image.new("RGBA", (width, height))
        image.putdata(
            [
                (70 + x % 40, 90 + y % 40, 110 + (x + y) % 40, 150 + (x * y) % 70)
                for y in range(height)
                for x in range(width)
            ]
        )
        model = PixelCanvas(width, height)
        model.import_image(image)
        return model, image

    # {
    #   責務: [cli: テスト用CLIコマンドを実行し終了値を検査する]
    #   処理: [pixel_cli.pyをUTF-8・色なし・30秒制限で実行し、期待終了値とTraceback非表示を確認する]
    #   引数: [self: CLIを実行するテストケース、arguments: CLI引数列、code: 期待終了値]
    #   戻り値: [標準出力・標準エラー・終了値を含むCompletedProcess]
    # }
    def cli(self, *arguments, code=0):
        result = subprocess.run(
            [sys.executable, str(ROOT / "pixel_cli.py"), *map(str, arguments)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            env={**os.environ, "PYTHONIOENCODING": "utf-8", "NO_COLOR": "1"},
        )
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stdout + result.stderr)
        return result

    # {
    #   責務: [fake_editor: GUIを起動せずポインター・解像度テスト用PixelEditorを作る]
    #   処理: [未初期化EditorへCanvasバックエンドと座標・履歴・描画更新モックを設定する]
    #   引数: [self: テストケース、backend: 接続するLayeredPixelCanvas。省略時は16x16を作る]
    #   戻り値: [テスト用PixelEditorインスタンス]
    # }
    def fake_editor(self, backend=None):
        from dot_editor import PixelEditor

        editor = PixelEditor.__new__(PixelEditor)
        editor.backend = LayeredPixelCanvas(16) if backend is None else backend
        editor.num_pixels_x, editor.num_pixels_y = editor.backend.resolution
        editor.canvas_width, editor.canvas_height = 640, 480
        editor.zoom_factor = 1.0
        editor.canvas = Mock()
        editor.canvas.canvasx.side_effect = lambda x: x
        editor.canvas.canvasy.side_effect = lambda y: y
        editor.history, editor.future = [], []
        editor.selected_cell = None
        editor.tool = "brush"
        editor.current_color = (255, 128, 64)
        editor.create_grid = lambda: None
        editor.update_canvas = lambda: None
        editor.refresh_layer_list = lambda: None
        editor.update_canvas_size()
        return editor
