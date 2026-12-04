import { useState } from "react";
import { useApp } from "../AppContext.jsx";
import FamilyAlertToggle from "../FamilyAlertToggle.jsx";
import { askPermission } from "../notifications.js";

export default function SettingsScreen() {
  const { role, resetApp, settings, updateSettings, big, setBig } = useApp();
  const [permission, setPermission] = useState(
    "Notification" in window ? Notification.permission : "미지원",
  );
  return (
    <div className="scroll">
      <h1>설정</h1>
      {role === "parent" && (
        <>
          <FamilyAlertToggle
            enabled={settings.consent}
            onChange={(consent) => updateSettings({ consent })}
          />
          <div className="card">
            <b>자녀 연결 코드</b>
            <p className="code">{settings.code}</p>
            <p className="mu">
              데모에서는 이 코드나 원하는 코드를 입력할 수 있어요.
            </p>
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
        <b>앱 초기화</b>
        <p className="mu">
          가족 연결, 알림 설정, 받은 알림과 확인 기록을 지우고 처음 화면으로
          돌아가요.
        </p>
        <button className="btn ghost sm" onClick={resetApp}>
          처음 화면으로
        </button>
      </div>
    </div>
  );
}
