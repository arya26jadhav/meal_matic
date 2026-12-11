import React from "react";

/**
 * Grouped bar chart (plain SVG, no chart library needed):
 * for every open day, predicted wasted meals with the usual preparation
 * next to predicted wasted meals if the recommended amount is prepared.
 *
 * rows: [{ label, usual, recommended }]   (numbers, or null for closed days)
 */
export default function WasteChart({ rows }) {
  const data = rows.filter((r) => r.usual != null);
  if (!data.length) return null;

  const W = Math.max(360, data.length * 64 + 60);
  const H = 190;
  const pad = { l: 38, r: 10, t: 12, b: 30 };
  const innerW = W - pad.l - pad.r;
  const innerH = H - pad.t - pad.b;
  const max = Math.max(5, ...data.map((r) => Math.max(r.usual || 0, r.recommended || 0)));
  const niceMax = Math.ceil(max / 5) * 5;
  const slot = innerW / data.length;
  const barW = Math.min(20, slot / 3);
  const y = (v) => pad.t + innerH - (v / niceMax) * innerH;
  const ticks = [0, niceMax / 2, niceMax];

  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} role="img"
         aria-label="Predicted wasted meals per day, usual preparation versus recommended preparation">
      {ticks.map((t) => (
        <g key={t}>
          <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke="#e8eeeb" />
          <text x={pad.l - 6} y={y(t) + 3} fontSize="9" fill="#8a9791" textAnchor="end">{Math.round(t)}</text>
        </g>
      ))}
      {data.map((r, i) => {
        const cx = pad.l + slot * i + slot / 2;
        return (
          <g key={r.label}>
            <rect x={cx - barW - 2} y={y(r.usual)} width={barW} height={pad.t + innerH - y(r.usual)} rx="3" fill="#d98b6c">
              <title>{`${r.label}: ${r.usual} meals wasted at usual preparation`}</title>
            </rect>
            {r.recommended != null && (
              <rect x={cx + 2} y={y(r.recommended)} width={barW} height={pad.t + innerH - y(r.recommended)} rx="3" fill="#4c8878">
                <title>{`${r.label}: ${r.recommended} meals wasted at recommended preparation`}</title>
              </rect>
            )}
            <text x={cx} y={H - 12} fontSize="9" fill="#6f7f78" textAnchor="middle">{r.label}</text>
          </g>
        );
      })}
    </svg>
  );
}
