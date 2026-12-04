# SAFE FAMILY — analyze() 응답 형식 (A ↔ B 합의안)

> 이 문서와 `analyzer/contract.py`가 기준이다. 합의 후에는 둘 다 말없이 바꾸지 않는다.
> 기존 두 문서(A 작업목록 · 백엔드 역할 분담)의 충돌을 이 형식으로 정리했다.

## 1. 함수 형태

```python
from analyzer import analyze, AnalysisError

result = analyze(text="엄마 나 폰 고장나서...", image=image_bytes)  # 둘 중 하나는 필수
```

| 항목 | 값 |
|---|---|
| 입력 | `text: str \| None`, `image: bytes \| None` (JPEG·PNG 원본 바이트) — 둘 다 없으면 `ValueError` |
| 출력 | `dict` (아래 형식, `AnalysisResult`) |
| 실패 | `AnalysisError` 예외. **절대 `low`로 돌려주지 않음** → B가 데모 캐시 또는 503으로 처리 |
| 응답 시간 | 최대 8초 (B의 HTTP 타임아웃은 10초 이상) |
| 언어 | Python 3.9+ (B가 같은 프로세스에서 직접 호출) |
| 지금 상태 | **가짜 응답** 반환. 실제 엔진으로 바꿀 때 `analyzer/__init__.py` 한 줄만 바뀌고 B 코드는 그대로 |

## 2. 응답 예시 (high)

```json
{
  "risk_level": "high",
  "scam_type": "family_impersonation",
  "impersonated": "자녀",
  "requested_actions": ["송금"],
  "reasons": [
    {"type": "family_impersonation", "text": "자녀라고 하면서 처음 보는 번호로 보냈어요"},
    {"type": "money_request", "text": "급하게 돈을 보내 달라고 해요"},
    {"type": "fraud_account", "text": "사진 속 계좌가 사기 신고 목록에 있어요"}
  ],
  "actions": ["송금을 멈추세요", "자녀의 원래 번호로 직접 전화해서 확인하세요", "이 번호로 답장하지 마세요"],
  "official_contact": null,
  "matched_case": {"summary": "울산 60대 여성이 ... 300여만 원 피해 (2026년 6월)", "source_url": "https://news.nate.com/view/20260722n01674"},
  "family_summary": "가족을 사칭한 의심 메시지가 감지됐습니다"
}
```

caution·low 예시: `analyzer/fixtures/caution.json`, `analyzer/fixtures/low.json`

## 3. 필드

| 필드 | 타입 | 값 / 규칙 | 누가 보나 |
|---|---|---|---|
| `risk_level` | str | `low` · `caution` · `high` | 본인·가족 |
| `scam_type` | str \| null | `family_impersonation` · `institution_impersonation` · `delivery` · `other`. **low면 null, caution·high면 반드시 값** | 가족 알림 유형 |
| `impersonated` | str \| null | 가족 사칭이면 `자녀` · `배우자` · `기타 가족` 중 하나, 기관·택배면 기관명, 모르면 null | 본인 |
| `requested_actions` | str[] | `송금` · `신분증` · `앱 설치` · `링크 클릭` · `개인정보` (중복 없음) | 본인 |
| `reasons` | {type, text}[] | 최대 3개, caution·high면 1개 이상. `text`는 쉬운 말 한 문장 | **본인만** |
| `actions` | str[] | 1~3개. **`actions[0]`을 큰 글씨로** | 본인 |
| `official_contact` | {name, phone, url} \| null | 검증된 기관 목록에서만 채움. 가족 사칭이면 항상 null | 본인 (전화 버튼) |
| `matched_case` | {summary, source_url} \| null | 출처 있는 공개 사례 1건. low면 null | 본인 |
| `family_summary` | str \| null | `scam_type`별 **고정 문구**(아래). low면 null | **가족 알림 본문** |

`reasons[].type` 값:
`family_impersonation` · `institution_impersonation` · `delivery_impersonation` · `money_request` · `personal_info_request` · `app_install_request` · `urgency` · `suspicious_url` · `official_mismatch` · `fraud_account` · `fraud_phone` · `manipulated_image`(참고 표시만, 판정 미반영)

`family_summary` 고정 문구:

| scam_type | 문구 |
|---|---|
| family_impersonation | 가족을 사칭한 의심 메시지가 감지됐습니다 |
| institution_impersonation | 기관을 사칭한 의심 메시지가 감지됐습니다 |
| delivery | 택배를 사칭한 의심 메시지가 감지됐습니다 |
| other | 사기가 의심되는 메시지가 감지됐습니다 |

## 4. B가 할 일 (A 응답을 받은 뒤)

- HTTP 응답에 `detected_at`(ISO 8601, +09:00)을 **B가 붙인다**. A는 시각을 넣지 않는다.
- **저장·알림에는 `risk_level`, `scam_type`, `family_summary`, `detected_at`만** 쓴다.
  `reasons`·`actions`·`impersonated`는 원문 내용이 섞일 수 있으므로 본인 화면에만 보내고 저장하지 않는다.
- 가족 알림 조건: `risk_level == "high"` + 동의 상태 (B 판단).
- `AnalysisError` → 데모 샘플이면 캐시 응답, 아니면 503 + "잠시 후 다시 시도" 안내.

## 5. 가짜 응답 쓰는 법 (지금 바로 연결 가능)

| 입력 | 결과 |
|---|---|
| 텍스트에 `엄마` · `아빠` · `폰 고장` · `송금` · `입금` 등 | high |
| 텍스트에 `http` · `링크` · `건강보험` · `환급` · `택배` 등 | caution |
| 그 외 텍스트 | low |
| 이미지만 | high (데모 시나리오) |

환경변수: `ANALYZER_FAKE_LEVEL=high|caution|low`(강제), `ANALYZER_FAKE_DELAY=3`(로딩 화면 테스트용 지연, 초)

> caution 예시의 `1577-1000`은 개발용 값이다. 실제 엔진은 공식 홈페이지에서 확인한 기관 목록 값만 쓴다.

## 6. 기존 문서와 바뀐 점

| 백엔드 역할 분담 문서 | 이 합의안 |
|---|---|
| `LOW` · `CAUTION` · `HIGH` | `low` · `caution` · `high` (모든 enum 소문자) |
| `reasons[].evidence` | `reasons[].text` (본인에게 보여 줄 쉬운 문장) |
| `FAMILY_IMPERSONATION` 등 대문자 | 소문자 snake_case |
| `MALICIOUS_URL` | `suspicious_url` (실제로는 공식 도메인 불일치 + 단축 URL 확인) |
| `detected_at`이 분석 응답에 있음 | B가 HTTP 응답에서 붙임 |
| — | `scam_type`, `impersonated`, `requested_actions`, `official_contact`, `matched_case`, `family_summary` 추가 |

| A 작업목록 | 이 합의안 |
|---|---|
| `reasons`: 문자열 배열 | `{type, text}` 배열 (알림·통계용 유형 코드 포함) |
| `what_to_do`: 한 문장 | `actions`: 1~3개 배열, 첫 항목이 핵심 |
| `analyze(text, image=None)` | `text`도 None 허용 (이미지만 공유하는 경우) |

## 7. B와 확인할 것

- [ ] 개발 언어 Python 맞는지, 버전 3.9 이상인지
- [ ] 가족 알림을 `impersonated`(예: 자녀)와 묶을지? 묶으면 **기관 사칭 고위험은 알림이 안 감** → 묶지 않는 것을 제안
- [ ] 이미지 크기 제한(예: 10MB)과 형식 검사는 B에서
- [ ] 소문자 enum으로 통일 동의 (프론트도 같이)
