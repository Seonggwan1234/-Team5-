// 가족 설정과 알림은 이 브라우저의 localStorage에 저장합니다.
// 데모 알림은 storage 이벤트로 전달하며 서버의 /api/alerts와 연결되어 있지 않습니다.
export const SETTINGS_STORAGE_KEY = "sf_settings";
export const ALERTS_STORAGE_KEY = "sf_alerts";
const HISTORY_STORAGE_KEY = "sf_hist";
const DEFAULTS = {
  consent: true,
  guardian: "딸",
  parentName: "",
  parentPhone: "010-0000-0000",
  childName: "",
  code: "",
  seen: false,
};
export const loadSettings = () => {
  try {
    return {
      ...DEFAULTS,
      ...JSON.parse(localStorage.getItem(SETTINGS_STORAGE_KEY) || "{}"),
    };
  } catch {
    return DEFAULTS;
  }
};
export const saveSettings = (s) =>
  localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(s));
export const loadAlerts = () => {
  try {
    return JSON.parse(localStorage.getItem(ALERTS_STORAGE_KEY) || "[]");
  } catch {
    return [];
  }
};
const saveAlerts = (l) =>
  localStorage.setItem(ALERTS_STORAGE_KEY, JSON.stringify(l));
export const pushAlert = (a) =>
  saveAlerts([{ id: Date.now(), read: false, ...a }, ...loadAlerts()]);

// 역할과 연결 여부는 탭별 sessionStorage 값입니다. 서버 인증 토큰이나 사용자 ID가 아닙니다.
export const getRole = () => sessionStorage.getItem("sf_role");
export const setRole = (r) =>
  r
    ? sessionStorage.setItem("sf_role", r)
    : sessionStorage.removeItem("sf_role");
export const isLinked = () => sessionStorage.getItem("sf_linked") === "1";
export const setLinked = (v) =>
  v
    ? sessionStorage.setItem("sf_linked", "1")
    : sessionStorage.removeItem("sf_linked");
// 분석 결과와 원본 글은 이 브라우저의 확인 기록에 최대 30건 보관합니다.
export const loadHistory = () => {
  try {
    return JSON.parse(localStorage.getItem(HISTORY_STORAGE_KEY) || "[]");
  } catch {
    return [];
  }
};
export function pushHistory({ originalText, ...result }) {
  const entry = { id: Date.now(), ...result };
  const previous = loadHistory().slice(0, 29);

  try {
    localStorage.setItem(
      HISTORY_STORAGE_KEY,
      JSON.stringify([{ ...entry, originalText }, ...previous]),
    );
  } catch (error) {
    if (error.name !== "QuotaExceededError" || !originalText) throw error;

    // 원본 글이 저장 공간을 초과해도 분석 결과는 기록할 수 있게 합니다.
    localStorage.setItem(
      HISTORY_STORAGE_KEY,
      JSON.stringify([entry, ...previous]),
    );
  }
}
