"""회원과 기록을 데이터베이스(momeokji/db.py)에 둔다.

회원가입은 별명과 조건만 받는다. 비밀번호와 이메일은 받지 않는다.
먹은 것, 쓴 돈, 알레르기는 개인정보이고 알레르기는 건강 정보라(보고서 7장)
이 저장소는 자기 컴퓨터에서 돌릴 때만 쓴다. 여럿이 쓰는 공개 서버에서는 web/session_store.py 가
같은 함수로 브라우저 탭 안에만 기록을 둔다. 앱(휴대폰)은 기기 안(AsyncStorage)에 저장한다.

시연 회원(demo_member)은 기준 자료라 여기서 읽기만 한다. 시연 중에 남긴 기록은 세션에만 둔다.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime

import pandas as pd
from sqlalchemy import delete, func, insert, select, update

from . import db

FEEDBACK_COLS = ["시각", "메뉴ID", "메뉴", "평가", "출처"]
CHECK_KEYS = ("expected_sum", "actual_sum", "gap", "within_tolerance", "coverage")

DEFAULT_CONDITIONS = {
    "budget": 20000, "days": 3, "meals_per_day": 2, "people": 1, "allergens": [], "dislikes": [],
    "max_cook_min": None, "staples_at_home": True, "use_preference": True,
}


def _eng():
    return db.ensure_database()


def _now() -> datetime:
    return datetime.now().replace(microsecond=0)


def clean_conditions(c: dict | None) -> dict:
    """빠진 항목은 기본값으로 채우고 모르는 항목은 버린다."""
    out = dict(DEFAULT_CONDITIONS)
    out.update({k: v for k, v in (c or {}).items() if k in DEFAULT_CONDITIONS})
    return out


def check_name(name: str) -> str:
    name = (name or "").strip()
    if not name:
        raise ValueError("별명을 넣어 주세요.")
    if len(name) > 20:
        raise ValueError("별명은 20자까지입니다.")
    return name


# ---------------------------------------------------------------- 시연 회원

def demo_members() -> list[dict]:
    """시연 회원 목록. 화면의 로그인 카드와 앱의 /api/members 가 쓴다."""
    with _eng().connect() as conn:
        rows = conn.execute(select(db.demo_member).order_by(db.demo_member.c.sort_order)).mappings().all()
        counts = dict(conn.execute(
            select(db.demo_feedback.c.member_id, func.count()).group_by(db.demo_feedback.c.member_id)).all())
    return [{"id": r["member_id"], "name": r["name"], "intro": r["intro"], "demo_point": r["demo_point"],
             "conditions": clean_conditions(json.loads(r["conditions"])), "records": counts.get(r["member_id"], 0),
             "kind": "demo"} for r in rows]


def demo_feedback(member_id: str) -> pd.DataFrame:
    """시연 회원이 미리 남겨 둔 기록."""
    stmt = (select(db.demo_feedback.c.menu_id, db.menu.c.name, db.demo_feedback.c.label)
            .join(db.menu, db.menu.c.menu_id == db.demo_feedback.c.menu_id)
            .where(db.demo_feedback.c.member_id == member_id)
            .order_by(db.demo_feedback.c.seq))
    with _eng().connect() as conn:
        rows = conn.execute(stmt).all()
    return pd.DataFrame([{"시각": "", "메뉴ID": m, "메뉴": n, "평가": int(lab), "출처": "시연 자료"} for m, n, lab in rows],
                        columns=FEEDBACK_COLS)


# ---------------------------------------------------------------- 회원

def list_members() -> list[dict]:
    t, f = db.member, db.feedback
    n = select(f.c.member_id, func.count().label("n")).group_by(f.c.member_id).subquery()
    stmt = (select(t, func.coalesce(n.c.n, 0).label("records"))
            .outerjoin(n, n.c.member_id == t.c.member_id).order_by(t.c.created_at))
    with _eng().connect() as conn:
        rows = conn.execute(stmt).mappings().all()
    return [{"id": r["member_id"], "name": r["name"], "conditions": clean_conditions(json.loads(r["conditions"])),
             "records": int(r["records"]), "kind": "user"} for r in rows]


def create_member(name: str, conditions: dict | None = None) -> dict:
    name = check_name(name)
    member_id = "u-" + uuid.uuid4().hex[:10]
    cond = clean_conditions(conditions)
    with _eng().begin() as conn:
        conn.execute(insert(db.member).values(member_id=member_id, name=name,
                                              conditions=json.dumps(cond, ensure_ascii=False), created_at=_now()))
    return {"id": member_id, "name": name, "conditions": cond, "records": 0, "kind": "user"}


def get_member(member_id: str) -> dict | None:
    return next((m for m in list_members() if m["id"] == member_id), None)


def save_conditions(member_id: str, conditions: dict) -> None:
    with _eng().begin() as conn:
        conn.execute(update(db.member).where(db.member.c.member_id == member_id)
                     .values(conditions=json.dumps(clean_conditions(conditions), ensure_ascii=False)))


def delete_member(member_id: str) -> None:
    """회원과 그 회원의 기록, 영수증 확인 결과를 모두 지운다(외래 키 ON DELETE CASCADE)."""
    with _eng().begin() as conn:
        conn.execute(delete(db.member).where(db.member.c.member_id == member_id))


# ---------------------------------------------------------------- 기록

def load_feedback(member_id: str) -> pd.DataFrame:
    f = db.feedback
    stmt = select(f).where(f.c.member_id == member_id).order_by(f.c.created_at, f.c.id)
    with _eng().connect() as conn:
        rows = conn.execute(stmt).mappings().all()
    return pd.DataFrame([{"시각": r["created_at"].isoformat(), "메뉴ID": r["menu_id"], "메뉴": r["menu_name"],
                          "평가": int(r["label"]), "출처": r["source"]} for r in rows], columns=FEEDBACK_COLS)


def add_feedback(member_id: str, menu_id: str, menu: str, label: int, source: str) -> None:
    """label 1 = 해 먹었고 괜찮았다, 0 = 바꿔 달라고 했거나 별로였다."""
    with _eng().begin() as conn:
        conn.execute(insert(db.feedback).values(member_id=member_id, menu_id=menu_id, menu_name=menu,
                                                label=int(label), source=source, created_at=_now()))


def clear_records(member_id: str) -> None:
    """기록과 영수증 확인 결과만 지우고 회원과 조건은 둔다."""
    with _eng().begin() as conn:
        conn.execute(delete(db.feedback).where(db.feedback.c.member_id == member_id))
        conn.execute(delete(db.receipt_check).where(db.receipt_check.c.member_id == member_id))


def save_check(member_id: str, result: dict) -> None:
    with _eng().begin() as conn:
        conn.execute(insert(db.receipt_check).values(
            member_id=member_id, created_at=_now(),
            expected_sum=int(result["expected_sum"]), actual_sum=int(result["actual_sum"]),
            gap=float(result["gap"]), within_tolerance=bool(result["within_tolerance"]),
            coverage=float(result["coverage"])))


def load_checks(member_id: str) -> list[dict]:
    c = db.receipt_check
    with _eng().connect() as conn:
        rows = conn.execute(select(c).where(c.c.member_id == member_id).order_by(c.c.id)).mappings().all()
    return [{"시각": r["created_at"].isoformat(), **{k: r[k] for k in CHECK_KEYS}} for r in rows]
