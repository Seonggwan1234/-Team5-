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

## 7. 결정 사항 — **B 기준으로 확정**

| # | 항목 | 확정 |
|---|---|---|
| 1 | Python 버전 | **B 기준 3.12.** B 코드(`StrEnum`, `str \| None`)는 그대로 두고 A가 환경을 맞췄다. `conda create -n safefamily python=3.12` |
| 2 | `APP_INSTALL_REQUEST` | **추가하지 않음.** `RiskType` 8종 유지. 앱 설치는 `PERSONAL_INFO_REQUEST`로 분류하고 문구에 "앱 설치"를 넣는다 |
| 3 | 택배 사칭 | **`INSTITUTION_IMPERSONATION`.** 택배사를 `official_phones`에 넣어 같은 경로로 처리 |
| 4 | `LOW`의 `reasons` | **항상 빈 배열.** `MANIPULATED_IMAGE`는 0점이라 단독이면 `LOW`가 되므로 그때는 버린다. 점수 있는 근거와 같이 나올 때만 남는다 |
| 5 | 가족 알림 문구 | **B가 만든다.** 응답에 `family_summary` 없음. 아래 매핑 표를 그대로 쓰면 된다 |
| 6 | `official_contact` 필드 | **만들지 않음.** `schemas.py`에 없으므로 기관 대표번호는 `actions` 문장 안에 넣는다 |
| 7 | `backend/data/mock_fraud.json` | **B의 파일을 A가 이어받아 채운다.** 키 구조(`fraud_accounts`, `fraud_phones`, `blocked_urls`, `official_phones`)는 B가 만든 그대로 유지 |
| 8 | 입력 한도 | **B와 동일.** `MAX_TEXT_LENGTH=10000`, `MAX_IMAGE_BYTES=10MB`. `check_input()`이 A에서도 같은 기준으로 막는다 |

### 5번용 — `risk_type` → 가족 알림 문구 (B가 복사해서 쓰면 됨)

```python
ALERT_TEXT = {
    "FAMILY_IMPERSONATION": "가족을 사칭한 의심 메시지가 감지됐습니다",
    "INSTITUTION_IMPERSONATION": "기관을 사칭한 의심 메시지가 감지됐습니다",
    "FRAUD_ACCOUNT": "사기 이력이 있는 계좌가 발견됐습니다",
    "FRAUD_PHONE": "사기 이력이 있는 번호가 발견됐습니다",
    "MALICIOUS_URL": "의심스러운 인터넷 주소가 발견됐습니다",
    "MONEY_REQUEST": "돈을 보내달라는 요구가 감지됐습니다",
    "PERSONAL_INFO_REQUEST": "개인정보나 앱 설치를 요구하는 메시지가 감지됐습니다",
    "MANIPULATED_IMAGE": "변조된 것으로 보이는 이미지가 감지됐습니다",
}
```

원문·근거 문구는 넣지 않는다. 유형과 시각만 가족에게 간다.

### 프론트 확인만 남은 것 (코드는 안 막힘)

- 앱 설치 요구가 "개인정보 요구"로 표시된다. 화면 라벨이 어색하면 2번을 다시 본다.
- 택배 문자가 "기관 사칭"으로 표시된다. 같은 이유로 3번을 다시 본다.
- 기관 대표번호가 문장 안에 있다. "전화 걸기" 버튼을 만들려면 6번을 다시 본다.

## 8. 지킬 것

- 원문·OCR 결과를 로그에 쓰지 않는다. 이미지는 처리 후 저장하지 않는다.
- 외부 LLM에는 마스킹된 텍스트만 보낸다.
- **이미지는 마스킹 없이 OCR API로 나간다.** 피할 수 없음. 발표에서 "텍스트는 마스킹 후 전송, 이미지는 OCR API에 원본 전송"으로 정확히 말한다.
- 실패하면 `LOW`가 아니라 예외.
