"""並列作業の台帳を作り、実装系サブエージェントの起動可否を判定する。

使い方:
  python scripts/parallel_batch.py plan <JSONファイルまたはJSON文字列>
  python scripts/parallel_batch.py status
  python scripts/parallel_batch.py launched <id>
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import posixpath
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
BATCH_MIN = 8
LEDGER_NAME = "parallel-batch.json"
GATED_AGENTS = ("implementer", "implementer-sonnet", "implementer-opus")
ID_PATTERN = re.compile(r"[A-Za-z0-9_-]+")
LOCK_WAIT_SECONDS = 10.0
LOCK_STALE_SECONDS = 60.0
HOW_TO_PLAN = f"scripts/parallel_batch.py plan で{BATCH_MIN}単位の台帳を作ってください。"


# {
#   "責務": ["台帳の検査や更新に失敗したことを表す"],
#   "フィールド": ["ValueError と同じく日本語の理由だけを持つ"]
# }
class BatchError(ValueError):
    pass


# {
#   "責務": ["全 worktree で共有する台帳の場所を求める"],
#   "処理": ["root の .git がファイルなら linked worktree とみなす", "commondir を辿って本体のリポジトリ直下を使う", "辿れなければ root を使う"],
#   "引数": [{"root": "このスクリプトがあるリポジトリのルート"}],
#   "戻り値": ["台帳のパス"],
#   "補足": ["主担当が別の worktree で plan しても、フックが同じ台帳を読めるようにする"]
# }
def ledger_path(root: Path = ROOT) -> Path:
    marker = root / ".git"
    if marker.is_file():
        try:
            gitdir = root / marker.read_text(encoding="utf-8").split("gitdir:", 1)[1].strip()
            common = gitdir / (gitdir / "commondir").read_text(encoding="utf-8").strip()
            root = common.resolve().parent
        except (OSError, IndexError):
            pass
    return root / ".claude" / LEDGER_NAME


# {
#   "責務": ["ファイル指定を重なり判定できる形にそろえる"],
#   "処理": ["区切りを / にする", "冗長な ./ と .. を整理する", "大文字小文字をそろえる"],
#   "引数": [{"name": "単位が変更するファイルまたはフォルダ"}],
#   "戻り値": ["正規化した相対パス"]
# }
def normalize_file(name: str) -> str:
    return posixpath.normpath(name.strip().replace("\\", "/")).casefold()


# {
#   "責務": ["2つの指定が同じ変更箇所を指すかを判定する"],
#   "処理": ["同一か、片方が他方のフォルダ配下かを調べる", "リポジトリ全体を指す . は常に重なる扱いにする"],
#   "引数": [{"first": "正規化済みのパス", "second": "正規化済みのパス"}],
#   "戻り値": ["重なるなら True"]
# }
def overlaps(first: str, second: str) -> bool:
    if "." in (first, second) or first == second:
        return True
    return first.startswith(second + "/") or second.startswith(first + "/")


# {
#   "責務": ["単位の一覧が並列の条件を満たすかを検査する"],
#   "処理": ["配列であることと件数を調べる", "id の形式と重複を調べる", "files の有無と単位間の重なりを調べる", "depends_on が同じ batch を指さないことを調べる"],
#   "引数": [{"units": "読み込んだ JSON の値"}],
#   "戻り値": ["違反の理由の一覧。問題が無ければ空"]
# }
def check_units(units: object) -> list[str]:
    if not isinstance(units, list) or not all(isinstance(unit, dict) for unit in units):
        return ["単位はオブジェクトの配列で指定してください。"]
    problems = []
    if len(units) < BATCH_MIN:
        problems.append(f"単位が{len(units)}件です。{BATCH_MIN}件以上にしてください。")
    ids: list[str] = []
    for unit in units:
        name = unit.get("id")
        if not isinstance(name, str) or not ID_PATTERN.fullmatch(name):
            problems.append(f"id は英数字・_・- の文字列にしてください: {name!r}")
        elif name.casefold() in (other.casefold() for other in ids):
            problems.append(f"id が重複しています: {name}")
        else:
            ids.append(name)
    owners: list[tuple[str, object]] = []
    for unit in units:
        name = unit.get("id")
        files = unit.get("files")
        depends = unit.get("depends_on", [])
        if (
            not isinstance(files, list)
            or not files
            or not all(isinstance(item, str) and item.strip() for item in files)
        ):
            problems.append(f"{name}: files を1件以上の文字列で指定してください。")
            files = []
        for path in {normalize_file(item) for item in files}:
            for other, owner in owners:
                if owner != name and overlaps(path, other):
                    problems.append(f"files が重なっています: {owner} と {name} ({path})")
        owners.extend((normalize_file(item), name) for item in files)
        if not isinstance(depends, list) or not all(isinstance(item, str) for item in depends):
            problems.append(f"{name}: depends_on は文字列の配列にしてください。")
            continue
        for target in depends:
            if target in ids:
                problems.append(f"{name}: depends_on が同じ batch の単位を指しています: {target}")
    return problems


# {
#   "責務": ["台帳の読み書きを同時起動から守る"],
#   "処理": ["ロックファイルを排他的に作る", "取得できなければ待って再試行する", "古いロックは取り除く", "終了時にロックを消す"],
#   "引数": [{"ledger": "台帳のパス"}],
#   "戻り値": ["with で使うコンテキスト"],
#   "エラー": ["時間内に取得できなければ BatchError"]
# }
@contextmanager
def locked(ledger: Path):
    lock = ledger.with_name(ledger.name + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + LOCK_WAIT_SECONDS
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except (FileExistsError, PermissionError):
            try:
                if time.time() - lock.stat().st_mtime > LOCK_STALE_SECONDS:
                    lock.unlink()
                    continue
            except OSError:
                pass
            if time.monotonic() > deadline:
                raise BatchError(f"台帳のロックを取得できません: {lock.name}") from None
            time.sleep(0.05)
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


# {
#   "責務": ["台帳を読み、有効な内容だけを返す"],
#   "処理": ["JSON を読む", "単位の一覧を検査し直す"],
#   "引数": [{"ledger": "台帳のパス"}],
#   "戻り値": ["単位の一覧"],
#   "エラー": ["無い・壊れている・条件を満たさない場合は BatchError"]
# }
def load_units(ledger: Path) -> list[dict]:
    try:
        units = json.loads(ledger.read_text(encoding="utf-8"))["units"]
    except FileNotFoundError:
        raise BatchError("並列作業の台帳がありません。") from None
    except (OSError, ValueError, KeyError, TypeError):
        raise BatchError("並列作業の台帳を読めません。") from None
    problems = check_units(units)
    if problems:
        raise BatchError("並列作業の台帳が無効です。" + problems[0])
    return units


# {
#   "責務": ["台帳を書き換える"],
#   "処理": ["一時ファイルへ書いてから置き換える"],
#   "引数": [{"ledger": "台帳のパス", "units": "単位の一覧"}],
#   "戻り値": ["なし"]
# }
def save_units(ledger: Path, units: list[dict]) -> None:
    temporary = ledger.with_name(ledger.name + ".tmp")
    temporary.write_text(json.dumps({"units": units}, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, ledger)


# {
#   "責務": ["検査を通った単位の一覧で台帳を作り直す"],
#   "処理": ["検査する", "全単位を未起動にして書く"],
#   "引数": [{"units": "単位の一覧", "ledger": "台帳のパス"}],
#   "戻り値": ["なし"],
#   "エラー": ["検査に違反があれば BatchError"]
# }
def plan(units: object, ledger: Path) -> None:
    problems = check_units(units)
    if problems:
        raise BatchError("\n".join(problems))
    with locked(ledger):
        save_units(ledger, [{**unit, "launched": False} for unit in units])


# {
#   "責務": ["指定した単位を起動済みにする"],
#   "処理": ["ロックして台帳を読む", "未起動の単位を起動済みにして書く"],
#   "引数": [{"name": "単位の id", "ledger": "台帳のパス"}],
#   "戻り値": ["残りの未起動件数"],
#   "エラー": ["台帳が無効、id が無い、起動済みの場合は BatchError"]
# }
def mark_launched(name: str, ledger: Path) -> int:
    with locked(ledger):
        units = load_units(ledger)
        for unit in units:
            if unit["id"] == name and not unit.get("launched"):
                unit["launched"] = True
                save_units(ledger, units)
                return sum(not other.get("launched") for other in units)
    raise BatchError(f"未起動の単位にありません: {name}")


# {
#   "責務": ["起動の説明文に対応する単位を照合して消費する"],
#   "処理": ["説明と依頼文の先頭行を取り出す", "区切りを考慮して未起動の id を探す", "ちょうど1件なら起動済みにする"],
#   "引数": [{"tool_input": "Agent ツールの入力", "ledger": "台帳のパス"}],
#   "戻り値": ["消費した単位の id"],
#   "エラー": ["台帳が無効、未起動が0、照合が0件か複数の場合は BatchError"]
# }
def consume(tool_input: dict, ledger: Path) -> str:
    description = tool_input.get("description")
    prompt = tool_input.get("prompt")
    first = prompt.strip().split("\n", 1)[0] if isinstance(prompt, str) else ""
    text = f"{description if isinstance(description, str) else ''}\n{first}"
    with locked(ledger):
        units = load_units(ledger)
        pending = [unit for unit in units if not unit.get("launched")]
        if not pending:
            raise BatchError("台帳に未起動の単位がありません。")
        found = [
            unit
            for unit in pending
            if re.search(rf"(?<![A-Za-z0-9_-]){re.escape(unit['id'])}(?![A-Za-z0-9_-])", text)
        ]
        if len(found) != 1:
            names = ", ".join(unit["id"] for unit in pending)
            raise BatchError(
                "description か prompt の先頭行に、未起動の単位 id を1つだけ含めてください"
                f"（未起動: {names}）。"
            )
        found[0]["launched"] = True
        save_units(ledger, units)
    return found[0]["id"]


# {
#   "責務": ["Agent の起動を拒否する理由を求め、許可する時は単位を消費する"],
#   "処理": ["実装系以外は対象外にする", "単位を照合して消費する"],
#   "引数": [{"tool_input": "Agent ツールの入力", "ledger": "台帳のパス"}],
#   "戻り値": ["拒否の理由。許可・対象外なら None"],
#   "補足": ["判定中の想定外の例外も拒否にする"]
# }
def launch_denial(tool_input: dict, ledger: Path) -> str | None:
    if tool_input.get("subagent_type") not in GATED_AGENTS:
        return None
    try:
        consume(tool_input, ledger)
    except BatchError as error:
        return f"[parallel_batch] {error} {HOW_TO_PLAN}"
    except Exception as error:
        return f"[parallel_batch] 台帳の判定に失敗しました（{type(error).__name__}）。{HOW_TO_PLAN}"
    return None


# {
#   "責務": ["直列のまま終わろうとする場合の警告文を作る"],
#   "処理": ["台帳を読む", "未起動が残り、起動が1件以下なら警告する"],
#   "引数": [{"ledger": "台帳のパス"}],
#   "戻り値": ["警告文。不要か台帳が無効なら None"]
# }
def stop_warning(ledger: Path) -> str | None:
    try:
        units = load_units(ledger)
    except BatchError:
        return None
    pending = sum(not unit.get("launched") for unit in units)
    launched = len(units) - pending
    if not pending or launched > 1:
        return None
    return (
        f"[parallel_batch] 並列作業の台帳は{len(units)}単位ですが、起動は{launched}件だけです"
        f"（未起動{pending}件）。依存していない単位は同時に起動してください。"
    )


# {
#   "責務": ["plan / status / launched をコマンド行から実行する"],
#   "処理": ["引数を読む", "台帳を作る・表示する・更新する", "失敗の理由を表示する"],
#   "引数": [{"argv": "CLI引数。None なら sys.argv", "ledger": "台帳のパス。None なら既定"}],
#   "戻り値": ["正常0、失敗1の終了コード"]
# }
def main(argv: list[str] | None = None, ledger: Path | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("plan").add_argument("json", help="JSONファイルのパスかJSON文字列")
    commands.add_parser("status")
    commands.add_parser("launched").add_argument("id")
    args = parser.parse_args(argv)
    ledger = ledger or ledger_path()
    try:
        if args.command == "plan":
            text = args.json
            if not text.lstrip().startswith(("[", "{")):
                text = Path(text).read_text(encoding="utf-8-sig")
            units = json.loads(text)
            plan(units, ledger)
            print(f"[parallel-batch] 台帳を作りました: 未起動{len(units)}件")
        elif args.command == "status":
            units = load_units(ledger)
            names = [unit["id"] for unit in units if not unit.get("launched")]
            print(f"[parallel-batch] 未起動{len(names)}件 / 全{len(units)}件: {', '.join(names)}")
        else:
            print(f"[parallel-batch] 起動済みにしました。残り{mark_launched(args.id, ledger)}件")
    except (OSError, ValueError) as error:
        print(f"[parallel-batch] {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
