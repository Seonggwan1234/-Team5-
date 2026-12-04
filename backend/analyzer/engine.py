"""The real analyze(): extract -> verify -> mask -> LLM -> score.

Order is not negotiable. verify() needs the real digits, so masking has to come
after it, and the LLM only ever sees the masked text.

Failure is loud. A message that could not be analysed is not a safe message, so
every path out of here either returns a scored result or raises AnalysisError.
"""
from __future__ import annotations

import os
from typing import Dict, List, Optional

from .contract import AnalysisError, AnalysisResult, build_result, check_input
from .extract import extract
from .llm import judge
from .mask import leaks, mask_text
from .verify import verify


def _merge(code_reasons: List[Dict[str, str]], llm_reasons: List[Dict[str, str]]):
    """Code-verified reasons win over the model's on the same type."""
    merged = list(code_reasons)
    seen = {r["type"] for r in merged}
    for reason in llm_reasons:
        if reason["type"] not in seen:
            merged.append(reason)
            seen.add(reason["type"])
    return merged


def analyze(text: Optional[str] = None, image: Optional[bytes] = None) -> AnalysisResult:
    """Judge one message. `text`, `image`, or both; at least one is required."""
    check_input(text, image)

    if image is not None:
        # OCR is not wired yet. Saying so beats quietly judging an empty string
        # and reporting LOW for an image nobody looked at.
        if not text:
            raise AnalysisError("이미지 분석은 아직 연결되지 않았습니다 (OCR 미구현)")

    found = extract(text)
    checked = verify(found, text)          # real digits still present here
    masked = mask_text(text, found)

    # Second line of defence: never let an identifier reach the network, even
    # if a regex gap let one through masking.
    still_visible = leaks(masked)
    if still_visible:
        raise AnalysisError(f"마스킹되지 않은 식별자가 {len(still_visible)}건 남았습니다")

    if os.getenv("ANALYZER_SKIP_LLM") == "1":
        llm_reasons: List[Dict[str, str]] = []
    else:
        llm_reasons = judge(masked)

    reasons = _merge(checked.reasons, llm_reasons)
    return build_result(reasons, institution=checked.institution_for_action())
