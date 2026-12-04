from analyzer.contract import build_result
from analyzer.extract import extract
from analyzer.verify import find_institution, load_lists, verify


def run(text):
    found = extract(text)
    return verify(found, text)


def types(result):
    return [r["type"] for r in result.reasons]


def test_fraud_account_is_matched_regardless_of_hyphens():
    assert types(run("가상은행 000-0000-0001-01로 보내줘")) == ["FRAUD_ACCOUNT"]
    assert types(run("계좌 0000000000101 로 보내줘")) == ["FRAUD_ACCOUNT"]


def test_fraud_phone_is_matched():
    assert types(run("010-0000-1111로 전화해")) == ["FRAUD_PHONE"]


def test_blocked_url_is_matched():
    assert types(run("조회 http://nhis-refund.example/a")) == ["MALICIOUS_URL"]


def test_blocked_url_matches_subdomains_only():
    assert "MALICIOUS_URL" in types(run("http://pay.nhis-refund.example/a"))
    assert "MALICIOUS_URL" not in types(run("http://nhis-refund.example.co/a"))


def test_clean_message_has_no_reasons():
    assert run("오늘 저녁 7시에 동창회 모임 장소는 시청역입니다").reasons == []


def test_institution_is_found_by_alias():
    assert find_institution("[건강보험] 환급금 안내").name == "국민건강보험공단"


def test_longest_mention_wins():
    assert find_institution("국민건강보험공단 건강보험 안내").name == "국민건강보험공단"


def test_official_domain_is_accepted():
    result = run("[국민건강보험공단] 안내 https://www.nhis.or.kr/a")
    assert "INSTITUTION_IMPERSONATION" not in types(result)


def test_wrong_domain_is_impersonation():
    result = run("[국민건강보험공단] 환급금 https://nhis-refund.example/a")
    assert "INSTITUTION_IMPERSONATION" in types(result)


def test_wrong_phone_is_impersonation():
    result = run("[경찰청] 출석 요구입니다. 010-5555-6666으로 연락하세요")
    assert "INSTITUTION_IMPERSONATION" in types(result)


def test_official_phone_is_accepted():
    result = run("[금융감독원] 안내입니다. 1332로 문의하세요")
    assert "INSTITUTION_IMPERSONATION" not in types(result)


def test_institution_without_a_number_or_link_is_not_flagged():
    result = run("[국민건강보험공단] 건강검진 안내입니다")
    assert result.reasons == []
    assert result.institution is not None


def test_verified_institution_gives_the_number_to_call():
    result = run("[경찰청] 출석 요구입니다. 010-5555-6666으로 연락하세요")
    advice = build_result(result.reasons, institution=result.institution_for_action())
    assert "112" in advice["actions"][0]


def test_verified_institution_gives_its_number():
    result = run("[국민건강보험공단] 환급금 https://nhis-refund.example/a")
    advice = build_result(result.reasons, institution=result.institution_for_action())
    assert "1577-1000" in " ".join(advice["actions"])


def test_unverified_institution_never_prints_a_number():
    """Built here rather than read from the data file.

    Every shipped entry is confirmed now, so this would stop testing anything
    if it depended on one of them staying unconfirmed.
    """
    from analyzer.verify import Institution, VerifyResult

    unconfirmed = Institution(
        name="확인안된기관",
        phone="1588-0000",
        domains=["unconfirmed.example"],
        verified=False,
    )
    result = VerifyResult(
        reasons=[{"type": "INSTITUTION_IMPERSONATION", "evidence": "주소가 공식 주소와 달라요"}],
        institution=unconfirmed,
    )
    advice = build_result(result.reasons, institution=result.institution_for_action())
    text = " ".join(advice["actions"])
    assert "1588-0000" not in text
    assert "공식 홈페이지" in text


def test_every_official_number_records_where_it_was_checked():
    import json
    from pathlib import Path

    from analyzer.verify import DATA_PATH

    raw = json.loads(Path(DATA_PATH).read_text(encoding="utf-8"))
    for entry in raw["official_phones"]:
        if entry["verified"]:
            assert entry.get("source", "").startswith("http"), entry["institution"]


def test_shortened_url_is_a_reason_on_its_own():
    # Real cases: 부고·청첩장 사칭은 돈도 기관도 내세우지 않고 링크만 보낸다.
    result = run("확인 https://bit.ly/3xYz")
    assert [r["type"] for r in result.reasons] == ["SUSPICIOUS_LINK"]
    assert result.shortened_url_seen is True


def test_a_plain_url_is_not_a_suspicious_link():
    result = run("확인 https://www.nhis.or.kr/notice")
    assert result.reasons == []
    assert result.shortened_url_seen is False


def test_a_blocked_shortened_url_draws_one_complaint_not_two():
    # The link is already on the blocked list; saying it twice wastes one of
    # the three reason slots.
    result = run("확인 http://nhis-refund.example/a")
    types = [r["type"] for r in result.reasons]
    assert "SUSPICIOUS_LINK" not in types


def test_every_official_entry_has_the_fields_verify_needs():
    for inst in load_lists()["institutions"]:
        assert inst.name and inst.phone and inst.domains
        assert isinstance(inst.verified, bool)
