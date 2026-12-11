import React from "react";

/**
 * Bar chart (plain SVG, no chart library): expected students present per open day,
 * with a thin line showing the likely range.
 *
 * rows: [{ label, expected, lower, upper }]   (numbers, or null for closed days)
 */
export default function AttendanceChart({ rows }) {
  const data = rows.filter((r) => r.expected != null);
  if (!data.length) return null;

  const W = Math.max(360, data.length * 64 + 60);
  const H = 200;
  const pad = { l: 44, r: 10, t: 18, b: 30 };
  const innerW = W - pad.l - pad.r;
  const innerH = H - pad.t - pad.b;
  const max = Math.max(10, ...data.map((r) => Math.max(r.upper ?? 0, r.expected ?? 0)));
  const step = max > 200 ? 100 : max > 50 ? 50 : 10;
  const niceMax = Math.ceil(max / step) * step;
  const slot = innerW / data.length;
  const barW = Math.min(30, slot * 0.55);
  const y = (v) => pad.t + innerH - (v / niceMax) * innerH;
  const ticks = [0, niceMax / 2, niceMax];

  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} role="img"
         aria-label="Expected number of students present per day, with the likely range">
      {ticks.map((t) => (
        <g key={t}>
          <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke="#e8eeeb" />
          <text x={pad.l - 6} y={y(t) + 3} fontSize="9" fill="#8a9791" textAnchor="end">{Math.round(t).toLocaleString("en-IN")}</text>
        </g>
      ))}
      {data.map((r, i) => {
        const cx = pad.l + slot * i + slot / 2;
        const hasRange = r.lower != null && r.upper != null && r.upper > r.lower;
        return (
          <g key={r.label}>
            <rect x={cx - barW / 2} y={y(r.expected)} width={barW} height={pad.t + innerH - y(r.expected)} rx="3" fill="#4c8878">
              <title>{`${r.label}: about ${r.expected} students expected${hasRange ? ` (likely ${r.lower}–${r.upper})` : ""}`}</title>
            </rect>
            {hasRange && (
              <g stroke="#31524a" strokeWidth="1.4">
                <line x1={cx} x2={cx} y1={y(r.lower)} y2={y(r.upper)} />
                <line x1={cx - 4} x2={cx + 4} y1={y(r.upper)} y2={y(r.upper)} />
                <line x1={cx - 4} x2={cx + 4} y1={y(r.lower)} y2={y(r.lower)} />
              </g>
            )}
            <text x={cx} y={Math.min(y(r.upper ?? r.expected), y(r.expected)) - 5} fontSize="9" fill="#31524a" textAnchor="middle" fontWeight="700">
              {r.expected.toLocaleString("en-IN")}
            </text>
            <text x={cx} y={H - 12} fontSize="9" fill="#6f7f78" textAnchor="middle">{r.label}</text>
          </g>
        );
      })}
    </svg>
  );
}
