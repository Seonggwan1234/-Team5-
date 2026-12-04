"""Asks Claude the four judgement calls the regex checks cannot make.

Only masked text reaches this module. Everything code can decide - fraud
lists, official numbers, blocked domains - is already decided in verify.py and
is not asked of the model.

The model answers four yes/no questions, nothing more. It never picks
risk_level and never writes the advice: contract.py scores the answers and
contract.ACTION_TEXT supplies the wording. That keeps one input giving one
output, and keeps the alert's phrasing out of a generated string.

Note on determinism: `temperature` was removed on Claude Opus 5 and returns a
400, so a JSON schema plus effort="low" is what holds the output steady here.
"""
from __future__ import annotations

import json
import os
from typing import Dict, List, Optional

from .contract import MAX_LLM_TEXT_LENGTH, AnalysisError

# Each key maps 1:1 onto a contract reason type.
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

OUTPUT_SCHEMA = {
    "type": "json_schema",
    "schema": {
        "type": "object",
        "properties": {key: _FINDING for key in QUESTIONS},
        "required": list(QUESTIONS),
        "additionalProperties": False,
    },
}

SYSTEM_PROMPT = """당신은 어르신에게 오는 문자를 살펴보고 네 가지만 판단합니다.

받는 문자는 이미 개인정보가 가려진 상태입니다. [전화] [계좌] [이름] [링크]
[주민번호]는 가려진 자리입니다. 가려졌다는 사실 자체를 위험 신호로 보지 마세요.

판단할 네 가지:

1. family_impersonation - 가족(자녀·부모·형제·배우자)인 척합니다.
   번호가 바뀌었다, 폰이 고장났다, 친구 폰이다 같은 말이 함께 나오면 더 그렇습니다.
   가족이 평범한 안부를 전하는 문자는 해당하지 않습니다.
2. institution_impersonation - 은행·공공기관·택배사인 척합니다.
   기관 이름을 내세우며 확인·조회·처리를 요구합니다.
   실제 기관이 보내는 평범한 안내문은 해당하지 않습니다.
3. money_request - 돈을 보내라고 합니다. 송금, 입금, 대신 결제, 상품권 구매가 포함됩니다.
4. personal_info_request - 개인정보나 앱 설치를 요구합니다.
   신분증 사진, 비밀번호, 인증번호, 계좌번호, 주민번호, 원격 앱 설치가 포함됩니다.

evidence 작성 규칙:
- 해당하면 어르신이 바로 알아들을 수 있는 쉬운 말로 한 문장을 씁니다.
- 해당하지 않으면 빈 문자열로 둡니다.
- "사기입니다"라고 단정하지 않고 "~라고 해요", "~를 요구해요"처럼 사실만 씁니다.
- 문자 원문을 그대로 베끼지 않고, 무엇이 왜 이상한지를 씁니다.
- 가려진 자리 표시([전화] 등)를 evidence에 그대로 쓰지 않습니다.

확실하지 않으면 present를 false로 둡니다. 평범한 문자를 위험하다고 하면
어르신이 알림을 믿지 않게 됩니다."""


def _client():
    """Build the Anthropic client. Raises if no key is configured."""
    try:
        import anthropic
    except ImportError as exc:  # pragma: no cover - dependency is pinned
        raise AnalysisError("anthropic 패키지가 설치되지 않았습니다") from exc

    key = os.getenv("LLM_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    if not key:
        raise AnalysisError("LLM_API_KEY가 설정되지 않았습니다 (backend/.env)")
    return anthropic.Anthropic(api_key=key)


def _ask(client, masked: str) -> Dict[str, Dict[str, object]]:
    """One request, one JSON object back. Schema-constrained, so no parsing hacks."""
    model = os.getenv("LLM_MODEL", "claude-opus-5")
    timeout = float(os.getenv("LLM_TIMEOUT_SEC", "4"))

    response = client.with_options(timeout=timeout, max_retries=1).messages.create(
        model=model,
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": masked[:MAX_LLM_TEXT_LENGTH]}],
        # effort="low" keeps us inside the 8s budget; thinking is off because
        # these are four shallow judgement calls, not a reasoning task.
        output_config={"format": OUTPUT_SCHEMA, "effort": "low"},
        thinking={"type": "disabled"},
    )

    # A policy decline is not a LOW result. Surface it instead of guessing.
    if getattr(response, "stop_reason", None) == "refusal":
        raise AnalysisError("모델이 이 입력에 답하지 않았습니다")

    text = next((b.text for b in response.content if b.type == "text"), "")
    if not text:
        raise AnalysisError("모델이 빈 응답을 보냈습니다")
    return json.loads(text)


def judge(masked: str, client=None) -> List[Dict[str, str]]:
    """Return contract-shaped reasons for whichever of the four apply.

    `client` is injectable so the tests never reach the network.
    """
    if not masked or not masked.strip():
        return []

    client = client or _client()
    try:
        answers = _ask(client, masked)
    except AnalysisError:
        raise
    except json.JSONDecodeError:
        # Schema-constrained output should not land here; retry once, then fail.
        try:
            answers = _ask(client, masked)
        except Exception as exc:
            raise AnalysisError(f"모델 응답을 읽지 못했습니다: {exc}") from exc
    except Exception as exc:
        raise AnalysisError(f"모델 호출이 실패했습니다: {exc}") from exc

    reasons: List[Dict[str, str]] = []
    for key, reason_type in QUESTIONS.items():
        answer = answers.get(key) or {}
        if not answer.get("present"):
            continue
        evidence = str(answer.get("evidence") or "").strip()
        if not evidence:
            # The contract needs a non-empty evidence line for every reason.
            continue
        reasons.append({"type": reason_type, "evidence": evidence})
    return reasons
