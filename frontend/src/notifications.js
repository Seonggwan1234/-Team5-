// 진동이나 시스템 알림을 사용할 수 없어도 앱 안의 위험 배너는 표시됩니다.
export function notify(title, body) {
  try {
    navigator.vibrate?.([300, 120, 300]);
    if (
      "Notification" in window &&
      Notification.permission === "granted" &&
      document.hidden
    ) {
      new Notification(title, { body, icon: "/icon-192.png" });
    }
  } catch {
    // 브라우저나 운영체제가 시스템 알림을 제한할 수 있습니다.
  }
}

export async function askPermission() {
  if (!("Notification" in window)) return "denied";
  try {
    return await Notification.requestPermission();
  } catch {
    return Notification.permission;
  }
}
