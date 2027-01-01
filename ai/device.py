"""学習に使うデバイス（cuda か cpu）と CPU のワーカー数を決める。

標準ライブラリだけで動く。GPU の有無は nvidia-smi で調べ、
環境変数 DOT_EDITOR_AI_DEVICE で上書きできる。
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass

# 環境変数名（デバイスの強制指定）。値は "cuda" か "cpu"。
DEVICE_ENV = "DOT_EDITOR_AI_DEVICE"
# 環境変数名（CPU で学習するときのワーカー数）。既定は 1。
CPU_WORKERS_ENV = "DOT_EDITOR_AI_CPU_WORKERS"
# nvidia-smi の待ち時間の上限（秒）。
NVIDIA_SMI_TIMEOUT_SECONDS = 5
# 既定の CPU ワーカー数。他の並列作業と同時に動かせるよう 1 コアにする。
DEFAULT_CPU_WORKERS = 1


# {
#   責務: [学習デバイスの決定結果を保持する]
#   フィールド: [
#     kind: "cuda" または "cpu"
#     workers: cpu のときの使用コア数（cuda のときは 0）
#     reason: どの判定で決まったかを示す短い説明
#   ]
# }
@dataclass(frozen=True)
class TrainingDevice:
    """学習デバイスの決定結果。"""

    kind: str
    workers: int
    reason: str


# {
#   責務: [環境変数 DOT_EDITOR_AI_DEVICE の値を cuda / cpu のどちらかに解釈する]
#   処理: [
#     1: 前後の空白を除き小文字にする
#     2: "cuda" か "cpu" ならその値を返す。空・未知の値は None を返す
#   ]
#   引数: [value: 環境変数の値（未設定なら None）]
#   戻り値: ["cuda" / "cpu"、または解釈できない時は None]
# }
def _parse_forced_device(value: str | None) -> str | None:
    """強制指定の値を解釈する。"""
    if value is None:
        return None
    normalized = value.strip().lower()
    if normalized in ("cuda", "cpu"):
        return normalized
    return None


# {
#   責務: [nvidia-smi -L の結果から GPU が 1 台以上あるかを判定する]
#   処理: [
#     1: nvidia-smi -L を timeout 付きで実行する
#     2: 起動できない・時間切れ・非ゼロ終了は「GPU 無し」として扱う
#     3: 出力に "GPU" で始まる行があれば GPU ありとする
#   ]
#   引数: []
#   戻り値: [GPU が 1 台以上あれば True、それ以外は False（例外は外に出さない）]
#   エラー: [FileNotFoundError・TimeoutExpired・OSError は False として扱う]
#   補足: [subprocess.run を呼び出し時に参照するので、テストで差し替えられる]
# }
def _has_nvidia_gpu() -> bool:
    """nvidia-smi で GPU の有無を調べる。"""
    try:
        completed = subprocess.run(
            ["nvidia-smi", "-L"],
            capture_output=True,
            text=True,
            timeout=NVIDIA_SMI_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        # nvidia-smi が無い・時間切れは GPU 無しとして扱う（FileNotFoundError を含む）。
        return False
    if completed.returncode != 0:
        return False
    for line in (completed.stdout or "").splitlines():
        if line.strip().startswith("GPU"):
            return True
    return False


# {
#   責務: [CPU の使用コア数を環境変数から決め、CPU 数の範囲に収める]
#   処理: [
#     1: 環境変数が未設定なら既定値 1 にする
#     2: 整数に変換できなければ既定値 1 にする（理由は呼び出し側で報告しない）
#     3: 1 未満は 1、os.cpu_count() 超は os.cpu_count() に収める
#   ]
#   引数: [environ: 環境変数の対応表, cpu_count: 利用可能な CPU 数（不明なら None）]
#   戻り値: [使用するワーカー数（1 以上）]
# }
def _resolve_cpu_workers(environ: Mapping[str, str], cpu_count: int | None) -> int:
    """CPU ワーカー数を決める。"""
    raw = environ.get(CPU_WORKERS_ENV)
    if raw is None or raw.strip() == "":
        requested = DEFAULT_CPU_WORKERS
    else:
        try:
            requested = int(raw.strip())
        except ValueError:
            requested = DEFAULT_CPU_WORKERS
    # 1 コア未満にはしない。CPU 数が不明なら 1 を上限にする。
    limit = cpu_count if cpu_count is not None and cpu_count >= 1 else 1
    return max(1, min(requested, limit))


# {
#   責務: [学習に使うデバイスを、環境変数と GPU の有無から決める]
#   処理: [
#     1: DOT_EDITOR_AI_DEVICE が cuda / cpu なら、その値を採用する
#     2: 未指定（または不正な値）なら nvidia-smi -L で GPU を調べ、あれば cuda にする
#     3: GPU が無ければ cpu にし、CPU ワーカー数を決める
#   ]
#   引数: [
#     environ: 環境変数の対応表（省略時は os.environ）,
#     cpu_count: CPU 数の上書き（省略時は os.cpu_count()）
#   ]
#   戻り値: [TrainingDevice（kind・workers・reason）]
#   エラー: [nvidia-smi の失敗は例外にせず cpu として返す]
#   補足: [
#     cuda のときは workers を 0 にする（意味が無いため）。
#     DOT_EDITOR_AI_DEVICE の値が不正なら無視して自動判定する。
#   ]
# }
def select_training_device(
    environ: Mapping[str, str] | None = None,
    cpu_count: int | None = None,
) -> TrainingDevice:
    """学習デバイスを決定する。"""
    env = os.environ if environ is None else environ
    detected_cpus = cpu_count if cpu_count is not None else os.cpu_count()

    raw_forced = env.get(DEVICE_ENV)
    forced = _parse_forced_device(raw_forced)
    if forced == "cuda":
        return TrainingDevice("cuda", 0, f"環境変数 {DEVICE_ENV}=cuda で指定")
    if forced == "cpu":
        workers = _resolve_cpu_workers(env, detected_cpus)
        return TrainingDevice("cpu", workers, f"環境変数 {DEVICE_ENV}=cpu で指定")

    # 不正な値は無視して自動判定に進む。理由に残して原因を追えるようにする。
    invalid_note = ""
    if raw_forced is not None and raw_forced.strip() != "":
        invalid_note = f"（{DEVICE_ENV} の値 {raw_forced.strip()!r} は不正なので無視）"

    if _has_nvidia_gpu():
        return TrainingDevice("cuda", 0, f"nvidia-smi -L で GPU を検出{invalid_note}")

    workers = _resolve_cpu_workers(env, detected_cpus)
    return TrainingDevice("cpu", workers, f"GPU が無いので CPU にフォールバック{invalid_note}")
