const DEMO_MEMBERS = [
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

export function getGuardianMembers(settings) {
  // 데모 가족은 고정 목록으로 표시하고, 이 브라우저에서 연결한 가족의 경고는 별도 카드에 표시합니다.
  if (!settings.parentName) return DEMO_MEMBERS;

  return [
    { id: "connected", name: settings.parentName, phone: settings.parentPhone },
    ...DEMO_MEMBERS,
  ];
}
