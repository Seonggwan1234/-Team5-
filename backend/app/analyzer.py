"""백엔드 A의 analyze()를 부르는 곳."""

import asyncio
import importlib
import inspect
import logging
import re

from . import config
from .schemas import AnalysisResult

log = logging.getLogger("uvicorn.error")

SECRET = re.compile(r"(tgpt_sk_|sk-ant-|sk-|sk_)[A-Za-z0-9_-]+")


def safe_reason(exc: Exception) -> str:
    """기록에 남겨도 되는 실패 이유.

    A의 AnalysisError 문구("모델 호출이 실패했습니다: ..." 등)에는 메시지 원문이 들어가지 않는다.
    다른 예외(예: 응답 형식 검증 오류)는 원문이 섞일 수 있어서 종류만 남긴다.
    """
    if type(exc).__name__ != "AnalysisError":
        return ""
    reason = SECRET.sub(r"\1(숨김)", str(exc)).replace("\n", " ")
    return f" ({reason[:200]})"


def _path() -> str:
    """가짜 모드면 A의 가짜 응답, 실제 모드면 A의 실제 분석."""
    return config.FAKE_ANALYZER_PATH if config.ANALYZER_MODE == "fake" else config.ANALYZER_PATH


def warmup() -> None:
    """서버를 켤 때 A의 모듈을 미리 불러오고 A의 warmup()을 부른다.

    A의 측정으로는 이렇게 하면 첫 요청이 2.5초 빨라진다. 실패해도 서버는 켠다.
    """
    try:
        module = importlib.import_module(_path().split(":")[0])
        if hasattr(module, "warmup"):
            module.warmup()
    except Exception as exc:
        log.error("warmup 실패: %s", type(exc).__name__)


async def run(text: str | None, image: bytes | None) -> AnalysisResult:
    """A의 함수는 일반 함수여도 되고 async 함수여도 된다."""

    async def call():
        module_name, func_name = _path().split(":")
        # 처음 불러올 때 느릴 수 있으므로 import도 별도 스레드에서 한다.
        module = await asyncio.to_thread(importlib.import_module, module_name)
        func = getattr(module, func_name)
        if inspect.iscoroutinefunction(func):
            return await func(text, image)
        return await asyncio.to_thread(func, text, image)

    raw = await asyncio.wait_for(call(), timeout=config.ANALYZE_TIMEOUT)
    return AnalysisResult.model_validate(raw)
