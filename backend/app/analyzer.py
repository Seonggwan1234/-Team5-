"""백엔드 A의 analyze()를 부르는 곳."""

import asyncio
import importlib
import inspect
import logging

from . import config
from .schemas import AnalysisResult

log = logging.getLogger("uvicorn.error")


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
