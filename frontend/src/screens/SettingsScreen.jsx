import { useState } from "react";
import { useApp } from "../AppContext.jsx";
import { askPermission } from "../notifications.js";

export default function SettingsScreen() {
  const { role, chooseRole, settings, updateSettings, big, setBig } = useApp();
  const [permission, setPermission] = useState(
    "Notification" in window ? Notification.permission : "미지원",
  );
  return (
    <div className="scroll">
      <h1>설정</h1>
      {role === "parent" && (
        <>
          <div className="card">
            <b>가족 알림 동의</b>
            <p className="mu">고위험일 때 위험 유형·시간만 전달돼요.</p>
            <button
              className={"sw " + (settings.consent ? "on" : "")}
              onClick={() => updateSettings({ consent: !settings.consent })}
            >
              {settings.consent ? "알림 켜짐" : "알림 꺼짐"}
            </button>
          </div>
          <div className="card">
            <b>자녀 연결 코드</b>
            <p className="code">{settings.code}</p>
            <p className="mu">자녀 앱에서 이 코드를 입력하면 연결돼요.</p>
          </div>
          <div className="card">
            <b>가족(자녀) 전화번호</b>
            <input
              value={settings.childPhone || ""}
              onChange={(e) => updateSettings({ childPhone: e.target.value })}
              inputMode="tel"
              placeholder="010-0000-0000"
            />
          </div>
          <div className="card">
            <b>글씨 크기</b>
            <button
              className={"sw " + (big ? "on" : "")}
              onClick={() => setBig(!big)}
            >
              {big ? "크게 보는 중" : "기본"}
            </button>
          </div>
        </>
      )}
      {role === "child" && (
        <div className="card">
          <b>푸시 알림 권한</b>
          <p className="mu">현재: {permission}</p>
          <button
            className="btn ghost sm"
            onClick={async () => setPermission(await askPermission())}
          >
            알림 허용하기
          </button>
        </div>
      )}
      <div className="card">
        <b>역할 바꾸기 (데모)</b>
        <p className="mu">시연용으로 부모님/자녀 화면을 전환해요.</p>
        <button className="btn ghost sm" onClick={() => chooseRole(null)}>
          처음 화면으로
        </button>
      </div>
    </div>
  );
}
