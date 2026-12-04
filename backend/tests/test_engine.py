"""The real analyze() end to end, with the Claude call stubbed out."""
import pytest

from analyzer import AnalysisError, validate_result
from analyzer.contract import MAX_TEXT_LENGTH
from analyzer.engine import analyze

PNG = b"\x89PNG\r\n\x1a\n" + b"fake png body"

EMPTY_EXTRACTED = {"phones": [], "accounts": [], "urls": [], "institutions": []}


@pytest.fixture(autouse=True)
def no_llm(monkeypatch):
    """Default: regex and list checks only, so no test reaches the network."""
    monkeypatch.setenv("ANALYZER_SKIP_LLM", "1")


def stub_ask(monkeypatch, reasons=None, extracted=None, capture=None):
    """Replace the Claude call. `capture` receives (masked, image)."""
    monkeypatch.delenv("ANALYZER_SKIP_LLM", raising=False)

    def fake_ask(masked=None, image=None, client=None):
        if capture is not None:
            capture["masked"] = masked
            capture["image"] = image
        return {**EMPTY_EXTRACTED, **(extracted or {})}, list(reasons or [])

    monkeypatch.setattr("analyzer.engine.ask", fake_ask)


# --- text path ------------------------------------------------------------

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
    stub_ask(
        monkeypatch,
        reasons=[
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
    stub_ask(
        monkeypatch,
        reasons=[{"type": "INSTITUTION_IMPERSONATION", "evidence": "모델이 쓴 문장"}],
    )
    result = analyze(text="[국민건강보험공단] 환급금 https://nhis-refund.example/a")
    hits = [r for r in result["reasons"] if r["type"] == "INSTITUTION_IMPERSONATION"]
    assert len(hits) == 1
    assert hits[0]["evidence"] != "모델이 쓴 문장"


def test_reasons_are_capped_at_three(monkeypatch):
    stub_ask(
        monkeypatch,
        reasons=[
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

    def boom(masked=None, image=None, client=None):
        raise AnalysisError("모델 호출이 실패했습니다")

    monkeypatch.setattr("analyzer.engine.ask", boom)
    with pytest.raises(AnalysisError):
        analyze(text="엄마 나 폰 고장났어")


def test_the_model_only_sees_masked_text(monkeypatch):
    seen = {}
    stub_ask(monkeypatch, capture=seen)
    analyze(text="입금주 김철수 010-1234-5678 계좌 123456-78-901234 http://a.example")
    for digit in "0123456789":
        assert digit not in seen["masked"]
    assert "김철수" not in seen["masked"]
    assert "a.example" not in seen["masked"]
    assert seen["image"] is None


# --- image path -----------------------------------------------------------

def test_image_identifiers_are_checked_against_the_fraud_lists(monkeypatch):
    # Claude reads the account off the screenshot; code decides it is fraud.
    stub_ask(monkeypatch, extracted={"accounts": ["000-0000-0001-01"]})
    result = analyze(image=PNG)
    validate_result(result)
    assert result["risk_level"] == "HIGH"
    assert result["reasons"][0]["type"] == "FRAUD_ACCOUNT"


def test_image_institution_hint_drives_the_official_check(monkeypatch):
    stub_ask(
        monkeypatch,
        extracted={
            "institutions": ["국민건강보험공단"],
            "urls": ["https://nhis-refund.example/a"],
        },
    )
    result = analyze(image=PNG)
    types = [r["type"] for r in result["reasons"]]
    assert "INSTITUTION_IMPERSONATION" in types
    # The confirmed number is named, so the user is not left to look it up.
    assert "1577-1000" in " ".join(result["actions"])


def test_image_with_no_findings_is_low(monkeypatch):
    stub_ask(monkeypatch)
    result = analyze(image=PNG)
    validate_result(result)
    assert result["risk_level"] == "LOW"


def test_text_alongside_an_image_is_masked(monkeypatch):
    seen = {}
    stub_ask(monkeypatch, capture=seen)
    analyze(text="입금주 김철수 010-1234-5678", image=PNG)
    assert seen["image"] == PNG
    assert "김철수" not in seen["masked"]
    for digit in "0123456789":
        assert digit not in seen["masked"]


def test_image_needs_the_model():
    # ANALYZER_SKIP_LLM=1 from the fixture: nothing can read the image.
    with pytest.raises(AnalysisError) as exc:
        analyze(image=PNG)
    assert "ANALYZER_SKIP_LLM" in str(exc.value)


# --- input guards ---------------------------------------------------------

def test_empty_input_raises_value_error():
    with pytest.raises(ValueError):
        analyze()


def test_oversized_text_raises_value_error():
    with pytest.raises(ValueError):
        analyze(text="가" * (MAX_TEXT_LENGTH + 1))


# --- generated-image check (runs beside the Claude call) -------------------

def test_manipulated_note_is_added_when_something_else_fired(monkeypatch):
    stub_ask(monkeypatch, extracted={"accounts": ["000-0000-0001-01"]})
    monkeypatch.setattr("analyzer.genai_check.is_configured", lambda: True)
    monkeypatch.setattr("analyzer.genai_check.check", lambda image: 0.98)
    result = analyze(image=PNG)
    validate_result(result)
    types = [r["type"] for r in result["reasons"]]
    assert types == ["FRAUD_ACCOUNT", "MANIPULATED_IMAGE"]
    assert result["risk_level"] == "HIGH"


def test_manipulated_note_alone_does_not_raise_a_low(monkeypatch):
    stub_ask(monkeypatch)
    monkeypatch.setattr("analyzer.genai_check.is_configured", lambda: True)
    monkeypatch.setattr("analyzer.genai_check.check", lambda image: 0.99)
    result = analyze(image=PNG)
    validate_result(result)
    assert result["risk_level"] == "LOW"
    assert result["reasons"] == []


def test_generated_check_failure_does_not_break_the_analysis(monkeypatch):
    stub_ask(monkeypatch, extracted={"accounts": ["000-0000-0001-01"]})
    monkeypatch.setattr("analyzer.genai_check.is_configured", lambda: True)

    def boom(image):
        raise RuntimeError("sightengine down")

    monkeypatch.setattr("analyzer.genai_check.check", boom)
    result = analyze(image=PNG)
    validate_result(result)
    assert result["risk_level"] == "HIGH"
    assert [r["type"] for r in result["reasons"]] == ["FRAUD_ACCOUNT"]


def test_generated_check_is_skipped_when_not_configured(monkeypatch):
    called = []
    stub_ask(monkeypatch)
    monkeypatch.setattr("analyzer.genai_check.is_configured", lambda: False)
    monkeypatch.setattr("analyzer.genai_check.check", lambda image: called.append(1))
    analyze(image=PNG)
    assert called == []


def test_text_path_never_calls_the_generated_check(monkeypatch):
    called = []
    stub_ask(monkeypatch)
    monkeypatch.setattr("analyzer.genai_check.is_configured", lambda: True)
    monkeypatch.setattr("analyzer.genai_check.check", lambda image: called.append(1))
    analyze(text="오늘 저녁 7시에 동창회 모임 장소는 시청역입니다")
    assert called == []


# --- text + image together --------------------------------------------------
# A message pasted with a screenshot attached is the main demo flow. The image
# path used to verify only what Claude read off the picture, so the same text
# scored HIGH on its own and LOW with any photo attached.

def test_fraud_account_in_the_text_still_counts_when_an_image_is_attached(monkeypatch):
    # Claude reads nothing useful off the picture - a family photo, say.
    stub_ask(monkeypatch)
    text = "가상은행 000-0000-0001-01로 50만원 보내줘"
    alone = analyze(text=text)
    with_image = analyze(text=text, image=PNG)
    assert alone["risk_level"] == with_image["risk_level"] == "HIGH"
    assert [r["type"] for r in with_image["reasons"]] == ["FRAUD_ACCOUNT"]


def test_findings_from_the_text_and_the_image_are_both_used(monkeypatch):
    # The account is in the screenshot, the reported phone number is typed.
    stub_ask(monkeypatch, extracted={"accounts": ["000-0000-0001-01"]})
    result = analyze(text="010-0000-1111 로 전화하라는데 이거 맞아?", image=PNG)
    validate_result(result)
    assert set(r["type"] for r in result["reasons"]) == {"FRAUD_ACCOUNT", "FRAUD_PHONE"}


def test_the_same_identifier_in_both_is_reported_once(monkeypatch):
    stub_ask(monkeypatch, extracted={"accounts": ["000-0000-0001-01"]})
    result = analyze(text="계좌 000-0000-0001-01 맞는지 봐줘", image=PNG)
    validate_result(result)
    assert [r["type"] for r in result["reasons"]] == ["FRAUD_ACCOUNT"]


def test_merging_does_not_unmask_the_text(monkeypatch):
    # The merge happens after the call; what went out must stay masked.
    seen = {}
    stub_ask(monkeypatch, capture=seen)
    analyze(text="계좌 000-0000-0001-01 로 보내래", image=PNG)
    for digit in "0123456789":
        assert digit not in seen["masked"]
