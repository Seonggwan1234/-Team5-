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

## 6. B의 코드와 맞춘 부분

`backend/app/schemas.py`가 pydantic으로 이 응답을 검증한다. **키나 타입이 하나라도 다르면 500이 된다.** 맞춘 결과:

| 항목 | 결과 |
|---|---|
| `risk_level` 대문자 | 일치 |
| `reasons[{type, evidence}]` | 일치 |
| `actions: list[str]` | 일치 |
| `detected_at` ISO+09:00 | 일치 (B는 안 주면 직접 채움, A가 채운 값을 KST로 정규화) |
| `APP_INSTALL_REQUEST` | **제거함.** B의 `RiskType`에 없어서 보내면 500. `PERSONAL_INFO_REQUEST`로 분류하고 문구에 "앱 설치"를 넣었다 |
| 모듈 위치 | `backend/analyzer/`. Dockerfile 빌드 컨텍스트가 `backend/`라 루트에 두면 이미지에 안 들어간다 |
| `ANALYZER_PATH` | `analysis:analyze` → `analyzer:analyze`로 고쳤다 |

## 7. 결정 필요 (B·프론트 확인 후 확정)

| # | 항목 | 지금 코드 | 확인할 것 |
|---|---|---|---|
| 1 | **Python 버전** | A는 3.9+, B는 3.11+ | B가 `StrEnum`·`str \| None`을 써서 로컬(3.9/3.10)에서 B 테스트가 안 돌아간다. `class RiskType(str, Enum)`으로 바꾸면 3.9에서도 되고 동작은 같다. 아니면 다들 3.12를 깐다. **14:30 연결 전에 정해야 함** |
| 2 | `APP_INSTALL_REQUEST` 타입 | 없음 | 데모 핵심이 "원격제어 앱 설치"다. `RiskType`에 추가할지, 지금처럼 `PERSONAL_INFO_REQUEST` 문구에 섞을지 |
| 3 | 택배 사칭 타입 | `INSTITUTION_IMPERSONATION` | 별도 `DELIVERY_IMPERSONATION`이 필요한지. 화면 문구가 "기관"이면 어색할 수 있음 |
| 4 | `LOW` + `MANIPULATED_IMAGE` | 허용 | 기준 문서는 "`LOW`면 `reasons` 빈 배열"인데 `MANIPULATED_IMAGE`는 0점이라 모순. 이 경우만 예외로 둠 |
| 5 | 가족 알림 문구 | B가 만듦 | 응답에 `family_summary`가 없다. B가 `reasons[0].type` → 한국어 문구 매핑을 가져야 함 |
| 6 | `official_contact` 구조 | 없음 | 기관 대표번호를 `actions` 문장 안에 넣었다. 화면에 "전화 걸기" 버튼이 필요하면 별도 필드로 빼야 함 |
| 7 | 데이터 파일 주인 | B가 `backend/data/mock_fraud.json` 선점 | v2 문서는 A가 만들기로 돼 있다. A가 이 파일에 `official_phones`를 10곳 이상으로 늘리고 `blocked_urls`를 채우는 쪽으로 가는 게 맞는지 |
| 8 | 입력 한도 | B가 `MAX_TEXT_LENGTH=10000`, `MAX_IMAGE_BYTES=10MB` | A도 같은 한도로 자르면 되는지 |

## 8. 지킬 것

- 원문·OCR 결과를 로그에 쓰지 않는다. 이미지는 처리 후 저장하지 않는다.
- 외부 LLM에는 마스킹된 텍스트만 보낸다.
- **이미지는 마스킹 없이 OCR API로 나간다.** 피할 수 없음. 발표에서 "텍스트는 마스킹 후 전송, 이미지는 OCR API에 원본 전송"으로 정확히 말한다.
- 실패하면 `LOW`가 아니라 예외.
