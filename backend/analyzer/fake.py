"""Fake analyze() for Backend B and the frontend until the real engine lands.

Picks one of three fixed responses (HIGH / CAUTION / LOW):
- ANALYZER_FAKE_LEVEL=HIGH|CAUTION|LOW forces one response.
- Otherwise keywords in the text decide; image-only input returns HIGH
  (matches the demo: a screenshot of a fake transfer).
ANALYZER_FAKE_DELAY=<seconds> sleeps first, to test loading screens.

detected_at is stamped at call time, not stored in the fixtures, so B always
sees a fresh timestamp.
"""
from __future__ import annotations

import copy
import json
import os
import time
from pathlib import Path
from typing import Dict, Optional

from .contract import AnalysisError, AnalysisResult, now_kst, validate_result

_FIXTURE_DIR = Path(__file__).parent / "fixtures"
_LEVELS = ("HIGH", "CAUTION", "LOW")

_HIGH_WORDS = ("엄마", "아빠", "어머니", "아버지", "폰 고장", "액정", "송금", "입금")
_CAUTION_WORDS = ("http", "www.", "링크", "건강보험", "환급", "택배", "배송")


def _load_fixtures() -> Dict[str, dict]:
    fixtures = {}
    for level in _LEVELS:
        path = _FIXTURE_DIR / f"{level.lower()}.json"
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        # Fixtures hold no timestamp; validate with a stamped copy.
        validate_result({**data, "detected_at": now_kst()})
        fixtures[level] = data
    return fixtures


_FIXTURES = _load_fixtures()


def _pick_level(text: Optional[str], image: Optional[bytes]) -> str:
    forced = os.environ.get("ANALYZER_FAKE_LEVEL", "").strip().upper()
    if forced:
        if forced not in _LEVELS:
            raise AnalysisError(f"ANALYZER_FAKE_LEVEL must be one of {_LEVELS}")
        return forced
    if not text:
        return "HIGH"
    if any(word in text for word in _HIGH_WORDS):
        return "HIGH"
    if any(word in text for word in _CAUTION_WORDS):
        return "CAUTION"
    return "LOW"


def fake_analyze(text: Optional[str] = None, image: Optional[bytes] = None) -> AnalysisResult:
    if not text and not image:
        raise ValueError("text or image is required")
    delay = float(os.environ.get("ANALYZER_FAKE_DELAY", "0") or 0)
    if delay > 0:
        time.sleep(delay)
    # Deep copy so callers can mutate the result safely.
    result = copy.deepcopy(_FIXTURES[_pick_level(text, image)])
    result["detected_at"] = now_kst()
    return result
