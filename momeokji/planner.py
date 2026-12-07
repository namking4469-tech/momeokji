"""식단 구성기.

예산, 기간, 인원, 못 먹는 것을 넣으면 그 기간의 식단표, 장보기 목록, 실제로 낼 금액이 나온다.

규칙
- 알레르기 재료가 든 메뉴는 점수와 상관없이 후보에서 뺀다. 양념(간장의 대두·밀 등)도 검사한다.
- 싫어하는 재료는 알레르기와 따로 받아서 역시 후보에서 뺀다.
- 장보기 금액은 파는 단위로 올림해서 계산한다(대파 한 대가 아니라 한 단 값).
- 이미 산 재료가 남아 있으면 그 재료를 쓰는 메뉴가 싸게 계산되므로, 남는 재료를 다음 끼니에 쓰게 된다.
- 같은 메뉴, 같은 묶음(KMeans), 같은 갈래가 연달아 나오면 벌점을 준다.
"""
from __future__ import annotations

import math
import random
from dataclasses import asdict, dataclass, field

import pandas as pd

from .data import NUTRIENTS, Tables, load_tables
from .ml import menu_clusters, menus_using, train_preference

MEAL_NAMES = {1: ["저녁"], 2: ["점심", "저녁"], 3: ["아침", "점심", "저녁"]}

# 1일 영양성분 기준치(식품 등의 표시기준). 일반 정보로만 보여 준다.
DAILY_REFERENCE = {"열량kcal": 2000, "탄수화물g": 324, "단백질g": 55, "지방g": 54, "나트륨mg": 2000}

HEALTH_NOTICE = (
    "영양 수치는 재료 표준값으로 어림한 일반 정보입니다. 질환 때문에 식단을 관리해야 한다면 "
    "의사나 영양사와 상의하세요. 가공식품의 알레르기 성분은 제품마다 다르니 포장지 표시를 꼭 확인하세요."
)


@dataclass
class PlanRequest:
    budget: int = 20000
    days: int = 3
    meals_per_day: int = 2
    people: int = 1
    allergens: list[str] = field(default_factory=list)
    dislikes: list[str] = field(default_factory=list)
    max_cook_min: int | None = None
    staples_at_home: bool = True
    seed: int | None = None
    fixed: dict[int, str] = field(default_factory=dict)      # 칸 번호 -> 메뉴ID (바꿔 주기에서 고정)
    banned: list[str] = field(default_factory=list)          # 이번 식단에서 빼 달라고 한 메뉴
    feedback: list[dict] = field(default_factory=list)       # [{"메뉴ID": "m01", "평가": 1}, ...]
    attempts: int = 150

    def validate(self) -> None:
        if not 1 <= self.days <= 14:
            raise ValueError("기간은 1~14일 사이로 넣어 주세요.")
        if self.meals_per_day not in MEAL_NAMES:
            raise ValueError("하루 끼니는 1~3끼 사이로 넣어 주세요.")
        if not 1 <= self.people <= 6:
            raise ValueError("인원은 1~6명 사이로 넣어 주세요.")
        if self.budget < 0:
            raise ValueError("예산은 0원 이상이어야 합니다.")


def allowed_menus(req: PlanRequest, tables: Tables | None = None) -> list[str]:
    t = tables or load_tables()
    m = t.menus
    allergens = set(req.allergens)
    dislikes = set(req.dislikes)
    ok = m["알레르기"].apply(lambda a: not (set(a) & allergens))
    ok &= m["재료목록"].apply(lambda lst: not (set(lst) & dislikes))
    if req.max_cook_min:
        ok &= m["조리분"] <= req.max_cook_min
    ok &= ~m.index.isin(req.banned)
    return m.index[ok].tolist()


def _counted(t: Tables, staples_at_home: bool) -> set[str]:
    ing = t.ingredients
    if staples_at_home:
        return set(ing.index[~ing["기본재료"].astype(bool)])
    return set(ing.index)


def shopping_list(menu_ids: list[str], people: int = 1, staples_at_home: bool = True,
                  tables: Tables | None = None) -> dict:
    """메뉴 목록을 장보기 목록으로 바꾼다. 파는 단위로 올림한다."""
    t = tables or load_tables()
    ing = t.ingredients
    counts = pd.Series(menu_ids).value_counts()
    need = (
        t.menu_ing[t.menu_ing["메뉴ID"].isin(counts.index)]
        .assign(횟수=lambda d: d["메뉴ID"].map(counts))
        .assign(필요g=lambda d: d["1인분g"] * d["횟수"] * people)
        .groupby("재료", as_index=False)["필요g"].sum()
    )
    need = need.merge(
        ing[["분류", "판매단위", "단위g", "가격", "평년", "g당가격", "기본재료", "오래보관"]].reset_index(),
        on="재료", how="left",
    )
    need["집에있음"] = need["기본재료"].astype(bool) & staples_at_home
    need["살개수"] = need.apply(lambda r: 0 if r["집에있음"] else math.ceil(r["필요g"] / r["단위g"] - 1e-9), axis=1)
    need["금액"] = (need["살개수"] * need["가격"]).astype(int)
    need["사용량기준금액"] = (need["필요g"] * need["g당가격"]).where(~need["집에있음"], 0).round().astype(int)
    need["남는g"] = (need["살개수"] * need["단위g"] - need["필요g"]).where(~need["집에있음"], 0).clip(lower=0).round(1)
    # 오래 두고 먹는 재료(캔, 면, 냉동)는 남아도 버리지 않는다고 본다.
    need["버릴수있는금액"] = (need["남는g"] * need["g당가격"]).where(~need["오래보관"].astype(bool), 0).round().astype(int)
    need["평년보다쌈"] = need["가격"] < need["평년"] * 0.95
    need = need.sort_values(["집에있음", "분류", "금액"], ascending=[True, True, False])
    buy = need[~need["집에있음"]]
    return {
        "items": need,
        "total": int(buy["금액"].sum()),
        "usage_total": int(buy["사용량기준금액"].sum()),
        "waste_value": int(buy["버릴수있는금액"].sum()),
    }


def _preference_scores(req: PlanRequest) -> tuple[dict[str, float], dict | None]:
    if not req.feedback:
        return {}, None
    fb = pd.DataFrame(req.feedback)
    if not {"메뉴ID", "평가"} <= set(fb.columns):
        return {}, None
    res = train_preference(fb)
    info = {"n": res.n_records, "trained": res.trained, "used": res.trained and res.beats_baseline,
            "accuracy": res.accuracy, "baseline": res.baseline, "message": res.message}
    if res.trained and res.beats_baseline:
        return res.proba, info
    return {}, info


def make_plan(req: PlanRequest, tables: Tables | None = None) -> dict:
    req.validate()
    t = tables or load_tables()
    menus = t.menus
    ing = t.ingredients
    clusters = menu_clusters()
    cand = allowed_menus(req, t)
    for mid in req.fixed.values():
        if mid not in menus.index:
            raise ValueError(f"없는 메뉴입니다: {mid}")

    meal_names = MEAL_NAMES[req.meals_per_day]
    n_slots = req.days * req.meals_per_day
    if not cand and len(req.fixed) < n_slots:
        return {"ok": False, "error": "조건에 맞는 메뉴가 하나도 없습니다. 알레르기, 싫어하는 재료, 조리 시간 조건을 줄여 보세요."}

    counted = _counted(t, req.staples_at_home)
    recipe = {
        mid: [(r["재료"], float(r["1인분g"]) * req.people)
              for _, r in t.menu_ing[t.menu_ing["메뉴ID"] == mid].iterrows()]
        for mid in set(cand) | set(req.fixed.values())
    }
    unit_g = ing["단위g"].to_dict()
    price = ing["가격"].to_dict()
    cheap = set(ing.index[ing["가격"] < ing["평년"] * 0.95])
    pref, pref_info = _preference_scores(req)

    gprice = (ing["가격"] / ing["단위g"]).to_dict()
    keeps = set(ing.index[ing["오래보관"].astype(bool)])
    main = {mid: (menus.at[mid, "주재료"] or [None])[0] for mid in recipe}
    kind = menus["갈래"].to_dict()
    cook = menus["조리분"].to_dict()
    group = clusters.to_dict()
    cheap_n = {mid: sum(1 for name, _ in recipe[mid] if name in cheap and name in counted) for mid in recipe}

    def run(rng: random.Random) -> tuple[list[str], float, int, int]:
        stock: dict[str, float] = {}
        plan: list[str] = []
        penalty = 0.0
        spent = 0
        for s in range(n_slots):
            day, meal = divmod(s, req.meals_per_day)
            if s in req.fixed:
                choice = req.fixed[s]
                pen_choice = 0.0
            else:
                scored = []
                for mid in cand:
                    extra = 0.0
                    for name, g in recipe[mid]:
                        if name not in counted:
                            continue
                        lack = g - stock.get(name, 0.0)
                        if lack > 0:
                            extra += math.ceil(lack / unit_g[name] - 1e-9) * price[name]
                    pen = 0.0
                    used = plan.count(mid)
                    if used:
                        pen += 4000 * used
                        if mid in plan[day * req.meals_per_day:]:
                            pen += 6000
                    if plan:
                        prev = plan[-1]
                        if group[prev] == group[mid]:
                            pen += 1500
                        if kind[prev] == kind[mid]:
                            pen += 800
                        if main[prev] == main[mid]:
                            pen += 700
                        pen += 500 * sum(1 for p in plan if main[p] == main[mid])
                    if meal_names[meal] == "아침" and cook[mid] > 15:
                        pen += 2500
                    pen -= 150 * cheap_n[mid]
                    if pref:
                        pen -= (pref.get(mid, 0.5) - 0.5) * 3000
                    scored.append((extra + pen, pen, mid))
                scored.sort()
                top = scored[:7]
                best = top[0][0]
                weights = [math.exp(-(sc - best) / 1500.0) for sc, _, _ in top]
                _, pen_choice, choice = rng.choices(top, weights=weights, k=1)[0]
            penalty += pen_choice
            for name, g in recipe[choice]:
                if name not in counted:
                    continue
                have = stock.get(name, 0.0)
                if have < g:
                    units = math.ceil((g - have) / unit_g[name] - 1e-9)
                    have += units * unit_g[name]
                    spent += units * price[name]
                stock[name] = have - g
            plan.append(choice)
        waste = sum(left * gprice[n] for n, left in stock.items() if n not in keeps)
        return plan, penalty, spent, int(round(waste))

    rng = random.Random(req.seed)
    best_ok, best_any = None, None
    for _ in range(max(1, req.attempts)):
        plan, penalty, spent, waste = run(random.Random(rng.random()))
        objective = spent * 0.15 + penalty + waste * 0.6
        item = (objective, spent, plan)
        if best_any is None or spent < best_any[1]:
            best_any = item
        if spent <= req.budget and (best_ok is None or objective < best_ok[0]):
            best_ok = item

    chosen = best_ok or best_any
    _, total, plan = chosen
    over = best_ok is None
    shop = shopping_list(plan, req.people, req.staples_at_home, t)
    warnings = []
    if len(set(plan)) < len(plan) and len(cand) < n_slots * 2:
        msg = f"조건에 맞는 메뉴가 {len(cand)}개뿐이라 같은 메뉴가 되풀이됩니다."
        if {"대두", "밀"} & set(req.allergens):
            msg += " 간장·고추장·된장·굴소스에 대두와 밀이 들어 있어 이 알레르기를 고르면 메뉴가 크게 줄어듭니다."
        warnings.append(msg)
    res = _result(req, t, plan, shop, over, best_any[1], pref_info, clusters)
    res["warnings"] = warnings
    return res


def evaluate_plan(req: PlanRequest, plan: list[str], tables: Tables | None = None) -> dict:
    """사용자가 메뉴를 직접 바꾼 식단을 다시 계산한다."""
    t = tables or load_tables()
    shop = shopping_list(plan, req.people, req.staples_at_home, t)
    res = _result(req, t, plan, shop, shop["total"] > req.budget, shop["total"], None, menu_clusters())
    gap = shop["total"] - req.budget
    res["budget_message"] = (
        f"바꾼 식단은 예산보다 {gap:,}원 많습니다." if gap > 0 else f"바꾼 식단은 예산 {req.budget:,}원 가운데 {shop['total']:,}원을 씁니다."
    )
    return res


def _result(req: PlanRequest, t: Tables, plan: list[str], shop: dict, over: bool,
            min_total: int, pref_info: dict | None, clusters: pd.Series) -> dict:
    menus = t.menus
    meal_names = MEAL_NAMES[req.meals_per_day]
    slots = []
    for s, mid in enumerate(plan):
        day, meal = divmod(s, req.meals_per_day)
        row = menus.loc[mid]
        slots.append({
            "칸": s, "일차": day + 1, "끼니": meal_names[meal], "메뉴ID": mid, "메뉴": row["메뉴"],
            "갈래": row["갈래"], "묶음": int(clusters[mid]), "조리분": int(row["조리분"]),
            "주재료": row["주재료"], "열량kcal": float(row["열량kcal"]) * 1.0,
        })

    # 하루 평균 영양 (1인 기준)
    per_day = (
        menus.loc[plan, NUTRIENTS].assign(일차=[s // req.meals_per_day + 1 for s in range(len(plan))])
        .groupby("일차")[NUTRIENTS].sum().round(1)
    )
    avg = per_day.mean().round(1).to_dict()
    ref_pct = {k: round(avg[k] / v * 100) for k, v in DAILY_REFERENCE.items()}

    items = shop["items"]
    leftovers = items[(items["남는g"] > 0) & (~items["오래보관"].astype(bool))][["재료", "남는g", "버릴수있는금액"]]
    allowed = allowed_menus(req, t)
    next_use = menus_using(leftovers["재료"].tolist(), allowed=[m for m in allowed if m not in plan], top=3)

    budget_msg = (
        f"예산 {req.budget:,}원 안에 맞는 식단을 찾지 못했습니다. 이 조건으로는 최소 {int(round(min_total)):,}원쯤 듭니다."
        if over else f"예산 {req.budget:,}원 가운데 {shop['total']:,}원을 씁니다."
    )
    return {
        "ok": True,
        "request": asdict(req),
        "slots": slots,
        "plan": plan,
        "shopping": items.to_dict(orient="records"),
        "total": shop["total"],
        "usage_total": shop["usage_total"],
        "waste_value": shop["waste_value"],
        "budget": req.budget,
        "over_budget": over,
        "min_needed": int(round(min_total)),
        "budget_message": budget_msg,
        "nutrition_per_day": per_day.reset_index().to_dict(orient="records"),
        "nutrition_avg": avg,
        "nutrition_ref_pct": ref_pct,
        "leftovers": leftovers.to_dict(orient="records"),
        "leftover_menus": next_use.reset_index().to_dict(orient="records"),
        "preference": pref_info,
        "price_source": t.price_source,
        "price_date": t.price_date,
        "notice": HEALTH_NOTICE,
        "warnings": [],
    }
