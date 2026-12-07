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

메뉴는 직접 만든 menus.csv 에 식품안전나라 레시피 DB에서 만든 menus_recipe.csv 를 더한다.
만드는 법은 recipe_steps.csv 에 있다(recipe_steps 함수).

CSV는 원본이고, 화면과 API는 데이터베이스에서 읽는다(momeokji/db.py).
CSV가 바뀌면 처음 읽을 때 데이터베이스를 다시 만든다.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from . import db

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# 식품 등의 표시기준에 따른 알레르기 유발물질 22종
ALLERGENS = [
    "난류", "우유", "메밀", "땅콩", "대두", "밀", "고등어", "게", "새우", "돼지고기",
    "복숭아", "토마토", "아황산류", "호두", "닭고기", "쇠고기", "오징어", "조개류", "잣",
    "아몬드", "전복", "굴",
]

NUTRIENTS = ["열량kcal", "탄수화물g", "단백질g", "지방g", "나트륨mg"]


@dataclass(frozen=True)
class Tables:
    menus: pd.DataFrame          # 메뉴 한 줄에 재료비·영양·알레르기까지 붙인 표 (index: 메뉴ID)
    ingredients: pd.DataFrame    # 재료 한 줄에 가격·영양을 붙인 표 (index: 재료)
    menu_ing: pd.DataFrame       # 메뉴별 재료 + 재료 정보 (긴 표)
    usage: pd.DataFrame          # 사용량 행렬: 메뉴 x 재료 (1인분 g)
    price_source: str            # 화면에 보여 줄 가격 출처
    price_date: str
    history: pd.DataFrame | None = None  # 재료, 날짜, 가격, 출처 (실제 가격 흐름)


PRICE_PRIORITY = {"kamis": 0, "real": 1, "example": 2}


def _pick_prices(prices: pd.DataFrame) -> pd.DataFrame:
    """재료마다 가장 믿을 만한 가격 한 줄을 고른다.
    KAMIS 오늘 가격이 있으면 그것, 없으면 aT·참가격, 그것도 없으면 예시 값. 같은 갈래 안에서는 가장 최근 조사일."""
    prices = prices.copy()
    prices["조사일"] = pd.to_datetime(prices["조사일"])
    prices["_p"] = prices["kind"].map(PRICE_PRIORITY)
    best = prices.groupby("재료")["_p"].transform("min")
    prices = prices[prices["_p"] == best]
    return prices.loc[prices.groupby("재료")["조사일"].idxmax()].drop(columns=["_p", "kind"])


def _engine_for(data_dir: str | None):
    """기본은 설정된 데이터베이스. 다른 자료 폴더를 주면 메모리 안에 따로 만들어 읽는다(시험용)."""
    if data_dir is None or Path(data_dir).resolve() == DATA_DIR:
        return db.ensure_database()
    eng = db.get_engine(f"sqlite:///file:{Path(data_dir).resolve().as_posix()}?mode=memory&cache=shared&uri=true")
    return db.ensure_database(eng, Path(data_dir))


@lru_cache(maxsize=4)
def load_tables(data_dir: str | None = None) -> Tables:
    eng = _engine_for(data_dir)
    menus = db.read_table(db.menu, eng)
    ingredients = db.read_table(db.ingredient, eng, order_by=[db.ingredient.c.seq]).drop(columns=["seq"])
    menu_ing = db.read_table(db.menu_ingredient, eng, order_by=[db.menu_ingredient.c.seq]).drop(columns=["seq"])
    nut = db.read_table(db.nutrition, eng)
    example_nut = nut[nut["kind"] == "example"].set_index("재료")[NUTRIENTS]
    real_nut = nut[nut["kind"] == "real"].set_index("재료")[NUTRIENTS]
    # 실제 값이 빈 칸이면(말린 김의 나트륨 등) 예시 값으로 채운다.
    nutrition = (real_nut.combine_first(example_nut) if len(real_nut) else example_nut)[NUTRIENTS].reset_index()
    prices = _pick_prices(db.read_table(db.price, eng))
    history = db.read_table(db.price_history, eng).drop(columns=["id"])
    if history.empty:
        history = None
    else:
        history["날짜"] = pd.to_datetime(history["날짜"])
        history["가격"] = history["가격"].astype(float)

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
    steps = db.read_table(db.recipe_step, _engine_for(data_dir))
    return None if steps.empty else steps.fillna("")


def recipe_steps(menu_id: str, data_dir: str | None = None) -> list[dict]:
    """식품안전나라 레시피에서 온 메뉴의 만드는 법. 직접 만든 메뉴는 빈 목록."""
    steps = _steps_table(data_dir)
    if steps is None:
        return []
    s = steps[steps["메뉴ID"] == menu_id].sort_values("순서")
    return [{"순서": int(r["순서"]), "설명": r["설명"], "그림": r["그림"]} for _, r in s.iterrows()]
