"""데이터베이스, 회원 저장소, 시연 회원 시험."""
from __future__ import annotations

import json

import pytest
from sqlalchemy import insert
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateIndex, CreateTable

from momeokji import db
from momeokji.data import load_tables


@pytest.fixture()
def tmp_db(tmp_path, monkeypatch):
    """시험마다 빈 SQLite 파일을 새로 쓴다. 기본 데이터베이스(data/momeokji.db)는 건드리지 않는다."""
    url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    return db.ensure_database(db.get_engine(url))


def test_reference_tables_match_csv(tmp_db):
    counts = db.table_counts(tmp_db)
    t = load_tables()
    assert counts["menu"] == len(t.menus)
    assert counts["ingredient"] == len(t.ingredients)
    assert counts["menu_ingredient"] == len(t.menu_ing)
    assert counts["demo_member"] == 6
    assert counts["member"] == 0


def test_rebuild_keeps_user_tables(tmp_db):
    from momeokji import storage

    m = storage.create_member("다시 만들어도 남는 회원")
    storage.add_feedback(m["id"], "m01", "김치볶음밥", 1, "시험")
    db.build_reference(tmp_db)
    assert storage.get_member(m["id"]) is not None
    assert len(storage.load_feedback(m["id"])) == 1


def test_foreign_keys_are_enforced(tmp_db):
    with pytest.raises(IntegrityError):
        with tmp_db.begin() as conn:
            conn.execute(insert(db.menu_ingredient).values(menu_id="m01", ingredient="없는재료", grams=10, seq=0))
    with pytest.raises(IntegrityError):
        with tmp_db.begin() as conn:
            conn.execute(insert(db.feedback).values(member_id="없는회원", menu_id="m01", menu_name="x", label=1,
                                                    source="시험", created_at=db.datetime.now()))


def test_schema_compiles_for_postgresql():
    """같은 설계가 PostgreSQL용 DDL로도 바뀌는지 본다(서버 없이)."""
    dialect = postgresql.dialect()
    for md in (db.ref, db.user):
        for table in md.sorted_tables:
            sql = str(CreateTable(table).compile(dialect=dialect))
            assert sql.startswith("\nCREATE TABLE")
            for ix in table.indexes:
                str(CreateIndex(ix).compile(dialect=dialect))


def test_member_lifecycle(tmp_db):
    from momeokji import storage

    with pytest.raises(ValueError):
        storage.create_member("  ")
    m = storage.create_member("시험", {"budget": 30000, "모르는칸": 1})
    assert m["conditions"]["budget"] == 30000 and "모르는칸" not in m["conditions"]
    storage.save_conditions(m["id"], {**m["conditions"], "people": 2})
    assert storage.get_member(m["id"])["conditions"]["people"] == 2

    storage.add_feedback(m["id"], "m01", "김치볶음밥", 1, "시험")
    storage.save_check(m["id"], {"expected_sum": 1000, "actual_sum": 1050, "gap": 0.05,
                                 "within_tolerance": True, "coverage": 1.0})
    assert len(storage.load_feedback(m["id"])) == 1 and len(storage.load_checks(m["id"])) == 1

    storage.delete_member(m["id"])  # 기록과 영수증 확인도 함께 지워져야 한다(ON DELETE CASCADE)
    counts = db.table_counts(tmp_db)
    assert counts["member"] == counts["feedback"] == counts["receipt_check"] == 0


def test_demo_members_show_what_they_promise(tmp_db):
    """시연 회원마다 식단이 짜이고, 보여 주기로 한 것이 실제로 나온다."""
    from momeokji import storage
    from momeokji.ml import train_preference
    from momeokji.planner import PlanRequest, allowed_menus, make_plan

    t = load_tables()
    demos = {m["id"]: m for m in storage.demo_members()}
    assert len(demos) == 6

    def plan(mid):
        c = demos[mid]["conditions"]
        fb = storage.demo_feedback(mid)
        req = PlanRequest(budget=c["budget"], days=c["days"], meals_per_day=c["meals_per_day"], people=c["people"],
                          allergens=c["allergens"], dislikes=c["dislikes"], max_cook_min=c["max_cook_min"],
                          staples_at_home=c["staples_at_home"], seed=1,
                          feedback=fb[["메뉴ID", "평가"]].to_dict(orient="records"))
        res = make_plan(req)
        assert res["ok"], mid
        return req, res

    _, res = plan("demo-sua")
    for mid in res["plan"]:
        assert t.menus.at[mid, "조리분"] <= 20
        assert not {"오이", "가지"} & set(t.menus.at[mid, "재료목록"])

    req, res = plan("demo-minjae")
    assert len(allowed_menus(req)) < len(t.menus) / 2
    for mid in res["plan"]:
        assert not {"대두", "밀"} & set(t.menus.at[mid, "알레르기"])

    _, res = plan("demo-seoyeon")
    bought = {i["재료"] for i in res["shopping"] if not i["집에있음"]}
    assert bought & set(t.ingredients.index[t.ingredients["기본재료"].astype(bool)])

    _, res = plan("demo-junho")
    assert res["over_budget"]

    r = train_preference(storage.demo_feedback("demo-harin"))
    assert r.trained and r.beats_baseline

    r = train_preference(storage.demo_feedback("demo-jihun"))
    assert not r.trained


def test_api_members_lists_only_demo_members():
    from fastapi.testclient import TestClient

    from api.main import app

    got = TestClient(app).get("/api/members").json()["members"]
    assert [m["id"] for m in got] == [m["id"] for m in json.loads((db.DATA_DIR / "demo_members.json").read_text("utf-8"))]
    assert all(m["id"].startswith("demo-") for m in got)
    harin = next(m for m in got if m["id"] == "demo-harin")
    assert len(harin["feedback"]) == 36 and {f["label"] for f in harin["feedback"]} == {0, 1}
