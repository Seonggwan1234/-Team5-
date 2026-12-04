// VITE_USE_MOCK=false는 분석 API 호출만 켭니다. 역할, 가족 연결, 알림 저장은 데모 상태로 남습니다.
const USE_MOCK = import.meta.env.VITE_USE_MOCK !== "false";
// 백엔드 주소. 비워 두면 같은 주소의 /api로 보낸다 (내 컴퓨터에서는 vite proxy가 연결).
// 끝의 / 는 떼서, 주소를 어떻게 적어도 //api가 되지 않게 한다.
export const API_URL = (import.meta.env.VITE_API_URL || "").replace(/\/+$/, "");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// 외부 전송 전 마스킹 (이름·전화번호·계좌번호) - 데모 수준
export const maskPII = (s) =>
  s
    .replace(/01[016789]-?\d{3,4}-?\d{4}/g, "[전화번호]")
    .replace(/\d{2,6}-\d{2,6}-\d{2,8}/g, "[계좌번호]")
    .replace(/[가-힣]{2,4}(?=\s?(님|씨))/g, "[이름]");

// 전송 전 이미지 리사이즈 (긴 변 1600px 이하)
export async function shrink(file, max = 1600) {
  try {
    const bitmap = await createImageBitmap(file);
    try {
      const scale = Math.min(1, max / Math.max(bitmap.width, bitmap.height));
      if (scale === 1) return file;

      const canvas = document.createElement("canvas");
      canvas.width = Math.round(bitmap.width * scale);
      canvas.height = Math.round(bitmap.height * scale);
      canvas
        .getContext("2d")
        .drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      return await new Promise((resolve) =>
        canvas.toBlob((blob) => resolve(blob || file), "image/jpeg", 0.85),
      );
    } finally {
      bitmap.close();
    }
  } catch {
    return file;
  }
}

const RULES = [
  [
    /폰\s?(이)?\s?고장|휴대폰.*(바꿨|분실)/,
    30,
    "가족 사칭 의심",
    "자녀를 사칭해 새 번호로 연락하는 대표적인 수법이에요.",
  ],
  [
    /송금|입금|이체|계좌/,
    30,
    "송금 요구",
    "돈을 보내 달라는 요구가 들어 있어요.",
  ],
  [
    /급하|지금 바로|빨리|오늘 안에/,
    15,
    "급하게 재촉",
    "생각할 시간을 주지 않으려는 말투예요.",
  ],
  [
    /https?:\/\/|bit\.ly|\.apk/i,
    25,
    "의심스러운 링크",
    "링크를 누르면 개인정보를 빼앗길 수 있어요.",
  ],
  [
    /주민(등록)?번호|비밀번호|인증번호|OTP|카드번호/i,
    30,
    "개인정보 요구",
    "정상적인 가족·기관은 이런 정보를 메시지로 묻지 않아요.",
  ],
];
const ACTIONS = {
  high: [
    "송금을 멈추세요",
    "자녀에게 직접 전화해서 확인하세요",
    "링크는 누르지 마세요",
  ],
  caution: [
    "바로 답장하거나 송금하지 마세요",
    "공식 번호로 직접 확인해 보세요",
  ],
  low: [
    "지금은 위험한 신호가 보이지 않아요",
    "그래도 돈 이야기가 나오면 다시 확인하세요",
  ],
};

async function mockAnalyze(text, files) {
  await sleep(1500);
  let score = 5;
  const reasons = [];
  RULES.forEach(([re, pts, type, why]) => {
    const m = text.match(re);
    if (m) {
      score += pts;
      reasons.push({ type, evidence: m[0], why });
    }
  });
  let ocr, aiImage;
  if (files.length) {
    score += 30;
    reasons.push({
      type: "이미지 속 계좌 이력",
      evidence: "송금 내역 이미지",
      why: "이미지 속 계좌가 사기 이력과 일치했어요. (예시 데이터)",
    });
    // 예시 데이터: 실제 OCR·이력 조회 결과가 아님
    ocr = [
      {
        kind: "계좌번호",
        value: "110-***-456789",
        status: "danger",
        note: "사기 신고 이력과 일치 (예시 데이터)",
      },
      {
        kind: "전화번호",
        value: "010-****-1234",
        status: "warn",
        note: "공식 기관 번호가 아니에요 (예시 데이터)",
      },
      {
        kind: "금액",
        value: "500,000원",
        status: "ok",
        unsure: true,
        note: "글자가 흐려서 확실하지 않아요",
      },
    ];
    aiImage = { suspicion: 58, note: "편집·생성된 흔적이 일부 보여요 (예시)" };
  }
  score = Math.min(score, 99);
  const level = score >= 70 ? "high" : score >= 35 ? "caution" : "low";
  return {
    level,
    score,
    reasons,
    ocr,
    aiImage,
    actions: ACTIONS[level],
    notifyFamily: level === "high",
    alertType: level === "high" ? "가족 사칭·송금 요구 의심" : undefined,
    mock: true,
  };
}

export async function analyze(text, files, { signal } = {}) {
  signal?.throwIfAborted();
  if (USE_MOCK) return mockAnalyze(text, files);

  // 화면을 떠난 경우에는 요청을 중단하고, 서버 오류나 시간 초과만 모의 분석으로 처리합니다.
  const request = new AbortController();
  const abortRequest = () => request.abort();
  signal?.addEventListener("abort", abortRequest, { once: true });
  const timer = setTimeout(abortRequest, 10000);

  try {
    // 현재 프런트는 마스킹한 text와 여러 images를 보냅니다.
    // dev의 FastAPI는 text, 단일 image, user_id(기본값 1)를 받으므로 연동할 때 요청 형식을 맞춰야 합니다.
    const form = new FormData();
    form.append("text", maskPII(text));
    for (const file of files) {
      request.signal.throwIfAborted();
      form.append("images", await shrink(file), "image.jpg");
    }

    const response = await fetch(`${API_URL}/api/analyze`, {
      method: "POST",
      body: form,
      signal: request.signal,
    });
    if (!response.ok) throw new Error("분석 요청에 실패했습니다.");
    // dev 응답은 risk_level(LOW/CAUTION/HIGH)과 detected_at을 반환합니다.
    // 화면은 데모의 level(low/caution/high), score, reasons[].why 등을 쓰므로 응답 변환이 필요합니다.
    return await response.json();
  } catch {
    signal?.throwIfAborted();
    return mockAnalyze(text, files);
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", abortRequest);
  }
}
