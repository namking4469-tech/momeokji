"""영수증과 예상 장보기 목록을 견준다.

성공 기준(보고서 7장): 목록대로 장을 봤을 때 예상 금액과 영수증의 차이가 10% 안쪽.
"""
from __future__ import annotations

import re

import pandas as pd

from .data import load_tables

# 영수증에 흔히 찍히는 이름 -> 재료 표의 이름. 앞에 있는 것부터 본다(순두부를 두부보다 먼저).
ALIASES = [
    ("순두부", "순두부"), ("두부", "두부"),
    ("달걀", "계란"), ("계란", "계란"), ("유정란", "계란"), ("특란", "계란"), ("대란", "계란"),
    ("앞다리", "돼지고기"), ("돈육", "돼지고기"), ("돼지", "돼지고기"), ("목살", "돼지고기"), ("삼겹", "돼지고기"),
    ("한우", "소고기"), ("우육", "소고기"), ("불고기", "소고기"), ("소고기", "소고기"), ("쇠고기", "소고기"),
    ("닭가슴", "닭가슴살"), ("닭다리", "닭다리살"), ("닭정육", "닭다리살"),
    ("느타리", "버섯"), ("새송이", "버섯"), ("팽이", "버섯"), ("표고", "버섯"), ("버섯", "버섯"),
    ("참치", "참치캔"), ("스팸", "스팸"), ("런천", "스팸"),
    ("비엔나", "소시지"), ("소세지", "소시지"), ("소시지", "소시지"),
    ("오뎅", "어묵"), ("어묵", "어묵"),
    ("김치", "배추김치"), ("떡국", "떡국떡"), ("떡볶이", "떡볶이떡"),
    ("우동", "우동면"), ("소면", "소면"), ("국수", "소면"), ("스파게티", "스파게티면"), ("파스타면", "스파게티면"),
    ("파스타소스", "토마토소스"), ("토마토소스", "토마토소스"),
    ("미역", "건미역"), ("김밥김", "김"), ("조미김", "김"),
    ("부침", "부침가루"), ("카레", "카레가루"), ("치즈", "치즈"),
    ("깐파", "대파"), ("실파", "대파"), ("쪽파", "대파"),
]


def _norm(s: str) -> str:
    s = re.sub(r"\(.*?\)|\[.*?\]", "", str(s))
    s = re.sub(r"[0-9.]+\s*(g|kg|ml|l|개|입|구|봉|팩|단|매|장|모)?", "", s, flags=re.I)
    return re.sub(r"[^가-힣a-zA-Z]", "", s)


def match_ingredient(name: str, vocab: list[str] | None = None) -> str | None:
    vocab = vocab or load_tables().ingredients.index.tolist()
    n = _norm(name)
    if not n:
        return None
    # 1) 재료 이름이 그대로 들어 있으면 가장 긴 것
    hits = sorted([v for v in vocab if v in n], key=len, reverse=True)
    if hits:
        return hits[0]
    # 2) 별칭
    for key, target in ALIASES:
        if key in n and target in vocab:
            return target
    return None


def compare(receipt: dict, shopping: list[dict] | pd.DataFrame, tolerance: float = 0.10) -> dict:
    """receipt: ai.read_receipt 결과. shopping: 식단 결과의 shopping(재료별 금액)."""
    shop = pd.DataFrame(shopping)
    if "집에있음" in shop.columns:
        shop = shop[~shop["집에있음"].astype(bool)]
    expected = shop.set_index("재료")["금액"].astype(int).to_dict()
    vocab = load_tables().ingredients.index.tolist()

    rows, unmatched = [], []
    for it in receipt.get("items", []):
        ing = match_ingredient(it.get("name", ""), vocab)
        if ing and ing in expected:
            rows.append({"재료": ing, "영수증품목": it["name"], "실제금액": int(it.get("price", 0))})
        else:
            unmatched.append({"영수증품목": it.get("name", ""), "금액": int(it.get("price", 0)), "추정재료": ing})

    actual = (
        pd.DataFrame(rows).groupby("재료", as_index=False).agg(영수증품목=("영수증품목", ", ".join), 실제금액=("실제금액", "sum"))
        if rows else pd.DataFrame(columns=["재료", "영수증품목", "실제금액"])
    )
    table = pd.DataFrame({"재료": list(expected), "예상금액": list(expected.values())}).merge(actual, on="재료", how="left")
    table["실제금액"] = table["실제금액"].fillna(0).astype(int)
    table["산것"] = table["영수증품목"].notna()
    table["차이"] = table["실제금액"] - table["예상금액"]

    bought = table[table["산것"]]
    exp_sum = int(bought["예상금액"].sum())
    act_sum = int(bought["실제금액"].sum())
    gap = (act_sum - exp_sum) / exp_sum if exp_sum else None
    ok = gap is not None and abs(gap) <= tolerance
    coverage = len(bought) / len(table) if len(table) else 0.0

    if gap is None:
        verdict = "목록의 재료를 영수증에서 찾지 못했습니다."
    else:
        verdict = (
            f"목록에서 산 재료 {len(bought)}개의 예상 금액 {exp_sum:,}원, 영수증 {act_sum:,}원. "
            f"차이 {gap:+.1%}로 " + ("기준(±10%) 안입니다." if ok else "기준(±10%)을 넘었습니다.")
        )
    return {
        "table": table.to_dict(orient="records"),
        "unmatched": unmatched,
        "expected_sum": exp_sum,
        "actual_sum": act_sum,
        "gap": None if gap is None else round(gap, 4),
        "within_tolerance": ok,
        "coverage": round(coverage, 3),
        "receipt_total": receipt.get("total"),
        "verdict": verdict,
    }
