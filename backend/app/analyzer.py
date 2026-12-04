"""백엔드 A의 analyze()를 부르는 곳."""

import asyncio
import importlib
import inspect

from . import config
from .schemas import AnalysisResult, Reason, RiskLevel, RiskType


def fake_analyze(text: str | None, image: bytes | None) -> AnalysisResult:
    """A의 함수가 준비되기 전까지 쓰는 가짜 응답. 내용은 보지 않는다.

    문장에 [LOW] 또는 [CAUTION]을 넣으면 그 단계, 아니면 HIGH를 돌려준다.
    """
    if text and "[LOW]" in text:
        return AnalysisResult(
            risk_level=RiskLevel.LOW,
            actions=["특별한 위험 신호가 없습니다", "그래도 돈을 보내기 전에는 한 번 더 확인하세요"],
        )
    if text and "[CAUTION]" in text:
        return AnalysisResult(
            risk_level=RiskLevel.CAUTION,
            reasons=[Reason(type=RiskType.MALICIOUS_URL, evidence="(가짜 응답) 처음 보는 인터넷 주소")],
            actions=["링크를 누르지 마세요", "기관의 공식 번호로 확인하세요"],
        )
    return AnalysisResult(
        risk_level=RiskLevel.HIGH,
        reasons=[
            Reason(type=RiskType.FAMILY_IMPERSONATION, evidence="(가짜 응답) 새 번호 + '폰 고장'"),
            Reason(type=RiskType.MONEY_REQUEST, evidence="(가짜 응답) 급한 송금 요구"),
        ],
        actions=["송금을 멈추세요", "자녀에게 직접 전화로 확인하세요"],
    )


async def run_real(text: str | None, image: bytes | None) -> AnalysisResult:
    """A의 함수는 일반 함수여도 되고 async 함수여도 된다."""

    async def call():
        module_name, func_name = config.ANALYZER_PATH.split(":")
        # 처음 불러올 때 느릴 수 있으므로 import도 별도 스레드에서 한다.
        module = await asyncio.to_thread(importlib.import_module, module_name)
        func = getattr(module, func_name)
        if inspect.iscoroutinefunction(func):
            return await func(text, image)
        return await asyncio.to_thread(func, text, image)

    raw = await asyncio.wait_for(call(), timeout=config.ANALYZE_TIMEOUT)
    return AnalysisResult.model_validate(raw)
