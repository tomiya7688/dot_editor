"""requirements*.txtとプロジェクト本体の導入状態を調べ、足りない時だけ非0で終わる。"""

from __future__ import annotations

import json
from importlib import metadata
from pathlib import Path
import sys
from urllib.parse import urlparse
from urllib.request import url2pathname

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENT_FILES = ("requirements.txt", "requirements-build.txt")
PROJECT_NAME = "hyper-dot-editor"


# {
#   責務: [missing_requirements: 導入されていない、または版が合わない要件を列挙する]
#   処理: [1: requirements*.txtを読む, 2: 環境マーカーが現在の環境で偽の要件は対象外として飛ばす, 3: 各要件が導入済みで版条件を満たすか調べる, 4: 本体が編集可能導入でこのrootを指すか調べる]
#   引数: []
#   戻り値: [足りない要件の説明文のリスト（全て満たせば空）]
# }
def missing_requirements() -> list[str]:
    try:
        from packaging.requirements import Requirement
    except ImportError:
        # packagingが無い新規環境は、導入が必要とみなす。
        return ["packaging is not installed"]
    missing: list[str] = []
    for name in REQUIREMENT_FILES:
        for raw in (ROOT / name).read_text(encoding="utf-8").splitlines():
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            requirement = Requirement(line)
            # 環境マーカー（例: sys_platform == "win32"）が現在の環境で偽なら、この要件は対象外なので確認しない。
            if requirement.marker is not None and not requirement.marker.evaluate():
                continue
            try:
                version = metadata.version(requirement.name)
            except metadata.PackageNotFoundError:
                missing.append(f"{requirement.name}: not installed")
                continue
            if not requirement.specifier.contains(version, prereleases=True):
                missing.append(
                    f"{requirement.name}: {version} does not satisfy {requirement.specifier}"
                )
    try:
        distribution = metadata.distribution(PROJECT_NAME)
        direct_url = json.loads(distribution.read_text("direct_url.json") or "{}")
        editable = direct_url.get("dir_info", {}).get("editable") is True
        same_root = Path(url2pathname(urlparse(direct_url.get("url", "")).path)).resolve() == ROOT
        if not (editable and same_root):
            missing.append(f"{PROJECT_NAME}: not an editable install of this directory")
    except (metadata.PackageNotFoundError, ValueError):
        missing.append(f"{PROJECT_NAME}: not installed")
    return missing


# {
#   責務: [main: 依存が揃っているかを終了コードで返す]
#   処理: [不足を標準出力へ表示し、揃っていれば0、不足があれば1を返す]
#   引数: []
#   戻り値: [0=揃っている, 1=導入が必要]
# }
def main() -> int:
    missing = missing_requirements()
    for item in missing:
        print(f"missing: {item}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
