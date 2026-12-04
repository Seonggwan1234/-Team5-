import json
import sqlite3
import sys
import time
import types

import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app

SECRET = "비밀원문-엄마-나야"
ALERT_FIELDS = {"risk_type", "risk_level", "detected_at"}
DEMO = json.loads(config.DEMO_CACHE_PATH.read_text(encoding="utf-8"))[0]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATABASE_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(config, "ANALYZER_MODE", "fake")
    with TestClient(app) as c:
        yield c


@pytest.fixture
def real(monkeypatch):
    """A의 analyze()를 func로 바꿔 끼운다."""

    def install(func):
        module = types.ModuleType("stub_analysis")
        module.analyze = func
        monkeypatch.setitem(sys.modules, "stub_analysis", module)
        monkeypatch.setattr(config, "ANALYZER_MODE", "real")
        monkeypatch.setattr(config, "ANALYZER_PATH", "stub_analysis:analyze")

    return install


def result(level="HIGH", *kinds):
    return {
        "risk_level": level,
        "reasons": [{"type": k, "evidence": SECRET} for k in kinds],
        "actions": ["멈추세요"],
    }


def send(client, text="안녕", **kw):
    return client.post("/api/analyze", data={"text": text}, **kw)


def alerts(client, guardian_id=1):
    r = client.get("/api/alerts", params={"guardian_id": guardian_id})
    assert r.status_code == 200
    return r.json()


def test_high_makes_alert_with_only_allowed_fields(client):
    r = send(client, SECRET)
    assert r.status_code == 200
    assert set(r.json()) == {"risk_level", "reasons", "actions", "detected_at"}
    assert r.json()["detected_at"].endswith("+09:00")
    assert r.headers["x-result-source"] == "fake"
    [alert] = alerts(client)
    assert set(alert) == ALERT_FIELDS
    assert alert["detected_at"] == r.json()["detected_at"]


@pytest.mark.parametrize("level", ["LOW", "CAUTION"])
def test_lower_levels_do_not_alert(client, level):
    assert send(client, f"[{level}]").json()["risk_level"] == level
    assert alerts(client) == []


def test_original_text_image_and_evidence_never_stored(client, real):
    real(lambda text, image: result("HIGH", "MONEY_REQUEST"))
    image = b"\x89PNG-" + SECRET.encode()
    r = send(client, SECRET, files={"image": ("a.png", image, "image/png")})
    assert r.headers["x-result-source"] == "live"
    conn = sqlite3.connect(config.DATABASE_PATH)
    dump = "\n".join(conn.iterdump())
    conn.close()
    assert "MONEY_REQUEST" in dump
    assert SECRET not in dump


def test_consent_withdrawal_stops_alerts_and_survives_restart(client):
    off = {"alerts_enabled": False}
    assert client.put("/api/guardians/1/consent", json=off).status_code == 200
    send(client)
    assert alerts(client) == []
    with TestClient(app) as restarted:
        send(restarted)
        assert alerts(restarted) == []


def test_consent_by_type_hides_unapproved_type(client, real):
    consent = {"alerts_enabled": True, "risk_types": ["FRAUD_ACCOUNT"]}
    client.put("/api/guardians/1/consent", json=consent)
    real(lambda t, i: result("HIGH", "MONEY_REQUEST", "FRAUD_ACCOUNT"))
    send(client)
    assert [a["risk_type"] for a in alerts(client)] == ["FRAUD_ACCOUNT"]
    real(lambda t, i: result("HIGH", "MONEY_REQUEST"))
    send(client)
    assert len(alerts(client)) == 1


def test_new_guardian_gets_nothing_until_consent(client):
    r = client.post("/api/guardians", json={"name": "둘째", "phone": "010-0000-0003"})
    assert r.status_code == 201
    gid = r.json()["id"]
    assert r.json()["consent"]["alerts_enabled"] is False
    send(client)
    assert alerts(client, gid) == []
    client.put(f"/api/guardians/{gid}/consent", json={"alerts_enabled": True})
    send(client)
    assert len(alerts(client, gid)) == 1


def test_async_analyzer_works(client, real):
    async def analyze(text, image):
        return result("CAUTION", "MALICIOUS_URL")

    real(analyze)
    assert send(client).json()["risk_level"] == "CAUTION"


def boom(text, image):
    raise RuntimeError(f"api down: {text}")


def test_failure_uses_demo_cache_with_fresh_time(client, real, caplog):
    real(boom)
    r = send(client, "  " + DEMO["text"].replace(" ", "\n", 1))
    assert r.status_code == 200
    assert r.headers["x-result-source"] == "cache"
    assert r.json()["risk_level"] == "HIGH"
    assert len(alerts(client)) == 1
    assert DEMO["text"] not in caplog.text


def test_failure_without_cache_is_503_not_low(client, real):
    real(boom)
    assert send(client, "캐시에 없는 글").status_code == 503
    assert alerts(client) == []


def test_text_cache_does_not_answer_for_other_image(client, real):
    real(boom)
    r = send(client, DEMO["text"], files={"image": ("a.png", b"other", "image/png")})
    assert r.status_code == 503


def test_timeout_uses_cache(client, real, monkeypatch):
    monkeypatch.setattr(config, "ANALYZE_TIMEOUT", 0.1)
    real(lambda t, i: time.sleep(0.5))
    assert send(client, DEMO["text"]).headers["x-result-source"] == "cache"


@pytest.mark.parametrize("bad", [None, {"risk_level": "VERY_HIGH"}])
def test_wrong_shape_from_analyzer_is_503(client, real, bad):
    real(lambda t, i: bad)
    assert send(client).status_code == 503


def test_missing_module_is_503_not_fake(client, monkeypatch):
    monkeypatch.setattr(config, "ANALYZER_MODE", "real")
    monkeypatch.setattr(config, "ANALYZER_PATH", "no_such_module_xyz:analyze")
    assert send(client).status_code == 503


def test_warning_still_shown_when_saving_fails(client, monkeypatch):
    def broken(*a):
        raise sqlite3.OperationalError("locked")

    monkeypatch.setattr("app.db.record_result", broken)
    assert send(client).json()["risk_level"] == "HIGH"


def test_input_checks(client):
    assert client.post("/api/analyze", data={"text": "   "}).status_code == 400
    assert client.post("/api/analyze").status_code == 400
    pdf = {"image": ("a.pdf", b"x", "application/pdf")}
    assert client.post("/api/analyze", files=pdf).status_code == 415
    big = {"image": ("a.png", b"x" * (config.MAX_IMAGE_BYTES + 1), "image/png")}
    assert client.post("/api/analyze", files=big).status_code == 413
    assert send(client, "가" * (config.MAX_TEXT_LENGTH + 1)).status_code == 413
    assert client.post("/api/analyze", data={"text": "a", "user_id": 99}).status_code == 404
    assert client.get("/api/alerts", params={"guardian_id": 99}).status_code == 404


def test_image_only_and_newest_alert_first(client, real):
    real(lambda t, i: result("HIGH", "FRAUD_ACCOUNT") if i == b"img" else result("HIGH", "MONEY_REQUEST"))
    send(client)
    client.post("/api/analyze", files={"image": ("a.jpg", b"img", "image/jpeg")})
    assert [a["risk_type"] for a in alerts(client)] == ["FRAUD_ACCOUNT", "MONEY_REQUEST"]
