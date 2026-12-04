// ---- 설정 / 가족 알림 (데모: 같은 브라우저 탭끼리 전달, 원문은 저장하지 않음) ----
export const SETTINGS_STORAGE_KEY = "sf_settings";
export const ALERTS_STORAGE_KEY = "sf_alerts";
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
export const markRead = (id) =>
  saveAlerts(loadAlerts().map((a) => (a.id === id ? { ...a, read: true } : a)));
export const clearAlerts = () => localStorage.removeItem(ALERTS_STORAGE_KEY);

// ---- 앱 사용자 역할(탭마다 따로: 한 PC에서 부모님·자녀 탭을 동시에 시연) ----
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
// 확인 기록 (원문은 저장하지 않고 단계·시간만)
export const loadHistory = () => {
  try {
    return JSON.parse(localStorage.getItem("sf_hist") || "[]");
  } catch {
    return [];
  }
};
export const pushHistory = (h) =>
  localStorage.setItem(
    "sf_hist",
    JSON.stringify([{ id: Date.now(), ...h }, ...loadHistory()].slice(0, 30)),
  );
