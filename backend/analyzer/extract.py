"""Pulls phone numbers, bank accounts, URLs and RRNs out of a message.

Runs before the official-contact check and before masking: once the digits are
replaced with [전화] or [계좌] there is nothing left to compare against the
fraud lists.

Every match keeps its character span, so mask.py can blank exactly these
places without a second search and without masking inside an earlier mask.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# Hangul counts as a word character, so \b does not fire between a digit and
# the particle in "5678로". These guards use "not another digit or hyphen"
# instead, which is what actually separates one number from the next.
_NUM_START = r"(?<![\d-])"
_NUM_END = r"(?![\d-])"

# Resident registration number: 6 digits, then 7 starting with 1-4 or 9.
RRN_RE = re.compile(
    _NUM_START + r"\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\s*-\s*[1-49]\d{6}" + _NUM_END
)

# Mobile, landline and 4+4 representative numbers such as 1577-1000.
PHONE_RES: Tuple[re.Pattern, ...] = (
    re.compile(_NUM_START + r"01[016789][-. ]?\d{3,4}[-. ]?\d{4}" + _NUM_END),
    re.compile(_NUM_START + r"0(?:2|[3-6]\d)[-. ]?\d{3,4}[-. ]?\d{4}" + _NUM_END),
    re.compile(_NUM_START + r"1[3-9]\d{2}[-. ]?\d{4}" + _NUM_END),
)

# Bank accounts: hyphen-separated groups, or a long run of digits. Phone
# numbers are matched first, so what reaches these patterns is not a phone.
ACCOUNT_RES: Tuple[re.Pattern, ...] = (
    re.compile(_NUM_START + r"\d{2,6}(?:-\d{2,6}){1,4}" + _NUM_END),
    re.compile(_NUM_START + r"\d{10,16}" + _NUM_END),
)

# Korean bank accounts run 10-16 digits. Below that it is a date or a price.
ACCOUNT_MIN_DIGITS = 10
ACCOUNT_MAX_DIGITS = 16

URL_RES: Tuple[re.Pattern, ...] = (
    re.compile(r"https?://[^\s<>\"'()\[\]]+", re.IGNORECASE),
    re.compile(r"\bwww\.[a-z0-9][a-z0-9.-]*\.[a-z]{2,}(?:/[^\s<>\"'()\[\]]*)?", re.IGNORECASE),
    # Bare domain, only for TLDs we expect in Korean scam messages.
    re.compile(
        r"\b[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*"
        r"\.(?:kr|com|net|org|info|biz|io|me|ly|gl|la|cc|xyz|top|shop|site|link|example)"
        r"(?:/[^\s<>\"'()\[\]]*)?",
        re.IGNORECASE,
    ),
)

# Hosts whose whole job is hiding the real destination.
SHORTENER_HOSTS = frozenset(
    {
        "bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "ow.ly", "buff.ly",
        "cutt.ly", "rb.gy", "shorturl.at", "tiny.cc", "rebrand.ly",
        "me2.do", "han.gl", "buly.kr", "vo.la", "url.kr", "abit.ly", "kko.to",
        "naver.me", "kakao.to", "to.ly", "x.gd",
    }
)

# A bare word with a dot is often a filename or a sentence end, not a link.
_NOT_A_HOST = re.compile(r"^(?:\d+\.\d+|[a-z]+\.(?:jpg|jpeg|png|gif|pdf|zip|apk|txt|hwp|xlsx?|docx?))$", re.IGNORECASE)


@dataclass
class Extracted:
    """What the message contained, plus where each item was found."""

    phones: List[str] = field(default_factory=list)
    accounts: List[str] = field(default_factory=list)
    urls: List[str] = field(default_factory=list)
    rrns: List[str] = field(default_factory=list)
    shortened_urls: List[str] = field(default_factory=list)
    # (start, end, kind) with kind in {"rrn", "account", "phone", "url"}
    spans: List[Tuple[int, int, str]] = field(default_factory=list)

    def has_any(self) -> bool:
        return bool(self.phones or self.accounts or self.urls or self.rrns)

    @classmethod
    def from_lists(
        cls,
        phones: Optional[List[str]] = None,
        accounts: Optional[List[str]] = None,
        urls: Optional[List[str]] = None,
    ) -> "Extracted":
        """Build a result from identifiers someone else read off an image.

        There are no spans: these were never located in a string, so there is
        nothing for mask.py to blank. The image went out unmasked either way.
        """
        found = cls(
            phones=list(phones or []),
            accounts=list(accounts or []),
            urls=list(urls or []),
        )
        found.shortened_urls = [u for u in found.urls if is_shortened(u)]
        return found

    def merged_with(self, other: "Extracted") -> "Extracted":
        """Union of two findings - what the text said and what an image showed.

        A message can carry an account in its text and another in a screenshot;
        both have to reach the fraud lists. Order is preserved and duplicates
        are dropped.

        Spans are left out. They index into one particular string, and by the
        time two findings are merged the masking that uses them has already
        run.
        """

        def union(left: List[str], right: List[str]) -> List[str]:
            seen, out = set(), []
            for value in (*left, *right):
                if value not in seen:
                    seen.add(value)
                    out.append(value)
            return out

        return Extracted(
            phones=union(self.phones, other.phones),
            accounts=union(self.accounts, other.accounts),
            urls=union(self.urls, other.urls),
            rrns=union(self.rrns, other.rrns),
            shortened_urls=union(self.shortened_urls, other.shortened_urls),
        )

    def as_dict(self) -> Dict[str, List[str]]:
        return {
            "phones": self.phones,
            "accounts": self.accounts,
            "urls": self.urls,
            "rrns": self.rrns,
            "shortened_urls": self.shortened_urls,
        }


def digits_only(value: str) -> str:
    return re.sub(r"\D", "", value)


def host_of(url: str) -> str:
    """Lowercase host without scheme, port, credentials or trailing dot."""
    host = re.sub(r"^[a-z]+://", "", url.strip(), flags=re.IGNORECASE)
    host = host.split("/")[0].split("?")[0].split("#")[0]
    host = host.rsplit("@", 1)[-1].split(":")[0]
    return host.lower().rstrip(".")


def is_shortened(url: str) -> bool:
    host = host_of(url)
    if host in SHORTENER_HOSTS:
        return True
    # A very short host with a very short path is a shortener in practice.
    path = url.split(host, 1)[-1].lstrip("/") if host in url else ""
    return len(host) <= 7 and 1 <= len(path.strip("/")) <= 8


def _overlaps(taken: List[Tuple[int, int, str]], start: int, end: int) -> bool:
    return any(start < t_end and t_start < end for t_start, t_end, _ in taken)


def extract(text: str | None) -> Extracted:
    """Find every identifier in `text`, longest and most specific kind first.

    URLs come first so that digits inside a link are not read as an account.
    Phone numbers come before accounts: both are 10-11 digits in groups, but a
    phone number has a known prefix (01x, 0x, 1xxx), so it is the narrower
    match and has to win.
    """
    result = Extracted()
    if not text:
        return result

    taken: List[Tuple[int, int, str]] = []

    for pattern in URL_RES:
        for match in pattern.finditer(text):
            value = match.group(0).rstrip(".,!?)]}'\"")
            if _NOT_A_HOST.match(value) or not value:
                continue
            end = match.start() + len(value)
            if _overlaps(taken, match.start(), end):
                continue
            taken.append((match.start(), end, "url"))
            if value not in result.urls:
                result.urls.append(value)
            if is_shortened(value) and value not in result.shortened_urls:
                result.shortened_urls.append(value)

    for kind, patterns in (
        ("rrn", (RRN_RE,)),
        ("phone", PHONE_RES),
        ("account", ACCOUNT_RES),
    ):
        bucket = getattr(result, {"rrn": "rrns", "account": "accounts", "phone": "phones"}[kind])
        for pattern in patterns:
            for match in pattern.finditer(text):
                value = match.group(0)
                if kind == "account" and not (
                    ACCOUNT_MIN_DIGITS <= len(digits_only(value)) <= ACCOUNT_MAX_DIGITS
                ):
                    continue
                if _overlaps(taken, match.start(), match.end()):
                    continue
                taken.append((match.start(), match.end(), kind))
                if value not in bucket:
                    bucket.append(value)

    result.spans = sorted(taken)
    return result
