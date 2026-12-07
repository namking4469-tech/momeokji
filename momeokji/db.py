"""모먹지 데이터베이스.

표 설계(스키마)는 SQLAlchemy로 한 번 적고, 같은 설계로 SQLite와 PostgreSQL 어느 쪽에서나 돈다.
어느 데이터베이스를 쓸지는 환경 변수 DATABASE_URL 하나로 정한다.

    (없음)                                  sqlite:///data/momeokji.db  (기본값, 파일 하나)
    DATABASE_URL=postgresql+psycopg://사용자:비밀번호@호스트:5432/momeokji

표는 두 갈래다.

기준 자료  data/*.csv 에서 만든다. CSV가 바뀌면 다시 만든다(build_reference).
    ingredient       재료. 파는 단위, 기본 재료 여부, 알레르기
    menu             메뉴. 직접 만든 것과 식품안전나라 레시피에서 온 것
    menu_ingredient  메뉴별 재료와 1인분 g          (menu, ingredient 를 가리키는 외래 키)
    recipe_step      레시피 메뉴의 조리 순서          (menu 를 가리키는 외래 키)
    price            재료 가격. kind = example(예시) / real(aT·참가격) / kamis(KAMIS)
    price_history    재료별 가격 흐름
    nutrition        재료 100g당 영양. kind = example / real
    demo_member      시연용 회원 (data/demo_members.json)
    demo_feedback    시연용 회원의 좋아요·별로예요 기록
    meta             기준 자료를 만든 시각과 CSV 지문

사용자 자료  화면에서 쓴다. 기준 자료를 다시 만들어도 지우지 않는다.
    member           회원 (회원가입으로 만든 것)
    feedback         회원의 좋아요·별로예요 기록     (member 를 가리키는 외래 키, 회원을 지우면 함께 지움)
    receipt_check    영수증 확인 결과                (member 를 가리키는 외래 키)

사용자 자료는 기준 자료(menu)를 외래 키로 묶지 않았다. 메뉴 표는 다시 만들 수 있는데,
그때 옛 기록 때문에 다시 만들기가 막히면 안 되기 때문이다. 대신 메뉴 이름을 함께 적어 둔다.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from datetime import datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import (
    Boolean, CheckConstraint, Column, Date, DateTime, Float, ForeignKey, Index, Integer, MetaData,
    String, Table, Text, create_engine, event, inspect, select, text,
)
from sqlalchemy.engine import Engine

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DEFAULT_URL = f"sqlite:///{(DATA_DIR / 'momeokji.db').as_posix()}"

ref = MetaData()    # 기준 자료
user = MetaData()   # 사용자 자료


def _c(name: str, type_, ko: str, *args, **kw) -> Column:
    """영어 열 이름을 쓰고, 화면과 분석 코드가 쓰는 한국어 이름을 info에 적어 둔다."""
    return Column(name, type_, *args, info={"ko": ko}, **kw)


ingredient = Table(
    "ingredient", ref,
    _c("name", String(40), "재료", primary_key=True),
    _c("category", String(20), "분류", nullable=False),
    _c("sale_unit", String(20), "판매단위", nullable=False),
    _c("unit_g", Float, "단위g", nullable=False),
    _c("is_staple", Integer, "기본재료", nullable=False, default=0),
    _c("keeps_long", Integer, "오래보관", nullable=False, default=0),
    _c("allergens", String(200), "알레르기", nullable=False, default=""),
    Column("seq", Integer, nullable=False),  # 원본의 재료 순서(목록을 보여 주는 순서)
    CheckConstraint("unit_g > 0", name="ck_ingredient_unit_g"),
)

menu = Table(
    "menu", ref,
    _c("menu_id", String(10), "메뉴ID", primary_key=True),
    _c("name", String(100), "메뉴", nullable=False),
    _c("kind", String(20), "갈래", nullable=False),
    _c("method", String(20), "조리법"),
    _c("cook_min", Integer, "조리분"),
    _c("spicy", Integer, "매운정도"),
    _c("soup", Integer, "국물"),
    _c("source", String(40), "출처", nullable=False),
    _c("recipe_no", Integer, "레시피번호"),
    _c("recipe_category", String(20), "레시피분류"),
    _c("recipe_kcal", Float, "레시피열량"),
    _c("recipe_sodium", Float, "레시피나트륨"),
    _c("image_url", String(300), "그림"),
    _c("matched_share", Float, "맞춘몫"),
    _c("est_servings", Float, "추정인분"),
    _c("tip", Text, "팁"),
)

menu_ingredient = Table(
    "menu_ingredient", ref,
    _c("menu_id", String(10), "메뉴ID", ForeignKey("menu.menu_id", ondelete="CASCADE"), primary_key=True),
    _c("ingredient", String(40), "재료", ForeignKey("ingredient.name"), primary_key=True),
    _c("grams", Float, "1인분g", nullable=False),
    Column("seq", Integer, nullable=False),  # 원본의 재료 순서
    CheckConstraint("grams >= 0", name="ck_menu_ingredient_grams"),  # 소금 "약간"은 0g
    Index("ix_menu_ingredient_ingredient", "ingredient"),
)

recipe_step = Table(
    "recipe_step", ref,
    _c("menu_id", String(10), "메뉴ID", ForeignKey("menu.menu_id", ondelete="CASCADE"), primary_key=True),
    _c("step_no", Integer, "순서", primary_key=True),
    _c("description", Text, "설명", nullable=False),
    _c("image_url", String(300), "그림"),
)

price = Table(
    "price", ref,
    _c("ingredient", String(40), "재료", ForeignKey("ingredient.name"), primary_key=True),
    Column("kind", String(10), primary_key=True),
    _c("surveyed_on", Date, "조사일", primary_key=True),
    _c("sale_unit", String(20), "판매단위"),
    _c("unit_g", Float, "단위g"),
    _c("price", Float, "가격", nullable=False),
    _c("price_1w", Float, "1주전"),
    _c("price_1m", Float, "1개월전"),
    _c("price_1y", Float, "1년전"),
    _c("price_normal", Float, "평년"),
    _c("source", String(60), "출처"),
    CheckConstraint("kind in ('example', 'real', 'kamis')", name="ck_price_kind"),
    CheckConstraint("price >= 0", name="ck_price_price"),
)

price_history = Table(
    "price_history", ref,
    Column("id", Integer, primary_key=True, autoincrement=True),
    _c("ingredient", String(40), "재료", ForeignKey("ingredient.name"), nullable=False),
    _c("day", Date, "날짜", nullable=False),
    _c("price", Float, "가격", nullable=False),
    _c("source", String(60), "출처"),
    Index("ix_price_history_ingredient_day", "ingredient", "day"),
)

nutrition = Table(
    "nutrition", ref,
    _c("ingredient", String(40), "재료", ForeignKey("ingredient.name"), primary_key=True),
    Column("kind", String(10), primary_key=True),
    _c("kcal", Float, "열량kcal"),
    _c("carb_g", Float, "탄수화물g"),
    _c("protein_g", Float, "단백질g"),
    _c("fat_g", Float, "지방g"),
    _c("sodium_mg", Float, "나트륨mg"),
    _c("source", String(60), "출처"),
    _c("food_name", String(200), "식품명예"),
    _c("matched_rows", Integer, "맞은줄수"),
    CheckConstraint("kind in ('example', 'real')", name="ck_nutrition_kind"),
)

demo_member = Table(
    "demo_member", ref,
    Column("member_id", String(20), primary_key=True),
    Column("name", String(40), nullable=False),
    Column("intro", String(200), nullable=False),
    Column("demo_point", String(300), nullable=False),
    Column("conditions", Text, nullable=False),  # JSON
    Column("sort_order", Integer, nullable=False),
)

demo_feedback = Table(
    "demo_feedback", ref,
    Column("member_id", String(20), ForeignKey("demo_member.member_id", ondelete="CASCADE"), primary_key=True),
    Column("seq", Integer, primary_key=True),
    Column("menu_id", String(10), ForeignKey("menu.menu_id"), nullable=False),
    Column("label", Integer, nullable=False),
    CheckConstraint("label in (0, 1)", name="ck_demo_feedback_label"),
)

meta = Table(
    "meta", ref,
    Column("key", String(40), primary_key=True),
    Column("value", Text, nullable=False),
)

member = Table(
    "member", user,
    Column("member_id", String(40), primary_key=True),
    Column("name", String(40), nullable=False),
    Column("conditions", Text, nullable=False),  # JSON
    Column("created_at", DateTime, nullable=False),
)

feedback = Table(
    "feedback", user,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("member_id", String(40), ForeignKey("member.member_id", ondelete="CASCADE"), nullable=False),
    Column("menu_id", String(10), nullable=False),
    Column("menu_name", String(100), nullable=False),
    Column("label", Integer, nullable=False),
    Column("source", String(20), nullable=False),
    Column("created_at", DateTime, nullable=False),
    CheckConstraint("label in (0, 1)", name="ck_feedback_label"),
    Index("ix_feedback_member", "member_id", "created_at"),
)

receipt_check = Table(
    "receipt_check", user,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("member_id", String(40), ForeignKey("member.member_id", ondelete="CASCADE"), nullable=False),
    Column("created_at", DateTime, nullable=False),
    Column("expected_sum", Integer),
    Column("actual_sum", Integer),
    Column("gap", Float),
    Column("within_tolerance", Boolean),
    Column("coverage", Float),
    Index("ix_receipt_check_member", "member_id"),
)

# 기준 자료를 다시 만들 때 지우는 순서(외래 키를 가리키는 쪽부터)
REF_ORDER = [ingredient, menu, menu_ingredient, recipe_step, price, price_history, nutrition,
             demo_member, demo_feedback, meta]


# ---------------------------------------------------------------- 연결

_engines: dict[str, Engine] = {}
_lock = threading.Lock()


def database_url() -> str:
    return os.getenv("DATABASE_URL") or DEFAULT_URL


def get_engine(url: str | None = None) -> Engine:
    url = url or database_url()
    if url.startswith("postgres://"):  # 호스팅 업체가 흔히 주는 꼴
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    with _lock:
        if url not in _engines:
            if url.startswith("sqlite"):
                path = url.split("sqlite:///", 1)[-1]
                if path and path != ":memory:":
                    Path(path).parent.mkdir(parents=True, exist_ok=True)
                eng = create_engine(url, connect_args={"check_same_thread": False})

                @event.listens_for(eng, "connect")
                def _sqlite_pragmas(dbapi_conn, _):
                    cur = dbapi_conn.cursor()
                    cur.execute("PRAGMA foreign_keys=ON")   # SQLite는 외래 키 검사를 따로 켜야 한다
                    cur.execute("PRAGMA journal_mode=WAL")  # 웹과 API가 함께 읽고 써도 덜 막히게
                    cur.close()
            else:
                eng = create_engine(url, pool_pre_ping=True)
            _engines[url] = eng
        return _engines[url]


def describe(url: str | None = None) -> str:
    """화면에 보여 줄 데이터베이스 이름. 비밀번호는 지운다."""
    eng = get_engine(url)
    if eng.dialect.name == "sqlite":
        return f"SQLite ({eng.url.database})"
    return f"{eng.dialect.name} ({eng.url.render_as_string(hide_password=True)})"


# ---------------------------------------------------------------- 기준 자료 만들기

# 표 설계나 적재 규칙을 바꾸면 올린다. CSV가 그대로여도 데이터베이스를 다시 만든다.
SCHEMA_VERSION = "1"

SOURCE_FILES = [
    "ingredients.csv", "menus.csv", "menu_ingredients.csv", "menus_recipe.csv", "menu_ingredients_recipe.csv",
    "recipe_steps.csv", "prices.csv", "prices_real.csv", "prices_kamis.csv", "price_history.csv",
    "nutrition.csv", "nutrition_real.csv", "demo_members.json",
]


def source_fingerprint(data_dir: Path = DATA_DIR) -> str:
    h = hashlib.sha256(SCHEMA_VERSION.encode())
    for name in SOURCE_FILES:
        f = data_dir / name
        h.update(name.encode())
        h.update(f.read_bytes() if f.exists() else b"-")
    return h.hexdigest()


def _csv(data_dir: Path, name: str) -> pd.DataFrame | None:
    f = data_dir / name
    return pd.read_csv(f, encoding="utf-8-sig") if f.exists() else None


def _to_db(df: pd.DataFrame, table: Table, extra: dict | None = None) -> list[dict]:
    """한국어 열 이름의 표를 그 테이블의 영어 열 이름으로 바꿔 넣을 줄 목록을 만든다."""
    ko2en = {c.info["ko"]: c.name for c in table.columns if "ko" in c.info}
    cols = [k for k in df.columns if k in ko2en]
    out = df[cols].rename(columns=ko2en)
    for k, v in (extra or {}).items():
        out[k] = v
    for c in table.columns:
        if c.name in out.columns and isinstance(c.type, Date):
            out[c.name] = pd.to_datetime(out[c.name]).dt.date
    out = out.astype(object).where(out.notna(), None)
    return out.to_dict(orient="records")


def build_reference(engine: Engine | None = None, data_dir: Path = DATA_DIR) -> dict[str, int]:
    """data/*.csv 와 data/demo_members.json 으로 기준 자료 표를 새로 만든다. 사용자 자료는 그대로 둔다."""
    eng = engine or get_engine()
    data_dir = Path(data_dir)
    counts: dict[str, int] = {}

    ing = _csv(data_dir, "ingredients.csv").drop_duplicates("재료")
    ing["알레르기"] = ing["알레르기"].fillna("")
    menus = _csv(data_dir, "menus.csv").assign(출처="직접 작성")
    mi = _csv(data_dir, "menu_ingredients.csv")
    rec = _csv(data_dir, "menus_recipe.csv")
    rec_mi = _csv(data_dir, "menu_ingredients_recipe.csv")
    if rec is not None and rec_mi is not None:
        menus = pd.concat([menus, rec], ignore_index=True)
        mi = pd.concat([mi, rec_mi], ignore_index=True)
    menus = menus.dropna(subset=["메뉴ID", "메뉴"]).drop_duplicates("메뉴ID")
    mi = mi.dropna(subset=["메뉴ID", "재료", "1인분g"]).drop_duplicates(["메뉴ID", "재료"])
    mi = mi.assign(seq=range(len(mi)))

    ing = ing.assign(seq=range(len(ing)))
    rows = {ingredient: _to_db(ing, ingredient, {"seq": ing["seq"].to_numpy()}), menu: _to_db(menus, menu),
            menu_ingredient: _to_db(mi, menu_ingredient, {"seq": mi["seq"].to_numpy()})}
    steps = _csv(data_dir, "recipe_steps.csv")
    if steps is not None:
        rows[recipe_step] = _to_db(steps.fillna(""), recipe_step)

    p_rows = []
    for name, kind in (("prices.csv", "example"), ("prices_real.csv", "real"), ("prices_kamis.csv", "kamis")):
        df = _csv(data_dir, name)
        if df is not None and not df.empty:
            df = df.drop_duplicates(["재료", "조사일"], keep="last")
            p_rows += _to_db(df, price, {"kind": kind})
    rows[price] = p_rows
    hist = _csv(data_dir, "price_history.csv")
    if hist is not None:
        rows[price_history] = _to_db(hist, price_history)
    n_rows = []
    for name, kind in (("nutrition.csv", "example"), ("nutrition_real.csv", "real")):
        df = _csv(data_dir, name)
        if df is not None:
            n_rows += _to_db(df.drop_duplicates("재료"), nutrition, {"kind": kind})
    rows[nutrition] = n_rows

    demo = data_dir / "demo_members.json"
    if demo.exists():
        members = json.loads(demo.read_text(encoding="utf-8"))
        rows[demo_member] = [
            {"member_id": m["id"], "name": m["이름"], "intro": m["소개"], "demo_point": m["시연포인트"],
             "conditions": json.dumps(m["조건"], ensure_ascii=False), "sort_order": i}
            for i, m in enumerate(members)
        ]
        rows[demo_feedback] = [
            {"member_id": m["id"], "seq": j, "menu_id": r["menu_id"], "label": int(r["label"])}
            for m in members for j, r in enumerate(m.get("기록", []))
        ]

    rows[meta] = [{"key": "built_at", "value": datetime.now().isoformat(timespec="seconds")},
                  {"key": "fingerprint", "value": source_fingerprint(data_dir)}]

    with eng.begin() as conn:
        ref.drop_all(conn)
        ref.create_all(conn)
        user.create_all(conn)
        for table in REF_ORDER:
            data = rows.get(table) or []
            if data:
                conn.execute(table.insert(), data)
            counts[table.name] = len(data)
    return counts


def _built_fingerprint(eng: Engine) -> str | None:
    if not inspect(eng).has_table("meta"):
        return None
    with eng.connect() as conn:
        return conn.execute(select(meta.c.value).where(meta.c.key == "fingerprint")).scalar()


def ensure_database(engine: Engine | None = None, data_dir: Path = DATA_DIR) -> Engine:
    """기준 자료가 없거나 CSV가 바뀌었으면 다시 만들고, 사용자 자료 표가 없으면 만든다."""
    eng = engine or get_engine()
    with _lock:
        if _built_fingerprint(eng) != source_fingerprint(Path(data_dir)):
            build_reference(eng, data_dir)
        else:
            user.create_all(eng)
    return eng


# ---------------------------------------------------------------- 읽기

def read_table(table: Table, engine: Engine | None = None, where=None, order_by=None) -> pd.DataFrame:
    """테이블을 읽어 한국어 열 이름의 표로 돌려준다. 줄 순서는 기본 키 순서(데이터베이스마다 같게)."""
    eng = engine or get_engine()
    stmt = select(table) if where is None else select(table).where(where)
    stmt = stmt.order_by(*(order_by if order_by is not None else table.primary_key.columns))
    with eng.connect() as conn:
        df = pd.DataFrame(conn.execute(stmt).mappings().all(), columns=[c.name for c in table.columns])
    en2ko = {c.name: c.info["ko"] for c in table.columns if "ko" in c.info}
    return df.rename(columns=en2ko)


def table_counts(engine: Engine | None = None) -> dict[str, int]:
    eng = engine or get_engine()
    out = {}
    with eng.connect() as conn:
        for t in [*REF_ORDER, member, feedback, receipt_check]:
            out[t.name] = conn.execute(select(text("count(*)")).select_from(t)).scalar()
    return out
