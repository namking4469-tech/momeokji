"""모먹지 웹 진입점.

웹 화면(ui.py)과 휴대폰 앱이 부르는 API(/m/api/...)를 서버 하나에서 함께 연다.
공개 서버(Streamlit Community Cloud)에는 서버를 하나만 띄울 수 있어서 이렇게 묶었다.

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

from api.main import app as api_app  # noqa: E402

app = st.App("ui.py", routes=[Mount("/m", app=api_app)])
