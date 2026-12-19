"""起動引数（--open など）の解析・結果ファイル・一時ファイル経由の書き出しを受け持つ（GUIに依存しない）。"""

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from canvas_limits import check_pixel_budget
from pixel_backend import PixelCanvas
from pixel_commands import PixelCommandAPI
from pixel_layers import LayeredPixelCanvas
from resolution_field import MAX_DIMENSION, MAX_PIXELS

EXIT_EXPORTED = 0
EXIT_ERROR = 2
EXIT_CANCELLED = 3

RESULT_VERSION = 1
IMAGE_SUFFIXES = (".png", ".webp", ".bmp", ".jpg", ".jpeg", ".gif")
PROJECT_SUFFIX = ".json"
EXPORT_EXISTS_MESSAGE = "書き出し先が既にあります。--overwriteを付けてください"
_VALUE_OPTIONS = ("--open", "--canvas", "--export", "--export-size", "--result")
_ALL_OPTIONS = _VALUE_OPTIONS + ("--overwrite",)


# {
#   責務: [LaunchArgsError: 起動引数・開く対象・書き出し先の誤りを表す（終了値2に対応する）]
#   フィールド: [message: 利用者へ見せる短い日本語の理由]
# }
class LaunchArgsError(ValueError):
    pass


# {
#   責務: [LaunchArgs: 解析済みの起動引数を保持する]
#   フィールド: [
#     open_path: 開く作品JSONまたは画像のパス
#     canvas: 画像を開くときの作品の大きさ（幅, 高さ）。省略時はNone
#     export_path: 書き出し先のPNG。省略時はNone
#     export_size: 書き出しの解像度（幅, 高さ）。省略時はNone
#     export_size_is_square: --export-sizeがNの指定（正方形）か。W Hの指定ならFalse
#     overwrite: 書き出し先の上書きを許すか
#     result_path: 結果ファイルのパス。省略時はNone
#   ]
# }
@dataclass(frozen=True)
class LaunchArgs:
    open_path: str
    canvas: tuple[int, int] | None = None
    export_path: str | None = None
    export_size: tuple[int, int] | None = None
    export_size_is_square: bool = False
    overwrite: bool = False
    result_path: str | None = None


# {
#   責務: [_parse_size: 1個または2個の数字文字列を正の整数の大きさへ変換して上限を確かめる]
#   処理: [数字だけの文字列か、8K（辺8192・33,177,600画素）以下かを検査する]
#   引数: [option: 引数名（エラー文用）, values: 数字文字列のリスト（1個で正方形、2個で幅と高さ）]
#   戻り値: [(幅, 高さ)]
# }
def _parse_size(option, values):
    if len(values) not in (1, 2):
        raise LaunchArgsError(f"{option}にはNまたはW Hを指定してください")
    numbers = []
    for text in values:
        if not (text.isascii() and text.isdigit()) or int(text) < 1:
            raise LaunchArgsError(f"{option}は正の整数で指定してください: {text}")
        numbers.append(int(text))
    width, height = (numbers[0], numbers[0]) if len(numbers) == 1 else numbers
    if width > MAX_DIMENSION or height > MAX_DIMENSION or width * height > MAX_PIXELS:
        raise LaunchArgsError(f"{option}が上限（8K）を超えています: {width}x{height}")
    return width, height


# {
#   責務: [parse_launch_args: 起動引数を解析し、組合せの誤りを検出する（純粋な関数）]
#   処理: [
#     1: 引数を名前ごとに集め、不明な引数・重複・値の不足を拒否する
#     2: --openが無い場合の他の引数、--export無しの--overwriteや--export-sizeを拒否する（--canvasは作品JSONでは無視する）
#     3: --open・--exportの拡張子を確かめる
#   ]
#   引数: [argv: プログラム名を除いた引数のリスト]
#   戻り値: [LaunchArgs。誤りはLaunchArgsErrorで通知する]
# }
def parse_launch_args(argv):
    found = {}
    index = 0
    items = list(argv)
    while index < len(items):
        option = items[index]
        if option not in _ALL_OPTIONS:
            raise LaunchArgsError(f"不明な引数です: {option}")
        if option in found:
            raise LaunchArgsError(f"{option}が重複しています")
        index += 1
        values = []
        while index < len(items) and not items[index].startswith("--"):
            values.append(items[index])
            index += 1
        if option == "--overwrite":
            if values:
                raise LaunchArgsError("--overwriteには値を付けられません")
        elif option in ("--canvas", "--export-size"):
            if not values:
                raise LaunchArgsError(f"{option}に値がありません")
        elif len(values) != 1:
            raise LaunchArgsError(f"{option}にはパスを1つ指定してください")
        found[option] = values
    if "--open" not in found:
        raise LaunchArgsError("--openがありません。--open以外の引数は単独では使えません")
    open_path = found["--open"][0]
    suffix = Path(open_path).suffix.lower()
    if suffix != PROJECT_SUFFIX and suffix not in IMAGE_SUFFIXES:
        raise LaunchArgsError(f"--openの形式に対応していません: {open_path}")
    if "--export" not in found and ("--export-size" in found or "--overwrite" in found):
        raise LaunchArgsError("--export-sizeと--overwriteは--exportと一緒に指定してください")
    export_path = found["--export"][0] if "--export" in found else None
    if export_path is not None and Path(export_path).suffix.lower() != ".png":
        raise LaunchArgsError(f"--exportはPNG（.png）を指定してください: {export_path}")
    export_size_values = found.get("--export-size", [])
    return LaunchArgs(
        open_path=open_path,
        canvas=_parse_size("--canvas", found["--canvas"]) if "--canvas" in found else None,
        export_path=export_path,
        export_size=(
            _parse_size("--export-size", found["--export-size"])
            if "--export-size" in found
            else None
        ),
        export_size_is_square=len(export_size_values) == 1,
        overwrite="--overwrite" in found,
        result_path=found["--result"][0] if "--result" in found else None,
    )


# {
#   責務: [find_result_path: 引数が誤りでも結果ファイルへ書けるよう、--resultの値だけを探す]
#   処理: [--resultの直後の値を1つ返す。無ければNone]
#   引数: [argv: プログラム名を除いた引数のリスト]
#   戻り値: [結果ファイルのパスまたはNone]
# }
def find_result_path(argv):
    items = list(argv)
    for index, item in enumerate(items[:-1]):
        if item == "--result" and not items[index + 1].startswith("--"):
            return items[index + 1]
    return None


# {
#   責務: [check_export_target: 書き出し先が既にあり--overwriteが無い場合を拒否する]
#   処理: [--exportがあり、上書きを許さず、先が存在するならLaunchArgsErrorにする]
#   引数: [args: 解析済みのLaunchArgs]
#   戻り値: [なし。問題があればLaunchArgsErrorを送出する]
# }
def check_export_target(args):
    if args.export_path and not args.overwrite and Path(args.export_path).exists():
        raise LaunchArgsError(EXPORT_EXISTS_MESSAGE)


# {
#   責務: [_replace_via_temporary: 一時ファイルへ書いてから目的のパスへ置換する]
#   処理: [同じフォルダに一時ファイルを作り、writerで書き、成功したらos.replaceで置換する。失敗時は一時ファイルを消す]
#   引数: [target: 置換先のパス, suffix: 一時ファイル名の末尾, writer: 一時ファイルのパスを受け取って書く関数]
#   戻り値: [なし。失敗時は例外を送出し、置換先は変わらない]
# }
def _replace_via_temporary(target, suffix, writer):
    target = Path(target).resolve()
    handle, name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=suffix)
    os.close(handle)
    temporary = Path(name)
    try:
        writer(temporary)
        if target.exists():
            temporary.chmod(target.stat().st_mode & 0o777)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


# {
#   責務: [write_result_file: 結果ファイル（UTF-8のJSON、version 1）を一時ファイル経由で置く]
#   処理: [status・output・width・height（errorの時はmessageも）をJSONにして置換で書く]
#   引数: [path: 結果ファイル, status: exported・error・cancelled, output: 書き出し先またはNone, width・height: 書き出した画像の大きさまたはNone, message: errorの理由]
#   戻り値: [なし。書けなければOSErrorを送出する]
# }
def write_result_file(path, status, *, output=None, width=None, height=None, message=None):
    body = {
        "version": RESULT_VERSION,
        "status": status,
        "output": output,
        "width": width,
        "height": height,
    }
    if status == "error":
        body["message"] = message or ""
    text = json.dumps(body, ensure_ascii=False)

    # {
    #   責務: [writer: 結果のJSONを一時ファイルへUTF-8で書く]
    #   処理: [書いてflushし、ディスクへ同期する]
    #   引数: [temporary: 一時ファイルのパス]
    #   戻り値: [なし]
    # }
    def writer(temporary):
        with open(temporary, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text + "\n")
            stream.flush()
            os.fsync(stream.fileno())

    _replace_via_temporary(path, ".tmp", writer)


# {
#   責務: [export_png_atomic: 作品をPNGへ、一時ファイルへ書いてから置換して書き出す]
#   処理: [
#     1: 上書きを許さず先が既にあるなら拒否する
#     2: 既存の書き出し（export_png）で一時PNGへ書く
#     3: 書き出した画像の大きさを読み、置換する
#   ]
#   引数: [commands: PixelCommandAPI, target: 書き出し先, size: 解像度（幅, 高さ）またはNone, overwrite: 上書きを許すか]
#   戻り値: [(幅, 高さ)。失敗時は例外で、書き出し先は変わらない]
# }
def export_png_atomic(commands, target, size, overwrite):
    if not overwrite and Path(target).exists():
        raise LaunchArgsError(EXPORT_EXISTS_MESSAGE)
    dimensions = []

    # {
    #   責務: [writer: 一時PNGへ書き出し、書いた画像の大きさを控える]
    #   処理: [export_pngで書き、PILで大きさを読む]
    #   引数: [temporary: 一時ファイルのパス]
    #   戻り値: [なし]
    # }
    def writer(temporary):
        commands.export_png(temporary, output_resolution=size)
        with Image.open(temporary) as written:
            dimensions.append(written.size)

    _replace_via_temporary(target, ".tmp.png", writer)
    return dimensions[0]


# {
#   責務: [load_project_backend: 作品JSONを既存の読込で読み、レイヤー付き作品として返す]
#   処理: [PixelCommandAPI.loadで読み、単一キャンバス形式は背景レイヤーへ包む]
#   引数: [path: 作品JSON, max_pixels: 合計画素数の上限]
#   戻り値: [LayeredPixelCanvas。失敗時は例外を送出する]
# }
def load_project_backend(path, max_pixels):
    loaded = PixelCommandAPI.load(Path(path), max_pixels=max_pixels).canvas
    if isinstance(loaded, PixelCanvas):
        layered = LayeredPixelCanvas(*loaded.resolution)
        layered.max_pixels = max_pixels
        layered.layers = {"背景": loaded}
        loaded = layered
    return loaded


# {
#   責務: [check_export_size: 正方形のN指定の--export-sizeが作品より小さければ誤りにする（CLIの--sizeと同じ規則）]
#   処理: [args.export_size_is_squareがTrueのときだけ、Nが作品の幅と高さの大きい方以上か確かめる]
#   引数: [args: 解析済みのLaunchArgs, resolution: 読み込んだ作品の大きさ（幅, 高さ）]
#   戻り値: [なし。小さければLaunchArgsErrorを送出する]
# }
def check_export_size(args, resolution):
    if args.export_size is None or not args.export_size_is_square:
        return
    if args.export_size[0] < max(resolution):
        raise LaunchArgsError(
            f"--export-sizeは作品の大きさ（{max(resolution)}）以上にしてください: {args.export_size[0]}"
        )


# {
#   責務: [load_launch_backend: --openの対象（作品JSONまたは画像）から作品を作る]
#   処理: [
#     1: JSONは既存の読込（load_project_backend）で読む
#     2: 画像は--canvasまたは画像の大きさの作品を作り、既存のimport_imageで最上位のレイヤーへ取り込む
#     3: 書き出しの解像度（N指定）が作品より小さくないか確かめる（check_export_size）
#   ]
#   引数: [args: 解析済みのLaunchArgs, max_pixels: 合計画素数の上限]
#   戻り値: [LayeredPixelCanvas。読めない場合はLaunchArgsErrorで理由を通知する]
# }
def load_launch_backend(args, max_pixels):
    path = Path(args.open_path)
    if not path.is_file():
        raise LaunchArgsError(f"開く対象が見つかりません: {args.open_path}")
    try:
        if path.suffix.lower() == PROJECT_SUFFIX:
            backend = load_project_backend(path, max_pixels)
        else:
            backend = _load_image_backend(path, args.canvas, max_pixels)
    except LaunchArgsError:
        raise
    except (
        OSError,
        UnicodeError,
        ValueError,
        TypeError,
        KeyError,
        Image.DecompressionBombError,
    ) as error:
        raise LaunchArgsError(f"開く対象を読み込めません: {error}") from error
    check_export_size(args, backend.resolution)
    return backend


# {
#   責務: [_load_image_backend: 画像を--canvas（無ければ画像の大きさ）の作品へ最上位のレイヤーとして取り込む]
#   処理: [大きさの上限と画素予算を確かめ、空の作品を作り、既存のimport_imageで取り込む]
#   引数: [path: 画像のパス, canvas: --canvasの大きさ（幅, 高さ）またはNone, max_pixels: 合計画素数の上限]
#   戻り値: [LayeredPixelCanvas。上限を超えればLaunchArgsErrorを送出する]
# }
def _load_image_backend(path, canvas, max_pixels):
    size = canvas
    if size is None:
        with Image.open(path) as image:
            size = image.size
    width, height = size
    if width > MAX_DIMENSION or height > MAX_DIMENSION or width * height > MAX_PIXELS:
        raise LaunchArgsError(f"作品の大きさが上限（8K）を超えています: {width}x{height}")
    check_pixel_budget(width * height, max_pixels)
    backend = LayeredPixelCanvas(width, height, max_pixels=max_pixels)
    PixelCommandAPI(backend).import_image(path)
    return backend
