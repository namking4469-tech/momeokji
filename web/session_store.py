"""브라우저 탭 하나의 세션 안에만 회원과 기록을 두는 저장소.

두 곳에서 쓴다.
- 공개 주소(Streamlit Community Cloud): 서버 하나를 모든 방문자가 같이 쓰니, 데이터베이스에 쓰면
  남의 기록과 알레르기가 섞이고 다른 사람에게 보인다. 그래서 회원가입한 회원도 탭 안에만 두고
  탭을 닫거나 새로고침하면 사라지게 한다.
- 시연 회원: 어디서 돌리든 시연 중에 남긴 기록은 세션에만 둔다. 다시 로그인하면 처음 상태로 돌아가
  같은 시연을 몇 번이고 되풀이할 수 있다.

함수 이름과 쓰는 법은 momeokji.storage 와 같다.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pandas as pd
import streamlit as st

from momeokji.storage import CHECK_KEYS, FEEDBACK_COLS, check_name, clean_conditions

_KEY = "_momeokji_members"


def _s() -> dict:
    if _KEY not in st.session_state:
        st.session_state[_KEY] = {}
    return st.session_state[_KEY]


KST = timezone(timedelta(hours=9))


def _now() -> str:
    # 공개 서버의 시계는 UTC라 한국 시각으로 바꿔 적는다.
    return datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S")


def start_demo(member: dict, records: pd.DataFrame) -> None:
    """시연 회원을 처음 상태로 세션에 올린다."""
    _s()[member["id"]] = {"id": member["id"], "name": member["name"], "kind": "demo",
                          "conditions": clean_conditions(member["conditions"]),
                          "feedback": records.to_dict(orient="records"), "checks": []}


def list_members() -> list[dict]:
    return [{"id": m["id"], "name": m["name"], "conditions": dict(m["conditions"]),
             "records": len(m["feedback"]), "kind": "user"}
            for m in _s().values() if m["kind"] == "user"]


def create_member(name: str, conditions: dict | None = None, kind: str = "user") -> dict:
    """kind "guest" 는 회원 없이 둘러보는 손님. 로그인 화면의 회원 목록에 나오지 않는다."""
    name = check_name(name)
    member_id = "s-" + uuid.uuid4().hex[:10]
    _s()[member_id] = {"id": member_id, "name": name, "kind": kind, "conditions": clean_conditions(conditions),
                       "feedback": [], "checks": []}
    return {"id": member_id, "name": name, "conditions": clean_conditions(conditions), "records": 0, "kind": kind}


def get_member(member_id: str) -> dict | None:
    m = _s().get(member_id)
    if not m:
        return None
    return {"id": m["id"], "name": m["name"], "conditions": dict(m["conditions"]),
            "records": len(m["feedback"]), "kind": m["kind"]}


def save_conditions(member_id: str, conditions: dict) -> None:
    if member_id in _s():
        _s()[member_id]["conditions"] = clean_conditions(conditions)


def delete_member(member_id: str) -> None:
    _s().pop(member_id, None)


def load_feedback(member_id: str) -> pd.DataFrame:
    m = _s().get(member_id)
    return pd.DataFrame(m["feedback"] if m else [], columns=FEEDBACK_COLS)


def add_feedback(member_id: str, menu_id: str, menu: str, label: int, source: str) -> None:
    if member_id in _s():
        _s()[member_id]["feedback"].append({"시각": _now(), "메뉴ID": menu_id, "메뉴": menu,
                                            "평가": int(label), "출처": source})


def clear_records(member_id: str) -> None:
    if member_id in _s():
        _s()[member_id]["feedback"] = []
        _s()[member_id]["checks"] = []


def save_check(member_id: str, result: dict) -> None:
    if member_id in _s():
        _s()[member_id]["checks"].append({"시각": _now(), **{k: result[k] for k in CHECK_KEYS}})


def load_checks(member_id: str) -> list[dict]:
    m = _s().get(member_id)
    return list(m["checks"]) if m else []
