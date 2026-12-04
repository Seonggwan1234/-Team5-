import { RISK_LABELS } from "../riskPresentation.js";
import { loadHistory } from "../storage.js";

export default function HistoryScreen() {
  const h = loadHistory();
  return (
    <div className="scroll">
      <h1>확인 기록</h1>
      <p className="mu">원문은 저장하지 않고 결과만 남아요.</p>
      {h.length === 0 && <div className="card">아직 확인한 기록이 없어요.</div>}
      {h.map((x) => (
        <div key={x.id} className={"card row2 " + x.level}>
          <span>
            {RISK_LABELS[x.level].icon} {RISK_LABELS[x.level].label}
          </span>
          <small>
            {new Date(x.id).toLocaleString("ko-KR", {
              month: "numeric",
              day: "numeric",
              hour: "2-digit",
              minute: "2-digit",
            })}{" "}
            · {x.score}점
          </small>
        </div>
      ))}
    </div>
  );
}
