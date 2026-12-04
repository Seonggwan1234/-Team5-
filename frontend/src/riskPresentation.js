export const RISK_LABELS = {
  low: { icon: "✅", category: "안전", label: "안전해 보여요" },
  caution: { icon: "⚠️", category: "의심", label: "주의하세요" },
  high: { icon: "🚨", category: "사기", label: "송금을 멈추세요" },
};

export function formatTime(timestamp) {
  return new Date(timestamp).toLocaleTimeString("ko-KR", {
    hour: "2-digit",
    minute: "2-digit",
  });
}
