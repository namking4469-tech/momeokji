"""Claude API (Vision 포함)를 쓰는 곳.

AI에게 맡기는 일은 셋이다.
1. 영수증 사진 읽기(Vision)    품목과 금액을 뽑아 예상 장보기 금액과 견준다.
2. 재료 사진 읽기(Vision)      냉장고나 장바구니 사진에서 재료를 찾아 그 재료로 만들 메뉴를 고른다.
3. 조리 순서 쓰기(텍스트)      식단표의 메뉴를 정해진 재료와 양으로 만드는 순서를 쓴다.

가격은 AI에게 묻지 않는다. 금액은 늘 가격표(KAMIS 형식)에서 계산한다. 범용 챗봇이 이번 주 대파 값을
모르고 금액을 지어내는 문제를 피하려는 것이다.

인증: ANTHROPIC_API_KEY 환경 변수(.env 파일 가능) 또는 `ant auth login` 으로 만든 프로필.
"""
from __future__ import annotations

import base64
import io
import json
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

MODEL = os.getenv("MOMEOKJI_MODEL", "claude-opus-5-5")
MAX_EDGE = 1568  # 긴 변을 이 크기로 줄여 보내면 토큰을 아끼고 인식률은 거의 같다.


class AIUnavailable(RuntimeError):
    """키가 없거나 API를 부를 수 없을 때."""


class AIFailed(RuntimeError):
    """API는 불렀지만 쓸 만한 답을 못 받았을 때."""


class BadImage(AIFailed):
    """올린 파일을 사진으로 열 수 없을 때. API는 부르지 않는다."""


def ai_available() -> bool:
    if os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"):
        return True
    profile_dir = Path.home() / ".config" / "anthropic"
    return profile_dir.exists() and any(profile_dir.iterdir())


def _client():
    if not ai_available():
        raise AIUnavailable("Claude API 키가 없습니다. .env 파일에 ANTHROPIC_API_KEY 를 넣거나 `ant auth login` 을 하세요.")
    import anthropic

    return anthropic.Anthropic()


def _prepare_image(data: bytes) -> tuple[str, str]:
    """사진을 JPEG로 바꾸고 너무 크면 줄인다. (base64 문자열, media_type)"""
    from PIL import Image, ImageOps

    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception as e:  # 사진이 아닌 파일
        raise BadImage("사진을 열 수 없습니다. jpg, png, webp 사진 파일인지 확인하세요.") from e
    w, h = img.size
    scale = MAX_EDGE / max(w, h)
    if scale < 1:
        img = img.resize((int(w * scale), int(h * scale)))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return base64.standard_b64encode(buf.getvalue()).decode("utf-8"), "image/jpeg"


def _ask_json(content: list[dict], schema: dict, system: str, effort: str = "medium",
              max_tokens: int = 8000) -> dict:
    import anthropic

    client = _client()
    try:
        resp = client.beta.messages.create(
            model=MODEL,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": content}],
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
            # 안전 분류기가 거절하면 서버가 알아서 다른 모델로 한 번 더 시도한다.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError as e:
        raise AIUnavailable("API 키가 맞지 않습니다. .env 의 ANTHROPIC_API_KEY 를 확인하세요.") from e
    except anthropic.RateLimitError as e:
        raise AIFailed("요청이 많아 잠시 막혔습니다. 조금 뒤에 다시 해 주세요.") from e
    except anthropic.APIStatusError as e:
        raise AIFailed(f"Claude API 오류({e.status_code}): {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise AIFailed("인터넷 연결을 확인해 주세요.") from e

    if resp.stop_reason == "refusal":
        raise AIFailed("이 사진은 처리할 수 없다는 답을 받았습니다. 다른 사진으로 해 주세요.")
    if resp.stop_reason == "max_tokens":
        raise AIFailed("답이 너무 길어 중간에 끊겼습니다. 사진을 잘라서 다시 해 주세요.")
    text = next((b.text for b in resp.content if b.type == "text"), None)
    if not text:
        raise AIFailed("빈 답을 받았습니다.")
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise AIFailed("답을 해석하지 못했습니다.") from e


RECEIPT_SCHEMA = {
    "type": "object",
    "properties": {
        "readable": {"type": "boolean"},
        "store": {"type": "string"},
        "date": {"type": "string"},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "quantity": {"type": "number"},
                    "price": {"type": "integer"},
                },
                "required": ["name", "quantity", "price"],
                "additionalProperties": False,
            },
        },
        "total": {"type": "integer"},
        "note": {"type": "string"},
    },
    "required": ["readable", "store", "date", "items", "total", "note"],
    "additionalProperties": False,
}

RECEIPT_SYSTEM = (
    "너는 한국 마트·편의점 영수증을 읽어 표로 옮기는 도우미다. 사진에 보이는 글자만 옮긴다. "
    "보이지 않거나 흐린 값은 지어내지 말고 note에 적는다. price는 그 줄의 최종 결제 금액(할인 반영, 원 단위 정수)이다. "
    "봉투값, 포인트, 부가세 줄은 items에 넣지 않는다. total은 영수증에 찍힌 합계다. "
    "영수증이 아니거나 읽을 수 없으면 readable을 false로 하고 items는 비운다."
)


def read_receipt(image: bytes) -> dict:
    data, media = _prepare_image(image)
    content = [
        {"type": "image", "source": {"type": "base64", "media_type": media, "data": data}},
        {"type": "text", "text": "이 영수증의 품목, 수량, 금액, 합계를 옮겨 줘."},
    ]
    return _ask_json(content, RECEIPT_SCHEMA, RECEIPT_SYSTEM)


def _ingredient_schema(vocab: list[str]) -> dict:
    return {
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "enum": vocab},
                        "confidence": {"type": "string", "enum": ["높음", "보통", "낮음"]},
                    },
                    "required": ["name", "confidence"],
                    "additionalProperties": False,
                },
            },
            "others": {"type": "array", "items": {"type": "string"}},
            "note": {"type": "string"},
        },
        "required": ["items", "others", "note"],
        "additionalProperties": False,
    }


def detect_ingredients(image: bytes, vocab: list[str]) -> dict:
    """사진 속 식재료를 재료 표의 이름으로 골라낸다. 표에 없는 것은 others 로 받는다."""
    data, media = _prepare_image(image)
    system = (
        "너는 사진 속 식재료를 알아보는 도우미다. 보이는 재료를 주어진 재료 이름 목록에서 골라 items에 넣는다. "
        "목록에 없는 재료는 한국어 이름으로 others에 넣는다. 확실하지 않으면 confidence를 낮음으로 한다. "
        "포장 글자로 알 수 있으면 그것을 따른다. 보이지 않는 재료를 짐작해서 넣지 않는다."
    )
    content = [
        {"type": "image", "source": {"type": "base64", "media_type": media, "data": data}},
        {"type": "text", "text": "이 사진에 있는 식재료를 골라 줘. 재료 이름 목록: " + ", ".join(vocab)},
    ]
    return _ask_json(content, _ingredient_schema(vocab), system, effort="low")


RECIPE_SCHEMA = {
    "type": "object",
    "properties": {
        "steps": {"type": "array", "items": {"type": "string"}},
        "tips": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["steps", "tips"],
    "additionalProperties": False,
}


def cooking_steps(menu: str, ingredients: list[tuple[str, float]], people: int) -> dict:
    """정해진 재료와 양으로 만드는 순서. 재료를 더하거나 바꾸지 않게 한다(알레르기 때문)."""
    lines = "\n".join(f"- {name} {g:g}g" for name, g in ingredients)
    system = (
        "너는 자취생에게 집밥 만드는 순서를 알려 주는 도우미다. 주어진 재료만 쓴다. 물은 써도 된다. "
        "다른 재료를 더하거나 바꾸라고 하지 않는다(사용자가 알레르기 때문에 고른 재료일 수 있다). "
        "단계는 5~8개, 한 단계는 한두 문장으로 쓴다. 불 세기와 시간을 적는다. "
        "건강이나 질환에 관한 조언은 하지 않는다. tips에는 남은 재료 보관법이나 실수하기 쉬운 점을 1~3개 쓴다."
    )
    content = [{"type": "text", "text": f"{menu} {people}인분\n재료:\n{lines}"}]
    return _ask_json(content, RECIPE_SCHEMA, system, effort="low", max_tokens=4000)
