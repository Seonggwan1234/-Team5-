import { useSearchParams } from "react-router-dom";

export default function AlertsScreen({ members }) {
  const [searchParams, setSearchParams] = useSearchParams();
  // 부모님 탭에서 이동해도 URL로 어떤 가족의 경고를 펼칠지 전달합니다.
  const selectedMember = searchParams.get("family");

  function toggleMember(id) {
    const nextParams = new URLSearchParams(searchParams);
    if (selectedMember === id) nextParams.delete("family");
    else nextParams.set("family", id);
    setSearchParams(nextParams, { replace: true });
  }

  return (
    <div className="scroll">
      <h1>경고 알림</h1>
      {members.length > 0 ? (
        <p className="sub">부모님 카드를 눌러 경고를 확인하세요.</p>
      ) : (
        <div className="card">표시할 부모님이 없어요.</div>
      )}
      {members.map((member) => {
        const expanded = selectedMember === member.id;
        const panelId = "family-alerts-" + member.id;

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
                <span className="pill">예시</span>
              </span>
              <span className="guardian-family-meta">
                <span>경고 {member.demoAlerts.length}건</span>
                <span className="guardian-family-chevron" aria-hidden="true" />
              </span>
            </button>
            <div
              className="guardian-family-warnings"
              id={panelId}
              hidden={!expanded}
            >
              {expanded &&
                member.demoAlerts.map((alert) => (
                  <div className="guardian-demo-alert" key={alert.id}>
                    <strong>{alert.title}</strong>
                    <p className="mu">{alert.description}</p>
                  </div>
                ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}
