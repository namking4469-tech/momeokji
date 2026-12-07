"""데이터를 훑어보고 발표에 쓸 그래프를 docs/figures 에 저장한다.

실행:  python scripts/eda.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from momeokji import charts  # noqa: E402
from momeokji.data import load_tables  # noqa: E402
from momeokji.ml import cluster_report, train_preference  # noqa: E402
from momeokji.planner import PlanRequest, make_plan  # noqa: E402

OUT = ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)


def save(fig, name: str) -> None:
    fig.savefig(OUT / name, bbox_inches="tight")
    plt.close(fig)
    print("저장:", OUT / name)


def main() -> None:
    t = load_tables()
    m = t.menus
    print(f"메뉴 {len(m)}개, 재료 {len(t.ingredients)}개, 가격 {t.price_source} {t.price_date}\n")

    print("갈래별 1인분 재료비와 열량 (groupby)")
    print(m.groupby("갈래")[["재료비", "열량kcal", "단백질g", "나트륨mg"]].mean().round(0).sort_values("재료비").to_string(), "\n")

    print("재료비 기술 통계")
    print(m["재료비"].describe().round(0).to_string(), "\n")

    rep = cluster_report()
    print(f"KMeans k={rep['k']} 실루엣 {rep['silhouette']}")
    for k, v in rep["groups"].items():
        print(f"  묶음 {k}: {', '.join(v)}")
    print()

    fb = pd.read_csv(ROOT / "data" / "feedback_example.csv", encoding="utf-8-sig")
    print("선호 예측(가상 예시 기록):", train_preference(fb).message, "\n")

    res = make_plan(PlanRequest(budget=20000, days=3, meals_per_day=2, seed=1))
    print("예시 식단 (2만 원, 3일, 하루 2끼, 1인):", " / ".join(s["메뉴"] for s in res["slots"]))
    print(f"장보기 {res['total']:,}원, 사용량만 더하면 {res['usage_total']:,}원\n")

    save(charts.price_vs_normal(t), "01_평년대비_가격.png")
    save(charts.price_trend(["대파", "계란", "돼지고기", "양파"], t), "02_가격_흐름.png")
    save(charts.menu_cost(t), "03_메뉴별_재료비.png")
    save(charts.correlation(t), "04_상관관계.png")
    save(charts.cost_protein_scatter(t), "05_재료비_단백질_묶음.png")
    save(charts.plan_spend(res), "06_사용량_대_파는단위.png")


if __name__ == "__main__":
    main()
