"""시연용 회원 여섯 명을 만든다 -> data/demo_members.json

모두 지어낸 사람이다. 한 사람이 한 가지 기능을 보여 주도록 조건을 다르게 잡았다.
기록(좋아요·별로예요)은 정해 둔 취향 규칙으로 메뉴를 골라 만들고, 같은 결과가 나오도록 난수 씨앗을 고정한다.

    python scripts/build_demo_members.py          # 만들고 회원마다 식단이 짜이는지 확인
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from momeokji.data import load_tables  # noqa: E402
from momeokji.ml import train_preference  # noqa: E402
from momeokji.planner import PlanRequest, make_plan  # noqa: E402

OUT = ROOT / "data" / "demo_members.json"


def cond(budget, days, meals, people=1, allergens=(), dislikes=(), max_cook=None, staples=True, pref=True):
    return {"budget": budget, "days": days, "meals_per_day": meals, "people": people,
            "allergens": list(allergens), "dislikes": list(dislikes), "max_cook_min": max_cook,
            "staples_at_home": staples, "use_preference": pref}


MEMBERS = [
    {"id": "demo-jihun", "이름": "지훈",
     "소개": "자취하는 대학생. 사흘 동안 두 끼씩 2만 원 안에서 해 먹으려 한다.",
     "시연포인트": "기본 흐름. 식단을 짜고, 장보기 목록을 보고, 영수증 사진으로 예상 금액과 견준다. 기록이 6건뿐이라 선호 학습은 아직 시작하지 않는다.",
     "조건": cond(20000, 3, 2)},
    {"id": "demo-sua", "이름": "수아",
     "소개": "회사에 막 들어간 직장인. 퇴근하고 저녁 한 끼만 20분 안에 만든다. 오이와 가지를 싫어한다.",
     "시연포인트": "조리 시간과 싫어하는 재료. 20분 넘는 메뉴, 오이나 가지가 든 메뉴가 식단에 나오지 않는다.",
     "조건": cond(15000, 5, 1, dislikes=["오이", "가지"], max_cook=20)},
    {"id": "demo-minjae", "이름": "민재",
     "소개": "대두와 밀 알레르기가 있는 대학원생.",
     "시연포인트": "알레르기 검사는 양념까지 본다. 간장, 된장, 고추장, 굴소스에도 대두와 밀이 들어 있어 고를 수 있는 메뉴가 363개에서 93개로 줄어든다.",
     "조건": cond(25000, 3, 2, allergens=["대두", "밀"])},
    {"id": "demo-seoyeon", "이름": "서연·도윤",
     "소개": "막 살림을 합친 두 사람. 집에 양념이 하나도 없다.",
     "시연포인트": "인원과 양념. 2인분으로 장을 보고, '양념은 집에 있음'을 끈 상태라 간장, 소금, 식용유 값까지 장보기 목록에 들어간다.",
     "조건": cond(45000, 3, 2, people=2, staples=False)},
    {"id": "demo-harin", "이름": "하린",
     "소개": "국물 있는 순한 음식을 좋아하고 매운 것과 튀긴 것은 피한다. 좋아요와 별로예요를 꾸준히 눌러 왔다.",
     "시연포인트": "선호 학습. 기록 36건으로 분류 모델을 학습하고, 늘 많은 쪽으로 답하는 기준보다 나은지 확인한 뒤에만 추천에 쓴다. 내 기록 탭에서 정확도를 볼 수 있다.",
     "조건": cond(25000, 4, 2)},
    {"id": "demo-junho", "이름": "준호",
     "소개": "이번 주 식비가 만 원밖에 남지 않은 취업 준비생.",
     "시연포인트": "예산이 모자랄 때. 만 원으로는 여섯 끼를 채울 수 없어 가장 싼 식단과 함께 얼마가 넘는지 알려 준다.",
     "조건": cond(10000, 3, 2)},
]


def harin_records(menus: pd.DataFrame, rng: random.Random) -> list[dict]:
    """국물 있고 맵지 않으면 좋아요, 맵거나 튀기면 별로예요.
    사람이 늘 규칙대로 누르지는 않으니, 규칙 밖의 메뉴에도 몇 건 좋아요·별로예요를 섞는다."""
    like = menus[(menus["국물"] == 1) & (menus["매운정도"] == 0) & (menus["조리법"] != "튀기기")].index.tolist()
    dislike = menus[(menus["매운정도"] >= 2) | (menus["조리법"] == "튀기기")].index.tolist()
    other = [m for m in menus.index if m not in like and m not in dislike]
    odd = rng.sample(other, 6)
    picked = ([(m, 1) for m in rng.sample(like, 15)] + [(m, 0) for m in rng.sample(dislike, 15)]
              + [(m, 1) for m in odd[:3]] + [(m, 0) for m in odd[3:]])
    rng.shuffle(picked)
    return [{"menu_id": m, "label": lab} for m, lab in picked]


def few_records(menus: pd.DataFrame, rng: random.Random) -> list[dict]:
    ids = rng.sample(menus.index.tolist(), 6)
    return [{"menu_id": m, "label": int(i % 3 != 2)} for i, m in enumerate(ids)]


def to_request(c: dict, records: list[dict], seed: int = 7) -> PlanRequest:
    return PlanRequest(
        budget=c["budget"], days=c["days"], meals_per_day=c["meals_per_day"], people=c["people"],
        allergens=c["allergens"], dislikes=c["dislikes"], max_cook_min=c["max_cook_min"],
        staples_at_home=c["staples_at_home"], seed=seed,
        feedback=[{"메뉴ID": r["menu_id"], "평가": r["label"]} for r in records] if c["use_preference"] else [],
    )


def main() -> None:
    t = load_tables()
    menus = t.menus
    rng = random.Random(20261207)
    out = []
    for m in MEMBERS:
        m = dict(m)
        m["가상"] = True
        if m["id"] == "demo-harin":
            m["기록"] = harin_records(menus, rng)
        elif m["id"] == "demo-jihun":
            m["기록"] = few_records(menus, rng)
        else:
            m["기록"] = []
        for r in m["기록"]:
            r["menu"] = menus.at[r["menu_id"], "메뉴"]
        out.append(m)

    # 회원마다 식단이 실제로 짜이는지, 보여 주려는 것이 화면에 나오는지 확인한다.
    for m in out:
        res = make_plan(to_request(m["조건"], m["기록"]), t)
        assert res.get("ok"), (m["이름"], res.get("error"))
        line = f"{m['이름']:<6} 합계 {res['total']:>6,}원 / 예산 {m['조건']['budget']:,}원"
        if res.get("over_budget"):
            line += "  (예산 넘음)"
        pref = res.get("preference")
        if pref:
            line += f"  선호: {pref.get('message', '')}"
        print(line)

    fb = pd.DataFrame([{"메뉴ID": r["menu_id"], "평가": r["label"]} for r in out[4]["기록"]])
    res = train_preference(fb)
    assert res.beats_baseline, res.message

    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{OUT.relative_to(ROOT)}: {len(out)}명, 기록 {sum(len(m['기록']) for m in out)}건")


if __name__ == "__main__":
    main()
