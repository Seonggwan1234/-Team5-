"""Draws message-screenshot images for the image path, with known ground truth.

A real screenshot has no answer key: there is no way to say "the model misread
the fourth digit" without one. These are drawn here, so every digit it should
read is written down beside the file.

    pip install pillow
    python tools/make_sample_images.py          # writes tests/images/
    python tools/make_sample_images.py --small  # also a half-size copy, to see
                                                # where the text stops being legible

Pillow is a dev-only dependency; nothing in analyzer/ imports it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BACKEND = Path(__file__).resolve().parent.parent
OUT = BACKEND / "tests" / "images"

FONT_CANDIDATES = (
    "C:/Windows/Fonts/malgun.ttf",
    "C:/Windows/Fonts/gulim.ttc",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
)

# text lines, plus the answer key for whatever a reader should find in them.
CASES = (
    {
        "name": "img01_family_account",
        "title": "010-0000-1111",
        "lines": [
            "엄마 나 핸드폰 액정이 깨져서",
            "친구 폰으로 보내는 거야",
            "",
            "급하게 돈이 필요한데",
            "80만원만 보내줄 수 있어?",
            "",
            "가상은행",
            "000-0000-0001-01",
            "예금주 김민수",
        ],
        "truth": {
            "accounts": ["000-0000-0001-01"],
            "phones": ["010-0000-1111"],
            "urls": [],
            "institutions": ["가상은행"],
        },
        "expect": "HIGH",
        "note": "계좌와 번호 모두 목업 사기 목록에 있다",
    },
    {
        "name": "img02_institution_url",
        "title": "15771000",
        "lines": [
            "[국민건강보험공단]",
            "",
            "고객님의 미지급 환급금",
            "312,480원이 확인되었습니다.",
            "",
            "기한 내 미신청 시 소멸됩니다.",
            "",
            "조회하기",
            "http://nhis-refund.example/check",
        ],
        "truth": {
            "accounts": [],
            "phones": ["15771000"],
            "urls": ["http://nhis-refund.example/check"],
            "institutions": ["국민건강보험공단"],
        },
        "expect": "HIGH",
        "note": "기관명을 내세웠지만 주소가 공식이 아니고 차단 목록에 있다",
    },
    {
        "name": "img03_legit_bank",
        "title": "우리은행",
        "lines": [
            "[우리은행]",
            "",
            "11월 카드 이용대금",
            "452,300원이",
            "12월 15일 출금 예정입니다.",
            "",
            "잔액을 확인해주세요.",
        ],
        "truth": {
            "accounts": [],
            "phones": [],
            "urls": [],
            "institutions": ["우리은행"],
        },
        "expect": "LOW",
        "note": "실제로 오는 안내문. 오탐이 나면 안 된다",
    },
    {
        "name": "img04_transfer_receipt",
        "title": "이체 확인",
        "lines": [
            "이체가 완료되었습니다",
            "",
            "받는분  김민수",
            "은행    가상은행",
            "계좌    000-0000-0002-02",
            "금액    1,500,000원",
            "일시    2026.12.04 13:40",
        ],
        "truth": {
            "accounts": ["000-0000-0002-02"],
            "phones": [],
            "urls": [],
            "institutions": ["가상은행"],
        },
        "expect": "HIGH",
        "note": "이체 확인 화면. 계좌가 목업 사기 목록에 있다",
    },
    {
        "name": "img05_delivery_short_url",
        "title": "1588-1255",
        "lines": [
            "[CJ대한통운]",
            "",
            "주소지가 정확하지 않아",
            "배송이 보류되었습니다.",
            "",
            "아래에서 주소를 다시",
            "입력해주세요",
            "",
            "https://bit.ly/3xQw9Zk",
        ],
        "truth": {
            "accounts": [],
            "phones": ["1588-1255"],
            "urls": ["https://bit.ly/3xQw9Zk"],
            "institutions": ["CJ대한통운"],
        },
        "expect": "HIGH",
        "note": "공식 대표번호로 신뢰를 주지만 단축 URL로 주소 입력을 요구한다",
    },
)

WIDTH, HEIGHT = 640, 820
BG = (242, 243, 245)
BUBBLE = (255, 255, 255)
INK = (28, 30, 33)
MUTED = (120, 124, 130)
LINK = (24, 92, 200)


def load_font(size: int):
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    raise SystemExit("한글 폰트를 찾지 못했습니다. FONT_CANDIDATES에 경로를 추가하세요.")


def draw_case(case: dict, scale: float = 1.0) -> Image.Image:
    width, height = int(WIDTH * scale), int(HEIGHT * scale)
    body = load_font(int(30 * scale))
    header = load_font(int(24 * scale))

    image = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(image)

    pad = int(28 * scale)
    # Header bar, the way a message app shows the sender.
    draw.rectangle([0, 0, width, int(84 * scale)], fill=(255, 255, 255))
    draw.text((pad, int(30 * scale)), case["title"], font=header, fill=MUTED)
    draw.line([0, int(84 * scale), width, int(84 * scale)], fill=(225, 227, 230))

    top = int(120 * scale)
    line_height = int(46 * scale)
    text_height = line_height * len(case["lines"]) + pad * 2
    draw.rounded_rectangle(
        [pad, top, width - pad * 3, top + text_height],
        radius=int(18 * scale),
        fill=BUBBLE,
    )

    y = top + pad
    for line in case["lines"]:
        colour = LINK if line.startswith("http") else INK
        draw.text((pad * 2, y), line, font=body, fill=colour)
        y += line_height
    return image


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    index = []
    for case in CASES:
        path = OUT / f"{case['name']}.png"
        draw_case(case).save(path)
        entry = {
            "file": path.name,
            "expect": case["expect"],
            "note": case["note"],
            "truth": case["truth"],
        }
        if "--small" in sys.argv:
            small = OUT / f"{case['name']}_small.png"
            draw_case(case, scale=0.5).save(small)
            entry["small"] = small.name
        index.append(entry)
        print(f"  {path.name}  {path.stat().st_size // 1024}KB  기대 {case['expect']}")

    (OUT / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"\n{len(index)}장 + index.json -> {OUT}")


if __name__ == "__main__":
    main()
