import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# 배포 화면에 값을 붙여 넣으면 끝에 줄바꿈·빈칸·따옴표가 섞이기 쉽고, 눈에 보이지 않는다.
# 키 끝의 줄바꿈 하나로 모든 분석이 실패한 적이 있어서, A의 코드가 읽기 전에 지워 둔다.
CLEANED_ENV = (
    "ANTHROPIC_API_KEY",
    "LLM_API_KEY",
    "LLM_BASE_URL",
    "LLM_MODEL",
    "ANALYZER_MODE",
    "ANALYZER_PATH",
)


def clean_env(names=CLEANED_ENV) -> None:
    for name in names:
        value = os.environ.get(name)
        if value is None:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1].strip()
        os.environ[name] = value


clean_env()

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
