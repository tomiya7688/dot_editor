"""一時ファイルへ書いてから置き換える、設定ファイル共通の保存処理。"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


# {
#   責務: [write_atomic_bytes: 同じフォルダの一時ファイルへ書いてから置き換え、途中失敗で元のファイルを壊さない]
#   処理: [
#     1: 親フォルダが無ければ作る
#     2: 同じフォルダに一時ファイルを作り、内容を書いて同期する
#     3: 一時ファイルを最終ファイルへ置き換える。途中で失敗したら一時ファイルを消して例外を送り直す
#   ]
#   引数: [target: 書き込み先のパス, data: 書く内容（バイト列）]
#   戻り値: [なし。書けなければOSErrorをそのまま送り直す]
#   副作用: [親フォルダを作ることがある。最終ファイルを置き換える。失敗時は一時ファイルを残さない]
#   エラー: [OSError（フォルダ作成・書込・同期・置換のいずれかで失敗した時）。内容がbytesでない等の型エラーもそのまま送り直す]
#   補足: [呼び出し側が、自分の種類の例外へ包み直す]
# }
def write_atomic_bytes(target, data):
    temporary = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            "wb", dir=target.parent, delete=False, suffix=".tmp"
        ) as handle:
            temporary = Path(handle.name)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    except BaseException:
        # 置換前に失敗した一時ファイルを残さない（OSError以外の型・中断も同じ扱い）。元のファイルは置換されていないので触らない
        if temporary is not None and temporary.exists():
            temporary.unlink(missing_ok=True)
        raise
