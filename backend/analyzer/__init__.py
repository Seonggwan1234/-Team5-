"""SAFE FAMILY analysis engine (Backend A).

Backend B only imports from here:

    from analyzer import analyze, AnalysisError

`analyze` is the fake for now. It switches to the real engine in this file
only, so B's code never changes.
"""
from .contract import (
    ACTION_TEXT,
    REASON_PRIORITY,
    REASON_SCORE,
    MAX_IMAGE_BYTES,
    MAX_TEXT_LENGTH,
    AnalysisError,
    AnalysisResult,
    build_result,
    check_input,
    now_kst,
    validate_result,
)
from .fake import fake_analyze

analyze = fake_analyze

__all__ = [
    "analyze",
    "AnalysisError",
    "AnalysisResult",
    "ACTION_TEXT",
    "REASON_PRIORITY",
    "REASON_SCORE",
    "build_result",
    "check_input",
    "MAX_TEXT_LENGTH",
    "MAX_IMAGE_BYTES",
    "now_kst",
    "validate_result",
]
