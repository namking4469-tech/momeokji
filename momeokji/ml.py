"""Scikit-learn 쓰는 곳 네 군데 (발표 자료 분석 보고서 4장의 표).

1. 메뉴 묶기      재료와 조리법으로 KMeans 군집 -> 같은 묶음이 연달아 나오지 않게 해서 식단 반복을 막는다.
2. 비슷한 메뉴    재료 목록의 코사인 유사도 -> "이건 싫어요"를 누르면 재료가 겹치는 다른 메뉴로 바꿔 준다.
3. 가격 내다보기  최근 한 달 가격으로 선형 회귀 -> 다음 주 장보기 금액을 어림한다.
4. 선호 예측      재료·맛·갈래를 특징으로 한 분류 -> 직접 남긴 기록으로 학습하고, 기준 정확도와 견준다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LinearRegression
from sklearn.metrics import accuracy_score, silhouette_score
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import train_test_split

from .data import Tables, load_tables

# 재료를 몇 갈래로 묶어 "무엇이 들어간 음식인지"를 특징으로 쓴다.
GROUPS = {
    "돼지": ["돼지고기", "스팸", "소시지", "베이컨", "만두"],
    "소": ["소고기"],
    "닭": ["닭다리살", "닭가슴살"],
    "해산물": ["고등어", "오징어", "새우", "바지락", "어묵"],
    "계란": ["계란"],
    "콩": ["두부", "순두부"],
    "김치": ["배추김치"],
    "면": ["라면", "소면", "우동면", "스파게티면"],
    "떡·빵": ["떡국떡", "떡볶이떡", "식빵"],
    "밥": ["쌀"],
    "잎채소": ["상추", "깻잎", "시금치", "양배추"],
}


def menu_features(tables: Tables | None = None) -> pd.DataFrame:
    """메뉴마다 갈래·조리법·국물·매운 정도·재료 갈래를 숫자로 바꾼 표."""
    t = tables or load_tables()
    m = t.menus
    feats = pd.get_dummies(m[["갈래", "조리법"]], prefix=["갈래", "조리법"]).astype(float)
    feats["국물"] = m["국물"].astype(float)
    feats["매운정도"] = m["매운정도"].astype(float) / 2.0
    feats["조리시간"] = (m["조리분"].astype(float) / 40.0).clip(0, 1)
    for g, items in GROUPS.items():
        feats["재료_" + g] = m["재료목록"].apply(lambda lst: float(any(i in lst for i in items)))
    return feats


@lru_cache(maxsize=2)
def menu_clusters(k: int = 8) -> pd.Series:
    """KMeans로 메뉴를 k개 묶음으로 나눈다. 결과는 메뉴ID -> 묶음 번호."""
    t = load_tables()
    X = menu_features(t).to_numpy()
    km = KMeans(n_clusters=k, n_init=10, random_state=42)
    labels = km.fit_predict(X)
    return pd.Series(labels, index=t.menus.index, name="묶음")


def cluster_report(k: int = 8) -> dict:
    t = load_tables()
    X = menu_features(t).to_numpy()
    labels = menu_clusters(k)
    score = float(silhouette_score(X, labels.to_numpy()))
    groups = (
        t.menus.assign(묶음=labels)
        .groupby("묶음")["메뉴"]
        .apply(list)
        .to_dict()
    )
    return {"k": k, "silhouette": round(score, 3), "groups": groups}


def _ingredient_matrix(t: Tables) -> pd.DataFrame:
    # 양념은 거의 모든 메뉴에 들어가 유사도를 흐리므로 뺀다.
    cols = [c for c in t.usage.columns if not bool(t.ingredients.loc[c, "기본재료"])]
    U = t.usage[cols]
    # 메뉴마다 재료 비중으로 바꿔 양이 많은 메뉴가 유리하지 않게 한다.
    return U.div(U.sum(axis=1).replace(0, 1), axis=0)


@lru_cache(maxsize=1)
def _similarity() -> pd.DataFrame:
    t = load_tables()
    M = _ingredient_matrix(t)
    sim = cosine_similarity(M.to_numpy())
    return pd.DataFrame(sim, index=M.index, columns=M.index)


def similar_menus(menu_id: str, allowed: list[str] | None = None, top: int = 5,
                  exclude: list[str] | None = None) -> pd.DataFrame:
    """재료가 겹치는 다른 메뉴. allowed 는 알레르기·싫은 재료를 이미 걸러 낸 후보."""
    t = load_tables()
    sim = _similarity()[menu_id].drop(menu_id)
    if allowed is not None:
        sim = sim[sim.index.isin(allowed)]
    if exclude:
        sim = sim[~sim.index.isin(exclude)]
    out = sim.sort_values(ascending=False).head(top).rename("유사도").to_frame()
    out["메뉴"] = t.menus.loc[out.index, "메뉴"]
    out["겹치는재료"] = [
        sorted(set(t.menus.at[menu_id, "주재료"]) & set(t.menus.at[i, "재료목록"])) for i in out.index
    ]
    return out.round(3)


def menus_using(ingredients: list[str], allowed: list[str] | None = None, top: int = 5) -> pd.DataFrame:
    """가진 재료를 가장 많이 쓰는 메뉴. 남은 재료 활용과 사진으로 찾은 재료에 쓴다."""
    t = load_tables()
    M = _ingredient_matrix(t)
    have = [i for i in ingredients if i in M.columns]
    if not have:
        return pd.DataFrame(columns=["메뉴", "활용비율", "쓰는재료"])
    score = M[have].sum(axis=1)
    if allowed is not None:
        score = score[score.index.isin(allowed)]
    score = score[score > 0].sort_values(ascending=False).head(top)
    out = score.rename("활용비율").to_frame().round(3)
    out["메뉴"] = t.menus.loc[out.index, "메뉴"]
    out["쓰는재료"] = [[i for i in have if i in t.menus.at[m, "재료목록"]] for m in out.index]
    return out


def forecast_prices(tables: Tables | None = None, horizon_days: int = 7) -> pd.DataFrame:
    """재료마다 최근 가격 흐름에 직선을 맞춰 다음 주 가격을 어림한다.

    실제 가격 흐름(price_history.csv)이 있으면 마지막 조사일까지 최근 1년 안의 점을 쓴다(최대 8개).
    없으면 1개월 전, 1주 전, 오늘 가격 세 점을 쓴다. 추세가 오르는지 내리는지를 보는 용도다.
    """
    t = tables or load_tables()
    ing = t.ingredients
    hist = t.history
    rows = []
    for name, r in ing.iterrows():
        x = y = None
        if hist is not None and r["출처"] != "" and not str(r["출처"]).startswith("예시"):
            h = hist[hist["재료"] == name].sort_values("날짜")
            if len(h):
                last = h["날짜"].max()
                h = h[h["날짜"] >= last - pd.Timedelta(days=365)].tail(8)
                if len(h) >= 3:
                    x = ((h["날짜"] - last).dt.days.to_numpy(dtype=float)).reshape(-1, 1)
                    y = h["가격"].to_numpy(dtype=float)
        if x is None:
            x = np.array([[-30], [-7], [0]], dtype=float)
            y = np.array([r["1개월전"], r["1주전"], r["가격"]], dtype=float)
        if np.isnan(y).any():
            pred = r["가격"]
        else:
            # 기울기만 직선에서 얻고, 출발점은 오늘 가격에 둔다. 직선 자체의 값을 쓰면 계절 따라
            # 크게 오르내린 달이 섞일 때 오늘 가격과 동떨어진 값이 나온다.
            slope = float(LinearRegression().fit(x, y).coef_[0])
            pred = float(r["가격"]) + slope * horizon_days
        rows.append({"재료": name, "현재가격": int(r["가격"]), "다음주예상": int(round(max(pred, 0) / 10) * 10)})
    out = pd.DataFrame(rows).set_index("재료")
    out["변화율"] = (out["다음주예상"] / out["현재가격"] - 1).round(3)
    return out


@dataclass
class PreferenceResult:
    n_records: int
    trained: bool
    accuracy: float | None = None
    baseline: float | None = None
    beats_baseline: bool = False
    message: str = ""
    proba: dict[str, float] = field(default_factory=dict)
    importances: dict[str, float] = field(default_factory=dict)


MIN_RECORDS = 20


def train_preference(feedback: pd.DataFrame, random_state: int = 42) -> PreferenceResult:
    """기록(메뉴ID, 평가 1/0)으로 선호 분류기를 학습하고 기준 정확도와 견준다.

    평가 1 = 추천받은 메뉴를 실제로 해 먹었고 괜찮았다.
    평가 0 = 바꿔 달라고 했거나 별로였다.
    화면에 뜨지 않았던 메뉴는 기록에 넣지 않는다(보고서 4장: 정답 딱지를 어디서 얻는가).
    """
    t = load_tables()
    fb = feedback.dropna(subset=["메뉴ID", "평가"])
    fb = fb[fb["메뉴ID"].isin(t.menus.index)]
    n = len(fb)
    if n < MIN_RECORDS or fb["평가"].nunique() < 2:
        return PreferenceResult(
            n_records=n, trained=False,
            message=f"기록이 {n}건이라 아직 학습하지 않습니다. 좋아요와 별로예요가 섞여 {MIN_RECORDS}건 넘게 쌓이면 시작합니다.",
        )

    feats = menu_features(t)
    X = feats.loc[fb["메뉴ID"]].to_numpy()
    y = fb["평가"].astype(int).to_numpy()
    strat = y if min(np.bincount(y)) >= 2 else None
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.3, random_state=random_state, stratify=strat
    )
    model = RandomForestClassifier(n_estimators=200, max_depth=4, random_state=random_state)
    model.fit(X_train, y_train)
    acc = accuracy_score(y_test, model.predict(X_test))

    # 기준: 무조건 많은 쪽으로 답하는 분류기
    dummy = DummyClassifier(strategy="most_frequent").fit(X_train, y_train)
    base = accuracy_score(y_test, dummy.predict(X_test))

    # 서비스에서는 기록 전체로 다시 학습해 쓴다.
    model.fit(X, y)
    proba = model.predict_proba(feats.to_numpy())[:, list(model.classes_).index(1)]
    imp = pd.Series(model.feature_importances_, index=feats.columns).sort_values(ascending=False).head(8)
    beats = acc > base
    diff = round((acc - base) * 100, 1)
    msg = (
        f"기록 {n}건(시험용 {len(y_test)}건)으로 해 보니 정확도 {acc:.0%}, "
        f"늘 많은 쪽으로 답하는 기준은 {base:.0%}. "
        + (f"기준보다 {diff}%p 나았습니다." if beats else f"기준보다 {abs(diff)}%p 못하거나 같았습니다. 추천에는 쓰지 않습니다.")
    )
    return PreferenceResult(
        n_records=n, trained=True, accuracy=round(acc, 3), baseline=round(base, 3),
        beats_baseline=beats, message=msg,
        proba=dict(zip(feats.index, np.round(proba, 3))),
        importances={k: round(float(v), 3) for k, v in imp.items()},
    )
