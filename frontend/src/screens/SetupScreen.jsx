import { useState } from "react";
import { useApp } from "../AppContext.jsx";
import { askPermission } from "../notifications.js";
import { loadSettings } from "../storage.js";

export default function SetupScreen() {
  const { role, chooseRole, link, settings, updateSettings } = useApp();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [childPhone, setChildPhone] = useState("");
  const [error, setError] = useState("");
  const isParent = role === "parent";
  const startParent = () => {
    updateSettings({
      parentName: name.trim(),
      parentPhone: phone.trim(),
      childPhone: childPhone.trim(),
      code:
        settings.code || String(Math.floor(100000 + Math.random() * 900000)),
    });
  };
  const startChild = () => {
    const savedCode = loadSettings().code;
    if (!savedCode)
      return setError("먼저 부모님 앱에서 연결 코드를 만들어 주세요.");
    if (code.trim() !== savedCode)
      return setError("코드가 맞지 않아요. 다시 확인해 주세요.");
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
          <div className="card">
            <b>가족 알림 동의</b>
            <p className="mu">
              고위험일 때만 <b>위험 유형과 시간</b>을 가족에게 알려요. 원문은
              보내지 않아요. 언제든 끌 수 있어요.
            </p>
            <button
              className={"sw " + (settings.consent ? "on" : "")}
              onClick={() => updateSettings({ consent: !settings.consent })}
            >
              {settings.consent ? "알림 켜짐" : "알림 꺼짐"}
            </button>
          </div>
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
            부모님 앱의 <b>연결 코드 6자리</b>를 입력하세요.
            <br />
            <span className="mu">
              (데모: 같은 브라우저의 부모님 탭에서 코드를 만들어요)
            </span>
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
              inputMode="numeric"
              maxLength={6}
              placeholder="123456"
            />
          </label>
          {error && <p className="err">{error}</p>}
          <button
            className="btn big"
            disabled={code.length < 6}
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
