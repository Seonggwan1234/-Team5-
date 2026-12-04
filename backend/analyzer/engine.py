"""The real analyze(). Two paths in, one scored result out.

Text path:
    extract -> verify -> mask -> Claude -> score
    verify() needs the real digits, so masking comes after it, and only the
    masked text ever leaves the process.

Image path:
    Claude (image + masked text) -> verify on what Claude read -> score
    There is no separate OCR service; Claude reads the image and judges it in
    one call. A generated-image check runs beside that call and only ever adds
    a note. The image goes out unmasked - that cannot be avoided, and the demo
    script has to say so.

Failure is loud. A message that could not be analysed is not a safe message,
so every path out of here either returns a scored result or raises.
"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional

from .contract import AnalysisError, AnalysisResult, build_result, check_input
from . import genai_check
from .extract import Extracted, extract
from .llm import ask
from .mask import leaks, mask_text
from .verify import verify


def _merge(code_reasons: List[Dict[str, str]], llm_reasons: List[Dict[str, str]]):
    """Code-verified reasons win over Claude's on the same type."""
    merged = list(code_reasons)
    seen = {r["type"] for r in merged}
    for reason in llm_reasons:
        if reason["type"] not in seen:
            merged.append(reason)
            seen.add(reason["type"])
    return merged


def _skip_llm() -> bool:
    return os.getenv("ANALYZER_SKIP_LLM") == "1"


def _masked_for_llm(text: Optional[str], found: Extracted) -> str:
    """Mask, then refuse to send anything a regex gap left behind."""
    masked = mask_text(text, found)
    still_visible = leaks(masked)
    if still_visible:
        raise AnalysisError(f"마스킹되지 않은 식별자가 {len(still_visible)}건 남았습니다")
    return masked


def _analyze_text(text: str) -> AnalysisResult:
    found = extract(text)
    checked = verify(found, text)          # real digits still present here
    masked = _masked_for_llm(text, found)

    llm_reasons: List[Dict[str, str]] = []
    if not _skip_llm():
        llm_reasons = ask(masked=masked)[1]

    reasons = _merge(checked.reasons, llm_reasons)
    return build_result(reasons, institution=checked.institution_for_action())


def _analyze_image(image: bytes, text: Optional[str]) -> AnalysisResult:
    if _skip_llm():
        # Without Claude there is nothing to read the image with. Say so rather
        # than scoring an empty string and calling it LOW.
        raise AnalysisError("이미지 분석에는 모델 호출이 필요합니다 (ANALYZER_SKIP_LLM=1)")

    # Any text that came alongside the image is masked before it goes out. The
    # image itself cannot be.
    in_text = extract(text) if text else None
    masked = _masked_for_llm(text, in_text) if in_text is not None else None

    # The generated-image check runs beside the Claude call, not after it.
    # It has its own 3s timeout and never raises, so the worst case is that it
    # contributes nothing while Claude takes however long Claude takes.
    pool = None
    pending = None
    if genai_check.is_configured():
        pool = ThreadPoolExecutor(max_workers=1)
        pending = pool.submit(genai_check.check, image)

    try:
        read, llm_reasons = ask(masked=masked, image=image)
    finally:
        if pool is not None:
            pool.shutdown(wait=False)

    if pending is not None:
        try:
            # Claude is the slower of the two, so this is normally already done.
            manipulated = genai_check.reason_for(pending.result(timeout=0.5))
        except Exception:
            manipulated = None
        if manipulated:
            llm_reasons = llm_reasons + [manipulated]

    # Compare what Claude read off the image against the fraud lists, exactly
    # as the regex path does with what it found in the text.
    found = Extracted.from_lists(
        phones=read["phones"], accounts=read["accounts"], urls=read["urls"]
    )
    if in_text is not None:
        # Identifiers typed in the message count too. Without this, attaching
        # any photo to a scam message would skip the fraud-list check on its
        # text: the same message scored HIGH alone and LOW with an image.
        found = found.merged_with(in_text)
    checked = verify(found, text, institution_hints=read["institutions"])

    reasons = _merge(checked.reasons, llm_reasons)
    return build_result(reasons, institution=checked.institution_for_action())


def analyze(text: Optional[str] = None, image: Optional[bytes] = None) -> AnalysisResult:
    """Judge one message. `text`, `image`, or both; at least one is required."""
    check_input(text, image)
    if image is not None:
        return _analyze_image(image, text)
    return _analyze_text(text or "")
