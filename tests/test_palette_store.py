"""Checks the saved-palette file: shared sample, validation, atomic save, replace, limit and delete (temp folder only)."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import palette_store
from palette_store import PaletteStoreError, SavedPalette

ROOT = Path(__file__).resolve().parents[1]
SHARED_SAMPLE = ROOT / "shared" / "palettes_sample.json"
RED = (255, 0, 0)
BLUE = (0, 0, 255)


# {
#   責務: [write_text: 検査用の文字列を一時ファイルへ書く]
#   処理: [UTF-8で書き、パスを返す]
#   引数: [path: 書き込み先, text: 内容]
#   戻り値: [書いたパス]
# }
def write_text(path, text):
    path.write_text(text, encoding="utf-8")
    return path


# {
#   責務: [PaletteStoreTests: パレットファイルの読込・検証・保存・削除を一時フォルダで検証する]
#   フィールド: [unittest.TestCaseの検証状態。各テストは専用の一時フォルダを使う]
# }
class PaletteStoreTests(unittest.TestCase):
    # {
    #   責務: [setUp: テストごとに空の一時フォルダと保存先のパスを用意する]
    #   処理: [一時フォルダを作り、その中のpalettes.jsonを保存先にする]
    #   引数: [self: テストケース]
    #   戻り値: [なし]
    # }
    def setUp(self):
        self._temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self._temporary.cleanup)
        self.path = Path(self._temporary.name) / "palettes.json"

    # {
    #   責務: [test_shared_sample_loads: 両版で共有する見本を読めることを検証する]
    #   処理: [
    #     1: shared/palettes_sample.json を読み込む
    #     2: 名前と色の並びが見本どおりであることを照合する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_shared_sample_loads(self):
        palettes = palette_store.load_palettes(SHARED_SAMPLE)
        self.assertEqual(
            palettes,
            [
                SavedPalette("肌色セット", ((255, 204, 153), (192, 128, 96), (96, 32, 16))),
                SavedPalette("Gray 3", ((0, 0, 0), (128, 128, 128), (255, 255, 255))),
            ],
        )

    # {
    #   責務: [test_missing_file_is_empty: ファイルが無い時は空の一覧になることを検証する]
    #   処理: [存在しない保存先を読み、空の一覧になることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_missing_file_is_empty(self):
        self.assertEqual(palette_store.load_palettes(self.path), [])

    # {
    #   責務: [test_save_then_load_round_trip: 保存したパレットを同じ内容で読み直せることを検証する]
    #   処理: [名前に前後の空白を付けて保存し、読み直すと空白が除かれた同じ色の並びになることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_save_then_load_round_trip(self):
        palette_store.save_palette("  赤と青  ", [RED, BLUE], path=self.path)
        self.assertEqual(
            palette_store.load_palettes(self.path), [SavedPalette("赤と青", (RED, BLUE))]
        )
        text = self.path.read_text(encoding="utf-8")
        self.assertIn('"#ff0000"', text)
        self.assertIn('"format": "dot-editor-palettes"', text)

    # {
    #   責務: [test_duplicate_name_needs_replace: 同名は置き換えを明示した時だけ上書きされることを検証する]
    #   処理: [同名で保存して失敗を確かめ、replace=Trueで置き換えられ件数が増えないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_duplicate_name_needs_replace(self):
        palette_store.save_palette("a", [RED], path=self.path)
        with self.assertRaises(PaletteStoreError) as raised:
            palette_store.save_palette("a", [BLUE], path=self.path)
        self.assertEqual(raised.exception.reason, "name_exists")
        self.assertEqual(palette_store.load_palettes(self.path)[0].colors, (RED,))
        palette_store.save_palette("a", [BLUE], replace=True, path=self.path)
        self.assertEqual(palette_store.load_palettes(self.path), [SavedPalette("a", (BLUE,))])

    # {
    #   責務: [test_name_and_color_rules: 名前と色の制限（1〜40文字、1〜64色、#rrggbbだけ）を検証する]
    #   処理: [範囲外の名前・色数・色の形式をそれぞれ拒否し、境界の値は受け入れることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_name_and_color_rules(self):
        for name in ("", "   ", "x" * 41):
            with self.subTest(name=name), self.assertRaises(PaletteStoreError) as raised:
                palette_store.save_palette(name, [RED], path=self.path)
            self.assertEqual(raised.exception.reason, "invalid_name")
        for colors in ([], [RED] * 65, [(256, 0, 0)], [(1, 2)], [(1.0, 0, 0)]):
            with self.subTest(colors=colors), self.assertRaises(PaletteStoreError) as raised:
                palette_store.save_palette("a", colors, path=self.path)
            self.assertEqual(raised.exception.reason, "invalid_colors")
        palette_store.save_palette("x" * 40, [RED] * 64, path=self.path)
        self.assertEqual(len(palette_store.load_palettes(self.path)[0].colors), 64)

    # {
    #   責務: [test_rejects_bad_files_without_overwrite: 壊れたファイルを読み込みも上書きもしないことを検証する]
    #   処理: [
    #     1: 壊れたJSON・未知の版・形式違い・重複する名前・#rrggbb以外の色を順に書く
    #     2: 読込が失敗し、保存も失敗して、元の文字列がそのまま残ることを確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_rejects_bad_files_without_overwrite(self):
        good = {"format": "dot-editor-palettes", "version": 1, "palettes": []}
        bad_cases = {
            "broken": "{not json",
            "future_version": json.dumps({**good, "version": 2}),
            "wrong_format": json.dumps({**good, "format": "other"}),
            "extra_key": json.dumps({**good, "extra": 1}),
            "duplicate_name": json.dumps(
                {**good, "palettes": [{"name": "a", "colors": ["#000000"]}] * 2}
            ),
            "short_hex": json.dumps({**good, "palettes": [{"name": "a", "colors": ["#fff"]}]}),
            "upper_hex": json.dumps({**good, "palettes": [{"name": "a", "colors": ["#FFFFFF"]}]}),
            "duplicate_key": '{"format": "dot-editor-palettes", "format": "x", "version": 1, '
            '"palettes": []}',
            "bool_version": '{"format": "dot-editor-palettes", "version": true, "palettes": []}',
        }
        for label, text in bad_cases.items():
            with self.subTest(label=label):
                write_text(self.path, text)
                with self.assertRaises(PaletteStoreError):
                    palette_store.load_palettes(self.path)
                with self.assertRaises(PaletteStoreError):
                    palette_store.save_palette("new", [RED], path=self.path)
                with self.assertRaises(PaletteStoreError):
                    palette_store.delete_palette("a", path=self.path)
                self.assertEqual(self.path.read_text(encoding="utf-8"), text)

    # {
    #   責務: [test_unknown_version_reason: 未知の版を形式違いと区別して報告することを検証する]
    #   処理: [版が2のファイルを読み、理由がunsupported_versionであることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_unknown_version_reason(self):
        write_text(self.path, '{"format": "dot-editor-palettes", "version": 2, "palettes": []}')
        with self.assertRaises(PaletteStoreError) as raised:
            palette_store.load_palettes(self.path)
        self.assertEqual(raised.exception.reason, "unsupported_version")

    # {
    #   責務: [test_limit_fifty_palettes: 保存できる件数は50件までで、上書きは件数を増やさないことを検証する]
    #   処理: [50件まで保存し、51件目が拒否されること、同名の置き換えは拒否されないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_limit_fifty_palettes(self):
        for index in range(palette_store.MAX_PALETTES):
            palette_store.save_palette(f"p{index}", [RED], path=self.path)
        with self.assertRaises(PaletteStoreError) as raised:
            palette_store.save_palette("extra", [RED], path=self.path)
        self.assertEqual(raised.exception.reason, "limit")
        palette_store.save_palette("p0", [BLUE], replace=True, path=self.path)
        self.assertEqual(len(palette_store.load_palettes(self.path)), 50)

    # {
    #   責務: [test_delete_palette: 指定の1件だけを消し、無い名前は失敗にすることを検証する]
    #   処理: [2件保存して1件を消し、残りを確かめる。無い名前の削除はnot_foundになる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_delete_palette(self):
        palette_store.save_palette("a", [RED], path=self.path)
        palette_store.save_palette("b", [BLUE], path=self.path)
        palette_store.delete_palette("a", path=self.path)
        self.assertEqual(palette_store.load_palettes(self.path), [SavedPalette("b", (BLUE,))])
        with self.assertRaises(PaletteStoreError) as raised:
            palette_store.delete_palette("a", path=self.path)
        self.assertEqual(raised.exception.reason, "not_found")

    # {
    #   責務: [test_lone_surrogate_name_is_io_error: 孤立サロゲートを含む名前の保存・削除がPaletteStoreErrorになることを検証する]
    #   処理: [
    #     1: 孤立サロゲートの名前を新規保存し、ioで失敗することを確かめる
    #     2: 孤立サロゲートの名前を含むファイルで別のパレットを削除し、ioで失敗して元の内容が残ることを確かめる
    #     3: 同じファイルへの追加もioで失敗することを確かめる
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_lone_surrogate_name_is_io_error(self):
        with self.assertRaises(PaletteStoreError) as raised:
            palette_store.save_palette("\ud800", [RED], path=self.path)
        self.assertEqual(raised.exception.reason, "io")
        self.assertFalse(self.path.exists())

        # JSONのエスケープで孤立サロゲートを持つ名前を読み込ませる
        write_text(
            self.path,
            json.dumps(
                {
                    "format": palette_store.FORMAT,
                    "version": palette_store.VERSION,
                    "palettes": [
                        {"name": "\ud800", "colors": ["#ff0000"]},
                        {"name": "b", "colors": ["#0000ff"]},
                    ],
                }
            ),
        )
        before = self.path.read_text(encoding="utf-8")
        with self.assertRaises(PaletteStoreError) as raised:
            palette_store.delete_palette("b", path=self.path)
        self.assertEqual(raised.exception.reason, "io")
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)
        with self.assertRaises(PaletteStoreError) as raised:
            palette_store.save_palette("c", [BLUE], path=self.path)
        self.assertEqual(raised.exception.reason, "io")
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)

    # {
    #   責務: [test_failed_replace_keeps_old_file: 書き込みに失敗しても元のファイルが残ることを検証する]
    #   処理: [os.replaceを失敗させて保存し、ioで失敗し、元の内容と一時ファイルが残らないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_failed_replace_keeps_old_file(self):
        palette_store.save_palette("a", [RED], path=self.path)
        before = self.path.read_text(encoding="utf-8")
        with patch("palette_store.os.replace", side_effect=OSError("denied")):
            with self.assertRaises(PaletteStoreError) as raised:
                palette_store.save_palette("b", [BLUE], path=self.path)
        self.assertEqual(raised.exception.reason, "io")
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)
        # ロック用ファイルは残してよい。一時ファイルは残さない
        leftovers = [
            item
            for item in Path(self._temporary.name).iterdir()
            if item != self.path and item.name != palette_store.lock_path(self.path).name
        ]
        self.assertEqual(leftovers, [])

    # {
    #   責務: [test_concurrent_processes_keep_all_adds: 別プロセスの同時追加が1件も失われないことを確かめる]
    #   処理: [6プロセスが各8件を同時に追加し、全48件が残ることを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_concurrent_processes_keep_all_adds(self):
        code = (
            "import sys, time; import palette_store as s;"
            "t=float(sys.argv[3])\n"
            "while time.time()<t: pass\n"
            "[s.save_palette(f'p{sys.argv[2]}-{i}', [(1,2,3)], path=sys.argv[1]) for i in range(8)]"
        )
        start = time.time() + 1.0
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        procs = [
            subprocess.Popen(
                [sys.executable, "-c", code, str(self.path), str(n), str(start)],
                env=env,
                stderr=subprocess.PIPE,
            )
            for n in range(6)
        ]
        errors = [proc.communicate()[1].decode() for proc in procs]
        self.assertEqual([proc.returncode for proc in procs], [0] * 6, errors)
        self.assertEqual(len(palette_store.load_palettes(self.path)), 48)

    # {
    #   責務: [test_concurrent_add_and_delete_both_apply: 別プロセスの追加と削除が同時に起きても双方の結果が残ることを確かめる]
    #   処理: [4件を用意し、4件の削除と4件の追加を別プロセスで同時に行い、残りが新しい4件だけであることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_concurrent_add_and_delete_both_apply(self):
        for index in range(4):
            palette_store.save_palette(f"old{index}", [RED], path=self.path)
        code = (
            "import sys, time; import palette_store as s;"
            "path, mode, name, t = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])\n"
            "while time.time()<t: pass\n"
            "(s.delete_palette(name, path=path) if mode == 'delete'"
            " else s.save_palette(name, [(0, 0, 255)], path=path))"
        )
        jobs = [("delete", f"old{index}") for index in range(4)]
        jobs += [("save", f"new{index}") for index in range(4)]
        start = time.time() + 1.0
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        procs = [
            subprocess.Popen(
                [sys.executable, "-c", code, str(self.path), mode, name, str(start)],
                env=env,
                stderr=subprocess.PIPE,
            )
            for mode, name in jobs
        ]
        errors = [proc.communicate()[1].decode() for proc in procs]
        self.assertEqual([proc.returncode for proc in procs], [0] * 8, errors)
        names = sorted(palette.name for palette in palette_store.load_palettes(self.path))
        self.assertEqual(names, [f"new{index}" for index in range(4)])

    # {
    #   責務: [test_killed_lock_holder_releases_lock: ロックを持ったまま終了したプロセスの後も、保存が再び行えることを確かめる]
    #   処理: [子プロセスでロックを握って待ち、取れないことを確かめてから子を殺し、保存できることと内容を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [なし、不一致があればassertionで失敗する]
    # }
    def test_killed_lock_holder_releases_lock(self):
        palette_store.save_palette("a", [RED], path=self.path)
        ready = Path(self._temporary.name) / "ready"
        code = (
            "import sys, time; import palette_store as s; from pathlib import Path\n"
            "with s.locked(Path(sys.argv[1])):\n"
            "    Path(sys.argv[2]).write_text('ready', encoding='utf-8')\n"
            "    time.sleep(60)"
        )
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        holder = subprocess.Popen([sys.executable, "-c", code, str(self.path), str(ready)], env=env)
        self.addCleanup(holder.kill)
        deadline = time.monotonic() + 10
        while not ready.exists():
            self.assertLess(time.monotonic(), deadline, "子プロセスがロックを取れません")
            time.sleep(0.05)
        with patch("palette_store.LOCK_TIMEOUT_SECONDS", 0.2):
            with self.assertRaises(PaletteStoreError) as raised:
                palette_store.save_palette("b", [BLUE], path=self.path)
        self.assertEqual(raised.exception.reason, "lock_timeout")
        holder.kill()
        holder.wait()
        palette_store.save_palette("b", [BLUE], path=self.path)
        names = sorted(palette.name for palette in palette_store.load_palettes(self.path))
        self.assertEqual(names, ["a", "b"])

    # {
    #   責務: [test_lock_timeout_keeps_file: ロックが取れない時にlock_timeoutで失敗し、ファイルを変えないことを確かめる]
    #   処理: [別のハンドルでロックを握ったまま保存し、reasonがlock_timeoutで内容が不変なことを確かめる]
    #   引数: []
    #   戻り値: [なし]
    # }
    def test_lock_timeout_keeps_file(self):
        palette_store.save_palette("a", [RED], path=self.path)
        before = self.path.read_text(encoding="utf-8")
        with palette_store.locked(self.path, timeout=1.0):
            with patch("palette_store.LOCK_TIMEOUT_SECONDS", 0.2):
                with self.assertRaises(PaletteStoreError) as raised:
                    palette_store.save_palette("b", [BLUE], path=self.path)
        self.assertEqual(raised.exception.reason, "lock_timeout")
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)


if __name__ == "__main__":
    unittest.main()
