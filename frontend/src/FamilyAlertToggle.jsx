import { useId } from "react";

export default function FamilyAlertToggle({
  enabled,
  onChange,
  showHeading = false,
}) {
  const descriptionId = useId();

  return (
    <div className={showHeading ? "card family-alert-consent" : "card"}>
      {showHeading && (
        <b className="family-alert-consent__heading">가족 알림 동의</b>
      )}
      <button
        type="button"
        className="family-alert-toggle"
        role="switch"
        aria-label="가족 알림 동의"
        aria-describedby={descriptionId}
        aria-checked={enabled}
        onClick={() => onChange(!enabled)}
      >
        {!showHeading && <span>가족 알림 동의</span>}
        <span className="family-alert-toggle__track" aria-hidden="true" />
      </button>
      <p className="mu" id={descriptionId}>
        고위험이 감지되면 위험 유형과 시간만 가족에게 알려요. 메시지 원문은
        공유하지 않아요.
      </p>
    </div>
  );
}
