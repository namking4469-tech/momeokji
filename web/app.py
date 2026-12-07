"""모먹지 웹 진입점.

웹 화면(ui.py), 휴대폰 앱이 부르는 API(/m/api/...), 앱의 웹 빌드(/mobile/)를 서버 하나에서 함께 연다.
공개 서버(Streamlit Community Cloud)에는 서버를 하나만 띄울 수 있고, 다른 주소에서 오는 요청은
막히기 때문에 이렇게 묶었다. 앱의 웹 빌드는 scripts/build_app_web.py 로 만든다.

실행:  streamlit run web/app.py
  웹 화면  http://localhost:8501
  앱 API   http://localhost:8501/m/api/health
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402
from starlette.routing import Mount  # noqa: E402
from starlette.staticfiles import StaticFiles  # noqa: E402

from api.main import app as api_app  # noqa: E402

routes = [Mount("/m", app=api_app)]
MOBILE = Path(__file__).resolve().parent / "mobile"
if MOBILE.is_dir():
    routes.append(Mount("/mobile", app=StaticFiles(directory=MOBILE, html=True)))

app = st.App("ui.py", routes=routes)
