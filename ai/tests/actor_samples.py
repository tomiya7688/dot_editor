"""Actor入出力スキーマのテストで共有する見本（入力と行動プログラム）。"""

from __future__ import annotations


# {
#   責務: [正しいActor入力の見本を作る。]
#   処理: [
#     1: 設計書4節の形に沿った辞書を返す。
#   ]
#   引数: [
#     なし。
#   ]
#   戻り値: [検証を通る入力辞書。]
# }
def valid_input() -> dict:
    """
    責務: 正しいActor入力の見本を作る。
    処理: 設計書4節の形に沿った辞書を返す。
    引数: なし。
    戻り値: 検証を通る入力辞書。
    """
    return {
        "schema_version": 1,
        "prompt": "白い背景に赤いりんご",
        "mode": "pixel64",
        "allowed_commands_version": "1",
        "stage": "silhouette",
        "stage_budget": {"max_actions": 500, "max_evaluations": 4},
        "own_command_history": ["pixel.paint x=4 y=5"],
        "runner_feedback": {"ok": True, "exit_code": 0},
        "reward_feedback": {"overall": 0.42, "shape": 0.38, "text_match": 0.56},
    }


# {
#   責務: [正しい行動プログラムの見本を作る。]
#   処理: [
#     1: 許可された全種類のコマンドを含む辞書を返す。
#   ]
#   引数: [
#     なし。
#   ]
#   戻り値: [検証を通るプログラム辞書。]
# }
def valid_program() -> dict:
    """
    責務: 正しい行動プログラムの見本を作る。
    処理: 許可された全種類のコマンドを含む辞書を返す。
    引数: なし。
    戻り値: 検証を通るプログラム辞書。
    """
    return {
        "schema_version": 1,
        "ops": [
            {"cmd": "canvas.resolution.set", "args": {"width": 16, "height": 16}},
            {"cmd": "layer.add", "args": {"name": "背景"}},
            {"cmd": "layer.select", "args": {"name": "背景"}},
            {"cmd": "pixel.fill", "args": {"x": 0, "y": 0, "color": "#FFFFFF"}},
            {"cmd": "pixel.paint", "args": {"x": 4, "y": 5, "color": "#E33F45"}},
            {"cmd": "pixel.erase", "args": {"x": 4, "y": 5, "child": [1, 0]}},
            {"cmd": "detail.split", "args": {"x": 1, "y": 1}},
            {"cmd": "detail.split_region", "args": {"x": 2, "y": 2, "width": 4, "height": 4}},
            {"cmd": "detail.discard", "args": {"x": 1, "y": 1}},
            {"cmd": "layer.rename", "args": {"new_name": "前景", "layer": "背景"}},
            {"cmd": "layer.move", "args": {"direction": "up"}},
            {"cmd": "layer.visibility", "args": {"state": "off"}},
        ],
    }
