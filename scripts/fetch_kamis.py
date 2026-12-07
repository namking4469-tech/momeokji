"""KAMIS(농산물유통정보) Open API에서 소매 가격을 받아 data/prices_kamis.csv 로 저장한다.

준비
  1. https://www.kamis.or.kr/customer/reference/openapi_list.do 에서 Open API 사용 신청을 하고
     인증 키(p_cert_key)와 신청 아이디(p_cert_id)를 받는다. 공공데이터포털을 거치면 바로 쓸 수 있다.
  2. .env 에 KAMIS_CERT_KEY, KAMIS_CERT_ID 를 넣는다.

실행
  python scripts/fetch_kamis.py            # 오늘 기준
  python scripts/fetch_kamis.py --dry-run  # 받기만 하고 저장하지 않음

받은 가격이 있는 재료는 앱이 prices.csv(예시 값) 대신 이 파일의 값을 쓴다. KAMIS에 없는 가공식품
(두부, 라면, 양념 등)은 예시 값이 그대로 남는다.

주의: 이 스크립트는 KAMIS 문서의 응답 형식(dailyPriceByCategoryList, dpr1~dpr7)에 맞춰 썼지만,
팀이 키를 받기 전이라 실제 응답으로는 아직 돌려 보지 못했다. 처음 돌릴 때 --dry-run 으로 열 이름을 확인한다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

URL = "https://www.kamis.or.kr/service/price/xml.do"

# 부류 코드: 100 식량작물, 200 채소류, 300 특용작물, 400 과일류, 500 축산물, 600 수산물
# 재료 이름 -> (부류, KAMIS 품목명, 품종에 들어 있어야 할 말, 개수 단위일 때 한 개 무게 g)
KAMIS_MAP = {
    "쌀": ("100", "쌀", "", None),
    "감자": ("100", "감자", "", None),
    "대파": ("200", "대파", "", None),
    "양파": ("200", "양파", "", None),
    "당근": ("200", "당근", "", None),
    "애호박": ("200", "호박", "애호박", 300),
    "양배추": ("200", "양배추", "", 2000),
    "시금치": ("200", "시금치", "", None),
    "깻잎": ("200", "깻잎", "", None),
    "청양고추": ("200", "풋고추", "청양", None),
    "무": ("200", "무", "", 1500),
    "오이": ("200", "오이", "", 150),
    "상추": ("200", "상추", "", None),
    "토마토": ("200", "토마토", "", None),
    "버섯": ("300", "느타리버섯", "", None),
    "돼지고기": ("500", "돼지", "앞다리", None),
    "소고기": ("500", "소", "불고기", None),
    "닭다리살": ("500", "닭", "", None),
    "닭가슴살": ("500", "닭", "", None),
    "계란": ("500", "계란", "", 60),
    "고등어": ("600", "고등어", "", 300),
    "오징어": ("600", "오징어", "", 250),
    "새우": ("600", "새우", "", None),
    "바지락": ("600", "바지락", "", None),
}


def unit_to_g(unit: str, each_g: int | None) -> float | None:
    """'1kg' -> 1000, '100g' -> 100, '10개' -> 10*each_g, '1포기' -> each_g"""
    u = str(unit).replace(" ", "")
    m = re.match(r"([\d.]+)(kg|g|개|마리|포기|구|손)", u)
    if not m:
        return None
    n, kind = float(m.group(1)), m.group(2)
    if kind == "kg":
        return n * 1000
    if kind == "g":
        return n
    return n * each_g if each_g else None


def num(v) -> float | None:
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def fetch(category: str, day: str, key: str, cid: str) -> list[dict]:
    q = {
        "action": "dailyPriceByCategoryList", "p_cert_key": key, "p_cert_id": cid, "p_returntype": "json",
        "p_product_cls_code": "01",  # 01 소매, 02 도매
        "p_item_category_code": category, "p_country_code": "", "p_regday": day, "p_convert_kg_yn": "N",
    }
    with urllib.request.urlopen(URL + "?" + urllib.parse.urlencode(q), timeout=20) as r:
        data = json.loads(r.read().decode("utf-8"))
    items = data.get("data", {})
    if isinstance(items, dict):
        items = items.get("item", [])
    return items if isinstance(items, list) else []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=date.today().isoformat())
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    key, cid = os.getenv("KAMIS_CERT_KEY"), os.getenv("KAMIS_CERT_ID")
    if not key or not cid:
        print("KAMIS_CERT_KEY, KAMIS_CERT_ID 가 .env 에 없습니다.", file=sys.stderr)
        return 1

    ing = pd.read_csv(ROOT / "data" / "ingredients.csv", encoding="utf-8-sig").set_index("재료")
    cache: dict[str, list[dict]] = {}
    rows = []
    for name, (cat, item, kind, each_g) in KAMIS_MAP.items():
        if cat not in cache:
            cache[cat] = fetch(cat, args.date, key, cid)
            if args.dry_run and cache[cat]:
                print(cat, "첫 줄:", cache[cat][0])
        cands = [r for r in cache[cat] if r.get("item_name") == item and kind in str(r.get("kind_name", ""))]
        if not cands:
            print(f"{name}: KAMIS 응답에서 찾지 못함", file=sys.stderr)
            continue
        r = cands[0]
        g = unit_to_g(r.get("unit", ""), each_g)
        if not g:
            print(f"{name}: 단위 '{r.get('unit')}' 를 g으로 바꾸지 못함", file=sys.stderr)
            continue
        sale_g = float(ing.at[name, "단위g"])
        factor = sale_g / g  # KAMIS 단위 가격 -> 우리 판매 단위 가격
        vals = {k: num(r.get(k)) for k in ("dpr1", "dpr3", "dpr5", "dpr6", "dpr7")}
        if vals["dpr1"] is None:
            continue
        conv = {k: (round(v * factor / 10) * 10 if v else None) for k, v in vals.items()}
        rows.append({
            "재료": name, "조사일": args.date, "판매단위": ing.at[name, "판매단위"], "단위g": int(sale_g),
            "가격": conv["dpr1"], "1주전": conv["dpr3"], "1개월전": conv["dpr5"], "1년전": conv["dpr6"],
            "평년": conv["dpr7"], "출처": "KAMIS 소매가격",
        })
    df = pd.DataFrame(rows)
    print(df.to_string(index=False))
    if not args.dry_run and not df.empty:
        df.to_csv(ROOT / "data" / "prices_kamis.csv", index=False, encoding="utf-8-sig")
        print(f"저장: data/prices_kamis.csv ({len(df)}개 재료)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
