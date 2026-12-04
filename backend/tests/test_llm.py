"""llm.py with a stubbed client. Nothing here touches the network."""
import base64
import json
from types import SimpleNamespace
from typing import get_args

import pytest

from analyzer.contract import MAX_IMAGE_BYTES, MAX_LLM_TEXT_LENGTH, AnalysisError, ReasonType
from analyzer.llm import (
    DEFAULT_MODEL,
    DEFAULT_TIMEOUT_SEC,
    IMAGE_ONLY_TEXT,
    OUTPUT_SCHEMA,
    QUESTIONS,
    SYSTEM_PROMPT,
    ask,
    judge,
    media_type_of,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"fake png body"
JPEG = b"\xff\xd8\xff" + b"fake jpeg body"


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


def reply(signals=None, **extracted):
    """Build a full schema-shaped payload."""
    signals = signals or {}
    return {
        "extracted": {
            "phones": extracted.get("phones", []),
            "accounts": extracted.get("accounts", []),
            "urls": extracted.get("urls", []),
            "institutions": extracted.get("institutions", []),
        },
        "signals": {
            key: {"present": key in signals, "evidence": signals.get(key, "")}
            for key in QUESTIONS
        },
    }


# --- contract alignment ---------------------------------------------------

def test_each_question_maps_to_a_real_reason_type():
    valid = set(get_args(ReasonType))
    for reason_type in QUESTIONS.values():
        assert reason_type in valid


def test_schema_requires_both_halves():
    schema = OUTPUT_SCHEMA["schema"]
    assert set(schema["required"]) == {"extracted", "signals"}
    assert schema["additionalProperties"] is False


# --- signals --------------------------------------------------------------

def test_present_signals_become_reasons():
    client = StubClient(
        reply(
            {
                "family_impersonation": "자녀라면서 번호가 바뀌었다고 해요",
                "money_request": "급하게 돈을 보내 달라고 해요",
            }
        )
    )
    reasons = judge("엄마 나 폰 고장나서 [전화]로 연락해", client=client)
    assert [r["type"] for r in reasons] == ["FAMILY_IMPERSONATION", "MONEY_REQUEST"]
    assert reasons[0]["evidence"] == "자녀라면서 번호가 바뀌었다고 해요"


def test_absent_signals_are_dropped():
    assert judge("동창회 모임 안내입니다", client=StubClient(reply())) == []


def test_present_without_evidence_is_dropped():
    # The contract needs a non-empty evidence line, so a blank one cannot pass.
    payload = reply()
    payload["signals"]["money_request"] = {"present": True, "evidence": "   "}
    assert judge("x", client=StubClient(payload)) == []


# --- request shape --------------------------------------------------------

def test_request_carries_the_schema_and_no_sampling_params():
    client = StubClient(reply())
    judge("x", client=client)
    sent = client.calls[0]
    assert sent["output_config"]["format"] == OUTPUT_SCHEMA
    assert sent["output_config"]["effort"] == "low"
    assert sent["system"] == SYSTEM_PROMPT
    # temperature and top_p were removed on Claude Opus 5 and return a 400.
    assert "temperature" not in sent
    assert "top_p" not in sent


def test_one_attempt_only():
    # A retry after a 7s timeout would break the 8s analyze() budget.
    client = StubClient(reply())
    judge("x", client=client)
    assert client.options["max_retries"] == 0


def test_timeout_defaults_to_seven_seconds(monkeypatch):
    monkeypatch.delenv("LLM_TIMEOUT_SEC", raising=False)
    client = StubClient(reply())
    judge("x", client=client)
    assert client.options["timeout"] == DEFAULT_TIMEOUT_SEC


def test_timeout_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("LLM_TIMEOUT_SEC", "3")
    client = StubClient(reply())
    judge("x", client=client)
    assert client.options["timeout"] == 3.0


def test_model_defaults_to_opus_5(monkeypatch):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    client = StubClient(reply())
    judge("x", client=client)
    assert client.calls[0]["model"] == DEFAULT_MODEL == "claude-opus-5"


def test_text_is_truncated_to_the_llm_limit():
    client = StubClient(reply())
    judge("가" * (MAX_LLM_TEXT_LENGTH + 500), client=client)
    block = client.calls[0]["messages"][0]["content"][-1]
    assert len(block["text"]) == MAX_LLM_TEXT_LENGTH


# --- image path -----------------------------------------------------------

@pytest.mark.parametrize(
    "image,expected",
    [
        (PNG, "image/png"),
        (JPEG, "image/jpeg"),
        (b"GIF89a rest", "image/gif"),
        (b"RIFF\x00\x00\x00\x00WEBPrest", "image/webp"),
    ],
)
def test_media_type_is_read_from_the_magic_bytes(image, expected):
    assert media_type_of(image) == expected


def test_unknown_image_format_raises():
    with pytest.raises(AnalysisError):
        media_type_of(b"not an image at all")


def test_image_block_comes_before_the_text_block():
    client = StubClient(reply())
    ask(masked="[전화]로 연락해", image=PNG, client=client)
    blocks = client.calls[0]["messages"][0]["content"]
    assert blocks[0]["type"] == "image"
    assert blocks[1]["type"] == "text"
    assert blocks[0]["source"]["media_type"] == "image/png"
    assert blocks[0]["source"]["data"] == base64.standard_b64encode(PNG).decode()


def test_image_without_text_still_sends_a_text_block():
    client = StubClient(reply())
    ask(image=PNG, client=client)
    blocks = client.calls[0]["messages"][0]["content"]
    assert blocks[1]["text"] == IMAGE_ONLY_TEXT


def test_oversized_image_raises():
    with pytest.raises(AnalysisError):
        ask(image=PNG + b"x" * MAX_IMAGE_BYTES, client=StubClient(reply()))


def test_extracted_is_returned_for_the_image_path():
    client = StubClient(
        reply(
            {"money_request": "돈을 보내 달라고 해요"},
            phones=["010-0000-1111"],
            accounts=["000-0000-0001-01"],
            urls=["http://a.example"],
            institutions=["국민건강보험공단"],
        )
    )
    read, reasons = ask(image=PNG, client=client)
    assert read["phones"] == ["010-0000-1111"]
    assert read["accounts"] == ["000-0000-0001-01"]
    assert read["institutions"] == ["국민건강보험공단"]
    assert [r["type"] for r in reasons] == ["MONEY_REQUEST"]


def test_blank_and_missing_entries_are_dropped_from_extracted():
    payload = reply()
    payload["extracted"]["phones"] = ["  ", "010-0000-1111", None, 7]
    read, _ = ask(image=PNG, client=StubClient(payload))
    assert read["phones"] == ["010-0000-1111"]


def test_missing_extracted_object_is_tolerated():
    payload = reply()
    del payload["extracted"]
    read, _ = ask(image=PNG, client=StubClient(payload))
    assert read == {"phones": [], "accounts": [], "urls": [], "institutions": []}


# --- failures -------------------------------------------------------------

def test_refusal_raises_instead_of_returning_nothing():
    client = StubClient(reply(), stop_reason="refusal")
    with pytest.raises(AnalysisError):
        judge("x", client=client)


def test_empty_response_raises():
    with pytest.raises(AnalysisError):
        judge("x", client=StubClient(text=""))


def test_unparseable_response_raises_without_a_second_call():
    client = StubClient(text="this is not json")
    with pytest.raises(AnalysisError):
        judge("x", client=client)
    assert len(client.calls) == 1


def test_api_failure_raises_analysis_error():
    client = StubClient(raises=RuntimeError("connection reset"))
    with pytest.raises(AnalysisError):
        judge("x", client=client)


def test_blank_input_never_calls_the_model():
    client = StubClient(reply())
    assert judge("   ", client=client) == []
    assert client.calls == []


def test_missing_key_is_reported_clearly(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    with pytest.raises(AnalysisError) as exc:
        judge("x")
    assert "ANTHROPIC_API_KEY" in str(exc.value)


# --- gateway switches -----------------------------------------------------

def test_base_url_is_passed_to_the_client(monkeypatch):
    seen = {}

    class FakeAnthropic:
        def __init__(self, **kwargs):
            seen.update(kwargs)

    monkeypatch.setitem(__import__("sys").modules, "anthropic", SimpleNamespace(Anthropic=FakeAnthropic))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://gateway.example/v1 ")

    from analyzer.llm import _client

    _client()
    assert seen["base_url"] == "https://gateway.example/v1"
    assert seen["api_key"] == "test-key"


def test_no_base_url_means_the_first_party_api(monkeypatch):
    seen = {}

    class FakeAnthropic:
        def __init__(self, **kwargs):
            seen.update(kwargs)

    monkeypatch.setitem(__import__("sys").modules, "anthropic", SimpleNamespace(Anthropic=FakeAnthropic))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)

    from analyzer.llm import _client

    _client()
    assert "base_url" not in seen


def test_empty_switch_omits_the_field(monkeypatch):
    monkeypatch.setenv("LLM_THINKING", "")
    monkeypatch.setenv("LLM_EFFORT", "")
    client = StubClient(reply())
    judge("x", client=client)
    sent = client.calls[0]
    assert "thinking" not in sent
    assert "output_config" in sent and "effort" not in sent["output_config"]


def test_structured_off_drops_the_schema_and_asks_in_the_prompt(monkeypatch):
    monkeypatch.setenv("LLM_STRUCTURED", "0")
    client = StubClient(reply())
    judge("x", client=client)
    sent = client.calls[0]
    assert "format" not in sent.get("output_config", {})
    assert "JSON" in sent["system"]


def test_temperature_is_sent_only_when_asked(monkeypatch):
    monkeypatch.setenv("LLM_TEMPERATURE", "0")
    client = StubClient(reply())
    judge("x", client=client)
    assert client.calls[0]["temperature"] == 0.0


def test_max_tokens_is_configurable(monkeypatch):
    monkeypatch.setenv("LLM_MAX_TOKENS", "512")
    client = StubClient(reply())
    judge("x", client=client)
    assert client.calls[0]["max_tokens"] == 512


@pytest.mark.parametrize("wrapper", ["```json\n{body}\n```", "```\n{body}\n```", "답: {body}"])
def test_fenced_or_prefixed_json_is_still_parsed(wrapper):
    body = json.dumps(reply({"money_request": "돈을 보내 달라고 해요"}))
    client = StubClient(text=wrapper.format(body=body))
    reasons = judge("x", client=client)
    assert [r["type"] for r in reasons] == ["MONEY_REQUEST"]
