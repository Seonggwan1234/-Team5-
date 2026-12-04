import { useApp } from "../AppContext.jsx";

export default function RoleSelectScreen() {
  const { chooseRole } = useApp();
  return (
    <div className="scroll hero">
      <div className="family-mark" aria-hidden="true">
        <span className="family-mark__roof" />
        <span className="family-mark__person family-mark__person--adult" />
        <span className="family-mark__person family-mark__person--child" />
      </div>
      <h1>SAFE FAMILY</h1>
      <p className="sub">
        사기 메시지는 가족과 함께 걸러내요.
        <br />
        누가 사용하시나요?
      </p>
      <button className="role" onClick={() => chooseRole("parent")}>
        <span>👵</span>
        <div>
          <b>부모님</b>
          <small>의심 문자·사진을 확인해요</small>
        </div>
      </button>
      <button className="role" onClick={() => chooseRole("child")}>
        <span>🧑‍💼</span>
        <div>
          <b>자녀 (보호자)</b>
          <small>위험 신호를 받고 도와드려요</small>
        </div>
      </button>
    </div>
  );
}
