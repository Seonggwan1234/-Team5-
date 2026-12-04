// 백엔드(/api/analyze) 응답을 화면이 읽는 모양으로 바꾼다.
// 백엔드는 A와 약속한 칸(risk_level, reasons[].type/evidence, actions)에 더해
// 화면용 칸(level, score, reasons[].label/why, notifyFamily, alertType)을 함께 보낸다.
// 화면용 칸이 있으면 그대로 쓰고, 없으면 약속한 칸에서 만든다.

// 위험 유형 코드 → 화면에 보일 이름 (백엔드가 label을 안 줄 때만 씀)
export const TYPE_LABELS = {
  FAMILY_IMPERSONATION: "가족 사칭 의심",
  INSTITUTION_IMPERSONATION: "기관 사칭 의심",
  FRAUD_ACCOUNT: "사기 이력이 있는 계좌",
  FRAUD_PHONE: "사기 이력이 있는 번호",
  MALICIOUS_URL: "위험한 주소",
  SUSPICIOUS_LINK: "줄여 놓은 주소",
  MONEY_REQUEST: "송금 요구",
  PERSONAL_INFO_REQUEST: "개인정보·앱 설치 요구",
  MANIPULATED_IMAGE: "손댄 흔적이 있는 사진",
};

const LEVELS = ["low", "caution", "high"];

export function toScreenResult(data) {
  const level = String(data?.level || data?.risk_level || "").toLowerCase();
  // 모르는 모양이면 "안전"으로 보여 주지 말고 실패로 처리한다.
  if (!LEVELS.includes(level) || !Array.isArray(data.actions)) {
    throw new Error("알 수 없는 분석 결과");
  }
  const reasons = (data.reasons || []).map((r) => ({
    // 화면은 type을 제목으로 보여 준다. 기계용 이름(FAMILY_...)이 보이면 안 된다.
    type: r.label || TYPE_LABELS[r.type] || "사기 의심",
    // why가 있으면 evidence는 이 메시지에서 찾은 근거, why는 일반 설명이다.
    evidence: r.why ? r.evidence : "",
    why: r.why || r.evidence,
  }));
  return {
    level,
    score: data.score,
    reasons,
    actions: data.actions,
    notifyFamily: data.notifyFamily ?? level === "high",
    alertType: data.alertType ?? (level === "high" ? reasons[0]?.type || "사기 의심" : undefined),
    detectedAt: data.detected_at,
    mock: false,
  };
}
