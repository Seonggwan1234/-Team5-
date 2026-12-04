export default function FamilyMark({ compact = false }) {
  return (
    <span
      className={compact ? "family-mark family-mark--compact" : "family-mark"}
      aria-hidden="true"
    >
      <span className="family-mark__roof" />
      <span className="family-mark__person family-mark__person--adult" />
      <span className="family-mark__person family-mark__person--child" />
    </span>
  );
}
