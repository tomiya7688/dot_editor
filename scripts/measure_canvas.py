"""作品サイズの性能計測の土台（C1）。Rust版 pixel-cli と Python版 pixel_cli.py の保存・読込・書き出し・取込の時間と最大メモリを測る。

設計: docs/design/canvas-size-8k.md の7（性能の測り方）。標準ライブラリだけを使う。
見本は各バックエンドのCLIで作る（定数は変えない）。現行の上限を超える大きさは拒否する（8KはC2以降）。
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
# 現行（C1時点）の上限。C2・C3で定数を変えるときは、この値も同じ作業で揃える。
MAX_DIMENSION = 4096
MAX_PIXELS = 4_194_304
MAX_LAYERS = 256
COLOR_A = "#336699"
COLOR_B = "#993366"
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
        raise ValueError(
            f"辺は{max_dimension}以下です（現行の上限。8Kの計測はC2以降）: {width}x{height}"
        )
    if width * height > max_pixels:
        raise ValueError(
            f"総画素数は{max_pixels}以下です（現行の上限。8Kの計測はC2以降）: {width}x{height}"
        )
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
            return head + ["export", "render", "-o", str(output)]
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
#     layers: レイヤー数
#   ]
#   戻り値: [順に実行するsubprocessの引数の一覧]
# }
def sample_commands(
    backend: str, tool: Path, python: str, project: Path, width: int, height: int, layers: int
) -> list[list[str]]:
    commands: list[list[str]] = []
    if backend == "rust":
        head = [str(tool), "--json", "-p", str(project)]
        commands.append(
            head + ["project", "new", "--resolution", str(width), str(height), "--force"]
        )
        commands.append(head + ["pixel", "fill", "0", "0", COLOR_A])
        for index in range(2, layers + 1):
            commands.append(head + ["layer", "add", f"L{index}"])
            commands.append(head + ["pixel", "fill", "0", "0", COLOR_A])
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
        commands.append(head + ["edit", "--project", str(project), "--fill", "0", "0", COLOR_A])
        for index in range(2, layers + 1):
            commands.append(
                head
                + [
                    "edit",
                    "--project",
                    str(project),
                    "--add-layer",
                    f"L{index}",
                    "--fill",
                    "0",
                    "0",
                    COLOR_A,
                ]
            )
    else:
        raise ValueError(f"未知のバックエンドです: {backend}")
    return commands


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
    parser.add_argument("--format", choices=("json", "table"), default="json", help="出力の形式")
    args = parser.parse_args(argv)
    try:
        args.size = parse_size(args.size)
        check_within_limit(args.size[0], args.size[1], args.layers)
    except ValueError as error:
        parser.error(str(error))
    if args.repeat < 1 or args.warmup < 0:
        parser.error("--repeat は1以上、--warmup は0以上にします")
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
#     workdir: 作業用フォルダ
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
) -> list[dict[str, Any]]:
    sample = workdir / f"sample-{backend}.json"
    for cmd in sample_commands(backend, tool, python, sample, size[0], size[1], layers):
        run_timed(cmd)
    png = workdir / f"sample-{backend}.png"
    run_timed(cli_command(backend, tool, python, sample, "export", output=png))
    results = []
    for operation in OPERATIONS:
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
                )
            )
    return {
        "size": f"{width}x{height}",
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
