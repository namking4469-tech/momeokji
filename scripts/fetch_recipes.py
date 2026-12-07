r"""식품안전나라 '조리식품의 레시피 DB'(COOKRCP01)를 받아 data/raw/cookrcp01.json 으로 저장한다.

준비
  1. https://www.foodsafetykorea.go.kr 에 회원가입하고 로그인한다.
  2. 공공데이터활용 > 인증키 신청에서 키를 받는다(무료, 바로 나온다).
  3. .env 에 FOODSAFETY_KEY=받은키 를 넣는다.

실행
  .venv\Scripts\python scripts/fetch_recipes.py
  .venv\Scripts\python scripts/fetch_recipes.py --sample   # 키 없이 시험용 5개만

한 번에 1,000줄까지 받을 수 있어서 두 번 나눠 받는다. 다 받은 뒤에는
scripts/build_recipe_menus.py 로 앱의 메뉴 표를 만든다.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
load_dotenv(ROOT / ".env")

URL = "http://openapi.foodsafetykorea.go.kr/api/{key}/COOKRCP01/json/{start}/{end}"
STEP = 1000


def fetch(key: str, start: int, end: int) -> dict:
    for attempt in range(4):
        try:
            r = requests.get(URL.format(key=key, start=start, end=end), timeout=60)
            r.raise_for_status()
            body = r.json()
            break
        except (requests.RequestException, ValueError) as e:
            if attempt == 3:
                raise
            print(f"  다시 시도({attempt + 1}): {e}")
            time.sleep(3)
    data = body.get("COOKRCP01")
    if data is None:
        # 키가 틀리면 {"RESULT": {"CODE": "INFO-100", "MSG": "인증키가 유효하지 않습니다..."}} 꼴로 온다.
        raise SystemExit(f"받지 못했습니다: {body.get('RESULT', body)}")
    code = data.get("RESULT", {}).get("CODE", "INFO-000")
    if code not in ("INFO-000", "INFO-200"):
        raise SystemExit(f"받지 못했습니다: {data['RESULT']}")
    return data


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true", help="키 없이 시험용 키로 5개만 받는다")
    args = ap.parse_args()

    key = "sample" if args.sample else os.getenv("FOODSAFETY_KEY", "").strip()
    if not key:
        sys.exit(".env 에 FOODSAFETY_KEY 가 없습니다. 파일 첫머리의 준비를 보세요.")

    first = fetch(key, 1, 5 if args.sample else STEP)
    total = int(first["total_count"])
    rows = list(first.get("row", []))
    start = len(rows) + 1
    while not args.sample and start <= total:
        end = min(start + STEP - 1, total)
        print(f"  {start}~{end}")
        rows += fetch(key, start, end).get("row", [])
        start = end + 1

    RAW.mkdir(parents=True, exist_ok=True)
    out = RAW / ("cookrcp01_sample.json" if args.sample else "cookrcp01.json")
    out.write_text(json.dumps({"total_count": total, "row": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"레시피 {len(rows)}개 / 전체 {total}개 -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
