"""웹 화면(web/ui.py)을 Streamlit AppTest로 눌러 본다."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

UI = str(Path(__file__).resolve().parent.parent / "web" / "ui.py")


def _button(at, label=None, key=None):
    return next(b for b in at.button if (key and b.key == key) or (label and b.label == label))


def test_recipe_button_keeps_member_and_reset_works():
    """'만드는 순서 보기'를 누른 뒤에도 회원이 그대로이고, 시연 되돌리기가 오류 없이 돈다."""
    at = AppTest.from_file(UI, default_timeout=180)
    at.run()
    _button(at, key="demo_demo-jihun").click()
    at.run()
    _button(at, "식단 짜기").click()
    at.run()
    _button(at, "만드는 순서 보기").click()
    at.run()
    assert not at.exception
    assert any(s.value == "지훈 님의 기록과 선호 학습" for s in at.subheader)
    assert any("기록 6건" in m.value for m in at.markdown)
    _button(at, "시연을 처음 상태로 되돌리기").click()
    at.run()
    assert not at.exception
