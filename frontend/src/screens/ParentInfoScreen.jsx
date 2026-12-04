import { useApp } from "../AppContext.jsx";

export default function ParentInfoScreen() {
  const { settings } = useApp();
  return (
    <div className="scroll">
      <h1>👵 {settings.parentName}님</h1>
      <div className="card">
        <b>가족 알림</b>
        <p>
          {settings.consent
            ? "🟢 켜져 있어요 (부모님이 직접 정한 설정)"
            : "🔴 꺼져 있어요 (부모님이 껐어요)"}
        </p>
        <p className="mu">알림 설정은 부모님만 바꿀 수 있어요.</p>
      </div>
      <a className="btn big" href={"tel:" + settings.parentPhone}>
        📞 {settings.parentName}님께 전화
      </a>
    </div>
  );
}
