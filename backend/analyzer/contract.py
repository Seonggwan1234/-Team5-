"""Response contract between Backend A (analyze) and Backend B (server).

Follows "SAFE FAMILY 백엔드 역할 분담.md" (the agreed base document) and the
proposals in "분석 파이프라인 작업목록 v2". Must stay in step with
`backend/app/schemas.py`: B validates our dict with pydantic, so an unknown
reason type becomes a 500. Open questions are in SCHEMA.md "결정 필요".

validate_result() enforces every rule written here, so a contract break fails
loudly in tests instead of silently reaching the family alert.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Literal, Optional, TypedDict, get_args

KST = timezone(timedelta(hours=9))

RiskLevel = Literal["LOW", "CAUTION", "HIGH"]

ReasonType = Literal[
    "FAMILY_IMPERSONATION",
    "INSTITUTION_IMPERSONATION",  # also covers courier impersonation
    "FRAUD_ACCOUNT",
    "FRAUD_PHONE",
    "MALICIOUS_URL",
    "MONEY_REQUEST",
    "PERSONAL_INFO_REQUEST",
    "SUSPICIOUS_LINK",  # a shortener: the destination cannot be read
    "MANIPULATED_IMAGE",
]

# Order B uses to pick the alert's risk_type: reasons[0] is the most important.
REASON_PRIORITY: Dict[str, int] = {
    "FAMILY_IMPERSONATION": 0,
    "INSTITUTION_IMPERSONATION": 1,
    "FRAUD_ACCOUNT": 2,
    "FRAUD_PHONE": 3,
    "MALICIOUS_URL": 4,
    "MONEY_REQUEST": 5,
    "PERSONAL_INFO_REQUEST": 6,
    "SUSPICIOUS_LINK": 7,
    "MANIPULATED_IMAGE": 8,
}

# Code-verified matches score 4 and decide HIGH on their own. LLM judgements
# score 2, so any two of them also reach HIGH.
REASON_SCORE: Dict[str, int] = {
    "FRAUD_ACCOUNT": 4,
    "FRAUD_PHONE": 4,
    "MALICIOUS_URL": 4,
    "FAMILY_IMPERSONATION": 2,
    "INSTITUTION_IMPERSONATION": 2,
    "MONEY_REQUEST": 2,
    "PERSONAL_INFO_REQUEST": 2,
    # A shortened link hides where it goes. On its own that is a reason to
    # slow down, not proof of fraud, so it scores like a judgement: CAUTION
    # alone, HIGH only next to something else. Family alerts fire on HIGH, so
    # a false positive here never reaches the child.
    "SUSPICIOUS_LINK": 2,
    "MANIPULATED_IMAGE": 0,  # shown as a reason, never raises risk_level
}

HIGH_SCORE = 4
CAUTION_SCORE = 2

# Fixed advice per reason type. The LLM never writes these.
ACTION_TEXT: Dict[str, str] = {
    "FAMILY_IMPERSONATION": "답장하지 말고, 저장해 둔 번호로 가족에게 직접 전화하세요",
    "INSTITUTION_IMPERSONATION": "문자의 전화번호 말고, {기관명} 대표번호 {번호}로 확인하세요",
    "FRAUD_ACCOUNT": "이 계좌로 돈을 보내지 마세요",
    "FRAUD_PHONE": "이 번호로 전화하거나 답장하지 마세요",
    "MALICIOUS_URL": "링크를 누르지 마세요",
    "MONEY_REQUEST": "송금을 멈추세요",
    # Covers app-install requests too, until APP_INSTALL_REQUEST is agreed.
    "PERSONAL_INFO_REQUEST": "신분증 사진·비밀번호·인증번호를 보내거나, 문자로 받은 앱을 설치하지 마세요",
    "SUSPICIOUS_LINK": "줄여 놓은 주소라 어디로 가는지 알 수 없어요. 누르지 말고 보낸 곳에 직접 확인하세요",
    "MANIPULATED_IMAGE": "",  # no advice, by design
}

LOW_ACTION = "위험 신호를 찾지 못했어요. 돈이나 개인정보를 요구받으면 다시 확인하세요"

# Used when the institution's number has not been confirmed on its own
# homepage. Sending someone to a wrong number is worse than no number.
INSTITUTION_ACTION_NO_PHONE = (
    "문자의 전화번호 말고, {기관명} 공식 홈페이지에서 대표번호를 찾아 확인하세요"
)

# Used when the message impersonates an institution we have no entry for: a
# local office, or a name the sender made up. Scammers are not limited to the
# institutions on our list - real cases name "환경관리과" or "서민금융지원" -
# so the advice has to stand without a name or a number.
INSTITUTION_ACTION_UNKNOWN = (
    "문자에 적힌 번호로 전화하지 말고, 그 기관 공식 홈페이지에서 대표번호를 찾아 확인하세요"
)

MAX_REASONS = 3
MAX_ACTIONS = 3

# Same limits as backend/app/config.py, so A rejects what B would reject.
MAX_TEXT_LENGTH = 10_000
MAX_IMAGE_BYTES = 10 * 1024 * 1024

# Only this much masked text goes to the LLM, to stay inside the 8s budget.
MAX_LLM_TEXT_LENGTH = 2_000


class Reason(TypedDict):
    type: ReasonType
    evidence: str


class AnalysisResult(TypedDict):
    risk_level: RiskLevel
    reasons: List[Reason]
    actions: List[str]
    detected_at: str


class AnalysisError(Exception):
    """Raised when analysis cannot finish. Never fall back to LOW."""


def check_input(text: Optional[str], image: Optional[bytes]) -> None:
    """Reject empty or oversized input the same way B's API does."""
    if not text and not image:
        raise ValueError("text or image is required")
    if text is not None and len(text) > MAX_TEXT_LENGTH:
        raise ValueError(f"text is longer than {MAX_TEXT_LENGTH} characters")
    if image is not None and len(image) > MAX_IMAGE_BYTES:
        raise ValueError(f"image is larger than {MAX_IMAGE_BYTES} bytes")


def now_kst() -> str:
    """ISO 8601 timestamp with a +09:00 offset, filled in just before return."""
    return datetime.now(KST).replace(microsecond=0).isoformat()


def score(reasons: List[Dict[str, Any]]) -> int:
    return sum(REASON_SCORE.get(r.get("type", ""), 0) for r in reasons)


def level_for(total: int) -> str:
    if total >= HIGH_SCORE:
        return "HIGH"
    if total >= CAUTION_SCORE:
        return "CAUTION"
    return "LOW"


def sort_reasons(reasons: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Highest-priority reason first, capped at MAX_REASONS."""
    ordered = sorted(reasons, key=lambda r: REASON_PRIORITY.get(r.get("type", ""), 99))
    return ordered[:MAX_REASONS]


def _fail(msg: str) -> None:
    raise ValueError(f"contract violation: {msg}")


def _check_str(value: Any, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        _fail(f"{field} must be a non-empty string")


def validate_result(result: Dict[str, Any]) -> None:
    """Raise ValueError if result breaks the contract."""
    if not isinstance(result, dict):
        _fail("result must be a dict")

    expected = set(AnalysisResult.__annotations__)
    keys = set(result)
    if keys != expected:
        _fail(f"missing={sorted(expected - keys)} extra={sorted(keys - expected)}")

    level = result["risk_level"]
    if level not in get_args(RiskLevel):
        _fail(f"risk_level={level!r}")

    reasons = result["reasons"]
    if not isinstance(reasons, list) or len(reasons) > MAX_REASONS:
        _fail(f"reasons must be a list of at most {MAX_REASONS}")

    seen: List[str] = []
    for reason in reasons:
        if not isinstance(reason, dict) or set(reason) != {"type", "evidence"}:
            _fail("each reason must be {type, evidence}")
        rtype = reason["type"]
        if rtype not in get_args(ReasonType):
            _fail(f"reason type {rtype!r}")
        if rtype in seen:
            _fail(f"duplicate reason type {rtype!r}")
        seen.append(rtype)
        _check_str(reason["evidence"], "reason.evidence")

    if seen != [r["type"] for r in sort_reasons(reasons)]:
        _fail("reasons must be sorted by REASON_PRIORITY")

    # Base document: LOW carries an empty reasons list. MANIPULATED_IMAGE scores
    # 0, so on its own it would make a LOW with a reason - drop it instead.
    if level == "LOW":
        if reasons:
            _fail("LOW must have an empty reasons list")
    elif not reasons:
        _fail(f"{level} needs at least one reason")

    if level_for(score(reasons)) != level:
        _fail(f"risk_level={level} does not match score={score(reasons)}")

    actions = result["actions"]
    if not isinstance(actions, list) or not 1 <= len(actions) <= MAX_ACTIONS:
        _fail(f"actions must have 1..{MAX_ACTIONS} items")
    for action in actions:
        _check_str(action, "actions item")
    if "{" in "".join(actions):
        _fail("actions must have every placeholder filled in")

    detected_at = result["detected_at"]
    _check_str(detected_at, "detected_at")
    try:
        parsed = datetime.fromisoformat(detected_at)
    except ValueError:
        _fail(f"detected_at must be ISO 8601, got {detected_at!r}")
        return
    if parsed.utcoffset() != timedelta(hours=9):
        _fail("detected_at must carry a +09:00 offset")


def _institution_advice(
    reason_type: str, institution: Optional[Dict[str, str]]
) -> str:
    """Advice for a reason whose phrase names an institution.

    Three cases, least to best known:
      - no entry at all: the sender named something our list does not carry,
        or invented a name. Say what to do without naming anything.
      - an entry with no confirmed number: name the institution and send the
        user to its homepage.
      - a confirmed entry: name the number to call.
    """
    if reason_type != "INSTITUTION_IMPERSONATION":
        raise ValueError(f"{reason_type} advice has a placeholder but no filler")
    if not institution:
        return INSTITUTION_ACTION_UNKNOWN
    if institution.get("phone"):
        return ACTION_TEXT[reason_type].format(
            기관명=institution["name"], 번호=institution["phone"]
        )
    return INSTITUTION_ACTION_NO_PHONE.format(기관명=institution["name"])


def build_result(
    reasons: List[Dict[str, Any]],
    actions: Optional[List[str]] = None,
    detected_at: Optional[str] = None,
    institution: Optional[Dict[str, str]] = None,
) -> AnalysisResult:
    """Assemble a valid result: sort reasons, score, pick actions, stamp time.

    `institution` comes from the official contact list. With {"name", "phone"}
    the advice for INSTITUTION_IMPERSONATION names the number to call; with
    {"name"} alone - an entry not yet confirmed on the institution's homepage -
    it tells the user to look the number up instead of printing one we are not
    sure about; with nothing at all - a name our list does not carry, or one
    the sender invented - it says to look it up without naming the institution.
    """
    ordered = sort_reasons(reasons)
    level = level_for(score(ordered))
    if level == "LOW":
        ordered = []
    if actions is None:
        actions = []
        for reason in ordered:
            text = ACTION_TEXT[reason["type"]]
            if not text:
                continue
            if "{" in text:
                text = _institution_advice(reason["type"], institution)
            actions.append(text)
        if not actions:
            actions = [LOW_ACTION]
    result: AnalysisResult = {
        "risk_level": level,
        "reasons": ordered,
        "actions": actions[:MAX_ACTIONS],
        "detected_at": detected_at or now_kst(),
    }
    validate_result(result)
    return result
