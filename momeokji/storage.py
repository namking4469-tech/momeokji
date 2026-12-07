"""기록은 이 컴퓨터의 user_data 폴더에만 둔다. 회원 가입도 서버 저장도 없다.

먹은 것, 쓴 돈, 알레르기는 개인정보이고 알레르기는 건강 정보라 더 조심해야 한다(보고서 7장).
앱(휴대폰)은 기기 안(AsyncStorage)에 따로 저장하고, 서버는 받은 요청을 처리만 하고 남기지 않는다.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

USER_DIR = Path(__file__).resolve().parent.parent / "user_data"
FEEDBACK = USER_DIR / "feedback.csv"
PROFILE = USER_DIR / "profile.json"
CHECKS = USER_DIR / "receipt_checks.json"

FEEDBACK_COLS = ["시각", "메뉴ID", "메뉴", "평가", "출처"]


def _ensure() -> None:
    USER_DIR.mkdir(parents=True, exist_ok=True)


def load_feedback() -> pd.DataFrame:
    if not FEEDBACK.exists():
        return pd.DataFrame(columns=FEEDBACK_COLS)
    return pd.read_csv(FEEDBACK, encoding="utf-8-sig")


def add_feedback(menu_id: str, menu: str, label: int, source: str) -> None:
    """label 1 = 해 먹었고 괜찮았다, 0 = 바꿔 달라고 했거나 별로였다."""
    _ensure()
    row = pd.DataFrame([{"시각": datetime.now().isoformat(timespec="seconds"), "메뉴ID": menu_id,
                         "메뉴": menu, "평가": int(label), "출처": source}])
    row.to_csv(FEEDBACK, mode="a", header=not FEEDBACK.exists(), index=False, encoding="utf-8-sig")


def clear_feedback() -> None:
    if FEEDBACK.exists():
        FEEDBACK.unlink()


def load_profile() -> dict:
    if PROFILE.exists():
        return json.loads(PROFILE.read_text(encoding="utf-8"))
    return {}


def save_profile(profile: dict) -> None:
    _ensure()
    PROFILE.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")


def save_check(result: dict) -> None:
    _ensure()
    items = json.loads(CHECKS.read_text(encoding="utf-8")) if CHECKS.exists() else []
    items.append({"시각": datetime.now().isoformat(timespec="seconds"), **{
        k: result[k] for k in ("expected_sum", "actual_sum", "gap", "within_tolerance", "coverage")
    }})
    CHECKS.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def load_checks() -> list[dict]:
    return json.loads(CHECKS.read_text(encoding="utf-8")) if CHECKS.exists() else []


def delete_all() -> None:
    """내 기록 모두 지우기."""
    for f in (FEEDBACK, PROFILE, CHECKS):
        if f.exists():
            f.unlink()
