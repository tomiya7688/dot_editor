"""学習デバイス選択（ai/device.py）の判定・CPU ワーカー数・不正値を検査する。"""

from __future__ import annotations

import subprocess
import unittest
from unittest import mock

from ai.device import (
    CPU_WORKERS_ENV,
    DEVICE_ENV,
    select_training_device,
)

SMI_TARGET = "ai.device.subprocess.run"


# {
#   責務: [nvidia-smi の結果を模した CompletedProcess を作る]
#   処理: [
#     1: 戻り値の形（終了コードと標準出力）を組み立てる
#   ]
#   引数: [stdout: 標準出力の文字列, returncode: 終了コード]
#   戻り値: [subprocess.CompletedProcess]
# }
def _smi_result(stdout: str, returncode: int = 0) -> subprocess.CompletedProcess:
    """nvidia-smi の結果を模す。"""
    return subprocess.CompletedProcess(["nvidia-smi", "-L"], returncode, stdout, "")


# {
#   責務: [学習デバイス選択の判定を検査する]
#   フィールド: [なし]
# }
class SelectTrainingDeviceTest(unittest.TestCase):
    """学習デバイス選択の検査。"""

    # {
    #   責務: [DOT_EDITOR_AI_DEVICE=cpu が GPU 検出より優先されることを検査する]
    #   処理: [
    #     1: nvidia-smi が GPU ありを返す状況で cpu を指定する
    #     2: nvidia-smi が呼ばれず、kind が cpu になることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_forced_cpu_overrides_gpu(self) -> None:
        with mock.patch(SMI_TARGET, return_value=_smi_result("GPU 0: X\n")) as run:
            device = select_training_device({DEVICE_ENV: "cpu"}, cpu_count=8)
        run.assert_not_called()
        self.assertEqual(device.kind, "cpu")
        self.assertEqual(device.workers, 1)
        self.assertIn("cpu", device.reason)

    # {
    #   責務: [DOT_EDITOR_AI_DEVICE=cuda が GPU 無しでも cuda になることを検査する]
    #   処理: [
    #     1: nvidia-smi が無い状況で cuda を指定する
    #     2: kind が cuda になり、workers が 0 であることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_forced_cuda_is_respected(self) -> None:
        with mock.patch(SMI_TARGET, side_effect=FileNotFoundError):
            device = select_training_device({DEVICE_ENV: " CUDA "}, cpu_count=8)
        self.assertEqual(device.kind, "cuda")
        self.assertEqual(device.workers, 0)

    # {
    #   責務: [nvidia-smi が無い（FileNotFoundError）時に cpu へフォールバックすることを検査する]
    #   処理: [
    #     1: 環境変数を空にして nvidia-smi を起動不能にする
    #     2: kind が cpu、workers が 1 になることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_missing_nvidia_smi_falls_back_to_cpu(self) -> None:
        with mock.patch(SMI_TARGET, side_effect=FileNotFoundError):
            device = select_training_device({}, cpu_count=4)
        self.assertEqual(device.kind, "cpu")
        self.assertEqual(device.workers, 1)
        self.assertIn("フォールバック", device.reason)

    # {
    #   責務: [nvidia-smi が GPU 行を返す時に cuda になることを検査する]
    #   処理: [
    #     1: 標準出力に GPU 行を含む結果を返させる
    #     2: kind が cuda になることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_gpu_line_selects_cuda(self) -> None:
        output = "GPU 0: NVIDIA Test (UUID: GPU-xxx)\n"
        with mock.patch(SMI_TARGET, return_value=_smi_result(output)):
            device = select_training_device({}, cpu_count=4)
        self.assertEqual(device.kind, "cuda")
        self.assertIn("nvidia-smi", device.reason)

    # {
    #   責務: [GPU 行が無い正常終了や非ゼロ終了を cpu として扱うことを検査する]
    #   処理: [
    #     1: 空の出力（終了コード 0）と非ゼロ終了を順に返させる
    #     2: どちらも kind が cpu になることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_no_gpu_line_or_nonzero_exit_is_cpu(self) -> None:
        with mock.patch(SMI_TARGET, return_value=_smi_result("")):
            self.assertEqual(select_training_device({}, cpu_count=4).kind, "cpu")
        with mock.patch(SMI_TARGET, return_value=_smi_result("GPU 0: X\n", 9)):
            self.assertEqual(select_training_device({}, cpu_count=4).kind, "cpu")

    # {
    #   責務: [nvidia-smi の時間切れを例外にせず cpu として扱うことを検査する]
    #   処理: [
    #     1: TimeoutExpired を発生させる
    #     2: 例外が外に出ず、kind が cpu になることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_timeout_is_cpu_without_raising(self) -> None:
        with mock.patch(
            SMI_TARGET,
            side_effect=subprocess.TimeoutExpired(["nvidia-smi", "-L"], 5),
        ):
            device = select_training_device({}, cpu_count=4)
        self.assertEqual(device.kind, "cpu")

    # {
    #   責務: [nvidia-smi が 5 秒の timeout 付きで呼ばれることを検査する]
    #   処理: [
    #     1: nvidia-smi の呼び出しを差し替えて引数を記録する
    #     2: timeout が 5 秒であることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_nvidia_smi_called_with_five_second_timeout(self) -> None:
        with mock.patch(SMI_TARGET, return_value=_smi_result("")) as run:
            select_training_device({}, cpu_count=4)
        self.assertEqual(run.call_args.kwargs["timeout"], 5)

    # {
    #   責務: [CPU ワーカー数の既定が 1 であることを検査する]
    #   処理: [
    #     1: CPU ワーカーの環境変数を未設定にして cpu を指定する
    #     2: workers が 1 になることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_cpu_workers_default_is_one(self) -> None:
        device = select_training_device({DEVICE_ENV: "cpu"}, cpu_count=16)
        self.assertEqual(device.workers, 1)

    # {
    #   責務: [CPU ワーカー数の環境変数指定と上限クランプを検査する]
    #   処理: [
    #     1: 有効な値は、そのまま採用されることを確かめる
    #     2: CPU 数を超える値は os.cpu_count() に収まることを確かめる
    #     3: 0 や負の値は 1 に収まることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_cpu_workers_clamped_to_range(self) -> None:
        env = {DEVICE_ENV: "cpu", CPU_WORKERS_ENV: "3"}
        self.assertEqual(select_training_device(env, cpu_count=8).workers, 3)
        env[CPU_WORKERS_ENV] = "99"
        self.assertEqual(select_training_device(env, cpu_count=8).workers, 8)
        env[CPU_WORKERS_ENV] = "0"
        self.assertEqual(select_training_device(env, cpu_count=8).workers, 1)
        env[CPU_WORKERS_ENV] = "-4"
        self.assertEqual(select_training_device(env, cpu_count=8).workers, 1)

    # {
    #   責務: [CPU ワーカー数の不正値が既定の 1 になることを検査する]
    #   処理: [
    #     1: 整数に変換できない値を指定する
    #     2: workers が 1 になることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_invalid_cpu_workers_uses_default(self) -> None:
        env = {DEVICE_ENV: "cpu", CPU_WORKERS_ENV: "many"}
        self.assertEqual(select_training_device(env, cpu_count=8).workers, 1)

    # {
    #   責務: [DOT_EDITOR_AI_DEVICE の不正値を無視して自動判定することを検査する]
    #   処理: [
    #     1: 未知の値を指定し、nvidia-smi が GPU ありを返す状況にする
    #     2: kind が cuda になり、理由に不正値の注記が入ることを確かめる
    #   ]
    #   引数: []
    #   戻り値: [なし（unittestが結果を記録する）]
    # }
    def test_invalid_device_value_is_ignored(self) -> None:
        with mock.patch(SMI_TARGET, return_value=_smi_result("GPU 0: X\n")):
            device = select_training_device({DEVICE_ENV: "tpu"}, cpu_count=4)
        self.assertEqual(device.kind, "cuda")
        self.assertIn("不正", device.reason)


if __name__ == "__main__":
    unittest.main()
