# SAFE FAMILY 백엔드

## 서버 켜기

```bash
cd backend
cp .env.example .env
uv venv .venv
uv pip install -p .venv -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --reload
```

- 서버 주소: http://localhost:8000
- API를 눌러 보며 시험하는 화면: http://localhost:8000/docs
- 테스트: `.venv/bin/python -m pytest`

Docker로 켜기:

```bash
docker build -t safe-family-backend .
docker run --rm -p 8000:8000 safe-family-backend
```

## API

| 요청 | 하는 일 |
|---|---|
| `POST /api/analyze` | 글(`text`)이나 이미지(`image`)를 보내면 위험도를 알려 줍니다 |
| `GET /api/alerts?guardian_id=1` | 가족 알림 목록. 최신순으로 최대 20개 |
| `GET /api/guardians/1` | 보호자와 부모님의 이름·전화번호, 동의 상태 |
| `GET /api/guardians?user_id=1` | 부모님의 보호자 목록 |
| `POST /api/guardians` | 보호자 등록. 처음에는 알림이 꺼져 있습니다 |
| `PUT /api/guardians/1/consent` | 알림 켜기·끄기 |
| `GET /health` | 서버가 켜져 있는지 확인 |

동의 예시입니다. `risk_types`를 빼면 모든 위험 유형에 동의한 것입니다.

```json
{ "alerts_enabled": true, "risk_types": ["FAMILY_IMPERSONATION"] }
```

### 프론트엔드가 알아 둘 것

- 가족 화면은 `/api/alerts`를 2초마다 부르면 됩니다.
- 알림의 `risk_type`은 `null`일 수 있습니다. 이때는 "사기 의심"이라고 보여 주세요.
- 오류는 `{"detail": "안내 문구"}`로 옵니다. 단, 422는 `detail`이 목록입니다.
- `503`은 분석에 실패했다는 뜻입니다. **안전하다고 보여 주면 안 됩니다.**
- 이미지를 줄이거나 다시 저장하지 말고 원본 그대로 보내 주세요. 파일이 달라지면 이미지 데모의 저장된 결과를 못 찾습니다.
- 지금은 가짜 응답입니다. 글에 `[LOW]`나 `[CAUTION]`을 넣으면 그 단계, 아니면 `HIGH`가 나옵니다.

응답의 `X-Result-Source` 헤더로 결과가 어디서 왔는지 알 수 있습니다.

| 값 | 뜻 |
|---|---|
| `live` | 실제 분석 |
| `cache` | 분석이 실패해서 미리 저장한 데모 결과를 사용 |
| `fake` | 개발용 가짜 응답 |

## 백엔드 A의 함수 연결하기

1. `backend/analysis/__init__.py`에 `analyze(text, image)`를 만듭니다.
2. `app/schemas.py`의 `AnalysisResult`를 돌려줍니다. 같은 모양의 dict도 됩니다.
3. 필요한 패키지를 `requirements.txt`에, API 키를 `.env`에 추가합니다.
4. `.env`에서 `ANALYZER_MODE=real`로 바꾸고 서버를 다시 켭니다.

```python
from app.schemas import AnalysisResult, Reason, RiskLevel, RiskType

def analyze(text: str | None, image: bytes | None) -> AnalysisResult:
    return AnalysisResult(
        risk_level=RiskLevel.HIGH,
        reasons=[Reason(type=RiskType.FRAUD_ACCOUNT, evidence="계좌가 사기 이력과 일치")],
        actions=["송금을 멈추세요"],
    )
```

- `reasons`는 **중요한 것부터** 넣어 주세요. 가족 알림에는 보통 첫 번째 유형이 나갑니다.
- 8초 안에 끝나야 합니다. 넘으면 실패로 처리합니다.
- 외부 API로 보내기 전에 A의 함수 안에서 이름·전화번호·계좌번호를 가려야 합니다.
- 비교용 가짜 사기 이력은 `data/mock_fraud.json`에 있습니다.

## 데모 결과 저장하기

분석이 실패하면 `data/demo_cache.json`에서 **글과 이미지가 똑같은** 샘플을 찾아 씁니다. 이미지 샘플은 파일을 `data/`에 넣고 `"image_file": "파일이름.png"`를 추가합니다.

## 개인정보

- 저장하는 것: 위험도, 위험 유형, 시각, 가족 이름·전화번호, 동의 상태
- 저장하지 않는 것: 메시지 원문, 이미지, 근거 문구
- 가족에게 가는 것: 위험 유형, 위험도, 시각

## 데모용으로 만든 부분

- 로그인이 없습니다. 주소를 아는 사람은 누구나 알림을 보고 동의를 바꿀 수 있으니 **실제 이름과 번호를 넣지 마세요.**
- 부모님 1명과 자녀 1명은 `data/seed_family.json`에 미리 넣었습니다. 자녀 알림은 켜진 상태로 시작합니다.
- 사기 계좌·번호·주소는 모두 가짜입니다. 기관 대표번호만 실제 번호입니다.
- 서버의 DB 파일이 지워지면 알림과 동의 설정이 처음 상태로 돌아갑니다.

## 사용한 AI 도구

- 개발: Claude Code
- 서비스: 백엔드 A가 정하면 추가
