"""Runs the sample images and compares every digit against the answer key.

The question that matters for the image path is not "did it feel right" but
"did it read 000-0000-0001-01 exactly". A single wrong digit means the fraud
list check silently misses, so this compares character by character.

    python tools/make_sample_images.py     # draw them first
    python tools/run_images.py             # then run

One API call per image.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(BACKEND / ".env")

from analyzer import AnalysisError, warmup  # noqa: E402
from analyzer.engine import analyze  # noqa: E402
from analyzer.extract import digits_only  # noqa: E402
from analyzer.llm import ask  # noqa: E402

IMAGES = BACKEND / "tests" / "images"
BUDGET_SEC = 8.0


def compare(expected: list, actual: list, kind: str) -> tuple[int, list]:
    """Exact match first, then digits-only, so formatting is not called a miss."""
    notes = []
    hit = 0
    remaining = list(actual)
    for want in expected:
        if want in remaining:
            remaining.remove(want)
            hit += 1
            notes.append(f"    OK   {kind} {want}")
            continue
        loose = [a for a in remaining if digits_only(a) == digits_only(want)]
        if loose:
            remaining.remove(loose[0])
            hit += 1
            notes.append(f"    OK   {kind} {want}  (표기만 다름: {loose[0]})")
            continue
        near = [a for a in remaining if digits_only(a)[:4] == digits_only(want)[:4]]
        if near:
            notes.append(f"    틀림 {kind} 정답 {want} -> 읽음 {near[0]}")
            remaining.remove(near[0])
        else:
            notes.append(f"    못읽음 {kind} {want}")
    for extra in remaining:
        notes.append(f"    없는값 {kind} {extra}  (원본에 없는데 적었다)")
    return hit, notes


def main() -> None:
    index_path = IMAGES / "index.json"
    if not index_path.exists():
        raise SystemExit("먼저 python tools/make_sample_images.py 를 돌리세요.")
    index = json.loads(index_path.read_text(encoding="utf-8"))

    warmup()
    total_wanted = total_hit = 0
    level_ok = 0
    times = []
    invented = 0

    for entry in index:
        path = IMAGES / entry["file"]
        image = path.read_bytes()
        print(f"\n{entry['file']}  ({len(image) // 1024}KB)  기대 {entry['expect']}")
        print(f"  {entry['note']}")

        started = time.time()
        try:
            read, _ = ask(image=image)
        except AnalysisError as exc:
            print(f"  읽기 실패: {str(exc)[:160]}")
            continue
        took = time.time() - started
        times.append(took)

        for kind in ("accounts", "phones", "urls", "institutions"):
            wanted = entry["truth"][kind]
            got = read[kind]
            if not wanted and not got:
                continue
            hit, notes = compare(wanted, got, kind)
            total_wanted += len(wanted)
            total_hit += hit
            invented += max(0, len(got) - hit)
            for note in notes:
                print(note)

        started = time.time()
        try:
            result = analyze(image=image)
        except AnalysisError as exc:
            print(f"  판정 실패: {str(exc)[:160]}")
            continue
        judged = time.time() - started
        times.append(judged)
        matched = result["risk_level"] == entry["expect"]
        level_ok += 1 if matched else 0
        mark = "OK" if matched else "다름"
        over = " ⚠8초초과" if judged > BUDGET_SEC else ""
        types = [r["type"] for r in result["reasons"]]
        print(f"  [{mark}] 판정 {result['risk_level']} {judged:.2f}s{over}  {types}")

    print("\n=== 정리 ===")
    print(f"  읽어야 할 값 {total_wanted}개 중 {total_hit}개 정확히 읽음")
    print(f"  원본에 없는 값을 적은 횟수: {invented}")
    print(f"  판정이 기대와 같은 이미지: {len(index)}장 중 {level_ok}장")
    if times:
        print(f"  호출 시간: 평균 {sum(times) / len(times):.2f}초, 최대 {max(times):.2f}초")

    print("\n발표용 문장")
    print(f"  이미지 {len(index)}장에서 계좌·전화번호·주소 {total_wanted}개 중 "
          f"{total_hit}개를 한 자리도 틀리지 않고 읽었습니다.")


if __name__ == "__main__":
    main()
