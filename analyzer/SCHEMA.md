# SAFE FAMILY — `analyze()` 응답 형식

> 기준: 「SAFE FAMILY 백엔드 역할 분담.md」 + 「분석 파이프라인 작업목록 v2」
> 이 문서와 `analyzer/contract.py`가 유일한 기준이다. 바꿀 때는 B·프론트에 먼저 말한다.

## 1. 함수

```python
from analyzer import analyze, AnalysisError

result = analyze(text="엄마 나 폰 고장나서...", image=image_bytes)  # 둘 중 하나는 필수
```

| 항목 | 값 |
|---|---|
| 입력 | `text: str \| None`, `image: bytes \| None` — 둘 다 없으면 `ValueError` |
| 출력 | `dict` (`AnalysisResult`) |
| 실패 | `AnalysisError`. **절대 `LOW`로 돌려주지 않음** → B가 캐시 또는 "지금 확인할 수 없어요" |
| 응답 시간 | 최대 8초 |
| 언어 | Python 3.9+ (B가 같은 프로세스에서 직접 호출) |
| 지금 상태 | **고정 가짜 응답.** 실제 엔진 교체 시 `analyzer/__init__.py` 한 줄만 바뀜 |

## 2. 응답

```json
{
  "risk_level": "HIGH",
  "reasons": [
    {"type": "FAMILY_IMPERSONATION", "evidence": "처음 보는 번호인데 자녀라고 하면서 폰이 고장났다고 해요"},
    {"type": "MONEY_REQUEST", "evidence": "급하게 돈을 보내 달라고 해요"}
  ],
  "actions": ["답장하지 말고, 저장해 둔 번호로 가족에게 직접 전화하세요", "송금을 멈추세요"],
  "detected_at": "2026-12-04T14:32:00+09:00"
}
```

키는 이 4개뿐. 더 있거나 빠지면 `validate_result()`가 예외를 던진다.

| 필드 | 규칙 |
|---|---|
| `risk_level` | `LOW` / `CAUTION` / `HIGH` — **대문자** |
| `reasons` | 최대 3개, `REASON_PRIORITY` 순 정렬, 타입 중복 없음. `reasons[0].type`이 B의 알림 `risk_type` |
| `reasons[].evidence` | 쉬운 말 한 줄. **계좌번호 전체·이름은 넣지 않음** |
| `actions` | 1~3개. 타입별 고정 문구(`ACTION_TEXT`), `reasons` 순서 그대로. LLM이 쓰지 않음 |
| `detected_at` | **A가 반환 직전 채움.** ISO 8601, `+09:00` 고정 |

`LOW`면 `reasons`는 빈 배열, `actions`는 기본 안내 1개. "안전합니다"라고 쓰지 않는다.

## 3. `reasons[].type` (9종)

| 타입 | 점수 | 판단 주체 |
|---|---|---|
| `FRAUD_ACCOUNT` | 4 | 코드 (목업 사기 이력 일치) |
| `FRAUD_PHONE` | 4 | 코드 (목업 사기 이력 일치) |
| `MALICIOUS_URL` | 4 | 코드 (목업 차단 목록 일치) |
| `FAMILY_IMPERSONATION` | 2 | LLM |
| `INSTITUTION_IMPERSONATION` | 2 | 코드 + LLM (택배사 사칭도 여기) |
| `MONEY_REQUEST` | 2 | LLM |
| `PERSONAL_INFO_REQUEST` | 2 | LLM |
| `APP_INSTALL_REQUEST` | 2 | LLM — **신규 (결정 필요 #1)** |
| `MANIPULATED_IMAGE` | 0 | 생성 탐지 API. `reasons`에만 표시, `risk_level`은 안 바꿈 |

**합계 4점 이상 `HIGH`, 2~3점 `CAUTION`, 0~1점 `LOW`.**
정렬 순서: `FAMILY` → `INSTITUTION` → `FRAUD_ACCOUNT` → `FRAUD_PHONE` → `MALICIOUS_URL` → `MONEY` → `PERSONAL_INFO` → `APP_INSTALL` → `MANIPULATED_IMAGE`

## 4. 처리 순서

```
이미지 → OCR(3초) ┐
                  ├→ 추출(전화·계좌·URL) → 대조 → 마스킹 → LLM(4초) → 점수 합산 → 정렬 → 결과
텍스트 ───────────┘
```
**대조가 마스킹보다 먼저여야 한다.** 순서를 바꾸면 계좌·번호를 대조할 수 없다.

## 5. B가 가져다 쓰는 법

```python
from analyzer import analyze, AnalysisError

try:
    result = analyze(text=text, image=image_bytes)
except AnalysisError:
    ...  # 캐시 또는 "지금 확인할 수 없어요". LOW로 바꾸지 않는다
except ValueError:
    ...  # 입력이 둘 다 비었음 → 400

risk_type = result["reasons"][0]["type"] if result["reasons"] else None
```

가짜 응답 강제·지연 (프론트 로딩화면 테스트용):
```bash
ANALYZER_FAKE_LEVEL=HIGH   # HIGH | CAUTION | LOW
ANALYZER_FAKE_DELAY=3      # 초
```

## 6. 결정 필요 (B·프론트 확인 후 확정)

| # | 항목 | 지금 코드 | 확인할 것 |
|---|---|---|---|
| 1 | `APP_INSTALL_REQUEST` 추가 | 추가함 (2점) | 기준 문서엔 없는 9번째 타입. 프론트가 이 타입 라벨을 처리하는지. 안 되면 `PERSONAL_INFO_REQUEST`로 합침 |
| 2 | `detected_at` 주인 | A가 채움 | B가 HTTP 계층에서 덮어쓸 거면 A는 빼도 됨 |
| 3 | 택배 사칭 타입 | `INSTITUTION_IMPERSONATION` | 별도 `DELIVERY_IMPERSONATION`이 필요한지. 화면 문구가 "기관"이면 어색할 수 있음 |
| 4 | `LOW` + `MANIPULATED_IMAGE` | 허용 | 기준 문서는 "`LOW`면 `reasons` 빈 배열"인데 `MANIPULATED_IMAGE`는 0점이라 모순. 이 경우만 예외로 둠 |
| 5 | 가족 알림 문구 | B가 만듦 | 응답에 `family_summary`가 없다. B가 `reasons[0].type` → 한국어 문구 매핑을 가져야 함 |
| 6 | `official_contact` 구조 | 없음 | 기관 대표번호를 `actions` 문장 안에 넣었다. 화면에 "전화 걸기" 버튼이 필요하면 별도 필드로 빼야 함 |

## 7. 지킬 것

- 원문·OCR 결과를 로그에 쓰지 않는다. 이미지는 처리 후 저장하지 않는다.
- 외부 LLM에는 마스킹된 텍스트만 보낸다.
- **이미지는 마스킹 없이 OCR API로 나간다.** 피할 수 없음. 발표에서 "텍스트는 마스킹 후 전송, 이미지는 OCR API에 원본 전송"으로 정확히 말한다.
- 실패하면 `LOW`가 아니라 예외.
