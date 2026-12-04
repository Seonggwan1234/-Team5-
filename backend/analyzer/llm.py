"""Claude handles the two things regex cannot: reading an image and judging meaning.

Two call shapes, one request each:

- text  : masked text in, four yes/no judgements out. Extraction already
          happened in extract.py, so `extracted` is ignored on this path.
- image : the image itself in, plus whatever identifiers Claude can read off
          it. There is no separate OCR service; Claude does both.

What Claude never does: pick `risk_level`, or write the advice. contract.py
scores the answers and contract.ACTION_TEXT supplies the wording, so the same
input always produces the same sentence and no part of the original message can
leak into what the family sees.

Two API facts that shape this file (Claude Opus 5 on the first-party API):
- `temperature` and `top_p` were removed and return a 400. A JSON schema plus
  effort="low" is what holds the output steady instead.
- One call only, no retry. The whole analyze() budget is 8 seconds, so a second
  attempt after a 7-second timeout would blow it.

The endpoint is configurable. We call through a gateway (Anthropic-compatible),
so `LLM_BASE_URL` points the SDK at it and `LLM_MODEL` names whichever model it
exposes. A gateway may not forward the newest request fields, so each optional
one has an env switch that omits it - see `_request_kwargs`. Run
`python tools/probe_llm.py` once to find out which ones your gateway accepts.
"""
from __future__ import annotations

import base64
import json
import os
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from .contract import MAX_IMAGE_BYTES, MAX_LLM_TEXT_LENGTH, AnalysisError

DEFAULT_MODEL = "claude-opus-5"
DEFAULT_TIMEOUT_SEC = 7.0

# Each signal key maps 1:1 onto a contract reason type. Claude only ever
# returns these four; the other reason types are decided by code.
QUESTIONS: Dict[str, str] = {
    "family_impersonation": "FAMILY_IMPERSONATION",
    "institution_impersonation": "INSTITUTION_IMPERSONATION",
    "money_request": "MONEY_REQUEST",
    "personal_info_request": "PERSONAL_INFO_REQUEST",
}

_FINDING = {
    "type": "object",
    "properties": {
        "present": {"type": "boolean"},
        "evidence": {"type": "string"},
    },
    "required": ["present", "evidence"],
    "additionalProperties": False,
}

_STRINGS = {"type": "array", "items": {"type": "string"}}

OUTPUT_SCHEMA = {
    "type": "json_schema",
    "schema": {
        "type": "object",
        "properties": {
            # Filled from an image. On the text path extract.py already has
            # these and Claude's copy is ignored.
            "extracted": {
                "type": "object",
                "properties": {
                    "phones": _STRINGS,
                    "accounts": _STRINGS,
                    "urls": _STRINGS,
                    "institutions": _STRINGS,
                },
                "required": ["phones", "accounts", "urls", "institutions"],
                "additionalProperties": False,
            },
            "signals": {
                "type": "object",
                "properties": {key: _FINDING for key in QUESTIONS},
                "required": list(QUESTIONS),
                "additionalProperties": False,
            },
        },
        "required": ["extracted", "signals"],
        "additionalProperties": False,
    },
}

SYSTEM_PROMPT = """당신은 어르신에게 온 문자를 살펴봅니다. 할 일은 두 가지입니다.

## 1. extracted — 보이는 것을 그대로 적기

이미지가 있으면 그 안의 전화번호, 계좌번호, 인터넷 주소, 기관 이름을
**보이는 글자 그대로** 적습니다.

- 한 자리도 추측하지 않습니다. 흐려서 못 읽는 자리가 있으면 그 항목을 아예 넣지 않습니다.
- 글자가 아닌 것을 번호로 만들지 않습니다.
- 이미지가 없으면 네 배열 모두 빈 배열로 둡니다.

## 2. signals — 네 가지만 판단하기

글에 개인정보가 가려진 자리 표시가 있을 수 있습니다. [전화] [계좌] [이름]
[링크] [주민번호]가 그것입니다. 가려졌다는 사실 자체는 위험 신호가 아닙니다.

1. family_impersonation — 가족(자녀·부모·형제·배우자)인 척합니다.
   번호가 바뀌었다, 폰이 고장났다, 친구 폰이다 같은 말이 함께 나오면 더 그렇습니다.
   가족이 평범한 안부를 전하는 문자는 해당하지 않습니다.
2. institution_impersonation — 은행·공공기관·택배사인 척합니다.
   기관 이름을 내세우며 확인·조회·처리를 요구합니다.
   실제 기관이 보내는 평범한 안내문은 해당하지 않습니다.
3. money_request — 돈을 보내라고 합니다. 송금, 입금, 대신 결제, 상품권 구매가 포함됩니다.
4. personal_info_request — 개인정보나 앱 설치를 요구합니다.
   신분증 사진, 비밀번호, 인증번호, 계좌번호, 주민번호, 원격 앱 설치가 포함됩니다.

evidence 작성 규칙:
- 해당하면 어르신이 바로 알아들을 수 있는 쉬운 말로 한 문장을 씁니다.
- 해당하지 않으면 빈 문자열로 둡니다.
- "사기입니다"라고 단정하지 않고 "~라고 해요", "~를 요구해요"처럼 사실만 씁니다.
- 원문을 그대로 베끼지 않고, 무엇이 왜 이상한지를 씁니다.
- 전화번호나 계좌번호를 evidence에 쓰지 않습니다. 가려진 자리 표시도 쓰지 않습니다.

확실하지 않으면 present를 false로 둡니다. 평범한 문자를 위험하다고 하면
어르신이 알림을 믿지 않게 됩니다."""

IMAGE_ONLY_TEXT = "이 이미지를 살펴보세요."

# Magic bytes -> media type. Claude accepts JPEG, PNG, GIF and WebP.
_MAGIC: Tuple[Tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)


def media_type_of(image: bytes) -> str:
    """Claude needs the real media type; a wrong one is rejected."""
    for magic, media_type in _MAGIC:
        if image.startswith(magic):
            return media_type
    if image[:4] == b"RIFF" and image[8:12] == b"WEBP":
        return "image/webp"
    raise AnalysisError("지원하지 않는 이미지 형식입니다 (JPEG·PNG·GIF·WebP만 가능)")


@lru_cache(maxsize=4)
def _build_client(key: str, base_url: str, bearer: bool):
    """One client per configuration, kept for the life of the process.

    Building a client per call means a new TLS handshake every time, which
    measured ~3 seconds on the first request - enough to blow the 8s budget.
    Cached on the config values so an .env change still takes effect.
    """
    try:
        import anthropic
    except ImportError as exc:  # pragma: no cover - dependency is pinned
        raise AnalysisError("anthropic 패키지가 설치되지 않았습니다") from exc

    kwargs = {"auth_token": key} if bearer else {"api_key": key}
    if base_url:
        kwargs["base_url"] = base_url
    return anthropic.Anthropic(**kwargs)


def _client():
    """The configured client. Raises if no key is set."""
    key = os.getenv("ANTHROPIC_API_KEY") or os.getenv("LLM_API_KEY")
    if not key:
        raise AnalysisError("ANTHROPIC_API_KEY가 설정되지 않았습니다 (backend/.env)")

    # A gateway endpoint. Without it the SDK talks to the first-party API.
    # The SDK appends /v1/messages to whatever is given here, which is the path
    # the gateway answers on.
    base_url = (os.getenv("LLM_BASE_URL") or os.getenv("ANTHROPIC_BASE_URL") or "").strip()
    # The SDK sends the key as x-api-key. A gateway may want a bearer token
    # instead; auth_token makes the SDK send Authorization: Bearer <key>.
    bearer = _on("LLM_AUTH_BEARER", "0") == "1"
    return _build_client(key, base_url.rstrip("/"), bearer)


def warmup() -> None:
    """Build the client ahead of the first request, ignoring any failure.

    Call this at server startup. It pays the import and client-construction
    cost up front so the first real analyze() is not the one that waits.
    """
    try:
        _client()
    except AnalysisError:
        pass


def _content(masked: Optional[str], image: Optional[bytes]):
    """Image first, then text - the order the vision docs recommend."""
    blocks = []
    if image is not None:
        if len(image) > MAX_IMAGE_BYTES:
            raise AnalysisError(f"이미지가 {MAX_IMAGE_BYTES} 바이트를 넘습니다")
        blocks.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": media_type_of(image),
                    "data": base64.standard_b64encode(image).decode(),
                },
            }
        )
    text = (masked or "").strip()[:MAX_LLM_TEXT_LENGTH]
    blocks.append({"type": "text", "text": text or IMAGE_ONLY_TEXT})
    return blocks


def _strings(value) -> List[str]:
    """Keep only non-empty strings; the schema allows an empty array."""
    if not isinstance(value, list):
        return []
    return [v.strip() for v in value if isinstance(v, str) and v.strip()]


def _on(name: str, default: str) -> str:
    """An env switch. An empty value means "omit this field entirely"."""
    return os.getenv(name, default).strip()


# Appended to the prompt when the gateway will not take a JSON schema, so the
# model still knows the exact shape to answer in.
JSON_ONLY_SUFFIX = """

답은 아래 형태의 JSON 하나만 씁니다. 설명, 머리말, 코드 블록 표시를 붙이지 않습니다.

{"extracted": {"phones": [], "accounts": [], "urls": [], "institutions": []},
 "signals": {"family_impersonation": {"present": false, "evidence": ""},
             "institution_impersonation": {"present": false, "evidence": ""},
             "money_request": {"present": false, "evidence": ""},
             "personal_info_request": {"present": false, "evidence": ""}}}"""


def _request_kwargs(masked: Optional[str], image: Optional[bytes]) -> Dict[str, object]:
    """Build the request, omitting any field the gateway cannot take.

    The newest request fields (`output_config`, `thinking`) may not survive a
    proxy, and an older model behind one may want `temperature` instead. Each
    is switchable from .env so a rejected field costs an env edit, not a code
    change. `tools/probe_llm.py` reports which ones work.
    """
    structured = _on("LLM_STRUCTURED", "1") == "1"
    system = SYSTEM_PROMPT if structured else SYSTEM_PROMPT + JSON_ONLY_SUFFIX

    kwargs: Dict[str, object] = {
        "model": _on("LLM_MODEL", DEFAULT_MODEL) or DEFAULT_MODEL,
        "max_tokens": int(_on("LLM_MAX_TOKENS", "1024") or 1024),
        "system": system,
        "messages": [{"role": "user", "content": _content(masked, image)}],
    }

    output_config: Dict[str, object] = {}
    if structured:
        output_config["format"] = OUTPUT_SCHEMA
    # effort="low" keeps us inside the 8s budget. Not every model takes it -
    # Haiku 4.5 rejects it - so it is switchable.
    effort = _on("LLM_EFFORT", "low")
    if effort:
        output_config["effort"] = effort
    if output_config:
        kwargs["output_config"] = output_config

    # Thinking is off because these are shallow judgement calls, not reasoning.
    thinking = _on("LLM_THINKING", "disabled")
    if thinking:
        kwargs["thinking"] = {"type": thinking}

    # Removed on Claude Opus 5 (400), but allowed on older models behind a
    # gateway. Empty by default, so nothing is sent.
    temperature = _on("LLM_TEMPERATURE", "")
    if temperature:
        kwargs["temperature"] = float(temperature)

    return kwargs


def _json_body(text: str) -> Dict[str, object]:
    """Parse the answer, tolerating a code fence when no schema was enforced."""
    body = text.strip()
    if body.startswith("```"):
        body = body.split("```")[1] if "```" in body[3:] else body[3:]
        if body.lower().startswith("json"):
            body = body[4:]
        body = body.strip()
    if not body.startswith("{"):
        start, end = body.find("{"), body.rfind("}")
        if start >= 0 and end > start:
            body = body[start : end + 1]
    return json.loads(body)


def ask(
    masked: Optional[str] = None,
    image: Optional[bytes] = None,
    client=None,
) -> Tuple[Dict[str, List[str]], List[Dict[str, str]]]:
    """One request. Returns (extracted, reasons).

    `extracted` is only useful on the image path - on the text path extract.py
    already found everything and Claude's copy is ignored by the caller.

    `client` is injectable so the tests never reach the network.
    """
    if not (masked and masked.strip()) and image is None:
        return {"phones": [], "accounts": [], "urls": [], "institutions": []}, []

    client = client or _client()
    timeout = float(_on("LLM_TIMEOUT_SEC", str(DEFAULT_TIMEOUT_SEC)) or DEFAULT_TIMEOUT_SEC)
    request = _request_kwargs(masked, image)

    try:
        # max_retries=0 on purpose: a retry after a 7s timeout would break the
        # 8s budget. One attempt, then fail and let B fall back to its cache.
        response = client.with_options(timeout=timeout, max_retries=0).messages.create(
            **request
        )
    except AnalysisError:
        raise
    except Exception as exc:
        raise AnalysisError(f"모델 호출이 실패했습니다: {exc}") from exc

    # A policy decline is not a LOW result. Surface it instead of guessing.
    if getattr(response, "stop_reason", None) == "refusal":
        raise AnalysisError("모델이 이 입력에 답하지 않았습니다")

    body = next((b.text for b in response.content if b.type == "text"), "")
    if not body:
        raise AnalysisError("모델이 빈 응답을 보냈습니다")
    try:
        payload = _json_body(body)
    except (json.JSONDecodeError, IndexError) as exc:
        # The schema makes this near-impossible, and there is no budget for a
        # second call, so fail loudly rather than retry.
        raise AnalysisError(f"모델 응답을 읽지 못했습니다: {exc}") from exc

    raw_extracted = payload.get("extracted") or {}
    extracted = {
        field: _strings(raw_extracted.get(field))
        for field in ("phones", "accounts", "urls", "institutions")
    }

    signals = payload.get("signals") or {}
    reasons: List[Dict[str, str]] = []
    for key, reason_type in QUESTIONS.items():
        answer = signals.get(key) or {}
        if not answer.get("present"):
            continue
        evidence = str(answer.get("evidence") or "").strip()
        if not evidence:
            # The contract needs a non-empty evidence line for every reason.
            continue
        reasons.append({"type": reason_type, "evidence": evidence})
    return extracted, reasons


def judge(masked: str, client=None) -> List[Dict[str, str]]:
    """Text path: reasons only."""
    return ask(masked=masked, client=client)[1]
