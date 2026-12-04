import { Link } from "react-router-dom";
import { useApp } from "../AppContext.jsx";
import { getGuardianMembers } from "../guardianFamily.js";

export default function ParentInfoScreen() {
  const { settings } = useApp();
  const members = getGuardianMembers(settings);

  return (
    <div className="scroll">
      <h1>부모님</h1>
      {members.map((member) => (
        <div key={member.id} className="card guardian-family-card">
          <Link
            className="guardian-family-trigger"
            to={`/?family=${member.id}`}
          >
            <span className="guardian-family-name">
              <strong>{member.name}</strong>
              {member.demoAlerts && <span className="pill">예시</span>}
            </span>
            <span className="guardian-family-meta">
              <span>경고 보기</span>
              <span className="guardian-family-chevron" aria-hidden="true" />
            </span>
          </Link>
          {!member.demoAlerts && (
            <div className="guardian-family-warnings">
              <p className="mu">
                가족 알림 {settings.consent ? "켜짐" : "꺼짐"}
              </p>
              {member.phone && (
                <a className="btn ghost sm" href={"tel:" + member.phone}>
                  📞 전화하기
                </a>
              )}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
