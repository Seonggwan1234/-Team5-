import { createContext, useContext, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { notify } from "./notifications.js";
import { formatTime } from "./riskPresentation.js";
import {
  ALERTS_STORAGE_KEY,
  SETTINGS_STORAGE_KEY,
  getRole,
  isLinked,
  loadAlerts,
  loadSettings,
  saveSettings,
  setLinked,
  setRole,
} from "./storage.js";

const AppContext = createContext(null);

export function useApp() {
  return useContext(AppContext);
}

export function AppProvider({ children }) {
  const navigate = useNavigate();
  // 역할과 연결 여부는 탭별로, 가족 설정과 알림은 같은 브라우저의 탭끼리 공유합니다.
  const [role, setCurrentRole] = useState(getRole);
  const [linked, setCurrentLinked] = useState(isLinked);
  const [settings, setSettings] = useState(loadSettings);
  const [text, setText] = useState("");
  const [files, setFiles] = useState([]);
  const [result, setResult] = useState(null);
  const [toast, setToast] = useState(null);
  const lastAlertId = useRef(null);
  if (lastAlertId.current === null)
    lastAlertId.current = loadAlerts()[0]?.id ?? 0;

  function link(value) {
    setLinked(value);
    setCurrentLinked(value);
  }

  function chooseRole(value) {
    setRole(value);
    setCurrentRole(value);
    if (!value) {
      link(false);
      setToast(null);
    }
  }

  function logout() {
    // 데모에는 서버 인증 세션이 없어 현재 탭의 역할, 연결 표시, 작성 중인 내용만 비웁니다.
    chooseRole(null);
    setText("");
    setFiles([]);
    setResult(null);
    lastAlertId.current = loadAlerts()[0]?.id ?? 0;
    navigate("/", { replace: true });
  }

  function updateSettings(changes) {
    // 다른 탭에서 방금 바꾼 값도 유지하도록 저장 직전에 최신 설정을 읽습니다.
    const nextSettings = { ...loadSettings(), ...changes };
    saveSettings(nextSettings);
    setSettings(nextSettings);
  }

  useEffect(() => {
    function syncSettings(event) {
      if (event.key === SETTINGS_STORAGE_KEY || event.key === null) {
        setSettings(loadSettings());
      }
    }
    window.addEventListener("storage", syncSettings);
    return () => window.removeEventListener("storage", syncSettings);
  }, []);

  useEffect(() => {
    if (role !== "child") return;

    function showNewAlert(event) {
      if (event.key !== ALERTS_STORAGE_KEY) return;
      const alert = loadAlerts()[0];
      if (!alert || alert.id === lastAlertId.current || alert.read) return;

      lastAlertId.current = alert.id;
      const title =
        alert.kind === "help" ? "🙋 도움 요청이 왔어요" : "🚨 고위험 사기 의심";
      const time = formatTime(alert.detectedAt);
      setToast({
        title,
        body: `${settings.parentName || "부모님"} · ${time} · ${alert.type}`,
      });
      notify(title, `${alert.type} · ${time}`);
    }

    window.addEventListener("storage", showNewAlert);
    return () => window.removeEventListener("storage", showNewAlert);
  }, [role, settings.parentName]);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 8000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  return (
    <AppContext.Provider
      value={{
        role,
        linked,
        chooseRole,
        logout,
        link,
        settings,
        updateSettings,
        text,
        setText,
        files,
        setFiles,
        result,
        setResult,
        toast,
        dismissToast: () => setToast(null),
      }}
    >
      {children}
    </AppContext.Provider>
  );
}
