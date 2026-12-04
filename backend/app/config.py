import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
DEMO_CACHE_PATH = DATA_DIR / "demo_cache.json"
DATABASE_PATH = os.getenv("DATABASE_PATH") or str(BASE_DIR / "safe_family.db")

ANALYZER_MODE = os.getenv("ANALYZER_MODE", "fake")
ANALYZER_PATH = os.getenv("ANALYZER_PATH", "analyzer:analyze")
# 가짜 모드에서 부르는 A의 가짜 응답
FAKE_ANALYZER_PATH = "analyzer:fake_analyze"
ANALYZE_TIMEOUT = float(os.getenv("ANALYZE_TIMEOUT", "8"))

ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "*").split(",") if o.strip()]

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_TEXT_LENGTH = 10_000
# 사진마다 A를 한 번씩 부르므로, 장수를 막지 않으면 8초 예산을 넘긴다.
MAX_IMAGES = 3

if ANALYZER_MODE not in ("fake", "real"):
    raise ValueError("ANALYZER_MODE는 fake 또는 real이어야 합니다")
