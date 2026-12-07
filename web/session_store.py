"""여럿이 함께 쓰는 공개 서버용 기록 저장소.

공개 주소(Streamlit Community Cloud)에서는 서버 하나를 모든 방문자가 같이 쓴다.
user_data 폴더에 쓰면 남의 기록과 알레르기가 섞이고 다른 사람에게 보이므로,
그곳에서는 브라우저 탭 하나의 세션 안에만 기록을 두고 탭을 닫으면 사라지게 한다.
함수 이름과 쓰는 법은 momeokji.storage 와 같다.
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from momeokji.storage import FEEDBACK_COLS

_KEY = "_momeokji_store"


def _s() -> dict:
    if _KEY not in st.session_state:
        st.session_state[_KEY] = {"feedback": [], "profile": {}, "checks": []}
    return st.session_state[_KEY]


def load_feedback() -> pd.DataFrame:
    return pd.DataFrame(_s()["feedback"], columns=FEEDBACK_COLS)


def add_feedback(menu_id: str, menu: str, label: int, source: str) -> None:
    _s()["feedback"].append({"시각": datetime.now().isoformat(timespec="seconds"), "메뉴ID": menu_id,
                             "메뉴": menu, "평가": int(label), "출처": source})


def clear_feedback() -> None:
    _s()["feedback"] = []


def load_profile() -> dict:
    return dict(_s()["profile"])


def save_profile(profile: dict) -> None:
    _s()["profile"] = dict(profile)


def save_check(result: dict) -> None:
    _s()["checks"].append({"시각": datetime.now().isoformat(timespec="seconds"), **{
        k: result[k] for k in ("expected_sum", "actual_sum", "gap", "within_tolerance", "coverage")
    }})


def load_checks() -> list[dict]:
    return list(_s()["checks"])


def delete_all() -> None:
    st.session_state[_KEY] = {"feedback": [], "profile": {}, "checks": []}
