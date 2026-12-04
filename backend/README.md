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
| `POST /api/analyze` | 글(`text`)이나 이미지(`image`)를 보내면 위험도를 알려 줍니다. 자동 확인으로 들어온 메시지는 `source=auto`를 함께 보냅니다 |
| `GET /api/users/1` | 부모님 이름·전화번호, 자동 확인(모니터링) 동의 상태 |
| `PUT /api/users/1/monitoring` | 자동 확인 켜기·끄기. 예: `{"enabled": false}` |
| `GET /api/alerts?guardian_id=1` | 가족 알림 목록. 최신순으로 최대 20개. `message`에 보여 줄 문장이 들어 있음 |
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

**문자·메신저 자동 확인(모니터링)**

- 가상 메신저 화면에 메시지가 도착하면 `source=auto`를 붙여 `/api/analyze`로 보냅니다.
- 부모님이 자동 확인을 꺼 두었으면 `403`이 옵니다. 이때 메시지는 분석하지도, 외부로 보내지도 않습니다.
- 부모님이 직접 공유하거나 올릴 때는 `source`를 빼면 됩니다. 자동 확인이 꺼져 있어도 됩니다.
- 자동으로 확인한 결과가 `LOW`이면 화면에 띄우지 않는 것을 추천합니다. 메시지마다 경고가 뜨면 피로해집니다.
- 자동 확인을 켜고 끄는 버튼은 **부모님 화면에만** 둡니다.

**그 밖에**

- 가족 화면은 `/api/alerts`를 2초마다 부르면 됩니다.
- 알림 화면에는 `message`를 그대로 보여 주면 됩니다. 문장은 A의 `analyzer/SCHEMA.md`에서 가져왔습니다.
- 알림의 `risk_type`은 `null`일 수 있습니다. 이때도 `message`에는 문장이 들어 있습니다.
- 사진은 JPG·PNG·GIF·WebP만 받습니다. 아이폰 HEIC 사진 등은 `415`로 거절합니다.
- 오류는 `{"detail": "안내 문구"}`로 옵니다. 단, 422는 `detail`이 목록입니다.
- `503`은 분석에 실패했다는 뜻입니다. **안전하다고 보여 주면 안 됩니다.**
- 이미지를 줄이거나 다시 저장하지 말고 원본 그대로 보내 주세요. 파일이 달라지면 이미지 데모의 저장된 결과를 못 찾습니다.
- 가짜 모드(`ANALYZER_MODE=fake`)에서는 A의 가짜 응답이 나옵니다.
  - "엄마", "송금" 같은 말이 있거나 이미지만 보내면 `HIGH`
  - "http", "택배" 같은 말이 있으면 `CAUTION`
  - 나머지는 `LOW`
  - `.env`에 `ANALYZER_FAKE_LEVEL=CAUTION`처럼 넣으면 그 단계로 고정되고, `ANALYZER_FAKE_DELAY=3`이면 3초 늦게 답합니다.

응답의 `X-Result-Source` 헤더로 결과가 어디서 왔는지 알 수 있습니다.

| 값 | 뜻 |
|---|---|
| `live` | 실제 분석 |
| `cache` | 분석이 실패해서 미리 저장한 데모 결과를 사용 |
| `fake` | 개발용 가짜 응답 |

## 실제 분석 켜기

A의 분석 코드는 `analyzer/` 폴더에 있습니다. 자세한 규칙은 [analyzer/SCHEMA.md](analyzer/SCHEMA.md)를 보세요.

1. `.env`에 `ANTHROPIC_API_KEY`를 넣습니다.
2. `.env`에서 `ANALYZER_MODE=real`로 바꾸고 서버를 다시 켭니다.

- 서버를 켤 때 A의 `warmup()`을 한 번 불러서 첫 요청을 빠르게 합니다.
- 분석이 8초를 넘거나 실패하면 저장된 데모 결과를 찾고, 없으면 `503`을 돌려줍니다.
- **배포할 때 `ANALYZER_SKIP_LLM=1`을 켜지 마세요.** Claude 없이 돌아가서 가족 사칭을 못 잡습니다.
- 사기 이력 가짜 데이터(`data/mock_fraud.json`)는 A가 관리합니다.

## 데모 결과 저장하기

분석이 실패하면 `data/demo_cache.json`에서 **글과 이미지가 똑같은** 샘플을 찾아 씁니다. 저장하는 결과도 A의 규칙(근거 순서, 안내 문구)을 따라야 하고, 테스트가 이를 확인합니다. 이미지 샘플은 파일을 `data/`에 넣고 `"image_file": "파일이름.png"`를 추가합니다.

## 개인정보

- 저장하는 것: 위험도, 위험 유형, 시각, 가족 이름·전화번호, 동의 상태(자동 확인, 가족 알림)
- 저장하지 않는 것: 메시지 원문, 이미지, 근거 문구
- 가족에게 가는 것: 위험 유형, 위험도, 시각, 유형별 고정 문장
- 외부로 나가는 것: 글은 이름·전화번호·계좌번호를 가린 뒤 보냄. **이미지는 가리지 못하고 그대로 보냄**

## 데모용으로 만든 부분

- 로그인이 없습니다. 주소를 아는 사람은 누구나 알림을 보고 동의를 바꿀 수 있으니 **실제 이름과 번호를 넣지 마세요.**
- 부모님 1명과 자녀 1명은 `data/seed_family.json`에 미리 넣었습니다. **자동 확인 동의와 자녀 알림 동의는 켜진 상태로 시작합니다.** 발표에서 "미리 동의해 둔 상태"라고 밝혀야 합니다.
- 실제 문자·메신저를 읽지는 않습니다. 가상 메신저 화면이 메시지를 보내는 방식으로 보여 줍니다.
- 사기 계좌·번호·주소는 모두 가짜입니다. 기관 대표번호만 실제 번호입니다.
- 서버의 DB 파일이 지워지면 알림과 동의 설정이 처음 상태로 돌아갑니다.

## 사용한 AI 도구

- 개발: Claude Code
- 서비스: Claude (`claude-opus-5`, 타임리 게이트웨이 경유). 글 판단과 이미지 글자 읽기를 함께 처리
