import math

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import app
from momeokji.data import load_tables
from momeokji.ml import cluster_report, forecast_prices, similar_menus, train_preference
from momeokji.planner import PlanRequest, allowed_menus, make_plan, shopping_list
from momeokji.receipt import compare, match_ingredient

client = TestClient(app)


def test_tables_are_consistent():
    t = load_tables()
    assert len(t.menus) >= 50
    assert t.usage.shape[0] == len(t.menus)
    # 모든 메뉴의 재료비는 0보다 크다
    assert (t.menus["재료비"] > 0).all()


def test_allergy_is_hard_filter():
    t = load_tables()
    req = PlanRequest(allergens=["난류"], seed=3)
    for mid in allowed_menus(req):
        assert "난류" not in t.menus.at[mid, "알레르기"]
    res = make_plan(req)
    for s in res["slots"]:
        assert "난류" not in t.menus.at[s["메뉴ID"], "알레르기"]


def test_soy_allergy_checks_sauces():
    # 간장에 대두가 들어 있으므로 간장을 쓰는 메뉴는 빠져야 한다.
    t = load_tables()
    allowed = allowed_menus(PlanRequest(allergens=["대두"]))
    uses_soy_sauce = set(t.menu_ing[t.menu_ing["재료"] == "간장"]["메뉴ID"])
    assert not (set(allowed) & uses_soy_sauce)


def test_dislike_removes_menus():
    allowed = allowed_menus(PlanRequest(dislikes=["돼지고기"]))
    t = load_tables()
    assert all("돼지고기" not in t.menus.at[m, "재료목록"] for m in allowed)


def test_shopping_rounds_up_to_sale_unit():
    # 김치찌개 한 번: 대파 15g이 필요하지만 한 단(700g)을 산다.
    shop = shopping_list(["m01"], people=1)
    items = shop["items"].set_index("재료")
    assert items.at["대파", "살개수"] == 1
    assert items.at["대파", "남는g"] == pytest.approx(685)
    assert shop["total"] > shop["usage_total"]


def test_plan_respects_budget_when_possible():
    res = make_plan(PlanRequest(budget=25000, days=3, meals_per_day=2, seed=1))
    assert res["ok"]
    assert len(res["slots"]) == 6
    assert not res["over_budget"]
    assert res["total"] <= 25000


def test_plan_reports_min_budget_when_impossible():
    res = make_plan(PlanRequest(budget=3000, days=3, meals_per_day=2, seed=1))
    assert res["over_budget"]
    assert res["min_needed"] > 3000


def test_ml_parts():
    rep = cluster_report()
    assert rep["k"] == 8 and -1 <= rep["silhouette"] <= 1
    sim = similar_menus("m01", top=3)
    assert len(sim) == 3 and "m01" not in sim.index
    fc = forecast_prices()
    assert not fc["다음주예상"].isna().any()


def test_preference_needs_enough_records():
    few = pd.DataFrame({"메뉴ID": ["m01", "m02"], "평가": [1, 0]})
    assert not train_preference(few).trained
    many = pd.read_csv("data/feedback_example.csv", encoding="utf-8-sig")
    res = train_preference(many)
    assert res.trained and res.baseline is not None


def test_receipt_compare():
    shop = make_plan(PlanRequest(budget=25000, days=2, meals_per_day=2, seed=2))["shopping"]
    bought = [r for r in shop if not r["집에있음"]]
    fake = {"items": [{"name": r["재료"] + " 1팩", "quantity": 1, "price": int(r["금액"] * 1.05)} for r in bought]
            + [{"name": "봉투", "quantity": 1, "price": 100}], "total": 0}
    res = compare(fake, shop)
    assert res["within_tolerance"]
    assert math.isclose(res["gap"], 0.05, abs_tol=0.01)
    assert match_ingredient("유정란 10구") == "계란"


def test_api_plan_and_evaluate():
    r = client.post("/api/plan", json={"budget": 20000, "days": 2, "meals_per_day": 2, "seed": 5})
    assert r.status_code == 200
    body = r.json()
    plan = body["plan"]
    alt = client.post("/api/alternatives?slot=0", json={"budget": 20000, "days": 2, "meals_per_day": 2, "plan": plan})
    assert alt.status_code == 200 and alt.json()
    plan[0] = alt.json()[0]["메뉴ID"]
    ev = client.post("/api/evaluate", json={"budget": 20000, "days": 2, "meals_per_day": 2, "plan": plan})
    assert ev.status_code == 200 and ev.json()["plan"][0] == plan[0]


def test_api_rejects_unsafe_manual_plan():
    t = load_tables()
    egg = next(m for m in t.menus.index if "난류" in t.menus.at[m, "알레르기"])
    r = client.post("/api/evaluate", json={"allergens": ["난류"], "days": 1, "meals_per_day": 1, "plan": [egg]})
    assert r.status_code == 400


def test_api_bad_inputs_are_400_not_500():
    assert client.post("/api/evaluate", json={"plan": []}).status_code == 400
    not_image = {"image": ("a.png", b"not an image", "image/png")}
    r = client.post("/api/receipt", files=not_image, data={"shopping": "[]"})
    assert r.status_code == 400 and "사진을 열 수 없습니다" in r.json()["detail"]
    r = client.post("/api/photo-ingredients", files=not_image, data={"allergens": "{"})
    assert r.status_code == 400


def test_api_health_and_ai_without_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    from momeokji import ai
    monkeypatch.setattr(ai, "ai_available", lambda: False)
    assert client.get("/api/health").json()["ai"] is False
    r = client.post("/api/recipe", json={"menu_id": "m01"})
    assert r.status_code == 503


def test_recipe_parts_parser():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location(
        "build_recipe_menus", Path(__file__).resolve().parent.parent / "scripts" / "build_recipe_menus.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    items, _, servings = b.parse_parts("[ 2인분 ] 양파(50g), 참치(캔, 30g), 달걀 30g(1/2개), 굴소스(1.5Ts), 마늘(2쪽), 참깨 약간")
    got = dict(items)
    assert servings == 2
    assert got["양파"] == 50 and got["참치"] == 30 and got["달걀"] == 30
    assert got["굴소스"] == pytest.approx(22.5) and got["마늘"] == 10
    assert b.match_ingredient("달걀") == "계란" and b.match_ingredient("양파") == "양파"
    assert b.match_ingredient("파") == "대파" and b.match_ingredient("파프리카") == "파프리카"


def test_recipe_menus_show_db_steps():
    t = load_tables()
    recipe_ids = t.menus.index[t.menus["출처"] == "식품안전나라 레시피"]
    if len(recipe_ids) == 0:
        pytest.skip("레시피 DB 메뉴 표가 없다")
    mid = recipe_ids[0]
    r = client.post("/api/recipe", json={"menu_id": mid, "people": 1})
    assert r.status_code == 200
    body = r.json()
    assert body["steps"] and body["출처"] == "식품안전나라 레시피"
    # 레시피 메뉴도 재료비와 영양이 계산되어 있어야 한다
    assert t.menus.loc[recipe_ids, "재료비"].gt(0).all()
    assert t.menus.loc[recipe_ids, "열량kcal"].ge(350).all()
