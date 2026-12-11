// Circular percentage ring. `value` is 0-100.
export default function ScoreRing({ value = 0, size = 120, stroke = 12, label }) {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const v = Math.max(0, Math.min(100, value));
  return (
    <svg
      width={size}
      height={size}
      viewBox={`0 0 ${size} ${size}`}
      role="img"
      aria-label={`${label || "Score"}: ${v}%`}
    >
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#e3ebe7" strokeWidth={stroke} />
      <circle
        cx={size / 2}
        cy={size / 2}
        r={r}
        fill="none"
        stroke="#1f7a5a"
        strokeWidth={stroke}
        strokeLinecap="round"
        strokeDasharray={`${(v / 100) * c} ${c}`}
        transform={`rotate(-90 ${size / 2} ${size / 2})`}
      />
      <text
        x="50%"
        y="50%"
        textAnchor="middle"
        dominantBaseline="central"
        fontFamily="Lora, Georgia, serif"
        fontWeight="600"
        fontSize={size * 0.24}
        fill="#0b4a37"
      >
        {v}%
      </text>
    </svg>
  );
}
