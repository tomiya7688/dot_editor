#!/usr/bin/env python3
"""
{
  "責務": "Rust CLI（pixel-cli）を正解として、編集1手ごとの前後の作品JSONと、書き出したPNGを記録する",
  "処理": [
    "1: 幾つかの固定の手順と、乱数（固定の種）で作った手順を、CLIで順に実行する",
    "2: 編集（画素・分割・格子の変更・レイヤーの追加と削除）の前後の作品JSONを、遷移（before・op・after）として書き出す",
    "3: 最後の状態を export render で PNG にし、作品JSONと一緒に記録する"
  ],
  "引数": {
    "cli": "pixel-cli の実行ファイルの場所（コマンドライン引数）",
    "out": "出力先の JSON ファイル（コマンドライン引数）"
  },
  "戻り値": "終了値0（成功）、失敗時は非0",
  "補足": "出力は js/test/fixtures/oracle/transitions.json に置く。作業は一時フォルダで行い、個人の場所は出力しない"
}
"""

import base64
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


def cli_args(op):
    """
    {
      "責務": "遷移の操作の内容を、pixel-cli の引数に直す",
      "処理": [
        "1: 画素の編集・分割・格子の変更・レイヤーの操作ごとに、コマンドの語を並べる",
        "2: 細部の破棄の指定（discard）は --discard-detail として付ける"
      ],
      "引数": {"op": "操作の内容（op の種類と座標・色・名前など）"},
      "戻り値": "pixel-cli に渡す引数の一覧",
      "エラー": "未知の op なら ValueError"
    }
    """
    kind = op["op"]
    if kind in ("paint", "erase"):
        args = ["pixel", kind, str(op["x"]), str(op["y"])]
        if kind == "paint":
            args.append(op["color"])
    elif kind == "split":
        args = ["detail", "split", str(op["x"]), str(op["y"])]
    elif kind == "split_region":
        args = ["detail", "split-region", str(op["x"]), str(op["y"]), str(op["width"]), str(op["height"])]
    elif kind == "discard":
        args = ["detail", "discard", str(op["x"]), str(op["y"])]
    elif kind == "resolution_set":
        args = ["canvas", "resolution", "set", str(op["width"]), str(op["height"])]
    elif kind == "layer_add":
        args = ["layer", "add", op["name"]]
    elif kind == "layer_remove":
        args = ["layer", "remove"]
        if op.get("layer") is not None:
            args += ["--layer", op["layer"]]
    else:
        raise ValueError(f"unknown op: {kind}")
    if op.get("discard") and kind in ("paint", "erase", "resolution_set"):
        args.append("--discard-detail")
    return args


def apply_op(cli, project, transitions, op):
    """
    {
      "責務": "編集を1手実行し、前後の状態を遷移として記録する",
      "処理": [
        "1: 編集の前の作品を読む",
        "2: CLIで操作を実行する（操作の種類ごとの引数は cli_args が作る）",
        "3: 編集の後の作品を読み、遷移に加える（changed は CLI の結果の changed）"
      ],
      "引数": {
        "cli": "実行ファイル", "project": "作品ファイル", "transitions": "遷移の一覧（追記する）", "op": "操作の内容"
      },
      "戻り値": "なし",
      "エラー": "CLIが失敗すれば例外"
    }
    """
    before = read_project(project)
    result = run_cli(cli, project, cli_args(op))
    after = read_project(project)
    transitions.append(
        {"before": before, "op": op, "after": after, "changed": bool(result.get("result", {}).get("changed"))}
    )


def capture_png(cli, work, project, pngs, label):
    """
    {
      "責務": "現在の作品を export render で PNG にし、作品JSONと一緒に記録する",
      "処理": [
        "1: 作品を読み、export render で作業フォルダに PNG を書く",
        "2: PNG のバイト列を base64 にし、作品JSONと一緒に記録する"
      ],
      "引数": {
        "cli": "実行ファイル", "work": "作業フォルダ", "project": "作品ファイル",
        "pngs": "記録の一覧（追記する）", "label": "記録の名前（ファイル名に使う）"
      },
      "戻り値": "なし",
      "エラー": "CLIが失敗すれば例外"
    }
    """
    out = os.path.join(work, f"{label}.png")
    run_cli(cli, project, ["export", "render", "-o", out])
    with open(out, "rb") as f:
        data = f.read()
    pngs.append({"label": label, "project": read_project(project), "png_base64": base64.b64encode(data).decode("ascii")})


def scenario_fixed(cli, work, transitions, pngs):
    """
    {
      "責務": "手で決めた基本の手順（作成・編集・格子の変更・分割・レイヤー）を CLI で実行し、遷移を記録する",
      "処理": [
        "1: 作品を作り、固定の編集を並べる",
        "2: 格子を変えたり分割したりした後も編集する",
        "3: レイヤーを追加・削除し、細部を破棄する"
      ],
      "引数": {"cli": "実行ファイル", "work": "作業フォルダ", "transitions": "遷移の一覧", "pngs": "PNG の記録"},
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
        apply_op(cli, project, transitions, op)
    apply_op(cli, project, transitions, {"op": "resolution_set", "width": 6, "height": 4})
    for op in [
        {"op": "paint", "x": 3, "y": 2, "color": "#ABCDEF"},
        {"op": "paint", "x": 3, "y": 2, "color": "#ABCDEF", "discard": True},
        {"op": "erase", "x": 0, "y": 0},
        {"op": "paint", "x": 5, "y": 3, "color": "#010203"},
        {"op": "erase", "x": 5, "y": 3, "discard": True},
    ]:
        apply_op(cli, project, transitions, op)
    apply_op(cli, project, transitions, {"op": "split", "x": 1, "y": 1})
    for op in [
        {"op": "paint", "x": 1, "y": 1, "color": "#7F7F7F"},
        {"op": "paint", "x": 1, "y": 1, "color": "#7F7F7F", "discard": True},
        {"op": "paint", "x": 2, "y": 1, "color": "#404040"},
        {"op": "erase", "x": 1, "y": 1},
    ]:
        apply_op(cli, project, transitions, op)
    apply_op(cli, project, transitions, {"op": "split_region", "x": 2, "y": 0, "width": 3, "height": 2})
    apply_op(cli, project, transitions, {"op": "discard", "x": 2, "y": 1})
    apply_op(cli, project, transitions, {"op": "layer_add", "name": "補助"})
    apply_op(cli, project, transitions, {"op": "paint", "x": 4, "y": 0, "color": "#123456"})
    apply_op(cli, project, transitions, {"op": "layer_remove"})
    apply_op(cli, project, transitions, {"op": "resolution_set", "width": 3, "height": 3, "discard": True})
    capture_png(cli, work, project, pngs, "fixed")


def scenario_random(cli, work, transitions, pngs, seed):
    """
    {
      "責務": "乱数（固定の種）で作った手順を CLI で実行し、遷移を記録する",
      "処理": [
        "1: 小さい作品を作り、格子の変更と分割を時々挟む",
        "2: 画素の編集を、乱数で色・座標・方針を変えて並べる"
      ],
      "引数": {"cli": "実行ファイル", "work": "作業フォルダ", "transitions": "遷移の一覧", "pngs": "PNG の記録", "seed": "乱数の種"},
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
            op = {"op": "resolution_set", "width": rng.randrange(1, 7), "height": rng.randrange(1, 7)}
            apply_op(cli, project, transitions, op)
        elif roll < 0.16:
            op = {"op": "split", "x": rng.randrange(width), "y": rng.randrange(height)}
            apply_op(cli, project, transitions, op)
        else:
            op = {
                "op": rng.choice(["paint", "paint", "paint", "erase"]),
                "x": rng.randrange(width),
                "y": rng.randrange(height),
                "discard": rng.random() < 0.3,
            }
            if op["op"] == "paint":
                op["color"] = random_color(rng)
            apply_op(cli, project, transitions, op)
    capture_png(cli, work, project, pngs, f"random{seed}")


def scenario_structure(cli, work, transitions, pngs, seed):
    """
    {
      "責務": "乱数（固定の種）で、分割・細部の破棄・格子の変更・レイヤーの追加と削除を混ぜて CLI で実行する",
      "処理": [
        "1: 小さい作品を作り、構造の操作（分割・領域分割・破棄・格子・レイヤー）と画素の編集を乱数で並べる",
        "2: 画素の編集はその時の選択中のレイヤーに行う（レイヤーの選択は layer add の結果に従う）",
        "3: 最後の状態を PNG にして記録する"
      ],
      "引数": {"cli": "実行ファイル", "work": "作業フォルダ", "transitions": "遷移の一覧", "pngs": "PNG の記録", "seed": "乱数の種"},
      "戻り値": "なし",
      "エラー": "CLIが失敗すれば例外"
    }
    """
    rng = random.Random(1000 + seed)
    project = os.path.join(work, f"structure{seed}.json")
    run_cli(cli, project, ["project", "new", "--size", str(rng.randrange(2, 4))])
    names = 0
    for _ in range(30):
        state = read_project(project)
        width, height = state["resolution"]
        roll = rng.random()
        if roll < 0.10:
            names += 1
            apply_op(cli, project, transitions, {"op": "layer_add", "name": f"層{names}"})
        elif roll < 0.15 and len(state["layers"]) > 1:
            apply_op(cli, project, transitions, {"op": "layer_remove"})
        elif roll < 0.25:
            x0, y0 = rng.randrange(width), rng.randrange(height)
            w = rng.randrange(1, width - x0 + 1)
            h = rng.randrange(1, height - y0 + 1)
            apply_op(cli, project, transitions, {"op": "split_region", "x": x0, "y": y0, "width": w, "height": h})
        elif roll < 0.33:
            apply_op(cli, project, transitions, {"op": "split", "x": rng.randrange(width), "y": rng.randrange(height)})
        elif roll < 0.38:
            apply_op(cli, project, transitions, {"op": "discard", "x": rng.randrange(width), "y": rng.randrange(height)})
        elif roll < 0.43:
            new_w, new_h = rng.randrange(1, 6), rng.randrange(1, 6)
            apply_op(
                cli,
                project,
                transitions,
                {"op": "resolution_set", "width": new_w, "height": new_h, "discard": rng.random() < 0.5},
            )
        else:
            op = {
                "op": rng.choice(["paint", "paint", "erase"]),
                "x": rng.randrange(width),
                "y": rng.randrange(height),
                "discard": rng.random() < 0.3,
            }
            if op["op"] == "paint":
                op["color"] = random_color(rng)
            apply_op(cli, project, transitions, op)
    capture_png(cli, work, project, pngs, f"structure{seed}")


def main(argv):
    """
    {
      "責務": "全シナリオを実行し、遷移と PNG の記録を JSON に書き出す",
      "処理": [
        "1: 一時フォルダを作り、固定シナリオ・乱数シナリオ・構造の乱数シナリオを実行する",
        "2: 遷移の一覧と PNG の記録を出力先へ書く"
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
    pngs = []
    with tempfile.TemporaryDirectory() as work:
        scenario_fixed(cli, work, transitions, pngs)
        for seed in range(4):
            scenario_random(cli, work, transitions, pngs, seed)
        for seed in range(6):
            scenario_structure(cli, work, transitions, pngs, seed)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"transitions": transitions, "pngs": pngs}, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    print(f"wrote {len(transitions)} transitions and {len(pngs)} pngs")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
