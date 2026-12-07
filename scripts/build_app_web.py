"""앱을 웹으로 빌드해 web/mobile 에 넣는다.

실행:  .venv\Scripts\python scripts/build_app_web.py
그다음 web/mobile 을 커밋해 main에 올리면 공개 서버가 새 앱을 내준다.

공개 서버(Streamlit Community Cloud)는 다른 주소에서 오는 요청을 막기 때문에,
앱 화면도 API와 같은 서버에서 내준다. 주소는 https://momeokji.streamlit.app/~/+/mobile/ 이다.
Streamlit Cloud는 /~/+/ 아래 요청을 앞의 /~/+ 를 떼고 서버로 넘기므로,
빌드할 때 화면 파일 주소 앞에 /~/+/mobile 을 붙인다.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
OUT = ROOT / "web" / "mobile"
BASE_URL = "/~/+/mobile"


def main() -> None:
    dist = APP / "dist"
    shutil.rmtree(dist, ignore_errors=True)
    env = {**os.environ, "EXPO_BASE_URL": BASE_URL}
    subprocess.run("npx expo export -p web", cwd=APP, env=env, check=True, shell=True)
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(dist, OUT)
    (OUT / "metadata.json").unlink(missing_ok=True)
    print(f"{OUT} 에 넣었습니다.")


if __name__ == "__main__":
    sys.exit(main())
