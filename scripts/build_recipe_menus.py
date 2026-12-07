r"""식품안전나라 레시피 DB(data/raw/cookrcp01.json)를 앱의 메뉴 표로 바꾼다.

실행:  .venv\Scripts\python scripts/build_recipe_menus.py [--sample]
먼저 scripts/fetch_recipes.py 로 레시피를 받아야 한다.

만드는 파일
  data/menus_recipe.csv            메뉴 (menus.csv 와 같은 열 + 출처, 레시피번호, 그림)
  data/menu_ingredients_recipe.csv 메뉴별 재료 1인분 g (menu_ingredients.csv 와 같은 꼴)
  data/recipe_steps.csv            만드는 법 (메뉴ID, 순서, 설명, 그림)
  docs/recipe_unmatched.csv        재료 표에 없어서 맞추지 못한 재료와 나온 횟수 (재료 표를 늘릴 때 본다)

레시피의 재료 문장("연두부 75g(3/4모), 달걀 30g(1/2개) ...")을 쪼개 g 단위 사용량을 읽고, 이름을
앱의 재료 표(data/ingredients.csv)에 맞춘다. 맞춘 재료가 레시피 무게의 대부분을 차지할 때만 메뉴로 쓴다.
재료 표에 없는 재료가 많이 들어간 레시피를 넣으면 재료비가 실제보다 싸게 나오기 때문이다.
물, 후추, 깨처럼 값이 거의 들지 않는 것은 계산에서 뺀다.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data"

MIN_SHARE = 0.80      # 맞춘 재료가 레시피 무게(물·향신료 제외)에서 차지해야 하는 몫
STAPLE_RICE_G = 100   # 국·찌개·반찬 레시피에 곁들이는 밥(쌀 무게). 팀이 만든 메뉴와 같다.
COOKED_RICE_TO_RICE = 0.45  # 지은 밥 g -> 쌀 g

# 계산에서 빼는 것: 값이 거의 들지 않거나 아주 조금 쓰는 것
FREE = re.compile(
    r"^(물|정수물|끓는물|찬물|얼음|얼음물|육수|다시마육수|멸치육수|채수|후추|후춧가루|흰후추|통후추|깨|참깨|통깨|"
    r"깨소금|볶은깨|검은깨|생강|생강즙|다진생강|월계수잎|파슬리|파슬리가루|바질|로즈마리|타임|허브|계피|계핏가루|"
    r"녹말물|전분물|소금물|맛술|미림|청주|정종|와인|화이트와인|레드와인|레몬즙|식용색소|베이킹파우더|베이킹소다|이쑤시개|꼬치|"
    r"다시마|국물용다시마|멸치|국멸치|국물용멸치|마른멸치|닭육수|육수용|채소육수|가쓰오부시|흑임자|들깻가루|들깨가루|"
    r"대추|쑥갓|무순|새싹|새싹채소|오레가노|생강가루|마늘가루약간|카레가루약간|백후춧가루|강황가루|계피가루|쪽파약간|"
    r"건다시마|가다랑어포|물전분|레몬주스|파프리카가루|와사비|연겨자|겨자|겨자가루|머스터드|홀그레인머스터드|치킨스톡|가루치킨스톡|굵은소금|함초|어간장|멸치액젓|까나리액젓|액젓|새우젓|맛간장약간)$"
)

# 재료 표 이름 -> 레시피에 나오는 이름(공백과 꾸밈말을 지운 뒤 통째로 맞춘다)
ALIASES: dict[str, str] = {
    "대파": r"대파|파|실파|쪽파|송송썬파|다진파|다진대파|파채|대파흰부분|대파잎|청파|흰파",
    "양파": r"양파|적양파|자색양파|다진양파|양파채",
    "감자": r"감자|알감자|햇감자",
    "당근": r"당근|다진당근|당근채",
    "애호박": r"애호박|호박|주키니|돼지호박",
    "양배추": r"양배추|적양배추|양배추잎",
    "배추김치": r"김치|백김치|배추김치|묵은지|신김치|포기김치|저염김치",
    "콩나물": r"콩나물",
    "시금치": r"시금치",
    "깻잎": r"깻잎",
    "청양고추": r"청양고추|풋고추|고추|홍고추|청고추|붉은고추|꽈리고추|다진고추|아삭이고추|오이고추|건고추|마른고추",
    "무": r"무|무채|조선무",
    "버섯": r"버섯|양송이|건표고버섯|마른표고버섯|표고버섯|생표고버섯|느타리버섯|새송이버섯|팽이버섯|양송이버섯|만가닥버섯|목이버섯|느타리|새송이|표고|팽이",
    "오이": r"오이|다다기오이|백오이|취청오이",
    "상추": r"상추|양상추|로메인|로메인상추|청상추|적상추|어린잎|어린잎채소|샐러드채소|치커리",
    "숙주": r"숙주|숙주나물",
    "토마토": r"토마토|방울토마토|완숙토마토",
    "건미역": r"미역|건미역|마른미역|불린미역",
    "돼지고기": r"돼지고기|돼지안심|돼지등심|돼지목살|목살|돼지앞다리살|앞다리살|돼지뒷다리살|삼겹살|다진돼지고기|돼지고기안심|돼지고기등심|돼지고기앞다리",
    "소고기": r"소고기|쇠고기|쇠고기등심|소고기등심|쇠고기안심|소불고기|쇠고기불고기|다진소고기|다진쇠고기|소고기우둔|쇠고기우둔|소고기홍두깨|소고기양지|양지|우둔살|한우|불고기용소고기|소안심|소등심|소고기안심|쇠고기안심",
    "닭다리살": r"닭고기|닭|닭다리|닭다리살|닭다릿살|닭봉|닭날개|닭볶음탕용닭|닭정육",
    "닭가슴살": r"닭가슴살|닭안심|닭안심살|닭고기살|닭가슴살살",
    "계란": r"달걀|계란|달걀흰자|달걀노른자|메추리알|삶은달걀|삶은계란|달걀물",
    "두부": r"두부|부침두부|찌개두부|부침용두부|으깬두부|두부으깬것",
    "순두부": r"순두부|연두부",
    "참치캔": r"참치|참치캔|통조림참치|참치통조림",
    "스팸": r"스팸|런천미트|햄",
    "소시지": r"소시지|소세지|비엔나소시지|비엔나",
    "베이컨": r"베이컨",
    "어묵": r"어묵|사각어묵|오뎅",
    "고등어": r"고등어|고등어살|자반고등어",
    "오징어": r"오징어|물오징어|오징어몸통",
    "새우": r"새우|새우살|칵테일새우|중하|대하|흰다리새우|냉동새우|건새우|보리새우",
    "바지락": r"바지락|바지락살|조개|조갯살|모시조개|모시조개살",
    "만두": r"만두|냉동만두",
    "떡국떡": r"떡국떡|떡국용떡",
    "떡볶이떡": r"떡볶이떡|떡|가래떡|조랭이떡|쌀떡",
    "라면": r"라면|라면사리",
    "소면": r"소면|국수|중면|국수면|국수사리|메밀국수|메밀면",
    "우동면": r"우동면|우동사리|우동",
    "스파게티면": r"스파게티|스파게티면|파스타|파스타면|펜네|푸실리|링귀니",
    "식빵": r"식빵|빵|통밀식빵|호밀식빵",
    "부침가루": r"부침가루|밀가루|튀김가루|중력분|박력분|강력분|통밀가루|전분|녹말|녹말가루|감자전분|옥수수전분|빵가루|찹쌀가루|쌀가루|습식쌀가루|메밀가루",
    "카레가루": r"카레가루|카레|카레분말",
    "김": r"김|김밥김|구운김|김가루|조미김",
    "단무지": r"단무지",
    "우유": r"우유|저지방우유|무지방우유|두유|생크림|휘핑크림|플레인요거트|요거트|요구르트",
    "치즈": r"치즈|슬라이스치즈|모짜렐라치즈|모차렐라치즈|피자치즈|체다치즈|파마산치즈|파르메산치즈|리코타치즈|크림치즈",
    "토마토소스": r"토마토소스|토마토페이스트|파스타소스",
    "쌀": r"쌀|백미|멥쌀|현미|현미쌀|찹쌀|불린쌀|잡곡|보리|흑미|귀리|오트밀|누룽지",
    "간장": r"간장|저염간장|진간장|국간장|양조간장|맛간장|저나트륨간장|조선간장",
    "고추장": r"고추장|저염고추장",
    "된장": r"된장|저염된장|재래된장",
    "고춧가루": r"고춧가루|고운고춧가루",
    "설탕": r"설탕|황설탕|흑설탕|백설탕|올리고당|물엿|요리당|조청|꿀|매실청|매실액|유자청|생강청|레몬청|자일로스설탕|아가베시럽|메이플시럽",
    "소금": r"소금|천일염|꽃소금|구운소금|죽염|함초소금|볶은소금|맛소금|저염소금",
    "식용유": r"식용유|카놀라유|포도씨유|올리브유|올리브오일|엑스트라버진올리브유|콩기름|해바라기유|현미유|기름|튀김기름|튀김유|마늘기름|고추기름|들기름약간",
    "참기름": r"참기름|들기름",
    "식초": r"식초|사과식초|현미식초|양조식초|발사믹식초|발사믹|감식초",
    "굴소스": r"굴소스",
    "마요네즈": r"마요네즈|저지방마요네즈",
    "케첩": r"케첩|케찹|토마토케첩|토마토케찹",
    "다진마늘": r"마늘|다진마늘|통마늘|편마늘|마늘즙|깐마늘|마늘가루",
    # 레시피 DB에 자주 나와서 더한 재료
    "파프리카": r"파프리카|노랑파프리카|노란파프리카|빨강파프리카|빨간파프리카|홍파프리카|황파프리카|주황파프리카|초록파프리카|피망|청피망|홍피망|황피망|적피망|미니파프리카",
    "미나리": r"미나리|돌미나리|참나물",
    "배추": r"배추|알배추|알배기배추|배춧잎|배추잎|봄동|얼갈이|얼갈이배추|청경채|청경",
    "브로콜리": r"브로콜리|브로컬리|브로콜리니|콜리플라워",
    "고구마": r"고구마|밤고구마|호박고구마",
    "가지": r"가지",
    "부추": r"부추|영양부추|조선부추|솔부추|쪽부추",
    "단호박": r"단호박|미니단호박",
    "사과": r"사과|풋사과",
    "배": r"배|배즙|신고배",
    "레몬": r"레몬|라임",
    "바나나": r"바나나",
    "연어": r"연어|훈제연어|생연어",
    "당면": r"당면|자른당면",
    "버터": r"버터|가염버터|무염버터",
    "견과류": r"견과류|호두|땅콩|아몬드|잣|캐슈너트|피칸|해바라기씨|호박씨|아몬드슬라이스|다진땅콩|다진호두",
}
COOKED_RICE = re.compile(r"^(밥|쌀밥|흰밥|현미밥|잡곡밥|보리밥|흑미밥|찬밥|공깃밥|백미밥|오곡밥|귀리밥|즉석밥)$")

# 이름 앞뒤에 붙는 꾸밈말. 지운 뒤에 맞춘다.
PREFIX = re.compile(
    r"^(다진|채썬|채 썬|썬|저염|저나트륨|무염|국내산|국산|손질한|손질된|냉동|해동한|삶은|데친|볶은|구운|칵테일|깐|"
    r"슬라이스|잘게썬|불린|말린|건|굵은|고운|신선한|유기농|어린|작은|큰|얇게썬|빨간|빨강|붉은|노란|노랑|초록|주황|"
    r"청|홍|황|적|흰|양념|재료|주재료|부재료|육수|고명|소스|드레싱|양념장|곁들임|곁들임채소|반죽|속재료|토핑)\s+"
)
SUFFIX = re.compile(r"(다진것|간것|채|즙|가루약간|약간|조금|적당량|적량|소량)$")
SECTION = re.compile(r"^[^,:：()]{0,20}[:：]")   # "양념장 :" 같은 머리말
SERVINGS = re.compile(r"(\d+)\s*인분")
NUM = r"(\d+(?:\.\d+)?(?:/\d+)?|\d*[½⅓⅔¼¾⅛])"
GRAM = re.compile(NUM + r"\s*(kg|g|ml|mL|ML|L|G|그램|cc)(?![a-zA-Z])")
COUNT = re.compile(NUM + r"\s*(Ts|ts|T|t|큰술|큰 술|작은술|작은 술|스푼|컵|개|쪽|장|대|줌|공기|마리|모|봉지|봉|캔|알|줄기|송이|톨|뿌리|포기|단)")
FRAC = {"½": 0.5, "⅓": 1 / 3, "⅔": 2 / 3, "¼": 0.25, "¾": 0.75, "⅛": 0.125}

# 숟가락·컵은 무게로 바꾼다(물 기준 어림).
SPOON_G = {"ts": 5, "t": 5, "작은술": 5, "작은 술": 5, "Ts": 15, "T": 15, "큰술": 15, "큰 술": 15, "스푼": 15, "컵": 200}
# 개수로 적힌 재료의 한 개 무게(g). 재료 표 이름 기준, 레시피에 흔한 것만.
PIECE_G = {
    "계란": 50, "양파": 200, "감자": 150, "당근": 150, "애호박": 300, "오이": 150, "토마토": 150, "다진마늘": 5,
    "대파": 80, "청양고추": 10, "깻잎": 2, "상추": 10, "버섯": 20, "두부": 300, "순두부": 350, "고등어": 300,
    "오징어": 250, "새우": 15, "식빵": 35, "김": 2.5, "치즈": 18, "소시지": 15, "라면": 120, "참치캔": 100,
    "스팸": 200, "만두": 30, "쌀": 90, "배추김치": 30, "무": 800, "양배추": 1000, "시금치": 10, "콩나물": 300,
    "파프리카": 150, "사과": 250, "배": 600, "레몬": 120, "바나나": 120, "브로콜리": 300, "고구마": 200,
    "가지": 150, "단호박": 1000, "연어": 100, "버터": 10, "부추": 300, "미나리": 200,
}


def num_value(tok: str) -> float:
    if tok and tok[-1] in FRAC:
        return (float(tok[:-1]) if tok[:-1] else 0) + FRAC[tok[-1]]
    if "/" in tok:
        a, b = tok.split("/")
        return float(a) / float(b)
    return float(tok)


ALIAS_RE = {ing: re.compile(rf"^(?:{pat})$") for ing, pat in ALIASES.items()}


def norm_name(raw: str) -> str:
    s = re.sub(r"\(.*?\)|\[.*?\]|<.*?>|\(.*$", "", raw)
    s = re.sub(r"[●○•·■□▶▷★☆※\-–]+", " ", s).strip()
    for _ in range(3):
        s2 = PREFIX.sub("", s)
        if s2 == s:
            break
        s = s2
    s = re.sub(r"\s+", "", s)
    return SUFFIX.sub("", s) or s


def match_ingredient(name: str) -> str | None:
    for ing, rx in ALIAS_RE.items():
        if rx.match(name):
            return ing
    return None


def split_top(line: str) -> list[str]:
    """괄호 밖의 쉼표로만 나눈다. "참치(캔, 30g)" 은 한 덩어리로 둔다."""
    out, depth, cur = [], 0, ""
    for ch in line:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        if ch in ",，、" and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


def token_grams(tok: str, name: str) -> float | None:
    m = GRAM.search(tok)
    if m:
        v = num_value(m.group(1))
        return v * 1000 if m.group(2).lower() in ("kg", "l") else v
    m = COUNT.search(tok)
    if not m:
        return None
    v, unit = num_value(m.group(1)), m.group(2)
    if unit in SPOON_G:
        return v * SPOON_G[unit]
    ing = "쌀" if COOKED_RICE.match(name) else match_ingredient(name)
    if unit == "공기":
        return v * 210
    if ing in PIECE_G:
        return v * PIECE_G[ing]
    return None


def parse_parts(text: str) -> tuple[list[tuple[str, float]], list[str], int]:
    """재료 문장 -> ([(이름, g)], [양을 못 읽은 이름], 몇 인분)."""
    text = text.replace("\r", "")
    sm = SERVINGS.search(text)
    servings = int(sm.group(1)) if sm and 1 <= int(sm.group(1)) <= 10 else 1
    items: list[tuple[str, float]] = []
    noamount: list[str] = []
    for line in text.split("\n"):
        line = re.sub(r"\[[^\]]*인분[^\]]*\]", "", line).strip()
        line = SECTION.sub("", line).strip()
        for tok in split_top(line):
            tok = SECTION.sub("", tok.strip().strip(".")).strip()
            if not tok:
                continue
            # 이름은 첫 괄호나 첫 숫자 앞까지
            head = re.split(r"[(\[]|\d|[½⅓⅔¼¾]", tok, maxsplit=1)[0]
            name = norm_name(head)
            if not name or len(name) > 15:
                continue
            g = token_grams(tok, name)
            if g is None:
                noamount.append(name)
                continue
            items.append((name, g))
    return items, noamount, servings


def kind_of(name: str, pat2: str) -> str:
    rules = [
        (r"찌개|전골", "찌개"), (r"국$|탕$|국밥|스프|수프", "국"),
        (r"볶음밥|덮밥|비빔밥|김밥|주먹밥|리조또|죽$|밥$|라이스|초밥|쌈밥|유부초밥", "밥"),
        (r"국수|면$|파스타|스파게티|우동|라면|짜장|짬뽕|냉면|칼국수|수제비", "면"),
        (r"샐러드", "샐러드"), (r"토스트|샌드위치|버거|피자|빵", "빵"),
        (r"볶음", "볶음"), (r"조림|찜$|찜닭", "조림"), (r"구이|스테이크", "구이"),
        (r"전$|부침|지짐|전병", "전"), (r"떡볶이|어묵|순대", "분식"),
    ]
    for pat, k in rules:
        if re.search(pat, name.replace(" ", "")):
            return k
    return {"국&찌개": "국", "밥": "밥", "일품": "일품", "반찬": "반찬"}.get(pat2, "기타")


MIN_MEAL_KCAL = 350   # 이보다 열량이 낮으면 한 끼 메뉴로 쓰지 않는다
SNACK = re.compile(r"약식|케이크|케익|쿠키|머핀|와플|스콘|타르트|파이$|푸딩|양갱|주스|스무디|라떼|에이드|차$|음료|셰이크|쉐이크|"
                   r"아이스|젤리|강정$|정과|칩$|과자|무스|마카롱|브라우니|도넛|츄러스|빙수|화채|식혜|수정과")
SEASON_CAP_G = {"소금": 3, "간장": 20, "된장": 25, "고추장": 25, "설탕": 25, "고춧가루": 10}
OIL_CAP_G = 15        # 1인분 기름. 튀김 기름 200g 같은 것은 먹는 양이 아니다.
WAY_MIN = {"끓이기": 15, "볶기": 8, "굽기": 10, "찌기": 18, "튀기기": 18, "기타": 6}

PROTEIN_CATS = {"육류", "수산", "계란", "콩", "가공"}

WAY = {"끓이기": "끓이기", "볶기": "볶기", "굽기": "굽기", "찌기": "찌기", "튀기기": "튀기기", "기타": "무치기"}


def build(rows: list[dict], ing_table: pd.DataFrame, kcal100: dict[str, float] | None = None,
          team_names: set[str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    kcal100 = kcal100 or {}
    team_names = {n.replace(" ", "") for n in (team_names or set())}
    staples = set(ing_table.loc[ing_table["기본재료"] == 1, "재료"])
    cat = ing_table.set_index("재료")["분류"].to_dict()
    menus, usage, steps = [], [], []
    unmatched: Counter = Counter()
    unmatched_g: Counter = Counter()
    skipped = Counter()
    seen_names: set[str] = set()

    for r in sorted(rows, key=lambda r: int(r.get("RCP_SEQ") or 0)):
        name = (r.get("RCP_NM") or "").strip()
        pat2 = (r.get("RCP_PAT2") or "").strip()
        if not name or name in seen_names or name.replace(" ", "") in team_names:
            skipped["이름 없음·중복"] += 1
            continue
        if pat2 in ("후식",):
            skipped["후식"] += 1
            continue
        items, _noamount, servings = parse_parts(r.get("RCP_PARTS_DTLS") or "")
        if not items:
            skipped["재료 양을 못 읽음"] += 1
            continue

        grams: dict[str, float] = {}
        total = matched = 0.0
        miss: list[tuple[str, float]] = []
        for n, g in items:
            if FREE.match(n):
                continue
            g = g / servings
            total += g
            if COOKED_RICE.match(n):
                ing, g_use = "쌀", g * COOKED_RICE_TO_RICE
            else:
                ing, g_use = match_ingredient(n), g
            if ing is None:
                miss.append((n, g))
                continue
            matched += g
            grams[ing] = grams.get(ing, 0) + g_use
        for n, g in miss:
            unmatched[n] += 1
            unmatched_g[n] += g

        non_staple = {k: v for k, v in grams.items() if k not in staples}
        if total <= 0 or not non_staple:
            skipped["주재료를 못 맞춤"] += 1
            continue
        if matched / total < MIN_SHARE:
            skipped["재료 표에 없는 재료가 많음"] += 1
            continue

        # 튀김 기름은 대부분 남는다. 먹는 양만 센다.
        if grams.get("식용유", 0) > OIL_CAP_G * 2:
            grams["식용유"] = OIL_CAP_G * 2
        # 몇 인분인지 적지 않은 레시피가 많다. 레시피가 밝힌 1인분 열량과 견줘 여러 인분이면 나눈다.
        info_kcal = pd.to_numeric(r.get("INFO_ENG"), errors="coerce")
        calc_kcal = sum(g * kcal100.get(k, 0) / 100 for k, g in grams.items())
        est = 1
        if pd.notna(info_kcal) and info_kcal >= 50 and calc_kcal / info_kcal >= 1.6:
            est = int(min(6, round(calc_kcal / info_kcal)))
            grams = {k: g / est for k, g in grams.items()}
        if grams.get("식용유", 0) > OIL_CAP_G:
            grams["식용유"] = OIL_CAP_G
        # 절임·데침용 소금처럼 먹지 않는 양념이 섞여 있어서 1인분 상한을 둔다.
        for k, cap in SEASON_CAP_G.items():
            if grams.get(k, 0) > cap:
                grams[k] = cap

        kind = kind_of(name, pat2)
        # 반찬 레시피는 밥과 함께 한 끼가 될 만큼 단백질 재료가 들어간 것만 쓴다(방울토마토 소박이 같은 곁들이는 뺀다).
        protein = sum(g for k, g in grams.items() if cat.get(k) in PROTEIN_CATS)
        if pat2 == "반찬" and protein < 40:
            skipped["곁들이 반찬"] += 1
            continue
        if SNACK.search(name.replace(" ", "")):
            skipped["간식·음료"] += 1
            continue
        base_g = sum(grams.get(k, 0) for k in ("라면", "소면", "우동면", "스파게티면", "식빵", "떡국떡", "떡볶이떡", "만두", "당면"))
        if base_g < 50 and kind in ("찌개", "국", "볶음", "조림", "구이", "전", "반찬", "일품", "기타"):
            # 밥과 먹는 요리는 밥 한 공기(쌀 100g)를 채운다. 레시피에 쌀이 조금 들어 있으면 모자란 만큼만 더한다.
            grams["쌀"] = max(grams.get("쌀", 0), STAPLE_RICE_G)
        meal_kcal = sum(g * kcal100.get(k, 0) / 100 for k, g in grams.items())
        if kcal100 and meal_kcal < MIN_MEAL_KCAL:
            skipped["한 끼로 모자람"] += 1
            continue

        mid = f"r{int(r['RCP_SEQ']):04d}"
        n_steps = sum(1 for i in range(1, 21) if (r.get(f"MANUAL{i:02d}") or "").strip())
        spicy_g = grams.get("고춧가루", 0) + grams.get("고추장", 0) + grams.get("청양고추", 0)
        broth = int(kind in ("찌개", "국") or pat2 == "국&찌개")
        menus.append({
            "메뉴ID": mid, "메뉴": name, "갈래": kind, "조리법": WAY.get(r.get("RCP_WAY2") or "", "기타"),
            # 조리 시간은 레시피에 없어서 조리법과 단계 수로 어림한다.
            "조리분": int(min(45, max(10, WAY_MIN.get(r.get("RCP_WAY2") or "", 10) + 3 * n_steps))),
            "매운정도": 0 if spicy_g < 1 else (1 if spicy_g < 6 else 2),
            "국물": broth,
            "출처": "식품안전나라 레시피",
            "레시피번호": int(r["RCP_SEQ"]),
            "레시피분류": pat2,
            "레시피열량": pd.to_numeric(r.get("INFO_ENG"), errors="coerce"),
            "레시피나트륨": pd.to_numeric(r.get("INFO_NA"), errors="coerce"),
            "그림": (r.get("ATT_FILE_NO_MAIN") or r.get("ATT_FILE_NO_MK") or "").strip(),
            "맞춘몫": round(matched / total, 2),
            "추정인분": est,
            "팁": re.sub(r"\s+", " ", r.get("RCP_NA_TIP") or "").strip(),
        })
        for ing, g in grams.items():
            usage.append({"메뉴ID": mid, "재료": ing, "1인분g": round(g, 1)})
        for i in range(1, 21):
            t = (r.get(f"MANUAL{i:02d}") or "").strip()
            if t:
                # 끝에 붙은 그림 번호 글자(a, b, c ...)를 지운다.
                t = re.sub(r"(?<=[.다요])[a-z]$", "", t.replace("\n", " ")).strip()
                t = re.sub(r"^\d+\s*[.)]\s*", "", t)  # 앞의 "1." 은 화면이 붙인다
                steps.append({"메뉴ID": mid, "순서": i, "설명": t, "그림": (r.get(f"MANUAL_IMG{i:02d}") or "").strip()})
        seen_names.add(name)

    un = pd.DataFrame(
        [{"재료": n, "레시피수": c, "합계g": round(unmatched_g[n])} for n, c in unmatched.most_common()]
    )
    return pd.DataFrame(menus), pd.DataFrame(usage), pd.DataFrame(steps), un, dict(skipped)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true")
    args = ap.parse_args()
    src = RAW / ("cookrcp01_sample.json" if args.sample else "cookrcp01.json")
    rows = json.loads(src.read_text(encoding="utf-8"))["row"]
    ing_table = pd.read_csv(OUT / "ingredients.csv", encoding="utf-8-sig")
    nut = pd.read_csv(OUT / "nutrition.csv", encoding="utf-8-sig").set_index("재료")["열량kcal"]
    if (OUT / "nutrition_real.csv").exists():
        real = pd.read_csv(OUT / "nutrition_real.csv", encoding="utf-8-sig").set_index("재료")["열량kcal"]
        nut = real.combine_first(nut)

    team = set(pd.read_csv(OUT / "menus.csv", encoding="utf-8-sig")["메뉴"])
    menus, usage, steps, un, skipped = build(rows, ing_table, nut.to_dict(), team)
    print(f"레시피 {len(rows)}개 중 메뉴로 쓴 것 {len(menus)}개")
    for k, v in sorted(skipped.items(), key=lambda kv: -kv[1]):
        print(f"  뺀 까닭 {k}: {v}")
    if args.sample:
        print(menus.to_string())
        print(usage.to_string())
        print(un.head(20).to_string())
        return
    menus.to_csv(OUT / "menus_recipe.csv", index=False, encoding="utf-8-sig")
    usage.to_csv(OUT / "menu_ingredients_recipe.csv", index=False, encoding="utf-8-sig")
    steps.to_csv(OUT / "recipe_steps.csv", index=False, encoding="utf-8-sig")
    un.to_csv(ROOT / "docs" / "recipe_unmatched.csv", index=False, encoding="utf-8-sig")
    print(menus["갈래"].value_counts().to_string())
    print("맞추지 못한 재료 상위:", ", ".join(f"{a}({b})" for a, b in un.head(25)[["재료", "레시피수"]].values))


if __name__ == "__main__":
    main()
