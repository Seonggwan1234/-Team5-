import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useApp } from "../AppContext.jsx";

const SAMPLES = {
  사기: "엄마, 나 폰 고장나서 친구 폰으로 연락해. 지금 급하게 이 계좌로 50만원만 송금해줘 110-123-456789",
  의심: "[택배] 오늘 안에 배송 주소를 확인해 주세요. http://bit.ly/abc123",
  정상: "엄마, 저녁에 갈비찜 해놨어. 퇴근하고 들를게요.",
};

export default function HomeScreen() {
  const { text, setText, files, setFiles, settings } = useApp();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [dragging, setDragging] = useState(false);
  const [previews, setPreviews] = useState([]);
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

  // 첨부가 바뀌거나 화면을 떠날 때 미리보기의 브라우저 리소스를 해제합니다.
  useEffect(() => {
    const urls = files.map((file) => URL.createObjectURL(file));
    setPreviews(urls);
    return () => urls.forEach((url) => URL.revokeObjectURL(url));
  }, [files]);

  function addImages(selection) {
    const images = Array.from(selection ?? []).filter((file) =>
      file.type.startsWith("image/"),
    );
    setFiles((current) => [...current, ...images].slice(0, 3));
  }

  function removeImage(index) {
    setFiles((current) => current.filter((_, position) => position !== index));
  }
  return (
    <div className="scroll">
      <div className="card hi">
        <b>안녕하세요, {settings.parentName}님 👋</b>
        <p>받은 메시지가 이상하면 먼저 확인해 보세요.</p>
        <span className={"pill " + (settings.consent ? "g" : "")}>
          {settings.consent ? "가족 알림 켜짐" : "가족 알림 꺼짐"}
        </span>
      </div>
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="받은 메시지를 여기에 붙여 넣으세요"
        rows={5}
      />
      <div
        className={"drop " + (dragging ? "drag" : "")}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          addImages(e.dataTransfer.files);
        }}
      >
        <label className="btn ghost">
          📷 사진 올리기
          <input
            type="file"
            accept="image/*"
            multiple
            hidden
            onChange={(e) => {
              addImages(e.target.files);
              e.target.value = "";
            }}
          />
        </label>
        {files.length > 0 && (
          <div className="thumbs">
            {previews.map((u, i) => (
              <div key={u} className="th">
                <img src={u} alt="첨부" />
                <button
                  aria-label={`첨부 사진 ${i + 1} 삭제`}
                  onClick={() => removeImage(i)}
                >
                  ✕
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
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
      <p className="mu c">
        🔒 외부로 보내기 전 이름·번호·계좌를 가려요. 원문은 저장하지 않아요.
      </p>
    </div>
  );
}
