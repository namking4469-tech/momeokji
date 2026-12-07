"""데이터 표를 읽고 Pandas로 합친다.

표는 다섯 장이다(발표 자료 분석 보고서 3장).
- menus.csv            메뉴: 이름, 갈래, 조리법, 조리 시간, 매운 정도, 국물
- ingredients.csv      재료: 분류, 파는 단위, 알레르기 표시
- menu_ingredients.csv 메뉴별 재료: 1인분 사용량(g)
- prices.csv           가격: 조사일, 소매가, 1주 전·1개월 전·1년 전·평년 가격 (KAMIS 응답과 같은 꼴)
- nutrition.csv        영양: 재료 100g당 열량, 탄수화물, 단백질, 지방, 나트륨

실제 자료가 있으면 예시 값보다 먼저 쓴다. 순서는 아래와 같다.
- data/prices_kamis.csv   KAMIS Open API로 받은 오늘 가격 (scripts/fetch_kamis.py, 인증 키 필요)
- data/prices_real.csv    aT 월별 소매가와 한국소비자원 참가격 (scripts/build_real_data.py)
- data/nutrition_real.csv 식약처 식품영양성분 DB (scripts/build_real_data.py)
- data/price_history.csv  재료별 가격 흐름. 다음 주 가격 어림에 쓴다.

메뉴는 팀이 만든 menus.csv 에 식품안전나라 레시피 DB에서 만든 menus_recipe.csv 를 더한다.
만드는 법은 recipe_steps.csv 에 있다(recipe_steps 함수).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# 식품 등의 표시기준에 따른 알레르기 유발물질 22종
ALLERGENS = [
    "난류", "우유", "메밀", "땅콩", "대두", "밀", "고등어", "게", "새우", "돼지고기",
    "복숭아", "토마토", "아황산류", "호두", "닭고기", "쇠고기", "오징어", "조개류", "잣",
    "아몬드", "전복", "굴",
]

NUTRIENTS = ["열량kcal", "탄수화물g", "단백질g", "지방g", "나트륨mg"]


def _read(name: str, data_dir: Path) -> pd.DataFrame:
    return pd.read_csv(data_dir / name, encoding="utf-8-sig")


@dataclass(frozen=True)
class Tables:
    menus: pd.DataFrame          # 메뉴 한 줄에 재료비·영양·알레르기까지 붙인 표 (index: 메뉴ID)
    ingredients: pd.DataFrame    # 재료 한 줄에 가격·영양을 붙인 표 (index: 재료)
    menu_ing: pd.DataFrame       # 메뉴별 재료 + 재료 정보 (긴 표)
    usage: pd.DataFrame          # 사용량 행렬: 메뉴 x 재료 (1인분 g)
    price_source: str            # 화면에 보여 줄 가격 출처
    price_date: str
    history: pd.DataFrame | None = None  # 재료, 날짜, 가격, 출처 (실제 가격 흐름)


def _load_prices(data_dir: Path) -> pd.DataFrame:
    prices = _read("prices.csv", data_dir)
    # 뒤에 있는 것일수록 먼저 쓴다. 실제 가격이 있는 재료는 그 값으로 바꾸고, 없는 재료는 예시 가격을 둔다.
    for name in ("prices_real.csv", "prices_kamis.csv"):
        real = data_dir / name
        if not real.exists():
            continue
        got = pd.read_csv(real, encoding="utf-8-sig")
        if not got.empty:
            prices = pd.concat([got, prices[~prices["재료"].isin(got["재료"])]], ignore_index=True)
    # 재료마다 가장 최근 조사일 한 줄만 남긴다.
    prices["조사일"] = pd.to_datetime(prices["조사일"])
    latest = prices.loc[prices.groupby("재료")["조사일"].idxmax()].copy()
    return latest


@lru_cache(maxsize=4)
def load_tables(data_dir: str | None = None) -> Tables:
    d = Path(data_dir) if data_dir else DATA_DIR
    menus = _read("menus.csv", d)
    menus["출처"] = "팀 작성"
    ingredients = _read("ingredients.csv", d)
    menu_ing = _read("menu_ingredients.csv", d)
    if (d / "menus_recipe.csv").exists() and (d / "menu_ingredients_recipe.csv").exists():
        # 식품안전나라 레시피 DB에서 만든 메뉴 (scripts/build_recipe_menus.py)
        menus = pd.concat([menus, _read("menus_recipe.csv", d)], ignore_index=True)
        menu_ing = pd.concat([menu_ing, _read("menu_ingredients_recipe.csv", d)], ignore_index=True)
    nutrition = _read("nutrition.csv", d).set_index("재료")
    if (d / "nutrition_real.csv").exists():
        # 실제 값이 빈 칸이면(말린 김의 나트륨 등) 예시 값으로 채운다.
        real_nut = _read("nutrition_real.csv", d).set_index("재료")[NUTRIENTS]
        nutrition = real_nut.combine_first(nutrition)[NUTRIENTS]
    nutrition = nutrition.reset_index()
    prices = _load_prices(d)
    history = None
    if (d / "price_history.csv").exists():
        history = _read("price_history.csv", d)
        history["날짜"] = pd.to_datetime(history["날짜"])

    # 꼭 있어야 하는 열만 보고 지운다. 나트륨이 비었다고 메뉴를 버리지 않는다.
    menus = menus.dropna(subset=["메뉴ID", "메뉴"]).drop_duplicates("메뉴ID")
    menu_ing = menu_ing.dropna(subset=["메뉴ID", "재료", "1인분g"]).drop_duplicates(["메뉴ID", "재료"])
    ingredients = ingredients.drop_duplicates("재료")
    ingredients["알레르기"] = ingredients["알레르기"].fillna("")

    # 재료 + 가격 + 영양
    ing = (
        ingredients
        .merge(prices[["재료", "조사일", "가격", "1주전", "1개월전", "1년전", "평년", "출처"]], on="재료", how="left")
        .merge(nutrition, on="재료", how="left")
    )
    missing = ing[ing["가격"].isna()]["재료"].tolist()
    if missing:
        raise ValueError(f"가격이 없는 재료가 있다: {missing}")
    ing[NUTRIENTS] = ing[NUTRIENTS].fillna(0)
    ing["g당가격"] = ing["가격"] / ing["단위g"]
    ing["평년대비"] = (ing["가격"] / ing["평년"] - 1).round(3)
    ing["알레르기목록"] = ing["알레르기"].apply(lambda s: [a for a in str(s).split(";") if a])
    ing = ing.set_index("재료")

    unknown = set(menu_ing["재료"]) - set(ing.index)
    if unknown:
        raise ValueError(f"재료 표에 없는 재료가 메뉴에 쓰였다: {sorted(unknown)}")

    long = menu_ing.merge(ing.reset_index(), on="재료", how="left")

    # 사용량 행렬(메뉴 x 재료)과 단가 벡터를 곱해 메뉴별 재료비를 한 번에 낸다.
    usage = menu_ing.pivot_table(index="메뉴ID", columns="재료", values="1인분g", aggfunc="sum", fill_value=0)
    usage = usage.reindex(columns=ing.index, fill_value=0)
    unit_price = ing.loc[usage.columns, "g당가격"].to_numpy()
    nut = ing.loc[usage.columns, NUTRIENTS].to_numpy() / 100.0
    U = usage.to_numpy(dtype=float)
    cost = U @ unit_price                    # (메뉴,)
    nutrition_per_menu = U @ nut             # (메뉴, 영양 5)

    non_staple = ~ing.loc[usage.columns, "기본재료"].astype(bool).to_numpy()
    cost_no_staple = U[:, non_staple] @ unit_price[non_staple]

    m = menus.set_index("메뉴ID")
    extra = pd.DataFrame(nutrition_per_menu, index=usage.index, columns=NUTRIENTS).round(1)
    extra["재료비"] = np.round(cost).astype(int)
    extra["재료비_기본재료제외"] = np.round(cost_no_staple).astype(int)
    m = m.join(extra)

    # 메뉴별 알레르기 = 들어간 재료의 알레르기를 모두 합친 것 (groupby)
    allergy = (
        long.assign(a=long["알레르기목록"])
        .explode("a")
        .dropna(subset=["a"])
        .groupby("메뉴ID")["a"]
        .apply(lambda s: sorted(set(s)))
    )
    m["알레르기"] = allergy.reindex(m.index).apply(lambda v: v if isinstance(v, list) else [])
    m["재료목록"] = long.groupby("메뉴ID")["재료"].apply(list).reindex(m.index)
    m["주재료"] = (
        long[~long["기본재료"].astype(bool)]
        .sort_values("1인분g", ascending=False)
        .groupby("메뉴ID")["재료"]
        .apply(lambda s: list(s)[:3])
        .reindex(m.index)
    )

    src = _source_label(ing["출처"])
    real = ~ing["출처"].astype(str).str.startswith("예시")
    date = str(ing.loc[real, "조사일"].max().date()) if real.any() else str(ing["조사일"].max().date())
    return Tables(menus=m, ingredients=ing, menu_ing=long, usage=usage, price_source=src, price_date=date,
                  history=history)


def _source_label(sources: pd.Series) -> str:
    """화면에 보여 줄 가격 출처. 실제 가격과 예시 값이 섞여 있으면 몇 개가 실제인지 적는다."""
    example = sources.astype(str).str.startswith("예시")
    if example.all():
        return sources.mode().iloc[0]
    names = sorted(set(sources[~example].astype(str).str.replace(r" ?(월별 소매가격|참가격)$", "", regex=True)))
    real = f"실제 조사가({'·'.join(names)}) {int((~example).sum())}/{len(sources)}개 재료"
    return real if not example.any() else f"{real}, 나머지 예시"


def ingredient_names(tables: Tables, staples: bool | None = None) -> list[str]:
    ing = tables.ingredients
    if staples is None:
        return ing.index.tolist()
    return ing.index[ing["기본재료"].astype(bool) == staples].tolist()


@lru_cache(maxsize=4)
def _steps_table(data_dir: str | None = None) -> pd.DataFrame | None:
    d = Path(data_dir) if data_dir else DATA_DIR
    if not (d / "recipe_steps.csv").exists():
        return None
    return _read("recipe_steps.csv", d).fillna("")


def recipe_steps(menu_id: str, data_dir: str | None = None) -> list[dict]:
    """식품안전나라 레시피에서 온 메뉴의 만드는 법. 팀이 만든 메뉴는 빈 목록."""
    steps = _steps_table(data_dir)
    if steps is None:
        return []
    s = steps[steps["메뉴ID"] == menu_id].sort_values("순서")
    return [{"순서": int(r["순서"]), "설명": r["설명"], "그림": r["그림"]} for _, r in s.iterrows()]
