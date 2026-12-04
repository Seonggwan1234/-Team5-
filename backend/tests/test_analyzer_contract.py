import copy
import json
from datetime import datetime
from pathlib import Path

import pytest

from analyzer import build_result, now_kst, validate_result
from analyzer import fake_analyze as analyze
from analyzer.contract import (
    ACTION_TEXT,
    MAX_REASONS,
    REASON_PRIORITY,
    REASON_SCORE,
    AnalysisError,
    level_for,
    score,
    sort_reasons,
)
from analyzer.fake import _FIXTURES

FIXTURE_DIR = Path(__file__).resolve().parent.parent / "analyzer" / "fixtures"


def stamped(data):
    return {**copy.deepcopy(data), "detected_at": now_kst()}


# --- fixtures -------------------------------------------------------------

@pytest.mark.parametrize("level", ["high", "caution", "low"])
def test_fixture_files_follow_contract(level):
    data = json.loads((FIXTURE_DIR / f"{level}.json").read_text(encoding="utf-8"))
    validate_result(stamped(data))
    assert data["risk_level"] == level.upper()
    assert "detected_at" not in data, "fixtures must not pin a timestamp"


# --- fake analyze ---------------------------------------------------------

@pytest.mark.parametrize(
    "text,image,expected",
    [
        ("엄마 나 폰 고장나서 친구 폰으로 연락해. 급하게 송금 좀", None, "HIGH"),
        ("[건강보험] 환급금 조회 http://nhis-refund.kr", None, "CAUTION"),
        ("오늘 저녁 7시에 동창회 모임 장소는 시청역입니다", None, "LOW"),
        (None, b"\x89PNG fake bytes", "HIGH"),
    ],
)
def test_fake_picks_level_by_input(monkeypatch, text, image, expected):
    monkeypatch.delenv("ANALYZER_FAKE_LEVEL", raising=False)
    result = analyze(text=text, image=image)
    assert result["risk_level"] == expected
    validate_result(result)


@pytest.mark.parametrize("level", ["HIGH", "CAUTION", "LOW"])
def test_fake_level_can_be_forced(monkeypatch, level):
    monkeypatch.setenv("ANALYZER_FAKE_LEVEL", level)
    assert analyze(text="아무 문자")["risk_level"] == level


def test_fake_rejects_unknown_forced_level(monkeypatch):
    monkeypatch.setenv("ANALYZER_FAKE_LEVEL", "DANGER")
    with pytest.raises(AnalysisError):
        analyze(text="아무 문자")


def test_empty_input_raises():
    with pytest.raises(ValueError):
        analyze()


def test_caller_cannot_mutate_shared_fixture(monkeypatch):
    monkeypatch.setenv("ANALYZER_FAKE_LEVEL", "HIGH")
    analyze(text="x")["reasons"].clear()
    assert _FIXTURES["HIGH"]["reasons"], "fixture was mutated by a caller"


def test_detected_at_is_kst_iso8601(monkeypatch):
    monkeypatch.setenv("ANALYZER_FAKE_LEVEL", "LOW")
    stamp = analyze(text="x")["detected_at"]
    assert datetime.fromisoformat(stamp).utcoffset().total_seconds() == 9 * 3600


# --- scoring --------------------------------------------------------------

def test_code_verified_reason_alone_is_high():
    for rtype in ("FRAUD_ACCOUNT", "FRAUD_PHONE", "MALICIOUS_URL"):
        assert level_for(REASON_SCORE[rtype]) == "HIGH", rtype


def test_two_llm_reasons_reach_high():
    reasons = [
        {"type": "FAMILY_IMPERSONATION", "evidence": "a"},
        {"type": "MONEY_REQUEST", "evidence": "b"},
    ]
    assert level_for(score(reasons)) == "HIGH"


def test_single_llm_reason_is_caution():
    assert level_for(score([{"type": "MONEY_REQUEST", "evidence": "b"}])) == "CAUTION"


def test_manipulated_image_never_raises_level():
    assert REASON_SCORE["MANIPULATED_IMAGE"] == 0
    # On its own it stays LOW, and a LOW carries no reasons at all.
    result = build_result([{"type": "MANIPULATED_IMAGE", "evidence": "a"}])
    assert result["risk_level"] == "LOW"
    assert result["reasons"] == []
    # Riding along with a scoring reason, it survives and changes nothing.
    result = build_result([
        {"type": "MONEY_REQUEST", "evidence": "a"},
        {"type": "MANIPULATED_IMAGE", "evidence": "b"},
    ])
    assert result["risk_level"] == "CAUTION"
    assert [r["type"] for r in result["reasons"]] == [
        "MONEY_REQUEST",
        "MANIPULATED_IMAGE",
    ]


def test_low_must_not_carry_reasons():
    result = {
        "risk_level": "LOW",
        "reasons": [{"type": "MANIPULATED_IMAGE", "evidence": "a"}],
        "actions": ["x"],
        "detected_at": now_kst(),
    }
    with pytest.raises(ValueError):
        validate_result(result)


def test_input_limits_match_backend_config():
    from analyzer.contract import MAX_IMAGE_BYTES, MAX_TEXT_LENGTH, check_input

    with pytest.raises(ValueError):
        check_input("x" * (MAX_TEXT_LENGTH + 1), None)
    with pytest.raises(ValueError):
        check_input(None, b"x" * (MAX_IMAGE_BYTES + 1))
    check_input("x" * MAX_TEXT_LENGTH, None)


def test_reasons_are_sorted_and_capped():
    reasons = [
        {"type": "MONEY_REQUEST", "evidence": "a"},
        {"type": "MANIPULATED_IMAGE", "evidence": "b"},
        {"type": "FAMILY_IMPERSONATION", "evidence": "c"},
        {"type": "FRAUD_ACCOUNT", "evidence": "d"},
    ]
    types = [r["type"] for r in sort_reasons(reasons)]
    assert types == ["FAMILY_IMPERSONATION", "FRAUD_ACCOUNT", "MONEY_REQUEST"]
    assert len(types) == MAX_REASONS


def test_every_reason_type_has_priority_score_and_action():
    from typing import get_args

    from analyzer.contract import ReasonType

    for rtype in get_args(ReasonType):
        assert rtype in REASON_PRIORITY, rtype
        assert rtype in REASON_SCORE, rtype
        assert rtype in ACTION_TEXT, rtype


# --- build_result ---------------------------------------------------------

def test_build_result_fills_actions_in_reason_order():
    result = build_result([
        {"type": "MONEY_REQUEST", "evidence": "a"},
        {"type": "FAMILY_IMPERSONATION", "evidence": "b"},
    ])
    assert result["risk_level"] == "HIGH"
    assert result["actions"][0] == ACTION_TEXT["FAMILY_IMPERSONATION"]


def test_build_result_low_gets_default_advice():
    result = build_result([])
    assert result["risk_level"] == "LOW"
    assert len(result["actions"]) == 1
    assert "안전" not in result["actions"][0], "never tell the user it is safe"


# --- validation rejects broken results ------------------------------------

def _valid():
    return build_result([{"type": "FRAUD_ACCOUNT", "evidence": "a"}])


@pytest.mark.parametrize(
    "mutate,reason",
    [
        (lambda r: r.update(risk_level="high"), "lowercase level"),
        (lambda r: r.update(risk_level="LOW"), "level below score"),
        (lambda r: r.pop("detected_at"), "missing field"),
        (lambda r: r.update(scam_type="family"), "extra field"),
        (lambda r: r.update(detected_at="2026-12-04T14:32:00+00:00"), "wrong offset"),
        (lambda r: r.update(detected_at="not a time"), "unparseable time"),
        (lambda r: r.update(actions=[]), "no actions"),
        (lambda r: r.update(actions=["a", "b", "c", "d"]), "too many actions"),
        (lambda r: r.update(reasons=[{"type": "FRAUD_ACCOUNT", "text": "a"}]), "text instead of evidence"),
        (lambda r: r.update(reasons=[{"type": "NOPE", "evidence": "a"}]), "unknown reason type"),
        (lambda r: r.update(reasons=[{"type": "FRAUD_ACCOUNT", "evidence": ""}]), "blank evidence"),
    ],
)
def test_validate_rejects(mutate, reason):
    result = _valid()
    mutate(result)
    with pytest.raises(ValueError):
        validate_result(result)


def test_validate_rejects_unsorted_reasons():
    result = build_result([
        {"type": "FAMILY_IMPERSONATION", "evidence": "a"},
        {"type": "MONEY_REQUEST", "evidence": "b"},
    ])
    result["reasons"].reverse()
    with pytest.raises(ValueError):
        validate_result(result)


def test_validate_rejects_duplicate_reason_types():
    result = build_result([{"type": "MONEY_REQUEST", "evidence": "a"}])
    result["reasons"].append({"type": "MONEY_REQUEST", "evidence": "b"})
    result["risk_level"] = "HIGH"
    with pytest.raises(ValueError):
        validate_result(result)


def test_institution_advice_names_the_confirmed_number():
    reasons = [{"type": "INSTITUTION_IMPERSONATION", "evidence": "a"}]
    result = build_result(
        reasons, institution={"name": "국민건강보험공단", "phone": "1577-1000"}
    )
    assert "1577-1000" in result["actions"][0]
    assert "{" not in result["actions"][0]


def test_institution_advice_without_a_confirmed_number_sends_to_the_homepage():
    result = build_result(
        [{"type": "INSTITUTION_IMPERSONATION", "evidence": "a"}],
        institution={"name": "어느기관"},
    )
    assert "어느기관" in result["actions"][0]
    assert "홈페이지" in result["actions"][0]
    assert "{" not in result["actions"][0]


def test_institution_advice_survives_an_institution_we_do_not_know():
    # Real cases name "환경관리과" or "서민금융지원" - nothing our list carries.
    # This used to raise, and the whole message came back as a 503.
    result = build_result([{"type": "INSTITUTION_IMPERSONATION", "evidence": "a"}])
    assert result["risk_level"] == "CAUTION"
    assert result["reasons"][0]["type"] == "INSTITUTION_IMPERSONATION"
    assert len(result["actions"]) == 1
    assert "홈페이지" in result["actions"][0]
    assert "{" not in result["actions"][0]


def test_a_placeholder_phrase_on_another_type_still_fails_loudly():
    # The filler only knows how to write institution advice. If a phrase for
    # some other type ever gains a placeholder, that has to be noticed.
    import analyzer.contract as contract

    original = contract.ACTION_TEXT["MONEY_REQUEST"]
    contract.ACTION_TEXT["MONEY_REQUEST"] = "{기관명}에 확인하세요"
    try:
        with pytest.raises(ValueError):
            build_result([{"type": "MONEY_REQUEST", "evidence": "a"}])
    finally:
        contract.ACTION_TEXT["MONEY_REQUEST"] = original


def test_validate_rejects_unfilled_placeholder():
    result = build_result([{"type": "MONEY_REQUEST", "evidence": "a"}])
    result["actions"] = ["{기관명} 대표번호로 확인하세요"]
    with pytest.raises(ValueError):
        validate_result(result)


def test_validate_rejects_low_with_scoring_reason():
    result = {
        "risk_level": "LOW",
        "reasons": [{"type": "MONEY_REQUEST", "evidence": "a"}],
        "actions": ["x"],
        "detected_at": now_kst(),
    }
    with pytest.raises(ValueError):
        validate_result(result)
