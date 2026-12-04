"""Blanks identifiers before the text leaves the process.

Only masked text goes to the external LLM. Masking runs AFTER the fraud-list
and official-contact checks, because those need the real digits.

Name masking is not complete and is not meant to be: a regex can only catch a
name that sits right after a label such as "입금주" or "받는분". A bare name in
the middle of a sentence stays. SCHEMA.md says so, and the demo script should
not claim otherwise.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from .extract import Extracted, extract

PLACEHOLDER: Dict[str, str] = {
    "rrn": "[주민번호]",
    "account": "[계좌]",
    "phone": "[전화]",
    "url": "[링크]",
    "name": "[이름]",
}

# Labels that a name follows in a transfer or delivery message.
NAME_LABELS = (
    "입금주", "예금주", "수취인", "수신인", "받는분", "받는 분", "받으실분",
    "보내는분", "보내는 분", "송금인", "성명", "이름", "고객명", "수령인",
)

# Label, optional punctuation or particle, then 2-4 Hangul syllables.
# A particle only counts when whitespace follows it, otherwise "이름 이민수"
# would read the name's own first syllable as the particle 이 and mask "민수".
NAME_RE = re.compile(
    r"(?P<label>" + "|".join(NAME_LABELS) + r")"
    r"(?P<gap>\s*(?:[:：]|(?:은|는|이|가|님)(?=\s))?\s*)"
    r"(?P<name>[가-힣]{2,4})(?![가-힣])"
)


def mask_text(text: Optional[str], found: Optional[Extracted] = None) -> str:
    """Return `text` with identifiers replaced by placeholders.

    Pass the `Extracted` from the earlier extract() call so the same spans are
    reused; otherwise masking would have to search again and could disagree
    with what was compared against the fraud lists.
    """
    if not text:
        return ""
    if found is None:
        found = extract(text)

    spans: List[Tuple[int, int, str]] = list(found.spans)

    for match in NAME_RE.finditer(text):
        start, end = match.span("name")
        if any(start < s_end and s_start < end for s_start, s_end, _ in spans):
            continue
        spans.append((start, end, "name"))

    # Rebuild back to front so earlier spans keep their offsets.
    out = text
    for start, end, kind in sorted(spans, reverse=True):
        out = out[:start] + PLACEHOLDER[kind] + out[end:]
    return out


def leaks(masked: str) -> List[str]:
    """Identifiers still visible in `masked`. Should always be empty.

    Used by the tests and by a guard before the LLM call, so a regex gap never
    turns into a number leaving the process.
    """
    found = extract(masked)
    return found.phones + found.accounts + found.rrns + found.urls
