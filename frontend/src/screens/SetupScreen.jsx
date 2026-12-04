import { useState } from "react";
import { useApp } from "../AppContext.jsx";
import FamilyAlertToggle from "../FamilyAlertToggle.jsx";
import { askPermission } from "../notifications.js";

export default function SetupScreen() {
  const { role, chooseRole, link, settings, updateSettings } = useApp();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [childPhone, setChildPhone] = useState("");
  const isParent = role === "parent";
  const startParent = () => {
    // 연결 코드는 시연용으로 브라우저에서 생성합니다. 서버에 등록하거나 발급받지 않습니다.
    updateSettings({
      parentName: name.trim(),
      parentPhone: phone.trim(),
      childPhone: childPhone.trim(),
      code:
        settings.code || String(Math.floor(100000 + Math.random() * 900000)),
    });
  };
  const startChild = () => {
    // 데모는 공백이 아닌 코드면 통과합니다. 실제 보호자 확인과 연결은 서버 연동 시 구현합니다.
    if (!code.trim()) return;
    // 브라우저 알림 권한과 가족 연결은 독립적으로 처리합니다.
    void askPermission();
    updateSettings({ childName: name.trim() || "자녀" });
    link(true);
  };
  return (
    <div className="scroll">
      <button className="back" onClick={() => chooseRole(null)}>
        ‹ 처음으로
      </button>
      <h1>{isParent ? "부모님 설정" : "보호자 연결"}</h1>
      {isParent ? (
        <>
          <label className="fl">
            성함(호칭)
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="예: 어머니"
            />
          </label>
          <label className="fl">
            내 전화번호 (가상 값 가능)
            <input
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              inputMode="tel"
              placeholder="010-0000-0000"
            />
          </label>
          <label className="fl">
            가족(자녀) 전화번호
            <input
              value={childPhone}
              onChange={(e) => setChildPhone(e.target.value)}
              inputMode="tel"
              placeholder="위험할 때 바로 전화할 번호"
            />
          </label>
          <FamilyAlertToggle
            enabled={settings.consent}
            onChange={(consent) => updateSettings({ consent })}
            showHeading
          />
          <button
            className="btn big"
            disabled={!name.trim()}
            onClick={startParent}
          >
            시작하기
          </button>
        </>
      ) : (
        <>
          <p className="sub">
            데모에서는 원하는 코드를 입력해 보호자 화면으로 이동할 수 있어요.
          </p>
          <label className="fl">
            내 이름
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="예: 딸"
            />
          </label>
          <label className="fl">
            연결 코드
            <input
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="예: 123456"
            />
          </label>
          <button
            className="btn big"
            disabled={!code.trim()}
            onClick={startChild}
          >
            연결하기
          </button>
          <p className="mu">
            연결하면 위험 알림을 받기 위한 알림 권한을 요청해요.
          </p>
        </>
      )}
    </div>
  );
}
