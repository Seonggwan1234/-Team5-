"""Checks samples.json is well formed. No network, no model calls.

The scored run lives in tools/run_samples.py, which costs money; this only
guards the file the run reads, so a typo there fails in CI rather than during
the demo.
"""
import json
from pathlib import Path

import pytest

SAMPLES = Path(__file__).resolve().parent / "samples.json"
DATA = json.loads(SAMPLES.read_text(encoding="utf-8"))

GROUPS = ("scam", "legit")


def test_both_groups_are_big_enough_to_mean_something():
    # Ten was the number the task list asked for. Samples get added when a
    # real case shows a gap, so the check is a floor, not a count.
    for group in GROUPS:
        assert len(DATA[group]) >= 10, group


def test_some_legit_messages_carry_a_shortened_link():
    # A shortened link is a SUSPICIOUS_LINK reason on its own. Without legit
    # messages that use one, the false-positive number means nothing: real
    # 예약·요금·도서관 안내 문자가 단축 주소를 쓴다.
    from analyzer.extract import extract

    shortened = [s for s in DATA["legit"] if extract(s["text"]).shortened_urls]
    assert len(shortened) >= 5


@pytest.mark.parametrize("group", GROUPS)
def test_every_sample_has_the_fields_the_runner_needs(group):
    for sample in DATA[group]:
        assert set(sample) == {"id", "category", "note", "text"}, sample.get("id")
        for field in ("id", "category", "note", "text"):
            assert sample[field].strip(), f"{sample.get('id')}.{field}"


def test_ids_are_unique():
    ids = [s["id"] for group in GROUPS for s in DATA[group]]
    assert len(ids) == len(set(ids))


def test_scam_covers_more_than_one_category():
    categories = {s["category"] for s in DATA["scam"]}
    # Family, institution and delivery all have to appear, per the task list.
    assert {"family", "institution", "delivery"} <= categories


def test_some_scam_samples_do_not_rely_on_the_mock_lists():
    """At least a few have to be caught by judgement alone.

    If every scam sample carried a mock fraud account, the run would only prove
    that string matching works.
    """
    from analyzer.extract import digits_only, extract, host_of
    from analyzer.verify import load_lists

    lists = load_lists()
    clean = 0
    for sample in DATA["scam"]:
        found = extract(sample["text"])
        hits = any(digits_only(a) in lists["accounts"] for a in found.accounts)
        hits = hits or any(digits_only(p) in lists["phones"] for p in found.phones)
        hits = hits or any(host_of(u) in lists["blocked"] for u in found.urls)
        if not hits:
            clean += 1
    assert clean >= 3, f"목록에 안 걸리는 사기 샘플이 {clean}건뿐입니다"


def test_legit_samples_carry_no_fraud_list_hits():
    """A normal sample that matches a mock list would be a broken sample."""
    from analyzer.extract import digits_only, extract, host_of
    from analyzer.verify import load_lists

    lists = load_lists()
    for sample in DATA["legit"]:
        found = extract(sample["text"])
        assert not any(digits_only(a) in lists["accounts"] for a in found.accounts), sample["id"]
        assert not any(digits_only(p) in lists["phones"] for p in found.phones), sample["id"]
        assert not any(host_of(u) in lists["blocked"] for u in found.urls), sample["id"]


def test_legit_institution_samples_use_official_domains():
    """The point of these samples: a real notice must not read as impersonation."""
    from analyzer.extract import extract, host_of
    from analyzer.verify import find_institution

    for sample in DATA["legit"]:
        found = extract(sample["text"])
        if not found.urls:
            continue
        institution = find_institution(sample["text"])
        if institution is None:
            continue
        hosts = [host_of(u) for u in found.urls]
        assert any(institution.owns(h) for h in hosts), f"{sample['id']}: {hosts}"
