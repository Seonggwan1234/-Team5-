import { useEffect, useRef, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { maskPII } from "../api.js";
import { useApp } from "../AppContext.jsx";
import { RISK_LABELS } from "../riskPresentation.js";
import { pushAlert } from "../storage.js";

const OCR_STATUS = { danger: "🔴 위험", warn: "🟠 주의", ok: "🟢 이상 없음" };
function speak(message) {
  if (!("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(message);
  utterance.lang = "ko-KR";
  utterance.rate = 0.9;
  window.speechSynthesis.speak(utterance);
}

export default function ResultScreen() {
  const { result, setResult, text, settings } = useApp();
  const navigate = useNavigate();
  const isScam = result?.level === "high";
  const [showWarning, setShowWarning] = useState(isScam);
  const announcedWarning = useRef(false);
  useEffect(() => {
    if (!isScam || announcedWarning.current) return;
    announcedWarning.current = true;
    try {
      navigator.vibrate?.([400, 150, 400, 150, 400]);
    } catch {
      // 음성 안내는 진동을 지원하지 않는 환경에서도 실행합니다.
    }
    speak("송금을 멈추세요. 가족에게 직접 전화해서 확인하세요.");
  }, [isScam]);
  if (!result) return <Navigate to="/" replace />;
  const risk = RISK_LABELS[result.level];

  function notifyFamily() {
    if (!isScam || !settings.consent || result.manualAlertSent) return;
    // 자동 경고와 별도로 직접 알림을 보내고, 결과 화면을 다시 열어도 중복 발송을 막습니다.
    pushAlert({
      kind: "help",
      type: "사기 의심 결과 · 직접 알림",
      detectedAt: Date.now(),
    });
    setResult({ ...result, manualAlertSent: true });
  }

  const notifyButton = (
    <button
      className={showWarning ? "btn white" : "btn ghost"}
      disabled={result.manualAlertSent || !settings.consent}
      onClick={notifyFamily}
    >
      {result.manualAlertSent ? "✔ 가족에게 알렸어요" : "가족에게 알리기"}
    </button>
  );

  if (isScam && showWarning) {
    return (
      <div className="fullwarn">
        <span className="pill">{risk.category}</span>
        <h1>송금을 멈추세요!</h1>
        <p>
          사기로 의심돼요.
          <br />
          돈을 보내지 마시고
          <br />
          가족에게 먼저 전화하세요.
        </p>
        {notifyButton}
        {!settings.consent && <small>가족 알림이 꺼져 있어요.</small>}
        {settings.childPhone && (
          <a className="btn white" href={"tel:" + settings.childPhone}>
            📞 가족에게 전화
          </a>
        )}
        <button className="btn clear" onClick={() => setShowWarning(false)}>
          자세히 보기
        </button>
      </div>
    );
  }

  return (
    <div className="scroll">
      <h1 className={"badge " + result.level}>
        {risk.icon} {risk.category}
      </h1>
      <p className="sub">{risk.label}</p>
      <button
        className="btn ghost sm"
        onClick={() => speak(`${risk.label}. ${result.actions.join(". ")}`)}
      >
        🔊 소리로 듣기
      </button>
      <h2>지금 하실 일</h2>
      <ul className="acts">
        {result.actions.map((a) => (
          <li key={a}>{a}</li>
        ))}
      </ul>
      {result.level === "caution" && (
        <div className="note">
          이 결과는 본인에게만 보여요. 가족에게 알리지 않았어요.
        </div>
      )}
      {isScam && (
        <>
          <div className="note">
            {result.autoAlertSent
              ? "가족에게 위험 신호를 자동으로 보냈어요. 메시지 내용은 공유하지 않아요."
              : !settings.consent
                ? "가족 알림이 꺼져 있어요. 설정에서 켤 수 있어요."
                : "가족에게 위험 신호를 보낼 수 있어요. 메시지 내용은 공유하지 않아요."}
          </div>
          {notifyButton}
        </>
      )}
      <h2>왜 위험하다고 봤나요?</h2>
      {result.reasons.length === 0 && (
        <p className="sub">특별히 위험한 표현을 찾지 못했어요.</p>
      )}
      {result.reasons.map((x) => (
        <div key={x.type} className="card">
          <b>{x.type}</b>
          <p>
            {x.evidence && <>“{x.evidence}” — </>}
            {x.why}
          </p>
        </div>
      ))}
      {result.ocr && (
        <>
          <h2>사진에서 읽은 내용</h2>
          {result.ocr.map((o) => (
            <div key={o.kind} className={"card ocr " + o.status}>
              <b>{o.kind}</b>{" "}
              <span className="pill">{OCR_STATUS[o.status]}</span>
              <p className="mono">
                {o.value}
                {o.unsure && (
                  <span className="q"> ❓ 흐려서 확실하지 않음</span>
                )}
              </p>
              <p className="mu">{o.note}</p>
            </div>
          ))}
          {result.aiImage && (
            <div className="card">
              <b>AI 조작 흔적 (참고용)</b>
              <div className="bar2">
                <i style={{ width: result.aiImage.suspicion + "%" }} />
              </div>
              <p className="mu">
                {result.aiImage.suspicion}% · {result.aiImage.note}
                <br />이 수치만으로 판정하지 않아요.
              </p>
            </div>
          )}
        </>
      )}
      <details className="card">
        <summary>🔒 외부로 보낼 때 이렇게 가려져요</summary>
        <p className="mono">{maskPII(text) || "(글 없음)"}</p>
      </details>
      <p className="mu">
        {result.score != null && <>위험 점수 {result.score}/100 </>}
        {result.mock && "· 예시 분석 결과 (실제 AI 판정 아님)"}
        <br />
        송금 여부는 직접 결정하세요. 참고용이에요.
      </p>
      <button className="btn big" onClick={() => navigate("/")}>
        처음으로
      </button>
    </div>
  );
}
