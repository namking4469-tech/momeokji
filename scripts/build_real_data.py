r"""data/raw 의 공공데이터를 앱이 쓰는 표로 바꾼다.

실행:  .venv\Scripts\python scripts/build_real_data.py
먼저 scripts/fetch_public_data.py 로 data/raw 를 채워야 한다.

만드는 파일
  data/price_history.csv  재료별 가격 흐름 (날짜, 앱의 판매 단위로 바꾼 가격, 출처)
  data/prices_real.csv    재료별 최근 가격과 1주 전·1개월 전·1년 전·평년 가격 (prices.csv 와 같은 꼴)
  data/nutrition_real.csv 재료별 100g당 영양 (식약처 식품영양성분 DB)

가격은 재료 하나에 출처 하나만 쓴다. 출처마다 조사하는 가게와 상품이 달라서 섞으면 흐름이 튄다.
- aT 월별 소매가: 채소·양념·수산물처럼 KAMIS가 조사하는 품목 (2026년 1~12월)
- 한국소비자원 참가격: 계란, 고기, 가공식품처럼 상품 이름과 용량이 정해진 것
  (상품별 통계 2020~2024년, 매장별 가격 2026년 10월)
어느 쪽에도 없는 재료는 앱이 예시 값(prices.csv)을 그대로 쓴다.
"""
from __future__ import annotations

import re
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", message="This pattern is interpreted as a regular expression")
ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data"

# ---------------------------------------------------------------- 가격 출처 연결표
# aT 월별 소매가: 재료 -> (품목명, 품종명 정규식, 개수 단위일 때 한 개 무게 g)
AT = {
    "대파": ("파", "^대파$", None),
    "양파": ("양파", "^양파$", None),
    "감자": ("감자", "수미", None),
    "당근": ("당근", "", None),
    "애호박": ("호박", "^애호박$", 300),
    "양배추": ("양배추", "", 2000),
    "배추김치": ("김치", "", 2800),             # 대상 종가집 포기김치 2.8kg 1개
    "콩나물": ("콩나물", "", 340),              # 풀무원 국산콩 콩나물 340g 1봉
    "시금치": ("시금치", "", None),
    "깻잎": ("깻잎", "", None),
    "청양고추": ("풋고추", "청양", None),
    "무": ("무", "", 1500),
    "버섯": ("느타리버섯", "^느타리버섯$", None),
    "오이": ("오이", "다다기", 150),
    "상추": ("상추", "", None),
    "토마토": ("토마토", "^토마토$", None),
    "건미역": ("마른미역", "", None),
    "두부": ("두부", "", 600),                  # 풀무원 국산콩 300g x 2
    "고등어": ("고등어", "신선", 300),           # 1마리
    "오징어": ("물오징어", "신선", 250),         # 1마리
    "바지락": ("바지락", "", None),
    "김": ("김", "마른김", 2.5),                # 10장
    "쌀": ("쌀", "10kg", None),
    "간장": ("간장", "", 1700),                 # 샘표 양조간장 1.7L
    "고추장": ("고추장", "", 1000),
    "된장": ("된장", "", 1000),
    "고춧가루": ("고춧가루", "국산", None),
    "소금": ("천일염", "", None),
    "다진마늘": ("깐마늘(국산)", "", None),
    # 레시피 DB 메뉴를 늘리면서 더한 재료 (scripts/build_recipe_menus.py)
    "파프리카": ("파프리카", "", None),
    "미나리": ("미나리", "", None),
    "배추": ("알배기배추", "", 1500),          # 1통
    "브로콜리": ("브로콜리", "", 300),          # 1개
    "고구마": ("고구마", "", None),
    "사과": ("사과", "후지", 250),             # 1개
    "배": ("배", "신고", 600),                 # 1개
    "레몬": ("레몬", "", 120),                 # 1개
    "바나나": ("바나나", "", None),
    "견과류": ("호두", "", None),
}

# 한국소비자원 참가격: 재료 -> [(상품명 정규식, 상품 하나의 무게 g), ...]
KCA = {
    "계란": [(r"(계란|목초란|유정란|달걀)\(10개\)", 600), (r"(계란|목초란|유정란|달걀)\(15개\)", 900)],
    "돼지고기": [(r"^돼지고기 (목살|삼겹살)\(100g\)$", 100)],
    "소고기": [(r"^쇠고기 불고기\(1등급, 100g\)$", 100)],
    "참치캔": [(r"참치.*\(150g\)$", 150)],
    "스팸": [(r"^스팸 클래식\(200g\)$", 200)],
    "소시지": [(r"비엔나\(600g\)$", 600), (r"프랑크소시지\(900g\)$", 900)],
    "베이컨": [(r"베이컨\((\d+)g\)$", "g")],
    "어묵": [(r"어묵.*\((\d+)g\)$", "g")],
    "만두": [(r"^고향만두\(900g\)$", 900), (r"고기만두\(800g\)$", 800)],
    "라면": [(r"^(신라면|삼양라면|진라면 순한맛|진라면 매운맛|열라면|맛있는라면)\(5개입\)$", 600)],
    "소면": [(r"소면\(900g\)$", 900)],
    "스파게티면": [(r"(파스타|스파게티)\(500g\)$", 500)],
    "식빵": [(r"식빵\((\d+)g\)$", "g")],
    "부침가루": [(r"부침가루\(1kg\)$", 1000)],
    "카레가루": [(r"^오뚜기카레 순한맛\(100g\)$", 100)],
    "단무지": [(r"단무지\((\d+)g\)$", "g")],
    "우유": [(r"^서울우유 흰우유\(1L\)$", 1000), (r"^매일우유 오리지널\(900ml\)$", 900),
             (r"^남양유업 맛있는우유GT\(900ml\)$", 900)],
    "치즈": [(r"체다슬라이스치즈\((\d+)g\)$", "g")],
    "새우": [(r"^흰다리새우\(100g\)$", 100)],
    "설탕": [(r"하얀설탕\(1kg\)$", 1000)],
    "식용유": [(r"식용유\(900ml\)$", 830), (r"^오뚜기 콩기름\(900ml\)$", 830)],
    "참기름": [(r"참기름\(320ml\)$", 300)],
    "식초": [(r"사과식초\(900ml\)$", 900), (r"사과식초\(800ml\)$", 800)],
    "마요네즈": [(r"마요네즈\(500g\)$", 500)],
    "케첩": [(r"케찹\(500g\)$", 500)],
    "연어": [(r"생연어.*\((\d+)g\)$", "g")],
    "당면": [(r"자른.*당면\((\d+)g\)$", "g")],
    "버터": [(r"^서울우유 버터\(450g\)$", 450), (r"^알라 무염버터\(400g\)$", 400)],
}

# ---------------------------------------------------------------- 영양 출처 연결표
# 재료 -> (표, 식품명 정규식[, 최소 열량]). 여러 줄이 맞으면 중앙값을 쓴다.
# 최소 열량은 말린 면에 삶은 요리가, 보통 케첩에 저당 제품이 섞이지 않게 거르는 데 쓴다.
#   mat = 원재료성식품, food = 음식, proc = 가공식품
NUTRI = {
    "대파": ("mat", r"^파_대파_생것$"),
    "양파": ("mat", r"^양파_생것$|^양파_양파_생것$"),
    "감자": ("mat", r"^감자_.*생것$"),
    "당근": ("mat", r"^당근_뿌리_생것$"),
    "애호박": ("mat", r"^호박_애호박_생것$"),
    "양배추": ("mat", r"^양배추_생것$"),
    "배추김치": ("proc", r"포기김치$|포기배추김치$"),
    "콩나물": ("mat", r"^콩나물_생것$"),
    "시금치": ("mat", r"^시금치_.*_생것$"),
    "깻잎": ("mat", r"^들깨_잎_생것$"),
    "청양고추": ("mat", r"^고추_청양고추_생것$"),
    "무": ("mat", r"^무_조선무_뿌리_생것$"),
    "버섯": ("mat", r"^느타리버섯_.*_생것$"),
    "오이": ("mat", r"^오이_(취청|개량종)_생것$"),
    "상추": ("mat", r"^상추_.*청상추_생것$"),
    "숙주": ("mat", r"^숙주나물_생것$"),
    "토마토": ("mat", r"^토마토_생것$"),
    "건미역": ("mat", r"^미역류_미역_전체_말린것_.*_평균$"),
    "돼지고기": ("mat", r"^돼지고기_(앞다리|목심|삼겹살).*_생것$"),
    "소고기": ("mat", r"^소고기_한우\(1등급\)_(설도|우둔)_생것$"),
    "닭다리살": ("mat", r"^닭고기_넓적다리_생것$"),
    "닭가슴살": ("mat", r"^닭고기_가슴\(껍질 제거\)_생것$"),
    "계란": ("mat", r"^달걀_생것$"),
    "두부": ("proc", r"^(풀무원|CJ|행복한콩|국산콩).*두부$"),
    "순두부": ("proc", r"순두부$"),
    "고등어": ("mat", r"^고등어류_고등어_육_생것_.*평균$"),
    "오징어": ("mat", r"^오징어류_살오징어_육_생것"),
    "새우": ("mat", r"^새우류_흰다리새우_육_생것"),
    "바지락": ("mat", r"^바지락_.*육_생것_대표_평균$"),
    "떡국떡": ("proc", r"떡국떡$"),
    "떡볶이떡": ("proc", r"떡볶이떡$"),
    "김": ("mat", r"^김류_김_전체_말린것"),
    "쌀": ("mat", r"^멥쌀_.*_백미_생것$"),
    "고춧가루": ("mat", r"^고춧가루_분말화한것$"),
    "설탕": ("mat", r"^설탕_백설탕$"),
    "소금": ("mat", r"^소금_천일염$"),
    "다진마늘": ("mat", r"^마늘_구근_다진것$"),
    "우유": ("mat", r"^우유$"),
    "식용유": ("mat", r"^콩기름$"),
    "참기름": ("mat", r"^참기름$"),
    "간장": ("proc", r"양조간장"),
    "고추장": ("proc", r"태양초.*고추장$"),
    "된장": ("mat", r"^된장_ 재래$"),
    "라면": ("proc", r"(라면|라면사리)$", 400),
    "소면": ("proc", r"소면$", 330),
    "식빵": ("proc", r"우유식빵$"),
    "만두": ("proc", r"고기만두$"),
    "어묵": ("proc", r"사각어묵$"),
    "치즈": ("proc", r"슬라이스치즈$"),
    "마요네즈": ("proc", r"마요네즈$"),
    "케첩": ("proc", r"토마토 ?케(찹|첩)$", 90),
    "참치캔": ("proc", r"라이트스탠다드$"),
    "스팸": ("proc", r"(런천미트|스팸 ?클래식|스팸 ?오리지널)$"),
    "베이컨": ("proc", r"베이컨$"),
    "소시지": ("proc", r"(비엔나|비엔나 ?소[세시]지)$", 200),
    "부침가루": ("proc", r"부침가루$"),
    "카레가루": ("proc", r"카레(분말|가루)$|고형카레$|카레 ?(순한|약간매운|매운)맛$", 300),
    "단무지": ("proc", r"김밥단무지$"),
    "스파게티면": ("proc", r"(스파게티|스파게티면|스파게티니)$", 330),
    "식초": ("proc", r"^(2배 ?)?(사과|양조)식초$"),
    "굴소스": ("proc", r"굴소스$"),
    "토마토소스": ("proc", r"토마토 ?소스$"),
    "우동면": ("proc", r"우동면$|우동사리$"),
    "파프리카": ("mat", r"^파프리카\(착색단고추\)_.*_생것$"),
    "미나리": ("mat", r"^미나리_.*미나리_생것$"),
    "배추": ("mat", r"^배추_알배기_생것$"),
    "브로콜리": ("mat", r"^브로콜리_생것$"),
    "고구마": ("mat", r"^고구마_(점질|분질).*_생것$"),
    "가지": ("mat", r"^가지_생것$"),
    "부추": ("mat", r"^부추_(재래종|호부추)_생것$"),
    "단호박": ("mat", r"^호박_단호박_생것$"),
    "사과": ("mat", r"^사과_(부사|생것)"),
    "배": ("mat", r"^배_(신고|생것)"),
    "레몬": ("mat", r"^레몬_생것$"),
    "바나나": ("mat", r"^바나나_생것$"),
    "연어": ("mat", r"^연어류_연어_육_생것_수입"),
    "당면": ("mat", r"^당면_고구마_말린것$"),
    "버터": ("proc", r"버터$", 700),           # 700kcal 아래는 버터 맛 과자·빵이다
    "견과류": ("mat", r"^(땅콩|호두|아몬드)_(볶은것|말린것)$"),
}
NUTRI_COLS = {"에너지(kcal)": "열량kcal", "탄수화물(g)": "탄수화물g", "단백질(g)": "단백질g",
              "지방(g)": "지방g", "나트륨(mg)": "나트륨mg"}


def read_any(path: Path) -> pd.DataFrame:
    for enc in ("utf-8-sig", "cp949"):
        try:
            return pd.read_csv(path, encoding=enc, low_memory=False)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"{path.name}의 글자 인코딩을 모르겠습니다.")


# ---------------------------------------------------------------- 가격
def at_history(units: pd.Series) -> pd.DataFrame:
    m = read_any(RAW / "price_monthly_retail.csv")
    m["날짜"] = pd.to_datetime(m["가격등록연월"] + "-01")
    rows = []
    for name, (item, kind, piece_g) in AT.items():
        d = m[m["품목명"] == item]
        if kind:
            d = d[d["품종명"].astype(str).str.contains(kind, regex=True)]
        if d.empty:
            print(f"  aT에 없음: {name}")
            continue
        # 등급은 상품 > 中 > 중품 순으로 하나만 고른다.
        for g in ("상품", "中", "중품", "大", "小"):
            if (d["등급명"] == g).any():
                d = d[d["등급명"] == g]
                break
        unit = d["유통단계별단위"].astype(str).str.strip()
        w = pd.to_numeric(d["유통단계별무게"], errors="coerce")
        grams = np.where(unit == "kg", w * 1000, np.where(unit == "g", w, w * (piece_g or np.nan)))
        per_g = d["평균가격"].to_numpy(dtype=float) / grams
        h = pd.DataFrame({"날짜": d["날짜"].to_numpy(), "g당": per_g}).dropna()
        h = h.groupby("날짜", as_index=False)["g당"].mean()
        h["재료"] = name
        h["출처"] = "aT 월별 소매가격"
        rows.append(h)
    out = pd.concat(rows, ignore_index=True)
    out["가격"] = out["g당"] * out["재료"].map(units)
    return out


def _kca_grams(name: str, product: str) -> float | None:
    for pat, g in KCA[name]:
        mm = re.search(pat, product)
        if mm:
            return float(mm.group(1)) if g == "g" else float(g)
    return None


def kca_history(units: pd.Series) -> pd.DataFrame:
    stats = read_any(RAW / "price_necessities_stats.csv").rename(columns={"평균판매가격": "가격원"})
    store = read_any(RAW / "price_necessities.csv")
    store = (store.groupby(["조사일", "상품명"], as_index=False)["판매가격"].mean()
             .rename(columns={"판매가격": "가격원"}))
    both = pd.concat([stats[["조사일", "상품명", "가격원"]], store], ignore_index=True)
    both["날짜"] = pd.to_datetime(both["조사일"])
    rows = []
    for name in KCA:
        g = both["상품명"].map(lambda p, n=name: _kca_grams(n, p))
        d = both[g.notna()].assign(g=g[g.notna()])
        if d.empty:
            print(f"  참가격에 없음: {name}")
            continue
        d = d.assign(g당=d["가격원"] / d["g"])
        h = d.groupby("날짜", as_index=False)["g당"].mean()
        h["재료"] = name
        h["출처"] = "한국소비자원 참가격"
        rows.append(h)
    out = pd.concat(rows, ignore_index=True)
    out["가격"] = out["g당"] * out["재료"].map(units)
    return out


def _near(h: pd.DataFrame, day: pd.Timestamp, lo: int, hi: int) -> float:
    w = h[(h["날짜"] >= day - pd.Timedelta(days=hi)) & (h["날짜"] <= day - pd.Timedelta(days=lo))]
    return float(w.iloc[-1]["가격"]) if len(w) else np.nan


def latest_table(hist: pd.DataFrame, ing: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name, h in hist.sort_values("날짜").groupby("재료"):
        d0 = h["날짜"].max()
        now = float(h.iloc[-1]["가격"])
        older = h[h["날짜"] < d0 - pd.Timedelta(days=180)]
        normal = float(older["가격"].mean()) if len(older) >= 3 else float(h["가격"].mean())
        rows.append({
            "재료": name, "조사일": d0.date().isoformat(),
            "판매단위": ing.at[name, "판매단위"], "단위g": int(ing.at[name, "단위g"]),
            "가격": now, "1주전": _near(h, d0, 5, 16), "1개월전": _near(h, d0, 20, 45),
            "1년전": _near(h, d0, 330, 400), "평년": normal, "출처": h.iloc[-1]["출처"],
        })
    out = pd.DataFrame(rows)
    for c in ["가격", "1주전", "1개월전", "1년전", "평년"]:
        out[c] = (out[c] / 10).round() * 10
    return out


# ---------------------------------------------------------------- 영양
def nutrition_table() -> pd.DataFrame:
    tables = {
        "mat": read_any(RAW / "nutri_material.csv"),
        "food": read_any(RAW / "nutri_food.csv"),
        "proc": read_any(RAW / "nutri_processed.csv"),
    }
    rows = []
    for name, spec in NUTRI.items():
        tab, pat = spec[0], spec[1]
        t = tables[tab]
        m = t[t["식품명"].astype(str).str.contains(pat, regex=True)]
        base = m["영양성분함량기준량"].astype(str)
        m = m[base.str.match(r"^100\s*(g|ml|mL)$")]
        if len(spec) > 2:
            m = m[pd.to_numeric(m["에너지(kcal)"], errors="coerce") >= spec[2]]
        if m.empty:
            print(f"  영양 없음: {name} ({pat})")
            continue
        vals = m[list(NUTRI_COLS)].apply(pd.to_numeric, errors="coerce").median()
        row = {"재료": name, **{NUTRI_COLS[k]: round(float(v), 1) for k, v in vals.items()}}
        row["출처"] = {"mat": "식약처 원재료성식품", "food": "식약처 음식", "proc": "식약처 가공식품"}[tab]
        row["식품명예"] = m["식품명"].iloc[0]
        row["맞은줄수"] = len(m)
        rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    ing = pd.read_csv(OUT / "ingredients.csv", encoding="utf-8-sig").set_index("재료")
    units = ing["단위g"].astype(float)

    print("가격 흐름 만드는 중")
    hist = pd.concat([at_history(units), kca_history(units)], ignore_index=True)
    hist = hist[hist["재료"].isin(ing.index)].sort_values(["재료", "날짜"])
    hist["가격"] = hist["가격"].round()
    hist[["재료", "날짜", "가격", "출처"]].to_csv(OUT / "price_history.csv", index=False, encoding="utf-8-sig")
    latest = latest_table(hist, ing)
    latest.to_csv(OUT / "prices_real.csv", index=False, encoding="utf-8-sig")
    print(f"  실제 가격이 있는 재료 {len(latest)}/{len(ing)}개, 가격 기록 {len(hist):,}줄")
    print(f"  예시 값이 남는 재료: {sorted(set(ing.index) - set(latest['재료']))}")

    print("영양 표 만드는 중")
    nut = nutrition_table()
    nut.to_csv(OUT / "nutrition_real.csv", index=False, encoding="utf-8-sig")
    print(f"  실제 영양이 있는 재료 {len(nut)}/{len(ing)}개")
    print(f"  예시 값이 남는 재료: {sorted(set(ing.index) - set(nut['재료']))}")


if __name__ == "__main__":
    main()
