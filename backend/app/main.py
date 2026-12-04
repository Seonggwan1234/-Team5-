import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from . import analyzer, config, db, demo_cache
from .schemas import (
    Alert,
    AnalysisResult,
    Consent,
    Guardian,
    GuardianCreate,
    Monitoring,
    Source,
    User,
)

log = logging.getLogger("uvicorn.error")

# A의 analyzer/llm.py가 받는 형식과 같다: PNG, JPEG, GIF, WebP
IMAGE_SIGNATURES = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a")


def is_webp(data: bytes) -> bool:
    return data[:4] == b"RIFF" and data[8:12] == b"WEBP"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    app.state.demo_cache = demo_cache.load()
    await asyncio.to_thread(analyzer.warmup)
    yield


app = FastAPI(title="SAFE FAMILY API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Result-Source"],
)


@app.get("/health")
def health():
    return {"status": "ok", "analyzer_mode": config.ANALYZER_MODE}


async def get_result(text: str | None, image: bytes | None) -> tuple[AnalysisResult, str]:
    try:
        result = await analyzer.run(text, image)
        return result, "fake" if config.ANALYZER_MODE == "fake" else "live"
    except Exception as exc:
        # 예외 메시지에 원문이 섞일 수 있어 종류만 남긴다.
        log.error("분석 실패: %s%s", type(exc).__name__, analyzer.safe_reason(exc))
    cached = demo_cache.lookup(app.state.demo_cache, text, image)
    if cached is None:
        # 실패했는데 LOW를 돌려주면 안전하다고 오해한다.
        raise HTTPException(503, "지금은 확인할 수 없습니다. 확인될 때까지 돈을 보내지 마세요.")
    return cached, "cache"


@app.post("/api/analyze", response_model=AnalysisResult)
async def analyze(
    response: Response,
    text: str | None = Form(None),
    image: UploadFile | None = File(None),
    user_id: int = Form(1),
    source: Source = Form(Source.MANUAL),
):
    text = (text or "").strip() or None
    if text and len(text) > config.MAX_TEXT_LENGTH:
        raise HTTPException(413, "메시지가 너무 깁니다.")

    image_bytes = None
    if image is not None and image.size:
        if image.size > config.MAX_IMAGE_BYTES:
            raise HTTPException(413, "이미지는 10MB까지 올릴 수 있습니다.")
        image_bytes = await image.read()
        # A가 읽을 수 없는 형식을 넘기면 "확인할 수 없음"이라는 엉뚱한 안내가 나간다.
        if not image_bytes.startswith(IMAGE_SIGNATURES) and not is_webp(image_bytes):
            raise HTTPException(415, "JPG·PNG·GIF·WebP 사진만 올릴 수 있습니다.")

    if text is None and image_bytes is None:
        raise HTTPException(400, "메시지나 이미지를 넣어 주세요.")
    user = await run_in_threadpool(db.get_user, user_id)
    if user is None:
        raise HTTPException(404, "사용자를 찾을 수 없습니다.")
    # 자동으로 들어온 메시지는 부모님이 동의했을 때만 분석한다. 외부로도 보내지 않는다.
    if source is Source.AUTO and not user.monitoring_enabled:
        raise HTTPException(403, "문자·메신저 자동 확인에 동의하지 않았습니다.")

    result, result_source = await get_result(text, image_bytes)
    try:
        await run_in_threadpool(db.record_result, user_id, result)
    except Exception as exc:
        # 저장이나 알림이 실패해도 본인에게는 경고를 보여 준다.
        log.error("결과 저장 실패: %s", type(exc).__name__)

    response.headers["X-Result-Source"] = result_source
    response.headers["Cache-Control"] = "no-store"
    return result


def require_user(user_id: int) -> User:
    user = db.get_user(user_id)
    if user is None:
        raise HTTPException(404, "사용자를 찾을 수 없습니다.")
    return user


@app.get("/api/users/{user_id}", response_model=User)
def get_user(user_id: int):
    return require_user(user_id)


@app.put("/api/users/{user_id}/monitoring", response_model=User)
def update_monitoring(user_id: int, body: Monitoring):
    """문자·메신저 자동 확인을 켜고 끈다. 부모님 화면에서만 부른다."""
    require_user(user_id)
    db.set_monitoring(user_id, body.enabled)
    return require_user(user_id)


def require_guardian(guardian_id: int) -> Guardian:
    guardian = db.get_guardian(guardian_id)
    if guardian is None:
        raise HTTPException(404, "보호자를 찾을 수 없습니다.")
    return guardian


@app.get("/api/alerts", response_model=list[Alert])
def get_alerts(guardian_id: int, response: Response):
    require_guardian(guardian_id)
    response.headers["Cache-Control"] = "no-store"
    return db.list_alerts(guardian_id)


@app.get("/api/guardians", response_model=list[Guardian])
def get_guardians(user_id: int = 1):
    return db.list_guardians(user_id)


@app.post("/api/guardians", response_model=Guardian, status_code=201)
def add_guardian(body: GuardianCreate):
    """등록만으로는 알림이 가지 않는다. 부모님이 따로 동의해야 한다."""
    if not db.user_exists(body.user_id):
        raise HTTPException(404, "사용자를 찾을 수 없습니다.")
    return db.create_guardian(body.user_id, body.name, body.phone)


@app.get("/api/guardians/{guardian_id}", response_model=Guardian)
def get_guardian(guardian_id: int):
    return require_guardian(guardian_id)


@app.put("/api/guardians/{guardian_id}/consent", response_model=Guardian)
def update_consent(guardian_id: int, body: Consent):
    require_guardian(guardian_id)
    db.set_consent(guardian_id, body)
    return require_guardian(guardian_id)
