import { useEffect, useRef, useState } from "react";

const MAX_PHOTOS = 3;

export default function PhotoUpload({ files, setFiles }) {
  const fileInput = useRef(null);
  const slides = useRef(null);
  const [dragging, setDragging] = useState(false);
  const [previews, setPreviews] = useState([]);
  const [index, setIndex] = useState(0);
  const currentIndex = Math.min(index, Math.max(0, previews.length - 1));

  // 미리보기는 브라우저에서만 만들고, 첨부가 바뀌거나 화면을 떠나면 주소를 해제합니다.
  useEffect(() => {
    const urls = files.map((file) => URL.createObjectURL(file));
    setPreviews(urls);
    return () => urls.forEach((url) => URL.revokeObjectURL(url));
  }, [files]);

  function addImages(selection) {
    const images = Array.from(selection ?? []).filter((file) =>
      file.type.startsWith("image/"),
    );
    if (images.length > 0) {
      setFiles((current) => [...current, ...images].slice(0, MAX_PHOTOS));
    }
  }

  function removeCurrentImage() {
    setIndex(Math.min(currentIndex, Math.max(0, files.length - 2)));
    setFiles((current) =>
      current.filter((_, position) => position !== currentIndex),
    );
  }

  function showSlide(targetIndex) {
    const track = slides.current;
    track.scrollTo({ left: targetIndex * track.clientWidth });
  }

  function syncSlide(event) {
    const track = event.currentTarget;
    if (track.clientWidth > 0) {
      setIndex(Math.max(0, Math.round(track.scrollLeft / track.clientWidth)));
    }
  }

  return (
    <div
      className={dragging ? "drop drag" : "drop"}
      onDragOver={(event) => {
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        addImages(event.dataTransfer.files);
      }}
    >
      {previews.length > 0 && (
        <div
          className="photo-preview"
          role="region"
          aria-label="첨부 사진 미리보기"
        >
          <div className="photo-preview__frame">
            <div
              className="photo-preview__slides"
              ref={slides}
              onScroll={syncSlide}
            >
              {previews.map((url, position) => (
                <img
                  key={url}
                  src={url}
                  alt={`첨부 사진 ${position + 1}`}
                  draggable="false"
                />
              ))}
            </div>
            <button
              type="button"
              className="photo-preview__remove"
              aria-label={`첨부 사진 ${currentIndex + 1} 삭제`}
              onClick={removeCurrentImage}
            >
              <span aria-hidden="true">×</span>
            </button>
          </div>

          {previews.length > 1 && (
            <div className="photo-preview__navigation">
              <button
                type="button"
                aria-label="이전 사진"
                disabled={currentIndex === 0}
                onClick={() => showSlide(currentIndex - 1)}
              >
                <span aria-hidden="true">‹</span>
              </button>
              <span aria-live="polite">
                {currentIndex + 1} / {previews.length}
              </span>
              <button
                type="button"
                aria-label="다음 사진"
                disabled={currentIndex === previews.length - 1}
                onClick={() => showSlide(currentIndex + 1)}
              >
                <span aria-hidden="true">›</span>
              </button>
            </div>
          )}
        </div>
      )}

      <input
        ref={fileInput}
        type="file"
        accept="image/*"
        multiple
        hidden
        onChange={(event) => {
          addImages(event.target.files);
          event.target.value = "";
        }}
      />
      <button
        type="button"
        className="btn ghost"
        disabled={files.length >= MAX_PHOTOS}
        onClick={() => fileInput.current.click()}
      >
        📷 사진 올리기
      </button>
      {files.length >= MAX_PHOTOS && (
        <p className="mu">사진은 최대 {MAX_PHOTOS}장까지 올릴 수 있어요.</p>
      )}
    </div>
  );
}
