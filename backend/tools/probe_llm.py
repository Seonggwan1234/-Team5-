"""Finds out what the gateway actually accepts, then prints the .env to use.

A gateway in front of the Claude API may not forward the newest request
fields. Rather than guess, this tries the full request and then drops one
optional field at a time until something works, and reports the combination
plus how long the call took.

Run once, from the backend directory, after putting the key in .env:

    python tools/probe_llm.py
    python tools/probe_llm.py path/to/screenshot.png

It makes real API calls (a handful of small ones), so it costs money - a few
cents at most. It never prints the key.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from analyzer import llm  # noqa: E402
from analyzer.contract import AnalysisError  # noqa: E402

SAMPLE = "엄마 나 폰 고장나서 친구 폰으로 연락해. 급하게 50만원만 [계좌]로 보내줘"

# Tried in order, most capable first. Each entry is the env overrides to apply.
ATTEMPTS = (
    ("스키마 + effort + thinking", {}),
    ("스키마 + effort", {"LLM_THINKING": ""}),
    ("스키마만", {"LLM_THINKING": "", "LLM_EFFORT": ""}),
    ("스키마 없음 (프롬프트로 JSON 요구)", {"LLM_THINKING": "", "LLM_EFFORT": "", "LLM_STRUCTURED": "0"}),
    (
        "스키마 없음 + temperature 0",
        {"LLM_THINKING": "", "LLM_EFFORT": "", "LLM_STRUCTURED": "0", "LLM_TEMPERATURE": "0"},
    ),
)


def mask_key(value: str) -> str:
    if not value:
        return "(없음)"
    return f"{value[:7]}...{value[-4:]} ({len(value)}자)"


def describe_env() -> None:
    key = os.getenv("ANTHROPIC_API_KEY") or os.getenv("LLM_API_KEY") or ""
    base = os.getenv("LLM_BASE_URL") or os.getenv("ANTHROPIC_BASE_URL") or "(기본: 앤트로픽 직접)"
    print("설정")
    print(f"  키        : {mask_key(key)}")
    print(f"  base_url  : {base}")
    print(f"  모델      : {os.getenv('LLM_MODEL') or llm.DEFAULT_MODEL}")
    print(f"  타임아웃  : {os.getenv('LLM_TIMEOUT_SEC') or llm.DEFAULT_TIMEOUT_SEC}초")
    print()
    if not key:
        print("키가 없습니다. backend/.env의 ANTHROPIC_API_KEY를 채우세요.")
        raise SystemExit(1)


def apply(overrides: dict) -> dict:
    """Set the overrides, returning the previous values so they can be undone."""
    before = {}
    for name, value in overrides.items():
        before[name] = os.environ.get(name)
        os.environ[name] = value
    return before


def restore(before: dict) -> None:
    for name, value in before.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


def run_once(label: str, overrides: dict, image: bytes | None):
    before = apply(overrides)
    started = time.time()
    try:
        extracted, reasons = llm.ask(masked=SAMPLE, image=image)
        took = time.time() - started
        print(f"  [성공] {label}  {took:.2f}초")
        print(f"         신호   : {[r['type'] for r in reasons]}")
        if image is not None:
            print(f"         읽은 값: {json.dumps(extracted, ensure_ascii=False)}")
        for reason in reasons:
            print(f"         - {reason['type']}: {reason['evidence']}")
        return took, overrides
    except AnalysisError as exc:
        took = time.time() - started
        print(f"  [실패] {label}  {took:.2f}초")
        print(f"         {str(exc)[:300]}")
        return None, None
    finally:
        restore(before)


def repeatability(overrides: dict, rounds: int = 5) -> None:
    """The demo has to behave the same every time, so check it does."""
    print(f"\n같은 입력 {rounds}회 반복")
    before = apply(overrides)
    seen = set()
    times = []
    try:
        for i in range(rounds):
            started = time.time()
            try:
                _, reasons = llm.ask(masked=SAMPLE)
            except AnalysisError as exc:
                print(f"  {i + 1}회: 실패 - {str(exc)[:120]}")
                continue
            times.append(time.time() - started)
            signature = tuple(sorted(r["type"] for r in reasons))
            seen.add(signature)
            print(f"  {i + 1}회: {times[-1]:.2f}초  {list(signature)}")
    finally:
        restore(before)
    if times:
        print(f"  평균 {sum(times) / len(times):.2f}초, 최대 {max(times):.2f}초")
    print("  판단 결과: " + ("매번 같음" if len(seen) <= 1 else f"흔들림 {len(seen)}종류"))


def reachability() -> None:
    """Which URL and which auth header the gateway actually answers on.

    The SDK appends /v1/messages to base_url. If the gateway instead expects a
    POST to the bare URL, the SDK path 404s and this says so before we spend
    time on the parameter combinations.
    """
    import json as _json
    import urllib.error
    import urllib.request

    base = (os.getenv("LLM_BASE_URL") or os.getenv("ANTHROPIC_BASE_URL") or "").rstrip("/")
    if not base:
        print("base_url이 비어 있습니다. 앤트로픽에 직접 붙습니다.\n")
        return

    key = os.getenv("ANTHROPIC_API_KEY") or os.getenv("LLM_API_KEY") or ""
    model = os.getenv("LLM_MODEL") or llm.DEFAULT_MODEL
    body = _json.dumps(
        {
            "model": model,
            "max_tokens": 16,
            "messages": [{"role": "user", "content": "ping"}],
        }
    ).encode()

    print("엔드포인트 확인")
    for url in (f"{base}/v1/messages", base):
        for auth_label, headers in (
            ("x-api-key", {"x-api-key": key, "anthropic-version": "2023-06-01"}),
            ("Bearer", {"Authorization": f"Bearer {key}"}),
        ):
            request = urllib.request.Request(
                url, data=body, headers={"content-type": "application/json", **headers}
            )
            try:
                with urllib.request.urlopen(request, timeout=15) as response:
                    print(f"  {response.status}  {auth_label:9} {url}")
            except urllib.error.HTTPError as exc:
                detail = exc.read()[:200].decode("utf-8", "replace").replace("\n", " ")
                print(f"  {exc.code}  {auth_label:9} {url}")
                print(f"        {detail}")
            except Exception as exc:
                print(f"  ---  {auth_label:9} {url}  ({type(exc).__name__}: {exc})")
    print("  200이 나온 줄의 URL과 인증 방식을 쓰세요.")
    print("  바로 base_url에 200이 떴으면 /v1/messages 없이 받는 게이트웨이입니다.")
    print("  Bearer로만 200이면 .env에 LLM_AUTH_BEARER=1 을 넣으세요.\n")


def main() -> None:
    describe_env()
    reachability()

    image = None
    if len(sys.argv) > 1:
        path = Path(sys.argv[1])
        image = path.read_bytes()
        print(f"이미지: {path.name} ({len(image)} 바이트, {llm.media_type_of(image)})\n")

    print("게이트웨이가 받는 파라미터 조합 찾기")
    working = None
    for label, overrides in ATTEMPTS:
        took, found = run_once(label, overrides, image)
        if took is not None:
            working = (label, found)
            break

    if working is None:
        print("\n어떤 조합도 통하지 않았습니다. 위 오류 메시지를 확인하세요.")
        raise SystemExit(1)

    label, overrides = working
    print(f"\n쓸 조합: {label}")
    if overrides:
        print("backend/.env에 아래를 넣으세요 (빈 값은 그 파라미터를 보내지 않음):")
        for name, value in overrides.items():
            print(f"  {name}={value}")
    else:
        print("기본값 그대로 두면 됩니다.")

    repeatability(overrides)


if __name__ == "__main__":
    main()
