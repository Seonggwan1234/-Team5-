import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import { useNavigate } from "react-router-dom";
import { notify } from "./notifications.js";
import { formatTime } from "./riskPresentation.js";
import {
  ALERTS_STORAGE_KEY,
  RESET_STORAGE_KEY,
  SETTINGS_STORAGE_KEY,
  getRole,
  isLinked,
  loadAlerts,
  loadSettings,
  resetStoredData,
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
  const [big, setBig] = useState(false);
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

  const resetSession = useCallback(() => {
    setRole(null);
    setLinked(false);
    setCurrentRole(null);
    setCurrentLinked(false);
    setSettings(loadSettings());
    setText("");
    setFiles([]);
    setResult(null);
    setToast(null);
    setBig(false);
    lastAlertId.current = 0;
    navigate("/", { replace: true });
  }, [navigate]);

  function resetApp() {
    resetStoredData();
    // storage 이벤트는 변경을 시작한 탭에서 발생하지 않으므로 현재 탭도 따로 초기화합니다.
    resetSession();
  }

  function updateSettings(changes) {
    // 다른 탭에서 방금 바꾼 값도 유지하도록 저장 직전에 최신 설정을 읽습니다.
    const nextSettings = { ...loadSettings(), ...changes };
    saveSettings(nextSettings);
    setSettings(nextSettings);
  }

  useEffect(() => {
    document.documentElement.classList.toggle("xl", big);
  }, [big]);

  useEffect(() => {
    function syncSettings(event) {
      if (event.key === RESET_STORAGE_KEY && event.newValue === "1") {
        resetSession();
      } else if (event.key === SETTINGS_STORAGE_KEY || event.key === null) {
        setSettings(loadSettings());
      }
    }
    window.addEventListener("storage", syncSettings);
    return () => window.removeEventListener("storage", syncSettings);
  }, [resetSession]);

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
        resetApp,
        link,
        settings,
        updateSettings,
        text,
        setText,
        files,
        setFiles,
        result,
        setResult,
        big,
        setBig,
        toast,
        dismissToast: () => setToast(null),
      }}
    >
      {children}
    </AppContext.Provider>
  );
}
