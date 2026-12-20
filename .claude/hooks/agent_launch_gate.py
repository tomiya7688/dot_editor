"""PreToolUse フック: 使用記録が上限を超えている間は sonnet / opus のサブエージェント起動を拒否する。
  1) tool_name が Agent で、model が sonnet または opus(完全IDを含む)の時だけ判定する
  2) 使用記録(docs/agents/model-usage.csv)を読み、scripts/agent_usage.py で超過を判定する
  3) 超過中、または使用記録を読めない場合は deny の JSON を返す
haiku や Agent 以外は何も出力せず終了コード0。フックの不具合でも作業を止めないため例外は握る。
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "docs" / "agents" / "model-usage.csv"
GATED_FAMILIES = ("sonnet", "opus")

# scripts/agent_usage.py を再実装せず読み込むため、scripts フォルダを検索パスに加える
sys.path.insert(0, str(ROOT / "scripts"))
try:
    import agent_usage
except ImportError:
    # 読み込めない場合は使用記録も判定できないため、下の処理で安全側に倒す
    agent_usage = None


# {
#   "責務": {"model_family": "モデル指定から sonnet / opus の系統を求める"},
#   "処理": ["model を小文字にそろえる", "opus または sonnet を含むならその系統名を返す", "それ以外は None を返す"],
#   "引数": {"model": "Agent ツールの model 指定"},
#   "戻り値": {"family": "sonnet か opus。対象外なら None"}
# }
def model_family(model):
    text = model.strip().lower() if isinstance(model, str) else ""
    for family in GATED_FAMILIES:
        if family in text:
            return family
    return None


# {
#   "責務": {"usage_denial": "使用記録から起動の拒否理由を求める"},
#   "処理": [
#     1: 使用記録を読み、読めなければ読めない旨の理由を返す
#     2: モデル別件数を集計し、上限超過があれば超過の理由を返す
#     3: 超過がなければ None を返す
#   ],
#   "引数": {"ledger": "使用記録CSVのパス", "family": "起動しようとしているモデル系統"},
#   "戻り値": {"reason": "拒否する場合の日本語の理由、通す場合は None"}
# }
def usage_denial(ledger, family):
    rows = agent_usage.load_rows(ledger) if agent_usage is not None else []
    # 行が無い、または model 欄が無い場合は台帳として読めていないとみなす
    if not rows or not any("model" in row for row in rows):
        return (
            f"[agent_launch_gate] 使用記録を読めないため、{family} の起動を拒否します"
            f"（台帳: {ledger}）。haiku を使ってください。"
        )
    counts = agent_usage.tally_models(rows)
    total = sum(counts.values())
    messages = agent_usage.over_limits(counts, total)
    if not messages:
        return None
    return (
        f"[agent_launch_gate] 使用記録で上限を超えているため、{family} の起動を拒否します。"
        f"現在の割合（全{total}件）: {' / '.join(messages)}。"
        "次の起動は haiku を使ってください。"
    )


# {
#   "責務": {"run": "フックの入力文字列から、出力すべき JSON 文字列を作る"},
#   "処理": [
#     1: JSON として読み、tool_name が Agent か確かめる
#     2: model が sonnet / opus の系統なら使用記録で判定する
#     3: 拒否の理由があれば permissionDecision の JSON を返す
#   ],
#   "引数": {"raw": "フックの標準入力の文字列", "ledger": "使用記録CSVのパス"},
#   "戻り値": {"output": "拒否の JSON 文字列。通す場合は空文字列"}
# }
def run(raw, ledger):
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return ""
    if not isinstance(data, dict) or data.get("tool_name") != "Agent":
        return ""
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        return ""
    family = model_family(tool_input.get("model"))
    if family is None:
        return ""
    try:
        reason = usage_denial(ledger, family)
    except Exception:
        # 判定中の例外も使用記録を読めない扱いにし、sonnet / opus は安全側で拒否する
        reason = (
            f"[agent_launch_gate] 使用記録を読めないため、{family} の起動を拒否します"
            f"（台帳: {ledger}）。haiku を使ってください。"
        )
    if not reason:
        return ""
    output = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }
    return json.dumps(output, ensure_ascii=False)


# {
#   "責務": {"main": "標準入力を判定し、拒否する場合だけ JSON を出力する"},
#   "処理": ["標準入力を UTF-8 で読む", "既定の使用記録で判定する", "拒否の JSON があれば標準出力へ書く"],
#   "引数": {},
#   "戻り値": [],
#   "副作用": {"stdout": "拒否する場合に permissionDecision の JSON を書く"}
# }
def main():
    raw = sys.stdin.buffer.read().decode("utf-8-sig", "replace")
    output = run(raw, LEDGER)
    if output:
        sys.stdout.write(output)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # フック自体の不具合で作業を止めない
        pass
