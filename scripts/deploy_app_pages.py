"""앱을 웹으로 빌드해 깃허브 Pages(gh-pages 브랜치)에 올린다.

실행:  .venv\Scripts\python scripts/deploy_app_pages.py
올라가는 주소:  https://<계정>.github.io/momeokji/

앱은 공개 서버(https://momeokji.streamlit.app/~/+/m)의 API를 부른다.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
DIST = APP / "dist"
BASE_URL = "/momeokji"


def run(cmd: list[str], cwd: Path, env: dict | None = None) -> str:
    print("$", " ".join(cmd))
    out = subprocess.run(cmd, cwd=cwd, env=env, check=True, capture_output=True, text=True, encoding="utf-8",
                         shell=sys.platform == "win32" and cmd[0] == "npx")
    return out.stdout.strip()


def main() -> None:
    shutil.rmtree(DIST, ignore_errors=True)
    env = {**os.environ, "EXPO_BASE_URL": BASE_URL}
    run(["npx", "expo", "export", "-p", "web"], APP, env)
    # 깃허브 Pages는 밑줄로 시작하는 폴더(_expo)를 숨기므로 Jekyll을 끈다.
    (DIST / ".nojekyll").write_text("", encoding="utf-8")

    remote = run(["git", "remote", "get-url", "origin"], ROOT)
    commit = run(["git", "rev-parse", "--short", "HEAD"], ROOT)
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp) / "site"
        shutil.copytree(DIST, site)
        run(["git", "init", "-b", "gh-pages"], site)
        run(["git", "add", "-A"], site)
        run(["git", "-c", "user.name=momeokji", "-c", "user.email=momeokji@users.noreply.github.com",
             "commit", "-m", f"앱 웹 빌드 ({commit})"], site)
        run(["git", "push", "--force", remote, "gh-pages"], site)
    print("올렸습니다. 몇 분 뒤 깃허브 Pages 주소에서 열립니다.")


if __name__ == "__main__":
    main()
