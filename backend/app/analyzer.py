"""백엔드 A의 analyze()를 부르는 곳."""

import asyncio
import importlib
import inspect
import logging
import re

from . import config
from .schemas import MAX_ACTIONS, MAX_REASONS, REASON_PRIORITY, AnalysisResult, RiskLevel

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


# LOW < CAUTION < HIGH. 결과를 합칠 때 어느 쪽이 더 위험한지 가리는 데 쓴다.
LEVEL_ORDER = list(RiskLevel)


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


async def run_all(text: str | None, images: list[bytes]) -> AnalysisResult:
    """사진이 여러 장이면 장마다 분석하고 결과를 합친다.

    A의 analyze()는 사진을 한 장만 받는다. 사진마다 따로 부르는 이유는, 두 번째
    사진에만 사기 계좌가 적혀 있을 수 있어서다. 한 장만 보고 넘어가면 그 계좌를
    놓친다. 전체 시간은 한 장일 때와 같은 예산 안에 둔다.
    """
    if len(images) <= 1:
        return await run(text, images[0] if images else None)
    calls = [run(text, image) for image in images]
    results = await asyncio.wait_for(asyncio.gather(*calls), timeout=config.ANALYZE_TIMEOUT)
    return merge(results)


def merge(results: list[AnalysisResult]) -> AnalysisResult:
    """여러 결과를 하나로 합친다. 위험도는 가장 높은 것을 따른다.

    한 장이라도 위험하면 위험한 것이다. 낮은 쪽으로 깎으면 경고를 놓친다.
    """
    level = max((r.risk_level for r in results), key=LEVEL_ORDER.index)

    # 유형이 겹치면 먼저 나온 근거만 남기고, A와 같은 순서로 정렬한다.
    reasons = {}
    for result in results:
        for reason in result.reasons:
            reasons.setdefault(reason.type, reason)
    ordered = sorted(reasons.values(), key=lambda r: REASON_PRIORITY.index(r.type))

    # 위험한 사진이 한 장이라도 있으면 "위험 신호를 찾지 못했어요"는 빼야 한다.
    # 같은 문구가 사진 수만큼 반복되지도 않게 한다. 순서는 처음 나온 대로 둔다.
    risky = [r for r in results if r.risk_level is not RiskLevel.LOW]
    sources = results if level is RiskLevel.LOW else risky
    actions = list(dict.fromkeys(a for r in sources for a in r.actions))

    return AnalysisResult(
        risk_level=level,
        # LOW는 근거를 비워 둔다는 A의 규칙을 합친 뒤에도 지킨다.
        reasons=[] if level is RiskLevel.LOW else ordered[:MAX_REASONS],
        actions=actions[:MAX_ACTIONS],
        detected_at=max(r.detected_at for r in results),
    )
