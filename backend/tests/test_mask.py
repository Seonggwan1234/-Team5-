import pytest

from analyzer.extract import extract
from analyzer.mask import PLACEHOLDER, leaks, mask_text


@pytest.mark.parametrize(
    "text,expected",
    [
        ("010-1234-5678로 연락해", "[전화]로 연락해"),
        ("계좌 000-0000-0001-01", "계좌 [계좌]"),
        ("주민번호 900101-1234567", "주민번호 [주민번호]"),
        ("조회 http://nhis-refund.example/a", "조회 [링크]"),
    ],
)
def test_identifiers_are_replaced(text, expected):
    assert mask_text(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("입금주 김철수", "입금주 [이름]"),
        ("입금주는 홍길동 입니다", "입금주는 [이름] 입니다"),
        ("예금주: 박영희", "예금주: [이름]"),
        # The honorific is inside the 2-4 syllable window, so it is masked too.
        ("받는분 최영수님", "받는분 [이름]"),
        ("이름 이민수 보내주세요", "이름 [이름] 보내주세요"),
    ],
)
def test_name_after_a_label_is_replaced(text, expected):
    assert mask_text(text) == expected


def test_particle_does_not_eat_the_first_syllable_of_the_name():
    # "이름 이민수": the 이 belongs to the name, not to the particle.
    assert "민수" not in mask_text("이름 이민수")


def test_name_without_a_label_survives():
    # Documented limit: a regex cannot find a bare name in a sentence.
    assert mask_text("철수가 전화했어") == "철수가 전화했어"


def test_nothing_sensitive_is_left_behind():
    text = (
        "엄마 나 폰 고장나서 010-1234-5678로 연락해. "
        "입금주 김철수, 가상은행 000-0000-0001-01로 보내고 "
        "http://bank-secure.example 에서 900101-1234567 입력해"
    )
    masked = mask_text(text)
    assert leaks(masked) == []
    for digit in "0123456789":
        assert digit not in masked


def test_masking_reuses_the_spans_from_extract():
    text = "계좌 000-0000-0001-01 전화 010-1234-5678"
    found = extract(text)
    assert mask_text(text, found) == "계좌 [계좌] 전화 [전화]"


def test_placeholder_is_not_masked_again():
    once = mask_text("전화 010-1234-5678")
    assert mask_text(once) == once


def test_every_span_kind_has_a_placeholder():
    text = "입금주 김철수 010-1234-5678 000-0000-0001-01 900101-1234567 http://a.example"
    found = extract(text)
    for _, _, kind in found.spans:
        assert kind in PLACEHOLDER


def test_empty_input():
    assert mask_text(None) == ""
    assert mask_text("") == ""
