"""作品サイズの性能計測（C1・C6）。Rust版 pixel-cli と Python版 pixel_cli.py の保存・読込・書き出し・取込の時間と最大メモリを測る。

設計: docs/design/canvas-size-8k.md の7（性能の測り方）。標準ライブラリだけを使う。
見本は透明と単色をCLIで作り、ドット絵と多色はJSONを直接書く（CLIでは1画素ずつ塗るため8Kは作れない）。
上限は8K（辺8192・総画素数33,177,600）に揃えてある。
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUST_BINARY = ROOT / "rust" / "target" / "release" / "pixel-cli"
DEFAULT_PYTHON_CLI = ROOT / "src" / "pixel_cli.py"
# 上限（C2・C3で8Kに揃えた値）。raster.rs・Python版の MAX_DIMENSION・MAX_PIXELS と同じ値にする。
MAX_DIMENSION = 8192
MAX_PIXELS = 33_177_600
MAX_LAYERS = 256
COLOR_A = "#336699"
COLOR_B = "#993366"
LAYER_NAME = "背景"
# 見本の種類。solid は C1 の単色（CLIで塗る）、transparent は全面透明（CLIで作る）、
# dotart と multicolor は作業データ JSON を直接書く（write_sample_json）。
SAMPLE_KINDS = ("solid", "transparent", "dotart", "multicolor")
GENERATED_KINDS = ("dotart", "multicolor")
# ドット絵の見本の色（16色）。16×16の区画ごとに色を決め、区画の半分を透明にする。
DOT_ART_PALETTE = tuple(
    f"#{(index * 67) % 256:02X}{(index * 131 + 40) % 256:02X}{(index * 29 + 200) % 256:02X}"
    for index in range(16)
)
OPERATIONS = ("load", "save", "export", "import")
OPERATION_LABELS = {
    "load": "読込",
    "save": "保存（読込と1点変更を含む）",
    "export": "書き出し（PNG）",
    "import": "取込（PNG）",
}
SIZE_PATTERN = re.compile(r"^(\d+)[xX](\d+)$")


# {
#   責務: [parse_size: 「幅x高さ」の文字列を正の整数の組にする]
#   処理: [
#     1: xまたはXで区切った2つの整数を読む,
#     2: 形式が違うか0以下なら ValueError にする
#   ]
#   引数: [text: 例 "2048x2048"]
#   戻り値: [(幅, 高さ) の整数の組]
# }
def parse_size(text: str) -> tuple[int, int]:
    match = SIZE_PATTERN.match(text.strip())
    if match is None:
        raise ValueError(f"サイズは幅x高さ（例 2048x2048）で指定します: {text}")
    width, height = int(match.group(1)), int(match.group(2))
    if width < 1 or height < 1:
        raise ValueError(f"サイズは1以上にします: {text}")
    return width, height


# {
#   責務: [check_within_limit: 見本の大きさが現行の上限内かを確かめる]
#   処理: [
#     1: 辺が上限を超えたら拒否する,
#     2: 総画素数が上限を超えたら拒否する,
#     3: レイヤー数が1以上上限以下でなければ拒否する
#   ]
#   引数: [
#     width: 幅,
#     height: 高さ,
#     layers: レイヤー数,
#     max_dimension: 辺の上限,
#     max_pixels: 総画素数の上限,
#     max_layers: レイヤー数の上限
#   ]
#   戻り値: [なし。範囲外なら ValueError]
# }
def check_within_limit(
    width: int,
    height: int,
    layers: int,
    *,
    max_dimension: int = MAX_DIMENSION,
    max_pixels: int = MAX_PIXELS,
    max_layers: int = MAX_LAYERS,
) -> None:
    if width > max_dimension or height > max_dimension:
        raise ValueError(f"辺は{max_dimension}以下です: {width}x{height}")
    if width * height > max_pixels:
        raise ValueError(f"総画素数は{max_pixels}以下です: {width}x{height}")
    if not 1 <= layers <= max_layers:
        raise ValueError(f"レイヤー数は1から{max_layers}までです: {layers}")


# {
#   責務: [summarize_runs: 1操作の計測結果を中央値と範囲にまとめる]
#   処理: [
#     1: 秒数の中央値・最小・最大を求める,
#     2: ピークメモリは全回で取れたときだけ中央値にする（1回でも欠けたらNone）
#   ]
#   引数: [
#     seconds: 計測回ごとの秒数（空は不可）,
#     peaks: 計測回ごとのピークメモリのバイト数、取れないときはNone,
#     output_bytes: 出力ファイルのバイト数、なければNone
#   ]
#   戻り値: [中央値・範囲・ピークメモリ・出力サイズ・回数を持つ辞書]
# }
def summarize_runs(
    seconds: Sequence[float], peaks: Sequence[int | None], output_bytes: int | None
) -> dict[str, Any]:
    if not seconds:
        raise ValueError("計測回数が0です")
    # ピークメモリは全回で取れたときだけ中央値にする（一部だけでは比べられないため）。
    peak_median = None
    if peaks and all(peak is not None for peak in peaks):
        peak_median = int(statistics.median([peak for peak in peaks if peak is not None]))
    return {
        "median_seconds": round(statistics.median(seconds), 3),
        "min_seconds": round(min(seconds), 3),
        "max_seconds": round(max(seconds), 3),
        "peak_bytes_median": peak_median,
        "output_bytes": output_bytes,
        "runs": len(seconds),
    }


# {
#   責務: [format_table: 計測結果をMarkdownの表に整形する]
#   処理: [
#     1: 見出しの行を作る,
#     2: 1操作ごとに中央値・範囲・ピークメモリ（MiB）・出力サイズを並べる,
#     3: 取れない値は「未測定」と書く
#   ]
#   引数: [results: バックエンド・操作と summarize_runs の結果を合わせた辞書の一覧]
#   戻り値: [Markdownの表の文字列]
# }
def format_table(results: Sequence[dict[str, Any]]) -> str:
    lines = [
        "| バックエンド | 操作 | 中央値（秒） | 最小〜最大（秒） | ピークメモリ（MiB） | 出力サイズ（B） |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in results:
        peak = item["peak_bytes_median"]
        peak_text = "未測定" if peak is None else f"{peak / (1024 * 1024):.1f}"
        output = "-" if item["output_bytes"] is None else str(item["output_bytes"])
        lines.append(
            f"| {item['backend']} | {OPERATION_LABELS[item['operation']]} "
            f"| {item['median_seconds']} | {item['min_seconds']}〜{item['max_seconds']} "
            f"| {peak_text} | {output} |"
        )
    return "\n".join(lines) + "\n"


# {
#   責務: [cli_command: バックエンドごとの1回分のCLI呼び出しを組み立てる]
#   処理: [
#     1: Rust版は pixel-cli の共通の指定（--json と -p）から組む,
#     2: Python版は python と pixel_cli.py から組む,
#     3: 操作ごとに引数を選ぶ（load・save・export・import）
#   ]
#   引数: [
#     backend: "rust" または "python",
#     tool: Rust版なら pixel-cli のパス、Python版なら pixel_cli.py のパス,
#     python: Python版を動かすインタプリタのパス,
#     project: 作品ファイル,
#     operation: 操作名,
#     color: saveで塗る色,
#     output: exportの出力先,
#     image: importの入力PNG
#   ]
#   戻り値: [subprocessに渡す引数の一覧]
#   補足: Rustのexportはサイズや層数をまたいで出力名を使い回すため--forceを付ける
# }
def cli_command(
    backend: str,
    tool: Path,
    python: str,
    project: Path,
    operation: str,
    *,
    color: str | None = None,
    output: Path | None = None,
    image: Path | None = None,
) -> list[str]:
    if backend == "rust":
        head = [str(tool), "--json", "-p", str(project)]
        if operation == "load":
            return head + ["project", "validate"]
        if operation == "save":
            return head + ["pixel", "paint", "0", "0", str(color)]
        if operation == "export":
            return head + ["export", "render", "-o", str(output), "--force"]
        if operation == "import":
            return head + ["import", "image", "-i", str(image)]
    elif backend == "python":
        head = [python, str(tool)]
        if operation == "load":
            return head + ["inspect", "--project", str(project)]
        if operation == "save":
            return head + ["edit", "--project", str(project), "--paint", "0", "0", str(color)]
        if operation == "export":
            return head + ["export", "--project", str(project), "--output", str(output)]
        if operation == "import":
            return head + ["edit", "--project", str(project), "--import-image", str(image)]
    raise ValueError(f"未知のバックエンドまたは操作です: {backend} {operation}")


# {
#   責務: [sample_commands: 見本の作品を作るCLI呼び出しの一覧を組み立てる]
#   処理: [
#     1: 作品を作り、1層目を全面不透明の色で塗る,
#     2: 2層目以降は層を追加して同じ色で全面を塗る（塗りつぶしは1回で全面になる）
#   ]
#   引数: [
#     backend: "rust" または "python",
#     tool: pixel-cliまたはpixel_cli.pyのパス,
#     python: Python版を動かすインタプリタのパス,
#     project: 作る作品ファイル,
#     width: 幅,
#     height: 高さ,
#     layers: レイヤー数,
#     color: 各層を塗る色（Noneなら塗らず、全面透明のまま）
#   ]
#   戻り値: [順に実行するsubprocessの引数の一覧]
# }
def sample_commands(
    backend: str,
    tool: Path,
    python: str,
    project: Path,
    width: int,
    height: int,
    layers: int,
    color: str | None = COLOR_A,
) -> list[list[str]]:
    commands: list[list[str]] = []
    fill = [] if color is None else [color]
    if backend == "rust":
        head = [str(tool), "--json", "-p", str(project)]
        commands.append(
            head + ["project", "new", "--resolution", str(width), str(height), "--force"]
        )
        if fill:
            commands.append(head + ["pixel", "fill", "0", "0", *fill])
        for index in range(2, layers + 1):
            commands.append(head + ["layer", "add", f"L{index}"])
            if fill:
                commands.append(head + ["pixel", "fill", "0", "0", *fill])
    elif backend == "python":
        head = [python, str(tool)]
        commands.append(
            head
            + [
                "new",
                "--resolution",
                str(width),
                str(height),
                "--layered",
                "--output",
                str(project),
            ]
        )
        if fill:
            commands.append(head + ["edit", "--project", str(project), "--fill", "0", "0", *fill])
        for index in range(2, layers + 1):
            layer_command = head + ["edit", "--project", str(project), "--add-layer", f"L{index}"]
            if fill:
                layer_command += ["--fill", "0", "0", *fill]
            commands.append(layer_command)
    else:
        raise ValueError(f"未知のバックエンドです: {backend}")
    return commands


# {
#   責務: [sample_cell: 見本の種類に応じて、画素1つのJSON表記（nullまたは#RRGGBB）を返す]
#   処理: [
#     1: ドット絵は16×16の区画ごとに色を決め、市松の半分の区画を透明にする,
#     2: 多色は位置から決まる不透明の色を返す（ほぼすべて異なる色になる最悪ケース）
#   ]
#   引数: [
#     kind: 見本の種類（dotart または multicolor）,
#     x: 列（0始まり）,
#     y: 行（0始まり）
#   ]
#   戻り値: [JSON表記の文字列（透明は "null"、色は引用符付きの "#RRGGBB"）]
# }
def sample_cell(kind: str, x: int, y: int) -> str:
    if kind == "dotart":
        block_x, block_y = x >> 4, y >> 4
        if (block_x + block_y) % 2 == 0:
            return "null"
        return f'"{DOT_ART_PALETTE[(block_x * 5 + block_y * 3) % 16]}"'
    if kind == "multicolor":
        return f'"#{x & 255:02X}{y & 255:02X}{((x * 31) ^ (y * 17)) & 255:02X}"'
    raise ValueError(f"JSONを直接書く見本の種類ではありません: {kind}")


# {
#   責務: [write_sample_json: 1層の作業データ JSON（version 2）を見本として書き出す]
#   処理: [
#     1: 画素の配列を1つ作り、層の画素とその層の全面の保持パッチの両方に書く（CLIが新規作成時に書く形と同じ）,
#     2: レイヤー・解像度・版の外側を既存の形式で囲んで書き出す
#   ]
#   引数: [
#     path: 書き出す作品ファイル,
#     width: 幅,
#     height: 高さ,
#     layers: レイヤー数（1だけ対応する）,
#     kind: 見本の種類（dotart または multicolor）
#   ]
#   戻り値: [なし。対応しない種類・レイヤー数なら ValueError]
# }
def write_sample_json(path: Path, width: int, height: int, layers: int, kind: str) -> None:
    if layers != 1:
        raise ValueError("JSONを直接書く見本は1レイヤーだけ対応します")
    rows = [
        "[" + ",".join(sample_cell(kind, x, y) for x in range(width)) + "]" for y in range(height)
    ]
    body = "[" + ",".join(rows) + "]"
    resolution = f"[{width},{height}]"
    full_patch = (
        '{"clip":[[0,1],[0,1],[1,1],[1,1]],"extent":[[0,1],[0,1],[1,1],[1,1]],'
        f'"offset":[0,0,0,0],"pixels":{body},"resolution":{resolution}}}'
    )
    with path.open("w", encoding="utf-8") as handle:
        handle.write(
            f'{{"active_layer":"{LAYER_NAME}","canvas_size":{width},"layers":[{{"name":"{LAYER_NAME}",'
            f'"source":{{"canvas_size":{width},"pixels":{body},"resolution":{resolution},'
            f'"retained_field":[{full_patch}],"retained_splits":[],"version":2}},"visible":true}}],'
            f'"resolution":{resolution},"version":2}}'
        )


# {
#   責務: [run_timed: CLIを1回実行して、経過時間と最大メモリを測る]
#   処理: [
#     1: 出力を一時ファイルへ逃がして子プロセスを起動し、開始から終了までの時間を測る,
#     2: Linux・macOSでは wait4 で子プロセス単独の最大常駐量を取る,
#     3: 終了値が0以外なら、標準エラーと標準出力の末尾を含めて失敗にする
#   ]
#   引数: [cmd: subprocessに渡す引数の一覧]
#   戻り値: [(経過秒数, ピークメモリのバイト数またはNone)]
# }
def run_timed(cmd: Sequence[str]) -> tuple[float, int | None]:
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        start = time.perf_counter()
        proc = subprocess.Popen(list(cmd), stdout=out, stderr=err)
        peak: int | None = None
        if hasattr(os, "wait4"):
            _, status, usage = os.wait4(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
            # ru_maxrss は macOS ではバイト、Linux ではKiB。
            scale = 1 if sys.platform == "darwin" else 1024
            peak = int(usage.ru_maxrss) * scale
        else:
            proc.wait()
        elapsed = time.perf_counter() - start
        if proc.returncode != 0:
            err.seek(0)
            out.seek(0)
            tail = (err.read().decode("utf-8", "replace") + out.read().decode("utf-8", "replace"))[
                -500:
            ]
            raise RuntimeError(f"終了値{proc.returncode}: {' '.join(cmd)}\n{tail}")
    return elapsed, peak


# {
#   責務: [measure_operation: 1つのバックエンドで1操作を計測する（先頭の回を捨てる）]
#   処理: [
#     1: 回ごとに作業用のコピーや出力先を用意する（準備は計測の外）,
#     2: 準備した状態でCLIを1回実行し、時間とメモリを記録する,
#     3: 先頭の warmup 回は捨て、残りの repeat 回を要約する
#   ]
#   引数: [
#     backend: "rust" または "python",
#     tool: pixel-cliまたはpixel_cli.pyのパス,
#     python: Python版のインタプリタ,
#     operation: 操作名（load・save・export・import）,
#     sample: 見本の作品ファイル,
#     workdir: 作業用フォルダ,
#     repeat: 記録する回数,
#     warmup: 捨てる回数,
#     png: importで読むPNG（importのときだけ使う）
#   ]
#   戻り値: [summarize_runs の結果]
# }
def measure_operation(
    backend: str,
    tool: Path,
    python: str,
    operation: str,
    sample: Path,
    workdir: Path,
    repeat: int,
    warmup: int,
    png: Path | None,
) -> dict[str, Any]:
    seconds: list[float] = []
    peaks: list[int | None] = []
    output_bytes: int | None = None
    for index in range(warmup + repeat):
        target = sample
        color = None
        output = None
        if operation == "save":
            # 毎回色を変えて、必ず書き換わる操作にする。
            target = workdir / f"save-{backend}-{index}.json"
            shutil.copyfile(sample, target)
            color = COLOR_B if index % 2 == 0 else COLOR_A
        elif operation == "import":
            target = workdir / f"import-{backend}-{index}.json"
            shutil.copyfile(sample, target)
        elif operation == "export":
            output = workdir / f"export-{backend}-{index}.png"
        cmd = cli_command(
            backend, tool, python, target, operation, color=color, output=output, image=png
        )
        elapsed, peak = run_timed(cmd)
        if index < warmup:
            continue
        seconds.append(elapsed)
        peaks.append(peak)
        if operation == "save":
            output_bytes = target.stat().st_size
        elif output is not None:
            output_bytes = output.stat().st_size
    return summarize_runs(seconds, peaks, output_bytes)


# {
#   責務: [parse_arguments: コマンドライン引数を解釈し、範囲を確かめる]
#   処理: [
#     1: 引数を読み、サイズを幅と高さの組にする,
#     2: 計測回数と捨てる回数を確かめる,
#     3: 大きさとレイヤー数が現行の上限内かを確かめる
#   ]
#   引数: [argv: 解析する引数の一覧。Noneならプロセスの引数]
#   戻り値: [解釈済みの引数（sizeは(幅, 高さ)の組）。範囲外は終了値2で終える]
# }
def parse_arguments(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="作品サイズの性能計測（C1）。Rust版とPython版のCLIで保存・読込・書き出し・取込を測る。"
    )
    parser.add_argument("--size", default="2048x2048", help="見本の幅x高さ（既定 2048x2048）")
    parser.add_argument("--layers", type=int, default=1, help="見本のレイヤー数（既定 1）")
    parser.add_argument("--repeat", type=int, default=5, help="記録する回数（既定 5）")
    parser.add_argument("--warmup", type=int, default=1, help="捨てる回数（既定 1）")
    parser.add_argument(
        "--backend", choices=("rust", "python", "both"), default="both", help="計測するバックエンド"
    )
    parser.add_argument(
        "--rust-binary",
        type=Path,
        default=DEFAULT_RUST_BINARY,
        help="Rust版 pixel-cli のパス（既定は cargo build --release の成果物）",
    )
    parser.add_argument(
        "--python-cli", type=Path, default=DEFAULT_PYTHON_CLI, help="Python版 pixel_cli.py のパス"
    )
    parser.add_argument(
        "--workdir",
        type=Path,
        default=None,
        help="作業用フォルダ（省略すると一時フォルダを使い、終了後に消す）",
    )
    parser.add_argument(
        "--sample",
        choices=SAMPLE_KINDS,
        default="solid",
        help="見本の種類（solid は単色、transparent は全面透明、dotart は16色で半分透明、multicolor は全面不透明の多色）",
    )
    parser.add_argument(
        "--operations",
        default=",".join(OPERATIONS),
        help="計測する操作をカンマ区切りで（既定は全部。例 load,save）",
    )
    parser.add_argument("--format", choices=("json", "table"), default="json", help="出力の形式")
    args = parser.parse_args(argv)
    try:
        args.size = parse_size(args.size)
        check_within_limit(args.size[0], args.size[1], args.layers)
    except ValueError as error:
        parser.error(str(error))
    if args.repeat < 1 or args.warmup < 0:
        parser.error("--repeat は1以上、--warmup は0以上にします")
    operations = tuple(item.strip() for item in args.operations.split(",") if item.strip())
    if not operations or any(item not in OPERATIONS for item in operations):
        parser.error(f"--operations は {', '.join(OPERATIONS)} のどれかをカンマ区切りで指定します")
    args.operations = operations
    return args


# {
#   責務: [cpu_model: 実行中のCPU名を取る（取れないときはNone）]
#   処理: [
#     1: Linuxでは /proc/cpuinfo の model name を読む,
#     2: 取れないときは platform の値を返す
#   ]
#   引数: []
#   戻り値: [CPU名の文字列またはNone]
# }
def cpu_model() -> str | None:
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    return platform.processor() or None


# {
#   責務: [environment_info: 計測環境（OS・CPU・Python・Rust・コミット）を記録用の辞書にする]
#   処理: [
#     1: 実行中のOSとCPU数・CPU名を集める,
#     2: rustc と git が使えるときは、そのバージョンとコミットを集める（使えなければNone）
#   ]
#   引数: [rust_binary: Rust版のパス, python_cli: Python版のパス]
#   戻り値: [計測環境の辞書]
# }
def environment_info(rust_binary: Path, python_cli: Path) -> dict[str, Any]:
    return {
        "os": platform.platform(),
        "cpu_model": cpu_model(),
        "cpu_count": os.cpu_count(),
        "python": platform.python_version(),
        "rust": _command_output(["rustc", "--version"]),
        "commit": _command_output(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"]),
        "rust_binary": str(rust_binary),
        "python_cli": str(python_cli),
    }


# {
#   責務: [_command_output: 外部コマンドの標準出力の1行目を返す（失敗時はNone）]
#   処理: [
#     1: コマンドを実行し、終了値0なら標準出力の先頭行を返す,
#     2: 起動できない・失敗したときはNoneを返す
#   ]
#   引数: [cmd: 実行する引数の一覧]
#   戻り値: [出力の先頭行またはNone]
# }
def _command_output(cmd: Sequence[str]) -> str | None:
    try:
        done = subprocess.run(list(cmd), capture_output=True, text=True, check=False)
    except OSError:
        return None
    if done.returncode != 0 or not done.stdout.strip():
        return None
    return done.stdout.strip().splitlines()[0]


# {
#   責務: [measure_backend: 1つのバックエンドで見本を作り、全操作を計測する]
#   処理: [
#     1: 見本の作品を作り、書き出した PNG を取込の入力にする（準備は計測の外）,
#     2: 操作ごとに measure_operation を呼ぶ
#   ]
#   引数: [
#     backend: "rust" または "python",
#     tool: pixel-cliまたはpixel_cli.pyのパス,
#     python: Python版のインタプリタ,
#     size: (幅, 高さ),
#     layers: レイヤー数,
#     repeat: 記録する回数,
#     warmup: 捨てる回数,
#     workdir: 作業用フォルダ,
#     kind: 見本の種類（SAMPLE_KINDS のどれか）,
#     operations: 計測する操作の一覧
#   ]
#   戻り値: [操作ごとの結果の一覧]
# }
def measure_backend(
    backend: str,
    tool: Path,
    python: str,
    size: tuple[int, int],
    layers: int,
    repeat: int,
    warmup: int,
    workdir: Path,
    kind: str = "solid",
    operations: Sequence[str] = OPERATIONS,
) -> list[dict[str, Any]]:
    sample = workdir / f"sample-{backend}-{kind}.json"
    if kind in GENERATED_KINDS:
        write_sample_json(sample, size[0], size[1], layers, kind)
    else:
        color = None if kind == "transparent" else COLOR_A
        for cmd in sample_commands(
            backend, tool, python, sample, size[0], size[1], layers, color=color
        ):
            run_timed(cmd)
    png = workdir / f"sample-{backend}-{kind}.png"
    if "import" in operations:
        run_timed(cli_command(backend, tool, python, sample, "export", output=png))
    results = []
    for operation in operations:
        summary = measure_operation(
            backend, tool, python, operation, sample, workdir, repeat, warmup, png
        )
        results.append({"backend": backend, "operation": operation, **summary})
    return results


# {
#   責務: [run_measurement: 指定のバックエンドで計測を実行し、結果の辞書を作る]
#   処理: [
#     1: 作業用フォルダを決める（指定がなければ一時フォルダ）,
#     2: 選んだバックエンドごとに measure_backend を呼ぶ,
#     3: 環境・大きさ・回数と結果を1つの辞書にまとめる
#   ]
#   引数: [args: parse_arguments が返した引数]
#   戻り値: [計測結果の辞書]
# }
def run_measurement(args: argparse.Namespace) -> dict[str, Any]:
    width, height = args.size
    backends = ["rust", "python"] if args.backend == "both" else [args.backend]
    tools = {"rust": args.rust_binary, "python": args.python_cli}
    for backend in backends:
        if not tools[backend].exists():
            raise SystemExit(f"CLIが見つかりません: {tools[backend]}")
    results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as temp:
        workdir = args.workdir or Path(temp)
        workdir.mkdir(parents=True, exist_ok=True)
        for backend in backends:
            results.extend(
                measure_backend(
                    backend,
                    tools[backend],
                    sys.executable,
                    (width, height),
                    args.layers,
                    args.repeat,
                    args.warmup,
                    workdir,
                    kind=args.sample,
                    operations=args.operations,
                )
            )
    return {
        "size": f"{width}x{height}",
        "sample": args.sample,
        "operations": list(args.operations),
        "layers": args.layers,
        "repeat": args.repeat,
        "warmup": args.warmup,
        "limits": {
            "max_dimension": MAX_DIMENSION,
            "max_pixels": MAX_PIXELS,
            "max_layers": MAX_LAYERS,
        },
        "environment": environment_info(args.rust_binary, args.python_cli),
        "results": results,
    }


# {
#   責務: [main: 引数を読み、計測してJSONか表で標準出力へ書く]
#   処理: [
#     1: 引数を解釈する,
#     2: run_measurement で計測する,
#     3: 指定の形式（json または table）で出力する
#   ]
#   引数: [argv: コマンドライン引数の一覧。Noneならプロセスの引数]
#   戻り値: [終了値（成功は0）]
# }
def main(argv: Sequence[str] | None = None) -> int:
    args = parse_arguments(argv)
    report = run_measurement(args)
    if args.format == "table":
        print(format_table(report["results"]), end="")
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
