import json
import sqlite3
import sys
import time
import types

import pytest
from fastapi.testclient import TestClient

from analyzer import validate_result
from analyzer.contract import REASON_PRIORITY
from app import config
from app.main import app
from app.schemas import ALERT_TEXT, ALERT_TEXT_UNKNOWN, REASON_LABEL, REASON_WHY, RiskType, now_kst

SECRET = "비밀원문-엄마-나야"
# A의 가짜 응답에서 HIGH가 나오는 문장
SCAM = "엄마 나 폰 고장나서 친구 폰으로 연락해. 급하게 송금 좀"
PNG = b"\x89PNG\r\n\x1a\n"
JPEG = b"\xff\xd8\xff"
ALERT_FIELDS = {"risk_type", "risk_level", "detected_at", "message"}
# A와 약속한 네 개. 이 형식이 바뀌면 A·프론트에 먼저 말해야 한다.
CONTRACT_FIELDS = {"risk_level", "reasons", "actions", "detected_at"}
# 프론트가 화면에 쓰는 필드. 위의 네 개에서 계산해 덧붙인 것뿐이다.
UI_FIELDS = {"level", "score", "notifyFamily", "alertType"}
DEMO_SAMPLES = json.loads(config.DEMO_CACHE_PATH.read_text(encoding="utf-8"))
DEMO = DEMO_SAMPLES[0]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATABASE_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(config, "ANALYZER_MODE", "fake")
    monkeypatch.delenv("ANALYZER_FAKE_LEVEL", raising=False)
    monkeypatch.delenv("ANALYZER_FAKE_DELAY", raising=False)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def real(monkeypatch):
    """A의 analyze()를 func로 바꿔 끼운다."""

    def install(func, warmup=None):
        module = types.ModuleType("stub_analysis")
        module.analyze = func
        if warmup:
            module.warmup = warmup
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


def send(client, text=SCAM, **kw):
    return client.post("/api/analyze", data={"text": text}, **kw)


def alerts(client, guardian_id=1):
    r = client.get("/api/alerts", params={"guardian_id": guardian_id})
    assert r.status_code == 200
    return r.json()


def contract_part(payload):
    """표시용 필드를 뺀, A와 약속한 부분만 꺼낸다."""
    reasons = [{"type": r["type"], "evidence": r["evidence"]} for r in payload["reasons"]]
    return {**{k: payload[k] for k in CONTRACT_FIELDS}, "reasons": reasons}


def test_high_makes_alert_with_only_allowed_fields(client):
    r = send(client, SECRET)
    assert r.status_code == 200
    assert set(r.json()) == CONTRACT_FIELDS | UI_FIELDS
    assert r.json()["detected_at"].endswith("+09:00")
    assert r.headers["x-result-source"] == "fake"
    [alert] = alerts(client)
    assert set(alert) == ALERT_FIELDS
    assert alert["detected_at"] == r.json()["detected_at"]


def test_fake_mode_uses_a_fake_response(client):
    """가짜 모드는 A의 fake_analyze()를 쓰므로 A의 규칙을 그대로 따른다."""
    r = send(client)
    assert r.json()["risk_level"] == "HIGH"
    validate_result(contract_part(r.json()))


# --- 프론트가 화면에 쓰는 필드 -------------------------------------------


def test_ui_fields_repeat_the_result_in_the_shape_the_screen_uses(client, real):
    real(lambda t, i: result("HIGH", "FAMILY_IMPERSONATION", "MONEY_REQUEST"))
    body = send(client).json()
    assert body["level"] == "high"
    assert body["notifyFamily"] is True
    # 가족에게 간 알림과 같은 문장이어야 화면과 알림이 어긋나지 않는다.
    assert body["alertType"] == alerts(client)[0]["message"]
    assert 70 <= body["score"] <= 99
    first = body["reasons"][0]
    assert first["label"] == REASON_LABEL[RiskType.FAMILY_IMPERSONATION]
    assert first["why"] == REASON_WHY[RiskType.FAMILY_IMPERSONATION]
    assert set(first) == {"type", "evidence", "label", "why"}


@pytest.mark.parametrize(
    "level,expected", [("LOW", "low"), ("CAUTION", "caution"), ("HIGH", "high")]
)
def test_level_is_the_same_judgement_in_lower_case(client, monkeypatch, level, expected):
    monkeypatch.setenv("ANALYZER_FAKE_LEVEL", level)
    body = send(client).json()
    assert body["level"] == expected
    assert body["notifyFamily"] is (level == "HIGH")
    assert (body["alertType"] is None) is (level != "HIGH")


def test_every_risk_type_has_a_label_and_a_reason_to_show():
    """유형이 늘면 화면 문구도 함께 늘어야 한다. 빠지면 결과 조회가 500이 된다."""
    assert set(REASON_LABEL) == set(RiskType)
    assert set(REASON_WHY) == set(RiskType)


def test_merge_order_follows_a_priority_list():
    """근거를 합칠 때 쓰는 순서가 A의 순서와 어긋나면 알림 유형이 달라진다."""
    from app.schemas import REASON_PRIORITY as B_PRIORITY

    assert [t.value for t in B_PRIORITY] == sorted(REASON_PRIORITY, key=REASON_PRIORITY.get)


@pytest.mark.parametrize("level", ["LOW", "CAUTION"])
def test_lower_levels_do_not_alert(client, monkeypatch, level):
    monkeypatch.setenv("ANALYZER_FAKE_LEVEL", level)
    assert send(client).json()["risk_level"] == level
    assert alerts(client) == []


def test_alert_message_uses_a_wording(client, real):
    real(lambda t, i: result("HIGH", "FRAUD_ACCOUNT"))
    send(client)
    real(lambda t, i: result("HIGH"))
    send(client)
    messages = [a["message"] for a in alerts(client)]
    assert messages == [ALERT_TEXT_UNKNOWN, "사기 이력이 있는 계좌가 발견됐습니다"]
    assert set(ALERT_TEXT) == set(RiskType)  # 유형이 늘면 문구도 함께


def test_original_text_image_and_evidence_never_stored(client, real):
    real(lambda text, image: result("HIGH", "MONEY_REQUEST"))
    image = PNG + SECRET.encode()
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
    assert send(client).json()["risk_level"] == "HIGH"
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


def test_warmup_runs_once_at_startup(tmp_path, monkeypatch, real):
    calls = []
    real(lambda t, i: result("LOW"), warmup=lambda: calls.append(1))
    monkeypatch.setattr(config, "DATABASE_PATH", str(tmp_path / "w.db"))
    with TestClient(app) as c:
        assert calls == [1]
        send(c)
        send(c)
    assert calls == [1]


def test_failing_warmup_does_not_stop_the_server(tmp_path, monkeypatch, real):
    def broken():
        raise RuntimeError("gateway down")

    real(lambda t, i: result("LOW"), warmup=broken)
    monkeypatch.setattr(config, "DATABASE_PATH", str(tmp_path / "w.db"))
    with TestClient(app) as c:
        assert c.get("/health").status_code == 200


def boom(text, image):
    raise RuntimeError(f"api down: {text}")


@pytest.mark.parametrize("sample", DEMO_SAMPLES, ids=lambda s: s["name"])
def test_saved_demo_results_follow_a_rules(sample):
    """저장된 결과도 실제 분석 결과와 같은 순서·문구여야 한다."""
    validate_result({**sample["result"], "detected_at": now_kst().isoformat()})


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
    r = send(client, DEMO["text"], files={"image": ("a.png", PNG + b"other", "image/png")})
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


@pytest.mark.parametrize(
    "data",
    [
        PNG + b"x",
        JPEG + b"x",
        b"GIF89a" + b"x",
        b"RIFF\x00\x00\x00\x00WEBP" + b"x",
    ],
    ids=["png", "jpeg", "gif", "webp"],
)
def test_formats_a_can_read_are_accepted(client, data):
    r = client.post("/api/analyze", files={"image": ("a", data, "application/octet-stream")})
    assert r.status_code == 200


def test_formats_a_cannot_read_are_rejected_before_analysis(client, real):
    called = []
    real(lambda t, i: called.append(1) or result("LOW"))
    heic = b"\x00\x00\x00\x18ftypheic" + b"x"
    r = client.post("/api/analyze", files={"image": ("a.heic", heic, "image/heic")})
    assert r.status_code == 415
    assert called == []


# --- 사진 여러 장 (프론트는 images로 보낸다) -----------------------------


def images(*payloads, field="images"):
    return [(field, (f"{i}.png", data, "image/png")) for i, data in enumerate(payloads)]


def test_frontend_field_name_images_is_accepted(client, real):
    """프론트는 사진 칸 이름을 images로 보낸다. 받지 못하면 422로 떨어진다."""
    seen = []
    real(lambda t, i: seen.append(i) or result("HIGH", "MONEY_REQUEST"))
    r = client.post("/api/analyze", files=images(PNG + b"one"))
    assert r.status_code == 200
    assert seen == [PNG + b"one"]


def test_every_image_is_analyzed_not_just_the_first(client, real):
    """두 번째 사진에만 적힌 사기 계좌를 놓치면 안 된다."""

    def analyze(text, image):
        if image == PNG + b"account":
            return result("HIGH", "FRAUD_ACCOUNT")
        return {"risk_level": "LOW", "reasons": [], "actions": ["위험 신호를 찾지 못했어요"]}

    real(analyze)
    r = client.post("/api/analyze", files=images(PNG + b"plain", PNG + b"account"))
    body = r.json()
    assert body["risk_level"] == "HIGH"
    assert [x["type"] for x in body["reasons"]] == ["FRAUD_ACCOUNT"]
    # LOW였던 사진의 "위험 신호를 찾지 못했어요"가 남으면 반대로 안심시킨다.
    assert body["actions"] == ["멈추세요"]
    assert [a["risk_type"] for a in alerts(client)] == ["FRAUD_ACCOUNT"]


def test_merged_reasons_keep_a_order_and_do_not_repeat(client, real):
    def analyze(text, image):
        if image == PNG + b"second":
            return result("HIGH", "MONEY_REQUEST", "FRAUD_PHONE")
        return result("HIGH", "MONEY_REQUEST")

    real(analyze)
    body = client.post("/api/analyze", files=images(PNG + b"first", PNG + b"second")).json()
    assert [x["type"] for x in body["reasons"]] == ["FRAUD_PHONE", "MONEY_REQUEST"]
    assert body["actions"] == ["멈추세요"]


def test_all_images_low_stays_low_without_reasons(client, real):
    real(lambda t, i: {"risk_level": "LOW", "reasons": [], "actions": ["다시 확인하세요"]})
    body = client.post("/api/analyze", files=images(PNG + b"a", PNG + b"b")).json()
    assert body["risk_level"] == "LOW"
    assert body["reasons"] == []
    assert body["actions"] == ["다시 확인하세요"]
    assert alerts(client) == []


def test_images_and_image_can_arrive_together(client, real):
    seen = []
    real(lambda t, i: seen.append(i) or result("HIGH", "MONEY_REQUEST"))
    files = images(PNG + b"b") + [("image", ("a.png", PNG + b"a", "image/png"))]
    assert client.post("/api/analyze", files=files).status_code == 200
    assert sorted(seen) == sorted([PNG + b"a", PNG + b"b"])


def test_too_many_images_are_rejected_before_analysis(client, real):
    called = []
    real(lambda t, i: called.append(1) or result("LOW"))
    too_many = images(*[PNG + bytes([n]) for n in range(config.MAX_IMAGES + 1)])
    r = client.post("/api/analyze", files=too_many)
    assert r.status_code == 413
    assert called == []


def test_one_unreadable_image_rejects_the_whole_request(client, real):
    called = []
    real(lambda t, i: called.append(1) or result("LOW"))
    heic = b"\x00\x00\x00\x18ftypheic"
    r = client.post("/api/analyze", files=images(PNG + b"ok", heic))
    assert r.status_code == 415
    assert called == []


def test_several_images_do_not_borrow_a_saved_demo_result(client, real):
    """저장된 데모는 사진 한 장까지다. 첫 장만 맞다고 보면 엉뚱한 결과가 나간다."""
    real(boom)
    r = client.post(
        "/api/analyze", data={"text": DEMO["text"]}, files=images(PNG + b"a", PNG + b"b")
    )
    assert r.status_code == 503


def test_input_checks(client):
    assert client.post("/api/analyze", data={"text": "   "}).status_code == 400
    assert client.post("/api/analyze").status_code == 400
    pdf = {"image": ("a.pdf", b"%PDF-1.7", "application/pdf")}
    assert client.post("/api/analyze", files=pdf).status_code == 415
    big = {"image": ("a.png", PNG + b"x" * config.MAX_IMAGE_BYTES, "image/png")}
    assert client.post("/api/analyze", files=big).status_code == 413
    assert send(client, "가" * (config.MAX_TEXT_LENGTH + 1)).status_code == 413
    assert client.post("/api/analyze", data={"text": "a", "user_id": 99}).status_code == 404
    assert client.get("/api/alerts", params={"guardian_id": 99}).status_code == 404


def test_image_only_and_newest_alert_first(client, real):
    def analyze(t, i):
        return result("HIGH", "FRAUD_ACCOUNT") if i == JPEG + b"img" else result("HIGH", "MONEY_REQUEST")

    real(analyze)
    send(client)
    client.post("/api/analyze", files={"image": ("a.jpg", JPEG + b"img", "image/jpeg")})
    assert [a["risk_type"] for a in alerts(client)] == ["FRAUD_ACCOUNT", "MONEY_REQUEST"]


# --- 문자·메신저 자동 확인(모니터링) 동의 ---------------------------------


def monitoring(client, enabled, user_id=1):
    return client.put(f"/api/users/{user_id}/monitoring", json={"enabled": enabled})


def send_auto(client, text=SCAM):
    return client.post("/api/analyze", data={"text": text, "source": "auto"})


def test_demo_parent_starts_with_monitoring_on(client):
    r = client.get("/api/users/1")
    assert r.status_code == 200
    assert r.json() == {"id": 1, "name": "어머니", "phone": "010-0000-0001", "monitoring_enabled": True}


def test_auto_message_is_analyzed_when_monitoring_is_on(client):
    r = send_auto(client)
    assert r.status_code == 200
    assert r.json()["risk_level"] == "HIGH"
    assert len(alerts(client)) == 1


def test_auto_message_is_never_sent_out_when_monitoring_is_off(client, real):
    called = []
    real(lambda t, i: called.append(1) or result("HIGH", "MONEY_REQUEST"))
    assert monitoring(client, False).json()["monitoring_enabled"] is False
    r = send_auto(client)
    assert r.status_code == 403
    assert called == []
    assert alerts(client) == []
    conn = sqlite3.connect(config.DATABASE_PATH)
    assert conn.execute("SELECT COUNT(*) FROM analyses").fetchone()[0] == 0
    conn.close()


def test_manual_share_works_even_when_monitoring_is_off(client):
    monitoring(client, False)
    assert send(client).status_code == 200
    assert client.post("/api/analyze", data={"text": SCAM, "source": "manual"}).status_code == 200


def test_monitoring_choice_survives_restart(client):
    monitoring(client, False)
    with TestClient(app) as restarted:
        assert restarted.get("/api/users/1").json()["monitoring_enabled"] is False
        assert send_auto(restarted).status_code == 403
    monitoring(client, True)
    assert send_auto(client).status_code == 200


def test_monitoring_input_checks(client):
    assert client.post("/api/analyze", data={"text": SCAM, "source": "spy"}).status_code == 422
    assert client.get("/api/users/99").status_code == 404
    assert monitoring(client, True, user_id=99).status_code == 404
    assert client.put("/api/users/1/monitoring", json={}).status_code == 422


def test_old_database_file_gets_monitoring_column(tmp_path, monkeypatch):
    """모니터링 동의가 생기기 전에 만든 DB 파일도 그대로 켜진다."""
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        "CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL);"
        "INSERT INTO users VALUES (1, '어머니', '010-0000-0001');"
    )
    conn.close()
    monkeypatch.setattr(config, "DATABASE_PATH", str(path))
    monkeypatch.setattr(config, "ANALYZER_MODE", "fake")
    with TestClient(app) as c:
        assert c.get("/api/users/1").json()["monitoring_enabled"] is True
        monitoring(c, False)
    with TestClient(app) as c:
        assert c.get("/api/users/1").json()["monitoring_enabled"] is False


# --- 배포 설정 값 정리, 실패 이유 기록 ---------------------------------------


@pytest.mark.parametrize(
    "raw",
    ["key123", "key123\n", "  key123  ", "key123\r\n", '"key123"', "'key123'", ' "key123"\n'],
    ids=["clean", "newline", "spaces", "crlf", "double-quotes", "single-quotes", "mixed"],
)
def test_pasted_key_is_cleaned(monkeypatch, raw):
    monkeypatch.setenv("ANTHROPIC_API_KEY", raw)
    config.clean_env()
    import os

    assert os.environ["ANTHROPIC_API_KEY"] == "key123"


def test_missing_setting_stays_missing(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    config.clean_env()
    import os

    assert "LLM_API_KEY" not in os.environ


def test_failure_reason_is_logged_without_key_or_message(client, real, caplog):
    class AnalysisError(Exception):
        pass

    def fail(text, image):
        raise AnalysisError("모델 호출이 실패했습니다: Error code: 401 - bad key tgpt_sk_abc123secret")

    real(fail)
    assert send(client, SECRET).status_code == 503
    assert "Error code: 401" in caplog.text
    assert "tgpt_sk_(숨김)" in caplog.text
    assert "abc123secret" not in caplog.text
    assert SECRET not in caplog.text


def test_other_errors_log_only_their_kind(client, real, caplog):
    real(boom)
    send(client, SECRET)
    assert "분석 실패: RuntimeError" in caplog.text
    assert "api down" not in caplog.text
