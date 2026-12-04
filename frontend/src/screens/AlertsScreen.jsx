import { useEffect, useState } from "react";
import { useApp } from "../AppContext.jsx";
import { formatTime } from "../riskPresentation.js";
import {
  ALERTS_STORAGE_KEY,
  clearAlerts,
  loadAlerts,
  markRead,
} from "../storage.js";

export default function AlertsScreen() {
  const { settings } = useApp();
  const [list, setList] = useState(loadAlerts);

  useEffect(() => {
    function syncAlerts(event) {
      if (event.key === ALERTS_STORAGE_KEY || event.key === null)
        setList(loadAlerts());
    }
    window.addEventListener("storage", syncAlerts);
    return () => window.removeEventListener("storage", syncAlerts);
  }, []);

  function readAlert(id) {
    markRead(id);
    setList(loadAlerts());
  }

  function removeAlerts() {
    clearAlerts();
    setList([]);
  }
  return (
    <div className="scroll">
      <div className="card hi">
        <b>{settings.parentName}님을 지키는 중</b>
        <p>고위험이 의심될 때만 알려 드려요. 메시지 내용은 보이지 않아요.</p>
      </div>
      {list.length === 0 && (
        <div className="empty">
          😌
          <br />
          아직 위험 신호가 없어요
        </div>
      )}
      {list.map((a) => (
        <div
          key={a.id}
          className={
            "card alert " +
            (a.read ? "read" : "") +
            (a.kind === "help" ? " help" : "")
          }
        >
          <b>
            {a.kind === "help" ? "🙋 도움을 요청했어요" : "🚨 고위험 사기 의심"}{" "}
            · {formatTime(a.detectedAt)}
          </b>
          <p>
            {settings.parentName}님 휴대폰 · {a.type}{" "}
            {a.read && <span className="pill">확인함</span>}
          </p>
          <div className="row">
            <a className="btn" href={"tel:" + settings.parentPhone}>
              📞 전화 연결
            </a>
            {!a.read && (
              <button className="btn ghost" onClick={() => readAlert(a.id)}>
                ✔ 확인
              </button>
            )}
          </div>
        </div>
      ))}
      {list.length > 0 && (
        <button className="btn ghost sm" onClick={removeAlerts}>
          알림 모두 지우기
        </button>
      )}
    </div>
  );
}
