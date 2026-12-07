r"""공공데이터포털에서 로그인 없이 받을 수 있는 자료를 data/raw 에 받는다.

실행:  .venv\Scripts\python scripts/fetch_public_data.py [이름 ...]
이름을 주지 않으면 SOURCES 전부를 받는다. 이미 받은 파일은 건너뛴다(--force 로 다시 받기).

포털이 많이 받는다고 보안 문자(캡차)를 요구하면 멈춘다. 캡차는 사람이 브라우저에서 직접 푼다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PORTAL = "https://www.data.go.kr"
HEADERS = {"User-Agent": "Mozilla/5.0 (momeokji data fetch)"}

# 이름: (종류, 공공데이터포털 번호, 설명)
SOURCES: dict[str, tuple[str, str, str]] = {
    "nutri_material": ("standard", "15100065", "식약처 통합식품영양성분 원재료성식품 표준데이터"),
    "nutri_food": ("standard", "15100070", "식약처 통합식품영양성분 음식 표준데이터"),
    "nutri_processed": ("standard", "15100066", "식약처 통합식품영양성분 가공식품 표준데이터"),
    "price_monthly_retail": ("file", "15087482", "aT 월별 농축수산물 소매가격 정보"),
    "price_processed_retail": ("file", "15098486", "aT 가공식품 소매가격 정보"),
    "price_wholesale_retail": ("file", "15050366", "aT 농수축산물 도소매가격"),
    "price_items": ("file", "15088962", "aT 농산물 도소매가격 조사 품목"),
    "price_livestock_retail": ("file", "15147597", "축산물품질평가원 업체별 축산물 소매가격정보"),
    "price_necessities": ("file", "15083256", "한국소비자원 생필품 가격 정보"),
    "price_necessities_stats": ("file", "15143890", "한국소비자원 생필품 가격 정보 상품별 통계"),
    "price_processed_kca": ("file", "15144116", "한국소비자원 다소비 가공식품 및 집중관리 품목 판매가격"),
    "price_item_detail": ("file", "15012298", "농림수산식품교육문화정보원 농수축산물 품목별 상세조사가격"),
    "recipe_hansik": ("file", "15136607", "한식진흥원 아카이브 레시피"),
    "recipe_hansik_ingredients": ("file", "15136610", "한식진흥원 아카이브 레시피 재료정보"),
    "recipe_school_meal": ("file", "15117929", "aT 공공급식 식재료 표준코드 적용 레시피"),
    "recipe_kimi": ("file", "15172116", "한국해양수산연수원 레시피DB"),
    "recipe_kimi_steps": ("file", "15172114", "한국해양수산연수원 조리순서"),
}


class CaptchaRequired(RuntimeError):
    pass


def fetch_standard(pk: str, out: Path, s: requests.Session) -> int:
    head = s.get(f"{PORTAL}/download/columList.json", params={"pk": pk, "ext": "CSV"}, timeout=60).json()
    total = int(head["totalCount"])
    tv = head["tableVO"]
    names = {c["columCode"]: c["columNm"] for c in head["columList"]}
    rows: list[dict] = []
    per = 10000
    for page in range(1, (total + per - 1) // per + 1):  # 포털 화면과 같이 1쪽부터
        params = {"colNmList": tv["colNmList"], "totalCount": total, "svcTableNm": tv["svcTableNm"],
                  "perPage": per, "page": page}
        r = s.get(f"{PORTAL}/download/standard.json", params={"publicDataPk": pk, **params}, timeout=180)
        r.raise_for_status()
        rows.extend(r.json())
        print(f"  {len(rows)}/{total}")
        time.sleep(1)
    order = [c["columCode"] for c in head["columList"]]
    df = pd.DataFrame(rows).reindex(columns=order).rename(columns=names)
    df.to_csv(out, index=False, encoding="utf-8-sig")
    return len(df)


def fetch_file(pk: str, out_stem: Path, s: requests.Session) -> Path:
    page = s.get(f"{PORTAL}/data/{pk}/fileData.do", timeout=60).text
    m = re.search(r"fn_fileDataDown\('(\d+)',\s*'([^']+)',\s*'([^']*)',\s*'([^']*)'", page)
    if not m:
        raise RuntimeError("내려받기 단추를 찾지 못했습니다(연계 데이터일 수 있음).")
    _, detail_pk, atch, sn = m.groups()
    r = s.post(f"{PORTAL}/tcs/dss/selectFileDataDownload.do", data={
        "publicDataDetailPk": detail_pk, "publicDataPk": pk, "atchFileId": atch,
        "fileDetailSn": sn, "publicDataTyCode": "PR0051"}, timeout=60)
    info = json.loads(r.text)
    if not info.get("status"):
        raise RuntimeError(info.get("error") or "내려받기 정보를 얻지 못했습니다.")
    atch, sn = info["atchFileId"], info["fileDetailSn"]
    lim = s.post(f"{PORTAL}/cmm/cmm/check-limit.json", data={"atchFileId": atch, "fileDetailSn": sn}, timeout=60)
    if lim.status_code == 403 or lim.json().get("needCaptcha"):
        raise CaptchaRequired("포털이 보안 문자를 요구합니다. 브라우저에서 직접 받아 주세요.")
    f = s.get(f"{PORTAL}/cmm/cmm/fileDownload.do", params={"atchFileId": atch, "fileDetailSn": sn}, timeout=300)
    f.raise_for_status()
    cd = f.headers.get("Content-Disposition", "")
    ext = Path(re.findall(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)", cd)[-1]).suffix if "filename" in cd else ".csv"
    out = out_stem.with_suffix(ext.lower() or ".csv")
    out.write_bytes(f.content)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    s = requests.Session()
    s.headers.update(HEADERS)
    s.get(PORTAL, timeout=60)
    for name in a.names or SOURCES:
        kind, pk, desc = SOURCES[name]
        done = list(RAW.glob(f"{name}.*"))
        if done and not a.force:
            print(f"[건너뜀] {name}: {done[0].name}")
            continue
        print(f"[받는 중] {name} ({desc}, {pk})")
        try:
            if kind == "standard":
                n = fetch_standard(pk, RAW / f"{name}.csv", s)
                print(f"  -> {name}.csv {n}행")
            else:
                p = fetch_file(pk, RAW / name, s)
                print(f"  -> {p.name} {p.stat().st_size:,}바이트")
        except CaptchaRequired as e:
            print(f"  멈춤: {e}")
            sys.exit(2)
        except Exception as e:  # noqa: BLE001
            print(f"  실패: {e}")
        time.sleep(2)


if __name__ == "__main__":
    main()
