"""Asks Sightengine whether an image looks AI-generated.

This is a side note, not a verdict. MANIPULATED_IMAGE scores 0 in
contract.REASON_SCORE, so it never moves risk_level - it only adds a line to
reasons when something else already raised the level. A generated-image
detector is not reliable enough to tell an elderly user their photo is fake.

Nothing here raises. Every failure - no keys, timeout, quota exhausted, a
shape we did not expect - returns None and the analysis continues without it.
The task list lists this as the first thing to drop if time runs short, so it
has to be the first thing that can disappear without breaking anything.

Free tier: 500 operations a day, 2,000 a month. One image costs 5 operations,
so roughly 100 images a day. Quota errors look like any other failure here.
"""
from __future__ import annotations

import os
from typing import Dict, Optional

URL = "https://api.sightengine.com/1.0/check.json"
MODELS = "genai"
DEFAULT_TIMEOUT_SEC = 3.0
# Above this, the image is called generated. Sightengine returns 0..1.
DEFAULT_THRESHOLD = 0.5

EVIDENCE = "이미지가 만들어진 것으로 보여요"


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def is_configured() -> bool:
    """False when the keys are missing or the check was switched off."""
    if _env("SIGHTENGINE_ENABLED", "1") != "1":
        return False
    return bool(_env("SIGHTENGINE_API_USER") and _env("SIGHTENGINE_API_SECRET"))


def check(image: bytes, post=None) -> Optional[float]:
    """Return the 0..1 generated score, or None when it could not be had.

    `post` is injectable so the tests never reach the network.
    """
    if not image or not is_configured():
        return None

    timeout = float(_env("SIGHTENGINE_TIMEOUT_SEC", str(DEFAULT_TIMEOUT_SEC)) or DEFAULT_TIMEOUT_SEC)
    data = {
        "models": MODELS,
        "api_user": _env("SIGHTENGINE_API_USER"),
        "api_secret": _env("SIGHTENGINE_API_SECRET"),
    }

    try:
        if post is None:
            import httpx

            response = httpx.post(
                URL, data=data, files={"media": ("image.png", image)}, timeout=timeout
            )
            response.raise_for_status()
            payload = response.json()
        else:
            payload = post(URL, data, image, timeout)
    except Exception:
        # Deliberately broad: a side note must never take the analysis down.
        return None

    if not isinstance(payload, dict) or payload.get("status") != "success":
        return None
    score = (payload.get("type") or {}).get("ai_generated")
    try:
        score = float(score)
    except (TypeError, ValueError):
        return None
    return score if 0.0 <= score <= 1.0 else None


def reason_for(score: Optional[float]) -> Optional[Dict[str, str]]:
    """The contract reason, when the score is high enough to mention."""
    if score is None:
        return None
    threshold = float(_env("SIGHTENGINE_THRESHOLD", str(DEFAULT_THRESHOLD)) or DEFAULT_THRESHOLD)
    if score < threshold:
        return None
    return {"type": "MANIPULATED_IMAGE", "evidence": EVIDENCE}
