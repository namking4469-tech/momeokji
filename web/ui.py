"""모먹지 웹 화면 (Streamlit). web/app.py가 이 파일을 연다.

실행:  streamlit run web/app.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from momeokji import ai, charts, storage  # noqa: E402
from momeokji.data import ALLERGENS, ingredient_names, load_tables, recipe_steps  # noqa: E402
from momeokji.ml import cluster_report, forecast_prices, menus_using, similar_menus, train_preference  # noqa: E402
from momeokji.planner import HEALTH_NOTICE, PlanRequest, allowed_menus, evaluate_plan, make_plan, shopping_list  # noqa: E402
from momeokji.receipt import compare  # noqa: E402

# 공개 서버(Streamlit Community Cloud)는 모든 방문자가 서버 하나를 같이 쓴다.
# 그곳에서는 기록을 파일에 쓰지 않고 브라우저 탭의 세션에만 둔다.
SHARED = os.getenv("MOMEOKJI_SHARED") == "1" or Path("/mount/src").exists()
if SHARED:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import session_store as storage  # noqa: E402,F811
WHERE = "이 브라우저 탭" if SHARED else "이 컴퓨터"

ASSETS = Path(__file__).resolve().parent / "assets"

st.set_page_config(page_title="모먹지", page_icon=str(ASSETS / "icon.png"), layout="wide")
st.markdown(
    """
    <style>
      .stApp { background: #f7f3e8; }
      section[data-testid="stSidebar"] { background: #e6efdc; }
      h1, h2, h3 { color: #2f3d2a; }
      .slot { background: white; border: 2px solid #2f3d2a; border-radius: 14px; padding: 10px 12px; margin-bottom: 8px; }
      .slot .meal { font-size: 0.8rem; color: #6b7a5e; }
      .slot .name { font-size: 1.05rem; font-weight: 700; color: #2f3d2a; }
      .slot .meta { font-size: 0.8rem; color: #555; }
      [data-testid="stMetricValue"] { font-size: clamp(1.3rem, 2.4vw, 2.1rem); }
      [data-testid="stMetricValue"] > div { overflow: visible; text-overflow: clip; }
      .tag { display:inline-block; background:#cfe3bf; border-radius:8px; padding:1px 7px; margin-right:4px; font-size:0.75rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

t = load_tables()
profile = storage.load_profile()
ss = st.session_state


def show(fig):
    st.pyplot(fig, width="stretch")
    plt.close(fig)


def feedback_records() -> list[dict]:
    fb = storage.load_feedback()
    return fb[["메뉴ID", "평가"]].to_dict(orient="records") if not fb.empty else []


# ---------------- 조건 입력 ----------------
with st.sidebar:
    st.image(str(ASSETS / "hello.png"), width=150)
    st.markdown("### 조건")
    budget = st.number_input("예산(원)", min_value=0, max_value=1_000_000, step=1000,
                             value=int(profile.get("budget", 20000)))
    days = st.slider("기간(일)", 1, 7, int(profile.get("days", 3)))
    meals = st.radio("하루 끼니", [1, 2, 3], index=int(profile.get("meals", 2)) - 1, horizontal=True,
                     format_func=lambda n: f"{n}끼")
    people = st.number_input("인원", 1, 6, int(profile.get("people", 1)))
    allergens = st.multiselect("알레르기 (꼭 빼야 하는 것)", ALLERGENS, placeholder="골라 주세요", default=profile.get("allergens", []),
                               help="양념에 든 성분까지 검사해서 무조건 뺍니다.")
    dislikes = st.multiselect("싫어하는 재료", ingredient_names(t, staples=False), placeholder="골라 주세요",
                              default=profile.get("dislikes", []))
    cook_opt = {"제한 없음": None, "15분 안": 15, "20분 안": 20, "30분 안": 30}
    cook = st.selectbox("조리 시간", list(cook_opt), index=0)
    staples = st.checkbox("쌀과 기본 양념은 집에 있음", value=profile.get("staples", True),
                          help="간장, 고추장, 된장, 식용유 같은 것. 끄면 장보기 목록에 들어갑니다.")
    use_pref = st.checkbox("내 기록으로 학습한 선호 반영", value=True,
                           help="좋아요·별로예요 기록이 20건 넘고 기준 정확도보다 나을 때만 씁니다.")
    remember = st.checkbox(f"이 조건을 {WHERE}에 기억", value=bool(profile))
    go = st.button("식단 짜기", type="primary", width="stretch")

req = PlanRequest(
    budget=int(budget), days=int(days), meals_per_day=int(meals), people=int(people),
    allergens=allergens, dislikes=dislikes, max_cook_min=cook_opt[cook], staples_at_home=staples,
    feedback=feedback_records() if use_pref else [],
)

if go:
    if remember:
        storage.save_profile({"budget": budget, "days": days, "meals": meals, "people": people,
                              "allergens": allergens, "dislikes": dislikes, "staples": staples})
    with st.spinner("식단을 짜는 중"):
        ss["result"] = make_plan(req)
        ss["req"] = req

res = ss.get("result")

st.title("모먹지?")
st.caption(f"예산을 넣으면 식단과 장보기 목록, 실제로 낼 금액이 나옵니다. 가격: {t.price_source}, {t.price_date} 기준")

tabs = st.tabs(["식단표", "장보기 목록", "영수증 확인", "사진으로 재료 찾기", "가격·분석", "내 기록", "안내"])

# ---------------- 식단표 ----------------
with tabs[0]:
    if not res:
        st.info("왼쪽에 조건을 넣고 '식단 짜기'를 누르세요.")
    elif not res.get("ok"):
        st.error(res.get("error"))
    else:
        cur_req: PlanRequest = ss["req"]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("장보기 금액", f"{res['total']:,}원",
                  delta=f"{res['budget'] - res['total']:,}원 남음" if not res["over_budget"] else "예산 초과",
                  delta_color="normal" if not res["over_budget"] else "inverse")
        c2.metric("사용량만 더하면", f"{res['usage_total']:,}원")
        c3.metric("남는 재료 값", f"{res['waste_value']:,}원")
        c4.metric("하루 열량(1인)", f"{res['nutrition_avg']['열량kcal']:,.0f}kcal")
        (st.warning if res["over_budget"] else st.success)(res["budget_message"])
        for w in res.get("warnings", []):
            st.warning(w)
        if res.get("preference"):
            st.caption("선호 학습: " + res["preference"]["message"])

        slots = res["slots"]
        cols = st.columns(cur_req.days)
        for s in slots:
            with cols[s["일차"] - 1]:
                if s["끼니"] == slots[0]["끼니"]:
                    st.markdown(f"**{s['일차']}일째**")
                tags = "".join(f"<span class='tag'>{x}</span>" for x in (s["주재료"] or []))
                st.markdown(
                    f"<div class='slot'><div class='meal'>{s['끼니']} · {s['갈래']} · {s['조리분']}분</div>"
                    f"<div class='name'>{s['메뉴']}</div><div class='meta'>{tags}</div></div>",
                    unsafe_allow_html=True,
                )
                b1, b2 = st.columns(2)
                if b1.button("좋아요", key=f"like{s['칸']}", width="stretch"):
                    storage.add_feedback(s["메뉴ID"], s["메뉴"], 1, "웹")
                    st.toast(f"{s['메뉴']}: 좋아요로 기록했습니다.")
                if b2.button("별로예요", key=f"dis{s['칸']}", width="stretch"):
                    storage.add_feedback(s["메뉴ID"], s["메뉴"], 0, "웹")
                    st.toast(f"{s['메뉴']}: 별로예요로 기록했습니다.")

        st.divider()
        left, right = st.columns([1, 1])
        with left:
            st.subheader("메뉴 바꾸기")
            labels = [f"{s['일차']}일째 {s['끼니']} - {s['메뉴']}" for s in slots]
            pick = st.selectbox("바꿀 끼니", range(len(slots)), format_func=lambda i: labels[i])
            allowed = allowed_menus(cur_req)
            alts = similar_menus(res["plan"][pick], allowed=allowed, top=5, exclude=res["plan"])
            if alts.empty:
                st.caption("조건에 맞는 다른 메뉴가 없습니다.")
            else:
                def _delta(m):
                    trial = list(res["plan"])
                    trial[pick] = m
                    return shopping_list(trial, cur_req.people, cur_req.staples_at_home)["total"] - res["total"]

                deltas = {m: _delta(m) for m in alts.index}
                choice = st.radio(
                    "재료가 겹치는 메뉴부터 보여 줍니다", alts.index.tolist(),
                    format_func=lambda m: f"{alts.at[m, '메뉴']}  ({deltas[m]:+,}원, 겹치는 재료: {', '.join(alts.at[m, '겹치는재료']) or '없음'})",
                )
                if st.button("이 메뉴로 바꾸기"):
                    new_plan = list(res["plan"])
                    old = new_plan[pick]
                    new_plan[pick] = choice
                    storage.add_feedback(old, t.menus.at[old, "메뉴"], 0, "웹-바꿈")
                    ss["result"] = evaluate_plan(cur_req, new_plan)
                    st.rerun()
        with right:
            st.subheader("만드는 순서")
            pick2 = st.selectbox("메뉴", range(len(slots)), format_func=lambda i: labels[i], key="recipe_pick")
            if st.button("만드는 순서 보기"):
                mid = res["plan"][pick2]
                rows = t.menu_ing[t.menu_ing["메뉴ID"] == mid]
                ings = [(r["재료"], float(r["1인분g"]) * cur_req.people) for _, r in rows.iterrows()]
                db_steps = recipe_steps(mid)
                if db_steps:
                    # 식품안전나라 레시피에서 온 메뉴는 원래 레시피를 그대로 보여 준다.
                    st.markdown("**재료** " + ", ".join(f"{n} {g:g}g" for n, g in ings))
                    for i, s in enumerate(db_steps, 1):
                        st.markdown(f"{i}. {s['설명']}")
                    tip = str(t.menus.at[mid, "팁"]) if "팁" in t.menus.columns else ""
                    if tip and tip != "nan":
                        st.caption("· " + tip)
                    st.caption("출처: 식품안전나라 조리식품의 레시피 DB (1인분 기준)")
                else:
                    try:
                        with st.spinner("Claude에게 묻는 중"):
                            out = ai.cooking_steps(t.menus.at[mid, "메뉴"], ings, cur_req.people)
                        st.markdown("**재료** " + ", ".join(f"{n} {g:g}g" for n, g in ings))
                        for i, step in enumerate(out["steps"], 1):
                            st.markdown(f"{i}. {step}")
                        for tip in out["tips"]:
                            st.caption("· " + tip)
                    except (ai.AIUnavailable, ai.AIFailed) as e:
                        st.warning(str(e))

        st.divider()
        a, b = st.columns(2)
        with a:
            show(charts.plan_spend(res))
            st.caption("레시피 사용량만 더한 값으로 예산을 맞추면 마트에서 돈이 모자랍니다. 모먹지는 파는 단위로 올림해서 계산합니다.")
        with b:
            show(charts.plan_nutrition(res))
            st.caption(HEALTH_NOTICE)
        if res["leftovers"]:
            st.subheader("남는 재료")
            lo = pd.DataFrame(res["leftovers"]).rename(columns={"남는g": "남는 양(g)", "버릴수있는금액": "금액(원)"})
            st.dataframe(lo, hide_index=True, width="stretch")
            if res["leftover_menus"]:
                st.markdown("다음 장보기 전에 이 메뉴를 하면 남는 재료를 씁니다: " + ", ".join(
                    f"**{m['메뉴']}**({', '.join(m['쓰는재료'])})" for m in res["leftover_menus"]))

# ---------------- 장보기 목록 ----------------
with tabs[1]:
    if not res or not res.get("ok"):
        st.info("식단을 먼저 짜 주세요.")
    else:
        df = pd.DataFrame(res["shopping"])
        buy = df[~df["집에있음"]].copy()
        buy["살 것"] = buy["살개수"].astype(str) + " × " + buy["판매단위"]
        buy["이번 주"] = buy["평년보다쌈"].map({True: "평년보다 쌈", False: ""})
        st.subheader(f"사야 할 것 {len(buy)}가지, {res['total']:,}원")
        st.dataframe(
            buy[["재료", "분류", "살 것", "금액", "필요g", "남는g", "이번 주"]].rename(
                columns={"금액": "금액(원)", "필요g": "쓰는 양(g)", "남는g": "남는 양(g)"}),
            hide_index=True, width="stretch",
        )
        home = df[df["집에있음"]]
        if not home.empty:
            st.caption("집에 있다고 본 기본 재료: " + ", ".join(f"{r['재료']} {r['필요g']:g}g" for _, r in home.iterrows()))
        st.download_button("장보기 목록 내려받기(CSV)", buy.to_csv(index=False, encoding="utf-8-sig"),
                           file_name="모먹지_장보기.csv", mime="text/csv")
        show(charts.plan_items(res))

# ---------------- 영수증 확인 ----------------
with tabs[2]:
    st.subheader("영수증으로 예상 금액 확인")
    st.write("목록대로 장을 보고 영수증 사진을 올리면, Claude가 품목과 금액을 읽고 예상 금액과 견줍니다. "
             "차이가 10% 안이면 성공입니다.")
    if not ai.ai_available():
        st.warning("Claude API 키가 없어 이 기능은 꺼져 있습니다. 프로젝트 폴더의 .env 에 ANTHROPIC_API_KEY 를 넣고 다시 실행하세요.")
    if not res or not res.get("ok"):
        st.info("견줄 장보기 목록이 필요합니다. 식단을 먼저 짜 주세요.")
    else:
        up = st.file_uploader("영수증 사진", type=["jpg", "jpeg", "png", "webp"], key="receipt")
        if up and st.button("영수증 읽기", disabled=not ai.ai_available()):
            try:
                with st.spinner("영수증을 읽는 중"):
                    parsed = ai.read_receipt(up.getvalue())
                if not parsed.get("readable", True):
                    st.warning("영수증을 읽지 못했습니다. " + parsed.get("note", ""))
                else:
                    cmp = compare(parsed, res["shopping"])
                    storage.save_check(cmp)
                    (st.success if cmp["within_tolerance"] else st.warning)(cmp["verdict"])
                    st.dataframe(pd.DataFrame(cmp["table"]), hide_index=True, width="stretch")
                    if cmp["unmatched"]:
                        st.caption("목록에 없는 품목: " + ", ".join(f"{u['영수증품목']} {u['금액']:,}원" for u in cmp["unmatched"]))
                    with st.expander("읽어 낸 영수증"):
                        st.json(parsed)
            except (ai.AIUnavailable, ai.AIFailed) as e:
                st.error(str(e))

# ---------------- 사진으로 재료 찾기 ----------------
with tabs[3]:
    st.subheader("사진으로 남은 재료 찾기")
    st.write("냉장고 안이나 장 본 재료 사진을 올리면, 보이는 재료로 만들 수 있는 메뉴를 찾아 줍니다. "
             "알레르기와 싫어하는 재료 조건은 그대로 지킵니다.")
    up2 = st.file_uploader("재료 사진", type=["jpg", "jpeg", "png", "webp"], key="fridge")
    manual = st.multiselect("또는 직접 고르기", ingredient_names(t, staples=False), placeholder="골라 주세요")
    if st.button("메뉴 찾기"):
        names = list(manual)
        if up2 is not None:
            try:
                with st.spinner("사진을 보는 중"):
                    found = ai.detect_ingredients(up2.getvalue(), ingredient_names(t, staples=False))
                names += [i["name"] for i in found["items"] if i["confidence"] != "낮음"]
                st.write("찾은 재료: " + ", ".join(f"{i['name']}({i['confidence']})" for i in found["items"]))
                if found["others"]:
                    st.caption("재료 표에 없는 것: " + ", ".join(found["others"]))
            except (ai.AIUnavailable, ai.AIFailed) as e:
                st.warning(str(e))
        if names:
            out = menus_using(sorted(set(names)), allowed=allowed_menus(req), top=8)
            if out.empty:
                st.info("이 재료를 쓰는 메뉴가 없습니다.")
            else:
                out = out.assign(활용비율=(out["활용비율"] * 100).round().astype(int).astype(str) + "%")
                st.dataframe(out[["메뉴", "쓰는재료", "활용비율"]], hide_index=True, width="stretch")

# ---------------- 가격·분석 ----------------
with tabs[4]:
    st.subheader("가격")
    st.caption(f"출처: {t.price_source} / 조사일 {t.price_date}. "
               "실제 가격은 aT 월별 소매가격과 한국소비자원 참가격(공공데이터포털)에서 왔고, "
               "조사 자료가 없는 재료만 예시 값을 씁니다.")
    show(charts.price_vs_normal(t))
    picks = st.multiselect("가격 흐름을 볼 재료", ingredient_names(t, staples=False), placeholder="골라 주세요", default=["대파", "계란", "돼지고기"])
    if picks:
        show(charts.price_trend(picks, t))
    fc = forecast_prices(t)
    st.dataframe(fc[~t.ingredients["기본재료"].astype(bool)].sort_values("변화율"), width="stretch")
    st.subheader("메뉴")
    c1, c2 = st.columns(2)
    with c1:
        show(charts.menu_cost(t))
    with c2:
        show(charts.correlation(t))
    show(charts.cost_protein_scatter(t))
    rep = cluster_report()
    st.markdown(f"**KMeans 메뉴 묶음** (k={rep['k']}, 실루엣 점수 {rep['silhouette']}). 같은 묶음이 연달아 나오지 않게 식단을 짭니다.")
    st.dataframe(pd.DataFrame({"묶음": list(rep["groups"]), "메뉴": [", ".join(v) for v in rep["groups"].values()]}),
                 hide_index=True, width="stretch")

# ---------------- 내 기록 ----------------
with tabs[5]:
    st.subheader("내 기록과 선호 학습")
    fb = storage.load_feedback()
    st.write(f"기록 {len(fb)}건. 식단표에서 '좋아요'는 1, '별로예요'와 메뉴를 바꾼 것은 0으로 남습니다. "
             "화면에 뜨지 않은 메뉴는 기록하지 않습니다.")
    if not fb.empty:
        st.dataframe(fb.tail(30), hide_index=True, width="stretch")
    demo = st.checkbox("가상 예시 기록(42건)으로 시험해 보기", help="data/feedback_example.csv. 실제 사람의 기록이 아닙니다.")
    if st.button("선호 모델 학습"):
        data = pd.read_csv(ROOT / "data" / "feedback_example.csv", encoding="utf-8-sig") if demo else fb
        r = train_preference(data)
        (st.success if r.trained and r.beats_baseline else st.info)(r.message)
        if r.trained:
            c1, c2 = st.columns(2)
            c1.metric("정확도", f"{r.accuracy:.0%}")
            c2.metric("기준 정확도(늘 많은 쪽)", f"{r.baseline:.0%}")
            show(charts.preference_importance(r.importances))
    checks = storage.load_checks()
    if checks:
        st.subheader("영수증 확인 기록")
        st.dataframe(pd.DataFrame(checks), hide_index=True, width="stretch")
    if st.button("내 기록 모두 지우기"):
        storage.delete_all()
        st.success(f"{WHERE}에 저장한 조건, 기록, 영수증 확인 결과를 지웠습니다.")

# ---------------- 안내 ----------------
with tabs[6]:
    st.subheader("알레르기와 건강")
    st.write("알레르기는 점수로 다루지 않고 후보에서 무조건 뺍니다. 간장, 고추장, 된장, 굴소스, 마요네즈 같은 양념의 성분도 검사합니다. "
             "다만 가공식품의 성분은 제품마다 다르니 사기 전에 포장지 표시를 확인하세요.")
    st.write(HEALTH_NOTICE)
    st.subheader("개인정보")
    if SHARED:
        st.write("회원 가입이 없습니다. 이 공개 주소에서는 조건과 기록을 서버에 저장하지 않고 지금 열린 브라우저 탭 안에만 둡니다. "
                 "탭을 닫거나 새로고침하면 사라지고, 다른 방문자에게 보이지 않습니다. "
                 "영수증과 재료 사진은 읽을 때만 Claude API로 보내고 저장하지 않습니다.")
    else:
        st.write("회원 가입이 없습니다. 조건과 기록은 이 컴퓨터의 user_data 폴더에만 저장되고, '내 기록 모두 지우기'로 지울 수 있습니다. "
                 "영수증과 재료 사진은 읽을 때만 Claude API로 보내고 저장하지 않습니다.")
    st.subheader("데이터")
    st.write("메뉴 56개와 재료 63개의 1인분 사용량은 팀이 손으로 정리했습니다. "
             "가격은 aT 월별 소매가격(2026년)과 한국소비자원 참가격, 영양은 식약처 전국통합식품영양성분정보에서 "
             "받은 실제 조사 값입니다(공공데이터포털). 닭고기, 숙주, 순두부, 떡, 우동면, 굴소스, 토마토소스처럼 "
             "조사 자료가 없는 재료는 예시 값을 씁니다.")
