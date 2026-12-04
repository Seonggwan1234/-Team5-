import { useState } from "react";

function DemoParentCard({ member, onDisconnect }) {
  const [showPhoneNotice, setShowPhoneNotice] = useState(false);

  return (
    <div className="card guardian-family-card">
      <div className="guardian-parent-header">
        <span className="guardian-family-name">
          <strong>{member.name}</strong>
          <span className="pill">예시</span>
        </span>
        <div className="guardian-parent-actions">
          <button
            type="button"
            className="btn ghost sm"
            aria-label={`${member.name} 전화하기`}
            onClick={() => setShowPhoneNotice(true)}
          >
            전화하기
          </button>
          <button
            type="button"
            className="btn ghost sm guardian-parent-disconnect"
            aria-label={`${member.name} 연결 끊기`}
            onClick={() => onDisconnect(member.id)}
          >
            연결 끊기
          </button>
        </div>
      </div>

      {showPhoneNotice && (
        <p className="mu guardian-parent-phone-notice" role="status">
          예시 가족에는 전화번호가 등록되어 있지 않아요.
        </p>
      )}
    </div>
  );
}

export default function ParentInfoScreen({ members, onDisconnect }) {
  return (
    <div className="scroll">
      <h1>부모님</h1>
      {members.length === 0 && (
        <div className="card">표시할 부모님이 없어요.</div>
      )}
      {members.map((member) => (
        <DemoParentCard
          key={member.id}
          member={member}
          onDisconnect={onDisconnect}
        />
      ))}
    </div>
  );
}
