import { useEffect } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useApp } from "../AppContext.jsx";
import PhotoUpload from "../PhotoUpload.jsx";

const SAMPLES = {
  사기: "엄마, 나 폰 고장나서 친구 폰으로 연락해. 지금 급하게 이 계좌로 50만원만 송금해줘 110-123-456789",
  의심: "[택배] 오늘 안에 배송 주소를 확인해 주세요. http://bit.ly/abc123",
  정상: "엄마, 저녁에 갈비찜 해놨어. 퇴근하고 들를게요.",
};

export default function HomeScreen() {
  const { text, setText, files, setFiles, settings } = useApp();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const sharedMessage = [
    params.get("title"),
    params.get("text"),
    params.get("url"),
  ]
    .filter(Boolean)
    .join("\n");

  // PWA 공유로 전달된 텍스트를 입력창에 채웁니다.
  useEffect(() => {
    if (sharedMessage) setText(sharedMessage);
  }, [sharedMessage, setText]);

  return (
    <div className="scroll">
      <div className="card hi">
        <b>안녕하세요, {settings.parentName}님 👋</b>
        <p className="home-intro">받은 메시지가 이상하면 먼저 확인해 보세요.</p>
      </div>
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="받은 메시지를 여기에 붙여 넣으세요"
        rows={5}
      />
      <PhotoUpload files={files} setFiles={setFiles} />
      <p className="mu">시연용 샘플</p>
      <div className="chips">
        {Object.keys(SAMPLES).map((k) => (
          <button key={k} className="chip" onClick={() => setText(SAMPLES[k])}>
            {k} 문자
          </button>
        ))}
      </div>
      <button
        className="btn big"
        disabled={!text.trim() && !files.length}
        onClick={() => navigate("/analyzing")}
      >
        확인하기
      </button>
    </div>
  );
}
