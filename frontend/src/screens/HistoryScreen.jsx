import { RISK_LABELS } from "../riskPresentation.js";
import { loadHistory } from "../storage.js";

export default function HistoryScreen() {
  const history = loadHistory();

  return (
    <div className="scroll">
      <h1>확인 기록</h1>
      {history.length > 0 && (
        <p className="mu">
          기록을 눌러 이 브라우저에 저장된 원본 글을 확인할 수 있어요.
        </p>
      )}
      {history.length === 0 && (
        <div className="card">아직 확인한 기록이 없어요.</div>
      )}
      {history.map((entry) => {
        const risk = RISK_LABELS[entry.level];
        const timestamp = new Date(entry.id).toLocaleString("ko-KR", {
          month: "numeric",
          day: "numeric",
          hour: "2-digit",
          minute: "2-digit",
        });

        return (
          <details
            key={entry.id}
            className={"card history-entry " + entry.level}
          >
            <summary className="history-entry__summary">
              <span>
                {risk.icon} {risk.label}
              </span>
              <small>
                {timestamp}
                {entry.score != null && <> · {entry.score}점</>}
              </small>
            </summary>
            <div className="history-entry__original">
              <strong>원본 글</strong>
              {entry.originalText?.trim() ? (
                <p className="history-entry__text">{entry.originalText}</p>
              ) : (
                <p className="mu">이 기록에는 저장된 원본 글이 없어요.</p>
              )}
            </div>
          </details>
        );
      })}
    </div>
  );
}
