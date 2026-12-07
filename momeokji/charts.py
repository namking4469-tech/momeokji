"""Matplotlib·Seaborn 그래프. 웹 화면과 scripts/eda.py 가 함께 쓴다."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import seaborn as sns  # noqa: E402
from matplotlib import font_manager  # noqa: E402

from .data import NUTRIENTS, Tables, load_tables  # noqa: E402
from .ml import forecast_prices, menu_clusters  # noqa: E402

GREEN_DARK = "#2f3d2a"
GREEN = "#7fa35f"
GREEN_LIGHT = "#cfe3bf"
CREAM = "#f7f3e8"
RED = "#c8553d"


def setup_font() -> None:
    """한글 글꼴을 찾아 쓴다. 윈도우는 맑은 고딕, 맥은 애플고딕, 리눅스는 나눔고딕."""
    names = {f.name for f in font_manager.fontManager.ttflist}
    for cand in ("Malgun Gothic", "AppleGothic", "NanumGothic", "Noto Sans CJK KR", "Noto Sans KR"):
        if cand in names:
            plt.rcParams["font.family"] = cand
            break
    plt.rcParams["axes.unicode_minus"] = False
    sns.set_theme(style="whitegrid", rc={"font.family": plt.rcParams["font.family"], "axes.unicode_minus": False})


setup_font()


def _fig(w=8, h=4.5):
    fig, ax = plt.subplots(figsize=(w, h), dpi=110)
    fig.patch.set_facecolor("white")
    return fig, ax


def price_vs_normal(t: Tables | None = None, top: int = 14):
    """평년보다 싼 재료와 비싼 재료."""
    t = t or load_tables()
    ing = t.ingredients[~t.ingredients["기본재료"].astype(bool)]
    s = (ing["평년대비"] * 100).sort_values()
    s = pd.concat([s.head(top // 2), s.tail(top // 2)])
    fig, ax = _fig(8, 5)
    colors = [GREEN if v < 0 else RED for v in s]
    ax.barh(s.index, s.values, color=colors)
    ax.axvline(0, color=GREEN_DARK, lw=1)
    ax.set_xlabel("평년 가격보다 (%)")
    ax.set_title("이번 주 평년보다 싼 재료(초록)와 비싼 재료(빨강)")
    fig.tight_layout()
    return fig


def menu_cost(t: Tables | None = None, n: int = 20):
    """메뉴별 1인분 재료비(사용량 기준, 양념 제외)."""
    t = t or load_tables()
    s = t.menus.set_index("메뉴")["재료비_기본재료제외"].sort_values(ascending=False).head(n)
    fig, ax = _fig(8, 6)
    sns.barplot(x=s.values, y=s.index, ax=ax, color=GREEN)
    ax.set_xlabel("1인분 재료비 (원, 사용량 기준)")
    ax.set_ylabel("")
    ax.set_title(f"재료비가 큰 메뉴 {n}개")
    fig.tight_layout()
    return fig


def correlation(t: Tables | None = None):
    """메뉴의 재료비·열량·단백질·나트륨·조리 시간·매운 정도 사이 상관."""
    t = t or load_tables()
    cols = ["재료비", "열량kcal", "단백질g", "지방g", "나트륨mg", "조리분", "매운정도"]
    corr = t.menus[cols].astype(float).corr()
    fig, ax = _fig(7, 5.5)
    sns.heatmap(corr, annot=True, fmt=".2f", cmap="BrBG", vmin=-1, vmax=1, ax=ax, square=True)
    ax.set_title("메뉴 특성 사이의 상관관계")
    fig.tight_layout()
    return fig


def cost_protein_scatter(t: Tables | None = None):
    t = t or load_tables()
    df = t.menus.assign(묶음=menu_clusters().astype(str))
    fig, ax = _fig(8, 5)
    sns.scatterplot(data=df, x="재료비", y="단백질g", hue="묶음", palette="tab10", s=70, ax=ax)
    for _, r in df.iterrows():
        if r["단백질g"] > 40 or r["재료비"] > 5000:
            ax.annotate(r["메뉴"], (r["재료비"], r["단백질g"]), fontsize=8, xytext=(3, 3), textcoords="offset points")
    ax.set_xlabel("1인분 재료비 (원)")
    ax.set_ylabel("1인분 단백질 (g)")
    ax.set_title("재료비와 단백질, 색은 KMeans 묶음")
    ax.legend(title="묶음", fontsize=8, ncol=2)
    fig.tight_layout()
    return fig


def price_trend(names: list[str], t: Tables | None = None):
    """재료 가격 흐름. 실제 가격 흐름이 있으면 그 날짜대로, 없으면 1년 전~오늘 네 점으로 그린다."""
    t = t or load_tables()
    fc = forecast_prices(t)
    hist = t.history
    fig, ax = _fig(8, 4.5)
    use_dates = hist is not None and any((hist["재료"] == n).any() for n in names)
    for n in names:
        r = t.ingredients.loc[n]
        nxt = fc.at[n, "다음주예상"]
        h = hist[hist["재료"] == n].sort_values("날짜") if use_dates else None
        if use_dates and h is not None and len(h):
            h = h[h["날짜"] >= h["날짜"].max() - pd.Timedelta(days=730)]
            # 조사가 넉 달 넘게 끊긴 곳은 선을 잇지 않는다(빈 기간을 실제 흐름처럼 보이지 않게).
            gap = h["날짜"].diff().dt.days.fillna(0) > 120
            y = h["가격"].astype(float).copy()
            breaks = pd.DataFrame({"날짜": h.loc[gap, "날짜"] - pd.Timedelta(days=1), "가격": np.nan})
            hh = pd.concat([h[["날짜"]].assign(가격=y), breaks]).sort_values("날짜")
            line = ax.plot(hh["날짜"], hh["가격"], marker="o", ms=3, label=n)[0]
            last = h["날짜"].max()
            ax.plot([last, last + pd.Timedelta(days=7)], [h["가격"].iloc[-1], nxt], ls="--", color=line.get_color())
        elif not use_dates:
            x = ["1년 전", "1개월 전", "1주 전", "오늘", "다음 주(예상)"]
            y = [r["1년전"], r["1개월전"], r["1주전"], r["가격"], nxt]
            ax.plot(x[:4], y[:4], marker="o", label=n)
            ax.plot(x[3:], y[3:], ls="--", color=ax.lines[-1].get_color())
    if use_dates:
        fig.autofmt_xdate()
    ax.set_ylabel("판매 단위 가격 (원)")
    ax.set_title("재료 가격 흐름과 다음 주 어림값(점선)")
    ax.legend()
    fig.tight_layout()
    return fig


def plan_spend(result: dict):
    """식단 결과: 레시피 사용량만 더한 금액과 실제로 사야 하는 금액."""
    fig, ax = _fig(7, 3.2)
    labels = ["레시피 사용량만 더하면", "파는 단위로 사면", "예산"]
    vals = [result["usage_total"], result["total"], result["budget"]]
    bars = ax.barh(labels, vals, color=[GREEN_LIGHT, GREEN, CREAM], edgecolor=GREEN_DARK)
    for b, v in zip(bars, vals):
        ax.text(b.get_width(), b.get_y() + b.get_height() / 2, f" {v:,}원", va="center")
    ax.invert_yaxis()
    ax.set_xlim(0, max(vals) * 1.25)
    ax.set_title("같은 식단, 두 가지 계산")
    fig.tight_layout()
    return fig


def plan_items(result: dict):
    df = pd.DataFrame(result["shopping"])
    df = df[df["금액"] > 0].sort_values("금액")
    fig, ax = _fig(7, max(3, 0.35 * len(df)))
    ax.barh(df["재료"], df["금액"], color=GREEN)
    ax.set_xlabel("원")
    ax.set_title("재료별 장보기 금액")
    fig.tight_layout()
    return fig


def plan_nutrition(result: dict):
    pct = result["nutrition_ref_pct"]
    s = pd.Series(pct)
    fig, ax = _fig(7, 3.2)
    ax.bar(s.index, s.values, color=[RED if v > 110 else GREEN for v in s.values])
    ax.axhline(100, color=GREEN_DARK, ls="--", lw=1)
    ax.set_ylabel("1일 기준치 대비 (%)")
    ax.set_title("하루 평균 영양 (1인, 일반 정보)")
    fig.tight_layout()
    return fig


def preference_importance(importances: dict):
    s = pd.Series(importances).sort_values()
    fig, ax = _fig(7, 3.5)
    ax.barh(s.index, s.values, color=GREEN)
    ax.set_title("선호 예측에 많이 쓰인 특징")
    fig.tight_layout()
    return fig


__all__ = [
    "price_vs_normal", "menu_cost", "correlation", "cost_protein_scatter", "price_trend",
    "plan_spend", "plan_items", "plan_nutrition", "preference_importance", "NUTRIENTS",
]
