from __future__ import annotations

import argparse
import copy
import json
import os
import shlex
import sys
from collections.abc import Sequence
from pathlib import Path

from canvas_limits import (
    MAX_MAX_MEMORY_MIB,
    MIN_MAX_MEMORY_MIB,
    CanvasLimitsError,
    PixelBudgetExceeded,
    parse_mib_text,
    resolve_max_pixels,
)
from pixel_backend import UnsupportedImageError, validate_export_options
from pixel_commands import Canvas, PixelCommandAPI, load_project, save_project


# {
#   責務: [parse_max_memory_mib: --max-memory-mibの値を整数のMiBとして検証する]
#   処理: [
#     1: 数字だけの整数であることを確かめ、128〜16384の範囲を確かめる（parse_mib_text）
#     2: 不正なら使い方の誤りとして説明する
#   ]
#   引数: [value: 指定された文字列]
#   戻り値: [範囲内のMiB値（整数）。不正ならArgumentTypeError（終了値2）]
# }
def parse_max_memory_mib(value):
    try:
        return parse_mib_text(value)
    except CanvasLimitsError:
        raise argparse.ArgumentTypeError(
            f"--max-memory-mib needs an integer from {MIN_MAX_MEMORY_MIB} to {MAX_MAX_MEMORY_MIB}"
        ) from None


# {
#   責務: [OnlyOnceAction: 同じオプションを2回指定したら使い方の誤りにする]
#   フィールド: []
# }
class OnlyOnceAction(argparse.Action):
    # {
    #   責務: [__call__: 値を保存する。既に値があれば重複指定として拒否する]
    #   処理: [保存先に既に値があれば、重複指定としてArgumentErrorを送出する。なければ値を保存する]
    #   引数: [parser: 解析中のパーサー, namespace: 保存先, values: 変換済みの値, option_string: 指定されたオプション名]
    #   戻り値: [なし。保存先の属性へ値を入れる]
    #   エラー: [argparse.ArgumentError（重複指定）]
    # }
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            raise argparse.ArgumentError(self, "was given more than once")
        setattr(namespace, self.dest, values)


# {
#   責務: [parse_color: CLIのRGB色指定を不透明RGBAへ変換する]
#   処理: [
#     1: 前後の空白と先頭のシャープ記号を除く
#     2: 6桁を2桁ずつ16進数として読み透明度255を付ける
#     3: 桁数や数値が不正ならArgumentTypeErrorにする
#   ]
#   引数: [value: RGBの16進文字列]
#   戻り値: [RGBAの4成分タプル、不正な色指定ならArgumentTypeError]
# }
def parse_color(value: str) -> tuple[int, int, int, int]:
    clean = value.strip().lstrip("#")
    if len(clean) != 6:
        raise argparse.ArgumentTypeError("color must be #RRGGBB")
    try:
        return tuple(int(clean[index : index + 2], 16) for index in (0, 2, 4)) + (255,)
    except ValueError as error:
        raise argparse.ArgumentTypeError("color must be #RRGGBB") from error


# {
#   責務: [inspect_project: 文書の概要を共有コマンドAPIから取得する]
#   処理: [1: CanvasをコマンドAPIへ渡しinspect結果を返す]
#   引数: [canvas: 読み取り対象の単一またはレイヤー付き文書]
#   戻り値: [文書概要の辞書]
# }
def inspect_project(canvas: Canvas) -> dict:
    return PixelCommandAPI(canvas).inspect()


# {
#   責務: [inspect_command: inspect引数に応じて概要または指定画素を読む]
#   処理: [
#     1: 子セル・レイヤー指定には標本座標が必要であることを検証する
#     2: 座標なしなら概要、座標ありなら指定した子セル・レイヤーの標本を取得する
#   ]
#   引数: [
#     canvas: 読み取り対象の文書
#     args: sample・child・layerを持つ解析済み引数
#   ]
#   戻り値: [概要または画素情報の辞書、不正な指定なら例外]
# }
def inspect_command(canvas: Canvas, args: argparse.Namespace) -> dict:
    if args.child is not None and args.sample is None:
        raise ValueError("--child requires --sample X Y")
    if args.layer is not None and args.sample is None:
        raise ValueError("--layer requires --sample X Y")
    api = PixelCommandAPI(canvas)
    if args.sample is None:
        return api.inspect()
    return api.inspect_sample(
        args.sample[0],
        args.sample[1],
        child=args.child,
        layer=args.layer,
    )


# {
#   責務: [edit_project: CLI編集指定を固定順で共有コマンドAPIへ渡す]
#   処理: [
#     1: 編集操作が少なくとも1つ指定されていることを確認する
#     2: レイヤー操作、解像度、画像読込、分割、描画・塗りつぶし・消去の順に実行する
#        色と混在する座標文字列は整数へ変換し、不正な文字列はValueErrorで拒否する
#     3: 折りたたみ、細部破棄、解像度アップを実行し各操作の変更有無をまとめる
#   ]
#   引数: [
#     canvas: その場で編集する文書、保存や失敗時の全体復元はこの関数では行わない
#     args: 編集操作と細部方針を持つ解析済み引数
#   ]
#   戻り値: [いずれかの操作が変更を返した場合True、不正な操作なら例外]
# }
def edit_project(canvas: Canvas, args: argparse.Namespace) -> bool:
    """Translate CLI arguments into the shared command API's fixed order."""
    operations = (
        args.resolution,
        args.import_image,
        args.split,
        args.split_region,
        args.paint,
        args.paint_child,
        args.fill,
        args.erase,
        args.erase_child,
        args.collapse,
        args.discard_detail,
        args.add_layer,
        args.select_layer,
        args.rename_layer,
        args.move_layer,
        args.layer_visibility,
    )
    if not (any(value is not None for value in operations) or args.upscale or args.remove_layer):
        raise ValueError("edit requires an operation")

    api = PixelCommandAPI(canvas)
    changed = False

    if args.add_layer is not None:
        changed = api.add_layer(args.add_layer) or changed
    if args.select_layer is not None:
        changed = api.select_layer(args.select_layer) or changed
    if args.rename_layer is not None:
        changed = api.rename_layer(args.rename_layer) or changed
    if args.move_layer is not None:
        changed = api.move_layer(args.move_layer) or changed
    if args.layer_visibility is not None:
        changed = api.set_layer_visibility(args.layer_visibility == "show") or changed
    if args.remove_layer:
        changed = api.remove_layer() or changed

    if args.resolution is not None:
        changed = api.set_resolution(*args.resolution, detail_policy=args.detail_policy) or changed
    if args.import_image is not None:
        changed = api.import_image(args.import_image) or changed
    if args.split is not None:
        changed = api.split(*args.split) or changed
    if args.split_region is not None:
        changed = api.split_region(*args.split_region) > 0 or changed
    if args.paint is not None:
        x, y, color = args.paint
        # 色と混在する引数は一律のtype=intで解析できないため、API境界で整数に揃える。
        changed = (
            api.paint(int(x), int(y), parse_color(color), detail_policy=args.detail_policy)
            or changed
        )
    if args.paint_child is not None:
        x, y, child_x, child_y, color = args.paint_child
        # 親座標だけでなく子座標も変換し、APIの0または1という検証へ渡す。
        changed = (
            api.paint(
                int(x),
                int(y),
                parse_color(color),
                child=(int(child_x), int(child_y)),
                detail_policy=args.detail_policy,
            )
            or changed
        )
    if args.fill is not None:
        x, y, color = args.fill
        # 塗りつぶしの開始点も描画と同じ整数座標契約に合わせる。
        changed = (
            api.fill(int(x), int(y), parse_color(color), detail_policy=args.detail_policy) > 0
            or changed
        )
    if args.erase is not None:
        changed = api.erase(*args.erase, detail_policy=args.detail_policy) or changed
    if args.erase_child is not None:
        x, y, child_x, child_y = args.erase_child
        changed = (
            api.erase(
                x,
                y,
                child=(child_x, child_y),
                detail_policy=args.detail_policy,
            )
            or changed
        )
    if args.collapse is not None:
        changed = api.collapse(*args.collapse, detail_policy=args.detail_policy) or changed
    if args.discard_detail is not None:
        values = args.discard_detail
        if len(values) not in (2, 4):
            raise ValueError("region requires X Y or X Y WIDTH HEIGHT")
        if len(values) == 2:
            values = [*values, 1, 1]
        changed = api.discard_detail(*values) > 0 or changed
    if args.upscale:
        changed = api.upscale(detail_policy=args.detail_policy) or changed
    return changed


# {
#   責務: [build_parser: 単発CLIまたは対話セッション用の引数構文を定義する]
#   処理: [
#     1: 単発用ならnew・paletteと入力文書パスを定義する
#     2: edit・inspect・exportの操作、型、選択肢と排他的な指定を定義する
#   ]
#   引数: [session: Trueなら開いた文書を使う対話用構文に限定する、既定はFalse]
#   戻り値: [設定済みArgumentParser]
# }
def build_parser(*, session: bool = False) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="PixelCanvas command line editor")
    subparsers = parser.add_subparsers(dest="command", required=True)

    if not session:
        new_parser = subparsers.add_parser("new")
        new_shape = new_parser.add_mutually_exclusive_group()
        new_shape.add_argument("--size", type=int, help="square logical resolution (default: 16)")
        new_shape.add_argument("--resolution", nargs=2, type=int, metavar=("WIDTH", "HEIGHT"))
        new_parser.add_argument("--layered", action="store_true")
        new_parser.add_argument("--output", type=Path, required=True)
        palette_parser = subparsers.add_parser(
            "palette", help="keep a project open for interactive editing"
        )
        palette_parser.add_argument("--project", type=Path, required=True)

    edit_parser = subparsers.add_parser(
        "edit",
        epilog=(
            "Order: layers, resolution, import, split, paint, paint-child, "
            "fill, erase, erase-child, collapse, discard-detail, upscale. "
            "Use separate invocations for another order."
        ),
    )
    if not session:
        edit_parser.add_argument("--project", type=Path, required=True)
        edit_parser.add_argument("--output", type=Path)
    edit_shape = edit_parser.add_mutually_exclusive_group()
    edit_shape.add_argument("--resolution", nargs=2, type=int, metavar=("WIDTH", "HEIGHT"))
    edit_shape.add_argument("--upscale", action="store_true")
    edit_parser.add_argument("--split", nargs=2, type=int, metavar=("X", "Y"))
    edit_parser.add_argument(
        "--split-region",
        nargs=4,
        type=int,
        metavar=("X", "Y", "WIDTH", "HEIGHT"),
    )
    edit_parser.add_argument("--paint", nargs=3, metavar=("X", "Y", "COLOR"))
    edit_parser.add_argument(
        "--paint-child",
        nargs=5,
        metavar=("X", "Y", "CHILD_X", "CHILD_Y", "COLOR"),
    )
    edit_parser.add_argument("--fill", nargs=3, metavar=("X", "Y", "COLOR"))
    edit_parser.add_argument("--erase", nargs=2, type=int, metavar=("X", "Y"))
    edit_parser.add_argument(
        "--erase-child",
        nargs=4,
        type=int,
        metavar=("X", "Y", "CHILD_X", "CHILD_Y"),
    )
    edit_parser.add_argument(
        "--collapse",
        nargs=2,
        type=int,
        metavar=("X", "Y"),
        help="collapse a cell; keeps its detail by default",
    )
    edit_parser.add_argument(
        "--discard-detail",
        nargs="+",
        type=int,
        metavar="N",
        help="discard a cell (X Y) or a region (X Y WIDTH HEIGHT)",
    )
    edit_parser.add_argument(
        "--detail-policy",
        choices=("preserve", "discard"),
        default="preserve",
        help="detail policy for resolution changes and editing (default: preserve)",
    )
    edit_parser.add_argument("--import-image", type=Path)
    edit_parser.add_argument("--add-layer")
    edit_parser.add_argument("--select-layer")
    edit_parser.add_argument(
        "--rename-layer",
        help="rename the active layer",
    )
    edit_parser.add_argument(
        "--move-layer",
        choices=("up", "down"),
        help="move the active layer one position in compositing order",
    )
    edit_parser.add_argument(
        "--layer-visibility",
        choices=("show", "hide"),
        help="set visibility for the active layer",
    )
    edit_parser.add_argument("--remove-layer", action="store_true")

    inspect_parser = subparsers.add_parser("inspect", help="read-only project state as JSON")
    if not session:
        inspect_parser.add_argument("--project", type=Path, required=True)
    inspect_parser.add_argument("--sample", nargs=2, type=int, metavar=("X", "Y"))
    inspect_parser.add_argument(
        "--child",
        nargs=2,
        type=int,
        metavar=("CHILD_X", "CHILD_Y"),
        help="sample retained child detail, even if collapsed",
    )
    inspect_parser.add_argument(
        "--layer", help="sample this layer instead of the saved active layer"
    )

    export_parser = subparsers.add_parser("export")
    if not session:
        export_parser.add_argument("--project", type=Path, required=True)
    export_parser.add_argument("--output", type=Path, required=True)
    export_shape = export_parser.add_mutually_exclusive_group()
    export_shape.add_argument("--size", type=int, help="enlarge the current view to a square PNG")
    export_shape.add_argument(
        "--resolution",
        nargs=2,
        type=int,
        metavar=("WIDTH", "HEIGHT"),
        help="project retained detail directly to this PNG resolution",
    )
    export_parser.add_argument(
        "--lossy", action="store_true", help="write .webp as lossy WebP instead of lossless"
    )
    export_parser.add_argument(
        "--quality",
        type=int,
        help="lossy WebP quality 1 to 100 (default 80; only with --lossy)",
    )
    # 合計画素数の上限（この1回の実行だけ）は、作品を読むコマンドに共通で付ける。対話セッション内では使わない。
    if not session:
        for sub in subparsers.choices.values():
            sub.add_argument(
                "--max-memory-mib",
                dest="max_memory_mib",
                type=parse_max_memory_mib,
                action=OnlyOnceAction,
                default=None,
                help=(
                    "this run only: total pixel budget in MiB "
                    f"({MIN_MAX_MEMORY_MIB} to {MAX_MAX_MEMORY_MIB}; "
                    "default: the user's canvas_limits.json, else 8192)"
                ),
            )
    return parser


# {
#   責務: [palette_command: 対話セッションの1コマンドを実行する]
#   処理: [
#     1: editは文書の複製を編集し、変更があれば保存成功後にセッション状態へ採用する
#     2: inspectは状態をJSONとして出力する
#     3: exportは指定サイズのPNGを書き出し結果を表示する
#   ]
#   引数: [
#     api: 開いた文書を保持する共有コマンドAPI
#     project: 編集成功時の保存先
#     args: edit・inspect・exportの解析済み引数
#   ]
#   戻り値: [なし、編集・保存・書き出し失敗なら例外、編集失敗時は採用前の文書を維持する]
# }
def palette_command(api: PixelCommandAPI, project: Path, args: argparse.Namespace) -> None:
    """Publish an edit only after the whole line and its atomic save succeed."""
    if args.command == "edit":
        candidate = copy.deepcopy(api.canvas)
        if edit_project(candidate, args):
            save_project(candidate, project)
            api.canvas = candidate
            print("saved")
        else:
            print("no changes")
    elif args.command == "inspect":
        print(json.dumps(inspect_command(api.canvas, args), ensure_ascii=True, sort_keys=True))
    elif args.command == "export":
        shape = tuple(args.resolution) if args.resolution is not None else None
        validate_export_options(args.output, args.lossy, args.quality)
        api.export_png(
            args.output,
            args.size,
            output_resolution=shape,
            lossy=args.lossy,
            quality=args.quality,
        )
        print("exported")


# {
#   責務: [run_palette: 文書を開いたまま標準入力のコマンドを順に処理する]
#   処理: [
#     1: 端末入力なら案内とプロンプトを表示する
#     2: Windowsのパス区切りと色のシャープ記号を保ち入力を分割する
#     3: help・終了指定を処理し通常の行は解析後にpalette_commandへ渡す
#     4: 操作エラー後も入力を続け、終了時に累積エラーまたは割り込み状態を返す
#   ]
#   引数: [
#     api: セッションの文書を保持する共有コマンドAPI
#     project: 自動保存する文書パス
#   ]
#   戻り値: [正常終了は0、処理中にエラーがあれば2、キーボード割り込みなら130]
# }
def run_palette(api: PixelCommandAPI, project: Path) -> int:
    """Read commands from a terminal or a pipe without reloading the project."""
    parser = build_parser(session=True)
    interactive = sys.stdin.isatty()
    status = 0
    if interactive:
        print("Pixel palette: help, edit, inspect, export, quit. Edits are saved automatically.")
    while True:
        try:
            if interactive:
                print("pixel> ", end="", flush=True)
            line = sys.stdin.readline()
            if not line:
                return status
            # Keep Windows backslashes and unquoted #RRGGBB colors literal.
            lexer = shlex.shlex(line, posix=True)
            lexer.whitespace_split = True
            lexer.commenters = ""
            lexer.escape = ""
            tokens = list(lexer)
            if not tokens:
                continue
            if tokens[0] in ("quit", "exit"):
                if len(tokens) != 1:
                    raise ValueError("quit/exit takes no arguments")
                return status
            if tokens[0] == "help":
                if len(tokens) == 1:
                    parser.print_help()
                    print("help edit|inspect|export; quit/exit ends the session.")
                    continue
                if len(tokens) != 2 or tokens[1] not in ("edit", "inspect", "export"):
                    raise ValueError("help expects edit, inspect or export")
                tokens = [tokens[1], "--help"]
            palette_command(api, project, parser.parse_args(tokens))
        except SystemExit as error:
            if error.code:
                status = 2
        except (
            ValueError,
            KeyError,
            IndexError,
            OSError,
            UnicodeError,
            argparse.ArgumentTypeError,
        ) as error:
            print(f"error: {error}", file=sys.stderr)
            status = 2
        except KeyboardInterrupt:
            if interactive:
                print()
            return 130


# {
#   責務: [main: 単発CLIの解析・文書操作と対話セッションへの振り分けを行う]
#   処理: [
#     1: 引数を解析しnewなら文書を作成して保存する
#     2: 既存文書を読みpalette・export・inspect・editへ振り分ける
#     3: editは変更ありまたは出力先指定時だけ保存する
#     4: 操作エラーを引数エラーとして報告する
#   ]
#   引数: [argv: 解析対象の引数列、Noneならプロセスの引数を使用する]
#   戻り値: [単発成功は0、対話ではセッション終了値、解析・操作エラーではSystemExitで終了する]
# }
def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "new":
            size = 16 if args.size is None else args.size
            shape = tuple(args.resolution) if args.resolution is not None else (size, size)
            api = PixelCommandAPI.new(*shape, layered=args.layered)
            api.save(args.output)
            return 0

        if args.command == "export":
            # 形式の指定の誤りは、作品を読む前に使い方の誤り（終了値2）にする。
            validate_export_options(args.output, args.lossy, args.quality)
        # 上限はCLI引数・設定ファイル・既定の順に決め、作品を読む前に確かめる（設定が壊れていれば終了値1）。
        max_pixels = resolve_max_pixels(args.max_memory_mib)
        api = PixelCommandAPI.load(args.project, max_pixels=max_pixels)
        if args.command == "palette":
            return run_palette(api, args.project)
        if args.command == "export":
            shape = tuple(args.resolution) if args.resolution is not None else None
            api.export_png(
                args.output,
                args.size,
                output_resolution=shape,
                lossy=args.lossy,
                quality=args.quality,
            )
        elif args.command == "inspect":
            print(
                json.dumps(
                    inspect_command(api.canvas, args),
                    ensure_ascii=True,
                    sort_keys=True,
                )
            )
        else:
            changed = edit_project(api.canvas, args)
            if changed or args.output is not None:
                save_project(api.canvas, args.output or args.project)
        return 0
    except UnsupportedImageError as error:
        # 出力形式で表せない画像は、使い方の誤りではなく実行失敗（終了値1）にする。
        print(f"error: unsupported_image: {error}", file=sys.stderr)
        return 1
    except CanvasLimitsError as error:
        # 上限の設定ファイルが壊れている・範囲外は、既定に戻さず実行失敗（終了値1）にする。
        print(f"error: invalid_config: {error.message}", file=sys.stderr)
        return 1
    except PixelBudgetExceeded as error:
        # 合計画素数の上限超えは、作品を変えずに実行失敗（終了値1）にする。
        print(f"error: resource_limit: {error}", file=sys.stderr)
        return 1
    except (
        ValueError,
        KeyError,
        IndexError,
        OSError,
        UnicodeError,
        argparse.ArgumentTypeError,
    ) as error:
        parser.error(str(error))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
