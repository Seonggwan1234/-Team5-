"""데모 샘플 결과 캐시.

결과의 근거 문구에는 메시지 일부가 들어가므로 사용자 입력은 캐시하지 않는다.
data/demo_cache.json에 미리 넣어 둔 데모 샘플만 쓴다.
"""

import hashlib
import json

from . import config
from .schemas import AnalysisResult, now_kst


def cache_key(text: str | None, image: bytes | None) -> str:
    normalized = " ".join((text or "").split())
    text_hash = hashlib.sha256(normalized.encode()).hexdigest()
    image_hash = hashlib.sha256(image).hexdigest() if image else "none"
    return f"{text_hash}:{image_hash}"


def load() -> dict[str, dict]:
    """키 -> 결과. 이미지가 있는 샘플은 image_file의 내용까지 같아야 일치한다."""
    samples = json.loads(config.DEMO_CACHE_PATH.read_text(encoding="utf-8"))
    entries = {}
    for sample in samples:
        image_file = sample.get("image_file")
        image = (config.DATA_DIR / image_file).read_bytes() if image_file else None
        AnalysisResult.model_validate(sample["result"])
        entries[cache_key(sample.get("text"), image)] = sample["result"]
    return entries


def lookup(entries: dict[str, dict], text: str | None, image: bytes | None) -> AnalysisResult | None:
    stored = entries.get(cache_key(text, image))
    if stored is None:
        return None
    return AnalysisResult.model_validate({**stored, "detected_at": now_kst()})
