// 보호자 목록은 시연용 예시로 고정합니다. 카드 ID는 서버의 guardian_id와 무관합니다.
export const DEMO_MEMBERS = [
  {
    id: "demo-mother",
    name: "어머니",
    demoAlerts: [
      {
        id: "mother-1",
        title: "가족 사칭 의심",
        description: "새 번호로 연락해 급한 송금을 요청했어요.",
      },
      {
        id: "mother-2",
        title: "의심스러운 배송 링크",
        description: "택배 주소를 확인하라는 링크가 포함됐어요.",
      },
    ],
  },
  {
    id: "demo-father",
    name: "아버지",
    demoAlerts: [
      {
        id: "father-1",
        title: "기관 사칭 의심",
        description: "기관을 사칭해 인증번호를 요청했어요.",
      },
    ],
  },
];

const DEMO_DISCONNECTIONS_KEY = "sf_demo_disconnected";

export function loadDemoDisconnections() {
  try {
    const ids = JSON.parse(
      sessionStorage.getItem(DEMO_DISCONNECTIONS_KEY) ?? "[]",
    );
    return Array.isArray(ids) ? ids : [];
  } catch {
    return [];
  }
}

export function saveDemoDisconnections(ids) {
  // 예시 연결 해제는 현재 탭에만 저장하며 서버의 가족 연결을 변경하지 않습니다.
  sessionStorage.setItem(DEMO_DISCONNECTIONS_KEY, JSON.stringify(ids));
}
