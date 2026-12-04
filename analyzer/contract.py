"""Response contract between Backend A (analyze) and Backend B (server).

Follows "SAFE FAMILY 백엔드 역할 분담.md" (the agreed base document) and the
proposals in "분석 파이프라인 작업목록 v2". Three items marked PROPOSED below
still need B and the frontend to confirm; see SCHEMA.md section "결정 필요".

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
    "APP_INSTALL_REQUEST",  # PROPOSED: not in the base document's 8 types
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
    "APP_INSTALL_REQUEST": 7,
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
    "APP_INSTALL_REQUEST": 2,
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
    "PERSONAL_INFO_REQUEST": "신분증 사진, 비밀번호, 인증번호를 보내지 마세요",
    "APP_INSTALL_REQUEST": "문자로 받은 앱을 설치하지 마세요",
    "MANIPULATED_IMAGE": "",  # no advice, by design
}

LOW_ACTION = "위험 신호를 찾지 못했어요. 돈이나 개인정보를 요구받으면 다시 확인하세요"

MAX_REASONS = 3
MAX_ACTIONS = 3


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

    # LOW carries no reasons, except MANIPULATED_IMAGE, which scores 0 and is
    # reference only. Base document says "LOW -> reasons is empty"; this is the
    # one documented exception.
    if level == "LOW":
        if [t for t in seen if t != "MANIPULATED_IMAGE"]:
            _fail("LOW may only carry a MANIPULATED_IMAGE reason")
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


def build_result(
    reasons: List[Dict[str, Any]],
    actions: Optional[List[str]] = None,
    detected_at: Optional[str] = None,
    institution: Optional[Dict[str, str]] = None,
) -> AnalysisResult:
    """Assemble a valid result: sort reasons, score, pick actions, stamp time.

    `institution` is {"name", "phone"} from the official contact list. It is
    required when the reasons include INSTITUTION_IMPERSONATION, because that
    advice names the official number the user should call instead.
    """
    ordered = sort_reasons(reasons)
    level = level_for(score(ordered))
    if actions is None:
        actions = []
        for reason in ordered:
            text = ACTION_TEXT[reason["type"]]
            if not text:
                continue
            if "{" in text:
                if not institution:
                    raise ValueError(
                        f"{reason['type']} advice needs institution {{name, phone}}"
                    )
                text = text.format(
                    기관명=institution["name"], 번호=institution["phone"]
                )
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
