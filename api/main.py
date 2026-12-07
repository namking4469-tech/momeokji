"""모먹지 API 서버. 휴대폰 앱이 이 서버를 부른다.

실행:  uvicorn api.main:app --host 0.0.0.0 --port 8000
문서:  http://localhost:8000/docs

서버는 요청을 처리만 하고 기록을 남기지 않는다. 회원과 기록(좋아요·별로예요)은 앱이 휴대폰 안에 두고,
식단을 짤 때 함께 보낸다. 서버가 내주는 회원 정보는 지어낸 시연 회원(/api/members)뿐이다.
"""
from __future__ import annotations

import json
import math
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from momeokji import ai, storage
from momeokji.data import ALLERGENS, ingredient_names, load_tables, recipe_steps
from momeokji.ml import forecast_prices, menus_using, similar_menus, train_preference
from momeokji.planner import HEALTH_NOTICE, PlanRequest, allowed_menus, evaluate_plan, make_plan
from momeokji.receipt import compare

app = FastAPI(title="모먹지 API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

MAX_UPLOAD = 10 * 1024 * 1024


def _clean(o: Any) -> Any:
    """JSON으로 못 바꾸는 값(NaN, numpy 숫자)을 정리한다."""
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if hasattr(o, "item"):
        o = o.item()
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)):
        return None
    return o


class Feedback(BaseModel):
    menu_id: str
    label: int = Field(ge=0, le=1)


class PlanBody(BaseModel):
    budget: int = Field(20000, ge=0, le=1_000_000)
    days: int = Field(3, ge=1, le=14)
    meals_per_day: int = Field(2, ge=1, le=3)
    people: int = Field(1, ge=1, le=6)
    allergens: list[str] = []
    dislikes: list[str] = []
    max_cook_min: int | None = None
    staples_at_home: bool = True
    seed: int | None = None
    fixed: dict[int, str] = {}
    banned: list[str] = []
    feedback: list[Feedback] = []

    def to_request(self) -> PlanRequest:
        return PlanRequest(
            budget=self.budget, days=self.days, meals_per_day=self.meals_per_day, people=self.people,
            allergens=self.allergens, dislikes=self.dislikes, max_cook_min=self.max_cook_min,
            staples_at_home=self.staples_at_home, seed=self.seed, fixed=self.fixed, banned=self.banned,
            feedback=[{"메뉴ID": f.menu_id, "평가": f.label} for f in self.feedback],
        )


class EvaluateBody(PlanBody):
    plan: list[str]


class RecipeBody(BaseModel):
    menu_id: str
    people: int = Field(1, ge=1, le=6)


@app.get("/", include_in_schema=False)
def root():
    from fastapi.responses import RedirectResponse

    return RedirectResponse("/docs")


@app.get("/api/health")
def health():
    t = load_tables()
    return {"ok": True, "ai": ai.ai_available(), "model": ai.MODEL, "menus": len(t.menus),
            "price_source": t.price_source, "price_date": t.price_date}


@app.get("/api/members")
def members():
    """시연 회원 여섯 명과 그들이 미리 남겨 둔 기록. 앱의 로그인 화면이 쓴다."""
    out = []
    for m in storage.demo_members():
        fb = storage.demo_feedback(m["id"])
        out.append({**m, "feedback": [{"menu_id": r["메뉴ID"], "menu": r["메뉴"], "label": int(r["평가"])}
                                      for _, r in fb.iterrows()]})
    return {"members": out}


@app.get("/api/options")
def options():
    t = load_tables()
    return {
        "allergens": ALLERGENS,
        "ingredients": ingredient_names(t, staples=False),
        "staples": ingredient_names(t, staples=True),
        "notice": HEALTH_NOTICE,
        "price_source": t.price_source,
        "price_date": t.price_date,
    }


@app.post("/api/plan")
def plan(body: PlanBody):
    try:
        return _clean(make_plan(body.to_request()))
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/evaluate")
def evaluate(body: EvaluateBody):
    t = load_tables()
    if not body.plan:
        raise HTTPException(400, "식단이 비어 있습니다.")
    bad = [m for m in body.plan if m not in t.menus.index]
    if bad:
        raise HTTPException(400, f"없는 메뉴: {bad}")
    req = body.to_request()
    allergens = set(req.allergens)
    unsafe = [t.menus.at[m, "메뉴"] for m in body.plan if set(t.menus.at[m, "알레르기"]) & allergens]
    if unsafe:
        raise HTTPException(400, f"알레르기 재료가 든 메뉴가 있습니다: {unsafe}")
    return _clean(evaluate_plan(req, body.plan))


@app.post("/api/alternatives")
def alternatives(body: EvaluateBody, slot: int, top: int = 5):
    """한 칸의 메뉴를 바꿀 후보. 같은 조건(알레르기·싫은 재료)을 지키고 재료가 겹치는 것부터."""
    if not 0 <= slot < len(body.plan):
        raise HTTPException(400, "칸 번호가 맞지 않습니다.")
    req = body.to_request()
    allowed = allowed_menus(req)
    sim = similar_menus(body.plan[slot], allowed=allowed, top=top, exclude=body.plan)
    return _clean(sim.reset_index().to_dict(orient="records"))


@app.get("/api/menus/{menu_id}")
def menu(menu_id: str, people: int = 1):
    t = load_tables()
    if menu_id not in t.menus.index:
        raise HTTPException(404, "없는 메뉴입니다.")
    m = t.menus.loc[menu_id]
    rows = t.menu_ing[t.menu_ing["메뉴ID"] == menu_id]
    return _clean({
        "메뉴ID": menu_id, "메뉴": m["메뉴"], "갈래": m["갈래"], "조리분": int(m["조리분"]),
        "알레르기": m["알레르기"], "재료비": int(m["재료비"]),
        "영양": {k: float(m[k]) for k in ("열량kcal", "탄수화물g", "단백질g", "지방g", "나트륨mg")},
        "재료": [{"재료": r["재료"], "g": float(r["1인분g"]) * people} for _, r in rows.iterrows()],
    })


@app.post("/api/recipe")
def recipe(body: RecipeBody):
    t = load_tables()
    if body.menu_id not in t.menus.index:
        raise HTTPException(404, "없는 메뉴입니다.")
    db_steps = recipe_steps(body.menu_id)
    if db_steps:
        # 식품안전나라 레시피에서 온 메뉴는 원래 레시피의 순서를 그대로 보여 준다(AI를 부르지 않는다).
        tip = str(t.menus.at[body.menu_id, "팁"] or "").strip() if "팁" in t.menus.columns else ""
        tips = [x for x in (tip, "식품안전나라 레시피(1인분 기준). 인원이 늘면 양을 그만큼 곱하세요.") if x and x != "nan"]
        return {"steps": [s["설명"] for s in db_steps], "tips": tips, "출처": "식품안전나라 레시피"}
    rows = t.menu_ing[t.menu_ing["메뉴ID"] == body.menu_id]
    ings = [(r["재료"], float(r["1인분g"]) * body.people) for _, r in rows.iterrows()]
    try:
        return ai.cooking_steps(t.menus.at[body.menu_id, "메뉴"], ings, body.people)
    except ai.AIUnavailable as e:
        raise HTTPException(503, str(e)) from e
    except ai.AIFailed as e:
        raise HTTPException(502, str(e)) from e


async def _read_upload(file: UploadFile) -> bytes:
    data = await file.read()
    if not data:
        raise HTTPException(400, "빈 파일입니다.")
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "사진은 10MB까지 올릴 수 있습니다.")
    return data


@app.post("/api/receipt")
async def receipt(image: UploadFile = File(...), shopping: str = Form(...)):
    """영수증 사진과 식단의 장보기 목록(JSON 문자열)을 받아 예상 금액과 견준다."""
    data = await _read_upload(image)
    try:
        items = json.loads(shopping)
    except json.JSONDecodeError as e:
        raise HTTPException(400, "장보기 목록 형식이 맞지 않습니다.") from e
    try:
        parsed = ai.read_receipt(data)
    except ai.AIUnavailable as e:
        raise HTTPException(503, str(e)) from e
    except ai.BadImage as e:
        raise HTTPException(400, str(e)) from e
    except ai.AIFailed as e:
        raise HTTPException(502, str(e)) from e
    if not parsed.get("readable", True):
        return {"receipt": parsed, "comparison": None}
    return _clean({"receipt": parsed, "comparison": compare(parsed, items)})


@app.post("/api/photo-ingredients")
async def photo_ingredients(image: UploadFile = File(...), allergens: str = Form("[]"), dislikes: str = Form("[]")):
    data = await _read_upload(image)
    try:  # 사진을 Claude에게 보내기 전에 조건부터 확인한다
        req = PlanRequest(allergens=list(json.loads(allergens)), dislikes=list(json.loads(dislikes)))
    except (json.JSONDecodeError, TypeError) as e:
        raise HTTPException(400, "알레르기·싫어하는 재료 형식이 맞지 않습니다.") from e
    t = load_tables()
    vocab = ingredient_names(t, staples=False)
    try:
        found = ai.detect_ingredients(data, vocab)
    except ai.AIUnavailable as e:
        raise HTTPException(503, str(e)) from e
    except ai.BadImage as e:
        raise HTTPException(400, str(e)) from e
    except ai.AIFailed as e:
        raise HTTPException(502, str(e)) from e
    names = [i["name"] for i in found["items"] if i["confidence"] != "낮음"]
    menus = menus_using(names, allowed=allowed_menus(req), top=6)
    return _clean({"found": found, "menus": menus.reset_index().to_dict(orient="records")})


@app.get("/api/prices")
def prices():
    t = load_tables()
    ing = t.ingredients[~t.ingredients["기본재료"].astype(bool)]
    fc = forecast_prices(t)
    df = ing[["판매단위", "가격", "평년", "평년대비"]].join(fc[["다음주예상", "변화율"]])
    df = df.sort_values("평년대비")
    return _clean({"source": t.price_source, "date": t.price_date, "items": df.reset_index().to_dict(orient="records")})


@app.post("/api/preference")
def preference(feedback: list[Feedback]):
    import pandas as pd

    fb = pd.DataFrame([{"메뉴ID": f.menu_id, "평가": f.label} for f in feedback])
    res = train_preference(fb if not fb.empty else pd.DataFrame(columns=["메뉴ID", "평가"]))
    out = {k: v for k, v in res.__dict__.items() if k != "proba"}
    return _clean(out)
