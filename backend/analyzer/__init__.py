"""SAFE FAMILY analysis engine (Backend A).

Backend B imports one of two entry points:

    from analyzer import analyze, AnalysisError        # the real engine
    from analyzer import fake_analyze                  # fixed demo responses

Both share the same signature and the same response contract, so B's code is
identical either way. Pick one in .env:

    ANALYZER_PATH=analyzer:analyze        # real: extract -> verify -> mask -> LLM
    ANALYZER_PATH=analyzer:fake_analyze   # fixed HIGH / CAUTION / LOW responses

The real engine needs LLM_API_KEY. Set ANALYZER_SKIP_LLM=1 to run it with the
regex and list checks only - useful when the key is missing, though it then
cannot see family impersonation or a money request.
"""
from .contract import (
    ACTION_TEXT,
    MAX_IMAGE_BYTES,
    MAX_TEXT_LENGTH,
    REASON_PRIORITY,
    REASON_SCORE,
    AnalysisError,
    AnalysisResult,
    build_result,
    check_input,
    now_kst,
    validate_result,
)
from .engine import analyze
from .extract import extract
from .fake import fake_analyze
from .llm import warmup
from .mask import mask_text
from .verify import verify

__all__ = [
    "analyze",
    "fake_analyze",
    "AnalysisError",
    "AnalysisResult",
    "ACTION_TEXT",
    "REASON_PRIORITY",
    "REASON_SCORE",
    "build_result",
    "check_input",
    "extract",
    "mask_text",
    "warmup",
    "verify",
    "MAX_TEXT_LENGTH",
    "MAX_IMAGE_BYTES",
    "now_kst",
    "validate_result",
]
