"""llm.py with a stubbed client. Nothing here touches the network."""
import json
from types import SimpleNamespace
from typing import get_args

import pytest

from analyzer.contract import MAX_LLM_TEXT_LENGTH, AnalysisError, ReasonType
from analyzer.llm import OUTPUT_SCHEMA, QUESTIONS, SYSTEM_PROMPT, judge


class StubClient:
    """Mimics the client.with_options(...).messages.create(...) chain."""

    def __init__(self, payload=None, stop_reason="end_turn", raises=None, text=None):
        self.payload = payload
        self.stop_reason = stop_reason
        self.raises = raises
        self.text = text
        self.calls = []
        self.options = None

    def with_options(self, **kwargs):
        self.options = kwargs
        return self

    @property
    def messages(self):
        return self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.raises is not None:
            raise self.raises
        body = self.text if self.text is not None else json.dumps(self.payload)
        return SimpleNamespace(
            stop_reason=self.stop_reason,
            content=[SimpleNamespace(type="text", text=body)],
        )


def answers(**present):
    """Build a full four-key payload; named keys are the ones that fired."""
    return {
        key: {"present": key in present, "evidence": present.get(key, "")}
        for key in QUESTIONS
    }


def test_each_question_maps_to_a_real_reason_type():
    valid = set(get_args(ReasonType))
    for reason_type in QUESTIONS.values():
        assert reason_type in valid


def test_present_answers_become_reasons():
    client = StubClient(
        answers(
            family_impersonation="자녀라면서 번호가 바뀌었다고 해요",
            money_request="급하게 돈을 보내 달라고 해요",
        )
    )
    reasons = judge("엄마 나 폰 고장나서 [전화]로 연락해", client=client)
    assert [r["type"] for r in reasons] == ["FAMILY_IMPERSONATION", "MONEY_REQUEST"]
    assert reasons[0]["evidence"] == "자녀라면서 번호가 바뀌었다고 해요"


def test_absent_answers_are_dropped():
    assert judge("동창회 모임 안내입니다", client=StubClient(answers())) == []


def test_present_without_evidence_is_dropped():
    # The contract needs a non-empty evidence line, so a blank one cannot pass.
    payload = answers()
    payload["money_request"] = {"present": True, "evidence": "   "}
    assert judge("x", client=StubClient(payload)) == []


def test_request_carries_the_schema_and_no_sampling_params():
    client = StubClient(answers())
    judge("x", client=client)
    sent = client.calls[0]
    assert sent["output_config"]["format"] == OUTPUT_SCHEMA
    assert sent["output_config"]["effort"] == "low"
    assert sent["system"] == SYSTEM_PROMPT
    # temperature and top_p were removed on Claude Opus 5 and return a 400.
    assert "temperature" not in sent
    assert "top_p" not in sent


def test_timeout_and_retry_are_set(monkeypatch):
    monkeypatch.setenv("LLM_TIMEOUT_SEC", "3")
    client = StubClient(answers())
    judge("x", client=client)
    assert client.options["timeout"] == 3.0
    assert client.options["max_retries"] == 1


def test_model_comes_from_the_environment(monkeypatch):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    client = StubClient(answers())
    judge("x", client=client)
    assert client.calls[0]["model"] == "claude-opus-5"


def test_text_is_truncated_to_the_llm_limit():
    client = StubClient(answers())
    judge("가" * (MAX_LLM_TEXT_LENGTH + 500), client=client)
    assert len(client.calls[0]["messages"][0]["content"]) == MAX_LLM_TEXT_LENGTH


def test_refusal_raises_instead_of_returning_nothing():
    client = StubClient(answers(), stop_reason="refusal")
    with pytest.raises(AnalysisError):
        judge("x", client=client)


def test_empty_response_raises():
    with pytest.raises(AnalysisError):
        judge("x", client=StubClient(text=""))


def test_api_failure_raises_analysis_error():
    client = StubClient(raises=RuntimeError("connection reset"))
    with pytest.raises(AnalysisError):
        judge("x", client=client)


def test_blank_input_never_calls_the_model():
    client = StubClient(answers())
    assert judge("   ", client=client) == []
    assert client.calls == []


def test_missing_key_is_reported_clearly(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(AnalysisError) as exc:
        judge("x")
    assert "LLM_API_KEY" in str(exc.value)
