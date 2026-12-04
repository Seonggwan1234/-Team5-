"""The real analyze() end to end, with the LLM step stubbed out."""
import pytest

from analyzer import AnalysisError, validate_result
from analyzer.contract import MAX_TEXT_LENGTH
from analyzer.engine import analyze


@pytest.fixture(autouse=True)
def no_llm(monkeypatch):
    """Default: regex and list checks only, so no test reaches the network."""
    monkeypatch.setenv("ANALYZER_SKIP_LLM", "1")


def stub_llm(monkeypatch, reasons):
    monkeypatch.delenv("ANALYZER_SKIP_LLM", raising=False)
    monkeypatch.setattr("analyzer.engine.judge", lambda masked: reasons)


def test_fraud_account_alone_is_high():
    result = analyze(text="가상은행 000-0000-0001-01로 50만원 보내줘")
    validate_result(result)
    assert result["risk_level"] == "HIGH"
    assert result["reasons"][0]["type"] == "FRAUD_ACCOUNT"


def test_clean_message_is_low():
    result = analyze(text="오늘 저녁 7시에 동창회 모임 장소는 시청역입니다")
    validate_result(result)
    assert result["risk_level"] == "LOW"
    assert result["reasons"] == []


def test_llm_reasons_are_added(monkeypatch):
    stub_llm(
        monkeypatch,
        [
            {"type": "FAMILY_IMPERSONATION", "evidence": "자녀라면서 번호가 바뀌었다고 해요"},
            {"type": "MONEY_REQUEST", "evidence": "급하게 돈을 보내 달라고 해요"},
        ],
    )
    result = analyze(text="엄마 나 폰 고장나서 친구 폰으로 연락해. 급하게 50만원만 보내줘")
    validate_result(result)
    assert result["risk_level"] == "HIGH"
    assert [r["type"] for r in result["reasons"]] == [
        "FAMILY_IMPERSONATION",
        "MONEY_REQUEST",
    ]


def test_code_reason_wins_over_the_llm_on_the_same_type(monkeypatch):
    stub_llm(
        monkeypatch,
        [{"type": "INSTITUTION_IMPERSONATION", "evidence": "모델이 쓴 문장"}],
    )
    result = analyze(text="[국민건강보험공단] 환급금 https://nhis-refund.example/a")
    hits = [r for r in result["reasons"] if r["type"] == "INSTITUTION_IMPERSONATION"]
    assert len(hits) == 1
    assert hits[0]["evidence"] != "모델이 쓴 문장"


def test_reasons_are_capped_at_three(monkeypatch):
    stub_llm(
        monkeypatch,
        [
            {"type": "FAMILY_IMPERSONATION", "evidence": "a"},
            {"type": "MONEY_REQUEST", "evidence": "b"},
            {"type": "PERSONAL_INFO_REQUEST", "evidence": "c"},
        ],
    )
    result = analyze(text="가상은행 000-0000-0001-01 로 보내고 010-0000-1111 로 전화해")
    validate_result(result)
    assert len(result["reasons"]) == 3


def test_llm_failure_is_not_swallowed(monkeypatch):
    monkeypatch.delenv("ANALYZER_SKIP_LLM", raising=False)

    def boom(masked):
        raise AnalysisError("모델 호출이 실패했습니다")

    monkeypatch.setattr("analyzer.engine.judge", boom)
    with pytest.raises(AnalysisError):
        analyze(text="엄마 나 폰 고장났어")


def test_the_llm_only_sees_masked_text(monkeypatch):
    monkeypatch.delenv("ANALYZER_SKIP_LLM", raising=False)
    seen = {}

    def capture(masked):
        seen["text"] = masked
        return []

    monkeypatch.setattr("analyzer.engine.judge", capture)
    analyze(text="입금주 김철수 010-1234-5678 계좌 123456-78-901234 http://a.example")
    for digit in "0123456789":
        assert digit not in seen["text"]
    assert "김철수" not in seen["text"]
    assert "a.example" not in seen["text"]


def test_image_without_text_says_ocr_is_missing():
    with pytest.raises(AnalysisError) as exc:
        analyze(image=b"\x89PNG not really a png")
    assert "OCR" in str(exc.value)


def test_empty_input_raises_value_error():
    with pytest.raises(ValueError):
        analyze()


def test_oversized_text_raises_value_error():
    with pytest.raises(ValueError):
        analyze(text="가" * (MAX_TEXT_LENGTH + 1))
