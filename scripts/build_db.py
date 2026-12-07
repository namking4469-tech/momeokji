"""data/*.csv 로 데이터베이스를 새로 만든다.

    python scripts/build_db.py                 # 기본: data/momeokji.db (SQLite)
    DATABASE_URL=postgresql+psycopg://... python scripts/build_db.py

기준 자료(메뉴, 재료, 가격, 영양, 시연 회원)만 다시 만들고, 회원가입으로 생긴 회원과 기록은 그대로 둔다.
웹과 API는 CSV가 바뀐 것을 보면 스스로 다시 만들기 때문에, 이 명령은 미리 만들어 두거나 결과를 볼 때 쓴다.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from momeokji import db  # noqa: E402


def main() -> None:
    start = time.time()
    eng = db.get_engine()
    counts = db.build_reference(eng)
    print(f"데이터베이스: {db.describe()}")
    for name, n in db.table_counts(eng).items():
        mark = "" if name in counts else "  (사용자 자료, 그대로 둠)"
        print(f"  {name:<16}{n:>6}줄{mark}")
    print(f"{time.time() - start:.1f}초")


if __name__ == "__main__":
    main()
