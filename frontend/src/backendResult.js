// 백엔드(/api/analyze) 응답을 화면이 읽는 모양으로 바꾼다.
// 백엔드: { risk_level: "HIGH", reasons: [{ type, evidence }], actions: [...], detected_at }
// 화면:   { level: "high", reasons: [{ type, evidence, why }], actions, notifyFamily, alertType, mock }

// 위험 유형 코드 → 화면에 보일 이름
export const TYPE_LABELS = {
  FAMILY_IMPERSONATION: "가족 사칭 의심",
  INSTITUTION_IMPERSONATION: "기관 사칭 의심",
  FRAUD_ACCOUNT: "사기 이력 계좌",
  FRAUD_PHONE: "사기 이력 번호",
  MALICIOUS_URL: "의심스러운 링크",
  SUSPICIOUS_LINK: "어디로 가는지 모르는 주소",
  MONEY_REQUEST: "송금 요구",
  PERSONAL_INFO_REQUEST: "개인정보·앱 설치 요구",
  MANIPULATED_IMAGE: "만들어진 이미지 의심",
};

const LEVELS = ["low", "caution", "high"];

export function toScreenResult(data) {
  const level = String(data?.risk_level || "").toLowerCase();
  // 모르는 모양이면 "안전"으로 보여 주지 말고 실패로 처리한다.
  if (!LEVELS.includes(level) || !Array.isArray(data.actions)) {
    throw new Error("알 수 없는 분석 결과");
  }
  const reasons = (data.reasons || []).map((r) => ({
    type: TYPE_LABELS[r.type] || "사기 의심",
    // 백엔드의 evidence는 메시지 인용이 아니라 설명 문장이라 why에 넣는다.
    evidence: "",
    why: r.evidence,
  }));
  return {
    level,
    // 백엔드는 점수를 주지 않는다. 지어낸 점수를 보여 주지 않도록 비워 둔다.
    score: undefined,
    reasons,
    actions: data.actions,
    notifyFamily: level === "high",
    alertType: level === "high" ? reasons[0]?.type || "사기 의심" : undefined,
    detectedAt: data.detected_at,
    mock: false,
  };
}
