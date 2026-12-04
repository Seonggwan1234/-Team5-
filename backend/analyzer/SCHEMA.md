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
| `PERSONAL_INFO_REQUEST` | 2 | LLM (앱 설치 요구도 여기) |
| `SUSPICIOUS_LINK` | 2 | 코드 (단축 주소) |
| `MANIPULATED_IMAGE` | 0 | 생성 탐지 API. `reasons`에만 표시, `risk_level`은 안 바꿈 |

**합계 4점 이상 `HIGH`, 2~3점 `CAUTION`, 0~1점 `LOW`.**
정렬 순서: `FAMILY` → `INSTITUTION` → `FRAUD_ACCOUNT` → `FRAUD_PHONE` → `MALICIOUS_URL` → `MONEY` → `PERSONAL_INFO` → `SUSPICIOUS_LINK` → `MANIPULATED_IMAGE`

### `SUSPICIOUS_LINK` — 왜 넣었고, 무엇을 포기했나

공개된 실제 사례를 돌려보니 **돈도 기관도 계좌도 없이 링크만 있는 사기**를 하나도 못 잡았다. 부고 사칭, 청첩장 사칭, 상품권 당첨이 그렇다. 코드는 근거를 만들 수 없고, Claude에게는 물어볼 질문이 없다(질문 4개가 전부 사칭·송금·개인정보).

부고 사칭은 특히 중요하다. 공개 보도상 **피해자의 80~90%가 50대 이상**으로, 이 서비스가 겨냥하는 사용자다.

그래서 단축 주소를 근거로 올린다. **2점이다.** 줄여 놓은 주소는 어디로 가는지 알 수 없다는 뜻이지 사기라는 증거가 아니다. 혼자서는 `CAUTION`에 그치고, 다른 근거가 있을 때만 `HIGH`가 된다. **가족 알림은 `HIGH`에서만 나가므로**(`app/db.py`) 이 오탐이 자녀에게 가는 일은 없다.

**포기한 것**: 정상 문자도 단축 주소를 쓴다. 네이버 예약 확인, 통신사 요금 안내, 도서관 반납 안내가 그렇다. 코드는 줄여 놓은 주소의 목적지를 볼 수 없으므로 **보낸 곳이 어디든 똑같이 `CAUTION`이 된다.** 샘플에 일부러 5건을 넣어 쟀고, 5건 모두 `CAUTION`으로 나온다. 숨기지 않고 따로 센다.

차단 목록에 이미 걸린 주소에는 올리지 않는다. 링크 하나에 근거 두 개를 쓰면 세 칸뿐인 `reasons`가 낭비된다.

## 4. 처리 순서

기준: 「SAFE FAMILY API 정리 (Claude 기준)」. 경로가 두 개다.

**글만 들어온 경우**
```
extract.py → verify.py → mask.py → llm.py(7초) → contract.build_result()
  추출         대조        마스킹      판정           점수·정렬·문구·시각
```

**이미지가 들어온 경우** (글이 함께 올 수 있다)
```
extract.py → mask.py → llm.py(7초) → 합치기 → verify.py → contract.build_result()
  글에서      글 가리고   Claude 1회    글+사진    대조        점수·정렬·문구·시각
  추출                  (이미지+마스킹된 글)
```

**글에서 찾은 식별자와 Claude가 사진에서 읽은 식별자를 합친 뒤 대조한다**
(`Extracted.merged_with`). 사진에서 읽은 것만 대조하면, 사기 계좌가 적힌 문자에
아무 사진이나 붙이는 것만으로 목록 대조를 건너뛴다. 같은 문자가 글만일 때 HIGH,
사진을 붙이면 LOW가 나왔다. `test_engine.py`의
`test_fraud_account_in_the_text_still_counts_when_an_image_is_attached`가 막는다.

**목록에 없는 기관을 사칭한 경우에도 판단을 버리지 않는다.** 사기범은 우리 목록의
12개 기관에만 머물지 않는다. 실제 사례는 `환경관리과`, `서민금융지원`처럼 지자체
부서나 없는 이름을 쓴다. 기관 정보가 없으면 이름과 번호를 빼고 "그 기관 공식
홈페이지에서 대표번호를 찾아 확인하세요"로 안내한다
(`contract.INSTITUTION_ACTION_UNKNOWN`). 전에는 여기서 `ValueError`가 나서 해당
유형 전체가 503으로 돌아갔다.

**대조(verify)가 마스킹(mask)보다 먼저여야 한다.** 순서를 바꾸면 계좌·번호가 이미 `[계좌]`로 바뀌어 사기 이력과 대조할 수 없다.

이미지 경로에서는 Claude가 글자를 읽고 의미를 판단하는 일을 **한 번의 호출로** 처리한다. 별도 OCR 서비스가 없다. Claude가 읽어 온 번호·계좌·주소를 코드가 받아서 목록과 대조한다.

| 모듈 | 하는 일 | 상태 |
|---|---|---|
| `extract.py` | 전화·계좌·URL·주민번호를 정규식으로 찾고 **문자 위치(span)까지 보관** | 완료 |
| `verify.py` | 사기 이력·차단 목록·공식 기관 번호·도메인 대조. **코드가 판단** | 완료 |
| `mask.py` | `extract`가 찾은 span을 그대로 써서 치환. 외부로는 이것만 나감 | 완료 |
| `llm.py` | Claude 호출. 글자 읽기(`extracted`) + 네 가지 판단(`signals`) | 완료 |
| `engine.py` | 위 전부를 묶은 실제 `analyze()` | 완료 |
| `genai_check.py` | Sightengine `genai`. 0점, 참고 표시만 | 완료 (버릴 1순위) |
| 예비 OCR | Upstage. Claude가 숫자를 흐리게 읽을 때만 | 미작업 (예비) |

### 정규식에서 주의한 것

- ``를 쓰면 안 된다. **한글이 `\w`로 취급**되어 `5678로`처럼 조사가 붙으면 경계가 생기지 않는다. `(?<![\d-])`, `(?![\d-])`로 대신했다.
- 전화번호를 계좌보다 **먼저** 찾는다. 둘 다 "하이픈으로 끊긴 10~11자리"라 겹치는데, 전화번호가 접두사(`01x`, `0x`, `1xxx`)로 더 좁은 조건이다.
- 계좌는 숫자 10~16자리만 인정한다. 그 아래는 날짜(`2026-12-04`)나 금액이다.
- URL을 가장 먼저 찾는다. 링크 안의 숫자가 계좌로 잡히면 안 된다.

### Claude 호출에서 바뀐 것 — **`temperature`를 쓸 수 없다**

v2 문서는 "temperature 0으로 설정"이라고 적었지만 **`claude-opus-5`는 `temperature`·`top_p`를 보내면 400**이다. 이 파라미터는 모델에서 제거됐다. 대신:

| 원래 의도 | 실제 방법 |
|---|---|
| 출력 흔들림 방지 | `output_config.format` = JSON 스키마. 모델이 형식을 벗어날 수 없다 |
| 같은 입력 → 같은 출력 | 스키마 + `effort: "low"` + `thinking: disabled` |
| JSON 파싱 실패 시 1회 재시도 | **하지 않는다.** 7초 타임아웃 뒤 재시도하면 8초 예산을 넘긴다 (`max_retries=0`) |

모델이 하는 일은 **글자 읽기와 네 가지 예/아니오 판단뿐**이다. `risk_level`도 `actions` 문구도 모델이 쓰지 않는다. 점수는 `contract.py`가, 문구는 `ACTION_TEXT`가 만든다. 같은 입력에 항상 같은 안내 문장이 나오고, 원문 한 조각도 가족 알림에 섞이지 않는다.

거부(`stop_reason: "refusal"`)가 오면 `LOW`가 아니라 `AnalysisError`를 던진다. **서버측 fallback은 켜지 않았다** — 8초 예산 안에서 모델을 두 번 돌릴 수 없기 때문이다.

### 게이트웨이(타임리) 연동

모델을 직접 부르지 않고 게이트웨이를 거친다. **Anthropic 형식**이라 `anthropic` SDK에 `base_url`만 바꿔 끼운다.

```
LLM_BASE_URL=https://hello.timelyai.io/api/v2/chat/direct/anthropic
LLM_MODEL=claude-opus-5
ANTHROPIC_API_KEY=<타임리에서 받은 키>
```

**SDK는 `base_url` 뒤에 `/v1/messages`를 붙인다.** 게이트웨이가 그 경로를 받는지, 아니면 준 URL 자체가 POST 대상인지는 키를 넣고 한 번 찍어봐야 안다. 인증 헤더도 `x-api-key`인지 `Authorization: Bearer`인지 확인이 필요하다.

```bash
cd backend && python tools/probe_llm.py
```

프로브 결과 (2026-12-04 13:30 실측):

| 확인 | 결과 |
|---|---|
| `{base_url}/v1/messages` | **200** — SDK 기본 동작 그대로 맞다 |
| `{base_url}`로 바로 POST | 404 `지원하지 않는 경로입니다: POST /` |
| 인증 | `x-api-key`·`Authorization: Bearer` **둘 다 200**. 기본값(`x-api-key`) 유지 |
| 요청 파라미터 | 스키마 + `effort` + `thinking` **전부 통과**. 스위치 불필요 |
| 같은 입력 5회 | 판단 **매번 동일** |

응답 시간 (실측):

| 구간 | 시간 |
|---|---|
| `warmup()` (프로세스당 1회) | 2.55초 |
| 글만, 평균 | 2.6~3.2초 |
| 글만, 최대 | 4.8초 |
| B 서버 경유 첫 요청 | 6.11초 |
| B 서버 경유 이후 | 2.8~3.0초 |

**첫 요청이 6.11초**다. 8초 예산을 넘지는 않지만 여유가 2초뿐이다. 클라이언트 생성과 모듈 import 비용이 그 요청에 몰려서다. B가 서버 시작 시 `analyzer.warmup()`을 한 번 부르면 2.5초가 빠진다.

```python
from analyzer import warmup
warmup()   # 서버 startup에서 1회
```

클라이언트는 설정값으로 캐싱해 재사용한다. 호출마다 새로 만들면 TLS 핸드셰이크가 매번 일어나 첫 요청이 8초에 닿는다.

게이트웨이가 나중에 최신 필드를 막으면 **코드를 고치지 않고 `.env`만 바꿔서** 끌 수 있다:

| 스위치 | 비우면 |
|---|---|
| `LLM_STRUCTURED=0` | JSON 스키마 대신 프롬프트로 JSON을 요구하고, 코드 블록이 섞여 와도 파싱한다 |
| `LLM_EFFORT=` | `output_config.effort`를 보내지 않는다 (Haiku 4.5는 이걸 거부한다) |
| `LLM_THINKING=` | `thinking`을 보내지 않는다 |
| `LLM_TEMPERATURE=0` | 구형 모델이 뒤에 있으면 `temperature`를 쓸 수 있다 |
| `LLM_AUTH_BEARER=1` | 키를 `Authorization: Bearer`로 보낸다 |

### 이름 마스킹의 한계

`입금주`, `예금주`, `받는분`, `이름` 같은 **라벨 뒤에 오는 2~4음절만** 가린다. 문장 중간의 맨 이름("철수가 전화했어")은 못 가린다. 정규식으로는 불가능하다.

`mask.leaks(masked)`가 마스킹 후에도 남은 식별자를 돌려준다. **모델 호출 전에 이걸로 한 번 더 막고, 하나라도 남아 있으면 호출 자체를 중단한다.**

### 이미지는 가릴 수 없다

이미지는 **원본 그대로 Claude로 나간다.** 피할 수 없다. 이미지 경로에서는 Claude 응답의 `extracted`에 계좌·전화번호 원본이 들어 있다. 로그에 쓰지 않고, 대조가 끝나면 버린다.

발표에서 쓸 정확한 표현:

> 글은 이름·전화번호·계좌번호를 가린 뒤 전송, 이미지는 원본 전송

### AI 생성 탐지 (Sightengine)

**이미지 경로에서만, Claude 호출과 나란히 돈다.** 끝나고 부르면 그만큼 느려진다.

```
                 ┌→ Claude (글자 읽기 + 판단)  3~5초 ┐
이미지 ──────────┤                                  ├→ 대조 → 점수
                 └→ Sightengine (생성 여부) 1~2초   ┘
```

실측: 켰을 때 5.00초, 껐을 때 5.69초. **지연이 늘지 않는다.**

- `POST https://api.sightengine.com/1.0/check.json`에 `models=genai`
- 응답 `type.ai_generated` 0~1. `SIGHTENGINE_THRESHOLD`(기본 0.5) 이상이면 표시
- 타임아웃 3초. 넘으면 결과 없이 진행한다
- **어떤 실패도 예외를 던지지 않는다.** 키 없음, 타임아웃, 한도 초과, 모르는 응답 형태 전부 `None`을 돌려주고 분석은 그대로 이어진다. 작업목록에서 "버릴 1순위"라 **사라져도 아무것도 안 깨져야** 한다
- 무료 한도: 하루 500 operations, 월 2,000. 이미지 1장에 5 operations → **하루 100장**

`MANIPULATED_IMAGE`는 **0점이다.** `risk_level`을 바꾸지 않는다. 생성 이미지 탐지기는 어르신에게 "이 사진은 가짜입니다"라고 말할 만큼 믿을 게 못 된다.

그래서 이 표시는 **다른 근거가 이미 위험을 올렸을 때만** 화면에 나온다. 혼자뿐이면 `LOW`가 되고, `LOW`는 `reasons`를 비우므로 표시가 사라진다.

```
FRAUD_ACCOUNT + MANIPULATED_IMAGE  → HIGH, 둘 다 표시
MANIPULATED_IMAGE 혼자             → LOW, 표시 없음
```

끄려면 `.env`에 `SIGHTENGINE_ENABLED=0`. 키를 비워도 같다.

### 공식 기관 번호

`backend/data/mock_fraud.json`의 `official_phones` 12곳은 **전부 각 기관 공식 홈페이지에서 확인했다.** 확인한 페이지를 `source`에 적어 뒀다.

| 기관 | 대표번호 | 공식 도메인 |
|---|---|---|
| 경찰청 | 112 | police.go.kr |
| 금융감독원 | 1332 | fss.or.kr |
| 한국인터넷진흥원 | 118 | kisa.or.kr |
| 국민건강보험공단 | 1577-1000 | nhis.or.kr |
| 국민연금공단 | 1355 | nps.or.kr |
| 국세청 | 126 | nts.go.kr, hometax.go.kr |
| 검찰청 | 1301 | spo.go.kr |
| 정부24 | 1588-2188 | gov.kr, minwon.go.kr |
| 우체국 | 1588-1300 | epost.go.kr |
| CJ대한통운 | 1588-1255 | cjlogistics.com, doortodoor.co.kr |
| 한진택배 | 1588-0011 | hanjin.com |
| 롯데글로벌로지스 | 1588-2121 | lotteglogis.com |

기관은 공식 도메인을 여러 개 쓴다. 국세청은 `nts.go.kr`과 `hometax.go.kr`을 둘 다 쓰므로 하나만 등록하면 **실제 홈택스 안내문이 사칭으로 잡힌다.** 그래서 `domains`는 배열이다.

`verified: false`인 기관이 생기면 사칭 **탐지는 하지만** 번호를 말하지 않고 이 문구로 대체한다:

> 문자의 전화번호 말고, {기관명} 공식 홈페이지에서 대표번호를 찾아 확인하세요

틀린 번호로 어르신을 안내하는 것이 번호를 안 주는 것보다 나쁘기 때문이다.

### 검증 결과 (게이트웨이 경유 실측)

**글 28건** — `python tools/run_samples.py`

| 지표 | 기준 | 결과 |
|---|---|---|
| 사기 13건 중 CAUTION 이상 | 8건 이상 | **13건** |
| 사기 13건 중 HIGH | 6건 이상 | **9건** |
| 정상 10건(단축 주소 없음) 중 CAUTION 오탐 | 2건 이하 | **0건** |
| 정상 15건 중 HIGH 오탐 | 0건 | **0건** |
| 8초 초과 | 0건 | **0건** |

평균 3.11초, 최대 5.10초.

단축 주소가 들어간 정상 5건은 **5건 모두 `CAUTION`**이다. 위 `SUSPICIOUS_LINK` 절에 적은 대로 의도한 동작이라 오탐 수에 넣지 않고 따로 적는다. 숨기면 숫자가 거짓말이 된다.

**공개된 실제 사례 12건** — 커밋하지 않는다. 경보에 인용된 전화번호가 들어 있다.

| 지표 | 결과 |
|---|---|
| CAUTION 이상 | **12건 중 9건** |
| HIGH | 5건 |

못 잡은 3건이 부고·청첩장·상품권이었고, 그래서 `SUSPICIOUS_LINK`를 넣었다. 출처는 KISA 보호나라, 금융감독원 소비자경보, 정책브리핑, 언론 보도다.

**이미지 5장** — `python tools/run_images.py`

| 지표 | 결과 |
|---|---|
| 계좌·전화번호·주소·기관명을 한 자리도 안 틀리고 읽음 | **12개 중 12개** |
| 원본에 없는 값을 적은 횟수 | **0** |
| 판정이 기대와 같은 이미지 | **5장 중 5장** |

평균 4.28초, 최대 5.54초.

발표에서는 백분율이 아니라 건수로 말한다. 20건에서 나온 백분율은 있는 것보다 정확해 보인다.

## 5. B가 가져다 쓰는 법

진입점이 두 개다. 시그니처와 응답 형식이 같아서 B 코드는 어느 쪽이든 똑같다.

```
ANALYZER_PATH=analyzer:analyze        # 실제 엔진 (LLM_API_KEY 필요)
ANALYZER_PATH=analyzer:fake_analyze   # 고정 가짜 응답 3종
```

`ANALYZER_SKIP_LLM=1`을 주면 실제 엔진이 **정규식·목록 대조만**으로 돌아간다. 키가 없을 때 쓰면 되지만, 그 상태로는 가족 사칭과 송금 요구를 못 잡는다 (계좌·URL 대조만 남는다).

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
| 9 | LLM 모델 | **`claude-opus-5`.** API 정리 문서의 `claude-haiku-5-5`·`claude-sonnet-5-5`는 **존재하지 않는 ID**다. 실제 Haiku는 `claude-haiku-4-5`($1/$5) 하나뿐이고, 그 모델은 `output_config.effort`를 받지 않는 대신 `temperature`를 받는다 — 호출 코드가 달라진다 |
| 10 | `actions` 문구 주인 | **코드 고정 문구(`ACTION_TEXT`).** API 정리 문서 §2는 Claude가 쓰게 했지만, 같은 입력에 같은 문장이 나와야 하고 원문이 섞이면 안 되므로 기존 방침을 유지했다 |
| 11 | 이미지 글자 읽기 | **Claude 1회 호출.** 별도 OCR 서비스를 쓰지 않는다. Upstage는 Claude가 숫자를 흐리게 읽을 때만 쓰는 예비 경로 |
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
