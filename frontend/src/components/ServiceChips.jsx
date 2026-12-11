// Small pills showing what an organization serves at a school, e.g. "Roti — 2 per child".
// services: [{ category, label, details }]
const chip = {
  display: "inline-block", margin: "2px 6px 2px 0", padding: "2px 9px", borderRadius: 8,
  background: "#e7f3ee", color: "#0b6b52", fontSize: 11.5, fontWeight: 600, lineHeight: 1.4, overflowWrap: "anywhere",
};

export default function ServiceChips({ services, empty = "Full meal (cooked food)" }) {
  if (!services || !services.length) return <span style={{ color: "#6f8279", fontSize: 12 }}>{empty}</span>;
  return (
    <span>
      {services.map((s) => (
        <span key={s.category} style={chip} title={s.details || s.label}>
          {s.label}{s.details ? ` — ${s.details}` : ""}
        </span>
      ))}
    </span>
  );
}
