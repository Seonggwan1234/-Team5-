"""Checks what was extracted against the fraud lists and official contacts.

Runs after extract() and before mask.py: these comparisons need the real
digits. Everything here is decided by code, not by the LLM, which is why each
reason it returns scores 4 - except the institution mismatch, which scores 2
because a name can be mentioned for innocent reasons.

Data lives in backend/data/mock_fraud.json. fraud_accounts, fraud_phones and
blocked_urls are made-up demo values. official_phones are real published
numbers, and an entry with verified=false has not been confirmed on the
institution's own homepage yet, so we never tell the user to call it.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

from .extract import Extracted, digits_only, host_of

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "mock_fraud.json"


@dataclass
class Institution:
    name: str
    phone: str
    domains: List[str]
    verified: bool
    aliases: List[str] = field(default_factory=list)

    @property
    def mentions(self) -> List[str]:
        return [self.name] + self.aliases

    def owns(self, host: str) -> bool:
        """True for any of its official domains, or a subdomain of one.

        An institution often runs more than one: 국세청 answers on both
        nts.go.kr and hometax.go.kr, and calling the second one an
        impersonation would be a false alarm on a real notice.
        """
        return any(_host_matches(host, domain) for domain in self.domains)


@dataclass
class VerifyResult:
    """Code-verified findings, ready to hand to build_result()."""

    reasons: List[Dict[str, str]] = field(default_factory=list)
    institution: Optional[Institution] = None
    # A shortened URL on its own does not score; it only strengthens evidence.
    shortened_url_seen: bool = False

    def institution_for_action(self) -> Optional[Dict[str, str]]:
        """What build_result() needs to write the "call this number" advice.

        Drops the number when it has not been confirmed on the official
        homepage, so the advice falls back to "look it up yourself". Sending an
        elderly user to a wrong number would be worse than no number at all.
        """
        if self.institution is None:
            return None
        if not self.institution.verified:
            return {"name": self.institution.name}
        return {"name": self.institution.name, "phone": self.institution.phone}


@lru_cache(maxsize=1)
def load_lists(path: str = "") -> Dict[str, object]:
    with open(path or DATA_PATH, encoding="utf-8") as f:
        raw = json.load(f)
    return {
        "accounts": {digits_only(a["number"]): a for a in raw["fraud_accounts"]},
        "phones": {digits_only(p["number"]): p for p in raw["fraud_phones"]},
        "blocked": frozenset(h.lower() for h in raw["blocked_urls"]),
        "institutions": [
            Institution(
                name=i["institution"],
                phone=i["number"],
                # "domains" is the list form; "domain" is the single-value form.
                domains=[d for d in (list(i.get("domains", [])) or [i.get("domain", "")]) if d],
                verified=bool(i.get("verified", False)),
                aliases=list(i.get("aliases", [])),
            )
            for i in raw["official_phones"]
        ],
    }


def _host_matches(host: str, known: str) -> bool:
    """True for the domain itself and for its subdomains, nothing else."""
    known = known.lower()
    return bool(known) and (host == known or host.endswith("." + known))


def find_institution(
    text: str, hints: Optional[List[str]] = None
) -> Optional[Institution]:
    """The institution the message claims to be, by name or common short form.

    Longest mention first, so "국민건강보험공단" wins over "건강보험".
    `hints` are institution names read off an image, where there is no message
    text to search.
    """
    haystack = " ".join([text or ""] + list(hints or []))
    if not haystack.strip():
        return None
    best: Optional[Institution] = None
    best_len = 0
    for inst in load_lists()["institutions"]:  # type: ignore[index]
        for mention in inst.mentions:
            if mention and mention in haystack and len(mention) > best_len:
                best, best_len = inst, len(mention)
    return best


def verify(
    found: Extracted,
    text: Optional[str],
    institution_hints: Optional[List[str]] = None,
) -> VerifyResult:
    """Compare the extracted identifiers with the lists. Code decides here.

    `institution_hints` carries institution names Claude read off an image,
    for the path where there is no message text to search.
    """
    lists = load_lists()
    result = VerifyResult(shortened_url_seen=bool(found.shortened_urls))

    for account in found.accounts:
        if digits_only(account) in lists["accounts"]:  # type: ignore[operator]
            result.reasons.append(
                {
                    "type": "FRAUD_ACCOUNT",
                    "evidence": "메시지에 적힌 계좌가 사기 신고 목록에 있어요",
                }
            )
            break

    for phone in found.phones:
        if digits_only(phone) in lists["phones"]:  # type: ignore[operator]
            result.reasons.append(
                {
                    "type": "FRAUD_PHONE",
                    "evidence": "메시지에 적힌 전화번호가 사기 신고 목록에 있어요",
                }
            )
            break

    for url in found.urls:
        host = host_of(url)
        if any(_host_matches(host, blocked) for blocked in lists["blocked"]):  # type: ignore[union-attr]
            result.reasons.append(
                {
                    "type": "MALICIOUS_URL",
                    "evidence": "메시지의 인터넷 주소가 차단 목록에 있어요",
                }
            )
            break

    # A shortener hides where the link goes, so neither the user nor this code
    # can check it. Worth saying only when the link is not already on the
    # blocked list: one link should not draw two complaints.
    if found.shortened_urls and not any(
        r["type"] == "MALICIOUS_URL" for r in result.reasons
    ):
        result.reasons.append(
            {
                "type": "SUSPICIOUS_LINK",
                "evidence": "주소를 줄여 놓아서 어디로 가는지 알 수 없어요",
            }
        )

    inst = find_institution(text or "", institution_hints)
    result.institution = inst
    if inst is None:
        return result

    # The message names an institution. If it also carries a number or a link,
    # those have to match the official ones.
    phone_mismatch = bool(found.phones) and not any(
        digits_only(p) == digits_only(inst.phone) for p in found.phones
    )
    hosts = [host_of(u) for u in found.urls]
    domain_mismatch = bool(hosts) and not any(inst.owns(h) for h in hosts)

    if domain_mismatch:
        result.reasons.append(
            {
                "type": "INSTITUTION_IMPERSONATION",
                "evidence": f"{inst.name}을 내세웠는데 주소가 공식 주소와 달라요",
            }
        )
    elif phone_mismatch:
        result.reasons.append(
            {
                "type": "INSTITUTION_IMPERSONATION",
                "evidence": f"{inst.name}을 내세웠는데 번호가 공식 대표번호와 달라요",
            }
        )
    return result
