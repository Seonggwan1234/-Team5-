import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { analyze } from "../api.js";
import { useApp } from "../AppContext.jsx";
import { loadSettings, pushAlert, pushHistory } from "../storage.js";

const STEPS = [
  "글을 읽고 있어요",
  "사진을 확인하고 있어요",
  "결과를 정리하고 있어요",
];

export default function AnalyzingScreen() {
  const { text, files, setResult } = useApp();
  const navigate = useNavigate();
  const [step, setStep] = useState(0);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const request = new AbortController();
    setFailed(false);
    setStep(0);
    const timer = window.setInterval(
      () => setStep((current) => Math.min(current + 1, STEPS.length - 1)),
      500,
    );

    async function runAnalysis() {
      try {
        await Promise.resolve();
        request.signal.throwIfAborted();
        const result = await analyze(text, files, { signal: request.signal });
        if (request.signal.aborted) return;

        // 원본 글은 부모님 확인 기록에만 보관하고 가족 알림에는 포함하지 않습니다.
        pushHistory({
          level: result.level,
          score: result.score,
          originalText: text,
        });
        // 분석 도중 다른 탭에서 동의를 바꿀 수 있어 발송 직전에 저장된 설정을 확인합니다.
        const autoAlertSent = Boolean(
          result.level === "high" &&
          result.notifyFamily &&
          loadSettings().consent,
        );
        if (autoAlertSent) {
          pushAlert({
            kind: "risk",
            type: result.alertType,
            detectedAt: Date.now(),
          });
        }
        setResult({ ...result, autoAlertSent });
        navigate("/result", { replace: true });
      } catch {
        if (!request.signal.aborted) setFailed(true);
      } finally {
        window.clearInterval(timer);
      }
    }

    runAnalysis();
    return () => {
      request.abort();
      window.clearInterval(timer);
    };
  }, [attempt, files, navigate, setResult, text]);

  if (failed) {
    return (
      <div className="scroll c">
        <h1>😥 확인에 실패했어요</h1>
        <p className="sub">
          연결을 확인하고 다시 해 보세요.
          <br />
          급하면 자녀에게 직접 전화하세요.
        </p>
        <button
          className="btn"
          onClick={() => setAttempt((current) => current + 1)}
        >
          다시 시도
        </button>
      </div>
    );
  }

  return (
    <div className="scroll c">
      <div className="spin" />
      <h1>확인하고 있어요</h1>
      {STEPS.map((label, index) => (
        <p key={label} className={"step " + (index <= step ? "on" : "")}>
          {index < step ? "✔" : "•"} {label}
        </p>
      ))}
    </div>
  );
}
