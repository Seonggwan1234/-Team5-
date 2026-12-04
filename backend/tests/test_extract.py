import pytest

from analyzer.extract import Extracted, digits_only, extract, host_of, is_shortened


@pytest.mark.parametrize(
    "text,expected",
    [
        ("010-1234-5678로 연락해", ["010-1234-5678"]),
        ("01012345678 입니다", ["01012345678"]),
        ("02-123-4567 사무실", ["02-123-4567"]),
        ("문의 1577-1000", ["1577-1000"]),
        ("031 123 4567", ["031 123 4567"]),
    ],
)
def test_phone_is_found_even_before_a_hangul_particle(text, expected):
    assert extract(text).phones == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("가상은행 000-0000-0001-01로 보내줘", ["000-0000-0001-01"]),
        ("국민은행 123456-78-901234 입금", ["123456-78-901234"]),
        ("계좌 1002345678901", ["1002345678901"]),
    ],
)
def test_account_is_found(text, expected):
    assert extract(text).accounts == expected


@pytest.mark.parametrize(
    "text",
    [
        "가격은 1,500원입니다",
        "2026-12-04 까지입니다",
        "오늘 저녁 7시 동창회",
        "주문번호 12-34 확인",
    ],
)
def test_prices_and_dates_are_not_accounts(text):
    found = extract(text)
    assert found.accounts == []
    assert found.phones == []


def test_phone_wins_over_account_on_the_same_digits():
    # Both patterns can match 11 digits in groups; the phone is the narrower one.
    found = extract("010-1234-5678")
    assert found.phones == ["010-1234-5678"]
    assert found.accounts == []


def test_rrn_is_found():
    assert extract("주민번호 900101-1234567 보냈어요").rrns == ["900101-1234567"]


def test_invalid_rrn_month_is_not_matched():
    assert extract("991301-1234567").rrns == []


@pytest.mark.parametrize(
    "text,expected",
    [
        ("조회 http://nhis-refund.example/a 하세요", ["http://nhis-refund.example/a"]),
        ("www.bank-secure.example 접속", ["www.bank-secure.example"]),
        ("주소는 parcel-check.example 입니다", ["parcel-check.example"]),
    ],
)
def test_url_is_found(text, expected):
    assert extract(text).urls == expected


def test_trailing_punctuation_is_not_part_of_the_url():
    assert extract("여기로 http://a.example/b. 접속").urls == ["http://a.example/b"]


def test_filenames_are_not_urls():
    assert extract("사진 image.jpg 첨부했어요").urls == []


def test_digits_inside_a_url_are_not_read_as_an_account():
    found = extract("http://a.example/1002345678901")
    assert found.urls == ["http://a.example/1002345678901"]
    assert found.accounts == []


@pytest.mark.parametrize("url", ["https://bit.ly/3xYz", "http://me2.do/abc", "https://han.gl/x1"])
def test_shorteners_are_flagged(url):
    assert is_shortened(url)
    assert extract(f"확인 {url}").shortened_urls == [url]


def test_a_normal_long_url_is_not_a_shortener():
    assert not is_shortened("https://www.nhis.or.kr/notice/view?id=12345")


def test_host_of_strips_scheme_port_and_path():
    assert host_of("https://WWW.Example.KR:8080/a/b?c=1") == "www.example.kr"


def test_digits_only():
    assert digits_only("000-0000-0001-01") == "0000000000101"


def test_empty_input_is_empty_result():
    found = extract(None)
    assert not found.has_any()
    assert found.spans == []


# --- merging two findings ---------------------------------------------------

def test_merged_with_unions_both_sides():
    from_text = extract("가상은행 000-0000-0001-01 그리고 010-0000-1111")
    from_image = Extracted.from_lists(urls=["https://bit.ly/3xQw9Zk"])
    merged = from_image.merged_with(from_text)
    assert merged.accounts == from_text.accounts
    assert merged.phones == from_text.phones
    assert merged.urls == ["https://bit.ly/3xQw9Zk"]
    assert merged.shortened_urls == ["https://bit.ly/3xQw9Zk"]


def test_merged_with_drops_duplicates_and_keeps_order():
    a = Extracted.from_lists(accounts=["111-11", "222-22"])
    b = Extracted.from_lists(accounts=["222-22", "333-33"])
    assert a.merged_with(b).accounts == ["111-11", "222-22", "333-33"]


def test_merged_with_leaves_the_sources_alone():
    a = Extracted.from_lists(phones=["010-0000-1111"])
    b = Extracted.from_lists(phones=["010-0000-2222"])
    a.merged_with(b)
    assert a.phones == ["010-0000-1111"]
    assert b.phones == ["010-0000-2222"]
