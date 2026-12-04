"""Fake analyze() for Backend B and the frontend until the real engine lands.

Picks one of three fixed responses (high / caution / low):
- ANALYZER_FAKE_LEVEL=high|caution|low forces one response.
- Otherwise keywords in the text decide; image-only input returns high
  (matches the demo: a fake transfer screenshot).
ANALYZER_FAKE_DELAY=<seconds> sleeps first, to test loading screens.
"""
from __future__ import annotations

import copy
import json
import os
import time
from pathlib import Path
from typing import Dict, Optional

from .contract import AnalysisError, AnalysisResult, validate_result

_FIXTURE_DIR = Path(__file__).parent / "fixtures"
_LEVELS = ("high", "caution", "low")

_HIGH_WORDS = ("엄마", "아빠", "어머니", "아버지", "폰 고장", "액정", "송금", "입금")
_CAUTION_WORDS = ("http", "www.", "링크", "건강보험", "환급", "택배", "배송")


def _load_fixtures() -> Dict[str, AnalysisResult]:
    fixtures = {}
    for level in _LEVELS:
        with open(_FIXTURE_DIR / f"{level}.json", encoding="utf-8") as f:
            data = json.load(f)
        validate_result(data)
        fixtures[level] = data
    return fixtures


_FIXTURES = _load_fixtures()


def _pick_level(text: Optional[str], image: Optional[bytes]) -> str:
    forced = os.environ.get("ANALYZER_FAKE_LEVEL", "").strip().lower()
    if forced:
        if forced not in _LEVELS:
            raise AnalysisError(f"ANALYZER_FAKE_LEVEL must be one of {_LEVELS}")
        return forced
    if not text:
        return "high"
    if any(word in text for word in _HIGH_WORDS):
        return "high"
    if any(word in text for word in _CAUTION_WORDS):
        return "caution"
    return "low"


def fake_analyze(text: Optional[str] = None, image: Optional[bytes] = None) -> AnalysisResult:
    if not text and not image:
        raise ValueError("text or image is required")
    delay = float(os.environ.get("ANALYZER_FAKE_DELAY", "0") or 0)
    if delay > 0:
        time.sleep(delay)
    # Deep copy so callers can mutate the result safely.
    return copy.deepcopy(_FIXTURES[_pick_level(text, image)])
