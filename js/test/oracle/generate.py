#!/usr/bin/env python3
"""
{
  "責務": "Rust CLI（pixel-cli）を正解として、画素の編集の1手ごとの前後の作品JSONを記録する",
  "処理": [
    "1: 幾つかの固定の手順と、乱数（固定の種）で作った手順を、CLIで順に実行する",
    "2: 画素の編集（paint・erase）の前後の作品JSONを、遷移（before・op・after）として書き出す",
    "3: 格子の変更・分割は CLI でだけ行い、その結果の状態を次の遷移の before に使う"
  ],
  "引数": {
    "cli": "pixel-cli の実行ファイルの場所（コマンドライン引数）",
    "out": "出力先の JSON ファイル（コマンドライン引数）"
  },
  "戻り値": "終了値0（成功）、失敗時は非0",
  "補足": "出力は js/test/fixtures/oracle/transitions.json に置く。作業は一時フォルダで行い、個人の場所は出力しない"
}
"""

import json
import os
import random
import subprocess
import sys
import tempfile


def run_cli(cli, project, args):
    """
    {
      "責務": "pixel-cli を1回実行し、終了値が0であることを確かめる",
      "処理": ["1: --json -p 作品 と引数で実行する", "2: 失敗なら例外にする"],
      "引数": {"cli": "実行ファイル", "project": "作品ファイル", "args": "コマンドの引数"},
      "戻り値": "標準出力の JSON",
      "エラー": "終了値が0以外なら RuntimeError"
    }
    """
    proc = subprocess.run(
        [cli, "--json", "-p", project] + args,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"CLI failed: {args}: {proc.stdout} {proc.stderr}")
    return json.loads(proc.stdout)


def read_project(project):
    """
    {
      "責務": "作品ファイルを JSON として読む",
      "処理": ["1: UTF-8 で読み、JSON にする"],
      "引数": {"project": "作品ファイル"},
      "戻り値": "作品の JSON（dict）",
      "エラー": "読めなければ例外"
    }
    """
    with open(project, encoding="utf-8") as f:
        return json.load(f)


def random_color(rng):
    """
    {
      "責務": "乱数で、#RRGGBB か #RRGGBBAA の色を1つ作る",
      "処理": ["1: 成分を乱数で作り、時々アルファ付きにする"],
      "引数": {"rng": "乱数の生成器"},
      "戻り値": "色の文字列（大文字の16進）",
      "エラー": "なし"
    }
    """
    rgb = "".join(f"{rng.randrange(256):02X}" for _ in range(3))
    if rng.random() < 0.3:
        return f"#{rgb}{rng.randrange(256):02X}"
    return f"#{rgb}"


def paint_or_erase(cli, project, transitions, op):
    """
    {
      "責務": "画素の編集を1手実行し、前後の状態を遷移として記録する",
      "処理": [
        "1: 編集の前の作品を読む",
        "2: CLIで編集する（paint または erase、discard の指定を付ける）",
        "3: 編集の後の作品を読み、遷移に加える"
      ],
      "引数": {
        "cli": "実行ファイル", "project": "作品ファイル", "transitions": "遷移の一覧（追記する）", "op": "編集の内容"
      },
      "戻り値": "なし",
      "エラー": "CLIが失敗すれば例外"
    }
    """
    before = read_project(project)
    args = ["pixel", op["op"], str(op["x"]), str(op["y"])]
    if op["op"] == "paint":
        args.append(op["color"])
    if op.get("discard"):
        args.append("--discard-detail")
    result = run_cli(cli, project, args)
    after = read_project(project)
    transitions.append({"before": before, "op": op, "after": after, "changed": bool(result.get("result", {}).get("changed"))})


def scenario_fixed(cli, work, transitions):
    """
    {
      "責務": "手で決めた基本の手順（作成・編集・格子の変更・分割）を CLI で実行し、遷移を記録する",
      "処理": ["1: 作品を作り、固定の編集を並べる", "2: 格子を変えたり分割したりした後も編集する"],
      "引数": {"cli": "実行ファイル", "work": "作業フォルダ", "transitions": "遷移の一覧"},
      "戻り値": "なし",
      "エラー": "CLIが失敗すれば例外"
    }
    """
    project = os.path.join(work, "fixed.json")
    run_cli(cli, project, ["project", "new", "--size", "3"])
    ops = [
        {"op": "paint", "x": 1, "y": 1, "color": "#FF0000"},
        {"op": "paint", "x": 0, "y": 0, "color": "#00FF00", "discard": True},
        {"op": "erase", "x": 2, "y": 2},
        {"op": "paint", "x": 1, "y": 1, "color": "#FF0000"},
        {"op": "paint", "x": 2, "y": 0, "color": "#11223380"},
    ]
    for op in ops:
        paint_or_erase(cli, project, transitions, op)
    run_cli(cli, project, ["canvas", "resolution", "set", "6", "4"])
    for op in [
        {"op": "paint", "x": 3, "y": 2, "color": "#ABCDEF"},
        {"op": "paint", "x": 3, "y": 2, "color": "#ABCDEF", "discard": True},
        {"op": "erase", "x": 0, "y": 0},
        {"op": "paint", "x": 5, "y": 3, "color": "#010203"},
        {"op": "erase", "x": 5, "y": 3, "discard": True},
    ]:
        paint_or_erase(cli, project, transitions, op)
    run_cli(cli, project, ["detail", "split", "1", "1"])
    for op in [
        {"op": "paint", "x": 1, "y": 1, "color": "#7F7F7F"},
        {"op": "paint", "x": 1, "y": 1, "color": "#7F7F7F", "discard": True},
        {"op": "paint", "x": 2, "y": 1, "color": "#404040"},
        {"op": "erase", "x": 1, "y": 1},
    ]:
        paint_or_erase(cli, project, transitions, op)


def scenario_random(cli, work, transitions, seed):
    """
    {
      "責務": "乱数（固定の種）で作った手順を CLI で実行し、遷移を記録する",
      "処理": [
        "1: 小さい作品を作り、格子の変更と分割を時々挟む",
        "2: 画素の編集を、乱数で色・座標・方針を変えて並べる"
      ],
      "引数": {"cli": "実行ファイル", "work": "作業フォルダ", "transitions": "遷移の一覧", "seed": "乱数の種"},
      "戻り値": "なし",
      "エラー": "CLIが失敗すれば例外"
    }
    """
    rng = random.Random(seed)
    project = os.path.join(work, f"random{seed}.json")
    size = rng.randrange(2, 5)
    run_cli(cli, project, ["project", "new", "--size", str(size)])
    for _ in range(25):
        roll = rng.random()
        project_state = read_project(project)
        width = project_state["resolution"][0]
        height = project_state["resolution"][1]
        if roll < 0.08:
            run_cli(cli, project, ["canvas", "resolution", "set", str(rng.randrange(1, 7)), str(rng.randrange(1, 7))])
        elif roll < 0.16:
            run_cli(cli, project, ["detail", "split", str(rng.randrange(width)), str(rng.randrange(height))])
        else:
            op = {
                "op": rng.choice(["paint", "paint", "paint", "erase"]),
                "x": rng.randrange(width),
                "y": rng.randrange(height),
                "discard": rng.random() < 0.3,
            }
            if op["op"] == "paint":
                op["color"] = random_color(rng)
            paint_or_erase(cli, project, transitions, op)


def main(argv):
    """
    {
      "責務": "全シナリオを実行し、遷移を JSON に書き出す",
      "処理": [
        "1: 一時フォルダを作り、固定シナリオと乱数シナリオを実行する",
        "2: 遷移の一覧を出力先へ書く"
      ],
      "引数": {"argv": "[実行ファイル, 出力先]"},
      "戻り値": "終了値（0: 成功）",
      "エラー": "CLI の失敗は例外として終了する"
    }
    """
    if len(argv) != 3:
        print("usage: generate.py <pixel-cli> <out.json>", file=sys.stderr)
        return 2
    cli, out = argv[1], argv[2]
    transitions = []
    with tempfile.TemporaryDirectory() as work:
        scenario_fixed(cli, work, transitions)
        for seed in range(4):
            scenario_random(cli, work, transitions, seed)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"transitions": transitions}, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    print(f"wrote {len(transitions)} transitions")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
