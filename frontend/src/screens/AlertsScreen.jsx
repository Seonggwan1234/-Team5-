import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useApp } from "../AppContext.jsx";
import { getGuardianMembers } from "../guardianFamily.js";
import { formatTime } from "../riskPresentation.js";
import {
  ALERTS_STORAGE_KEY,
  clearAlerts,
  loadAlerts,
  markRead,
} from "../storage.js";

function ReceivedAlerts({ alerts, phone, onRead, onClear }) {
  if (alerts.length === 0) {
    return <p className="mu">아직 받은 경고가 없어요.</p>;
  }

  return (
    <>
      {alerts.map((alert) => (
        <div
          key={alert.id}
          className={
            "card alert " +
            (alert.read ? "read " : "") +
            (alert.kind === "help" ? "help" : "")
          }
        >
          <b>
            {alert.kind === "help"
              ? "🙋 도움을 요청했어요"
              : "🚨 고위험 사기 의심"}{" "}
            · {formatTime(alert.detectedAt)}
          </b>
          <p>
            {alert.type} {alert.read && <span className="pill">확인함</span>}
          </p>
          {(phone || !alert.read) && (
            <div className="row">
              {phone && (
                <a className="btn" href={"tel:" + phone}>
                  📞 전화 연결
                </a>
              )}
              {!alert.read && (
                <button className="btn ghost" onClick={() => onRead(alert.id)}>
                  ✔ 확인
                </button>
              )}
            </div>
          )}
        </div>
      ))}
      <button className="btn ghost sm" onClick={onClear}>
        받은 알림 모두 지우기
      </button>
    </>
  );
}

export default function AlertsScreen() {
  const { settings } = useApp();
  const [receivedAlerts, setReceivedAlerts] = useState(loadAlerts);
  const [searchParams, setSearchParams] = useSearchParams();
  // 부모님 탭에서 이동해도 URL로 어떤 가족의 경고를 펼칠지 전달합니다.
  const selectedMember = searchParams.get("family");
  const members = getGuardianMembers(settings);

  useEffect(() => {
    function syncAlerts(event) {
      if (event.key === ALERTS_STORAGE_KEY || event.key === null)
        setReceivedAlerts(loadAlerts());
    }
    window.addEventListener("storage", syncAlerts);
    return () => window.removeEventListener("storage", syncAlerts);
  }, []);

  function toggleMember(id) {
    const nextParams = new URLSearchParams(searchParams);
    if (selectedMember === id) nextParams.delete("family");
    else nextParams.set("family", id);
    setSearchParams(nextParams, { replace: true });
  }

  function readAlert(id) {
    markRead(id);
    setReceivedAlerts(loadAlerts());
  }

  function removeAlerts() {
    clearAlerts();
    setReceivedAlerts([]);
  }

  return (
    <div className="scroll">
      <h1>가족 경고</h1>
      <p className="sub">부모님 카드를 눌러 경고를 확인하세요.</p>
      {members.map((member) => {
        const expanded = selectedMember === member.id;
        const panelId = "family-alerts-" + member.id;
        const count = (member.demoAlerts ?? receivedAlerts).length;

        return (
          <div className="card guardian-family-card" key={member.id}>
            <button
              type="button"
              className="guardian-family-trigger"
              aria-expanded={expanded}
              aria-controls={panelId}
              onClick={() => toggleMember(member.id)}
            >
              <span className="guardian-family-name">
                <strong>{member.name}</strong>
                {member.demoAlerts && <span className="pill">예시</span>}
              </span>
              <span className="guardian-family-meta">
                <span>경고 {count}건</span>
                <span className="guardian-family-chevron" aria-hidden="true" />
              </span>
            </button>
            <div
              className="guardian-family-warnings"
              id={panelId}
              hidden={!expanded}
            >
              {expanded &&
                (member.demoAlerts ? (
                  member.demoAlerts.map((alert) => (
                    <div className="guardian-demo-alert" key={alert.id}>
                      <strong>{alert.title}</strong>
                      <p className="mu">{alert.description}</p>
                    </div>
                  ))
                ) : (
                  <ReceivedAlerts
                    alerts={receivedAlerts}
                    phone={member.phone}
                    onRead={readAlert}
                    onClear={removeAlerts}
                  />
                ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}
