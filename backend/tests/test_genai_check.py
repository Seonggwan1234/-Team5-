"""genai_check with a stubbed POST. Nothing here touches the network."""
import pytest

from analyzer import genai_check
from analyzer.contract import REASON_SCORE, build_result, level_for, score

PNG = b"\x89PNG\r\n\x1a\n" + b"fake png body"


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setenv("SIGHTENGINE_API_USER", "user")
    monkeypatch.setenv("SIGHTENGINE_API_SECRET", "secret")
    monkeypatch.delenv("SIGHTENGINE_ENABLED", raising=False)
    monkeypatch.delenv("SIGHTENGINE_THRESHOLD", raising=False)


def stub(payload=None, raises=None, capture=None):
    def post(url, data, image, timeout):
        if capture is not None:
            capture.update({"url": url, "data": data, "image": image, "timeout": timeout})
        if raises is not None:
            raise raises
        return payload

    return post


def ok(value):
    return {"status": "success", "type": {"ai_generated": value}}


# --- configuration --------------------------------------------------------

def test_configured_when_both_keys_are_set():
    assert genai_check.is_configured()


@pytest.mark.parametrize("missing", ["SIGHTENGINE_API_USER", "SIGHTENGINE_API_SECRET"])
def test_not_configured_without_a_key(monkeypatch, missing):
    monkeypatch.delenv(missing, raising=False)
    assert not genai_check.is_configured()


def test_switch_turns_it_off(monkeypatch):
    monkeypatch.setenv("SIGHTENGINE_ENABLED", "0")
    assert not genai_check.is_configured()
    assert genai_check.check(PNG, post=stub(ok(0.99))) is None


# --- the call -------------------------------------------------------------

def test_score_is_returned():
    assert genai_check.check(PNG, post=stub(ok(0.87))) == 0.87


def test_request_carries_the_model_and_keys():
    seen = {}
    genai_check.check(PNG, post=stub(ok(0.1), capture=seen))
    assert seen["url"] == genai_check.URL
    assert seen["data"]["models"] == "genai"
    assert seen["data"]["api_user"] == "user"
    assert seen["data"]["api_secret"] == "secret"
    assert seen["image"] == PNG
    assert seen["timeout"] == genai_check.DEFAULT_TIMEOUT_SEC


def test_timeout_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("SIGHTENGINE_TIMEOUT_SEC", "1.5")
    seen = {}
    genai_check.check(PNG, post=stub(ok(0.1), capture=seen))
    assert seen["timeout"] == 1.5


def test_empty_image_does_not_call():
    seen = {}
    assert genai_check.check(b"", post=stub(ok(0.9), capture=seen)) is None
    assert seen == {}


# --- every failure is silent ----------------------------------------------

@pytest.mark.parametrize(
    "payload",
    [
        {"status": "failure", "error": {"message": "quota exceeded"}},
        {"status": "success", "type": {}},
        {"status": "success", "type": {"ai_generated": "없음"}},
        {"status": "success", "type": {"ai_generated": 1.7}},
        {"status": "success"},
        {},
        None,
        "not a dict",
    ],
)
def test_unexpected_payloads_return_none(payload):
    assert genai_check.check(PNG, post=stub(payload)) is None


@pytest.mark.parametrize("error", [TimeoutError("3s"), RuntimeError("connection reset")])
def test_errors_return_none_instead_of_raising(error):
    assert genai_check.check(PNG, post=stub(raises=error)) is None


# --- turning a score into a reason ----------------------------------------

def test_high_score_becomes_a_reason():
    reason = genai_check.reason_for(0.9)
    assert reason == {"type": "MANIPULATED_IMAGE", "evidence": genai_check.EVIDENCE}


def test_low_score_is_not_mentioned():
    assert genai_check.reason_for(0.2) is None


def test_missing_score_is_not_mentioned():
    assert genai_check.reason_for(None) is None


def test_threshold_is_configurable(monkeypatch):
    monkeypatch.setenv("SIGHTENGINE_THRESHOLD", "0.95")
    assert genai_check.reason_for(0.9) is None
    assert genai_check.reason_for(0.96) is not None


# --- it must never change the verdict -------------------------------------

def test_it_scores_zero():
    assert REASON_SCORE["MANIPULATED_IMAGE"] == 0


def test_it_cannot_raise_the_level():
    other = [{"type": "MONEY_REQUEST", "evidence": "돈을 보내 달라고 해요"}]
    without = level_for(score(other))
    with_note = level_for(score(other + [genai_check.reason_for(0.99)]))
    assert without == with_note == "CAUTION"


def test_on_its_own_it_leaves_a_low_untouched():
    # LOW carries no reasons at all, so a note by itself disappears.
    result = build_result([genai_check.reason_for(0.99)])
    assert result["risk_level"] == "LOW"
    assert result["reasons"] == []


def test_it_is_listed_last_when_something_else_fired():
    result = build_result(
        [genai_check.reason_for(0.99), {"type": "FRAUD_ACCOUNT", "evidence": "a"}]
    )
    assert [r["type"] for r in result["reasons"]] == ["FRAUD_ACCOUNT", "MANIPULATED_IMAGE"]
    assert result["risk_level"] == "HIGH"
