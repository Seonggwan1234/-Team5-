import copy
import json
from pathlib import Path

import pytest

from analyzer import FAMILY_SUMMARY, analyze, validate_result
from analyzer.fake import _FIXTURES

FIXTURE_DIR = Path(__file__).resolve().parent.parent / "analyzer" / "fixtures"


@pytest.mark.parametrize("level", ["high", "caution", "low"])
def test_fixture_files_follow_contract(level):
    data = json.loads((FIXTURE_DIR / f"{level}.json").read_text(encoding="utf-8"))
    validate_result(data)
    assert data["risk_level"] == level


@pytest.mark.parametrize(
    "text,image,expected",
    [
        ("엄마 나 폰 고장나서 친구 폰으로 연락해. 급하게 송금 좀", None, "high"),
        ("[건강보험] 환급금 조회 http://nhis-refund.kr", None, "caution"),
        ("오늘 저녁 7시에 동창회 모임 장소는 시청역입니다", None, "low"),
        (None, b"\x89PNG fake bytes", "high"),
    ],
)
def test_fake_picks_level_by_input(monkeypatch, text, image, expected):
    monkeypatch.delenv("ANALYZER_FAKE_LEVEL", raising=False)
    result = analyze(text=text, image=image)
    validate_result(result)
    assert result["risk_level"] == expected


def test_fake_level_can_be_forced(monkeypatch):
    monkeypatch.setenv("ANALYZER_FAKE_LEVEL", "caution")
    assert analyze(text="엄마 송금")["risk_level"] == "caution"


def test_fake_requires_input():
    with pytest.raises(ValueError):
        analyze()


def test_fake_returns_independent_copy(monkeypatch):
    monkeypatch.delenv("ANALYZER_FAKE_LEVEL", raising=False)
    first = analyze(text="엄마 송금")
    first["reasons"].clear()
    assert analyze(text="엄마 송금")["reasons"]


def _broken(level, **changes):
    data = copy.deepcopy(_FIXTURES[level])
    data.update(changes)
    return data


@pytest.mark.parametrize(
    "data",
    [
        _broken("low", scam_type="other"),                         # low with scam_type
        _broken("high", scam_type=None),                           # high without scam_type
        _broken("high", risk_level="HIGH"),                        # uppercase enum
        _broken("high", impersonated="아들"),                       # not an agreed relation
        _broken("high", family_summary="엄마 나 폰 고장났어"),         # original text leak
        _broken("high", official_contact={"name": "x", "phone": "1", "url": "u"}),
        _broken("high", reasons=[]),                               # high without reasons
        _broken("high", actions=[]),
        _broken("caution", requested_actions=["링크 클릭", "링크 클릭"]),
        _broken("low", matched_case={"summary": "s", "source_url": "https://a"}),
    ],
)
def test_validator_rejects_contract_violations(data):
    with pytest.raises(ValueError):
        validate_result(data)


def test_validator_rejects_extra_field():
    data = _broken("high")
    data["detected_at"] = "2026-12-04T14:32:00+09:00"  # B adds this, not A
    with pytest.raises(ValueError):
        validate_result(data)


def test_family_summary_covers_every_scam_type():
    from typing import get_args
    from analyzer.contract import ScamType

    assert set(FAMILY_SUMMARY) == set(get_args(ScamType))
