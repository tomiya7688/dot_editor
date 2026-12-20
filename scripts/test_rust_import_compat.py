"""Rust版 `import image` が Python版 `import_image` と同じ画素になることを確かめる。"""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from PIL import Image

from pixel_layers import LayeredPixelCanvas
from test_rust_cli_compat import build_binary, image_rows, run_cli


# {
#   責務: [make_fixture: 透明部分を含む比較用PNGを作る]
#   処理: [
#     1: 画素ごとに色と透明度を決めたRGBA画像を作る
#     2: PNGとして書き出す
#   ]
#   引数: [
#     path: 書き出し先
#     width: 幅
#     height: 高さ
#   ]
#   戻り値: [なし]
# }
def make_fixture(path, width, height):
    image = Image.new("RGBA", (width, height))
    for y in range(height):
        for x in range(width):
            alpha = 0 if (x + y) % 5 == 0 else (x * 255) // max(1, width - 1)
            image.putpixel((x, y), (x * 7 % 256, y * 11 % 256, (x * y) % 256, alpha))
    image.save(path)


# {
#   責務: [check_case: 同じPNGを両版で取り込み、描画結果を比べる]
#   処理: [
#     1: Python版で作品を作り、PNGを取り込んで全体を描画する
#     2: Rust版で同じ大きさの作品を作り、PNGを取り込んで書き出す
#     3: 両方の画素を比べる
#   ]
#   引数: [
#     binary: pixel-cliの実行ファイル
#     folder: 作業フォルダ
#     project_size: 作品の幅と高さ
#     fixture_size: 取り込むPNGの幅と高さ
#   ]
#   戻り値: [なし、一致しない場合はAssertionError]
# }
def check_case(binary, folder, project_size, fixture_size):
    width, height = project_size
    png = folder / f"fixture_{fixture_size[0]}x{fixture_size[1]}.png"
    make_fixture(png, *fixture_size)

    canvas = LayeredPixelCanvas(width, height)
    canvas.import_image(png)
    expected = image_rows(canvas.render_resolution(width, height))

    project = folder / f"rust_{width}x{height}_{fixture_size[0]}x{fixture_size[1]}.json"
    run_cli(binary, project, "project", "new", "--resolution", str(width), str(height))
    run_cli(binary, project, "import", "image", "-i", str(png))
    output = folder / f"rust_{width}x{height}_{fixture_size[0]}x{fixture_size[1]}_out.png"
    run_cli(binary, project, "export", "render", "-o", str(output))
    actual = image_rows(Image.open(output).convert("RGBA"))
    assert actual == expected, (project_size, fixture_size)


CASES = [
    ((64, 64), (64, 64)),
    ((64, 64), (300, 200)),
    ((64, 64), (40, 90)),
    ((16, 16), (3, 2)),
    ((32, 8), (200, 200)),
]


# {
#   責務: [main: 比較ケースを順に実行し、結果を表示する]
#   処理: [
#     1: pixel-cliをビルドする
#     2: 各ケースを一時フォルダで比べる
#   ]
#   引数: [なし]
#   戻り値: [終了値（成功0）]
# }
def main():
    binary = build_binary()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for project_size, fixture_size in CASES:
            check_case(binary, folder, project_size, fixture_size)
            print(f"ok: 作品{project_size} 取込{fixture_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
