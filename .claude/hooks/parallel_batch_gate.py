"""PreToolUse / Stop フック: 実装系サブエージェントは並列作業の台帳がある時だけ起動させる。
PreToolUse では拒否する場合に deny の JSON を返し、許可する場合は台帳の単位を1つ消費する。
Stop では未起動の単位が残っていれば systemMessage で警告し、1回だけ停止を差し止める。
判定は scripts/parallel_batch.py が持つ。
"""

import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
try:
    import parallel_batch
except Exception:
    # 読み込めない場合は判定できないため、実装系の起動を拒否する
    parallel_batch = None


# {
#   "責務": ["PreToolUse の拒否の JSON 文字列を作る"],
#   "処理": ["permissionDecision を deny にして理由を入れる"],
#   "引数": [{"reason": "日本語の拒否理由"}],
#   "戻り値": ["出力する JSON 文字列"]
# }
def deny(reason):
    output = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }
    return json.dumps(output, ensure_ascii=False)


# {
#   "責務": ["使用割合のゲートがこの起動を拒否するかを調べる"],
#   "処理": ["隣の agent_launch_gate を読み込んで同じ入力を判定する"],
#   "引数": [{"raw": "フックの標準入力の文字列"}],
#   "戻り値": ["拒否されるなら True"],
#   "補足": ["フックは並行して動くため、他で拒否される起動では単位を消費しない"]
# }
def denied_by_usage(raw):
    path = Path(__file__).with_name("agent_launch_gate.py")
    spec = importlib.util.spec_from_file_location("agent_launch_gate", path)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    return bool(gate.run(raw, gate.LEDGER))


# {
#   "責務": ["フックの入力から出力すべき JSON 文字列を作る"],
#   "処理": ["Stop は警告と block を返し、stop_hook_active なら警告だけを返す", "実装系の Agent 起動だけを判定する", "拒否なら deny を返す"],
#   "引数": [{"raw": "フックの標準入力の文字列", "ledger": "台帳のパス。None なら既定"}],
#   "戻り値": ["出力する JSON。何もしない場合は空文字列"],
#   "エラー": ["実装系の起動の判定に失敗した場合は拒否を返す"]
# }
def run(raw, ledger=None):
    try:
        data = json.loads(raw)
        event = data.get("hook_event_name")
        tool_input = data.get("tool_input")
        if event != "Stop":
            if data.get("tool_name") not in ("Agent", "Task"):
                return ""
            kind = tool_input.get("subagent_type")
            if not str(kind or "").startswith("implementer"):
                return ""
        if parallel_batch is None:
            if event == "Stop":
                return ""
            return deny("[parallel_batch] scripts/parallel_batch.py を読み込めません。")
        ledger = ledger or parallel_batch.ledger_path(ROOT)
        if event == "Stop":
            warning = parallel_batch.stop_warning(ledger)
            if not warning:
                return ""
            output = {"systemMessage": warning}
            # 差し止めで続行中の Stop は通し、無限ループを防ぐ
            if not data.get("stop_hook_active"):
                output.update(decision="block", reason=warning)
            return json.dumps(output, ensure_ascii=False)
        if denied_by_usage(raw):
            return ""
        reason = parallel_batch.launch_denial(tool_input, ledger)
        return deny(reason) if reason else ""
    except Exception as error:
        # 入力が壊れていても実装系らしい呼び出しは通さない
        if "implementer" not in raw:
            return ""
        return deny(f"[parallel_batch] 起動の判定に失敗しました（{type(error).__name__}）。")


# {
#   "責務": ["標準入力を判定して結果を出力する"],
#   "処理": ["標準入力を UTF-8 で読む", "判定結果があれば標準出力へ書く"],
#   "引数": [],
#   "戻り値": ["なし"]
# }
def main():
    output = run(sys.stdin.buffer.read().decode("utf-8-sig", "replace"))
    if output:
        # 端末の文字コードに依存しないように ASCII で書く
        sys.stdout.write(json.dumps(json.loads(output), ensure_ascii=True))


if __name__ == "__main__":
    main()
