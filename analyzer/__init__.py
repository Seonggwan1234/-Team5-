"""SAFE FAMILY analysis engine (Backend A).

Backend B only imports from here:

    from analyzer import analyze, AnalysisError

`analyze` is the fake for now; it switches to the real engine in this file
only, so B's code never changes.
"""
from .contract import (
    FAMILY_SUMMARY,
    AnalysisError,
    AnalysisResult,
    validate_result,
)
from .fake import fake_analyze

analyze = fake_analyze

__all__ = [
    "analyze",
    "AnalysisError",
    "AnalysisResult",
    "FAMILY_SUMMARY",
    "validate_result",
]
